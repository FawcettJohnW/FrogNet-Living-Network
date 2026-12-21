# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""[SEALED_ENROLL_V1] the enrolment seal, in Python: what net.frognet.ram.Enroll.Seal is in Java, byte for byte.

A seal is to a P-256 public key (its compressed point, base64url, 44 characters): a key pair made for this one
message, ECDH with the holder's key, HKDF-SHA256 (salt SHA-256(epk || KEY), info "fdfenroll1 seal APP", one block)
to an AES-256-GCM key; the answer's associated data is "ans APP", its IV 12 random bytes. The sealed answer is
{"seal": 1, "epk": the pair's public key, "iv", "ct"} and only the holder of KEY's private half opens it.

[A_DEVICE_IS_GIVEN_ITS_ROLES_SECRET_SEALED_V1] (5 Dec 2026) used by fdf-app's door helper to hand a device the
secret of its Role's channel: the helper is root and reads the secret; the web door passes the sealed answer on and
cannot open it.

P-256 is the machine's own libcrypto (OpenSSL) through ctypes, as core.channel_protection's AES-256-GCM is: every
node has it and no Python module is added.
"""
import base64, ctypes, ctypes.util, hashlib, hmac, json, os, sys

BUILD = "enrollseal-py-v1-20261205a"
_NID_P256 = 415
_COMPRESSED = 2
_L = None


def _lib():
    global _L
    if _L is None:
        name = ctypes.util.find_library("crypto")
        if not name:
            raise RuntimeError("no libcrypto on this machine: the enrolment seal needs OpenSSL")
        L = ctypes.CDLL(name)
        vp, sz = ctypes.c_void_p, ctypes.c_size_t
        L.EC_KEY_new_by_curve_name.restype = vp; L.EC_KEY_new_by_curve_name.argtypes = [ctypes.c_int]
        L.EC_KEY_generate_key.argtypes = [vp]
        L.EC_KEY_get0_group.restype = vp; L.EC_KEY_get0_group.argtypes = [vp]
        L.EC_KEY_get0_public_key.restype = vp; L.EC_KEY_get0_public_key.argtypes = [vp]
        L.EC_KEY_free.argtypes = [vp]
        L.EC_POINT_new.restype = vp; L.EC_POINT_new.argtypes = [vp]
        L.EC_POINT_free.argtypes = [vp]
        L.EC_POINT_oct2point.argtypes = [vp, vp, ctypes.c_char_p, sz, vp]
        L.EC_POINT_point2oct.restype = sz; L.EC_POINT_point2oct.argtypes = [vp, vp, ctypes.c_int, ctypes.c_char_p, sz, vp]
        L.EC_POINT_is_on_curve.argtypes = [vp, vp, vp]
        L.EC_POINT_is_at_infinity.argtypes = [vp, vp]
        L.ECDH_compute_key.argtypes = [ctypes.c_char_p, sz, vp, vp, vp]
        _L = L
    return _L


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _d64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _core():
    here = os.path.dirname(os.path.abspath(__file__))
    for up in (os.environ.get("FROGNET_SEMANTIC", ""), "/opt/frognet_semantic",
               os.path.normpath(os.path.join(here, "..", "..", "..", "..", "..", "..", "frognet_semantic"))):
        if up and os.path.isdir(os.path.join(up, "core")):
            if up not in sys.path: sys.path.insert(0, up)
            break
    from core import channel_protection
    return channel_protection


def seal_to(key, app, obj):
    """OBJ (a JSON object) sealed to KEY for APP: {"seal": 1, "epk", "iv", "ct"}. ValueError when KEY is not a P-256 key."""
    try:
        pk = _d64(str(key))
    except Exception:
        raise ValueError("not a P-256 key")
    if len(pk) != 33 or pk[0] not in (2, 3):
        raise ValueError("not a P-256 key")
    L = _lib()
    k = L.EC_KEY_new_by_curve_name(_NID_P256)
    if not k:
        raise RuntimeError("libcrypto has no P-256")
    g = L.EC_KEY_get0_group(k)
    their = L.EC_POINT_new(g)
    try:
        if (L.EC_POINT_oct2point(g, their, pk, len(pk), None) != 1 or L.EC_POINT_is_on_curve(g, their, None) != 1
                or L.EC_POINT_is_at_infinity(g, their) == 1):
            raise ValueError("not a point of P-256")
        if L.EC_KEY_generate_key(k) != 1:
            raise RuntimeError("libcrypto made no key")
        buf = ctypes.create_string_buffer(33)
        if L.EC_POINT_point2oct(g, L.EC_KEY_get0_public_key(k), _COMPRESSED, buf, 33, None) != 33:
            raise RuntimeError("libcrypto gave no public key")
        epk = buf.raw
        z = ctypes.create_string_buffer(32)
        if L.ECDH_compute_key(z, 32, their, k, None) != 32:
            raise RuntimeError("ECDH failed")
        prk = hmac.new(hashlib.sha256(epk + pk).digest(), z.raw, hashlib.sha256).digest()
        aes = hmac.new(prk, ("fdfenroll1 seal " + app).encode() + b"\x01", hashlib.sha256).digest()
        iv = os.urandom(12)
        ct = _core()._aes_256_gcm_seal(aes, iv, ("ans " + app).encode(), json.dumps(obj, separators=(",", ":")).encode())
        return {"seal": 1, "epk": _b64(epk), "iv": _b64(iv), "ct": _b64(ct)}
    finally:
        L.EC_POINT_free(their)
        L.EC_KEY_free(k)
