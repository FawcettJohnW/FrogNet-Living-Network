#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""reproduction_trial_tier.py -- [A_REPRODUCTION_TRIAL_ACROSS_MACHINES_V1] harness/reproduction_trial.py between machines, over the
wire, as a node runs it.

Three machines of the Roles exercise (a network namespace each, the real daemon and proxy, its own api.php and database):
Seattle5, Seattle3B, New-York-1. The Role worldshepherd is on each: configured and served by the real fdf-app, its RAM on the
machine the election names, its port in the wire's definitions because its role.json says it shares the transport. On every
machine the firewall drops the RAM's port from any other machine, so a session to the RAM on another machine is there only if
it came over the wire. The Role's Admin seals it before the trial. The operator moves the RAM with fdf-app place.

    sudo PACKAGE=/path/to/his.zip ~/.frogsim/venv/bin/python3 simulation/reproduction_trial_tier.py [--links none|...]

It needs what the other machine tiers need (setup.sh), WorldShepherd built (make), and the network once, for jsonschema."""
import argparse, hashlib, json, os, signal, subprocess, sys, time, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import wire_between_machines_tier as W
import roles_exercise_tier as R
SEM = os.path.dirname(HERE); WS = os.path.join(SEM, "ribbit", "examples", "worldshepherd"); FDF = os.path.dirname(os.path.dirname(R.FDF_PY))
STATIC = os.path.join(os.path.dirname(FDF), "rinab", "build", "static"); APP = "worldshepherd"; ADMIN = "boss:adm-2026"
Z = os.path.abspath(os.environ["PACKAGE"]); PROG = os.path.join(WS, "harness", "reproduction_trial.py"); JS = "4.26.0"
z = zipfile.ZipFile(Z); M = "tools/research_validation/examples/frognet/manifest.json"
SHA = hashlib.sha256(open(Z, "rb").read()).hexdigest(); MSHA = hashlib.sha256(z.read([n for n in z.namelist() if n.endswith(M)][0])).hexdigest()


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
            json.dump({"name": m.name, "guid": open(m.env["FROGNET_GUID_FILE"]).read().strip(), "role": "node", "addrs": [{"ip": m.ip, "kind": "own"}], "capability": {"mem_total_kb": 4000000, "cores": 4}}, open(m.env["FDF_FACTS"], "w"))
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
        def place(m): rc, said = app(s5, "place", APP, "general", m.name, "--admin", ADMIN); return rc == 0 and until(lambda: on() is m and listening(m), 60)
        check(place(ny1), "the operator places the RAM on New-York-1")
        rc, said = R.admin(ny1, "set", APP, "--seal"); check(rc == 0, "the Role's Admin seals it: %s" % (said.strip().splitlines() or [""])[-1][:150])
        subprocess.run(["rm", "-rf", "/tmp/ws-reproduction"]); py = subprocess.run(["/usr/bin/python3", "-c", "import sys; print(sys.version.split()[0])"], capture_output=True, text=True).stdout.strip()
        for l in labels.values():                                # a machine of this tier has no Internet: what the program would fetch is put where it would put it
            subprocess.run(["/usr/bin/python3", "-m", "pip", "install", "-q", "--root-user-action=ignore", "--break-system-packages", "--target", "/tmp/ws-reproduction/%s/jsonschema-%s-for-python-%s" % (l, JS, py), "jsonschema==" + JS], check=True)
        log = lambda m, n: open(os.path.join(m.dir, n + ".log"), errors="replace").read()
        def go(m, n, *w): return m.run(["/usr/bin/python3", PROG, *w], env={k: v for k, v in m.env.items() if k != "RIBBIT_CHANNEL_ROLE"}, stdin=subprocess.DEVNULL, stdout=open(os.path.join(m.dir, n + ".log"), "w"), stderr=subprocess.STDOUT)
        marks = {m.name: (os.path.getsize(m.proxy_log), os.path.getsize(m.daemon_log)) for m in machines}
        for m in machines: go(m, "trial", "machine", "--label", labels[m.name], "--package", Z, "--python", "/usr/bin/python3")
        check(until(lambda: all("holding a read" in log(m, "trial") for m in machines)), "a machine of the trial on each finds the RAM by name and holds a read on the request")
        out = os.path.join(tmp, "returned"); t0 = time.time(); c = go(s5, "controller", "controller", "--sha", SHA, "--manifest-sha", MSHA, "--out", out)
        check(until(lambda: "MOVE THE RAM NOW" in log(s5, "controller") or c.poll() is not None, 400) and c.poll() is None, "the clean and the altered trial end, and in the third every machine is running (%.0f s)" % (time.time() - t0))
        check(place(s3b) and ny1.procs, "the operator moves the RAM from New-York-1 to Seattle3B while they run")
        until(lambda: c.poll() is not None, 400); check(c.poll() == 0, "the controller follows it, and every trial is as expected")
        rec = lambda t: json.load(open(os.path.join(out, "transport", "trial-%s.json" % t))); one, two, three = rec("1-clean"), rec("2-altered"), rec("3-moved"); st = lambda r: [v["status"] for v in r["machines"].values()]
        check(st(one) == ["COMPLETED"] * 3 and st(two) == ["COMPLETED", "COMPLETED", "REJECTED"] and st(three) == ["COMPLETED"] * 3 and not three["missing_outputs"]
              and len(set(one["deterministic_results"]) | set(two["deterministic_results"]) | set(three["deterministic_results"])) == 1, "clean: three completed; altered: machine-C's copy rejected itself; moved: three completed, nothing missing; one deterministic result in all of them")
        for l, v in three["machines"].items():
            at = {e["event"]: e["at"] for e in v["events"]}; t = lambda k: at.get(k, "")[11:23]
            check(at.get("run_started", "z") < at.get("ram_gone", "") < at.get("ram_there_again", "") < at.get("run_finished", ""), "%s: running from %s; the RAM went at %s; its own was written in the new one at %s; the run ended at %s" % (l, t("run_started"), t("ram_gone"), t("ram_there_again"), t("run_finished")))
        since = lambda path, n: open(path, errors="replace").read()[n:]
        for m, hosts in ((s5, (ny1, s3b)), (s3b, (ny1,)), (ny1, (s3b,))):
            check(all("goes through the RAM manager at %s" % h.ip in since(m.proxy_log, marks[m.name][0]) for h in hosts), "%s's proxy carried its sessions to the RAM on %s" % (m.name, " and then ".join(h.name for h in hosts)))
        for h in (ny1, s3b): check("is handed to %s:%s on this machine" % (h.ip, port) in since(h.daemon_log, marks[h.name][1]), "%s's daemon handed the others' sessions to the RAM there" % h.name)
        frames = [l for m in machines for l in since(m.proxy_log, marks[m.name][0]).splitlines() if "[CHANNEL-FRAME]" in l and "'%s'" % APP in l]; sealed = [l for l in frames if "aes" in l.lower() or "chacha" in l.lower()]
        check(bool(sealed), "the trial crossed the wire sealed under the Role's key: %s" % ((sealed or frames or ["no frame line of the Role"])[-1].split("] ", 1)[-1][:230]))
        subprocess.run(["bash", "-c", "cd %s && find . -type f | wc -l && du -sb . | cut -f1" % out])
    finally:
        for m in machines:
            for p in m.procs:
                if p.poll() is None: p.kill()
        if not a.keep: W.tear_down(machines)
        subprocess.run(["rm", "-rf", "/tmp/ws-reproduction"])
    print("logs in %s" % (os.path.dirname(machines[0].dir) if machines else "-")); print("RESULT %s" % ("PASS" if not fails else "FAIL: %d" % len(fails))); return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
