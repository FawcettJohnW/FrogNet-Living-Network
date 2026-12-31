#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""core/test_a_recording_opens_nothing.py -- [A_KEY_IS_ONE_CONNECTIONS_V1] what somebody recorded opens nothing anywhere else.

A Role's traffic is sealed under a key made for one connection and one direction of it. Somebody who can record a sealed
connection and can open a connection of his own, and who holds no secret, plays back what he has. Nothing of it is taken:

  1  the bytes of one connection, played into a new connection to the same end
  2  the bytes an end sent, played back at an end that opened a connection (bounced)
  3  the far end's bytes of one connection, played to an end that opens another
  4  the same, when he has first taken the other end's opening and answers with the recorded one
  5  the same message on two connections, and in the two directions of one, is not the same bytes, and has not the same key
  6  and the honest ends of all of these go on working

For core/channel_frame.py, for the library the daemon and the proxy load (ribbit/cpp), and for fdf's roleframe.py.

    python3 core/test_a_recording_opens_nothing.py          exit 0 only if every line is PASS
"""
import hashlib
import os
import queue
import socket
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
os.environ.setdefault("CHANNEL_FRAME_LIB", os.path.join(HERE, "..", "ribbit", "cpp", "bin"))
from core import channel_frame as F, channel_frame_lib as FL          # noqa: E402

R, SECRET = "water", hashlib.sha384(b"the Role's secret").digest()
SETTING = {"driver": "tcp", "number": 7, "protection": "aes-256-gcm", "step": 0}
FAILS = 0


def check(ok, what):
    global FAILS
    FAILS += not ok
    print("  [%s] %s" % ("PASS" if ok else "FAIL", what), flush=True)


def secrets_dir():
    d = os.path.join(tempfile.mkdtemp(prefix="recording-"), "channel_secrets")
    os.mkdir(d)
    with open(os.path.join(d, R), "wb") as f:
        f.write(SECRET)
    return d


class End:
    def __init__(self, cls, sock, opener):
        self.taken, self.why, self.sock = queue.Queue(), None, sock
        kw = dict(deliver=lambda *m: self.taken.put(m[4]), say=lambda t: None, learned=lambda *a: None, roles=lambda: [R])
        if cls is F.Link:
            self.link = F.Link(sock, ("far", 0), opener, lambda r: SETTING if r == R else None, secret=lambda r: SECRET, step=lambda r: 0, **kw)
        else:
            self.link = FL.Link(sock, ("far", 0), opener, lambda r: SETTING if r == R else None, secrets=secrets_dir(), **kw)
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        try:
            self.link.pump()
        except Exception as e:
            self.why = str(e)
            self.link.close()

    def get(self, wait=5.0):
        try:
            return self.taken.get(timeout=wait)
        except queue.Empty:
            return None


class Tap:
    """A wire with somebody on it: what each end sends is passed on, and kept."""
    def __init__(self):
        self.a, a = socket.socketpair()
        self.b, b = socket.socketpair()
        self.from_a, self.from_b = bytearray(), bytearray()
        for x, y, keep in ((a, b, self.from_a), (b, a, self.from_b)):
            threading.Thread(target=self._pass, args=(x, y, keep), daemon=True).start()

    @staticmethod
    def _pass(x, y, keep):
        while True:
            try:
                d = x.recv(65536)
                if not d:
                    return
                keep += d
                y.sendall(d)
            except OSError:
                return


def frames(b):
    out, i = [], 0
    while i < len(b):
        n = shift = 0
        while True:
            c = b[i]; i += 1; n |= (c & 0x7F) << shift; shift += 7
            if not c & 0x80:
                break
        out.append(bytes(b[i:i + n])); i += n
    return out


def sealed(b):
    return [f[13:] for f in frames(b) if f[:1] == b"\x01"]


def shares(x, y, n=8):
    seen = {f[i:i + n] for f in x for i in range(len(f) - n + 1)}
    return any(f[i:i + n] in seen for f in y for i in range(len(f) - n + 1))


def one(name, cls):
    print("== " + name)
    t = Tap()
    A, B = End(cls, t.a, True), End(cls, t.b, False)
    A.link.submit(R, b"OPEN VALVE 4")
    got = B.get()
    B.link.submit_on(0, R, b"VALVE 4 IS OPEN")
    back = A.get()
    check(got == b"OPEN VALVE 4" and back == b"VALVE 4 IS OPEN", "the honest ends: a message each way arrives")
    time.sleep(0.2)
    asked, answered = bytes(t.from_a), bytes(t.from_b)
    check(b"VALVE" not in asked + answered, "the recording shows neither message")

    x, y = socket.socketpair(); N = End(cls, y, False)
    x.sendall(asked)
    check(N.get(1.5) is None, "1 the recording, played into a new connection to the same end: nothing is taken (%s)" % (N.why or "")[:90])
    x, y = socket.socketpair(); N = End(cls, y, True)
    x.sendall(asked)
    check(N.get(1.5) is None, "2 what an end sent, bounced back at an end that opened a connection: nothing is taken")
    x, y = socket.socketpair(); N = End(cls, y, True)
    x.sendall(answered)
    check(N.get(1.5) is None, "3 the far end's bytes, played to an end that opens another connection: nothing is taken")
    x, y = socket.socketpair(); N = End(cls, y, True); N.link.submit(R, b"READ 4")
    x.settimeout(1.0)
    try:
        x.recv(65536)
    except OSError:
        pass
    x.sendall(answered)
    check(N.get(1.5) is None, "4 the same, once the new connection has said its opening and asked: nothing is taken")

    t2 = Tap(); A2, B2 = End(cls, t2.a, True), End(cls, t2.b, False)
    A2.link.submit(R, b"OPEN VALVE 4"); again = B2.get(); B2.link.submit_on(0, R, b"OPEN VALVE 4"); A2.get(); time.sleep(0.2)
    s1, s2, s3 = sealed(asked), sealed(bytes(t2.from_a)), sealed(bytes(t2.from_b))
    check(again == b"OPEN VALVE 4" and s1 and s2 and s3 and not shares(s1, s2) and not shares(s2, s3), "5 one message on two connections and in both directions of one: no 8 sealed bytes in common")
    if hasattr(F, "connection_key"):
        ours, theirs = os.urandom(32), os.urandom(32)
        k = [F.connection_key(F.key_for(SECRET, R), o, a, w) for o, a, w in ((ours, theirs, True), (ours, theirs, False), (theirs, ours, True), (ours, os.urandom(32), True))]
        check(len(set(k)) == 4, "5 the key differs by connection and by direction")
    else:
        check(False, "5 the key differs by connection and by direction (one key is made for every connection and both directions)")
    A.link.submit(R, b"STILL HERE"); B.link.submit_on(0, R, b"SO AM I")
    check(B.get() == b"STILL HERE" and A.get() == b"SO AM I", "6 the honest connection goes on")


def roleframe():
    print("== fdf's roleframe.py, against the library")
    sys.path.insert(0, os.path.join(HERE, "..", "..", "fdf", "src", "fdf-source", "fdf", "lib", "python"))
    os.environ["FROGNET_CORE"], os.environ["FROGNET_CHANNEL_SECRETS"] = HERE, secrets_dir()
    import roleframe as RF
    t = Tap(); B = End(FL.Link, t.b, False); c = RF.Conn(t.a, R); c.sendall(b"HELLO MEMORY")
    ok = B.get() == b"HELLO MEMORY"; B.link.submit_on(0, R, b"HELLO CLIENT")
    ok = ok and c.recv(100) == b"HELLO CLIENT"; time.sleep(0.2)
    check(ok, "a client's session and the memory's answer")
    x, y = socket.socketpair(); N = End(FL.Link, y, False); x.sendall(bytes(t.from_a))
    check(N.get(1.5) is None, "1 its recording, played into a new connection: nothing is taken")
    x, y = socket.socketpair(); x.settimeout(2); y.settimeout(2)
    x.sendall(bytes(t.from_b))
    try:
        n = RF.Conn(y, R); n.sendall(b"READ"); got = n.recv(100)
    except OSError:
        got = None
    check(not got, "3 the memory's bytes, played to a client that opens another session: nothing is taken")


one("core/channel_frame.py", F.Link)
one("the library (%s)" % FL.LIBRARY[:30], FL.Link)
roleframe()
print("RESULT %s" % ("FAIL (%d)" % FAILS if FAILS else "PASS"))
os._exit(1 if FAILS else 0)
