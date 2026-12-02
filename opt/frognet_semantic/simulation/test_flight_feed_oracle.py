#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""simulation/test_flight_feed_oracle.py -- [A_RECORDED_RUN_FEEDS_THE_SIMULATOR_V1] the loop closed on itself: node
recorder files are written for machines whose behaviour is known (the simulator's own 5-node chain and 4-node ring,
with a machine going down), flight_feed reads nothing but those files, rebuilds the network from them, replays the
fault and must say REPRODUCED; the same files with one line changed (a machine "still hearing" one it could not have)
must be refused, naming the machine. The files are in the recorder's own format, written by its own say().

    python3 simulation/test_flight_feed_oracle.py
"""
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sim_env  # noqa: F401,E402
import frognet_sim as H  # noqa: E402
import live_engine as LE  # noqa: E402
import live_failures as LF  # noqa: E402
import regression_baselines as RB  # noqa: E402
import flight_feed  # noqa: E402

ok = True


def check(what, good, more=""):
    global ok
    ok = ok and bool(good)
    print("  %s  %s%s" % ("PASS" if good else "FAIL", what, "" if good else "   <-- " + str(more)[-1200:]))


def line(f, t, node, event, text):
    lt = time.localtime(t)
    f.write("%s.%06d%s %s recorder[1] thr=MainThread %s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", lt), int((t % 1) * 1e6), time.strftime("%z", lt), node, event, text))


def record(folder, builder, kill, lie=None):
    """what the recorders of these machines would have written: 60 s whole, then `kill` goes down for good"""
    t = builder()
    H.assign_identities(t)
    ips = {n.name: n.frognet_ip for n in t.nodes.values()}
    LE.converge_real(t, ipr_factory=RB._fake_factory)
    names = sorted(t.nodes)
    before = {a: sorted(b for b in names if b != a and LF._delivers(t, a, ips[b], b)) for a in names}
    LF.kill_node(t, kill)
    LE.converge_real(t, ipr_factory=RB._fake_factory)
    after = {a: sorted(b for b in t.nodes if b != a and LF._delivers(t, a, ips[b], b)) for a in t.nodes}
    t0 = 1796170000.0
    whole = builder()
    H.assign_identities(whole)
    for a in names:
        with open(os.path.join(folder, a + ".recorder.log"), "w") as f:
            n = whole.nodes[a]
            line(f, t0, a, "sys", "START node-recorder-v3-test on %s, boot 00000000" % a)
            line(f, t0, a, "addr.is", " ; ".join("%d: %s inet %s scope global %s" % (i + 2, d, v.addr_cidr, d) for i, (d, v) in enumerate(n.ifaces.items())))
            for k in range(1, 7):
                line(f, t0 + 10 * k, a, "ping.10s", "; ".join("%s dev=wg0 0/10 lost, mean 25.0 max 31.0 ms" % ips[b] for b in before[a]))
            if a == kill:
                continue
            for b in before[a]:
                if b not in after[a] and not (lie == (a, b)):
                    line(f, t0 + 61.0 + 0.1 * names.index(a), a, "ping.lost", "peer=%s did not answer an echo it had been answering (no reply in 0.9 s)" % ips[b])
            line(f, t0 + 75, a, "hosts.changed", "/etc/hosts rewritten: 4 line(s) now; gone: %s %s ; came: -" % (ips[kill], kill))
            line(f, t0 + 120, a, "sys", "cpu us 1 sy 1")
    return before, after


def main():
    top = tempfile.mkdtemp(prefix="flightfeed.")
    os.environ["FROGNET_SIM_RECORDED_DIR"] = flight_feed.DIR = os.path.join(top, "scenarios")
    for name, builder, kill in (("chain5", H.topo_chain_5, "C"), ("ring4", H.topo_ring_4, "B")):
        d = os.path.join(top, name)
        os.makedirs(d)
        before, after = record(d, builder, kill)
        scn = flight_feed.extract([d])
        check("%s: the machines and their addresses are read from the record alone" % name, sorted(scn["nodes"]) == sorted(before) and scn["pairs_measured"] == sum(len(v) for v in before.values()), scn["nodes"])
        check("%s: one fault is read, and its cause is the machine nobody heard: kill_node %s" % (name, kill),
              len(scn["faults"]) == 1 and scn["faults"][0]["ops"] == [{"op": "kill_node", "args": [kill]}] and scn["faults"][0]["lasted_s"] is None, scn["faults"])
        check("%s: the recorded outcome is who each machine still heard (%s)" % (name, after), scn["faults"][0]["recorded"]["heard"] == after, scn["faults"][0]["recorded"])
        check("%s: the round trips the machines measured, by kind of interface" % name, scn["edge_rtt_ms"] == {"wg": 25.0}, scn["edge_rtt_ms"])
        diffs = flight_feed.replay(scn)
        check("%s: rebuilt in the simulator from the record and the fault replayed: REPRODUCED" % name, diffs == [], diffs)
    # the same record with one line missing: A "still hears" E across the machine that went down. The simulator cannot
    # reproduce that, and has to say which machine and what
    d = os.path.join(top, "lie")
    os.makedirs(d)
    record(d, H.topo_chain_5, "C", lie=("A", "E"))
    diffs = flight_feed.replay(flight_feed.extract([d]))
    check("a record the simulator cannot reproduce is refused, naming the machine and both sides", len(diffs) == 1 and "the real A still heard" in diffs[0] and "E" in diffs[0], diffs)
    os.makedirs(flight_feed.DIR, exist_ok=True)
    import json
    with open(os.path.join(flight_feed.DIR, "chain5.json"), "w") as f:
        json.dump(flight_feed.extract([os.path.join(top, "chain5")]), f)
    with open(os.path.join(flight_feed.DIR, "lie.json"), "w") as f:
        json.dump(flight_feed.extract([d]), f)
    check("replay of every saved recorded run fails when one of them is not reproduced", flight_feed.replay_all() == 1)
    os.remove(os.path.join(flight_feed.DIR, "lie.json"))
    check("and passes when all are", flight_feed.replay_all() == 0)
    shutil.rmtree(top, ignore_errors=True)
    print("ALL FLIGHT FEED ORACLE CHECKPOINTS PASS" if ok else "FLIGHT FEED ORACLE: FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
