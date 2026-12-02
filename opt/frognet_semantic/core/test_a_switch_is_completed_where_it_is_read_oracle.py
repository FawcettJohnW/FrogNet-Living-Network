#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""core/test_a_switch_is_completed_where_it_is_read_oracle.py -- [A_SWITCH_IS_COMPLETED_WHERE_IT_IS_READ_V1] a switch
of key or algorithm loses nothing and ends nothing, whichever end's own copy of the setting is ahead.

John, 1 Dec 2026, of 3 round trips that failed at a key switch on a slow machine: "This should not be possible."
"Send does not need an ack and it is not retried. It is a tcp socket and is guaranteed in order delivery ... The key is
switched inline and there is no resend." "Fire and forget." "If there is a switch, you do the switch then and there and
do not return from that call until you do."

What happened: the switch call in the stream says "switch" and nothing else, as it should. The far end then looked for
the new key starting from the secret its own PROCESS was on, which its own copy of the Role's setting moves by another
path (its held read). When that copy was already a step past the sender's -- two switches close together, one machine
slower to wake -- nothing it could still compute opened what followed the sender's switch (a secret moves forward
only), it said HERE and ended the connection, and every request on it failed (503).

Now the reader completes the switch where it reads it: the new key is computed from the secret that side of the
connection is using, moved forward. Here one end's own setting and secret file are moved TWO steps on while the other
is still at step 0 and then switches, in the stream, to step 1 and then to step 2. Every message each way must
arrive and neither end may end the connection. On the code before v17 the message after the switch to step 1 does
not arrive.

    python3 core/test_a_switch_is_completed_where_it_is_read_oracle.py <the frognet_semantic directory>
"""
import hashlib
import os
import queue
import socket
import sys
import tempfile
import threading

TOP = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
os.environ.setdefault("CHANNEL_FRAME_LIB", os.path.join(TOP, "ribbit/cpp/bin"))
from core import channel_frame as F, channel_frame_lib as FL, chorus as _ch, openqasm as _oq  # noqa: E402
for _m in (_ch, _oq):
    for _n in ("register", "register_frame_driver", "_register"):
        if hasattr(_m, _n):
            getattr(_m, _n)()
R = "units"
fails = 0


def check(good, what, more=""):
    global fails
    fails += not good
    print("  %s  %s%s" % ("PASS" if good else "FAIL", what, "" if good else "   <-- " + str(more)[-700:]))


def secdir():
    top = tempfile.mkdtemp(prefix="sw-"); d = os.path.join(top, "channel_secrets"); os.mkdir(d)
    open(os.path.join(d, R), "wb").write(hashlib.sha384(b"cross secret").digest()); return d


def end(cls, sock, opener, d, st, said):
    q = queue.Queue()
    kw = dict(deliver=lambda *m: q.put(m), say=said.append, learned=lambda *a: None, roles=lambda: [R])
    if cls is F.Link:
        L = cls(sock, ("far", 0), opener, lambda r: st["s"] if r == R else None,
                secret=lambda r: F.secret_at(r, (st["s"] or {}).get("step") if (st["s"] or {}).get("number") else None, d)[0], step=lambda r: (st["s"] or {}).get("step") or 0, **kw)
    else:
        L = cls(sock, ("far", 0), opener, lambda r: st["s"] if r == R else None, secrets=d, **kw)

    def pump():
        try:
            L.pump()
        except Exception as e:
            q.put(("ENDED", str(e)))
    threading.Thread(target=pump, daemon=True).start()
    return L, q


def scenario(name, ca, cb):
    a, b = socket.socketpair()
    seal = {"driver": "tcp", "number": 5, "protection": "aes-256-gcm", "step": 0}
    stA, stB, dA, dB, saidA, saidB = {"s": dict(seal)}, {"s": dict(seal)}, secdir(), secdir(), [], []
    A, qa = end(ca, a, True, dA, stA, saidA)
    B, qb = end(cb, b, False, dB, stB, saidB)

    def rt(text):
        """a request from A that B must be given, and B's reply that A must be given"""
        A.submit(R, text)
        try:
            m = qb.get(timeout=4)
        except queue.Empty:
            return "B was not given %r" % text
        if m[0] == "ENDED":
            return "B's connection ended: %s" % m[1]
        if m[4] != text:
            return "B was given %r, not %r" % (m[4], text)
        B.submit_reply(R, m[1], m[2], b"re:" + text)
        try:
            r = qa.get(timeout=4)
        except queue.Empty:
            return "A was not given the reply to %r" % text
        if r[0] == "ENDED":
            return "A's connection ended: %s" % r[1]
        return "" if r[4] == b"re:" + text else "A was given %r" % r[4]
    def ow(text):
        """a message from A that B must be given; B says nothing back (so A learns nothing from B's stream)"""
        A.submit(R, text)
        try:
            m = qb.get(timeout=4)
        except queue.Empty:
            return "B was not given %r" % text
        return "B's connection ended: %s" % m[1] if m[0] == "ENDED" else ("" if m[4] == text else "B was given %r, not %r" % (m[4], text))
    why = rt(b"both at step 0")
    check(not why, "%s: sealed, both ends at step 0: a round trip" % name, why)
    # B's own setting and its secret file go two steps on (two key switches reached it; the earlier secrets are gone)
    v = F.read_secret(R, dB)[0]
    for k in (1, 2):
        v = F.next_secret(v, R, k)
        F.keep_secret(R, v, k, dB)
    stB["s"] = dict(seal, number=7, step=2)
    B.setting_changed(R)
    why = ow(b"A still at step 0, B's own setting at step 2")
    check(not why, "%s: the far end's own setting is two steps on and this end has not switched: its frames still open there" % name, why)
    stA["s"] = dict(seal, number=6, step=1)
    A.setting_changed(R)
    why = ow(b"A switched in the stream to step 1")
    check(not why, "%s: this end switches in the stream to step 1, which the far end's own secret is already past: what follows the switch opens (it did not before v17: HERE, the connection ended, the request lost)" % name, why)
    why = rt(b"A at step 1, and B's reply, switched in its stream to step 2")
    check(not why, "%s: a round trip: the reply, which the far end switched in its own stream to step 2, opens here" % name, why)
    stA["s"] = dict(seal, number=7, step=2, protection="chacha20-poly1305")
    A.setting_changed(R)
    why = rt(b"A switched to step 2 and another algorithm")
    check(not why, "%s: and to step 2 with another algorithm in the same switch" % name, why)
    for i in range(40):
        why = why or rt(b"after it all %d" % i)
    check(not why and A.broken is None and B.broken is None and not any("HERE" in t for t in saidA + saidB),
          "%s: 40 more round trips; neither end ended the connection and nobody said HERE" % name, why or A.broken or B.broken or [t for t in saidA + saidB if "HERE" in t][:1])


for name, ca, cb in (("library to library", FL.Link, FL.Link), ("library opens to Python", FL.Link, F.Link), ("Python opens to library", F.Link, FL.Link), ("Python to Python", F.Link, F.Link)):
    try:
        scenario(name, ca, cb)
    except Exception as e:
        check(False, "%s: ran" % name, "%s: %r" % (type(e).__name__, e))
print("RESULT", "PASS" if not fails else "FAIL %d" % fails, F.BUILD, FL.LIBRARY)
sys.exit(1 if fails else 0)
