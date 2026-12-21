#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""core/test_flight_oracle.py -- [EVERYTHING_IS_RECORDED_V1] core/flight.py held to what it says it records.

    python3 -m core.test_flight_oracle
"""
import os
import re
import socket
import sys
import tempfile
import threading
import time

T = tempfile.mkdtemp(prefix="flight-")
SW = os.path.join(T, "switch")
MOD = os.path.join(T, "ours")
os.makedirs(MOD)
open(os.path.join(MOD, "thing.py"), "w").write("def add(a, b, password='x'):\n    return a + b\n")
open(SW, "w").write("events\n")
os.environ.update(FROGNET_FLIGHT_SWITCH=SW, FROGNET_FLIGHT_DIR=os.path.join(T, "rec"), FROGNET_FLIGHT_ROOTS=MOD, FROGNET_FLIGHT_MB="0.05")
os.environ.pop("FROGNET_FLIGHT", None)
sys.path.insert(0, MOD)
from core import flight                                                   # noqa: E402

ok = True


def check(cond, what):
    global ok
    ok = ok and bool(cond)
    print("  %s  %s" % ("PASS" if cond else "FAIL", what), flush=True)


def record():
    out = []
    for n in sorted(os.listdir(flight.DIR)):
        out += open(os.path.join(flight.DIR, n), errors="replace").read().splitlines()
    return out


def has(lines, *parts):
    return any(all(p in l for p in parts) for l in lines)


def switch(word):
    time.sleep(1.1)
    open(SW, "w").write(word + "\n")
    os.utime(SW, (time.time() + 5, time.time() + 5))
    time.sleep(1.1)
    flight.level()


def main():
    flight.start("oracle")
    import thing
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
    port = srv.getsockname()[1]
    got = {}

    def far():
        c, _ = srv.accept()
        got["n"] = len(c.recv(100))
        c.sendall(b"secret-payload-0123456789")
        c.close()
    t = threading.Thread(target=far, name="far-end"); t.start()
    c = socket.socket(); c.connect(("127.0.0.1", port)); c.sendall(b"hello"); c.recv(100); t.join()
    end = c.recv(100)
    c.close()

    def boom():
        raise RuntimeError("it broke here")
    b = threading.Thread(target=boom, name="breaks"); b.start(); b.join()
    flight.ev("oracle.said", count=3, name="alpha", password="hunter2hunter2", blob=b"\x00" * 40)
    time.sleep(1.3)
    L = record()
    check(has(L, "process.start", "level=events"), "the process starting is written, with its level and its file")
    check(has(L, "thread.start", "far-end") and has(L, "thread.end", "far-end"), "a thread starting and ending")
    check(has(L, "sock.connecting") and has(L, "sock.connected", "peer=127.0.0.1:%d" % port) and has(L, "sock.accepted"), "a socket connecting, connected and accepted, with both ends")
    check(end == b"" and has(L, "sock.eof", "the far end closed its side", "tcp[state="), "a read that found the far end gone, with the kernel's counters")
    check(has(L, "sock.close", "this end closes it", "total_retrans="), "this end closing a socket, with the kernel's counters")
    check(has(L, "thread.EXCEPTION", "breaks", "RuntimeError", "boom"), "an exception that ended a thread, with where it was raised")
    check(has(L, "oracle.said", "count=3", "name='alpha'") and not any("hunter2" in l for l in L) and has(L, "password=<str 14 ") and has(L, "blob=<bytes 40B "),
          "a caller's own event: plain values written, a secret and bytes as type, length and fingerprint only")
    check(has(L, "process.is", "threads=", "rss_MB="), "what the process is, once a second")
    check(has(L, "said.err", "RuntimeError: it broke here"), "what the program itself wrote to stderr is on the record too, as written")
    check(not any("secret-payload" in l for l in L) and not has(L, "sock.send") and not any(re.search(r" thr=\S+ call ", l) for l in L), "at events: nothing a socket carried, no send or receive, no call")
    switch("io")
    c2 = socket.socket(); srv2 = socket.socket(); srv2.bind(("127.0.0.1", 0)); srv2.listen(1)
    c2.connect(srv2.getsockname()); a2, _ = srv2.accept(); c2.sendall(b"12345"); a2.recv(10); c2.close(); a2.close()
    L = record()
    check(has(L, "flight.level", "was=events now=io") and has(L, "sock.sendall", "B=5") and has(L, "sock.recv", "B=5"),
          "the switch changed on the running process: at io every send and receive, with its size and time")
    switch("calls")
    thing.add(2, 3, password="swordfish")
    L = record()
    check(has(L, " call ", "thing.py:add", "a=2", "b=3") and has(L, " ret ", "thing.py:add", "-> 5") and not any("swordfish" in l for l in L),
          "at calls: a FrogNet function's call with its arguments and its return with its time; the secret argument is not written")
    switch("off")
    n = len(record()); flight.ev("oracle.quiet", x=1); time.sleep(0.2)
    check(len(record()) <= n + 1 and not has(record(), "oracle.quiet"), "off: nothing more is written")
    switch("events")
    for i in range(3000):
        flight.ev("oracle.fill", i=i, pad="x" * 60)
    names = os.listdir(flight.DIR)
    check(any(x.endswith(".log.1") for x in names) and all(os.path.getsize(os.path.join(flight.DIR, x)) <= flight.CAP + 400 for x in names),
          "a full file becomes .1 and a new one begins; none is larger than its cap (%s)" % sorted(names))
    print("ALL FLIGHT ORACLE CHECKPOINTS PASS" if ok else "FLIGHT ORACLE FAILED", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
