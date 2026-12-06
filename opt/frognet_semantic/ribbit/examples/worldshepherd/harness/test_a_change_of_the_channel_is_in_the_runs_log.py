#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""[A_CHANGE_OF_THE_CHANNEL_IS_RECORDED_V1] (6 Dec 2026)

John, 6 Dec 2026, of five races on his nodes: "I was making key and protocol changes during this run. I need to have
those reflected in the log." The runs' logs said the key's step only inside a line of the frame's own ("this end runs
what that frame proved, aes-256-gcm at step 2"), nothing of when it changed, and nothing in the result line.

What this runs: WorldShepherd's RAM host started for the Role, two claimants and a controller (harness/race.py, the
programs his nodes run), all under the Role's channel. While the controller registers its tickets the Role's setting
is written into that RAM twice, the way the Role's Admin sets it: a new key, then another cipher. The controller's
log and its result line must say the channel the run started under, each change with its time and how far the run had
got, the same for each claimant, and the channel the run ended under; and no key number anywhere.

    SARA=/path/to/Sara_distclaim python3 harness/test_a_change_of_the_channel_is_in_the_runs_log.py
"""
import json, os, secrets as _secrets, socket, subprocess, sys, tempfile, time

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEM = os.path.abspath(os.path.join(W, "..", "..", ".."))
ROLE = "worldshepherd"
T = tempfile.mkdtemp(prefix="ws-channel-log-")
os.makedirs(T + "/secrets")
with open(T + "/secrets/" + ROLE, "wb") as f:
    f.write(_secrets.token_bytes(32))
os.chmod(T + "/secrets/" + ROLE, 0o600)
with open(T + "/fnid", "w") as f:
    f.write("fnid-test-0001\n")
os.environ.update(FROGNET_CHANNEL_SECRETS=T + "/secrets", RIBBIT_CHANNEL_ROLE=ROLE, FROGNET_GUID_FILE=T + "/fnid", FROGNET_RECORDS_DIR=T)
PATHS = [W, W + "/lib", W + "/harness", os.environ.get("SARA", ""), SEM + "/simulation", os.path.abspath(SEM + "/../fdf/src/fdf-source/fdf/lib/python"), SEM + "/core"]
sys.path[:0] = PATHS + [SEM]
import ribbit
from core import channel_setting as C
from core import channel_admin as A

API = "/FawcettInnovations.RINA.ram_interface.php"
NUMBERS = (3141592653589793238, 2718281828459045235, 1618033988749894848)    # 62-bit, as the Admin's command draws them
fails = []


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok:
        fails.append(what)


s = socket.socket(); s.bind(("127.0.0.1", 0)); P = s.getsockname()[1]; s.close()
env = dict(os.environ, PYTHONPATH=":".join(PATHS))
host = subprocess.Popen([W + "/bin/worldshepherd-ram", "--listen", "127.0.0.1:%d" % P, "--api", API], stdout=open(T + "/host.log", "w"), stderr=subprocess.STDOUT, env=env)
procs = [host]
try:
    m = None
    for _ in range(100):
        try:
            m = ribbit.Memory("127.0.0.1", P, API); break
        except ribbit.RibbitError:
            time.sleep(0.1)
    check(m is not None, "the RAM host is up under the Role's channel and a client that names the Role opens a session")

    def set_to(value, now):
        v = A.with_step(ROLE, value, now)
        v["check"] = C.check_of(ROLE, v)
        m.write("channel", "setting", ROLE, v)
        return v

    s1 = set_to({"driver": "tcp", "number": NUMBERS[0], "protection": "aes-256-gcm"}, {})      # the Role as its Admin sealed it, before the run
    time.sleep(0.5)
    for n in ("one", "two"):
        procs.append(subprocess.Popen([sys.executable, W + "/harness/race.py", "claimant", "127.0.0.1:%d" % P, "--name", n], env=env, stdout=open(T + "/claimant-%s.log" % n, "w"), stderr=subprocess.STDOUT))
    out = open(T + "/controller.log", "w")
    ctl = subprocess.Popen([sys.executable, W + "/harness/race.py", "controller", "127.0.0.1:%d" % P, "--claimants", "2", "--tickets", "120000"], env=env, stdout=out, stderr=subprocess.STDOUT)
    procs.append(ctl)

    def said(text, wait_s=120.0):
        end = time.time() + wait_s
        while time.time() < end and ctl.poll() is None:
            if text in open(T + "/controller.log", errors="replace").read():
                return True
            time.sleep(0.05)
        return text in open(T + "/controller.log", errors="replace").read()

    check(said(" of 120000 registered"), "the controller is registering its tickets")
    s2 = set_to({"driver": "tcp", "number": NUMBERS[1], "protection": "aes-256-gcm"}, s1)      # a new key, during the run
    time.sleep(1.5)
    s3 = set_to({"driver": "tcp", "number": NUMBERS[2], "protection": "chacha20-poly1305"}, s2)  # another cipher, during the run
    try:
        ctl.wait(600)
    except subprocess.TimeoutExpired:
        pass
    log = open(T + "/controller.log", errors="replace").read()
    lines = log.splitlines()
    result = next((json.loads(l) for l in reversed(lines) if l.startswith("{") and '"verdict"' in l), {})
    check(result.get("verdict") == "PASS" and result.get("won_once") == 120000 and result.get("won_twice") == 0,
          "the run passes with the key and the cipher changed under it: %s won once, %s twice (%s)" % (result.get("won_once"), result.get("won_twice"), result.get("verdict")))
    start = [l for l in lines if "the Role's channel as run" in l and "starts:" in l]
    check(len(start) == 1 and "tcp, sealed with aes-256-gcm, key step" in start[0], "the controller says the channel the run starts under: %s" % (start[0].split("starts: ")[-1] if start else "NOT SAID"))
    mine = [l for l in lines if "THE ROLE'S CHANNEL CHANGED at " in l]
    check(len(mine) == 2 and "registered" in mine[0] and "sealed with aes-256-gcm" in mine[0].split("it is ")[1].split(" now")[0]
          and "sealed with chacha20-poly1305" in mine[1].split("it is ")[1].split(" now")[0] and "it was tcp, sealed with aes-256-gcm" in mine[1],
          "each of the two changes is a line of the controller's with its time, how far the run had got, what it is now and what it was: %s" % [l.split("CHANGED ")[-1][:200] for l in mine])
    theirs = [l for l in lines if "THE ROLE'S CHANNEL CHANGED on " in l]
    check(len(theirs) == 4 and all(any(n in l for l in theirs) for n in ("one", "two")), "each claimant's two changes are said from its result, by its own clock (%d line(s))" % len(theirs))
    end = [l for l in lines if "the Role's channel as run" in l and "ends:" in l]
    check(len(end) == 1 and "sealed with chacha20-poly1305" in end[0] and "2 change(s)" not in end[0] and "6 change(s) during the run" in end[0] and "ended on" not in end[0],
          "the controller says the channel the run ends under, the changes counted, and that no claimant ended on another: %s" % (end[0].split("ends: ")[-1] if end else "NOT SAID"))
    ch = result.get("channel_changes_during_the_race") or []
    check("aes-256-gcm" in str(result.get("channel_as_the_run_started")) and "chacha20-poly1305" in str(result.get("channel_as_the_run_ended")) and len(ch) == 6
          and all(c.get("at") and c.get("now") and c.get("how") for c in ch) and "claimants_that_ended_on_another_channel" not in result,
          "the result line carries the channel at the start, at the end and every change (%d)" % len(ch))
    everything = log + "".join(open(T + "/claimant-%s.log" % n, errors="replace").read() for n in ("one", "two")) + open(T + "/host.log", errors="replace").read()
    check(not any(str(n) in everything for n in NUMBERS), "no log of the run names a key number")
finally:
    for pr in reversed(procs):
        pr.terminate()
    for pr in procs:
        try: pr.wait(5)
        except subprocess.TimeoutExpired: pr.kill()

print("RESULT %s (%d failed)   the logs: %s" % ("PASS" if not fails else "FAIL", len(fails), T))
sys.exit(1 if fails else 0)
