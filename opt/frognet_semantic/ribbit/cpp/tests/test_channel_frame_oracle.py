#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#                                                              #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#                                                              #
#  This program is free software; you can redistribute it      #
#  and/or modify it under the terms of the GNU General Public  #
#  License as published by the Free Software Foundation;       #
#  version 2 of the License, and no other version.             #
#                                                              #
#  This program is distributed in the hope that it will be     #
#  useful, but WITHOUT ANY WARRANTY; without even the implied  #
#  warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR     #
#  PURPOSE.  See the GNU General Public License for details.   #
#                                                              #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""tests/test_channel_frame_oracle.py -- the C++ frame (src/channel_frame.cpp, through python/channel_codec.py) against the
nodes' own, core/channel_frame.py's Link, on real sockets: version 16 (docs/CHANNEL-FRAME-V16-RULINGS-20261129.md).

    g++ -std=c++17 -O2 -fPIC -fvisibility=hidden -Iinclude -shared src/channel_frame.cpp src/channel_frame_c.cpp -o bin/libchannel_frame.so -lcrypto
    python3 tests/test_channel_frame_oracle.py            (from ribbit/cpp)
"""
import os, sys, socket, threading, queue, hashlib, time, tempfile
HERE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE_DIR, "..", "..", ".."))); sys.path.insert(0, os.path.join(HERE_DIR, "..", "python"))
os.environ.setdefault("CHANNEL_FRAME_LIB", os.path.join(HERE_DIR, "..", "bin"))
from core import channel_frame as F
from core import chorus as _c
import channel_codec as CC
R = "units"; FAILS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)
def secdir(step=0):
    top = tempfile.mkdtemp(prefix="v16x-"); d = os.path.join(top, "channel_secrets"); os.mkdir(d)
    v = hashlib.sha384(b"cross secret").digest()
    open(os.path.join(d, R), "wb").write(v)
    if step: 
        s = v
        for k in range(1, step + 1): s = F.next_secret(s, R, k)
        F.read_secret(R, d); F.keep_secret(R, s, step, d)
    return d
class Py:
    def __init__(self, sock, opener, d, setting):
        self.d, self.setting, self.got, self.said, self.ended, self.mem = d, setting, queue.Queue(), [], None, {}
        self.link = F.Link(sock, ("far", 0), opener, lambda r: self.setting if r == R else None, deliver=lambda *m: self.got.put(m),
                           secret=self.secret, step=self.step, say=self.said.append, learned=self.learned, roles=lambda: [R])
        threading.Thread(target=self.pump, daemon=True).start()
    def secret(self, r):
        if r in self.mem: return self.mem[r][0]
        return F.secret_at(r, (self.setting or {}).get("step") if (self.setting or {}).get("number") else None, self.d)[0]
    def step(self, r):
        if r in self.mem: return self.mem[r][1]
        st = (self.setting or {}).get("step") if (self.setting or {}).get("number") else None
        return st if st is not None else F.read_secret(r, self.d)[1]
    def learned(self, role, number, protection, step, secret):
        # as core/channel_setting.learned does: a frame proved the Role is at a later step than this end's copy says
        self.said.append("LEARNED %d" % step)
        if step > int((self.setting or {}).get("step") or 0) or not (self.setting or {}).get("number"):
            self.mem[role] = (secret, step)
            self.setting = dict(self.setting or {}, number=(self.setting or {}).get("number") or 1, protection=protection, step=step)
            self.link.setting_changed(role)
    def pump(self):
        try: self.link.pump()
        except Exception as e: self.ended = str(e)
    def set(self, s): self.setting = s; self.mem.pop(R, None); self.link.setting_changed(R)
class Cpp:
    def __init__(self, sock, opener, d, setting):
        self.sock, self.got, self.ended = sock, queue.Queue(), None
        self.c = CC.Codec(opener, "far", "", d); self.lock = threading.Lock()
        if setting is not None: self.c.setting(R, setting)
        threading.Thread(target=self.read, daemon=True).start()
    def read(self):
        try:
            while True:
                data = self.sock.recv(65536)
                if not data: self.ended = "closed"; return
                with self.lock:
                    for m in self.c.feed(data): self.got.put(m)
                    while True:
                        u = self.c.next()
                        if u is None: break
                        self.sock.sendall(u)
        except Exception as e: self.ended = str(e)
    def send(self, msg):
        with self.lock: self.sock.sendall(self.c.pack(R, msg))
    def reply(self, m, msg):
        with self.lock: self.sock.sendall(self.c.pack_reply(R, m[1], m[2], msg))
    def set(self, s):
        with self.lock:
            self.c.setting(R, s)
            while True:
                u = self.c.next()
                if u is None: break
                self.sock.sendall(u)
def get(q, t=3):
    try: return q.get(timeout=t)
    except queue.Empty: return None
plain = {"driver": "tcp", "number": 0}
def seal(step=0, p="aes-256-gcm", n=5, d="tcp"): return {"driver": d, "number": n, "protection": p, "step": step}
for cpp_opens in (True, False):
    who = "the C++ end opens" if cpp_opens else "the Python end opens"
    a, b = socket.socketpair(); d1, d2 = secdir(), secdir()
    C = Cpp(a, cpp_opens, d1, dict(plain)); P = Py(b, not cpp_opens, d2, dict(plain))
    snd, rcv = (C, P) if cpp_opens else (P, C)
    def rt(text):
        if cpp_opens:
            C.send(text); m = get(P.got)
            if not m or m[4] != text: return False
            P.link.submit_reply(R, m[1], m[2], b"re:" + text); r = get(C.got)
            return bool(r) and r[4] == b"re:" + text and r[3]
        P.link.submit(R, text); m = get(C.got)
        if not m or m[4] != text: return False
        C.reply(m, b"re:" + text); r = get(P.got)
        return bool(r) and r[4] == b"re:" + text and r[3]
    check(rt(b"plain one"), "%s: a Role that is not sealed, a request and its reply" % who)
    ok = True
    for i, s in enumerate([seal(1), seal(1, "chacha20-poly1305", 6), seal(2, "chacha20-poly1305", 7), seal(3, "aes-256-gcm", 8, "chorus"), seal(3, "aes-256-gcm", 8, "tcp")]):
        first, second = (C, P) if i % 2 == 0 else (P, C)
        if i == 0: first, second = snd, rcv      # sealing: the end that asks is told first (the other way round its plain request is rejected: checked below)
        first.set(dict(s)); ok &= rt(b"after %d a" % i); second.set(dict(s)); ok &= rt(b"after %d b" % i)
    check(ok and C.ended is None and P.ended is None, "%s: sealed, a cipher change, two new keys, a protocol change, one end told before the other each time: every round trip arrives (%s)" % (who, C.c.running().get(R)))
# RECEIVED: each end says how many messages it has every 64, and the other keeps no copy of those
a, b = socket.socketpair(); d1, d2 = secdir(), secdir()
C = Cpp(a, True, d1, seal(0)); P = Py(b, False, d2, seal(0)); ok = True
for i in range(200):
    C.send(b"c %d" % i); m = get(P.got); ok &= bool(m) and m[4] == b"c %d" % i
    if m: P.link.submit_reply(R, m[1], m[2], b"p %d" % i); r = get(C.got); ok &= bool(r) and r[4] == b"p %d" % i
time.sleep(0.3); k = C.c.counts()
check(ok and k["calls"]["received"] == [3, 3] and P.link.calls["received"] == [3, 3] and C.ended is None and P.ended is None,
      "200 round trips on a sealed Role: every one arrives, and each end said RECEIVED 3 times and was told 3 times (C++ %s, Python %s)" % (k["calls"]["received"], P.link.calls["received"]))
# [A_REJECTED_MESSAGE_IS_SEALED_AND_SENT_AGAIN_V1] plain messages for a sealed Role, each way: rejected, their sender told
# under the key, sealed and sent again in order on the same connection (a sealing raises the step: the sealed end is at step 1)
WANT = [b"asked while behind %d" % i for i in range(5)]
a, b = socket.socketpair(); d1, d2 = secdir(), secdir(1)
C = Cpp(a, True, d1, dict(plain)); P = Py(b, False, d2, seal(1))
for w in WANT: C.send(w)
got = [get(P.got, 3.0) for _ in WANT]; k = C.c.counts()
check(all(got) and [g[4] for g in got] == WANT and P.link.rejected >= 1 and k["sent_again"] >= 1 and C.ended is None and P.ended is None and get(P.got, 0.3) is None,
      "the Python end holds the Role sealed: the C++ end's plain messages are rejected (%d), it is told under the key, seals and sends %d again: each arrives once, in order, and the connection stays (%s %s)"
      % (P.link.rejected, k["sent_again"], C.ended, P.ended))
if all(got):
    P.link.submit_reply(R, got[0][1], got[0][2], b"answer"); r = get(C.got)
    check(bool(r) and r[4] == b"answer" and r[3], "and the reply to one of them comes back to the C++ end")
a, b = socket.socketpair(); d1, d2 = secdir(1), secdir()
C = Cpp(a, False, d1, seal(1)); P = Py(b, True, d2, dict(plain))
for w in WANT: P.link.submit(R, w)
got = [get(C.got, 3.0) for _ in WANT]; k = C.c.counts()
check(all(got) and [g[4] for g in got] == WANT and k["not_opened"] >= 1 and P.link.sent_again >= 1 and C.ended is None and P.ended is None and get(C.got, 0.3) is None,
      "the C++ end holds the Role sealed: the Python end's plain messages are rejected (%d), it is told under the key, seals and sends %d again: each arrives once, in order, and the connection stays (%s %s)"
      % (k["not_opened"], P.link.sent_again, C.ended, P.ended))
if all(got):
    C.reply(got[0], b"answer"); r = get(P.got)
    check(bool(r) and r[4] == b"answer" and r[3], "and the reply to one of them comes back to the Python end")
# an end that is behind, each way
a, b = socket.socketpair(); d1, d2 = secdir(0), secdir(3)
C = Cpp(a, True, d1, seal(0)); P = Py(b, False, d2, seal(3))
C.send(b"from behind"); m = get(P.got, 1.0); time.sleep(0.6)
check(m is None and any("moved forward 3 step" in t for t in C.c.said()), "the C++ end is 3 steps behind: the Python end says HERE and the C++ end moves its secret forward")
time.sleep(0.2)
check(C.ended is not None and "said HERE" in C.ended, "and the C++ end, told HERE, ends the connection itself, as it must on a pipe that nothing closes (%s)" % (C.ended or "")[:60])
a, b = socket.socketpair(); C2 = Cpp(a, True, d1, None); C2.c = C.c.__class__(True, "far", "", d1); C2.c.setting(R, seal(3)); P2 = Py(b, False, d2, seal(3))
C2.send(b"again"); m = get(P2.got)
check(m and m[4] == b"again", "and with the Role's setting at that step its next connection's message opens")
a, b = socket.socketpair(); d1, d2 = secdir(4), secdir(0)
C = Cpp(a, False, d1, seal(4)); P = Py(b, True, d2, seal(0))
P.link.submit(R, b"from behind"); m = get(C.got, 1.0); time.sleep(0.6)
check(m is None and any("LEARNED 4" in t for t in P.said), "the Python end is 4 steps behind: the C++ end says HERE and the Python end moves its secret forward")
print("RESULT", "PASS" if not FAILS else "FAIL %d" % len(FAILS), F.BUILD)
sys.exit(1 if FAILS else 0)
