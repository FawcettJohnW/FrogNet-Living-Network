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
"""core/test_admin_signature.py - [ONLY_THE_ADMINISTRATOR_SIGNS_V1] what the admin tool signs, a member checks; and
nothing a member holds can sign. The admin tool's side is its own code (net.frognet.role.AdminSignature, compiled here
with javac), not a second copy of it. The public key is checked against openssl's own, from the same private number.
usage: python3 -m core.test_admin_signature   (from opt/frognet_semantic; needs javac, java and openssl)
"""
from __future__ import annotations

import base64
import hashlib
import inspect
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from core import admin_signature as S  # noqa: E402

ADMIN = os.path.normpath(os.path.join(HERE, "..", "..", "fdf", "src", "role-admin"))
PHRASE = "copper lantern mossy orbit velvet canyon"
bad = 0


def check(ok, what):
    global bad
    bad += not ok
    print("  %s  %s" % ("ok  " if ok else "FAIL", what), flush=True)


class Tool:
    """the admin tool's own code, one process"""
    def __init__(self, d):
        subprocess.run(["javac", "-d", d, os.path.join(ADMIN, "core/src/net/frognet/role/AdminSignature.java"),
                        os.path.join(ADMIN, "test/AdminSignatureDriver.java")], check=True, stderr=subprocess.DEVNULL if os.environ.get("JAVA_TOOL_OPTIONS") else None)
        self.p = subprocess.Popen(["java", "-cp", d, "AdminSignatureDriver"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                  stderr=subprocess.DEVNULL if os.environ.get("JAVA_TOOL_OPTIONS") else None)

    def ask(self, *f):
        self.p.stdin.write("\t".join(f) + "\n"); self.p.stdin.flush()
        return self.p.stdout.readline().rstrip("\n").split("\t")

    @staticmethod
    def b(s):
        return base64.b64encode(s.encode()).decode()

    def pair(self, role, user, phrase):
        return self.ask("pair", self.b(role), self.b(user), self.b(phrase))

    def sign(self, kind, number, text):
        return self.ask("sign", self.b(kind), str(number), self.b(text))


def openssl_public(role, user, phrase):
    """the public key as openssl computes it from the private number the design names"""
    n = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
    d = 1 + int.from_bytes(hashlib.pbkdf2_hmac("sha256", phrase.encode(), ("frognet administrator\n%s\n%s" % (role, user)).encode(), 600000, 48), "big") % (n - 1)
    der = bytes.fromhex("30310201010420") + d.to_bytes(32, "big") + bytes.fromhex("a00a06082a8648ce3d030107")
    out = subprocess.run(["openssl", "ec", "-inform", "DER", "-pubout", "-outform", "DER", "-conv_form", "compressed"], input=der, capture_output=True, check=True).stdout
    return base64.urlsafe_b64encode(out[-33:]).rstrip(b"=").decode()


def main():
    with tempfile.TemporaryDirectory() as d:
        t = Tool(d)
        ok, pub, code = t.pair("water", "admin", PHRASE)
        check(ok == "ok" and S.is_public_key(pub), "the tool's public key is one a member takes")
        check(pub == openssl_public("water", "admin", PHRASE), "it is the key openssl computes from the same number")
        check(code == S.short_code(pub), "the short code is the same on the tool and on the machine (%s)" % code)
        check(t.pair("Water", "admin", "  Copper lantern  MOSSY orbit velvet\tcanyon ")[1] == pub, "a second device, capitals and spaces aside: the same pair")
        check(t.pair("power", "admin", PHRASE)[1] != pub, "the same phrase in another Role is another pair")
        check(t.pair("water", "admin", PHRASE + "s")[1] != pub, "another phrase is another pair")
        check(t.pair("water", "admin", "only five words are here")[0] == "no", "a phrase of five words is not taken")
        for k in range(40):                                  # leading zeros in the point, and both parities
            r = "r%d" % k
            if t.pair(r, "a", PHRASE)[1] != openssl_public(r, "a", PHRASE):
                check(False, "the pair of Role %s is not openssl's" % r); break
        else:
            check(True, "forty more pairs are openssl's too")
        t.pair("water", "admin", PHRASE)
        text = '{"hardware_check": true, "name": "Zürich \u6c34"}\nsecond line'
        sig = t.sign("config", 7, text)[1]
        good = dict(public=pub, kind="config", role="water", number=7, text=text, signature=sig)
        check(S.verified(**good), "what the administrator signed is verified")
        check(all(S.verified(**dict(good, signature=t.sign("config", 7, text)[1])) for _ in range(60)), "sixty more signatures of it are")
        other = t.pair("water", "other", PHRASE)[1]
        for what, ch in (("the text", {"text": text.replace("true", "false")}), ("its number", {"number": 8}), ("its kind", {"kind": "approve"}),
                         ("its Role", {"role": "power"}), ("the administrator", {"public": other})):
            check(not S.verified(**dict(good, **ch)), "%s changed: not verified" % what)
        raw = base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4))
        flips = 0
        for i in range(len(raw)):
            b = bytearray(raw); b[i] ^= 1
            flips += S.verified(**dict(good, signature=base64.urlsafe_b64encode(bytes(b)).rstrip(b"=").decode()))
        check(flips == 0, "a signature with any one of its %d bytes changed: not verified" % len(raw))
        check(not any(S.verified(**dict(good, signature=x)) for x in ("", "x", "AAAA", sig + "=", sig + "\n", sig[:-2], None, 5)), "no signature, or not one at all: not verified, and nothing raised")
        # a member's own means: everything it holds is the public key
        import hmac
        mac = hmac.new(pub.encode(), S.signed_text("config", "water", 8, text), hashlib.sha256).digest()
        check(not S.verified(**dict(good, number=8, signature=base64.urlsafe_b64encode(mac).rstrip(b"=").decode())), "a code made with the public key is no signature")
        names = [n for n, f in inspect.getmembers(S, inspect.isfunction) if n.startswith("sign") and n != "signed_text"]
        check(not names, "the member's file has nothing that signs")
        check(S.refused(last=6, **good) is None, "a record above the last one is taken")
        check("old one" in (S.refused(last=7, **good) or "") and "old one" in (S.refused(last=9, **good) or ""), "the same record again, or an older one, is refused")
        check("not signed" in (S.refused(last=6, **dict(good, text=text + " ")) or ""), "a changed record is refused as not signed")
        check(S.refused(last=0, **dict(good, number=True)) is not None and S.refused(last=0, **dict(good, number="7")) is not None, "a number that is not one is refused")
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
        t.pair("water", "admin", PHRASE); t.ask("out")
        check(t.sign("config", 9, text)[0] == "no", "signed out: the tool signs nothing")
    print("%s (%s)" % ("ALL PASS" if not bad else "%d FAILED" % bad, S.BUILD))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
