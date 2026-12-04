#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
"""[WHAT_HAPPENED_CAN_BE_RUN_AGAIN_FROM_THE_LOGS_V1] The logs of a run, from as many machines as there are, into what happened
and the scenario that runs it again.

    python3 scenario_from_logs.py LOG [LOG ...]            what happened, in order, one line each
    python3 scenario_from_logs.py --scenario LOG [...]     the scenario, as JSON, for replay_scenario.py

A LOG is a program's record: /var/log/frognet/records/<program>.<pid>.log on the machine it ran on (with no LOG
named, every record on this machine), or a terminal's output when FROGNET_RECORDS=- was set. Only its
[WS-RECORD] lines are read; a line cut short by a paste is said and skipped. Each record carries its machine's own
clock: machines whose clocks differ are said, from the order the RAM host gave their cells.
"""
import json, os, sys

def records(paths):
    out, cut = [], 0
    for path in paths:
        for line in open(path, errors="replace"):
            k = line.find("[WS-RECORD] ")
            if k < 0: continue
            try: r = json.loads(line[k + 12:])
            except ValueError: cut += 1; continue
            r["log"] = path; out.append(r)
    return sorted(out, key=lambda r: r["t"]), cut

def scenario(recs):
    """the last run in the records, as what replay_scenario.py takes"""
    runs = [r for r in recs if r["what"] == "run"]
    if not runs:
        raise SystemExit("no controller's log among these: no record says which run it was (what: run)")
    run = runs[-1]; t0 = run["t"]; name = run["run"]
    ended = [r for r in recs if r["what"] in ("verdict",) and r.get("run") == name]
    t1 = ended[-1]["t"] if ended else max(r["t"] for r in recs)
    within = [r for r in recs if t0 - 30 <= r["t"] <= t1 + 30]
    argv = run["argv"]; opt = lambda o, d: argv[argv.index(o) + 1] if o in argv else d
    claimants = {}
    for w, c in run["racers"].items():
        mine = [r for r in recs if r["who"] == w]
        att = [r for r in mine if r["what"] == "attached" and r.get("rtt_ms") is not None]
        claimants[w] = {"machine": c.get("machine"), "rtt_ms": min(r["rtt_ms"] for r in att) if att else None, "log": mine[0]["log"] if mine else None}
    events = []
    for r in within:
        at = round(r["t"] - t0, 3)
        if r["what"] == "session-ended":
            events.append({"at_s": at, "who": r["who"], "what": "session-ended", "said": r.get("said"), "holds": r.get("holds")})
        elif r["what"] == "attached" and r.get("another_memory"):
            events.append({"at_s": at, "who": r["who"], "what": "on-another-memory", "was": r.get("was"), "where": r.get("where"), "since_gone_s": r.get("since_gone_s"), "said_again": r.get("said_again")})
        elif r["what"] in ("attach-not-finished", "nothing-answers", "slow", "no-longer-waited-for", "not-a-candidate", "sits-out"):
            events.append(dict({"at_s": at, "who": r["who"], "what": r["what"]}, **{k: r[k] for k in ("said", "where", "claimant", "why", "after_s", "pause_s") if k in r}))
    moves = sorted({(e["was"], e["where"]) for e in events if e["what"] == "on-another-memory"})
    first = {}
    for e in events:
        if e["what"] == "session-ended": first.setdefault(e["who"], e["at_s"])
    replaced = sorted(e["at_s"] - (e.get("since_gone_s") or 0) for e in events if e["what"] == "on-another-memory")
    return {"run": name, "tickets": run["tickets"], "work_ms": float(opt("--work-ms", 0)), "lot": int(opt("--lot", 0)), "ram": run["ram"], "ram_host": run["ram_host"],
            "claimants": claimants, "not_recorded": sorted(w for w, c in claimants.items() if c["log"] is None),
            "memory_replaced_at_s": [round(replaced[0], 3)] if replaced else [], "ram_moves": moves,
            "verdict": ended[-1]["out"].get("verdict") if ended else None, "events": events}

def main():
    args = sys.argv[1:]; want = "--scenario" in args; paths = [a for a in args if a != "--scenario"]
    if not paths:                                         # none named: every record this machine has kept
        d = os.environ.get("FROGNET_RECORDS") or "/var/log/frognet/records"
        paths = sorted(os.path.join(d, f) for f in (os.listdir(d) if os.path.isdir(d) else []) if f.endswith(".log"))
        if not paths: raise SystemExit(__doc__ + "\nNo record is kept in %s on this machine." % d)
    recs, cut = records(paths)
    if cut: print("%d [WS-RECORD] line(s) were cut short (a paste that wrapped or ended) and are not read" % cut, file=sys.stderr)
    if want:
        print(json.dumps(scenario(recs), indent=1)); return
    t0 = recs[0]["t"] if recs else 0
    for r in recs:
        rest = {k: v for k, v in r.items() if k not in ("t", "who", "what", "log", "machines", "out")}
        print("%+10.3f  %-34s %-20s %s" % (r["t"] - t0, r["who"][:34], r["what"], json.dumps(rest, sort_keys=True)[:400]))

if __name__ == "__main__":
    main()
