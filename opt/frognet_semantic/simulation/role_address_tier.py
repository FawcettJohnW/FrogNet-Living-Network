#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""simulation/role_address_tier.py -- [A_MACHINES_ADDRESS_IS_READ_WHEN_IT_IS_WRITTEN_V1] a Role's service that started before
its machine had its address. (John's nodes, 31 Dec 2026: the Admin could put WorldShepherd's RAM on every machine but
BAMacBook. Its service had read facts.json once, at its start, when the file had no address of the machine's own yet.
Its capability tuple said "addr": "" from then on, so no election counted it as a candidate.)

Three machines, each with the real daemon, proxy and fdf-app. The SystemRam's machine starts its service with no address in
its facts file. The address is then written there. It must become a candidate, with no restart, and the operator must be
able to put the RAM on it and take it off again.

    python3 simulation/role_address_tier.py
"""
import argparse, hashlib, json, os, signal, subprocess, sys, time, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import wire_between_machines_tier as W
import roles_exercise_tier as R
SEM = os.path.dirname(HERE); WS = os.path.join(SEM, "ribbit", "examples", "worldshepherd"); FDF = os.path.dirname(os.path.dirname(R.FDF_PY))
STATIC = os.path.join(os.path.dirname(FDF), "rinab", "build", "static"); APP = "worldshepherd"; ADMIN = "boss:adm-2026"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--links", default="none"); ap.add_argument("--told", default="auto"); ap.add_argument("--keep", action="store_true"); a = ap.parse_args(); R.START = a.told
    fails = []
    def check(ok, what):
        print("  [%s] %s" % ("PASS" if ok else "FAIL", what), flush=True)
        if not ok: fails.append(what)
    need = W.missing() + [p for p in (os.path.join(WS, "bin", "worldshepherd-ram"), os.path.join(STATIC, "fdf-ram")) if not os.path.exists(p)]
    if need: print("RESULT FAIL: this tier needs " + "; ".join(need)); return 1
    start_wire = W.Machine.start_wire
    def start_with_roles(m, word):                               # where this machine keeps its Roles, named before its daemon and proxy start
        d = lambda n: (os.makedirs(os.path.join(m.dir, n), exist_ok=True), os.path.join(m.dir, n))[1]
        m.env.update(FROGNET_ROLES_DIR=d("roles.d"), FDF_HANDLERS=d("handlers"), FDF_ROLES=d("roles"), FDF_APPS=d("apps"), FDF_VAR=d("var"), FDF_BIN=d("bin"), FDF_WWW=os.path.join(m.dir, "html"), FDF_FACTS=os.path.join(m.dir, "facts.json"),
                     FDF_HOSTS="/etc/hosts", FDF_PY=R.FDF_PY, FDF_APP_RESTART="true", FROGNET_CORE=os.path.join(SEM, "core"), FROGNET_PYTHON=W.PY)
        return start_wire(m, word)
    W.Machine.start_wire = start_with_roles
    machines = []
    try:
        net, machines, by, tmp = R.sites_up(a, check, elect=False)
        labels = {"Seattle5": "machine-A", "Seattle3B": "machine-B", "New-York-1": "machine-C"}; s5, s3b, ny1 = (by[n] for n in labels)
        role = dict(json.load(open(os.path.join(WS, "role.json"))), home=WS); role.pop("install")       # its install step checks SARA, which is not in this tree
        for m in machines:
            os.makedirs(os.path.join(m.env["FDF_ROLES"], APP)); json.dump(role, open(os.path.join(m.env["FDF_ROLES"], APP, "role.json"), "w"))
            for b in (os.path.join(STATIC, "fdf-ram"), os.path.join(STATIC, "ram"), os.path.join(WS, "bin", "worldshepherd-ram")): os.symlink(b, os.path.join(m.env["FDF_BIN"], os.path.basename(b)))
            json.dump({"name": m.name, "guid": open(m.env["FROGNET_GUID_FILE"]).read().strip(), "role": "node", "addrs": [] if m is s5 else [{"ip": m.ip, "kind": "own"}], "capability": {"mem_total_kb": 4000000, "cores": 4}}, open(m.env["FDF_FACTS"], "w"))
            open(os.path.join(m.env["FROGNET_CHANNEL_SECRETS"], APP), "wb").write(R.secret_bytes(APP))      # the Role's secret, as its phrase or QR code leaves it on a node
        R.start_electors(machines)
        fa = [W.PY, os.path.join(FDF, "bin", "fdf-app")]
        def app(m, *w): r = m.exec(fa + list(w), env=m.env); return r.returncode, (r.stdout + r.stderr).strip()
        for m in machines:
            rc, said = app(m, "install", APP, "--admin", ADMIN); print("   %s: %s" % (m.name, (said.splitlines() or [rc])[-1][:170]), flush=True)
            m.run(fa + ["serve", APP], env=m.env, stdout=open(os.path.join(m.dir, "fdf-app.log"), "w"), stderr=subprocess.STDOUT)
        def until(f, t=90):
            end = time.time() + t
            while time.time() < end:
                v = f()
                if v: return v
                time.sleep(0.05)
        def named(m): return next((l.split()[0] for l in open(m.hosts) if APP + "Host.frognet" in l.split()), None)
        def on(): n = {named(m) for m in machines}; return next((m for m in machines if n == {m.ip}), None)
        def listening(m): return m and str(port) in m.exec(["ss", "-ltnH"]).stdout and m
        def config(): p = os.path.join(s5.env["FDF_APPS"], APP + ".json"); return os.path.exists(p) and (json.load(open(p)).get("ports") or {}).get("general")
        port = until(config); check(bool(port) and bool(until(lambda: listening(on()))), "WorldShepherd is on three machines; its RAM is served on %s, the same in every hosts file; its port is %s" % (on() and on().name, port))
        rules = until(lambda: all("--dport %s " % port in m.exec(["iptables", "-w", "-t", "nat", "-S"]).stdout for m in machines)); check(rules, "every machine puts that port on the wire, from the Role's own description")
        for m in machines: m.exec(["iptables", "-w", "-A", "INPUT", "-p", "tcp", "--dport", str(port), "!", "-s", m.ip, "-j", "DROP"])
        def place(m): rc, said = app(s5, "place", APP, "general", m.name, "--admin", ADMIN); print("    ", time.strftime("%T"), said[:300], flush=True); return rc == 0 and until(lambda: on() is m and listening(m), 60)
        check(place(ny1), "the operator places the RAM on New-York-1")
        rc, said = R.admin(ny1, "set", APP, "--seal"); check(rc == 0, "the Role's Admin seals it: %s" % (said.strip().splitlines() or [""])[-1][:150])
        check(next((l.split()[0] for l in open(s5.hosts) if "databasehost.frognet" in l.split()), None) == s5.ip, "Seattle5 is the SystemRam")
        log5 = lambda: open(os.path.join(s5.dir, "fdf-app.log"), errors="replace").read()
        def can(): 
            r = s3b.exec(["curl", "-s", "http://databasehost.frognet/api.php?entity=sensors&action=values&parse=1&SensorType=fdf-app&SensorName__like=can." + APP + ".general.%25"]).stdout
            return {(x.get("data") or {}).get("member"): (x.get("data") or {}).get("addr") for x in json.loads(r)["rows"]}
        check(until(lambda: can().get("Seattle5") == ""), "Seattle5's service started with no address in its facts file, and says so: %s" % can())
        rc, said = app(s3b, "place", APP, "general", "Seattle5", "--admin", ADMIN); time.sleep(4)
        check(rc == 0 and on() is not s5, "named by the operator, it is not a candidate yet: the RAM is on %s" % (on() and on().name))
        f = json.load(open(s5.env["FDF_FACTS"])); f["addrs"] = [{"ip": s5.ip, "kind": "own"}]; t0 = time.time()
        json.dump(f, open(s5.env["FDF_FACTS"] + ".new", "w")); os.replace(s5.env["FDF_FACTS"] + ".new", s5.env["FDF_FACTS"])
        check(until(lambda: can().get("Seattle5") == s5.ip, 20), "its address is written there, and its tuple has it: %s" % can())
        check(until(lambda: on() is s5 and listening(s5), 20), "the RAM is served on Seattle5, as the operator named it, %.1f s after its address was written, with no restart" % (time.time() - t0))
        n = log5().count("serving worldshepherd"); f["addrs"].append({"ip": "10.250.250.77", "kind": "given"}); json.dump(f, open(s5.env["FDF_FACTS"] + ".new", "w")); os.replace(s5.env["FDF_FACTS"] + ".new", s5.env["FDF_FACTS"]); time.sleep(3)
        check(on() is s5 and log5().count("serving worldshepherd") == n, "a write to the facts file that leaves its address alone changes nothing")
        for m in (ny1, s5, s3b): check(place(m), "the operator puts the RAM on %s" % m.name)
    finally:
        for m in machines:
            for p in m.procs:
                if p.poll() is None: p.kill()
        if not a.keep: W.tear_down(machines)
    print("logs in %s" % (os.path.dirname(machines[0].dir) if machines else "-")); print("RESULT %s" % ("PASS" if not fails else "FAIL: %d" % len(fails))); return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
