#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""core/test_channel_frame_oracle.py -- what the channel frame, version 16, must do (John, 29 Nov 2026;
docs/CHANNEL-FRAME-V16-RULINGS-20261129.md), checked between two ends on a real socket pair in one process.

    python3 core/test_channel_frame_oracle.py
"""
import time
import os, sys, socket, tempfile, threading, queue, hashlib, time
sys.path.insert(0, ".")
from core import channel_frame as F
from core import chorus as _c
R = "units"
def mk(name, step=0, secret=hashlib.sha384(b"s0").digest()):
    d = tempfile.mkdtemp(prefix="v16-" + name); os.environ["FROGNET_NODE_VALUE"] = ""
    nv = os.path.join(os.path.dirname(d), "nv-" + name); open(nv, "wb").write(os.urandom(48).hex().encode())
    sec = secret
    for k in range(1, step + 1): sec = F.next_secret(sec, R, k)
    open(os.path.join(d, R), "wb").write(sec if step == 0 else b"")
    return d, sec
class End:
    def __init__(self, name, sock, opener, secret, step, setting):
        self.name, self.setting, self.sec, self.step, self.taken, self.said = name, dict(setting), [secret, step], step, queue.Queue(), []
        self.link = F.Link(sock, (name, 1), opener, lambda r: self.setting if r == R else None, deliver=lambda *m: self.taken.put(m),
                           secret=lambda r: self.sec[0], step=lambda r: self.sec[1], say=self.said.append, learned=self.learned, roles=lambda: [R])
        self.why = None
        threading.Thread(target=self.pump, daemon=True).start()
    def learned(self, role, number, protection, step, secret):
        # as core/channel_setting.learned does: what a frame of the Role proved is what this end runs
        self.sec = [secret, step]; self.said.append("LEARNED step %d" % step)
        self.setting = dict(self.setting or {}, number=number or 1, protection=protection, step=step)
        self.link.setting_changed(R)
    def pump(self):
        try: self.link.pump()
        except Exception as e:
            self.why = str(e)
            self.link.close()                    # as the carrier does when a connection's reading ends
def pair(a_step, b_step, a_set, b_set):
    base = hashlib.sha384(b"s0").digest()
    def at(n):
        s = base
        for k in range(1, n + 1): s = F.next_secret(s, R, k)
        return s
    x, y = socket.socketpair()
    return End("a", x, True, at(a_step), a_step, a_set), End("b", y, False, at(b_step), b_step, b_set), at
ok = True
def check(c, what):
    global ok; ok &= bool(c); print("  [%s] %s" % ("PASS" if c else "FAIL", what), flush=True)
def get(e, t=3):
    try: return e.taken.get(timeout=t)
    except queue.Empty: return None
plain = {"driver": "tcp", "number": 0}
seal = {"driver": "tcp", "number": 77, "protection": "aes-256-gcm", "step": 0}
# 1 unsealed
A, B, at = pair(0, 0, plain, plain)
A.link.submit(R, b"one"); m = get(B)
check(m and m[4] == b"one", "1 a Role that is not sealed: the message arrives plain")
B.link.submit_reply(R, m[1], m[2], b"re"); m2 = get(A)
check(m2 and m2[4] == b"re" and m2[3], "1 the reply arrives")
# 2 seal at a point in the stream; the receiver's copy of the setting not yet read
A.setting = dict(seal); A.link.setting_changed(R)
A.link.submit(R, b"two"); m = get(B)
check(m and m[4] == b"two" and any("SWITCH ENCRYPTION read" in t for t in B.said), "2 sealed at a point in the stream: the far end, which holds the secret, opens what follows")
# 3 nothing of a sealed Role is readable on the wire
x, y = socket.socketpair(); raw = []
E = End("e", x, True, at(0), 0, seal); y.sendall(b"\x21\x02" + os.urandom(32)); E.link.submit(R, b"secret-message-body"); time.sleep(0.3); y.setblocking(False)
try: raw = y.recv(65536)
except Exception: raw = b""
check(raw and b"units" not in raw and b"secret-message-body" not in raw and b"TCP" not in raw.upper()[:0] + raw, "3 a sealed Role's frames show no name, no protocol word and no content (%d bytes)" % len(raw))
# 4 new key: the secret one step on; b follows from the stream alone
B.setting = dict(seal)
A.sec = [at(1), 1]; A.setting = dict(seal, number=78, step=1); A.link.setting_changed(R)
A.link.submit(R, b"three"); m = get(B)
check(m and m[4] == b"three" and any("moved forward 1 step" in t for t in B.said), "4 a new key is the secret one step on: the far end computes it and opens")
# 5 change of cipher
A.setting = dict(A.setting, protection="chacha20-poly1305", number=79); A.link.setting_changed(R)
A.link.submit(R, b"four"); m = get(B)
check(m and m[4] == b"four", "5 a change of cipher at a point in the stream")
# 6 a plain message for a sealed Role is "a hacker trying to break in" (John, 1 Dec 2026): not taken, and nothing said back
# ([A_PLAIN_MESSAGE_FOR_A_SEALED_ROLE_IS_NOT_TAKEN_AND_NOT_ANSWERED_V1]; until v18 its sender was told REJECTED and sent it again)
A2, B2, at = pair(0, 0, plain, seal); time.sleep(0.2)       # (the two openings have crossed)
was6 = A2.link.received
for i in range(5): A2.link.submit(R, b"plain for a sealed Role %d" % i)
got6 = [get(B2, 0.6) for _ in range(5)]
time.sleep(0.3)
check(not any(got6) and B2.link.rejected == 5 and A2.link.received == was6 and A2.why is None and B2.why is None,
      "6 five plain messages for a sealed Role: none is taken (%d counted), nothing at all is sent back to their sender (%d bytes), and the connection stays"
      % (B2.link.rejected, A2.link.received - was6))
A2.setting = dict(seal); A2.link.setting_changed(R)
A2.link.submit(R, b"sealed now"); m6 = get(B2, 3.0)
check(m6 and m6[4] == b"sealed now", "6 and once that end's own setting says sealed and it switches in its stream, what it sends is taken")
# 6b [A_SIDE_IS_PLAIN_UNTIL_ITS_SENDERS_SWITCH_IS_READ_V1] the receiver's own held read wakes first: it holds the Role sealed
# while the sender, still plain, has messages in flight. They were written before the sender's switch: they are taken. After the
# sender's switch is read on that side, a plain message on it is not.
A3, B3, at = pair(0, 0, plain, plain)
A3.link.submit(R, b"plain, the Role is not sealed"); m = get(B3)
B3.setting = dict(seal); B3.link.setting_changed(R)                    # the receiver's copy of the setting seals the Role first
A3.link.submit(R, b"in flight before the sender's switch"); m2 = get(B3, 3.0)
check(m and m2 and m2[4] == b"in flight before the sender's switch" and B3.link.rejected == 0 and B3.why is None,
      "6b the receiver seals first: a plain message its sender wrote before its own switch is taken (none refused)")
A3.setting = dict(seal); A3.link.setting_changed(R)                    # now the sender's held read wakes: its switch goes into the stream
A3.link.submit(R, b"sealed after the switch"); m3 = get(B3, 3.0)
check(m3 and m3[4] == b"sealed after the switch", "6b the sender switches in its stream and what follows, sealed, is taken")
# 7 an end that is behind: a at step 0, b (the Role) at step 3. a's frame cannot open at b; b says HERE; a moves forward
A3, B3, at = pair(0, 3, seal, dict(seal, step=3))
A3.link.submit(R, b"from behind"); m = get(B3, 1.0); time.sleep(0.5)
check(m is None and any("LEARNED step 3" in t for t in A3.said), "7 an end 3 steps behind is told where the Role is and moves its secret forward (%s)" % [t for t in A3.said if "LEARNED" in t])
A4x, B4x = socket.socketpair()
A4 = End("a", A4x, True, A3.sec[0], A3.sec[1], dict(seal, step=3)); B4 = End("b", B4x, False, at(3), 3, dict(seal, step=3))
A4.link.submit(R, b"again"); m = get(B4)
check(m and m[4] == b"again", "7 and on its next connection its message opens")
# 8 no secret
A5x, B5x = socket.socketpair()
def nosec(r): raise F.DoesNotOpen("no secret")
B5 = End("b", B5x, False, at(0), 0, seal); B5.link._secret = nosec; B5.link._roles = lambda: []
A5 = End("a", A5x, True, at(0), 0, seal); A5.link.submit(R, b"x"); m = get(B5, 1.0); time.sleep(0.2)
check(m is None and B5.why and "opens under no key" in B5.why, "8 an end with no secret for the Role takes nothing of it")
# 9 a sealed frame taken twice (on its own connection: another connection opens none of it, test_a_recording_opens_nothing.py)
A6x, B6x = socket.socketpair(); tap, tapb = socket.socketpair()
A6 = End("a", A6x, True, at(0), 0, seal); B6 = End("b", tapb, False, at(0), 0, seal); A6.link.submit(R, b"once")
B6x.sendall(tap.recv(34)); time.sleep(0.3); raw = B6x.recv(65536); tap.sendall(raw); m = get(B6)
# replay only the last frame (the message), which is after the name frame
import io
def frames(b):
    out = []; i = 0
    while i < len(b):
        n = b[i]; assert n < 128; out.append(b[i:i + 1 + n]); i += 1 + n
    return out
fr = frames(raw); tap.sendall(fr[-1]); time.sleep(0.4)
check(m and m[4] == b"once" and get(B6, 0.5) is None and B6.why and "already taken" in B6.why, "9 a sealed frame put on the connection a second time is refused")

# ---- more than one Role on a connection, each with its own secret; protocols; many changes under traffic
from core import openqasm as _oq
_oq.register()
import hmac as _hmac
check(F.key_for(b"k" * 48, "units") == _hmac.new(b"k" * 48, b"frognet channel key\nunits", hashlib.sha384).digest()[:32]
      and F.key_for(b"k" * 48, "units") != F.key_for(b"k" * 48, "warning"),
      "10 the key is the first 32 bytes of HMAC-SHA384(the Role's secret, the Role's name): two Roles given the same secret have different keys")

class Many:
    def __init__(self, name, sock, opener, settings, secrets):
        self.settings, self.secrets, self.taken, self.said, self.why = settings, secrets, queue.Queue(), [], None
        def sec(r):
            if r not in self.secrets: raise F.DoesNotOpen("this machine holds no secret for %r" % r)
            return self.secrets[r][0]
        self.link = F.Link(sock, (name, 1), opener, lambda r: self.settings.get(r), deliver=lambda *m: self.taken.put(m), secret=sec,
                           step=lambda r: self.secrets[r][1], say=self.said.append, learned=lambda role, n, p, st, se: self.secrets.__setitem__(role, [se, st]),
                           roles=lambda: list(self.secrets))
        threading.Thread(target=self.pump, daemon=True).start()
    def pump(self):
        try: self.link.pump()
        except Exception as e:
            self.why = str(e)
            self.link.close()                    # as the carrier does when a connection's reading ends
    def set(self, role, **ch):
        self.settings[role] = dict(self.settings.get(role) or {}, **ch); self.link.setting_changed(role)
def sec_of(r, step=0):
    v = hashlib.sha384(("the secret of " + r).encode()).digest()
    for k in range(1, step + 1): v = F.next_secret(v, r, k)
    return [v, step]
def both(set_a, set_b, roles_a, roles_b):
    x, y = socket.socketpair()
    return (Many("a", x, True, set_a, {r: sec_of(r) for r in roles_a}), Many("b", y, False, set_b, {r: sec_of(r) for r in roles_b}))
sealed = lambda n=1, p="aes-256-gcm", st=0, d="tcp": {"driver": d, "number": n, "protection": p, "step": st}
M, N = both({"units": sealed(), "warning": {"driver": "chorus", "number": 0}, "water": sealed(p="chacha20-poly1305")},
            {"units": sealed(), "warning": {"driver": "chorus", "number": 0}, "water": sealed(p="chacha20-poly1305")},
            ["units", "water", "warning"], ["units", "water", "warning"])
for i, r in enumerate(["units", "warning", "water", "units", "water", "warning"]):
    M.link.submit(r, ("m%d for %s" % (i, r)).encode())
got = [get(N) for _ in range(6)]
check(all(g for g in got) and [(g[0], g[4]) for g in got] == [(r, ("m%d for %s" % (i, r)).encode()) for i, r in enumerate(["units", "warning", "water", "units", "water", "warning"])],
      "11 three Roles on one connection, two sealed with their own secrets and ciphers and one plain: each message goes to its Role, in order")
for g in got: N.link.submit_reply(g[0], g[1], g[2], b"re:" + g[4])
back = [get(M) for _ in range(6)]
check(all(b for b in back) and [b[4] for b in back] == [b"re:" + g[4] for g in got] and all(b[3] for b in back), "11 and each reply comes back on its request's sequence")
N.link.submit_on(got[0][1], "units", b"a fire")
f = get(M)
check(f and f[0] == "units" and f[4] == b"a fire" and not f[3], "12 a message the far end sends of its own accord on a sequence named to it arrives (a held read's fire)")
# protocols switched under traffic, the key and the cipher changed between, each end told at a different moment
ok_all, sent = True, 0
order = [("driver", "chorus"), ("key", 1), ("driver", "openqasm"), ("cipher", "chacha20-poly1305"), ("key", 2), ("driver", "tcp"), ("key", 3), ("cipher", "aes-256-gcm")]
cur = dict(sealed())
for what, val in order:
    if what == "driver": cur = dict(cur, driver=val)
    elif what == "cipher": cur = dict(cur, protection=val, number=cur["number"] + 1)
    else:
        cur = dict(cur, step=val, number=cur["number"] + 1)
    first, second = (M, N) if sent % 2 == 0 else (N, M)
    for end in (first, second):
        if what == "key": end.secrets["units"] = sec_of("units", val)
        end.set("units", **cur)
        for k in range(5):
            M.link.submit("units", b"to-n %d" % sent); a = get(N)
            N.link.submit("units", b"x") if False else None
            ok_all &= bool(a) and a[4] == b"to-n %d" % sent
            if a:
                N.link.submit_reply("units", a[1], a[2], b"to-m %d" % sent); b = get(M)
                ok_all &= bool(b) and b[4] == b"to-m %d" % sent
            sent += 1
check(ok_all and M.why is None and N.why is None, "13 eight changes of protocol, key and cipher under traffic, one end told before the other each time: %d round trips, none lost (%s)"
      % (sent, M.link.running().get("units")))
# what is no registered protocol's word ends the connection
P, Q = both({"warning": {"driver": "tcp", "number": 0}}, {"warning": {"driver": "tcp", "number": 0}}, ["warning"], ["warning"])
P.link.submit("warning", b"ok"); get(Q)
body = F.PLAIN + P.link._id_out(F.packet_id(9, 0, False)) + b"XXXXnot a protocol"
P.link.sock.sendall(F._varint(len(body)) + body); time.sleep(0.4)
check(Q.why and "no registered protocol's word" in Q.why, "14 data that begins with no registered protocol's word ends the connection with the reason")
# an end that holds a setting says the Role is not sealed, and the far end seals: sealed frames are taken (the holder of the secret may seal)
P2, Q2 = both({"units": sealed()}, {"units": {"driver": "tcp", "number": 0}}, ["units"], ["units"])
P2.link.submit("units", b"sealed first"); g = get(Q2)
check(g and g[4] == b"sealed first", "15 an end that has not read the setting yet takes the Role's sealed frames: it holds the secret")
# 16 an unseal reaches an end whose copy of the setting is a moment behind; a forged switch does not
U, V = both({"units": sealed(1)}, {"units": sealed(1)}, ["units"], ["units"])
U.link.submit("units", b"sealed"); g = get(V)
U.set("units", number=0); U.link.submit("units", b"plain after the switch"); g2 = get(V)
check(g and g2 and g2[4] == b"plain after the switch" and V.why is None and V.link.rejected == 0,
      "16 the sender, which holds the secret, says under the key that it is switching and goes plain: what follows on that sequence is taken")
W, X = both({"units": {"driver": "tcp", "number": 0}}, {"units": sealed(1)}, ["units"], ["units"])
W.link.settle()
body = F.PLAIN + W.link._id_out(F.packet_id(0, 0, False)) + b"units"
W.link.sock.sendall(F._varint(len(body)) + body)                   # a sequence named plain
body = F.PLAIN + W.link._id_out(F.packet_id(0, 0, True)) + F.SWITCH_ENCRYPTION
W.link.sock.sendall(F._varint(len(body)) + body)                   # a switch call that is NOT under the key
body = F.PLAIN + W.link._id_out(F.packet_id(1, 0, False)) + b"TCP\x01plain after a forged switch"
W.link.sock.sendall(F._varint(len(body)) + body)
g3 = get(X, 0.8)
check(g3 is None and X.link.rejected == 1 and X.why is None, "16 a switch call that is not under the key changes nothing: the plain message after it is rejected")
check(F.BUILD.startswith("channel-frame-v22"), "the build is named (%s)" % F.BUILD)
print("RESULT", "PASS" if ok else "FAIL", F.BUILD)
sys.exit(0 if ok else 1)
