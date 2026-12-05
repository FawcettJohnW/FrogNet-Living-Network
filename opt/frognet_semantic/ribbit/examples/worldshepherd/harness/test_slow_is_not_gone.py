#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""[A_MACHINE_GONE_IS_SAID_BY_THE_PLATFORM_V1] slow is not gone, and gone is said by the platform.

John Fawcett, 4 Dec 2026: "The only way the RAM goes down is a closed socket, as in a socket error. Just being slow is
not an error."

One real RAM host (worldshepherd-ram), told which machines are up in a file (RIBBIT_MACHINES_UP_FILE), and two client
programs on real sessions (libworldshepherd.so), each holding a read and writing once a second:
  A is as a program on a node: it knows its machine (its facts; here RIBBIT_SESSION_MACHINE) and reads the same file,
    which says its machine and the host's are up: its sockets have no time limit, at either end.
  B is on no node (no facts): it keeps the 5 s limit, as a phone's app does.
Then, with the kernel's own packet filter (iptables on the loopback):
  1. every packet between the clients and the host is dropped for 12 s, more than twice the limit, and let through again.
     A's session is still the same session afterwards and its own cell is still in the memory. B's session ended.
  2. the machine is taken out of the file. A's session is ended at once (the host ends that machine's sessions, and a
     program ends its sessions to a machine that is gone); A's calls fail; its own cell is gone.
  3. C, another program as on a node, is on the host; every packet is dropped (the host's machine died without closing
     a socket); C stays, having no limit; then the file on C's node drops the host's machine, and C's session ends.

Run as root (iptables):   python3 harness/test_slow_is_not_gone.py
"""
import json, os, socket, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.dirname(HERE)
API = "/FawcettInnovations.RINA.ram_interface.php"
T = tempfile.mkdtemp(prefix="ws-slow-")
ok = True


def check(c, what, detail=""):
    global ok
    ok = ok and bool(c)
    print("%s  %s%s" % ("PASS" if c else "FAIL", what, ("\n      " + str(detail)[:600]) if (detail and not c) else ""), flush=True)


CLIENT = r'''
import os, sys, time
sys.path.insert(0, sys.argv[1]); import ribbit
name, port, api = sys.argv[2], int(sys.argv[3]), sys.argv[4]
m = ribbit.Memory("127.0.0.1", port, api)
m.write("slowtest", "here", name, {"pid": os.getpid()}, own=True)
print("OPEN", flush=True)
n = 0
while True:
    n += 1
    try:
        m.write("slowtest", "beat." + name, "n", {"n": n})
        m.read("slowtest", "nothing." + name, "", after=0, wait_s=1.0)
        print("ALIVE %d %.1f" % (n, time.time()), flush=True)
    except ribbit.RibbitError as e:
        print("DEAD %d %.1f %s" % (n, time.time(), str(e)[:160]), flush=True); break
'''


def lines(path):
    try: return open(path).read().split("\n")
    except OSError: return []


s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
UP = T + "/machines-up"; open(UP, "w").write("machine-a 127.0.0.1\n")     # a line: the machine's guid and its address
os.environ["FDF_VAR"] = T + "/not-a-node"; os.environ.pop("FDF_FACTS", None)   # this test's own programs are on no node
open(T + "/client.py", "w").write(CLIENT)
env = dict(os.environ, RIBBIT_MACHINES_UP_FILE=UP); env.pop("RIBBIT_CHANNEL_ROLE", None); env.pop("RIBBIT_SESSION_MACHINE", None)
hostlog = open(T + "/host.log", "w")
host = subprocess.Popen([W + "/bin/worldshepherd-ram", "--listen", "127.0.0.1:%d" % port, "--api", API], stdout=hostlog, stderr=hostlog, env=env)
procs = [host]
drops = [["INPUT", "-i", "lo", "-p", "tcp", "--dport", str(port), "-j", "DROP"], ["INPUT", "-i", "lo", "-p", "tcp", "--sport", str(port), "-j", "DROP"]]
dropped = False
try:
    time.sleep(1.5)

    def client(name, machine):
        e = dict(env, FDF_VAR=T + "/not-a-node"); e.pop("RIBBIT_MACHINES_UP_FILE", None); e.pop("FDF_FACTS", None)
        if machine: e.update(RIBBIT_SESSION_MACHINE=machine, RIBBIT_MACHINES_UP_FILE=UP)      # as a program on a node has them
        out = open(T + "/%s.out" % name, "w")
        p = subprocess.Popen([sys.executable, T + "/client.py", W + "/lib", name, str(port), API], stdout=out, stderr=open(T + "/%s.err" % name, "w"), env=e)
        procs.append(p); return p
    a, b = client("A", "machine-a"), client("B", "")
    t0 = time.time()
    while time.time() - t0 < 15 and not (any(l.startswith("ALIVE") for l in lines(T + "/A.out")) and any(l.startswith("ALIVE") for l in lines(T + "/B.out"))):
        time.sleep(0.2)
    sys.path.insert(0, W + "/lib"); import ribbit
    look = ribbit.Memory("127.0.0.1", port, API)
    here = lambda: sorted(c["instance"] for c in look.read("slowtest", "here") if c.get("bag"))
    check(here() == ["A", "B"], "both programs are on the RAM host, each with its own cell there", here())
    said = open(T + "/host.log").read()
    check("1 machine(s) up by the platform's rule" in said, "the host took the file of machines that are up", said[-400:])

    # 1. the path is black for 12 s
    for r in drops: subprocess.run(["iptables", "-I"] + r, check=True)
    dropped = True; t_black = time.time()
    time.sleep(12)
    for r in drops: subprocess.run(["iptables", "-D"] + r, check=True)
    dropped = False; t_light = time.time()
    time.sleep(6)
    la, lb = lines(T + "/A.out"), lines(T + "/B.out")
    a_after = [l for l in la if l.startswith("ALIVE") and float(l.split()[2]) > t_light]
    check(not any(l.startswith("DEAD") for l in la) and a_after and a.poll() is None,
          "A named its machine: 12 s with every packet dropped ended nothing; it is on the same session and working again", la[-4:])
    check(any(l.startswith("DEAD") for l in lb),
          "B named no machine and kept the 5 s limit: its session ended in the blackout", lb[-4:])
    look2 = ribbit.Memory("127.0.0.1", port, API)
    here2 = sorted(c["instance"] for c in look2.read("slowtest", "here") if c.get("bag"))
    check(here2 == ["A"], "A's own cell is still in the memory (its session never ended); B's went with its session", here2)

    # 2. the platform says A's machine is gone
    open(UP + ".tmp", "w").write(""); os.replace(UP + ".tmp", UP); t_gone = time.time()
    t1 = time.time()
    while time.time() - t1 < 10 and not any(l.startswith("DEAD") for l in lines(T + "/A.out")):
        time.sleep(0.1)
    la = lines(T + "/A.out"); dead = [l for l in la if l.startswith("DEAD")]
    took = (float(dead[0].split()[2]) - t_gone) if dead else None
    check(dead and took is not None and took < 3.0, "the machine left the file: the host ended A's session (A's next call failed %s s after)" % ("%.1f" % took if took is not None else "never"), la[-3:])
    time.sleep(0.5)
    here3 = sorted(c["instance"] for c in look2.read("slowtest", "here") if c.get("bag"))
    check(here3 == [], "and A's own cell went with its session", here3)
    said = open(T + "/host.log").read()
    check("the machine machine-a is no longer up by the platform's rule" in said and "1 session(s) of its programs ended here" in said,
          "the host said which machine, and how many sessions it ended", [l for l in said.split("\n") if "MACHINE_GONE" in l][-3:])

    # 3. the RAM host's machine dies without closing a socket, and the platform on the program's own node says it is gone
    UPC = T + "/machines-up-c"; open(UPC, "w").write("machine-c 127.0.0.1\n")
    open(UP + ".tmp", "w").write("machine-c 127.0.0.1\n"); os.replace(UP + ".tmp", UP); time.sleep(0.5)
    ec = dict(env, FDF_VAR=T + "/not-a-node", RIBBIT_SESSION_MACHINE="machine-c", RIBBIT_MACHINES_UP_FILE=UPC); ec.pop("FDF_FACTS", None)
    c = subprocess.Popen([sys.executable, T + "/client.py", W + "/lib", "C", str(port), API], stdout=open(T + "/C.out", "w"), stderr=open(T + "/C.err", "w"), env=ec)
    procs.append(c)
    t2 = time.time()
    while time.time() - t2 < 15 and not any(l.startswith("ALIVE") for l in lines(T + "/C.out")):
        time.sleep(0.2)
    for r in drops: subprocess.run(["iptables", "-I"] + r, check=True)
    dropped = True
    time.sleep(8)                                              # longer than the limit: C has none, and is still there
    still = not any(l.startswith("DEAD") for l in lines(T + "/C.out")) and c.poll() is None
    open(UPC + ".tmp", "w").write(""); os.replace(UPC + ".tmp", UPC); t_said = time.time()
    t3 = time.time()
    while time.time() - t3 < 10 and not any(l.startswith("DEAD") for l in lines(T + "/C.out")):
        time.sleep(0.1)
    lc = lines(T + "/C.out"); deadc = [l for l in lc if l.startswith("DEAD")]
    tookc = (float(deadc[0].split()[2]) - t_said) if deadc else None
    for r in drops: subprocess.run(["iptables", "-D"] + r, check=True)
    dropped = False
    check(still and deadc and tookc is not None and tookc < 3.0,
          "the host's machine went dark (every packet dropped): C waited 8 s, past the limit it does not have; then the platform on C's node said that "
          "machine is gone, and C's session ended %s s after, with no packet from the host" % ("%.1f" % tookc if tookc is not None else "never"), lc[-3:])
finally:
    if dropped:
        for r in drops: subprocess.run(["iptables", "-D"] + r)
    for p in procs:
        try: p.terminate()
        except OSError: pass
print("RESULT %s (work dir %s)" % ("PASS" if ok else "FAIL", T))
sys.exit(0 if ok else 1)
