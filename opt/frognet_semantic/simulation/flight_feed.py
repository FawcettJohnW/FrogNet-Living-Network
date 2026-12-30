#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""simulation/flight_feed.py -- [A_RECORDED_RUN_FEEDS_THE_SIMULATOR_V1] the flight records of a real run are the
simulator's input: what the real machines did is extracted from their records, stood up in the simulator, run there,
and the simulator's outcome is put against the recorded one.

John, 1 Dec 2026: "These log files can be used as feeder scripts for the simulator, too. You should use the logs from
my real runs to refine the simulation, and to load specific scenarios that we want to investigate, including failure
scenarios. ... You can tell a customer with a problem to turn on pedantic logging, run their scenario, and send you the
file." And: "It is a way to certify a simulation as representative of the real thing" -- as Boeing's ATCS did: the
FAA would certify an autopilot landed hundreds of times in the air, or thousands of times on a simulator that had been
shown to reproduce the recorded landings.

    flight_feed.py extract NAME DIR...     the records of a run (each node's /var/lib/frognet/flight and
                                           /var/lib/frognet/recorder, copied into one folder a node, or all in one)
                                           -> simulation/recorded_scenarios/NAME.json, and says what it found
    flight_feed.py replay [NAME|FILE]...   stands each recorded scenario up in the simulator (the real planner and
                                           committer, as TIER 2 and TIER R run them), applies its recorded faults in
                                           order, and compares: REPRODUCED, or what differs. No name: every one saved.
        --show                             every machine's state (who it reaches, its routes) before and after each fault
        --without N                        leave recorded fault N out          } once a run is REPRODUCED: change one
        --add kill_node:X | drop_link:A:B  a fault of your own, after them     } thing and see what it does
    flight_feed.py calibrate NAME...       folds the round trips the real machines measured, by kind of interface,
                                           into the model's edge delays (model_calibration.json)

WHAT IS TAKEN FROM THE RECORD (core/node_recorder.py writes all of it; nothing here is typed in by hand):
    the machines      every node that left a record, with its interfaces and addresses (addr.is)
    the wiring        two interfaces whose addresses are in one subnet are on one segment
    the round trips   each machine's echo to every other, a second apart, with the interface it left through (ping.10s)
    the faults        silences (one machine not hearing another for 10 s or more: ping.lost / ping.back) that begin
                      within 5 s of each other are one fault. Its cause is read from them: a machine none of its
                      observers heard went down (kill_node); failing that, two machines that stopped hearing each
                      other lost their link (drop_link). The other silences are the fault's effect.
    the outcome       during each fault, which machines each machine still heard, and which machines' hosts files
                      had dropped the one that was gone (hosts.changed)

WHAT "REPRODUCED" MEANS: after each recorded fault, in the simulator, every surviving machine reaches exactly the
machines its real counterpart still heard, and holds no route to a machine the real ones dropped. A difference is
printed with both sides; it is either the simulator being wrong about the real thing or the real thing doing what it
should not, and it is the reason this exists.

WHAT IS NOT REPLAYED YET (said here so nobody reads more into a PASS than is there): the applications' own traffic
(claim races, RAM host moves, a Role's key and protocol switches) is in the record -- every request, session and
election line -- and is not yet driven back through the node-level tiers. This replays discovery, routing and
reachability, which is what the engine tiers model.
"""
from __future__ import annotations

import collections
import glob
import ipaddress
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "core"))
import flight_show  # noqa: E402  the one reader of the record
sys.path.insert(0, HERE)
import sim_env  # noqa: F401,E402  where the code is and which database, as every tool here finds them (30 Dec 2026: replay, run by itself, said FATAL)

DIR = os.environ.get("FROGNET_SIM_RECORDED_DIR", os.path.join(HERE, "recorded_scenarios"))
BUILD = "flight-feed-v1-20261201a"
TOGETHER_S, GONE_S = 5.0, 10.0
PING10 = re.compile(r"(\d+\.\d+\.\d+\.\d+) dev=(\S+) (\d+)/(\d+) lost, mean ([\d.]+) max ([\d.]+) ms")
SKIP_IF = ("lo", "docker", "veth", "virbr")


def extract(paths):
    recs = []
    for p in flight_show.files_of(paths):
        recs.extend(flight_show.parse(p))
    recs.sort(key=lambda r: r.t)
    rec = [r for r in recs if r.what == "recorder"]
    if not rec:
        raise SystemExit("flight_feed: no node recorder lines in %s (the recorder's file is /var/lib/frognet/recorder/recorder.log; it must be node-recorder-v3 or later)" % " ".join(paths))
    nodes, owner = collections.OrderedDict(), {}
    for r in rec:                                              # the machines and their addresses: the first addr.is of each
        if r.event == "addr.is" and r.node not in nodes:
            ifs = collections.OrderedDict()
            for part in r.text.split(" ; "):
                f = part.split()
                if "inet" in f and len(f) > 1 and not f[1].startswith(SKIP_IF):
                    ifs.setdefault(f[1], f[f.index("inet") + 1])
            # the interface a node is known by first: the /24 it serves (its address there ends in .1), not a tunnel
            first = sorted(ifs, key=lambda d: (not (ifs[d].split("/")[0].endswith(".1") and ifs[d].endswith("/24") and not d.startswith("wg")), d))
            nodes[r.node] = {"ifaces": [[d, ifs[d]] for d in first]}
            for d in ifs:
                owner[ifs[d].split("/")[0]] = r.node
    if not nodes:
        raise SystemExit("flight_feed: the recorder lines hold no addr.is (node-recorder-v3-20261201e or later writes it at its start)")
    t0 = rec[0].t
    # round trips, and who each machine echoes: {(node, peer node): [mean ms]}, by kind of interface
    rtt, by_kind, seen_pairs = collections.defaultdict(list), collections.defaultdict(list), set()
    for r in rec:
        if r.event != "ping.10s":
            continue
        for a, dev, lost, n, mean, _mx in PING10.findall(r.text):
            peer = owner.get(a)
            if not peer or peer == r.node:
                continue
            seen_pairs.add((r.node, peer))
            if int(lost) < int(n):
                rtt[(r.node, peer)].append(float(mean))
                by_kind[re.match(r"[a-z]+", dev.split("_")[0]).group(0) if re.match(r"[a-z]+", dev) else "default"].append(float(mean))
    # every stretch one machine did not hear another: [node, peer, from, to or None]
    lost_at, silences = {}, []
    for r in rec:
        m = re.match(r"peer=(\d+\.\d+\.\d+\.\d+)", r.text)
        if not m or r.event not in ("ping.lost", "ping.back"):
            continue
        peer = owner.get(m.group(1))
        if not peer or peer == r.node:
            continue
        if r.event == "ping.lost":
            lost_at[(r.node, peer)] = r.t
        elif (r.node, peer) in lost_at:
            silences.append([r.node, peer, lost_at.pop((r.node, peer)), r.t])
    last = rec[-1].t
    silences += [[a, b, t, None] for (a, b), t in lost_at.items()]
    silences = [s for s in silences if (s[3] or last) - s[2] >= GONE_S]
    silences.sort(key=lambda s: s[2])
    # the faults: silences that begin together are ONE fault, whatever it cut off. Its cause is read from them: a
    # machine none of its observers heard went down; failing that, two machines that stopped hearing each other
    # while each was still heard by another lost the link between them. The rest of the silences are its effect,
    # and are the recorded outcome the simulator has to reproduce.
    faults, used = [], set()
    for i, s in enumerate(silences):
        if i in used:
            continue
        group = [j for j, x in enumerate(silences) if j not in used and abs(x[2] - s[2]) <= TOGETHER_S]
        used.update(group)
        start = min(silences[j][2] for j in group)
        ends = [silences[j][3] for j in group]
        end = None if any(e is None for e in ends) else max(ends)
        pairs = {(silences[j][0], silences[j][1]) for j in group}
        ops, down = [], []
        for b in sorted({q for _, q in pairs}):
            observers = {x for (x, y) in seen_pairs if y == b}
            if observers and observers <= {x for (x, y) in pairs if y == b}:
                down.append(b)
                ops.append({"op": "kill_node", "args": [b]})
        if not ops:
            for (x, y) in sorted(pairs):
                if x < y and (y, x) in pairs:
                    ops.append({"op": "drop_link", "args": [x, y]})
        until = end if end is not None else last
        heard = {}
        for a in nodes:
            if a in down:
                continue
            quiet = {y for (x, y) in pairs if x == a}
            heard[a] = sorted(y for (x, y) in seen_pairs if x == a and y not in quiet)
        dropped = {d: sorted({r.node for r in rec if r.event == "hosts.changed" and start <= r.t <= until + 60 and re.search(r"\b%s\b" % re.escape(d), r.text.split("; came:")[0].split("gone:")[-1])})
                   for d in down}
        faults.append({"at_s": round(start - t0, 3), "lasted_s": None if end is None else round(end - start, 3), "ops": ops,
                       "silences": sorted("%s did not hear %s" % p_ for p_ in pairs), "recorded": {"heard": heard, "hosts_dropped": dropped}})
    events = [{"at_s": round(r.t - t0, 3), "node": r.node, "event": r.event, "text": r.text[:300]} for r in rec
              if r.event in ("ping.lost", "ping.back", "net.change", "hosts.changed", "kmsg", "recorder.WATCHER_ENDED") or "DID NOT RUN" in r.text or " START " in " " + r.text]
    return {"made_by": BUILD, "from": sorted({os.path.dirname(p) or "." for p in flight_show.files_of(paths)}), "began": flight_show.stamp(t0), "lasted_s": round(last - t0, 1),
            "nodes": nodes, "pairs_measured": len(seen_pairs), "pairs": sorted("%s>%s" % p_ for p_ in seen_pairs),
            "rtt_ms": {"%s>%s" % k: round(statistics.median(v), 2) for k, v in sorted(rtt.items())},
            "edge_rtt_ms": {k: round(statistics.median(v), 2) for k, v in sorted(by_kind.items())},
            "faults": faults, "events": events[:5000], "lines_read": len(recs)}


def topology(scn):
    """the recorded machines as a simulator topology: every interface, one segment for each subnet two or more share"""
    import frognet_sim as H
    t = H.Topology("recorded")
    members = collections.defaultdict(list)
    for name, n in scn["nodes"].items():
        node = H.FrogNode(name)
        for dev, cidr in n["ifaces"]:
            node.add_iface(dev, cidr)
            members[str(ipaddress.ip_interface(cidr).network)].append((name, dev))
        t.add(node)
    for net, m in sorted(members.items()):
        if len({a for a, _ in m}) >= 2:
            t.link(*m)
    return t


def state(t, ips, LF):
    """what every machine reaches and the routes it holds, as lines"""
    out = []
    for a in sorted(t.nodes):
        reach = sorted(b for b in t.nodes if b != a and LF._delivers(t, a, ips[b], b))
        out.append("      %-14s reaches %-40s routes: %s" % (a, ", ".join(reach) or "nobody", "; ".join(sorted(repr(x) for x in t.nodes[a].routes)) or "none"))
    return out


def replay(scn, name="recorded", show=False, without=(), add=()):
    """-> list of differences between what the simulator did and what the record says the real machines did.
    show: print every machine's state before and after each fault. without: recorded faults (numbered from 1) left
    out. add: faults of your own, applied after the recorded ones ({"ops": [...]}): there is no record to put them
    against, so they are shown and not judged. These are for after a run has been REPRODUCED: change one thing and see."""
    import frognet_sim as H
    import live_engine as LE
    import live_failures as LF
    import regression_baselines as RB
    t = topology(scn)
    H.assign_identities(t)
    ips = {n.name: n.frognet_ip for n in t.nodes.values()}
    LE.converge_real(t, ipr_factory=RB._fake_factory)
    diffs = []
    if show:
        print("    before any fault:\n" + "\n".join(state(t, ips, LF)))
    faults = [f for i, f in enumerate(scn["faults"]) if (i + 1) not in without] + [dict(f, at_s=-1, lasted_s=None, silences=[], recorded={"heard": {}, "hosts_dropped": {}}, added=True) for f in add]
    for i, f in enumerate(faults):
        label = "fault %d (%s at %.0f s)" % (i + 1, "; ".join("%s %s" % (o["op"], " ".join(o["args"])) for o in f["ops"]) or "cause not read from the record", f["at_s"])
        if not f["ops"]:
            diffs.append("%s: the record shows %s, and no machine down or link down explains it; the simulator has no fault to apply" % (label, "; ".join(f["silences"][:6])))
            continue
        dead = {}
        for o in f["ops"]:
            if o["op"] == "kill_node" and o["args"][0] in t.nodes:
                dead[o["args"][0]] = LF.kill_node(t, o["args"][0])[1]
            elif o["op"] == "drop_link":
                LF.drop_link(t, *o["args"])
        LE.converge_real(t, ipr_factory=RB._fake_factory)
        if show:
            print("    after %s%s:\n%s" % (label, " (yours, not in the record)" if f.get("added") else "", "\n".join(state(t, ips, LF))))
        for a, heard in sorted(f["recorded"]["heard"].items()):
            if a not in t.nodes:
                continue
            measured = {b for (x, b) in (k.split(">") for k in scn["pairs"]) if x == a}      # only pairs the real machine echoed can be compared
            sim = sorted(b for b in t.nodes if b != a and b in measured and LF._delivers(t, a, ips[b], b))
            real = sorted(b for b in heard if b in t.nodes)
            if sim != real:
                diffs.append("%s: in the simulator %s reaches %s; the real %s still heard %s" % (label, a, ", ".join(sim) or "nobody", a, ", ".join(real) or "nobody"))
        for d, net in dead.items():
            if f["recorded"]["hosts_dropped"].get(d):
                ok, who = LF._no_phantom_to(t, net)
                if not ok:
                    diffs.append("%s: in the simulator %s still holds a route to %s; the real %s dropped it from their hosts" % (label, who, d, ", ".join(f["recorded"]["hosts_dropped"][d])))
        if f["lasted_s"] is not None:                          # it came back in the record: the next fault starts from the whole network
            t = topology(scn)
            H.assign_identities(t)
            LE.converge_real(t, ipr_factory=RB._fake_factory)
    return diffs


def replay_all(names=(), show=False, without=(), add=()):
    files = [n if os.path.isfile(n) else os.path.join(DIR, n + ".json") for n in names] or sorted(glob.glob(os.path.join(DIR, "*.json")))
    if not files:
        print("  [SKIP] no recorded scenarios saved yet (simulation/flight_feed.py extract NAME DIR...)")
        return 0
    bad = 0
    for fp in files:
        name = os.path.splitext(os.path.basename(fp))[0]
        with open(fp) as f:
            scn = json.load(f)
        if show:
            print("  recorded run %s:" % name)
        diffs = replay(scn, name, show, without, add)
        what = "%d machine(s), %d recorded fault(s), %.0f s of record" % (len(scn["nodes"]), len(scn["faults"]), scn["lasted_s"])
        if diffs:
            bad += 1
            print("  [FAIL] recorded run %s (%s): the simulator does NOT reproduce it:" % (name, what))
            for d in diffs:
                print("         " + d)
        else:
            print("  [PASS] recorded run %s (%s): REPRODUCED" % (name, what))
    return 1 if bad else 0


def main(argv):
    if len(argv) >= 3 and argv[0] == "extract":
        scn = extract(argv[2:])
        os.makedirs(DIR, exist_ok=True)
        out = os.path.join(DIR, argv[1] + ".json")
        with open(out, "w") as f:
            json.dump(scn, f, indent=1, sort_keys=True)
        print("%s: %d line(s) read; %d machine(s): %s; %d pair(s) measured; %d fault(s):" % (out, scn["lines_read"], len(scn["nodes"]), ", ".join(scn["nodes"]), scn["pairs_measured"], len(scn["faults"])))
        for f in scn["faults"]:
            print("  at %.0f s, %s: %s; read as: %s" % (f["at_s"], "for %.0f s" % f["lasted_s"] if f["lasted_s"] is not None else "to the end of the record", "; ".join(f["silences"][:8]) + (" ..." if len(f["silences"]) > 8 else ""),
                                                 "; ".join("%s %s" % (o["op"], " ".join(o["args"])) for o in f["ops"]) or "NO CAUSE READ"))
        print("  round trips by kind of interface (ms): %s" % (scn["edge_rtt_ms"] or "none measured"))
        return 0
    if argv and argv[0] == "replay":
        names, show, without, add = [], False, [], []
        it = iter(argv[1:])
        for a in it:
            if a == "--show":
                show = True
            elif a == "--without":
                without.append(int(next(it)))
            elif a == "--add":                               # --add kill_node:C   or   --add drop_link:A:B
                w = next(it).split(":")
                add.append({"ops": [{"op": w[0], "args": w[1:]}]})
            else:
                names.append(a)
        return replay_all(names, show, without, add)
    if len(argv) >= 2 and argv[0] == "calibrate":
        import model_feedback as MF
        path = MF.DEFAULT_PATH
        data = json.load(open(path)) if os.path.isfile(path) else {}
        edge = data.setdefault("edge_rtt_ms", {})
        for n in argv[1:]:
            with open(n if os.path.isfile(n) else os.path.join(DIR, n + ".json")) as f:
                edge.update(json.load(f)["edge_rtt_ms"])
        with open(path, "w") as f:
            json.dump(data, f, indent=1, sort_keys=True)
        print("%s: the model's edge delays by kind of interface are now %s" % (path, edge))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
