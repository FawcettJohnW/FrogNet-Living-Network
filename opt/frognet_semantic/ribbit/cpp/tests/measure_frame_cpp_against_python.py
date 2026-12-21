#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""tests/measure_frame_cpp_against_python.py -- the v16 frame in C++ (libchannel_frame, called from Python through
python/channel_codec.py, as a daemon would call it) against the nodes' Python frame (core/channel_frame.py's Link).

    g++ -std=c++17 -O2 -fPIC -fvisibility=hidden -Iinclude -shared src/channel_frame.cpp src/channel_frame_c.cpp -o bin/libchannel_frame.so -lcrypto -lpthread
    python3 tests/measure_frame_cpp_against_python.py            (from ribbit/cpp)

Part 1, the key search. A machine holds the secrets of N Roles. The first frame of a new sequence arrives sealed, and
nothing outside the seal says which Role it is for (frame v16). The time to find the Role and take the message:
  Python, Role by Role   core/channel_frame.py as the nodes run it: one Role's secret is walked 100 steps before the next Role is tried
  C++, a thread a Role   libchannel_frame v10: every Role at once on a thread of its own, the one that opens ends the others
Both read each Role's secret from its file, as a node does.

Part 2, sealing and opening. One end sends messages of one size on a sealed Role and the other takes them, over a
socket pair on this machine: messages a second and megabytes a second, each frame, and each cipher.
"""
import os, sys, socket, threading, time, statistics, tempfile, hashlib
HERE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE_DIR, "..", "..", ".."))); sys.path.insert(0, os.path.join(HERE_DIR, "..", "python"))
os.environ.setdefault("CHANNEL_FRAME_LIB", os.path.join(HERE_DIR, "..", "bin"))
from core import channel_frame as F
import channel_codec as CC

QUIET = lambda text: None


def secrets_dir(roles, ahead_role=None, ahead=0, without=None):
    """A machine's secrets directory holding one secret for each Role; `ahead_role`'s is moved `ahead` steps forward."""
    top = tempfile.mkdtemp(prefix="v16m-"); d = os.path.join(top, "channel_secrets"); os.mkdir(d)
    for r in roles:
        if r == without:
            continue
        v = hashlib.sha384(b"measure " + r.encode()).digest()
        open(os.path.join(d, r), "wb").write(v)
        F.read_secret(r, d)                                   # (stored encoded, as a node stores it)
        if r == ahead_role and ahead:
            s = v
            for k in range(1, ahead + 1):
                s = F.next_secret(s, r, k)
            F.keep_secret(r, s, ahead, d)
    return d


def first_unit(role, roles, ahead, size, known):
    """The bytes a C++ end puts on a new connection for its first message of `role`, sealed, at step `ahead`."""
    d = secrets_dir(roles if known else roles + [role], role, ahead)
    c = CC.Codec(True, "far", "", d)
    c.setting(role, {"driver": "tcp", "number": 5, "protection": "aes-256-gcm", "step": ahead})
    return c.pack(role, os.urandom(size))


def python_takes(unit, roles, d):
    """Seconds for a Python Link holding `roles` to take `unit` off a socket: until the message is delivered or the Link ends."""
    a, b = socket.socketpair(); done = threading.Event()
    link = F.Link(b, ("far", 0), False, lambda r: None, deliver=lambda *m: done.set(), say=QUIET,
                  secret=lambda r: F.secret_at(r, None, d)[0], step=lambda r: F.read_secret(r, d)[1], learned=lambda *x: None, roles=lambda: list(roles))
    def pump():
        try: link.pump()
        except Exception: pass
        done.set()
    threading.Thread(target=pump, daemon=True).start()
    time.sleep(0.02)
    t = time.perf_counter(); a.sendall(unit); done.wait(30); took = time.perf_counter() - t
    a.close()
    return took


def cpp_takes(unit, d):
    """Seconds for a C++ codec holding the secrets in `d` to take `unit`: feed() returns the message or says why not."""
    c = CC.Codec(False, "far", "", d)
    t = time.perf_counter()
    try: c.feed(unit)
    except CC.Gone: pass
    try:
        while c.next() is not None: pass                      # (what it owes: HERE, when nothing opened)
    except CC.Gone: pass
    return time.perf_counter() - t


def part1():
    print("Part 1. Milliseconds to find the Role of the first sealed frame of a new sequence and take its 64-byte message (median of 15)")
    print("%-6s %-22s %-11s %22s %22s" % ("Roles", "the frame's Role is", "steps ahead", "Python, Role by Role", "C++, a thread a Role"))
    for n in (4, 8, 16, 32):
        roles = ["role%02d" % i for i in range(n)]
        for where, label in ((0, "first in the list"), (n - 1, "last in the list"), (None, "not held here")):
            for ahead in ((0, 5) if where is not None else (0,)):
                role = roles[where] if where is not None else "elsewhere"
                unit = first_unit(role, roles, ahead, 64, where is not None)
                d = secrets_dir(roles)
                py = statistics.median(python_takes(unit, roles, d) for _ in range(15)) * 1000
                cp = statistics.median(cpp_takes(unit, d) for _ in range(15)) * 1000
                print("%-6d %-22s %-11d %22.2f %22.2f" % (n, label, ahead, py, cp), flush=True)


def stream_python(protection, size, count):
    a, b = socket.socketpair(); d1, d2 = secrets_dir(["units"]), secrets_dir(["units"])
    setting = {"driver": "tcp", "number": 5, "protection": protection, "step": 0}
    got = [0]; done = threading.Event()
    def deliver(*m):
        got[0] += 1
        if got[0] == count: done.set()
    mk = lambda s, opener, d, dl: F.Link(s, ("far", 0), opener, lambda r: setting, deliver=dl, say=QUIET, secret=lambda r: F.secret_at(r, 0, d)[0],
                                         step=lambda r: 0, learned=lambda *x: None, roles=lambda: ["units"])
    A = mk(a, True, d1, lambda *m: None); B = mk(b, False, d2, deliver)
    for L in (A, B): threading.Thread(target=lambda L=L: _quiet(L.pump), daemon=True).start()
    body = os.urandom(size)
    t = time.perf_counter()
    for _ in range(count): A.submit("units", body)
    ok = done.wait(120); took = time.perf_counter() - t
    a.close(); b.close()
    return took if ok else None


def _quiet(f):
    try: f()
    except Exception: pass


def stream_cpp(protection, size, count):
    a, b = socket.socketpair(); d1, d2 = secrets_dir(["units"]), secrets_dir(["units"])
    setting = {"driver": "tcp", "number": 5, "protection": protection, "step": 0}
    A = CC.Codec(True, "far", "", d1); B = CC.Codec(False, "far", "", d2)
    A.setting("units", setting); B.setting("units", setting)
    got = [0]; done = threading.Event()
    def read():
        try:
            while got[0] < count:
                data = b.recv(1 << 20)
                if not data: break
                got[0] += len(B.feed(data))
                while True:
                    u = B.next()
                    if u is None: break
                    b.sendall(u)
        except Exception: pass
        done.set()
    def drain():                                               # (the RECEIVED calls coming back to the sender)
        try:
            while True:
                data = a.recv(1 << 16)
                if not data: break
                A.feed(data)
        except Exception: pass
    threading.Thread(target=read, daemon=True).start(); threading.Thread(target=drain, daemon=True).start()
    body = os.urandom(size)
    t = time.perf_counter()
    for _ in range(count):
        a.sendall(A.pack("units", body))
        while True:
            u = A.next()
            if u is None: break
            a.sendall(u)
    ok = done.wait(120) and got[0] == count; took = time.perf_counter() - t
    a.close(); b.close()
    return took if ok else None


def part2():
    print()
    print("Part 2. One end seals and sends, the other opens and takes, over a socket pair on this machine")
    print("%-18s %-7s %-9s %16s %12s %16s %12s %8s" % ("cipher", "bytes", "messages", "Python msg/s", "Python MB/s", "C++ msg/s", "C++ MB/s", "C++ is"))
    for protection in ("aes-256-gcm", "chacha20-poly1305"):
        for size, count in ((64, 20000), (1200, 20000), (16384, 5000)):
            py = min(x for x in (stream_python(protection, size, count) for _ in range(3)) if x)
            cp = min(x for x in (stream_cpp(protection, size, count) for _ in range(3)) if x)
            print("%-18s %-7d %-9d %16.0f %12.1f %16.0f %12.1f %7.1fx" % (protection, size, count, count / py, count * size / py / 1e6, count / cp, count * size / cp / 1e6, py / cp), flush=True)


if __name__ == "__main__":
    print("%s; %s; %d cores" % (F.BUILD, CC.build() if hasattr(CC, "build") else "libchannel_frame", os.cpu_count()))
    part1()
    if "--search-only" not in sys.argv: part2()
