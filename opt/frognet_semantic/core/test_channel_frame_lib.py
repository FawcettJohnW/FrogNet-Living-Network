#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""core/test_channel_frame_lib.py -- core/channel_frame_lib.Link (the frame done by libchannel_frame) against itself and
against core/channel_frame.Link, on socket pairs.   python3 core/test_channel_frame_lib.py <the frognet_semantic directory>"""
import os, sys, socket, threading, queue, hashlib, tempfile, time
sys.path.insert(0, sys.argv[1]); os.environ["CHANNEL_FRAME_LIB"] = os.path.join(sys.argv[1], "ribbit/cpp/bin")
from core import channel_frame as F, channel_frame_lib as FL, chorus as _ch, openqasm as _oq
for _m in (_ch, _oq):
    for _n in ("register", "register_frame_driver", "_register"):
        if hasattr(_m, _n): getattr(_m, _n)()
R = "units"
def secdir():
    top = tempfile.mkdtemp(prefix="lk-"); d = os.path.join(top, "channel_secrets"); os.mkdir(d)
    open(os.path.join(d, R), "wb").write(hashlib.sha384(b"cross secret").digest()); return d
def end(cls, sock, opener, d, st):
    q = queue.Queue(); kw = dict(deliver=lambda *m: q.put(m), say=lambda t: None, learned=lambda *a: None, roles=lambda: [R])
    if cls is F.Link: L = cls(sock, ("far", 0), opener, lambda r: st["s"] if r == R else None, secret=lambda r: F.secret_at(r, (st["s"] or {}).get("step") if (st["s"] or {}).get("number") else None, d)[0], step=lambda r: (st["s"] or {}).get("step") or 0, **kw)
    else: L = cls(sock, ("far", 0), opener, lambda r: st["s"] if r == R else None, secrets=d, **kw)
    def pump():
        try: L.pump()
        except Exception as e: q.put(("ENDED", str(e)))
    threading.Thread(target=pump, daemon=True).start(); return L, q
fails = 0
for name, ca, cb in (("library to library", FL.Link, FL.Link), ("library opens to Python", FL.Link, F.Link), ("Python opens to library", F.Link, FL.Link)):
    a, b = socket.socketpair(); st = {"s": {"driver": "tcp", "number": 0}}
    A, qa = end(ca, a, True, secdir(), st); B, qb = end(cb, b, False, secdir(), st); ok = True; ids = []
    def rt(text):
        A.submit(R, text, ids.append); m = qb.get(timeout=5)
        if m[0] == "ENDED" or m[4] != text: return False
        B.submit_reply(R, m[1], m[2], b"re:" + text); r = qa.get(timeout=5)
        return r[0] != "ENDED" and r[4] == b"re:" + text and r[3] and F.packet_id(r[2], r[1], False) == ids[-1]
    try:
        ok &= rt(b"plain")
        for s in ({"driver": "tcp", "number": 5, "protection": "aes-256-gcm", "step": 0}, {"driver": "chorus", "number": 6, "protection": "chacha20-poly1305", "step": 0}, {"driver": "tcp", "number": 0}):
            st["s"] = s; A.setting_changed(R); B.setting_changed(R)
            for i in range(70): ok &= rt(b"m %d %s" % (i, s["driver"].encode()))
        named = B.named_to_this_end()
        B.submit_on(0, R, b"of its own accord"); m = qa.get(timeout=5); ok &= m[4] == b"of its own accord" and not m[3] and named == {0: R}
        ok &= A.running()[R]["driver"] == "tcp" and A.broken is None and B.broken is None
    except Exception as e:
        ok = False; print("   ", type(e).__name__, e)
    print(("PASS  " if ok else "FAIL  ") + name + ": plain, sealed, a cipher and protocol change, unsealed, 211 round trips, packet IDs, a message on a named sequence"); fails += not ok
# An end a step behind, on a connection nothing closes (a wire session's pipe): it is told HERE, takes the step, ends the
# connection itself, and its next connection is in step. (Simulator, 1 Dec 2026, machines told only auto.)
import shutil
def behind_then_in_step():
    d_old, d_new = secdir(), secdir()
    v = hashlib.sha384(b"cross secret").digest(); F.read_secret(R, d_new); F.keep_secret(R, F.next_secret(v, R, 1), 1, d_new)
    process = {"step": None}                                   # the step this process is on, as core/channel_setting keeps it
    def learned(role, number, protection, step, secret): process["step"] = step
    sealed_no_step = {"driver": "tcp", "number": 5, "protection": "aes-256-gcm"}          # told the number, not yet the setting
    sealed_at_1 = dict(sealed_no_step, step=1)
    def pair():
        a, b = socket.socketpair(); qa, qb = queue.Queue(), queue.Queue(); said = []
        A = FL.Link(a, ("far", 0), True, lambda r: sealed_no_step if r == R else None, deliver=lambda *m: qa.put(m), say=said.append,
                    learned=learned, roles=lambda: [R], secrets=d_old, step=lambda r: process["step"])
        B = FL.Link(b, ("far", 0), False, lambda r: sealed_at_1 if r == R else None, deliver=lambda *m: qb.put(m), say=lambda t: None,
                    learned=lambda *x: None, roles=lambda: [R], secrets=d_new, step=lambda r: 1)
        ended = {}
        def pump(L, name):
            try: L.pump()
            except Exception as e:
                ended[name] = str(e)
                L.close()                                      # (as core/channel_carrier.py does when its reader ends)
        for L, name in ((A, "A"), (B, "B")): threading.Thread(target=pump, args=(L, name), daemon=True).start()
        return A, B, qa, qb, ended, (a, b)
    A, B, qa, qb, ended, socks = pair()
    for i in range(3): A.submit(R, b"sealed a step behind %d" % i)      # (more bytes behind the frame that does not open)
    try: m = qb.get(timeout=1.0)
    except queue.Empty: m = None
    time.sleep(0.5)
    first = m is None and process["step"] == 1 and "said HERE" in ended.get("A", "") and "opens under no key" in (ended.get("B", "") + (B.broken or ""))
    A2, B2, qa2, qb2, ended2, socks2 = pair()                   # (the sockets of the first pair are left open: nothing closed them)
    A2.submit(R, b"in step now")
    try: m2 = qb2.get(timeout=3.0)
    except queue.Empty: m2 = None
    return first and m2 is not None and m2[4] == b"in step now" and not ended2, (m, process, ended, ended2)
ok, why = behind_then_in_step()
print(("PASS  " if ok else "FAIL  ") + "an end a step behind on a connection nothing closes: told HERE it takes the step, ends the connection, and its next connection's message opens" + ("" if ok else "  %r" % (why,)))
fails += not ok
print("RESULT", "PASS" if not fails else "FAIL %d" % fails, FL.BUILD, FL.LIBRARY)
