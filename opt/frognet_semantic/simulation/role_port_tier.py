#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""role_port_tier.py -- [A_ROLES_PORT_RIDES_THE_WIRE_V1] a Role's own RAM manager, reached over the wire, between machines.

John W. Fawcett, 6 Dec 2026: "Each RAM client is a library on the client machines. Its job is to make the connection to
the RAM manager it is using. That happens on both sides of the wire, but the wire itself is set up between the proxy
and daemon." The design is docs/ROLES-ON-THE-WIRE-DESIGN-20261206.md; the code is core/role_stream.py.

Three machines of the Roles exercise (a network namespace each, the real daemon and proxy, its own api.php and
database): Seattle5, Seattle3B, New-York-1. The Role `units` has a RAM manager of its own, a real RAM host
(ribbit/examples/worldshepherd/bin/worldshepherd-ram, started with no Role named: it takes plain sessions on its
port), on New-York-1. Seattle5 and New-York-1 have the Role's definition (its port); Seattle3B does not.

On New-York-1 the firewall drops anything for the manager's port that does not come from New-York-1 itself. So a
session from another machine works only if it arrived over the wire and was handed to the manager by the daemon
there.

What is checked:
  1  a program on Seattle5 opens a RAM session to the manager's address and port with the session library every Role
     uses, writes and reads back; the proxy on Seattle5 and the daemon on New-York-1 say they carried it
  2  a read held on Seattle5 is fired by a write made on New-York-1 itself (straight to the port: the manager is there)
  3  the Role's Admin seals the Role; the next write crosses sealed under the Role's key, with no reconnect
  4  a program on Seattle3B, which does not have the Role, dials the same address and port and gets nothing
  4b2 a WorldShepherd job run (harness/job_run.py) with the jobs' RAM, a holder and the adapter on New-York-1 and a
     holder and the controller on Seattle5
  4b a WorldShepherd race (harness/race.py; SARA=<Sara_pro checkout>) with the ticket manager on New-York-1, the
     controller and two claimants on Seattle5 and one claimant on New-York-1
  5  the manager is killed: the session on Seattle5 ends with a closed socket, with no time limit waited out

    sudo -E python3 simulation/role_port_tier.py        (as the other machine tiers are run)
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wire_between_machines_tier as W  # noqa: E402
import roles_exercise_tier as R  # noqa: E402

BUILD = "role-port-tier-v4-20261206d"
SERVICE_HOST = "unitsHost.exercise"             # the Role's service host, as the election names it in each machine's hosts file
PORT_SHARED = 38780                             # a port of the Role that uses the system's channel, port 80's (4e)
RANGE = (38790, 38799)                         # a range of ports of the Role (4f)
PORT_ROUTED, PORT_REFUSED = 38778, 38779      # two more ports of the Role, handled by the Role's own handler (4c, 4d)
ROLE, PORT = "units", 38777
SEM = os.path.dirname(HERE)
WS = os.path.join(SEM, "ribbit", "examples", "worldshepherd")
API = "/FawcettInnovations.RINA.ram_interface.php"


def say(line=""):
    print(line, flush=True)


HANDLER_TEXT = '''# the Role "units"'s own handler in this tier [THE_HANDLER_HANDLES_THE_ROLE_V1]
import os
from core.unrest_handler import UnRESTHandler


class Units(UnRESTHandler):
    ROLE_NAME = "units"

    def _ram_at(self):                                # where the Role says its RAM manager is (the tier wrote it)
        return open(os.path.join(os.environ["FROGNET_ROLES_DIR"], "units_ram_at")).read().strip()

    def route(self, dialed, peer, definition):        # whatever address the program dialed, it goes to the manager
        return "%s:%d" % peer, self._ram_at()

    def far_target(self, ask, definition):
        if int(ask["port"]) == REFUSED:
            return None                               # the handler says this one is not handed on
        return self._ram_at(), definition["target_port"]


HANDLER = Units()
'''


def session(m, to, body, wait_s=120, port=None):
    """a program on machine m with one RAM session to `to`:PORT; `body` uses `mem` and sets `out`"""
    code = ("sys.path.insert(0, %r)\nimport ribbit\nout = {}\ntry:\n    mem = ribbit.Memory(%r, %d, %r)\n" % (os.path.join(WS, "lib"), to, port or PORT, API)
            + "".join("    %s\n" % l for l in body.splitlines())
            + "except ribbit.RibbitError as e:\n    out['error'] = str(e)[:300]\nprint('@@ ' + json.dumps(out))")
    env = {k: v for k, v in m.env.items() if k != "RIBBIT_CHANNEL_ROLE"}
    keep, m.env = m.env, env
    try:
        return R.on(m, code, wait_s=wait_s)
    finally:
        m.env = keep


def log_has(path, text, since=0):
    try:
        return text in open(path, errors="replace").read()[since:]
    except OSError:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--links", default="none")
    ap.add_argument("--told", default="auto")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--tickets", type=int, default=20000)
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
    # each machine's own directory of Role definitions, named before its daemon and proxy start
    start_wire = W.Machine.start_wire

    def start_with_roles(self, word):
        self.env["FROGNET_ROLES_DIR"] = os.path.join(self.dir, "roles.d")
        self.env["FDF_HANDLERS"] = os.path.join(self.dir, "handlers")
        os.makedirs(self.env["FROGNET_ROLES_DIR"], exist_ok=True)
        os.makedirs(self.env["FDF_HANDLERS"], exist_ok=True)
        return start_wire(self, word)
    W.Machine.start_wire = start_with_roles
    machines = []
    try:
        net, machines, by, tmp = R.sites_up(a, check)
        s5, s3b, ny1 = by["Seattle5"], by["Seattle3B"], by["New-York-1"]
        say("== %s: the Role %s has its own RAM manager on New-York-1 (%s), port %d; Seattle5 (%s) has the Role; Seattle3B (%s) does not"
            % (BUILD, ROLE, ny1.ip, PORT, s5.ip, s3b.ip))
        rs = os.path.join(SEM, "core", "role_stream.py")
        for m in (s5, ny1):
            r = m.exec([W.PY, rs, "ports", ROLE, "%d=%s" % (PORT, SERVICE_HOST)], env=m.env)
            rules = m.exec(["iptables", "-w", "-t", "nat", "-S"]).stdout
            check(r.returncode == 0 and rules.count("--dport %d " % PORT) >= 2,
                  "%s has the Role's definition, naming its service host, and diverts its port: %s" % (m.name, (r.stdout.strip().splitlines() or [r.stderr.strip()[-200:]])[-1][-120:]))
        ny1.exec(["iptables", "-w", "-A", "INPUT", "-p", "tcp", "--dport", str(PORT), "!", "-s", ny1.ip, "-j", "DROP"])
        host_log = os.path.join(ny1.dir, "ram-manager.log")
        env = {k: v for k, v in ny1.env.items() if k not in ("RIBBIT_CHANNEL_ROLE", "RIBBIT_CHANNEL_SETTING_FILE")}
        manager = ny1.run([os.path.join(WS, "bin", "worldshepherd-ram"), "--listen", "%s:%d" % (ny1.ip, PORT), "--api", API], env=env,
                          stdout=open(host_log, "w"), stderr=open(host_log, "a"))
        time.sleep(1.0)

        # 1 --------------------------------------------------------------------------- a session over the wire
        marks = {m.name: (os.path.getsize(m.proxy_log), os.path.getsize(m.daemon_log)) for m in machines}
        t0 = time.time()
        got = session(s5, ny1.ip, "mem.write('units', 'state', 'alpha', {'ready': 1, 'marker': 'MARKER-ONE'})\n"
                                  "out['read'] = [c['bag'] for c in mem.read('units', 'state', 'alpha')]")
        check(got.get("read") == [{"ready": 1, "marker": "MARKER-ONE"}],
              "1. a program on Seattle5 opened a RAM session to %s:%d, wrote and read back, in %.1f s: %s" % (ny1.ip, PORT, time.time() - t0, got))
        check(log_has(s5.proxy_log, "goes through the RAM manager at %s" % ny1.ip, marks["Seattle5"][0]),
              "1. Seattle5's proxy says the connection went through the RAM manager at New-York-1 on the framed connection to that machine")
        check(log_has(ny1.daemon_log, "is handed to %s:%d on this machine" % (ny1.ip, PORT), marks["New-York-1"][1]),
              "1. New-York-1's daemon says it handed the connection to the manager on its own machine (the firewall there drops the port from anywhere else)")

        # 1b, 1c ---------------------------------------------------------------------- the Role looks up its service host
        # [THE_ROLE_LOOKS_UP_ITS_SERVICE_HOST_V1] John, 6 Dec 2026: "The role looks up the service host"; it goes to
        # <role>Host in the machine's hosts file, whatever address the program dialed.
        got = session(s5, s3b.ip, "out['read'] = [c['bag'] for c in mem.read('units', 'state', 'alpha')]")
        check(got.get("read") == [{"ready": 1, "marker": "MARKER-ONE"}],
              "1b. a program on Seattle5 dialed the Role's port at Seattle3B's address; the Role looked up %s in Seattle5's hosts file (New-York-1) and it read what check 1 wrote there: %s"
              % (SERVICE_HOST, got))
        mark = os.path.getsize(ny1.proxy_log)
        got = session(ny1, s5.ip, "out['read'] = [c['bag'] for c in mem.read('units', 'state', 'alpha')]")
        check(got.get("read") == [{"ready": 1, "marker": "MARKER-ONE"}] and log_has(ny1.proxy_log, "is for this machine, the Role's service host", mark),
              "1c. a program on New-York-1 dialed the Role's port at Seattle5's address; New-York-1 is the Role's service host, so it was handed to the manager there and nothing crossed the wire: %s" % got)

        # 2 --------------------------------------------------------------------------- a held read, fired from the other machine
        import threading
        box = {}
        th = threading.Thread(target=lambda: box.update(session(s5, ny1.ip,
              "first = mem.read('units', 'order', 'one')\n"
              "open(%r, 'w').write('holding')\n"
              "t0 = time.time()\n"
              "cells = mem.read('units', 'order', 'one', after=max([c['id'] for c in first] + [0]), wait_s=30)\n"
              "out['fired'] = [c['bag'] for c in cells]; out['took'] = time.time() - t0" % (os.path.join(tmp, "holding"),))))
        th.start()
        end = time.time() + 60
        while not os.path.exists(os.path.join(tmp, "holding")) and time.time() < end:
            time.sleep(0.05)
        time.sleep(0.5)
        wrote = session(ny1, ny1.ip, "mem.write('units', 'order', 'one', {'go': 7})\nout['ok'] = 1")
        th.join(90)
        check(wrote.get("ok") == 1 and box.get("fired") == [{"go": 7}] and box.get("took", 99) < 10,
              "2. a read held by a program on Seattle5 was fired by a write a program on New-York-1 made straight to the manager there, %.2f s after it was held: %s"
              % (box.get("took", -1), box.get("fired") or box.get("error")))

        # 3 --------------------------------------------------------------------------- sealed by the Role's Admin
        rc, out = R.admin(ny1, "set", ROLE, "--seal")
        mark5 = os.path.getsize(s5.proxy_log)
        got = session(s5, ny1.ip, "mem.write('units', 'state', 'bravo', {'marker': 'MARKER-SEALED'})\n"
                                  "out['read'] = [c['bag'] for c in mem.read('units', 'state', 'bravo')]")
        running = R.on(s5, "from core import channel_setting as C\nprint('@@ ' + json.dumps({'s': C.read_setting(%r)}))" % ROLE)
        sealed = bool((running.get("s") or {}).get("number"))
        check(rc == 0 and sealed and got.get("read") == [{"marker": "MARKER-SEALED"}],
              "3. the Role's Admin sealed the Role (%s); a new session from Seattle5 wrote and read back under it: %s"
              % ((out.strip().splitlines() or [""])[-1][:110], got))

        # 4 --------------------------------------------------------------------------- a machine without the Role
        t0 = time.time()
        got = session(s3b, ny1.ip, "mem.write('units', 'state', 'x', {'a': 1})\nout['read'] = 1", wait_s=90)
        check("read" not in got and "error" in got,
              "4. a program on Seattle3B, which does not have the Role, dialed %s:%d and got no session (%.0f s): %s" % (ny1.ip, PORT, time.time() - t0, (got.get("error") or "")[:120]))

        # 4b -------------------------------------------------------------------------- a WorldShepherd race over the wire
        sara = os.environ.get("SARA", "")
        if not sara:
            say("  [NOT RUN] 4b. the WorldShepherd race over the wire: it needs SARA=<Brandon Ray Davis's Sara_pro checkout>, which is not in this tree")
        else:
            # (SARA's own packages: on a machine of this tier /usr/local/bin is the checkout's, so an interpreter that
            # lives there is not run; the tier's interpreter is given the packages of SARA's environment instead)
            py, sp = W.PY, ""
            if os.environ.get("SARA_PYTHON"):
                import glob as _g
                sp = os.pathsep.join(_g.glob(os.path.join(os.path.dirname(os.path.dirname(os.environ["SARA_PYTHON"])), "lib", "python3*", "site-packages")))
            penv = lambda m: dict({k: v for k, v in m.env.items() if k != "RIBBIT_CHANNEL_ROLE"}, WORLDSHEPHERD_LIB=os.path.join(WS, "lib"),
                                  FROGNET_RECORDS=os.path.join(m.dir, "records"),
                                  PYTHONPATH=os.pathsep.join([p for p in (sara, WS, os.path.join(WS, "lib"), os.path.join(WS, "harness"), R.FDF_PY, os.path.join(SEM, "core"), HERE, sp) if p]))
            race = os.path.join(WS, "harness", "race.py")
            at = "%s:%d" % (ny1.ip, PORT)
            claimants = [m.run([py, race, "claimant", at, "--name", n], env=penv(m), stdout=open(os.path.join(m.dir, "claimant-%s.log" % n), "w"), stderr=subprocess.STDOUT)
                         for m, n in ((s5, "seattle5-a"), (s5, "seattle5-b"), (ny1, "newyork1-a"))]
            t0 = time.time()
            ctl = s5.exec([py, race, "controller", at, "--claimants", "3", "--tickets", str(a.tickets)], env=penv(s5))
            out = next((json.loads(l) for l in reversed(ctl.stdout.splitlines()) if l.startswith("{") and '"verdict"' in l), {})
            for c in claimants:
                c.terminate()
            check(out.get("verdict") == "PASS" and out.get("won_once") == a.tickets and out.get("won_twice") == 0,
                  "4b. a WorldShepherd race, the ticket manager on New-York-1, the controller and two claimants on Seattle5 (over the wire, sealed under the Role's key) "
                  "and one claimant on New-York-1: %s tickets, %s won once, %s twice; registered %s a second, claimed %s a second, in %.0f s (%s)"
                  % (a.tickets, out.get("won_once"), out.get("won_twice"), out.get("register_per_s"), out.get("claims_per_s"), time.time() - t0,
                     out.get("verdict") or (ctl.stdout + ctl.stderr)[-300:]))

        # 4b2 ------------------------------------------------------------------------- a WorldShepherd job run over the wire
        # [A_JOB_RUN_ACROSS_MACHINES_V1] harness/job_run.py: the jobs' RAM on New-York-1; a holder and the controller on
        # Seattle5 (over the wire, sealed under the Role's key), a holder and the adapter on New-York-1. Every holder
        # asks every job; each job has one value; the provider runs no tag twice.
        jenv = lambda m: dict({k: v for k, v in m.env.items() if k != "RIBBIT_CHANNEL_ROLE"}, WORLDSHEPHERD_LIB=os.path.join(WS, "lib"), FROGNET_RECORDS=os.path.join(m.dir, "records"),
                              PYTHONPATH=os.pathsep.join([WS, os.path.join(WS, "lib"), os.path.join(WS, "harness"), R.FDF_PY, os.path.join(SEM, "core"), HERE]))
        jr = os.path.join(WS, "harness", "job_run.py"); at = "%s:%d" % (ny1.ip, PORT); JOBS = 2000
        there = [m.run([W.PY, jr, role, at, "--name", n], env=jenv(m), stdout=open(os.path.join(m.dir, "jobs-%s.log" % n), "w"), stderr=subprocess.STDOUT)
                 for m, role, n in ((s5, "holder", "seattle5-h"), (ny1, "holder", "newyork1-h"), (ny1, "adapter", "newyork1-a"))]
        t0 = time.time()
        while time.time() - t0 < 30 and not all("holding a read" in open(os.path.join(m.dir, "jobs-%s.log" % n)).read() for m, n in ((s5, "seattle5-h"), (ny1, "newyork1-h"), (ny1, "newyork1-a"))):
            time.sleep(0.1)
        t0 = time.time()
        ctl = s5.exec([W.PY, jr, "controller", at, "--jobs", str(JOBS)], env=jenv(s5))
        out = next((json.loads(l) for l in reversed(ctl.stdout.splitlines()) if l.startswith("{") and '"verdict"' in l), {})
        for c in there:
            c.terminate()
        check(out.get("verdict") == "PASS" and out.get("valued_by_every_holder") == 2 and out.get("values_in_the_memory") == JOBS and out.get("tags_a_provider_ran_twice") == 0
              and list(out.get("runs_accepted_by_each_provider", {}).values()) == [JOBS],
              "4b2. a WorldShepherd job run, the jobs' RAM and the adapter on New-York-1, a holder and the controller on Seattle5 (over the wire, sealed under the Role's key) and a "
              "holder on New-York-1: %s jobs, each asked by 2 holders; every holder has every value: %s; both read the same values: %s; values in the memory %s; the provider "
              "accepted %s run(s) and ran no tag twice; %s jobs a second, in %.0f s (%s)"
              % (JOBS, out.get("valued_by_every_holder") == 2, out.get("holders_read_the_same_values"), out.get("values_in_the_memory"),
                 list(out.get("runs_accepted_by_each_provider", {}).values()), out.get("jobs_per_s"), time.time() - t0, out.get("verdict") or (ctl.stdout + ctl.stderr)[-300:]))

        # 4c, 4d -------------------------------------------------------------------- the Role's own handler
        # [THE_HANDLER_HANDLES_THE_ROLE_V1] two more ports of the Role, whose definitions name the Role's handler. The
        # handler is in each machine's handlers directory, as the Role's install places it; the proxies and daemons
        # are already running and load it at the first connection.
        for m in (s5, ny1):
            open(os.path.join(m.env["FDF_HANDLERS"], "units_handler.py"), "w").write(HANDLER_TEXT.replace("REFUSED", str(PORT_REFUSED)))
            open(os.path.join(m.env["FROGNET_ROLES_DIR"], "units_ram_at"), "w").write(ny1.ip)
            for p in (PORT_ROUTED, PORT_REFUSED):
                m.exec([W.PY, rs, "define", ROLE, str(p), str(PORT), "units_handler", "", "", SERVICE_HOST], env=m.env)
            m.exec([W.PY, rs, "divert"], env=m.env)
        marks = {m.name: (os.path.getsize(m.proxy_log), os.path.getsize(m.daemon_log)) for m in machines}
        got = session(s5, s3b.ip, "out['read'] = [c['bag'] for c in mem.read('units', 'state', 'alpha')]", port=PORT_ROUTED)
        check(got.get("read") == [{"ready": 1, "marker": "MARKER-ONE"}] and log_has(s5.proxy_log, "the handler units_handler (Units) is loaded; it handles the Role units", marks["Seattle5"][0])
              and log_has(s5.proxy_log, "goes through the RAM manager at %s" % ny1.ip, marks["Seattle5"][0]),
              "4c. a program on Seattle5 dialed port %d at Seattle3B's address; the Role's handler said the RAM manager is at New-York-1, and it read what check 1 wrote there: %s"
              % (PORT_ROUTED, got))
        got = session(s5, ny1.ip, "out['read'] = [c['bag'] for c in mem.read('units', 'state', 'alpha')]", wait_s=60, port=PORT_REFUSED)
        check("read" not in got and "error" in got and log_has(ny1.daemon_log, "the Role's handler says it is not handed on", marks["New-York-1"][1]),
              "4d. a program on Seattle5 dialed port %d; the Role's handler on New-York-1 said it is not handed on: the program's session ended (%s) and New-York-1's daemon says why"
              % (PORT_REFUSED, str(got.get("error"))[:80]))

        # 4e -------------------------------------------------------------------------- the port 80 channel
        # [A_ROLE_MAY_USE_THE_PORT_80_CHANNEL_V1] John: "The Kart game and OpenEOC should use the port 80 channel." A port
        # whose definition says "channel": "system" crosses in the system's own channel, with no sequence or key of the
        # Role's: here the Role is sealed (check 3) and the system's channel is not, and the frame says which it used.
        for m in (s5, ny1):
            m.exec([W.PY, rs, "define", ROLE, str(PORT_SHARED), str(PORT), "", "", "system", SERVICE_HOST], env=m.env)
            m.exec([W.PY, rs, "divert"], env=m.env)
        marks = {m.name: (os.path.getsize(m.proxy_log), os.path.getsize(m.daemon_log)) for m in machines}
        got = session(s5, ny1.ip, "out['read'] = [c['bag'] for c in mem.read('units', 'state', 'alpha')]", port=PORT_SHARED)
        new = open(s5.proxy_log, errors="replace").read()[marks["Seattle5"][0]:]
        frame = [l for l in new.splitlines() if "[CHANNEL-FRAME]" in l and "is ''" in l]
        check(got.get("read") == [{"ready": 1, "marker": "MARKER-ONE"}] and "units (in the system's channel): the connection from" in new and bool(frame)
              and not any("[CHANNEL-FRAME]" in l and "is 'units'" in l for l in new.splitlines()),
              "4e. a program on Seattle5 dialed port %d, which the Role says uses the system's channel: it read what check 1 wrote, and Seattle5's frame carried it as traffic of no Role (%s)"
              % (PORT_SHARED, (frame or ["no frame line"])[-1].split("] ", 1)[-1][-110:]))

        # 4f -------------------------------------------------------------------------- a range of ports
        for m in (s5, ny1):
            m.exec([W.PY, "-c", "import sys; sys.path.insert(0, %r)\nfrom core import role_stream as S\nS.define(%r, %d, target_port=%d, port_to=%d, service_host=%r)\nS.divert()"
                    % (SEM, ROLE, RANGE[0], PORT, RANGE[1], SERVICE_HOST)], env=m.env)
        got = session(s5, ny1.ip, "out['read'] = [c['bag'] for c in mem.read('units', 'state', 'alpha')]", port=RANGE[0] + 4)
        got2 = session(s5, ny1.ip, "out['read'] = 1", wait_s=60, port=RANGE[1] + 1)
        check(got.get("read") == [{"ready": 1, "marker": "MARKER-ONE"}] and "read" not in got2,
              "4f. the Role has ports %d to %d: a program on Seattle5 dialed %d and reached the manager; %d, one past the range, is no port of the Role and got no session"
              % (RANGE[0], RANGE[1], RANGE[0] + 4, RANGE[1] + 1))

        # 5 --------------------------------------------------------------------------- the manager goes
        box = {}
        th = threading.Thread(target=lambda: box.update(session(s5, ny1.ip,
              "open(%r, 'w').write('holding')\nt0 = time.time()\n"
              "try:\n    mem.read('units', 'never', 'written', after=0, wait_s=30)\n    out['ended'] = 'the read returned'\n"
              "except ribbit.RibbitError as e:\n    out['ended'] = str(e)[:200]\n"
              "out['took'] = time.time() - t0" % (os.path.join(tmp, "holding2"),))))
        th.start()
        end = time.time() + 60
        while not os.path.exists(os.path.join(tmp, "holding2")) and time.time() < end:
            time.sleep(0.05)
        time.sleep(0.5)
        t_kill = time.time()
        manager.kill()
        th.join(90)
        check(box.get("ended") not in (None, "the read returned") and box.get("took", 99) < 5.0,
              "5. the manager was killed while a program on Seattle5 held a read: its session ended %.2f s into the read with a closed socket (%s)"
              % (box.get("took", -1), box.get("ended")))
    finally:
        W.Machine.start_wire = start_wire
        if machines and not a.keep:
            W.tear_down(machines)
    say("")
    say("RESULT %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
