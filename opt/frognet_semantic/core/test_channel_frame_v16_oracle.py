#!/usr/bin/env python3
"""core/test_channel_frame_v16_oracle.py -- what the channel frame, version 16, must do (John, 29 Nov 2026;
docs/CHANNEL-FRAME-V16-RULINGS-20261129.md), checked between two ends on a real socket pair in one process.

    python3 core/test_channel_frame_v16_oracle.py
"""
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
    def learned(self, role, number, protection, step, secret): self.sec = [secret, step]; self.said.append("LEARNED step %d" % step)
    def pump(self):
        try: self.link.pump()
        except Exception as e: self.why = str(e)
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
E = End("e", x, True, at(0), 0, seal); E.link.submit(R, b"secret-message-body"); time.sleep(0.3); y.setblocking(False)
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
# 6 a plain frame for a sealed Role is rejected
A2, B2, at = pair(0, 0, plain, seal)
A2.link.submit(R, b"plain-into-sealed"); m = get(B2, 1.0); time.sleep(0.2)
check(m is None and B2.why and "SEALED_IS_SEALED" in B2.why, "6 a plain frame for a sealed Role is rejected: %s" % (B2.why or "")[:90])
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
# 9 a sealed frame taken twice
A6x, B6x = socket.socketpair(); tap, tapb = socket.socketpair()
A6 = End("a", A6x, True, at(0), 0, seal); A6.link.submit(R, b"once"); time.sleep(0.3); B6x.setblocking(False); raw = B6x.recv(65536); B6x.setblocking(True)
B6 = End("b", tapb, False, at(0), 0, seal); tap.sendall(raw); m = get(B6); 
# replay only the last frame (the message), which is after the name frame
import io
def frames(b):
    out = []; i = 0
    while i < len(b):
        n = b[i]; assert n < 128; out.append(b[i:i + 1 + n]); i += 1 + n
    return out
fr = frames(raw); tap.sendall(fr[-1]); time.sleep(0.4)
check(m and m[4] == b"once" and get(B6, 0.5) is None and B6.why and "already taken" in B6.why, "9 a sealed frame put on the connection a second time is refused")
print("RESULT", "PASS" if ok else "FAIL", F.BUILD)
sys.exit(0 if ok else 1)
