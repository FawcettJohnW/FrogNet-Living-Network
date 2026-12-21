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
"""core/crack.py: every piece is rebuilt exactly; what each form costs on the wire, side by side with the same binary
object written as ASCII (hex, base64) and templated as text. Run: python3 core/test_crack.py"""
import base64, json, os, random, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import crack as C

bad = 0
def check(ok, what):
    global bad
    bad += 0 if ok else 1
    print("  [%s] %s" % ("PASS" if ok else "FAIL", what))

def text_runs(template: bytes, piece: bytes):
    """a text object against a text template of its length: the same runs, on characters"""
    return C.runs(template, piece)

r = random.Random(7)
def js(k):  return json.dumps({"unit": k, "temp": round(20 + r.random() * 5, 2), "state": r.choice(["run", "idle", "fault"]), "ok": k % 2 == 0, "tags": {"line": "A%d" % (k % 4), "seq": 100000 + k}}).encode() + b"\n"
def xm(k):  return ('<?xml version="1.0"?>\n<reading unit="%d" line="A%d">\n  <temp scale="C">%.2f</temp>\n  <state>%s</state>\n  <seq>%d</seq>\n</reading>\n' % (k, k % 4, 20 + r.random() * 5, r.choice(["run", "idle", "fault"]), 100000 + k)).encode()
FIXED = os.urandom(40)
def bn(k):  return struct.pack(">HHIHB", 0xA55A, 1, 100000 + k, k % 7, k % 2) + FIXED[:21] + struct.pack(">f", 20 + r.random() * 5) + FIXED[21:] + struct.pack(">I", zlib.crc32(b"%d" % k))

print("core/crack.py %s" % C.BUILD)
# 1. exact, every form, awkward inputs
awkward = [b'{"a":"x\\"y","b":[1,2.5e3,-4,true,null,"k"],"k":{"k":"k"}}', b'  [ ]\n', b'{"a":1}{"a":2}\n{"a":3}', b'{"s":"\xc3\xa9\\u00e9"}', b'{"a": "b" , "c" :"d"}',
           b'<a x="1" y=\'2\'>t<b/>u<!-- c="3" --><![CDATA[ <z q="9"> ]]></a>', b'<a>\n  <b> x </b>\n</a>', b'{"a":', b'<a><b></a>', b'', b'\x00\x01{"a":1}', os.urandom(500)]
ok = True
for p in awkward + [js(1), xm(1), bn(1)]:
    form, parts, values = C.crack(p)
    back = C.fill(parts, values) if C.MODE[form] == C.FILL else parts[0]
    ok = ok and back == p and C.get_list(C.put_list(values), 0)[0] == values
check(ok, "%d pieces, awkward ones among them, are each rebuilt to the bytes that were read" % (len(awkward) + 3))
check([C.crack(p)[0] for p in (js(1), xm(1), bn(1), b'{"a":', b'<a><b></a>')] == [C.JSON, C.XML, C.BINARY, C.BINARY, C.BINARY],
      "JSON is seen as json, XML as xml, a record as binary; JSON and XML that are not whole are binary")
f, parts, values = C.crack(b'{"a":"x","b":{"a":7}}')
check(values == [b"x", b"7"] and parts == [b'{"a":"', b'","b":{"a":', b'}}'], "a key is the template's, a value is a value: %r / %r" % (parts, values))

# 2. what crosses, 200 messages of one shape each
print("\n  200 messages of one shape; bytes read, bytes sent (a template once, then values), and each after zlib level 6 of the whole flow")
print("  %-34s %10s %10s %7s %12s %12s" % ("form", "read", "sent", "sent/read", "read zlib", "sent zlib"))
def flow(name, make, enc=None, as_bytes=False):
    global bad
    read = sent = 0; rz, sz = zlib.compressobj(6), zlib.compressobj(6); nrz = nsz = 0
    known = {}
    for k in range(200):
        p = make(k); read += len(p); nrz += len(rz.compress(p))
        q = enc(p) if enc else p
        form, parts, values = C.crack(q)
        if enc:
            form, parts, values = C.BINARY, [q], []
        key = (form, b"\x00".join(parts)) if C.MODE[form] == C.FILL else (form, len(q))
        if key not in known:
            known[key] = parts
            unit = b"L" + C.put_list(parts) + C.put_list(values)
            back = C.fill(parts, values) if C.MODE[form] == C.FILL else parts[0]
        else:
            if C.MODE[form] == C.FILL:
                unit = b"V\x01" + C.put_list(values); back = C.fill(known[key], values)
            else:
                d = C.runs(known[key][0], q)
                unit = (b"V\x01" + d) if d is not None else b"D" + q
                back = C.over(known[key][0], d) if d is not None else q
        if back != q: bad += 1
        sent += len(unit); nsz += len(sz.compress(unit))
    nrz += len(rz.flush()); nsz += len(sz.flush())
    print("  %-34s %10d %10d %8.0f%% %12d %12d" % (name, read, sent, 100.0 * sent / read, nrz, nsz))
    return read, sent, nrz, nsz
flow("json", js); flow("xml", xm)
b0 = flow("binary record, as bytes", bn)
b1 = flow("binary record, as ASCII hex", bn, enc=lambda p: p.hex().encode())
b2 = flow("binary record, as ASCII base64", bn, enc=base64.b64encode)
def parts_flow(name, make, enc, width):
    """John Fawcett, 12 Dec 2026: "the ASCII can be broken into smaller parts. Even in the same message, put them together as JSON
    Part1.txt, part2.txt, etc." The object as ASCII, cut into parts of one width, each part a value of a JSON message; after the
    first message, the parts that changed are sent (its number and its text)."""
    global bad
    read = sent = 0; rz, sz = zlib.compressobj(6), zlib.compressobj(6); nrz = nsz = 0
    known = None
    for k in range(200):
        p = make(k); read += len(p); nrz += len(rz.compress(p))
        q = enc(p)
        cut = [q[i:i + width] for i in range(0, len(q), width)]
        if known is None or len(known) != len(cut):
            unit = json.dumps({"part%d.txt" % (i + 1): c.decode() for i, c in enumerate(cut)}, separators=(",", ":")).encode(); known = cut
        else:
            unit = json.dumps({str(i + 1): c.decode() for i, c in enumerate(cut) if c != known[i]}, separators=(",", ":")).encode()
            back = b"".join(c if c == known[i] else cut[i] for i, c in enumerate(known))
            if back != q: bad += 1
        sent += len(unit); nsz += len(sz.compress(unit))
    nrz += len(rz.flush()); nsz += len(sz.flush())
    print("  %-34s %10d %10d %8.0f%% %12d %12d" % (name, read, sent, 100.0 * sent / read, nrz, nsz))
for w in (4, 8, 16):
    parts_flow("binary record, hex, JSON parts of %d" % w, bn, lambda p: p.hex().encode(), w)
for w in (4, 8, 16):
    parts_flow("binary record, base64, parts of %d" % w, bn, base64.b64encode, w)
blob = os.urandom(300000)
check(C.from_text(C.as_text(blob)) == blob and len(C.as_text(blob)) == 7, "a 300,000-byte binary object written as ASCII in 7 parts is read back exactly")
print("\nRESULT %s" % ("PASS" if not bad else "FAIL (%d)" % bad)); sys.exit(1 if bad else 0)
