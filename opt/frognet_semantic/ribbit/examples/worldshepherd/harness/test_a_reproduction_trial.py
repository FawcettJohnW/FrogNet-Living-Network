#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""[A_REPRODUCTION_TRIAL_ACROSS_MACHINES_V1] reproduction_trial.py as a node runs it: no address is given, WorldShepherd's RAM is
served by fdf-app on the machine the election names, and the operator's own command moves it (fdf-app place).

    PACKAGE=/path/to/his.zip [PYTHONS=..,..,..] [CAMPAIGN=".."] python3 test_a_reproduction_trial.py [BUILD_STATIC_DIR]

The machines, the role hosts, the hosts file and the election are test_the_apphost_moves.py's: this runs that file's text down to
its first use of SARA. Needs what it needs, less SARA: root, MariaDB, php with mysqli and curl, fdf-ram and ram."""
import os, sys
_here = os.path.dirname(os.path.abspath(__file__)); _f = os.path.join(_here, "test_the_apphost_moves.py")
_text = open(_f).read(); _cut = "    # ---- three SARAs on node a"; assert _text.count(_cut) == 1
_static = sys.argv[1:]; sys.argv = [_f, "--sara", "-"] + _static
_g = {"__name__": "scaffolding", "__file__": _f}
exec(compile(_text.split(_cut)[0] + "finally:\n    pass\n", _f, "exec"), _g)
globals().update({k: v for k, v in _g.items() if not k.startswith("__")})
import hashlib, json, shutil, signal, subprocess, time, zipfile
Z = os.path.abspath(os.environ["PACKAGE"]); PY = os.environ.get("PYTHONS", "python3,python3,python3").split(",")
z = zipfile.ZipFile(Z); M = "tools/research_validation/examples/frognet/manifest.json"
SHA = hashlib.sha256(open(Z, "rb").read()).hexdigest(); MSHA = hashlib.sha256(z.read([n for n in z.namelist() if n.endswith(M)][0])).hexdigest()
PROG = os.path.join(_here, "reproduction_trial.py"); CAMP = ["--campaign", os.environ["CAMPAIGN"]] if "CAMPAIGN" in os.environ else []; up = []
def go(name, n, *a):
    e = dict(env_of(n), FDF_PY=os.environ["FDF_PY"], FROGNET_CORE=os.environ["FROGNET_CORE"]); e.pop("RIBBIT_CHANNEL_ROLE", None)
    p = subprocess.Popen([sys.executable, PROG, *a], stdout=open("%s/%s.log" % (T, name), "a"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=T, env=e); up.append(p); return p
def log(name): return open("%s/%s.log" % (T, name), errors="replace").read()
def on(): return next((n for n in "abc" if hosts().get("worldshepherdHost.frognet") == "127.0.%d.1" % IDX[n]), None)
def controller(name, *a): return go(name, "a", "controller", "--sha", SHA, "--manifest-sha", MSHA, "--out", T + "/" + name, *a)
def machine(i, package=Z): return go("m-" + "abc"[i], "abc"[i], "machine", "--label", "machine-" + "ABC"[i], "--package", package, "--python", PY[i], "--yes", *CAMP)
def rec(name, t): return json.load(open("%s/%s/transport/trial-%s.json" % (T, name, t)))
def ends(p, limit=300): return wait_for(lambda: p.poll() is not None, limit)[0] and p.returncode
def move():
    was = on(); to = next(n for n in "abc" if n != was); run("a", "place", APP, "general", "node-" + to, "--admin", "boss:adm-2026")
    return was, to, wait_for(lambda: on() == to, 60)[0] and members[was].poll() is None
def facts(variable): return [c["instance"] for c in look.do(lambda m: m.read(TR.S, variable)) if c.get("bag")]
try:
    os.environ.update(FDF_HOSTS=HOSTS, FDF_APPS=T + "/a/apps", FDF_VAR=T + "/a", FROGNET_CHANNEL_SECRETS=T + "/a/channel_secrets"); sys.path.insert(0, _here)
    import reproduction_trial as TR; look = TR.Participant("the test")
    v = subprocess.run([PY[0], "-c", "import sys; print(sys.version.split()[0])"], capture_output=True, text=True).stdout.strip(); d = "/tmp/ws-reproduction/machine-A/jsonschema-4.26.0-for-python-" + v
    shutil.rmtree("/tmp/ws-reproduction", ignore_errors=True); subprocess.run([PY[0], "-m", "pip", "install", "-q", "--root-user-action=ignore", "--break-system-packages", "--target", d, "jsonschema==4.26.0"], check=True)
    for f in os.listdir(d + "/rpds"):                         # a copy that says its version and does not load, as one compiled for another Python is (found 30 Dec 2026)
        if f.endswith(".so"): os.remove(d + "/rpds/" + f)
    ms = [machine(i) for i in range(3)]
    check(wait_for(lambda: all("holding a read" in log("m-" + n) for n in "abc"), 180)[0], "three machines find the RAM where it is served (%s) and hold a read on the request" % on())
    c = controller("all")
    check(wait_for(lambda: "MOVE THE RAM NOW" in log("all"), 400)[0], "the clean and the altered trial end; in the third every machine is running")
    was, to, moved = move(); check(moved, "the operator's command moves the RAM from %s, which goes on running, to %s" % (was, to))
    check(ends(c) == 0, "the controller follows it and ends with every trial as expected")
    one, two, three = rec("all", "1-clean"), rec("all", "2-altered"), rec("all", "3-moved"); st = lambda r: [v["status"] for v in r["machines"].values()]
    check(st(one) == ["COMPLETED"] * 3 and len(one["deterministic_results"]) == 1, "clean: three completed, one deterministic result")
    j = json.load(open(T + "/all/trial-2-altered/machine-C/machine.json")); ev = [e["event"] for e in two["machines"]["machine-C"]["events"]]
    check(st(two) == ["COMPLETED", "COMPLETED", "REJECTED"] and os.listdir(T + "/all/trial-2-altered/machine-C") == ["machine.json"] and j["observed_sha256"] != SHA and j["zip_on_the_machine_sha256_after"] == SHA and "run_started" not in ev,
          "altered: machine-C's copy rejects itself, with its hash, before it is unpacked; nothing is run; its ZIP is untouched; the others complete")
    good = True
    for m, v in three["machines"].items():
        n = [x["event"] for x in v["events"]]; at = {x["event"]: x["at"][11:23] for x in v["events"]}
        good &= v["status"] == "COMPLETED" and n.count("ram_gone") == n.count("ram_there_again") == three["ram_moves"] == 1 and at["run_started"] < at["ram_gone"] < at["ram_there_again"] < at["run_finished"]
        print("      %s: %d run(s); %s" % (m, v["runs"], " ".join("%s@%s" % (k, at[k]) for k in ("run_started", "ram_gone", "ram_there_again", "run_finished"))))
    check(good and not three["missing_outputs"] and three["ram_moves"] >= 1 and set(one["deterministic_results"]) == set(three["deterministic_results"]), "moved: the RAM went while each machine was running the package; no output is missing; the same result as the clean trial")
    want = {"result.json", "evidence.json", "submission.json", "campaign-summary.json"}; got = {f for _, _, fs in os.walk(T + "/all/trial-1-clean/machine-A") for f in fs}
    print("      machine-A returned: %s" % sorted(got)[:16]); check(want <= got, "its result, evidence, campaign summary and submission are returned")
    big = [p for p in (os.path.join(d, f) for d, _, fs in os.walk(T + "/all") for f in fs) if os.path.getsize(p) > 65536]; print("      files over 64 KB returned whole: %d" % len(big))
    check(wait_for(lambda: not facts("request") and not facts("result") and not facts("file"), 60)[0] and len(facts("can")) == 3, "the requests are gone with their owner, and the machines have taken their facts of them away")
    c = controller("stopped", "--trial", "moved"); wait_for(lambda: "MOVE THE RAM NOW" in log("stopped"), 60); t0 = time.time(); c.send_signal(signal.SIGINT)
    check(ends(c, 20) == 1 and time.time() - t0 < 10 and rec("stopped", "3-moved")["performed"] is False, "the operator ends a trial: at once, and it is recorded as not performed")
    check(wait_for(lambda: all(log("m-" + n).count("moved: COMPLETED") == 2 for n in "abc"), 60)[0], "its request went with it, and every machine stops after the run it is in")
    ms[1].send_signal(signal.SIGINT); check(ends(ms[1], 20) == 0 and not os.path.exists("/tmp/ws-reproduction/machine-B"), "a machine ended by its operator ends at once and leaves nothing behind")
    c = controller("two", "--trial", "clean"); check(ends(c) == 0 and st(rec("two", "1-clean")) == ["COMPLETED"] * 2, "with two machines there, the trial is of two")
    other = T + "/other.zip"; shutil.copy(Z, other); open(other, "ab").write(b"\0"); ms[1] = machine(1, other); wait_for(lambda: log("m-b").count("holding a read") == 2, 60)
    c = controller("other", "--trial", "clean"); check(ends(c) == 1 and st(rec("other", "1-clean")) == ["COMPLETED", "REJECTED", "COMPLETED"], "a machine whose ZIP is another one: it rejects itself, and the trial is not as expected")
    k = log("m-c").count("clean: the package"); c = controller("gone", "--trial", "clean"); wait_for(lambda: log("m-c").count("clean: the package") > k, 60); ms[2].kill()
    check(ends(c) == 1 and rec("gone", "1-clean")["missing_outputs"] == ["machine-C"], "a machine that dies during a trial: its facts go with it, and its result is said to be missing")
finally:
    for p in up:
        if p.poll() is None: p.kill()
    for p in list(members.values()) + procs: p.kill()
print("logs in", T); print("RESULT", "PASS" if not _g["FAILS"] else "FAIL: %d" % len(_g["FAILS"]), flush=True); os._exit(1 if _g["FAILS"] else 0)
