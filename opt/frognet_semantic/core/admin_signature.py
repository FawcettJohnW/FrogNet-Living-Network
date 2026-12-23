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
administrator's key (fdf-app's admin "key", the stretched password) to check the Role's configuration, and the same key
signs one: any member could write a configuration every other member would take. Now a member keeps the PUBLIC half of a
pair. With it a signature is checked and cannot be made.

The pair is computed from the stretched password, so nothing changes for a person: the password is the one they have,
and it is typed where it was typed. public_key() and sign() are given the stretched password by a command that has just
asked for the password; it is not kept. A machine that still keeps the old shared key computes the same pair from it,
once, and erases it (fdf-app).

What is signed is one text (signed_text): what kind of record it is, the Role, the record's number, and the record. A
record of one kind or one Role is therefore never taken for another.

  private key  1 + (HMAC-SHA384(the stretched password, "frognet administrator's pair") mod (n - 1))
  public key   P-256, its compressed point, base64url without padding: 44 characters
  signature    ECDSA over SHA-256 of signed_text, DER, base64url without padding

P-256 is the machine's own libcrypto (OpenSSL) through ctypes, as the enrolment seal's is (fdf/lib/python/enrollseal.py):
every node has it and no Python module is added. The admin tools' side is net.frognet.ram.AdminSignature, in Java.
"""
from __future__ import annotations

import base64
import binascii
import ctypes
import ctypes.util
import hashlib
import hmac

BUILD = "admin-signature-v1-20261223a"

_NID_P256 = 415
_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551      # the order of P-256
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
        L.EC_POINT_point2oct.restype = sz; L.EC_POINT_point2oct.argtypes = [vp, vp, i, cp, sz, vp]
        L.EC_POINT_mul.argtypes = [vp, vp, vp, vp, vp, vp]
        L.EC_KEY_set_private_key.argtypes = [vp, vp]
        L.BN_bin2bn.restype = vp; L.BN_bin2bn.argtypes = [cp, i, vp]
        L.BN_clear_free.restype = None; L.BN_clear_free.argtypes = [vp]
        L.ECDSA_size.argtypes = [vp]
        L.ECDSA_sign.argtypes = [i, cp, i, cp, ctypes.POINTER(ctypes.c_uint), vp]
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


# ---------------------------------------------------------------- while the password is at hand
def _pair(stretched: bytes):
    """an EC_KEY that holds the pair; the caller frees it"""
    if len(stretched) != 32:
        raise ValueError("the stretched password is 32 bytes")
    L = _lib()
    d = 1 + int.from_bytes(hmac.new(stretched, b"frognet administrator's pair", hashlib.sha384).digest(), "big") % (_N - 1)
    k = L.EC_KEY_new_by_curve_name(_NID_P256)
    if not k:
        raise RuntimeError("libcrypto has no P-256")
    g = L.EC_KEY_get0_group(k)
    b = L.BN_bin2bn(d.to_bytes(32, "big"), 32, None)
    p = L.EC_POINT_new(g)
    try:
        if L.EC_POINT_mul(g, p, b, None, None, None) == 1 and L.EC_KEY_set_private_key(k, b) == 1 and L.EC_KEY_set_public_key(k, p) == 1:
            return k
        L.EC_KEY_free(k)
        raise RuntimeError("libcrypto did not make the administrator's pair")
    finally:
        L.EC_POINT_free(p)
        L.BN_clear_free(b)


def public_key(stretched: bytes) -> str:
    """The administrator's public key, from the stretched password."""
    L = _lib()
    L.EC_KEY_get0_public_key.restype = ctypes.c_void_p; L.EC_KEY_get0_public_key.argtypes = [ctypes.c_void_p]
    k = _pair(stretched)
    try:
        buf = ctypes.create_string_buffer(33)
        if L.EC_POINT_point2oct(L.EC_KEY_get0_group(k), L.EC_KEY_get0_public_key(k), 2, buf, 33, None) != 33:
            raise RuntimeError("libcrypto gave no public key")
        return base64.urlsafe_b64encode(buf.raw).rstrip(b"=").decode()
    finally:
        L.EC_KEY_free(k)


def sign(stretched: bytes, kind: str, role: str, number: int, text: str) -> str:
    """The administrator's signature on one record, from the stretched password."""
    what = hashlib.sha256(signed_text(kind, role, number, text)).digest()
    L = _lib()
    k = _pair(stretched)
    try:
        buf = ctypes.create_string_buffer(L.ECDSA_size(k))
        n = ctypes.c_uint(0)
        if L.ECDSA_sign(0, what, len(what), buf, ctypes.byref(n), k) != 1:
            raise RuntimeError("libcrypto made no signature")
        return base64.urlsafe_b64encode(buf.raw[:n.value]).rstrip(b"=").decode()
    finally:
        L.EC_KEY_free(k)
