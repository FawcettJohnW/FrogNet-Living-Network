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
"""core/admin_signature.py - [ONLY_THE_ADMINISTRATOR_SIGNS_V1] a member checks what the administrator signed.

The design is "Detailed Design: NetworkWatch", section 10 (23 Dec 2026). Until it, every member of a Role kept the
administrator's key (fdf-app's admin "key") to check the Role's configuration, and the same key signs one: any member
could write a configuration every other member would take. Here a member holds the PUBLIC half of a pair. It checks a
signature and cannot make one. Nothing in this file signs, and nothing in it reads or makes a private key: the private
half exists in the admin tool while the administrator is signed in (net.frognet.role.AdminSignature, in Java).

What is signed is one text (signed_text): what kind of record it is, the Role, the record's number, and the record. A
record of one kind or one Role is therefore never taken for another. The number only goes up: refused() takes the
last number accepted and refuses one at or below it.

  public key   P-256, its compressed point, base64url without padding: 44 characters
  signature    ECDSA over SHA-256 of signed_text, DER, base64url without padding

P-256 is the machine's own libcrypto (OpenSSL) through ctypes, as the enrolment seal's is (fdf/lib/python/enrollseal.py):
every node has it and no Python module is added.
"""
from __future__ import annotations

import base64
import binascii
import ctypes
import ctypes.util
import hashlib
from typing import Optional

BUILD = "admin-signature-v1-20261223a"

_NID_P256 = 415
_L = None


class BadKey(ValueError):
    """what was given as the administrator's public key is not one"""


def _lib():
    global _L
    if _L is None:
        name = ctypes.util.find_library("crypto")
        if not name:
            raise RuntimeError("no libcrypto on this machine: the administrator's signature cannot be checked")
        L = ctypes.CDLL(name)
        vp, sz, i, cp = ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_char_p
        L.EC_KEY_new_by_curve_name.restype = vp; L.EC_KEY_new_by_curve_name.argtypes = [i]
        L.EC_KEY_free.restype = None; L.EC_KEY_free.argtypes = [vp]
        L.EC_KEY_get0_group.restype = vp; L.EC_KEY_get0_group.argtypes = [vp]
        L.EC_KEY_set_public_key.argtypes = [vp, vp]
        L.EC_KEY_check_key.argtypes = [vp]
        L.EC_POINT_new.restype = vp; L.EC_POINT_new.argtypes = [vp]
        L.EC_POINT_free.restype = None; L.EC_POINT_free.argtypes = [vp]
        L.EC_POINT_oct2point.argtypes = [vp, vp, cp, sz, vp]
        L.ECDSA_verify.argtypes = [i, cp, i, cp, i, vp]
        L.ERR_clear_error.restype = None; L.ERR_clear_error.argtypes = []
        _L = L
    return _L


def _d64(s: str) -> bytes:
    """base64url without padding, and nothing else: one text for one value"""
    b = base64.b64decode(s + "=" * (-len(s) % 4), altchars=b"-_", validate=True)
    if base64.urlsafe_b64encode(b).rstrip(b"=").decode() != s:
        raise ValueError("not base64url")
    return b


def signed_text(kind: str, role: str, number: int, text: str) -> bytes:
    """The bytes the administrator signs. kind and role are one line each, so where one part ends is never in doubt."""
    for what, v in (("kind", kind), ("Role", role)):
        if not v or "\n" in v:
            raise ValueError("the %s of a signed record is one line of text" % what)
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise ValueError("the number of a signed record is 1 or more")
    return ("frognet administrator\n%s\n%s\n%d\n%s" % (kind, role.lower(), number, text)).encode("utf-8")


def _key(public: str):
    """an EC_KEY that holds the public key; the caller frees it"""
    try:
        raw = _d64(public)
    except (ValueError, binascii.Error, TypeError, AttributeError):
        raise BadKey("the administrator's public key is not one: %r" % (public,))
    if len(raw) != 33 or raw[0] not in (2, 3):
        raise BadKey("the administrator's public key is not a compressed P-256 point")
    L = _lib()
    k = L.EC_KEY_new_by_curve_name(_NID_P256)
    if not k:
        raise RuntimeError("libcrypto has no P-256")
    g = L.EC_KEY_get0_group(k)
    p = L.EC_POINT_new(g)
    try:
        if L.EC_POINT_oct2point(g, p, raw, len(raw), None) == 1 and L.EC_KEY_set_public_key(k, p) == 1 and L.EC_KEY_check_key(k) == 1:
            return k
        L.ERR_clear_error()
        L.EC_KEY_free(k)
        raise BadKey("the administrator's public key is not a point of P-256")
    finally:
        L.EC_POINT_free(p)


def is_public_key(public: str) -> bool:
    try:
        _lib().EC_KEY_free(_key(public))
        return True
    except BadKey:
        return False


def verified(public: str, kind: str, role: str, number: int, text: str, signature: str) -> bool:
    """Whether the holder of the private half of `public` signed this record. BadKey when `public` is no key: a member
    that holds no administrator's key can say nothing about a signature, and that is not the same as a bad one."""
    k = _key(public)
    L = _lib()
    try:
        try:
            sig = _d64(signature)
            what = hashlib.sha256(signed_text(kind, role, number, text)).digest()
        except (ValueError, binascii.Error, TypeError, AttributeError):
            return False
        ok = L.ECDSA_verify(0, what, len(what), sig, len(sig), k) == 1
        if not ok:
            L.ERR_clear_error()
        return ok
    finally:
        L.EC_KEY_free(k)


def refused(public: str, kind: str, role: str, number, text: str, signature: str, last: int) -> Optional[str]:
    """Why a member does not take this record, or None to take it. last: the highest number of this kind it has taken
    for this Role (0: none)."""
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        return "its number is not 1 or more"
    if number <= int(last):
        return "its number, %d, is not above the last one taken, %d: it is an old one" % (number, last)
    if not verified(public, kind, role, number, text, signature):
        return "it is not signed by %s's administrator" % role
    return None


def short_code(public: str) -> str:
    """What a person compares by eye when the public key was not read from the QR code: 16 characters in four groups."""
    _lib().EC_KEY_free(_key(public))
    b = hashlib.sha256(b"frognet administrator code\n" + public.encode("ascii")).digest()[:10]
    t = base64.b32encode(b).decode()
    return "-".join(t[i:i + 4] for i in range(0, 16, 4))
