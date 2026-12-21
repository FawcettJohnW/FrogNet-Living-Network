#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
"""[WHAT_HAPPENED_CAN_BE_RUN_AGAIN_FROM_THE_LOGS_V1] Runs a scenario scenario_from_logs.py wrote, on one machine: a RAM host,
each claimant of the run behind a link as slow as its own was (half its measured round trip each way), the run's
tickets, and what happened to it at the time it happened: a claimant's session ended, the memory replaced.

    python3 scenario_from_logs.py --scenario LOGS... > scenario.json
    SARA=/path/to/Sara_distclaim python3 replay_scenario.py scenario.json [--tickets N] [--out DIR]

Every participant's log is kept in DIR (default /tmp/replay-<run>); its last lines say the verdict and how to read
what happened in the replay beside what happened on the nodes. What this does not run again: a RAM that moved to
another machine is run as its RAM host ended and another, empty, answering at the same address (to a participant
both are a memory that replaced the one it was on); and a machine's own load.
"""
import json, os, re, signal, subprocess, sys, threading, time
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPT = os.path.abspath(os.path.join(W, "..", "..", "..", ".."))
PATHS = [W, W + "/lib", W + "/harness", os.environ.get("SARA", ""), OPT + "/frognet_semantic/simulation", OPT + "/fdf/src/fdf-source/fdf/lib/python", OPT + "/fdf/lib/python", OPT + "/frognet_semantic/core"]
sys.path[:0] = PATHS
import slowlink

def main():
    a = sys.argv[1:]
    if not a: raise SystemExit(__doc__)
    sc = json.load(open(a[0])); opt = lambda o, d: a[a.index(o) + 1] if o in a else d
    tickets = int(opt("--tickets", sc["tickets"])); out = opt("--out", "/tmp/replay-" + sc["run"]); os.makedirs(out, exist_ok=True)
    P = int(opt("--port", 61911)); env = dict(os.environ, PYTHONPATH=":".join(PATHS), FROGNET_RECORDS=out); race = W + "/harness/race.py"   # every participant's record beside its log
    def ram_host(n):
        r = subprocess.Popen([W + "/bin/worldshepherd-ram", "--listen", "127.0.0.1:%d" % P, "--api", "/FawcettInnovations.RINA.ram_interface.php"], stdout=subprocess.DEVNULL, stderr=open("%s/ram-host-%d.log" % (out, n), "w"))
        time.sleep(1); return r
    rams = [ram_host(1)]
    def behind(name, rtt_ms):
        r = slowlink.Relay(("127.0.0.1", P), slowlink.Link(latency_ms=(rtt_ms or 0.0) / 2.0, jitter_ms=0.0, rate_Bps=12_500_000), name=name)
        return r, ("%s:%d" % (r.addr[0], r.addr[1]) if hasattr(r, "addr") else "127.0.0.1:%d" % r.port)
    relays, procs, names = {}, [], {}
    for w, c in sorted(sc["claimants"].items()):
        short = re.sub(r"-[0-9a-f]{12}$", "", w); relays[w], at = behind(short, c.get("rtt_ms")); names[w] = short
        procs.append(subprocess.Popen([sys.executable, race, "claimant", at, "--name", short], env=env, stdout=open("%s/claimant-%s.log" % (out, short), "w"), stderr=subprocess.STDOUT))
        print("replay: claimant %s behind a link of %s ms there and back" % (short, c.get("rtt_ms")), flush=True)
    time.sleep(4)
    crelay, cat = behind("controller", float(sc.get("controller_rtt_ms") or 0.0))
    began = time.time()
    def at(s, what):
        def run():
            time.sleep(max(0.0, began + s - time.time())); what()
        threading.Thread(target=run, daemon=True).start()
    cut_once = set()
    for e in sc["events"]:
        if e["what"] == "session-ended" and e["who"] in relays and e["who"] not in cut_once and e["at_s"] >= 0 and not any(abs(e["at_s"] - m) < 2 for m in sc["memory_replaced_at_s"]):
            cut_once.add(e["who"]); r = relays[e["who"]]
            def cut(r=r, e=e):
                print("replay: +%.1f s: %s's session ended" % (time.time() - began, names[e["who"]]), flush=True); r.cut(); time.sleep(0.5); r.restore()
            at(e["at_s"], cut)
    for m in sc["memory_replaced_at_s"]:
        def replace():
            print("replay: +%.1f s: the RAM host ended and another, empty, answers at its address" % (time.time() - began), flush=True)
            rams[-1].kill(); rams[-1].wait(); rams.append(ram_host(len(rams) + 1))
        at(max(0.0, m), replace)
    cmd = [sys.executable, race, "controller", cat, "--claimants", str(len(sc["claimants"])), "--tickets", str(tickets), "--store", "memory"]
    if sc.get("work_ms"): cmd += ["--work-ms", str(sc["work_ms"])]
    if sc.get("lot"): cmd += ["--lot", str(sc["lot"])]
    log = open(out + "/controller.log", "w")
    c = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT)
    try: rc = c.wait(float(opt("--within", 1800)))
    except subprocess.TimeoutExpired: rc = None; c.kill()
    time.sleep(1)
    for p in procs + rams:
        try: p.kill()
        except OSError: pass
    text = open(out + "/controller.log", errors="replace").read()
    v = re.search(r'"verdict": "([^"]*)"', text)
    print("replay: %s; on the nodes it was: %s" % ("verdict " + v.group(1) if v else "NOT FINISHED within its time" if rc is None else "no verdict (the controller ended with %s)" % rc, sc.get("verdict") or "not in the logs given"))
    print("replay: what happened in it:  python3 %s/harness/scenario_from_logs.py %s/*.log" % (W, out))
    os._exit(0 if v and v.group(1).startswith("PASS") else 1)

if __name__ == "__main__":
    main()
