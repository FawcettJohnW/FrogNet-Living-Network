################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
################################################################
"""roleframe -- [EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] a socket to a Role's RAM host, under the Role's frame.

John, 4 Dec 2026: "ALL client-server communications are from a client to a RAM host of one sort or another. As such,
there is a dedicated socket and all the rules apply." This is the Python twin of the Java library's RoleFrame
(opt/fdf/src/frognet-ram-java) and of the C++ client's end (ribbit/cpp role_channel.cpp, sealed_stream.cpp): the
client's end of ribbit/cpp/src/channel_frame.cpp (channel-frame-cpp-v18) for the one case a RAM session is -- this end
opened the connection, one Role, sequence 0, the protocol tcp, always sealed
([THE_RAM_CONNECTION_HAS_NO_UNSEALED_STATE_V1]). A RAM host that names its Role takes no other connection.

    first, each way     [33] [0x02] [32 random bytes: this end's opening]
    on the connection   [length] [0x01] [12 bytes] [the data, sealed: aes-256-gcm or chacha20-poly1305]
    the data, opened    [which message] [the sequence, when it is not the last one's] [the bytes]

[A_KEY_IS_ONE_CONNECTIONS_V1] (30 Dec 2026) What a frame is sealed under is one connection's in one direction: made from the
Role's secret, its name, the two openings and which end is sending. A Conn is made once the far end's opening is here.

The secret is the one this machine holds for the Role (/etc/frognet/channel_secrets/<role>, read with the protocol
layer's own reader, core/channel_frame.py; fdf-app made it from the admin key the machine was given). Nothing is
written here. A frame from the RAM host that this end's key does not open is tried under the secret moved forward, a
step at a time, with each cipher ([THE_SECRET_IS_ADVANCED_UNTIL_ITS_KEY_OPENS_V1]); what opens it is where the Role
is, and this process keeps it for its later connections. A RAM host that cannot open what this end sent says HERE
under its own key and ends the connection (Here): the caller opens the session once more.

    c = roleframe.Conn(sock, "openeoc")      sendall / recv / settimeout / setsockopt / shutdown / close, as a socket
"""
import hashlib, hmac, os, struct, sys, threading

BUILD = "roleframe-py-v2-20261230a (a RAM session's end of channel-frame-cpp-v18)"
MAX_STEPS_AHEAD, TAG = 100, 16
PROTECTIONS = ("aes-256-gcm", "chacha20-poly1305")
TCP, SWE, SWP, HRE = b"TCP\x01", b"SWE\x01", b"SWP\x01", b"HRE\x01"
NO_AAD = bytes(8)
SECRETS = os.environ.get("FROGNET_CHANNEL_SECRETS") or "/etc/frognet/channel_secrets"

_core = os.environ.get("FROGNET_CORE", "/opt/frognet_semantic/core")
if os.path.dirname(_core) not in sys.path:
    sys.path.insert(0, os.path.dirname(_core))


class Here(OSError):
    """the far end said where the Role is and ended the connection; this process has taken it"""


def held(role):
    """whether this machine holds a secret for the Role: its programs' sessions to the Role's RAM are then under its channel"""
    return bool(role) and os.path.exists(os.path.join(os.environ.get("FROGNET_CHANNEL_SECRETS") or SECRETS, role.lower()))


def key_for(secret, role):
    return hmac.new(secret, b"frognet channel key\n" + role.encode(), hashlib.sha384).digest()[:32]


def connection_key(role_key, opener, answerer, from_opener):
    return hmac.new(role_key, b"frognet connection key\n" + opener + answerer + (b"opener" if from_opener else b"answerer"), hashlib.sha384).digest()[:32]


def next_secret(secret, role, step):
    return hmac.new(secret, ("next\n%s\n%d" % (role, step)).encode(), hashlib.sha384).digest()


_lock = threading.Lock()
_where = {}            # role -> [secret, step, protection]: where this process knows the Role to be
_learned = {}          # role -> how many times a frame taught this process where the Role is


def learned(role):
    with _lock:
        return _learned.get(role.lower(), 0)


def _start(role):
    with _lock:
        w = _where.get(role)
        if w is None:
            from core import channel_frame as F
            secret, step = F.read_secret(role, os.environ.get("FROGNET_CHANNEL_SECRETS") or SECRETS)[:2]
            w = _where[role] = [bytes(secret), int(step), PROTECTIONS[0]]
        return list(w)


def _varint(z):
    out = bytearray()
    while z >= 0x80:
        out.append(0x80 | (z & 0x7F)); z >>= 7
    out.append(z)
    return bytes(out)


class Conn:
    """one connection under the frame. One thread writes it and one reads it (a lock each)."""

    def __init__(self, sock, role):
        from core import channel_protection as P
        self._P = P
        self.sock, self.role = sock, role.lower()
        secret, step, prot = _start(self.role)
        self._raw = b""
        self._ours = os.urandom(32)
        self.sock.sendall(_varint(33) + b"\x02" + self._ours)
        first = self._body()
        if first is None or len(first) != 33 or first[0] != 2 or first[1:] == self._ours:
            raise OSError("the RAM host did not open this connection%s" % ("" if first is None else ": it is on a build before channel-frame-v22, or it is not the RAM host"))
        self._theirs = first[1:]
        self._key, self._prot = self._made(secret, True), prot
        self._nonce_head, self._nonce_n = os.urandom(8), 0
        self._named, self._count, self._last_out = False, 0, -1
        self._in_key, self._in_secret, self._in_step, self._in_prot = self._made(secret, False), secret, step, prot
        self._last_in, self._count_in, self._last_nonce = -1, {}, None
        self._ready = b""
        self._w, self._r = threading.Lock(), threading.Lock()

    def _made(self, secret, sending):
        return connection_key(key_for(secret, self.role), self._ours, self._theirs, sending)

    # ---- the writer
    def _frame(self, counter, reply, data):
        same = self._last_out == 0
        x = 0
        if counter:
            d = counter - self._count - 1
            x = 1 + ((d << 1) if d >= 0 else ((-d) << 1) - 1)
            self._count = counter
        inner = _varint((x << 2) | (2 if reply else 0) | (1 if same else 0)) + (b"" if same else b"\x00") + data
        self._last_out = 0
        self._nonce_n += 1
        nonce = self._nonce_head + struct.pack(">I", self._nonce_n)
        body = b"\x01" + nonce + self._P.PROTECTIONS[self._prot][0](self._key, nonce, NO_AAD, inner)
        return _varint(len(body)) + body

    def sendall(self, m):
        if not m:
            return
        with self._w:
            unit = b""
            if not self._named:
                unit = self._frame(0, False, self.role.encode()); self._named = True
            self.sock.sendall(unit + self._frame(self._count + 1, False, TCP + bytes(m)))

    # ---- the reader
    def _exact(self, n):
        while len(self._raw) < n:
            d = self.sock.recv(65536)
            if not d:
                return None
            self._raw += d
        b, self._raw = self._raw[:n], self._raw[n:]
        return b

    def _body(self):
        n, shift = 0, 0
        while True:
            b = self._exact(1)
            if b is None:
                return None
            n |= (b[0] & 0x7F) << shift; shift += 7
            if not b[0] & 0x80:
                break
            if shift > 70:
                raise OSError("a number from the RAM host does not end: it does not speak the Role's frame")
        if n < 1 or n > (64 << 20):
            raise OSError("a frame from the RAM host gives its length as %d: it does not speak the Role's frame" % n)
        return self._exact(n)

    def _open(self, prot, key, body):
        try:
            return self._P.PROTECTIONS[prot][1](key, body[1:13], NO_AAD, body[13:])
        except Exception:
            return None

    def _opened(self, body):
        if body[0] != 1:
            raise OSError("the RAM host sent a frame that is not sealed: refused")
        if len(body) < 13 + TAG:
            raise OSError("a sealed frame from the RAM host is %d bytes" % len(body))
        inner = self._open(self._in_prot, self._in_key, body)
        if inner is None:
            sec = self._in_secret
            for a in range(MAX_STEPS_AHEAD + 1):
                if a:
                    sec = next_secret(sec, self.role, self._in_step + a)
                k = self._made(sec, False)
                for p in PROTECTIONS:
                    inner = self._open(p, k, body)
                    if inner is not None:
                        self._in_key, self._in_secret, self._in_step, self._in_prot = k, sec, self._in_step + a, p
                        with _lock:
                            w = _where.get(self.role)
                            if w is not None and (self._in_step > w[1] or (self._in_step == w[1] and p != w[2])):
                                _where[self.role] = [sec, self._in_step, p]
                                _learned[self.role] = _learned.get(self.role, 0) + 1
                        break
                if inner is not None:
                    break
        if inner is None:
            raise OSError("a sealed frame from the RAM host opens under no key made from the secret this machine holds for '%s', "
                          "nor under any of the %d steps after it" % (self.role, MAX_STEPS_AHEAD))
        nonce = (body[1:9], struct.unpack(">I", body[9:13])[0])
        if self._last_nonce and self._last_nonce[0] == nonce[0] and nonce[1] <= self._last_nonce[1]:
            raise OSError("a sealed frame from the RAM host was already taken on this connection: refused")
        self._last_nonce = nonce
        return inner

    def _message(self):
        """the next message's bytes (never empty), or None: the connection ended"""
        while True:
            body = self._body()
            if body is None:
                return None
            inner = self._opened(body)
            i, z, shift = 0, 0, 0
            while True:
                if i >= len(inner) or shift > 70:
                    raise OSError("a frame from the RAM host does not say which message it is")
                b = inner[i]; i += 1
                z |= (b & 0x7F) << shift; shift += 7
                if not b & 0x80:
                    break
            stream = self._last_in
            if not z & 1:
                if i >= len(inner):
                    raise OSError("a frame from the RAM host does not say which sequence it is on")
                stream = inner[i]; i += 1
            self._last_in = stream
            x, counter = z >> 2, 0
            if x:
                x -= 1
                counter = self._count_in.get(stream, 0) + 1 + (-((x + 1) >> 1) if x & 1 else (x >> 1))
                self._count_in[stream] = counter
            reply, data = bool(z & 2), inner[i:]
            if counter == 0 and reply:                               # a call
                if data[:4] == HRE:
                    raise Here("the RAM host could not open what this end sent, said where the Role is, and ended the connection")
                continue                                             # (a switch: the next frame shows the new way)
            if counter == 0:                                         # the far end names its sequence: this Role's
                if data.decode("utf-8", "replace") != self.role:
                    raise OSError("the RAM host named another Role on this connection: refused")
                continue
            if data[:4] != TCP:
                raise OSError("data from the RAM host begins with a protocol's word a RAM connection does not carry: refused")
            if len(data) > 4:
                return data[4:]

    def recv(self, n):
        with self._r:
            while not self._ready:
                m = self._message()
                if m is None:
                    return b""
                self._ready = m
            b, self._ready = self._ready[:n], self._ready[n:]
            return b

    # ---- the rest of a socket
    def settimeout(self, t): self.sock.settimeout(t)
    def setsockopt(self, *a): self.sock.setsockopt(*a)
    def shutdown(self, how): self.sock.shutdown(how)
    def close(self): self.sock.close()
