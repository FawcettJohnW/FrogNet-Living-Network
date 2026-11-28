#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
################################################################
"""admin_state_tier.py -- [A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] between machines: a Role's Admin makes one write,
and each machine that hosts a memory of the Role keeps its own cell there at the newest setting among the Role's
memories. Nothing is sent to any machine: the held reads the ends already hold are what moves it.

John's statement of work "Opportunistic Admin State Propagation", 28 Nov 2026 (core/channel_setting.py has his words).
The rules alone, on stand-in stores, are core/test_memory_host_keeps_newest_setting_oracle.py. Here the machines are
network namespaces, each with a node's own daemon, proxy, api.php and store (simulation/wire_between_machines_tier.py),
and the Admin's command is the one typed on a node (core/channel_admin.py set).

    --run flat    one segment, Seattle5, Seattle3B, New-York-1. The Role units has a memory on Seattle5
                  (unitsHost.alpha) and one on Seattle3B (unitsHost.bravo); New-York-1 hosts none.
                    1  one write by the Admin, from New-York-1: every hosting machine's own cell holds it, same stamp
                    2  a write made between a machine's read and its next held read is not missed
                    3  Seattle3B leaves; three writes; it returns and takes the last, with that write's stamp
                    4  a setting read again, and an older cell written late, change nothing
                    5  the memory unitsHost.bravo moves to New-York-1 (the merge rewrites the hosts files): New-York-1
                       writes its own first; then one more write by the Admin reaches both hosts
    --run split   the chain A - B - C. units has a memory on A and one on C. B leaves: A and C are apart, each with
                  its own ControlRam. An Admin on each side writes; B returns, the merge runs, both converge on the
                  setting stamped later.

It prints the report John asked for: each machine's own cell (the setting and its stamp) at each point.

  python3 simulation/admin_state_tier.py --run flat|split|all [--told auto] [--keep]
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wire_between_machines_tier as W  # noqa: E402
import roles_exercise_tier as R  # noqa: E402

BUILD = "admin-state-tier-v1-20261128a"
ROLE = "units"
REPORT = []                                               # the lines of the run report


def say(line=""):
    REPORT.append(line)
    print(line, flush=True)


def cell_of(m, mem):
    """Machine m's own cell of the Role's setting in the memory `mem`, read from m's own store (its api.php, not
    through any proxy: it is there whether or not the machine's daemon and proxy are running)."""
    return R.on(m, "import urllib.request, urllib.parse, frognet_tuples as T\nfrom core import channel_setting as C\n"
                   "u = 'http://127.0.0.1:8080/api.php?entity=sensors&action=values&parse=1&SensorType=channel&SensorName=' + urllib.parse.quote(T.var_name('setting', %r))\n"
                   "rows = json.loads(urllib.request.urlopen(u, timeout=30).read()).get('rows') or []\n"
                   "own, new = C._own_cell(rows, %r, %r), C._newest(rows, %r, %r)\n"
                   "print('@@ ' + json.dumps({'own': own, 'newest': new, 'cells': len(rows)}))" % (ROLE, ROLE, mem, ROLE, mem))


def show(v):
    return json.dumps({k: x for k, x in (v or {}).items() if k != "check"}, sort_keys=True)


def table(title, hosts, wait_for=None, wait_s=60.0):
    """The report's table: each hosting machine's own cell. With `wait_for` (a function of {machine: cell}), read again
    until it holds or wait_s passes (the tier's own wait for what the machines do by held read). Returns
    ({machine name: (setting, stamp) or None}, seconds waited)."""
    t0, got = time.time(), {}
    while True:
        got = {}
        for m, mem in hosts:
            c = cell_of(m, mem).get("own")
            got[m.name] = None if not c else (c[1], tuple(c[0]))
        if wait_for is None or wait_for(got) or time.time() - t0 > wait_s:
            break
        time.sleep(0.25)
    took = time.time() - t0
    say("")
    say("  %s" % title)
    say("  %-12s %-20s %-64s %s" % ("machine", "its memory", "its own cell: the setting", "stamp (database time, cell id, memory)"))
    for m, mem in hosts:
        c = got[m.name]
        say("  %-12s %-20s %-64s %s" % (m.name, mem, show(c[0]) if c else "(no cell)", list(c[1]) if c else ""))
    return got, took


def same(driver=None, number=None):
    def f(got):
        cs = list(got.values())
        return (all(c is not None for c in cs) and len({c[1] for c in cs}) == 1 and len({show(c[0]) for c in cs}) == 1
                and (driver is None or cs[0][0].get("driver") == driver))
    return f


def set_units(m, *words):
    """The Admin's command on machine m. Returns (exit code, its last line, the setting's number or None)."""
    rc, out = R.admin(m, "set", ROLE, *words)
    last = (out.strip().splitlines() or [""])[-1]
    return rc, last, out


def place(net, machines, where, why):
    """The Role's memories are where `where` says ({memory: machine}); the merge runs and rewrites every hosts file."""
    W.MORE_MEMORIES.clear()
    W.MORE_MEMORIES.update(where)
    W.the_merge(net, machines, [m for m in machines if getattr(m, "away", False) is False], why)


def said_since(m, marks, pattern):
    out = []
    for f, at in ((m.daemon_log, marks[m.name][0]), (m.proxy_log, marks[m.name][1])):
        out += [l for l in open(f, errors="replace").read()[at:].splitlines() if pattern in l]
    return out


def mark(machines):
    return {m.name: (os.path.getsize(m.daemon_log), os.path.getsize(m.proxy_log)) for m in machines}


def leave(net, machines, m):
    gone = m.stop_wire()
    m.away = True
    time.sleep(1.0)
    W.the_merge(net, machines, [o for o in machines if not o.away], "%s left" % m.name)
    return gone


def come_back(net, machines, m, start):
    import shutil
    m.block, m.system = [m], None
    W.write_hosts(m, W.hosts_text(m, roles=False))
    for name in ("daemon.log", "proxy.log"):
        old = os.path.join(m.dir, name)
        if os.path.exists(old):
            shutil.copyfile(old, old + ".before-it-left")
    m.start_wire(start)
    up = m.ask(None, wait_s=60)
    t_end, ready = time.time() + 60, False
    while not ready and time.time() < t_end:
        ready = m.ask("req", target=m.ip, method="GET", path=W.RPATH % ("none", 1)).get("status") == 200
        time.sleep(0.3)
    heard = W.wait_daemons([m], start)
    m.away = False
    W.the_merge(net, machines, [o for o in machines if not o.away], "%s returned" % m.name)
    return bool(up.get("ready")) and ready and all(heard.values())


def run_flat(a, check):
    net, machines, by, tmp = R.sites_up(a, check, elect=False)
    for m in machines:
        m.away = False
    s5, s3b, ny1 = by["Seattle5"], by["Seattle3B"], by["New-York-1"]
    place(net, machines, {"unitsHost.alpha": s5, "unitsHost.bravo": s3b}, "the Role units has a memory on Seattle5 and one on Seattle3B")
    hosts = [(s5, "unitsHost.alpha"), (s3b, "unitsHost.bravo")]
    say("== %s, run flat: %s. The Role units: unitsHost.alpha on Seattle5, unitsHost.bravo on Seattle3B." % (BUILD, ", ".join("%s %s" % (m.name, m.ip) for m in machines)))
    table("0. before any write", hosts)

    # 1 ------------------------------------------------------------------------------------------------ one write
    marks = mark(machines)
    t0 = time.time()
    rc, last, out = set_units(ny1, "--protocol", "chorus")
    check(rc == 0, "1. the Admin on New-York-1 (which hosts no memory of the Role) ran `set units --protocol chorus`: %s" % last[:200])
    wrote = [l for l in out.splitlines() if "[A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1]" in l and "one write, into" in l]
    check(len(wrote) == 1, "1. it made ONE write, into one memory: %s" % (wrote[0].split("V1] ", 1)[-1][:150] if wrote else out[-300:]))
    got, took = table("1. after one write by the Admin on New-York-1 (set units --protocol chorus)", hosts, same("chorus"))
    check(same("chorus")(got), "1. each machine that hosts a memory of the Role has the setting in its own cell, with the same stamp (%.1f s after the command began)" % (time.time() - t0))
    kept = {m.name: said_since(m, marks, "[A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] units: this machine's own cell") for m in machines}
    check(kept["Seattle3B"] and not kept["New-York-1"],
          "1. Seattle3B, which the Admin did not write to, wrote its own cell itself; New-York-1 hosts no memory and wrote none (lines: %s)"
          % {k: len(v) for k, v in kept.items()})

    # 2 ---------------------------------------------------------------------------- the read, a write, the held read
    flag = os.path.join(tmp, "written")
    prog = ("import frognet_held as H, frognet_tuples as T\nfrom core import channel_setting as C\n"
            "name = T.var_name('setting', %r)\n"
            "rows = H.wait_change('channel', 'unitsHost.alpha', None, name=name, wait_s=30)\n"                # the read
            "first = C._newest(rows, %r, 'unitsHost.alpha')\n"
            "open(%r, 'w').write('read')\n"
            "while open(%r).read() != 'written':\n    time.sleep(0.05)\n"                                       # the Admin writes now
            "t0 = time.time()\n"
            "rows = H.wait_change('channel', 'unitsHost.alpha', H.signature(rows), name=name, wait_s=30)\n"    # the held read, taken after the write
            "print('@@ ' + json.dumps({'first': first, 'then': C._newest(rows, %r, 'unitsHost.alpha'), 'took': time.time() - t0}))"
            % (ROLE, ROLE, flag + ".read", flag, ROLE))
    open(flag, "w").write("")
    import threading
    box = {}
    th = threading.Thread(target=lambda: box.update(R.on(s3b, prog, wait_s=120)))
    th.start()
    t_end = time.time() + 60
    while not os.path.exists(flag + ".read") and time.time() < t_end:
        time.sleep(0.05)
    rc, last, out = set_units(s5, "--protocol", "tcp")                # written after the program's read and before its held read
    open(flag, "w").write("written")
    th.join(120)
    first, then = (box.get("first") or [None, {}])[1], (box.get("then") or [None, {}])[1]
    check(rc == 0 and first.get("driver") == "chorus" and then.get("driver") == "tcp" and box.get("took", 99) < 5.0,
          "2. a program on Seattle3B read the setting (chorus); the Admin then wrote tcp; the program's held read, taken AFTER that write "
          "with what it had read, returned in %.2f s with tcp: a write between the read and the held read is not missed (%s)"
          % (box.get("took", -1), box.get("error", "")[:200] if "error" in box else "ok"))
    got, took = table("2. after the Admin on Seattle5 wrote tcp", hosts, same("tcp"))
    check(same("tcp")(got), "2. both hosting machines hold tcp, same stamp")

    # 3 --------------------------------------------------------------------- a machine away for three writes, and back
    gone = leave(net, machines, s3b)
    check(len(gone) >= 2, "3. Seattle3B is killed where it stands and the merge runs without it")
    for words in (("--protocol", "chorus"), ("--protocol", "openqasm"), ("--seal",)):
        rc, last, out = set_units(s5, *words, "--wait", "20")
        check(rc == 0, "3. while Seattle3B is away, the Admin on Seattle5: set units %s: %s" % (" ".join(words), last[:140]))
    got, took = table("3a. Seattle3B away, after three writes (its store still holds what it had)", hosts)
    newest = got["Seattle5"]
    check(newest and got["Seattle3B"] and got["Seattle3B"][0].get("driver") == "tcp" and newest[1] > got["Seattle3B"][1] and newest[0].get("number"),
          "3. Seattle5's own cell holds the third write (sealed); Seattle3B's store holds tcp, stamped earlier")
    marks = mark([s5, ny1])
    back = come_back(net, machines, s3b, R.START)
    check(back, "3. Seattle3B is back and the merge ran")
    want = lambda g: g["Seattle3B"] is not None and g["Seattle3B"][1] == newest[1] and show(g["Seattle3B"][0]) == show(newest[0])
    got, took = table("3b. after Seattle3B reconnected", hosts, want)
    check(want(got), "3. back, Seattle3B took the LAST of the three writes, with that write's stamp, %.1f s after the merge; the two before it were not replayed" % took)
    check(got["Seattle5"] == newest, "3. Seattle5 did not go back to the setting Seattle3B returned with")

    # 4 ------------------------------------------------------------------------- read again; an older cell written late
    before = {m.name: len(said_since(m, {m.name: (0, 0)}, "this machine's own cell")) for m in (s5, s3b)}
    # written into Seattle3B's store itself, as from New-York-1 (the Role is sealed by now, and this is not a member's
    # sealed write: it is a cell that is simply there, with an old stamp, as one left by a machine long gone would be)
    old = R.on(s3b, "import urllib.request, frognet_tuples as T\n"
                    "body = json.dumps({'SensorType': 'channel', 'SensorName': T.var_name('setting', %r), 'SensorAddress': %r,\n"
                    "                   'jsonData': {'driver': 'tcp', 'stamp': [1, 1, 'unitshost.alpha']}}).encode()\n"
                    "q = urllib.request.Request('http://127.0.0.1:8080/api.php?entity=sensor_data&action=upsert_by_name', data=body, headers={'Content-Type': 'application/json'})\n"
                    "print('@@ ' + json.dumps({'ok': bool(json.loads(urllib.request.urlopen(q, timeout=30).read()).get('ok'))}))" % (ROLE, ny1.ip))
    time.sleep(3.0)                                                   # the holds on unitsHost.bravo have fired by now, if they are going to
    got, took = table("4. after an OLD setting (tcp, stamped [1, 1, unitshost.alpha]) was written late into unitsHost.bravo, as from New-York-1", hosts)
    after = {m.name: len(said_since(m, {m.name: (0, 0)}, "this machine's own cell")) for m in (s5, s3b)}
    check(old.get("ok") and got["Seattle5"] == newest and got["Seattle3B"] is not None and got["Seattle3B"][1] == newest[1] and after == before,
          "4. an older cell written late into a memory replaced nothing: both machines' own cells are as they were, and neither wrote (%s)" % (old if not old.get("ok") else after))

    # 5 ------------------------------------------------------------------------------------------- the memory moves
    marks = mark(machines)
    place(net, machines, {"unitsHost.alpha": s5, "unitsHost.bravo": ny1}, "the memory unitsHost.bravo moved from Seattle3B to New-York-1")
    hosts = [(s5, "unitsHost.alpha"), (ny1, "unitsHost.bravo")]
    want = lambda g: g["New-York-1"] is not None and g["New-York-1"][1] == newest[1]
    got, took = table("5a. after unitsHost.bravo moved to New-York-1 (no Admin wrote)", hosts, want)
    check(want(got) and show(got["New-York-1"][0]) == show(newest[0]),
          "5. New-York-1, which now hosts unitsHost.bravo, wrote its own cell there from what it held, with the setting's own stamp, %.1f s after the merge" % took)
    rc, last, out = set_units(s3b, "--new-key", "--wait", "30")
    check(rc == 0, "5. after the move, the Admin on Seattle3B: set units --new-key: %s" % last[:160])
    want = lambda g: all(c is not None for c in g.values()) and len({c[1] for c in g.values()}) == 1 and g["Seattle5"][1] > newest[1]
    got, took = table("5b. after one more write by the Admin, on Seattle3B (set units --new-key)", hosts, want)
    check(want(got) and show(got["Seattle5"][0]) == show(got["New-York-1"][0]),
          "5. both machines that host a memory now hold the new key's setting, same stamp, newer than the one before")
    return machines


def run_split(a, check):
    net, machines, by, tmp = R.sites_up(a, check, key="topo_chain_3", elect=False)
    for m in machines:
        m.away = False
    A, B, C = by["A"], by["B"], by["C"]
    place(net, machines, {"unitsHost.alpha": A, "unitsHost.charlie": C}, "the Role units has a memory on A and one on C")
    hosts = [(A, "unitsHost.alpha"), (C, "unitsHost.charlie")]
    say("")
    say("== %s, run split: the chain A (%s) - B (%s) - C (%s). The Role units: unitsHost.alpha on A, unitsHost.charlie on C." % (BUILD, A.ip, B.ip, C.ip))
    rc, last, out = set_units(B, *a.whole.split())
    check(rc == 0, "the Admin on B: set units %s: %s" % (a.whole, last[:160]))
    got, took = table("0. whole: after the Admin on B wrote (set units %s)" % a.whole, hosts, same())
    check(same()(got), "whole, A and C each hold it in their own cell, same stamp")
    whole = got["A"]
    gone = leave(net, machines, B)
    blocks = sorted("+".join(o.name for o in m.block) for m in (A, C))
    check(len(gone) >= 2 and blocks == ["A", "C"], "B is killed where it stands; the merge ran: A and C are apart, each alone (%s)" % blocks)
    wa, wc = a.side_a.split(), a.side_c.split()
    if wa:
        rc, last, out = set_units(A, *wa, "--wait", "20")
        check(rc == 0, "apart, the Admin on A's side: set units %s: %s" % (a.side_a, last[:160]))
    else:
        say("  apart, no Admin writes on A's side: A keeps running the setting it had")
    time.sleep(2.1)                                                   # the two sides' writes are in different database seconds
    if not wc:
        back = come_back(net, machines, B, R.START)
        check(back and all(len(m.block) == 3 for m in machines), "no Admin wrote while they were apart. B is back and the merge ran: every machine knows all three")
        rc, last, out = set_units(B, *a.after.split(), "--wait", "40")
        check(rc == 0, "merged, the Admin on B: set units %s: %s" % (a.after, last[:200]))
        want = lambda g: all(c is not None for c in g.values()) and len({c[1] for c in g.values()}) == 1 and g["A"][1] > whole[1]
        got, took = table("1. merged, after the Admin on B wrote (set units %s)" % a.after, hosts, want)
        check(want(got), "merged, A and C each took the write made after the merge, same stamp")
        return machines
    rc, last, out = set_units(C, *wc, "--wait", "20")
    check(rc == 0, "apart, the Admin on C's side, later: set units %s: %s" % (a.side_c, last[:160]))
    got, took = table("1. apart: each side after its own Admin's write", hosts,
                      lambda g: g["A"] and g["C"] and g["A"][1] >= whole[1] and g["C"][1] > g["A"][1])
    check(got["A"] and got["C"] and got["C"][1] > got["A"][1] >= whole[1] and show(got["A"][0]) != show(got["C"][0]),
          "apart, A holds its side's setting and C holds its side's; C's is stamped later")
    later = got["C"]
    back = come_back(net, machines, B, R.START)
    check(back and all(len(m.block) == 3 for m in machines), "B is back and the merge ran: every machine knows all three")
    want = lambda g: g["A"] is not None and g["A"][1] == later[1]
    got, took = table("2. merged", hosts, want)
    check(want(got) and show(got["A"][0]) == show(later[0]) and got["C"] == later,
          "merged, A took the setting stamped later (C's side's), with its stamp, %.1f s after the merge; C kept it" % took)
    return machines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="all", choices=["flat", "split", "all"])
    ap.add_argument("--links", default="none")
    ap.add_argument("--told", default="auto", help="what every machine's transport file says; `auto` is what John's nodes say")
    ap.add_argument("--report", default="", help="write the run report to this file")
    ap.add_argument("--whole", default="--protocol chorus", help="run split: what the Admin sets before the split")
    ap.add_argument("--after", default="--protocol openqasm", help="run split with no write on either side: what the Admin sets after the merge")
    ap.add_argument("--side-a", default="--protocol tcp", help="run split: what the Admin on A's side sets while the sides are apart")
    ap.add_argument("--side-c", default="--protocol openqasm", help="run split: what the Admin on C's side sets, later")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    R.START = a.told
    ok = True

    def check(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        say("  [%s] %s" % ("PASS" if cond else "FAIL", msg))

    need = W.missing()
    if need:
        print("RESULT FAIL: this tier needs " + "; ".join(need)); return 1
    for run in (("flat", "split") if a.run == "all" else (a.run,)):
        machines = []
        try:
            machines = {"flat": run_flat, "split": run_split}[run](a, check)
        finally:
            if machines and not a.keep:
                W.tear_down(machines)
    say("")
    say("RESULT %s" % ("PASS" if ok else "FAIL"))
    if a.report:
        open(a.report, "w").write("\n".join(REPORT) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
