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
"""test_what_a_listener_sees.py -- [ONE_WIRE_MANY_ROLES_V1] one message, sent by several Roles on one connection between two machines.

Every byte that crosses is kept, as a listener on the wire would keep it, and printed. Then it is asked, of those bytes:
do any two Roles' frames for the SAME message have anything in common? Is a Role's name, its protocol's name or any of
the message there to be read? Does a machine that holds one Role's secret open another Role's frame?

  python3 core/test_what_a_listener_sees.py
"""
import hashlib, os, queue, socket, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import channel_frame as F, chorus as _ch, openqasm as _oq
for _m in (_ch, _oq):                                     # the protocols a node's proxy and daemon register when they start
    for _n in ("register", "register_frame_driver", "_register"):
        if hasattr(_m, _n): getattr(_m, _n)()
MESSAGE = b'{"valve": 7, "position": 40, "operator": "day shift"}' * 4
ROLES = {"water": {"driver": "tcp", "number": 11, "protection": "aes-256-gcm", "step": 0},
         "hospital": {"driver": "chorus", "number": 12, "protection": "chacha20-poly1305", "step": 0},
         "rescue": {"driver": "openqasm", "number": 13, "protection": "aes-256-gcm", "step": 0}}
bad = 0


def ok(cond, what):
    global bad
    bad += not cond
    print("  %s  %s" % ("ok  " if cond else "FAIL", what))


def machine(roles):
    d = tempfile.mkdtemp(prefix="secrets-")
    for r in roles:
        open(os.path.join(d, r), "wb").write(hashlib.sha384(b"the phrase of " + r.encode()).digest())
    return d


def frames(b):
    """a listener's own reading: length, one byte that says sealed, 12 bytes of nonce, the sealed bytes"""
    at, out = 0, []
    while at < len(b):
        n = shift = 0
        while True:
            c = b[at]; at += 1; n |= (c & 127) << shift; shift += 7
            if not c & 128: break
        out.append((b[at:at + 1], b[at + 1:at + 13], b[at + 13:at + n])); at += n
    return out


class Wire:
    """a socket whose every byte written is also kept"""
    def __init__(self, s): self.s, self.kept = s, bytearray()
    def sendall(self, b): self.kept += bytes(b); return self.s.sendall(b)
    def sendmsg(self, bufs, *a):
        n = self.s.sendmsg(bufs, *a); self.kept += b"".join(bytes(x) for x in bufs)[:n]; return n
    def send(self, b, *a):
        n = self.s.send(b, *a); self.kept += bytes(b)[:n]; return n
    def __getattr__(self, k): return getattr(self.s, k)


def connect(settings, near, far):
    a, b = socket.socketpair(); w, got, ended = Wire(a), queue.Queue(), []
    A = F.Link(w, ("far", 0), True, settings.get, deliver=lambda *m: None, say=lambda t: None, secret=lambda r: F.secret_at(r, 0, near)[0], step=lambda r: 0, roles=lambda: list(settings))
    B = F.Link(b, ("near", 0), False, settings.get, deliver=lambda *m: got.put(m), say=lambda t: None, secret=lambda r: F.secret_at(r, 0, far)[0], step=lambda r: 0, roles=lambda: sorted(os.listdir(far)))
    for L in (A, B):
        def pump(L=L):
            try: L.pump()
            except Exception as e: ended.append(str(e))
        threading.Thread(target=pump, daemon=True).start()
    return A, w, got, ended


secrets = machine(ROLES)
A, w, got, _ = connect(ROLES, secrets, machine(ROLES))
seen = {}
for turn in range(2):
    for r in ROLES:
        at = len(w.kept); A.submit(r, MESSAGE); m = got.get(timeout=5); time.sleep(0.05)
        assert m[0] == r and m[4] == MESSAGE, m
        seen[(r, turn)] = bytes(w.kept[at:])
print("the message, %d bytes: %s..." % (len(MESSAGE), MESSAGE[:54].decode()))
print("the same message in each Role's protocol, before it is sealed:")
packed = {}
for r, s in ROLES.items():
    packed[r] = F.DRIVERS[s["driver"]][1]({}, 1, MESSAGE)
    print("  %-9s %-9s %4d bytes  %s..." % (r, s["driver"], len(packed[r]), packed[r][:24].hex()))
print("what a listener on the wire keeps for it:")
for (r, turn), b in seen.items():
    print("  %-9s %-9s %-18s sent %s  %4d bytes  %s..." % (r, ROLES[r]["driver"], ROLES[r]["protection"], ("once ", "again")[turn], len(b), frames(b)[-1][2][:24].hex()))
allb = bytes(w.kept)


def shared(a, b, n=8):
    have = {a[i:i + n] for i in range(len(a) - n + 1)}
    return sum(b[i:i + n] in have for i in range(len(b) - n + 1))


ok(len(set(packed.values())) == 3, "each Role's protocol encodes it differently before any cipher")
ok(got.empty(), "every Role's machine at the far end got the message, byte for byte")
sealed = {k: b"".join(f[2] for f in frames(b)) for k, b in seen.items()}
opening = frames(allb)[0]; body = frames(allb)[1:]
ok(opening[0] == b"\x02" and len(opening[1] + opening[2]) == 32, "a connection begins with 32 random bytes from each end, which are no key and name nobody")
nonces = [f[1] for f in body]
ok(all(shared(a, b) == 0 for x, a in sealed.items() for y, b in sealed.items() if x < y), "no two of the six have even 8 sealed bytes in common, the same Role sending the same message twice included")
ok(all(f[0] == b"\x01" for f in body) and len({n[:8] for n in nonces}) == 1 and [int.from_bytes(n[8:], "big") for n in nonces] == list(range(1, len(nonces) + 1)),
   "outside the seal there is a frame's length and a nonce, one count for the whole connection: it does not say which Role is speaking")
ok(not any(x in allb for x in [b"valve", b"position", b"operator"] + [r.encode() for r in ROLES] + [b"chorus", b"openqasm"]), "no word of the message, no Role's name and no protocol's name is there to be read")
B2 = connect(ROLES, secrets, machine(["water"]))
B2[0].submit("water", MESSAGE); first = B2[2].get(timeout=5)
B2[0].submit("hospital", MESSAGE)
try: other = B2[2].get(timeout=1.5)
except queue.Empty: other = None
ok(first[4] == MESSAGE and other is None, "a machine that holds only the secret of 'water' opens what 'water' sent and cannot open what 'hospital' sent")
print("ALL PASS" if not bad else "%d FAILED" % bad); sys.exit(1 if bad else 0)
