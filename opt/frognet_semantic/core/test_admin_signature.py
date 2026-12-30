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
"""core/test_admin_signature.py - [ONLY_THE_ADMINISTRATOR_SIGNS_V1] what the administrator signs, on a node or in the
admin tool, every member checks; and the public key a member keeps signs nothing. The admin tool's side is its own code
(net.frognet.ram.AdminSignature, compiled here with javac), not a second copy of it. The public key is checked against
openssl's own, from the same private number.
usage: python3 -m core.test_admin_signature   (from opt/frognet_semantic; needs javac, java and openssl)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from core import admin_signature as S  # noqa: E402

ADMIN = os.path.normpath(os.path.join(HERE, "..", "..", "fdf", "src", "frognet-ram-java"))
KEY = hashlib.pbkdf2_hmac("sha256", b"adm-2026", hashlib.sha256(b"fdf-app-admin:water:boss").digest()[:16], 200000)
bad = 0


def check(ok, what):
    global bad
    bad += not ok
    print("  %s  %s" % ("ok  " if ok else "FAIL", what), flush=True)


class Tool:
    """the admin tool's own code, one process"""
    def __init__(self, d):
        subprocess.run(["javac", "-d", d, "-sourcepath", os.path.join(ADMIN, "src"), os.path.join(ADMIN, "src/net/frognet/ram/AdminSignature.java"),
                        os.path.join(ADMIN, "test/AdminSignatureDriver.java")], check=True, stderr=subprocess.DEVNULL if os.environ.get("JAVA_TOOL_OPTIONS") else None)
        self.p = subprocess.Popen(["java", "-cp", d, "AdminSignatureDriver"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                  stderr=subprocess.DEVNULL if os.environ.get("JAVA_TOOL_OPTIONS") else None)

    def ask(self, *f):
        self.p.stdin.write("\t".join(f) + "\n"); self.p.stdin.flush()
        return self.p.stdout.readline().rstrip("\n").split("\t")

    @staticmethod
    def b(s):
        return base64.b64encode(s.encode()).decode()

    def pair(self, stretched):
        return self.ask("pair", base64.b64encode(stretched).decode())

    def sign(self, kind, role, number, text):
        return self.ask("sign", self.b(kind), self.b(role), str(number), self.b(text))


def openssl_public(stretched):
    """the public key as openssl computes it from the private number the design names"""
    n = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
    d = 1 + int.from_bytes(hmac.new(stretched, b"frognet administrator's pair", hashlib.sha384).digest(), "big") % (n - 1)
    der = bytes.fromhex("30310201010420") + d.to_bytes(32, "big") + bytes.fromhex("a00a06082a8648ce3d030107")
    out = subprocess.run(["openssl", "ec", "-inform", "DER", "-pubout", "-outform", "DER", "-conv_form", "compressed"], input=der, capture_output=True, check=True).stdout
    return base64.urlsafe_b64encode(out[-33:]).rstrip(b"=").decode()


def main():
    with tempfile.TemporaryDirectory() as d:
        t = Tool(d)
        pub = S.public_key(KEY)
        check(S.is_public_key(pub) and pub == openssl_public(KEY), "the node's public key is the one openssl computes from the same number")
        check(t.pair(KEY) == ["ok", pub], "the admin tool's is the same")
        ks = [hashlib.sha256(b"%d" % k).digest() for k in range(60)]        # leading zeros in the point, and both parities
        check(all(S.public_key(k) == openssl_public(k) == t.pair(k)[1] for k in ks) and len({S.public_key(k) for k in ks}) == 60, "sixty more are the same three ways, and all different")
        t.pair(KEY)
        text = '{"login": true, "name": "Zürich \u6c34"}\nsecond line'
        sig = t.sign("config", "Water", 7, text)[1]
        good = dict(public=pub, kind="config", role="water", number=7, text=text, signature=sig)
        check(S.verified(**good), "what the admin tool signed is verified")
        check(S.verified(**dict(good, signature=S.sign(KEY, "config", "water", 7, text))), "what a node signed while the password was at hand is verified")
        check(all(S.verified(**dict(good, signature=x)) for _ in range(60) for x in (t.sign("config", "water", 7, text)[1], S.sign(KEY, "config", "water", 7, text))), "sixty more of each are")
        for what, ch in (("the text", {"text": text.replace("true", "false")}), ("its number", {"number": 8}), ("its kind", {"kind": "approve"}),
                         ("its Role", {"role": "power"}), ("the administrator", {"public": S.public_key(ks[0])})):
            check(not S.verified(**dict(good, **ch)), "%s changed: not verified" % what)
        raw = base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4))
        flips = 0
        for i in range(len(raw)):
            b = bytearray(raw); b[i] ^= 1
            flips += S.verified(**dict(good, signature=base64.urlsafe_b64encode(bytes(b)).rstrip(b"=").decode()))
        check(flips == 0, "a signature with any one of its %d bytes changed: not verified" % len(raw))
        check(not any(S.verified(**dict(good, signature=x)) for x in ("", "x", "AAAA", sig + "=", sig + "\n", sig[:-2], None, 5)), "no signature, or not one at all: not verified, and nothing raised")
        # what a member keeps, used every way it could be used as a key
        h = hashlib.sha256(pub.encode()).digest()
        own = [S.sign(h, "config", "water", 8, text), base64.urlsafe_b64encode(hmac.new(pub.encode(), S.signed_text("config", "water", 8, text), hashlib.sha256).digest()).rstrip(b"=").decode()]
        check(not any(S.verified(**dict(good, number=8, signature=x)) for x in own), "the public key used as a key signs nothing")
        check(not any(S.verified(**dict(good, number=x)) for x in (True, "7", 0, -1, None)), "a number that is not one: not verified")
        keys = 0
        for x in ("", "A" * 44, pub[:-1], pub + "A", "B" + pub[1:], None, 7):
            try:
                S.verified(**dict(good, public=x)); keys += 1
            except S.BadKey:
                pass
        check(keys == 0, "what is no public key is said to be none, not taken as a bad signature")
        try:
            S.signed_text("config\nwater", "x", 1, ""); check(False, "a kind of two lines is signed")
        except ValueError:
            check(True, "a kind of two lines cannot be signed: one record is never read as another")
        t.ask("out")
        check(t.sign("config", "water", 9, text)[0] == "no", "signed out: the admin tool signs nothing")
    print("%s (%s)" % ("ALL PASS" if not bad else "%d FAILED" % bad, S.BUILD))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
