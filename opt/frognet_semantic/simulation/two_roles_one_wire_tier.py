#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""two_roles_one_wire_tier.py -- [TWO_ROLES_ON_ONE_WIRE_V1] WorldShepherd and the Communicator on the same connection.

John W. Fawcett, 6 Dec 2026: "Do the Communicator alongside WorldShepherd so we see two coming together." And: "The
proxy and daemon are a single connection between machines, but they are by Role, and there can be multiples of
those."

Three simulated machines (the wire-between-machines tier's: real network namespaces, each with its own daemon, proxy
and firewall). On New-York-1: WorldShepherd's ticket manager (the Role `units`, port 38777) and the Communicator's two
servers, comms-ram and comms-media, with an unattended feed (the Role `mediahost`, ports 8800 and 8994). New-York-1's
firewall drops all three ports from every other machine, so nothing reaches them except through its own daemon.
Seattle5 has both Roles. The programs are the real ones and know nothing of this: each dials New-York-1's address and
its Role's port.

  1  both Roles' ports are defined and diverted on Seattle5 and New-York-1
  2  the two Roles are sealed by their Admins, each with its own cipher
  3  a viewer on Seattle5 watches the feed alone: video frames and audio blocks a second
  4  the same call while a WorldShepherd race runs on the same connection: the call's numbers, and the race's
  5  the Communicator's Admin makes a new key during the call: the call goes on; WorldShepherd's setting is as it was
  6  Seattle5's proxy carried both Roles to New-York-1 and New-York-1's daemon handed each to its own server

Run as root: python3 simulation/two_roles_one_wire_tier.py     (SARA=<Sara_pro checkout> for the race in 4)
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wire_between_machines_tier as W  # noqa: E402
import roles_exercise_tier as R  # noqa: E402
import role_port_tier as P  # noqa: E402

BUILD = "two-roles-one-wire-tier-v2-20261206b"
SEM = os.path.dirname(HERE)
WS = os.path.join(SEM, "ribbit", "examples", "worldshepherd")
COMMS = os.path.join(SEM, "ribbit", "examples", "communicator")
UNITS, UNITS_PORT = "units", 38777
MEDIA, RAM_PORT, MEDIA_PORT = "mediahost", 8800, 8994
say = P.say


def viewer(m, ram_at, stop_file, tmp_tag):
    """a Python viewer on machine m (the Communicator's own frogcomms): joins the feed's call and counts what arrives
    until stop_file is there; the longest time with no new video frame is measured too"""
    code = ("import os\nsys.path.insert(0, %r)\nos.environ.setdefault('FROGCOMMS_LIB', %r)\n"
            "from frogcomms.room import Room\nfrom frogcomms.call import Call\n"
            "out = {}\nr = Room(%r, %d, %r)\no = None\nend = time.time() + 30\n"
            "while o is None and time.time() < end:\n    offs = r.offers()\n    o = offs[0] if offs else None\n    time.sleep(0.25)\n"
            "if o is None:\n    out['error'] = 'no call is offered in the lobby'\n"
            "else:\n"
            "    try:\n        c = Call(o.media_host, o.media_port, %r, o.session)\n        c.start()\n"
            "    except Exception as e:\n        print('@@ ' + json.dumps({'error': 'the call to %%s:%%d was not joined: %%s: %%s' %% (o.media_host, o.media_port, type(e).__name__, str(e)[:300])}), flush=True)\n        os._exit(0)\n"
            "    end = time.time() + 20\n"
            "    while c.stats.v_recv == 0 and time.time() < end:\n        time.sleep(0.05)\n"
            "    open(%r, 'w').write('watching')\n"
            "    v0, a0, t0 = c.stats.v_recv, c.stats.a_recv, time.time()\n    last, seen, gap = v0, t0, 0.0\n"
            "    while not os.path.exists(%r) and time.time() - t0 < 600:\n"
            "        time.sleep(0.01)\n        now = time.time()\n"
            "        if c.stats.v_recv != last:\n            last, seen = c.stats.v_recv, now\n"
            "        gap = max(gap, now - seen)\n"
            "    dt = time.time() - t0\n"
            "    out = {'media': '%%s:%%d' %% (o.media_host, o.media_port), 'seconds': round(dt, 1), 'frames_per_s': round((c.stats.v_recv - v0) / dt, 1),\n"
            "           'blocks_per_s': round((c.stats.a_recv - a0) / dt, 1), 'longest_gap_ms': int(gap * 1000), 'decode_errors': c.stats.decode_errors}\n"
            "print('@@ ' + json.dumps(out), flush=True)\nos._exit(0)"
            % (os.path.join(COMMS, "python"), os.path.join(COMMS, "build"), ram_at, RAM_PORT, tmp_tag, tmp_tag, stop_file + ".watching", stop_file))
    return R.on(m, code, wait_s=700)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--links", default="none")
    ap.add_argument("--told", default="auto")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--tickets", type=int, default=20000)
    ap.add_argument("--alone-seconds", type=float, default=10.0)
    a = ap.parse_args()
    R.START = a.told
    ok = True

    def check(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        say("  [%s] %s" % ("PASS" if cond else "FAIL", msg))

    need = W.missing() + [p for p in (os.path.join(COMMS, "build", n) for n in ("comms-ram", "comms-media", "comms-feed", "libcomms_tuples.so")) if not os.path.exists(p)]
    if need:
        print("RESULT FAIL: this tier needs " + "; ".join(need)); return 1
    R.ROLES = tuple(R.ROLES) + ((MEDIA, "C"),)        # the Communicator's Role, its memory on New-York-1 like units'
    start_wire = W.Machine.start_wire

    def start_with_roles(self, word):
        self.env["FROGNET_ROLES_DIR"] = os.path.join(self.dir, "roles.d")
        os.makedirs(self.env["FROGNET_ROLES_DIR"], exist_ok=True)
        return start_wire(self, word)
    W.Machine.start_wire = start_with_roles
    machines, procs = [], []
    try:
        net, machines, by, tmp = R.sites_up(a, check)
        s5, ny1 = by["Seattle5"], by["New-York-1"]
        say("== %s: on New-York-1 (%s) WorldShepherd's ticket manager (%s, port %d) and the Communicator's servers (%s, ports %d and %d); Seattle5 (%s) has both Roles"
            % (BUILD, ny1.ip, UNITS, UNITS_PORT, MEDIA, RAM_PORT, MEDIA_PORT, s5.ip))
        rs = os.path.join(SEM, "core", "role_stream.py")
        # 1 ---------------------------------------------------------------------------
        for m in (s5, ny1):
            r1 = m.exec([W.PY, rs, "ports", UNITS, "%d=unitsHost.exercise" % UNITS_PORT], env=m.env)
            r2 = m.exec([W.PY, rs, "ports", MEDIA, "%d=mediahostHost.exercise" % RAM_PORT, "%d=mediahostHost.exercise" % MEDIA_PORT], env=m.env)
            rules = m.exec(["iptables", "-w", "-t", "nat", "-S", "OUTPUT"]).stdout
            check(r1.returncode == 0 and r2.returncode == 0 and all("--dport %d" % p in rules for p in (UNITS_PORT, RAM_PORT, MEDIA_PORT)),
                  "1. %s: %s; %s" % (m.name, r1.stdout.strip().splitlines()[-1:] or r1.stderr[-160:], r2.stdout.strip().splitlines()[-1:] or r2.stderr[-160:]))
        for p in (UNITS_PORT, RAM_PORT, MEDIA_PORT):
            ny1.exec(["iptables", "-w", "-A", "INPUT", "-p", "tcp", "--dport", str(p), "!", "-s", ny1.ip, "-j", "DROP"])
        env = {k: v for k, v in ny1.env.items() if k not in ("RIBBIT_CHANNEL_ROLE", "RIBBIT_CHANNEL_SETTING_FILE")}
        log = lambda n: open(os.path.join(ny1.dir, n + ".log"), "w")
        procs.append(ny1.run([os.path.join(WS, "bin", "worldshepherd-ram"), "--listen", "%s:%d" % (ny1.ip, UNITS_PORT), "--api", P.API], env=env, stdout=log("ticket-manager"), stderr=subprocess.STDOUT))
        # The Communicator's programs are run with their own frame off (comms-media's --channel ""): a device or program on
        # a network whose gateway serves the Role needs no credential, and what crosses between machines is sealed by
        # the wire under the Role's key. (A device that holds the Role's secret itself seals its own traffic: the
        # Communicator's own tests cover that.)
        procs.append(ny1.run([os.path.join(COMMS, "build", "comms-ram"), "--listen", "%s:%d" % (ny1.ip, RAM_PORT)], env=env, stdout=log("comms-ram"), stderr=subprocess.STDOUT))
        time.sleep(1.0)
        procs.append(ny1.run([os.path.join(COMMS, "build", "comms-media"), "--listen", "%s:%d" % (ny1.ip, MEDIA_PORT), "--ram", "%s:%d" % (ny1.ip, RAM_PORT), "--channel", ""],
                             env=env, stdout=log("comms-media"), stderr=subprocess.STDOUT))
        time.sleep(1.0)
        procs.append(ny1.run([os.path.join(COMMS, "build", "comms-feed"), "--ram", "%s:%d" % (ny1.ip, RAM_PORT), "--media", "%s:%d" % (ny1.ip, MEDIA_PORT),
                              "--name", "Chapel camera", "--video", os.path.join(COMMS, "media", "stock-720p.mp4"), "--tone", "440"],
                             env=env, stdout=log("comms-feed"), stderr=subprocess.STDOUT))
        time.sleep(2.0)

        # 2 ---------------------------------------------------------------------------
        rc1, out1 = R.admin(ny1, "set", UNITS, "--seal", "--algorithm", "aes-256-gcm")
        rc2, out2 = R.admin(ny1, "set", MEDIA, "--seal", "--algorithm", "chacha20-poly1305")
        setting = lambda role: (R.on(s5, "from core import channel_setting as C\nprint('@@ ' + json.dumps({'s': C.read_setting(%r)}))" % role).get("s") or {})
        su, sm = setting(UNITS), setting(MEDIA)
        shown = lambda s: "%s, %s, key step %s" % (s.get("protocol") or "tcp", s.get("protection") or "not sealed", s.get("step", 0))
        check(rc1 == 0 and rc2 == 0 and su.get("number") and sm.get("number") and su.get("protection") == "aes-256-gcm" and sm.get("protection") == "chacha20-poly1305",
              "2. each Role sealed by its Admin, as Seattle5 reads them: %s is %s; %s is %s" % (UNITS, shown(su), MEDIA, shown(sm)))

        # 3 ---------------------------------------------------------------------------
        marks = {m.name: (os.path.getsize(m.proxy_log), os.path.getsize(m.daemon_log)) for m in machines}
        stop = os.path.join(tmp, "stop-alone")
        box = {}
        th = threading.Thread(target=lambda: box.update(viewer(s5, ny1.ip, stop, "Donna")))
        th.start()
        end = time.time() + 90
        while not os.path.exists(stop + ".watching") and th.is_alive() and time.time() < end:
            time.sleep(0.05)
        time.sleep(a.alone_seconds)
        open(stop, "w").write("stop")
        th.join(60)
        alone = dict(box)
        check(alone.get("frames_per_s", 0) > 5 and alone.get("blocks_per_s", 0) > 10 and alone.get("decode_errors") == 0,
              "3. a viewer on Seattle5 watched the feed on New-York-1 over the wire, alone: %s" % alone)

        # 4 ---------------------------------------------------------------------------
        sara = os.environ.get("SARA", "")
        stop = os.path.join(tmp, "stop-with-race")
        box = {}
        th = threading.Thread(target=lambda: box.update(viewer(s5, ny1.ip, stop, "Donna2")))
        th.start()
        end = time.time() + 90
        while not os.path.exists(stop + ".watching") and th.is_alive() and time.time() < end:
            time.sleep(0.05)
        race_out, t0 = {}, time.time()
        if sara:
            py, sp = W.PY, ""
            if os.environ.get("SARA_PYTHON"):
                import glob as _g
                sp = os.pathsep.join(_g.glob(os.path.join(os.path.dirname(os.path.dirname(os.environ["SARA_PYTHON"])), "lib", "python3*", "site-packages")))
            penv = lambda m: dict({k: v for k, v in m.env.items() if k != "RIBBIT_CHANNEL_ROLE"}, WORLDSHEPHERD_LIB=os.path.join(WS, "lib"),
                                  FROGNET_RECORDS=os.path.join(m.dir, "records"),
                                  PYTHONPATH=os.pathsep.join([p for p in (sara, WS, os.path.join(WS, "lib"), os.path.join(WS, "harness"), R.FDF_PY, os.path.join(SEM, "core"), HERE, sp) if p]))
            race = os.path.join(WS, "harness", "race.py")
            at = "%s:%d" % (ny1.ip, UNITS_PORT)
            claimants = [m.run([py, race, "claimant", at, "--name", n], env=penv(m), stdout=open(os.path.join(m.dir, "claimant-%s.log" % n), "w"), stderr=subprocess.STDOUT)
                         for m, n in ((s5, "seattle5-a"), (s5, "seattle5-b"), (ny1, "newyork1-a"))]
            ctl = s5.exec([py, race, "controller", at, "--claimants", "3", "--tickets", str(a.tickets)], env=penv(s5))
            race_out = next((json.loads(l) for l in reversed(ctl.stdout.splitlines()) if l.startswith("{") and '"verdict"' in l), {"verdict": (ctl.stdout + ctl.stderr)[-300:]})
            for c in claimants:
                c.terminate()
        else:
            time.sleep(a.alone_seconds)
        took = time.time() - t0
        open(stop, "w").write("stop")
        th.join(60)
        during = dict(box)
        if sara:
            check(race_out.get("verdict") == "PASS" and race_out.get("won_once") == a.tickets and race_out.get("won_twice") == 0,
                  "4. a WorldShepherd race on the same connection while the call ran: %s tickets, %s won once, %s twice; registered %s a second, claimed %s a second, in %.0f s"
                  % (a.tickets, race_out.get("won_once"), race_out.get("won_twice"), race_out.get("register_per_s"), race_out.get("claims_per_s"), took))
        else:
            say("  [NOT RUN] 4. the WorldShepherd race beside the call: it needs SARA=<Brandon Ray Davis's Sara_pro checkout>, which is not in this tree")
        check(during.get("frames_per_s", 0) >= 0.5 * alone.get("frames_per_s", 1e9) and during.get("blocks_per_s", 0) >= 0.5 * alone.get("blocks_per_s", 1e9) and during.get("decode_errors") == 0,
              "4. the call %s: %s frames a second (alone %s), %s audio blocks a second (alone %s), longest time without a frame %s ms (alone %s ms)"
              % ("during the race" if sara else "a second time", during.get("frames_per_s"), alone.get("frames_per_s"), during.get("blocks_per_s"), alone.get("blocks_per_s"),
                 during.get("longest_gap_ms"), alone.get("longest_gap_ms")) + ("" if "frames_per_s" in during else ": %s" % during))

        # 5 ---------------------------------------------------------------------------
        stop = os.path.join(tmp, "stop-new-key")
        box = {}
        th = threading.Thread(target=lambda: box.update(viewer(s5, ny1.ip, stop, "Donna3")))
        th.start()
        end = time.time() + 90
        while not os.path.exists(stop + ".watching") and th.is_alive() and time.time() < end:
            time.sleep(0.05)
        time.sleep(3.0)
        rc, out = R.admin(ny1, "set", MEDIA, "--new-key")
        time.sleep(5.0)
        open(stop, "w").write("stop")
        th.join(60)
        keyed, su2, sm2 = dict(box), setting(UNITS), setting(MEDIA)
        check(rc == 0 and sm2.get("step", 0) != sm.get("step", 0) and su2 == su and keyed.get("frames_per_s", 0) >= 0.5 * alone.get("frames_per_s", 1e9) and keyed.get("decode_errors") == 0,
              "5. the Communicator's Admin made a new key during a call (%s: key step %s, was %s); the call went on: %s frames a second, longest time without a frame %s ms; %s's setting is as it was"
              % (MEDIA, sm2.get("step"), sm.get("step", 0), keyed.get("frames_per_s"), keyed.get("longest_gap_ms"), UNITS) + ("" if "frames_per_s" in keyed else ": %s" % keyed))

        # 6 ---------------------------------------------------------------------------
        check(all(P.log_has(s5.proxy_log, "%s: the connection from" % r, marks["Seattle5"][0]) for r in ((UNITS, MEDIA) if sara else (MEDIA,))),
              "6. Seattle5's proxy put %s on the framed connection to New-York-1" % ("both Roles' connections" if sara else "the Communicator's connections"))
        handed = {p: P.log_has(ny1.daemon_log, "is handed to %s:%d" % (ny1.ip, p), marks["New-York-1"][1]) for p in (RAM_PORT, MEDIA_PORT) + ((UNITS_PORT,) if sara else ())}
        check(all(handed.values()), "6. New-York-1's daemon handed each to its own server there (the firewall drops these ports from any other machine): %s"
              % ", ".join("port %d %s" % (p, "yes" if h else "NO") for p, h in sorted(handed.items())))
    finally:
        W.Machine.start_wire = start_wire
        for p in procs:
            try:
                p.kill()
            except OSError:
                pass
        if machines and not a.keep:
            W.tear_down(machines)
    say("")
    say("RESULT %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
