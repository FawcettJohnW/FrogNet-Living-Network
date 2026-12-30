#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""own_channel_test.py -- the protocol and the cipher of own_channel.cpp, on both ends of a connection, through the frame
library a node loads. Run put_in.sh first. It must also refuse: an altered byte, another secret, another cipher."""
import os, sys, tempfile
S = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")); sys.path.insert(0, os.path.join(S, "ribbit", "cpp", "python"))
import channel_codec as C
bad = 0
def check(ok, what):
    global bad; bad += not ok; print("  [%s] %s" % ("PASS" if ok else "FAIL", what), flush=True)
def machine(phrase):
    d = tempfile.mkdtemp(prefix="secrets-"); open(os.path.join(d, "water"), "wb").write(phrase.ljust(48, b".")); return d
def pair(setting, far=None, near=b"the Role's phrase", other=b"the Role's phrase"):
    a, b = C.Codec(True, "far", secrets=machine(near)), C.Codec(False, "near", secrets=machine(other))
    a.setting("water", setting); b.setting("water", far or setting); return a, b
OWN = {"driver": "padded", "number": 7, "protection": "two-ciphers", "step": 0}
def said(b, unit):
    try: got = [m[4] for m in b.feed(unit)]
    except C.Gone: return None
    return got or None

print("messages of 20 to 900 bytes, and what each puts on the wire:")
MESSAGES = [b"x" * n for n in (20, 21, 100, 345, 900)]
for name, s in (("tcp, aes-256-gcm", dict(OWN, driver="tcp", protection="aes-256-gcm")), ("padded, two-ciphers", OWN)):
    a, b = pair(s); a_first = a.pack("water", b"hello"); assert said(b, a_first) == [b"hello"]
    sizes = []
    for m in MESSAGES:
        u = a.pack("water", m); sizes.append(len(u)); assert said(b, u) == [m]
    print("  %-20s %s" % (name, "  ".join("%4d" % n for n in sizes)))
check(len(set(sizes)) == 1, "every message has the same length on the wire: a listener cannot tell one from another by its size")
a, b = pair(OWN); u = a.pack("water", b"open valve 7"); check(b"valve" not in u and said(b, u) == [b"open valve 7"], "the far end reads what was sent, and it is not readable on the wire")
a, b = pair(OWN); u = bytearray(a.pack("water", b"open valve 7")); at = len(u) // 2; u[at] ^= 1
check(said(b, bytes(u)) is None, "one changed bit: refused")
a, b = pair(OWN, other=b"somebody else's phrase"); check(said(b, a.pack("water", b"open valve 7")) is None, "a machine with another secret: opens nothing")
a, b = pair(OWN); a.pack("water", b"one"); plain = pair(dict(OWN, number=0))[0].pack("water", b"open valve 7")
check(said(b, plain) is None, "a message that is not sealed, for a Role that is: not taken")
a, b = pair(dict(OWN, driver="tcp", protection="aes-256-gcm")); ok = said(b, a.pack("water", b"before")) == [b"before"]
a.setting("water", dict(OWN, driver="tcp", number=8)); u = a.pack("water", b"cipher changed"); ok &= said(b, u) == [b"cipher changed"]
a.setting("water", dict(OWN, number=8)); u = a.pack("water", b"protocol changed"); ok &= said(b, u) == [b"protocol changed"]
check(ok, "the cipher, then the protocol, changed on an open connection: nothing is lost and the connection stays")
print("RESULT", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
