#!/opt/frognet_semantic/venv/bin/python3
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
"""
daemon/engine/session.py

Semantic session: two-socket architecture.

  _recv_sock: the connection the proxy opened TO daemon:9009.
              Reader thread reads inbound request frames from this socket only.
  _send_sock: the connection the daemon opened BACK to proxy:9010.
              Writer thread drains the reply queue onto this socket only.

Worker pool (256 threads) executes requests and posts (seq, reply) tuples
onto the reply queue.  Writer thread drains that queue in arrival order.
No shared send lock, no _flush_responses polling loop.

CRITICAL: REQ_REPEAT ALWAYS re-executes against the backend.
The "REPEAT" means the REQUEST is the same - not that we skip execution.
We compare the NEW response to the CACHED response to decide SAME vs DIFF.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import socket
import struct
import time
import threading
from core.adaptive_pool import AdaptivePool
from typing import Tuple, Optional, Dict, Any, List
from core.transport_driver import TransportDriver

from daemon.daemon_metrics import bump_daemon_cache, bump_semantic, bump_daemon_coalesce
from daemon.daemon_metrics import bump_link_quality

from daemon.engine.packet import (
    SEM_HDR_V1_LEN,
    extract_origin_dest_and_normalize_packet,
    remote_of as _remote_of,
)
from daemon.engine.execution import ExecutionEngine
from daemon.util.log import debug, trace
# [SAME_IS_BACK_V1] the response cache is consulted again.
from daemon.cache import semcache_db
from daemon.upstream.client import HttpClient

from core.codec import SemanticCodec, REQ_HASH_LEN
from core.tokens import TokenStore
from core.semcache_wire import (
    try_parse,
    wrap_resp_same, wrap_resp_diff, wrap_resp_raw, wrap_req_miss, wrap_error,
    OP_REQ_FULL, OP_REQ_REPEAT, OP_REQ_RAW, OP_REQ_DIFF, OP_ERROR, OP_REQ_SAME_MISS,
    OP_HELLO,                                                # ---- ADDED ----
    op_name
)
from core.semcache_id import same_id as compute_same_id
from core.semcache_wire import wrap_hello

import subprocess
import threading

_LOCAL_GW_LOCK = threading.Lock()
_LOCAL_GW_CACHED = ""   # empty until first successful resolution
_LOCAL_GW_LAST_REPORT = 0.0
_LOCAL_GW_REPORT_EVERY_SEC = 30.0

def _get_local_gw() -> str:
    """Resolve this daemon's local FrogNet IP for HELLO frames.

    Cached lazily - populated on first call that finds a real address
    (i.e. anything other than "0.0.0.0" or empty), then reused.  Until
    that point each call re-polls so the daemon doesn't bake
    "0.0.0.0" into HELLOs when started before the served interface
    is up.  Honors $FROGNET_LOCAL_GW as an operator override.
    """
    global _LOCAL_GW_CACHED
    if _LOCAL_GW_CACHED and _LOCAL_GW_CACHED != "0.0.0.0":
        return _LOCAL_GW_CACHED
    with _LOCAL_GW_LOCK:
        if _LOCAL_GW_CACHED and _LOCAL_GW_CACHED != "0.0.0.0":
            return _LOCAL_GW_CACHED
        val = os.environ.get("FROGNET_LOCAL_GW", "").strip()
        if val:
            _LOCAL_GW_CACHED = val
            return _LOCAL_GW_CACHED
        # [NO_FALLBACK_V1] See the matching block in
        # proxy/transport_semantic.py. This value is the HELLO body the daemon
        # sends back on the RETURN channel (set_send_sock), so 0.0.0.0 here
        # means the proxy is told the return path belongs to nobody. The
        # sentinel stays for the genuine startup race - this function re-polls
        # until a real address appears - but each of the three ways to reach it
        # now names itself, rate-limited.
        global _LOCAL_GW_LAST_REPORT
        try:
            r = subprocess.run(
                ["getEth0Address"], capture_output=True, text=True,
                check=False, timeout=5.0)
            if r.returncode == 0 and r.stdout.strip():
                _LOCAL_GW_CACHED = r.stdout.strip()
                return _LOCAL_GW_CACHED
            reason = (f"getEth0Address rc={r.returncode} "
                      f"stdout={r.stdout.strip()[:80]!r} "
                      f"stderr={r.stderr.strip()[:120]!r}")
        except (OSError, subprocess.SubprocessError) as e:
            reason = f"getEth0Address did not run: {type(e).__name__}: {e}"
        now = time.time()
        if (now - _LOCAL_GW_LAST_REPORT) >= _LOCAL_GW_REPORT_EVERY_SEC:
            _LOCAL_GW_LAST_REPORT = now
            print(f"[DAEMON-SESSION] LOCAL GW UNKNOWN: {reason} - emitting "
                  f"0.0.0.0 in the RETURN HELLO; the proxy has no return "
                  f"address for us until this resolves", flush=True)
        return "0.0.0.0"

_MAX_FRAME = int(os.environ.get("FROGNET_SEM_MAX_FRAME", "4194304"))
_DEBUG = os.environ.get("FROGNET_DEBUG", "0").strip() == "1"
# [ADAPTIVE_POOL_V1] The two pools have no size (core/adaptive_pool.py): a thread is started when work has waited and
# none is free, and ends after a minute idle. Until 1 Dec 2026 the fast pool was 256 threads and the database pool four
# for each core, both started as needed and never ended. What bounds the database is its own connection pool, not a
# count of threads here.
_COALESCE_WAIT_SEC = float(os.environ.get("FROGNET_DAEMON_COALESCE_WAIT", "0.0"))
# [RETURN_ONLY_V1] _PROXY_CALLBACK_PORT removed - daemon no longer dials proxy.
_RPC_TIMEOUT_SEC = float(os.environ.get("FROGNET_SEM_RPC_TIMEOUT", "45"))

# Health check magic hash - size matches REQ_HASH_LEN
HEALTH_CHECK_HASH = b'\xff' * REQ_HASH_LEN
HEALTH_CHECK_SAME_ID = b'\xff' * 16


# ====================================================================
# RESPONSE REFERENCE CACHE (for diff encoding outgoing responses)
# ====================================================================
# None = never sent, {} = sent with zero fields.
# [INSTANCE_REFERENCES_V1] Keyed (peer_ip, opcode, instance): an answer is differenced against the last answer for the
# SAME instance (the location in the request, core/tuple_key.py), never against another instance of the template.
_response_references: Dict[Tuple[str, int, str], Optional[Dict[str, Any]]] = {}
# (No lock. Each of these is one operation on the dict, and a reference is replaced whole, never changed in place; what
# has to happen in order, read, encode, set, happens on the session's writer: see _Deferred.)



# [DIAG-REF] (Seattle7 2026-11-08: "DIFF decode failed: a splice without its reference string (row.UpdatedAt, absent
# from the reference)", 31 since boot; Seattle5 0) every move of a response reference, on both ends, with the same
# fingerprint: the instance, the keys, a hash of the values, who moved it and why. The first line where the two ends'
# hashes for one instance part is the cause.
import sys as _dr_sys, time as _dr_time, hashlib as _dr_hl, threading as _dr_th
def _diag_ref(side, peer, opcode, inst, action, ref, extra=""):
    try:
        f = _dr_sys._getframe(2)
        who = "%s:%d<%s:%d" % (f.f_code.co_name, f.f_lineno, f.f_back.f_code.co_name if f.f_back else "?", f.f_back.f_lineno if f.f_back else 0)
        if ref is None:
            keys, h = "-", "none"
        else:
            keys = ",".join(sorted(str(k) for k in ref))
            h = _dr_hl.sha1(json.dumps(ref, sort_keys=True, default=repr).encode("utf-8", "replace")).hexdigest()[:10]
        _dr_sys.stderr.write("[DIAG-REF] t=%.3f side=%s peer=%s opcode=%s inst=%r action=%s hash=%s keys=[%s] by=%s thr=%s %s\n"
                             % (_dr_time.time(), side, peer, opcode, inst, action, h, keys, who, _dr_th.current_thread().name, extra))
        _dr_sys.stderr.flush()
    except Exception as _e:
        _dr_sys.stderr.write("[DIAG-REF] log failed: %r\n" % (_e,))


def _get_response_reference(peer_ip: str, opcode: int, inst: str) -> Optional[Dict[str, Any]]:
    ref = _response_references.get((peer_ip, opcode, inst))
    return ref.copy() if ref is not None else None


def _set_response_reference(peer_ip: str, opcode: int, inst: str, ref: Dict[str, Any]) -> None:
    _response_references[(peer_ip, opcode, inst)] = ref.copy()
    _diag_ref("daemon", peer_ip, opcode, inst, "set", ref)


def _clear_response_reference(peer_ip: str, opcode: int, inst: str) -> None:
    """Clear response ref on REQ_FULL so diff-encode sends all fields."""
    _response_references.pop((peer_ip, opcode, inst), None)
    _diag_ref("daemon", peer_ip, opcode, inst, "clear", None)
# ====================================================================
# REQUEST COALESCING (cross-session)
# ====================================================================
# One upstream execution per req_hash.  If two proxies send the same
# req_hash while the first is still executing against Apache, the
# second waits and gets the same reply bytes.

class _DaemonInflight:
    __slots__ = ("event", "reply", "error")
    def __init__(self):
        self.event = threading.Event()
        self.reply: Optional[bytes] = None
        self.error: Optional[Exception] = None

# [COALESCE_PER_PEER_V1] keyed on (peer_ip, req_hash): a reply is a difference against ITS peer's reference
# (_diff_encode_response), so it is handed only to a caller from that peer. Handed to another peer it decoded against a
# reference that peer does not hold, and that peer's reference never moved (daemon/test_coalesce_per_peer_oracle.py).
# Sharing one execution across peers needs the upstream call coalesced inside ExecutionEngine.execute, with each peer's
# reply encoded for it -- not done here.
_daemon_inflight: Dict[Tuple[str, bytes], _DaemonInflight] = {}
_daemon_inflight_lock = threading.RLock()


def _debug(msg: str) -> None:
    if _DEBUG:
        print(f"[DAEMON-SESSION] {msg}", flush=True)


def _recv_exact(conn: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        blk = conn.recv(n - len(buf))
        if not blk:
            raise RuntimeError("socket closed")
        buf.extend(blk)
    return bytes(buf)


def _recv_frame(conn: socket.socket) -> bytes:
    hdr = _recv_exact(conn, 4)
    (n,) = struct.unpack("!I", hdr)
    if n <= 0 or n > _MAX_FRAME:
        raise RuntimeError(f"bad frame length {n}")
    return _recv_exact(conn, n)


def _send_frame(conn: socket.socket, payload: bytes) -> None:
    n = len(payload)
    if n <= 0 or n > _MAX_FRAME:
        raise RuntimeError(f"invalid frame size {n}")
    conn.sendall(struct.pack("!I", n))
    conn.sendall(payload)


# Shared executor - one pool for all sessions
_executor: Optional[AdaptivePool] = None
_executor_lock = threading.RLock()

_http_client: Optional[HttpClient] = None
_http_client_lock = threading.RLock()

_codec: Optional[SemanticCodec] = None


def _get_codec() -> SemanticCodec:
    global _codec
    if _codec is None:
        _codec = SemanticCodec()
    return _codec


def _get_executor() -> AdaptivePool:
    """The pool for echo, discovery and what is answered locally."""
    global _executor
    if _executor is None:
        with _executor_lock:
            if _executor is None:
                _executor = AdaptivePool("daemon-fast")
                print("[DAEMON-SESSION] [ADAPTIVE_POOL_V1] the fast pool (echo, discovery, local): a thread when work "
                      "has waited %.0f ms and none is free, ended after %.0f s idle" % (_executor.starve_s * 1000, _executor.idle_s), flush=True)
    return _executor


# -- Database executor: limited to what MySQL can handle --
_db_executor: Optional[AdaptivePool] = None
_db_executor_lock = threading.RLock()

# Opcodes that NEVER hit the database -- instant local responses
_FAST_OPCODES = frozenset({
    61080,   # frognet_echo.php
    # Add getHosts, discovery opcodes as identified
})

# Hash->opcode cache for REQ_REPEAT routing
_hash_opcode: Dict[bytes, int] = {}
_hash_opcode_lock = threading.RLock()


def _get_db_executor() -> AdaptivePool:
    """The pool for work that goes to the database (sensor data, api.php)."""
    global _db_executor
    if _db_executor is None:
        with _db_executor_lock:
            if _db_executor is None:
                _db_executor = AdaptivePool("daemon-db")
                print("[DAEMON-SESSION] [ADAPTIVE_POOL_V1] the database pool (sensor data, api.php): a thread when work "
                      "has waited %.0f ms and none is free, ended after %.0f s idle" % (_db_executor.starve_s * 1000, _db_executor.idle_s), flush=True)
    return _db_executor


def _remember_opcode(req_hash: bytes, opcode: int) -> None:
    """Cache hash->opcode so future REQ_REPEAT routes correctly."""
    if not req_hash or not opcode:
        return
    with _hash_opcode_lock:
        _hash_opcode[req_hash] = opcode
        if len(_hash_opcode) > 8192:
            for k in list(_hash_opcode.keys())[:2048]:
                _hash_opcode.pop(k, None)


class FrameMalformed(RuntimeError):
    """A frame parsed as FNWP but its fields do not hold together."""


def _is_fast_frame(frame: bytes) -> bool:
    """Peek at a frame to decide: fast executor or db executor.
    Returns True for echo/discovery (no database).
    Returns False for sensor data (hits MySQL).
    Unknown -> False (safe default on databasehost)."""
    msg = try_parse(frame)
    if msg is None:
        return False

    # REQ_FULL / REQ_DIFF: opcode in payload
    if msg.payload and len(msg.payload) >= 4:
        # [NO_FALLBACK_V1] `except (struct.error, IndexError): pass` fell
        # through to the REQ_REPEAT branch below and then to "unknown -> db
        # executor". A malformed FNWP payload was therefore reclassified as an
        # ordinary slow-path request and executed, instead of being reported as
        # the framing fault it is. The length guard is the real check and it is
        # wrong: the unpack reads payload[2:6], which needs 6 bytes, not 4.
        # That off-by-two is what made the handler necessary in the first place.
        if len(msg.payload) >= 6:
            opcode = struct.unpack("<I", msg.payload[2:6])[0]
            if msg.req_hash:
                _remember_opcode(msg.req_hash, opcode)
            return opcode in _FAST_OPCODES
        raise FrameMalformed(
            f"payload is {len(msg.payload)}B, need >=6 to read the opcode at "
            f"[2:6] (op={getattr(msg, 'op', '?')} "
            f"req_hash={(msg.req_hash or b'').hex() or 'none'})")

    # REQ_REPEAT: check cache
    if msg.req_hash:
        with _hash_opcode_lock:
            opcode = _hash_opcode.get(msg.req_hash)
        if opcode is not None:
            return opcode in _FAST_OPCODES

    # Unknown hash on first REQ_REPEAT -> db executor (safe default)
    return False


def _get_http_client() -> HttpClient:
    global _http_client
    if _http_client is None:
        with _http_client_lock:
            if _http_client is None:
                _http_client = HttpClient()
    return _http_client


def _serialize_headers(headers: Dict[str, str]) -> bytes:
    return json.dumps(headers, separators=(",", ":")).encode("utf-8")


def _deserialize_headers(data: bytes) -> Dict[str, str]:
    """[NO_FALLBACK_V1] Mirror of the proxy-side function in
    proxy/transport_semantic.py. Empty means no headers; a non-empty block that
    will not decode is a framing or codec fault and raises.

    Both used to return {}, on both ends of the wire, so the two sides silently
    agreed that a corrupt header block meant the peer had sent nothing.
    """
    if not data:
        return {}
    try:
        obj = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise FrameMalformed(
            f"{len(data)}B header block did not decode: {type(e).__name__}: {e} "
            f"(first 64B: {data[:64]!r})") from e
    if not isinstance(obj, dict):
        raise FrameMalformed(
            f"{len(data)}B header block decoded to {type(obj).__name__}, "
            f"expected object")
    return obj


def response_body_hash(dyn_vals, status: int) -> bytes:
    """[SAME_COMPARES_THE_BODY_V1] Hash of what the response IS, not how it was
    encoded this time.

    The pre-[NO_CACHES_V1] code hashed the wrong thing:

        new_raw_hash = hashlib.sha256(sem_resp).digest()     # session.py:818

    sem_resp is the SEMANTIC REPLY BYTES -- execute()'s own docstring calls it
    that. The semantic encoding is diff-encoded against the reply reference, so
    the SAME response body produces DIFFERENT bytes depending on what the
    reference held at that instant: after a reference update, after a REQ_MISS,
    after a reconnect, or for a different peer. The hash then differed although
    the response had not changed, RESP_SAME was missed, and a full DIFF went out
    instead.

    That is why SAME survived at a low steady rate and vanished under a burst: a
    burst churns the reference, so the encoding -- and the hash -- moved on
    almost every request.

    The raw path in the same file always did it correctly:

        new_raw_hash = hashlib.sha256(resp_body_bytes).digest()   # session.py:915

    Both wrote the same `raw_hash` column and compared against the same
    old_raw_hash, so the two paths disagreed about what the column meant.

    dyn_vals is the engine's extracted field values -- the response itself,
    before any encoding. Hashed in a CANONICAL form: sorted by field name, with
    the value serialised by repr so 1 and "1" and 1.0 do not collide, and the
    status folded in so a 200 and a 500 carrying the same text are not "the
    same response". Sorting matters -- field ORDER is a property of the template
    and can shift when a template is re-learned, which would otherwise
    reintroduce exactly the false-difference this fixes.
    """
    h = hashlib.sha256()
    h.update(b"status:%d\n" % int(status))
    for k, v in sorted(dyn_vals or [], key=lambda kv: str(kv[0])):
        h.update(("%s=%r\n" % (k, v)).encode("utf-8", "surrogateescape"))
    return h.digest()


def _diff_encode_response(
    peer_ip: str,
    opcode: int,
    inst: str,
    dynamic_vals: List[Tuple[str, Any]],
    type_map: Dict[str, str],
) -> bytes:
    """
    Diff-encode a response against the stored reference for this (peer_ip, opcode, instance).

    An identical answer (nothing to difference) is sent fully encoded, as before. [NO_FALLBACK_V1] An encode that
    FAILS is not papered over with a full encode: it raised here and the reference was then overwritten, so the two
    sides' references could no longer be known equal. It raises, naming the peer, opcode and instance.
    """
    codec = _get_codec()
    ref = _get_response_reference(peer_ip, opcode, inst)
    _diag_ref("daemon", peer_ip, opcode, inst, "encode-against", ref, "fields=%s" % ",".join(k for k, _v in (dynamic_vals or [])))

    try:
        diff_bytes, new_ref, is_identical = codec.encode_reply_diff(
            opcode=opcode,
            dynamic_vals=dynamic_vals,
            type_map=type_map,
            reference=ref,
            tokens=TokenStore([]),
        )
    except Exception as e:
        raise RuntimeError(f"diff_encode_response: encode_reply_diff failed peer={peer_ip} opcode={opcode} "
                           f"instance={inst!r} fields={[k for k, _v in (dynamic_vals or [])]}: {e!r}") from e
    _set_response_reference(peer_ip, opcode, inst, new_ref)

    if is_identical or not diff_bytes:
        _debug(f"diff_encode_response: identical or empty for opcode={opcode}, using full encoding")
        return codec.encode_reply(
            opcode=opcode,
            dynamic_vals=dynamic_vals,
            type_map=type_map,
            tokens=TokenStore([]),
        )

    return diff_bytes
def _make_full_req_blob(
    engine: "ExecutionEngine",
    opcode: int,
    prepared,
    trailer: bytes,
) -> Optional[bytes]:
    """Re-encode THIS request's merged values as a FLAG_DIFF=0 (full) packet.
    Stored as req_blob for REQ_DIFF so a future REQ_REPEAT can decode it
    without depending on any reference state.
    [REFERENCES_MOVE_IN_WIRE_ORDER_V1] The values are the prepared request's own, not the instance's current
    reference: that reference now moves on the socket thread as later frames arrive, so by the time a worker stores
    this entry the reference may already be a LATER request's -- and a REQ_REPEAT of this hash would then re-execute
    that later request (proven: limit=1 answered with limit=5's rows)."""
    if prepared is None or prepared.req_tpl is None:
        return None
    req_tpl = prepared.req_tpl
    url_vals  = list(prepared.url_vals or [])
    json_vals = list(prepared.json_vals or [])

    codec = _get_codec()
    full_packet = codec.encode_request(
        opcode=opcode,
        url_vals=url_vals,
        json_vals=json_vals,
        type_map=req_tpl.type_map or {},
        tokens=TokenStore(req_tpl.tokens),
        compress=True,
    )
    return full_packet + trailer


# ====================================================================
# SemanticSession - two-socket, dedicated reader + writer threads
# ====================================================================

class _Deferred:
    """[REFERENCES_MOVE_IN_WIRE_ORDER_V1] [A_CONNECTIONS_WIRE_HAS_ONE_OWNER_V1] A reply whose reference-moving part has
    not run yet. John, 2026-11-21: "Move everything that depends on wire order into that writer and the reader: the
    difference encoding, references... Nothing replaces [the locks]." A handler does everything that does not depend
    on the order of the wire on its own thread (it runs the request), and hands the rest, which reads and moves the
    response reference and builds the reply, to the session's writer as this. The writer runs it when it takes the
    reply off its queue, so the order references move IS the order replies go on the wire, with no lock. Until 21 Nov
    a per-session lock (_encode_lock) was taken from the reference's move to the queue's put to get the same order."""
    __slots__ = ("fn", "value", "done", "on_done")

    def __init__(self, fn, on_done=None):
        self.fn, self.value, self.done, self.on_done = fn, None, threading.Event(), on_done

    def resolve(self) -> bytes:
        """The writer's call: run it, once, and give the reply's bytes."""
        if not self.done.is_set():
            try:
                self.value = self.fn()
            except Exception as e:
                debug(f"[Daemon PROCESS ERROR] the deferred part of a reply raised: {e!r}")
                self.value = wrap_error(503, f"process error: {e!r}")
            self.fn = None
            self.done.set()
            if self.on_done is not None:
                try:
                    self.on_done(self.value)
                except Exception as e:
                    debug(f"[Daemon PROCESS ERROR] after a deferred reply: {e!r}")
        return self.value

    def wait(self) -> bytes:
        """Another request that shares this one's execution (coalescing): held until the writer has run it."""
        self.done.wait()
        return self.value


class _Emitter:
    """What a handler hands the reference-moving part of its reply to. With a queue (a session), defer() puts a
    _Deferred on the writer's queue and returns it. A harness that calls _process_frame_inner directly has no queue:
    the part runs at once and the reply is returned as before."""
    __slots__ = ("seq", "wire_in", "q", "sent", "on_done")

    def __init__(self, seq=0, wire_in=0, q=None):
        self.seq, self.wire_in, self.q = seq, wire_in, q
        self.sent, self.on_done = False, None

    def defer(self, fn):
        if self.q is None:
            return fn()
        d = _Deferred(fn, self.on_done)
        self.q.put((self.seq, d, self.wire_in))
        self.sent = True
        return d


_NO_EMIT = _Emitter()


class EngineSession:
    """[WE_OWN_THE_WIRE_V1] The engine's side of one peer's session: everything ABOVE the transport driver. It is
    handed frames (_submit_frame) and puts each reply, with the number of the frame it answers, on _reply_q. It opens
    no connection, reads no socket and writes none: that is the driver's (core/transport_driver.py). John, 18 Nov:
    "connection, send, and receive must be part of the driver"; of splitting this class from the TCP sockets it used
    to hold: "Of course. It is the right thing."

    Worker pool submits (seq, reply, wire_in) tuples to _reply_q; whoever runs the driver drains it."""

    #: whether this session's requests arrive inside the frame (core/channel_frame.py), the only place a Role's traffic
    #: is sealed. The frame carrier's session says True (daemon/engine/server_homa.py); every other session is not.
    in_frame = False
    _refused_unsealed = 0

    def _sealed_role_outside_the_frame(self, dest_host: str):
        """[A_SEALED_ROLE_IS_NOT_TAKEN_UNSEALED_V1] Found on John's network, 23 Nov 2026: his nodes sent a sealed Role's
        traffic on the plain TCP wire, and the daemons at the other end ran it. A request for a memory of a Role whose
        setting is sealed, arriving outside the frame, was not sealed by anyone: it is refused and logged, never run.
        Returns the refusal's bytes, or None for every other request."""
        from core import channel_setting
        role = channel_setting.ram_of(dest_host)
        if not role or self.in_frame or not (channel_setting.setting_of(role) or {}).get("number"):
            return None
        EngineSession._refused_unsealed += 1
        n = EngineSession._refused_unsealed
        if n & (n - 1) == 0:                              # the 1st, 2nd, 4th, 8th ... are said; each one is counted
            print("[CHANNEL-SETTING] [A_SEALED_ROLE_IS_NOT_TAKEN_UNSEALED_V1] a request from %s for %s arrived outside the "
                  "frame, unsealed, and the Role %r is sealed: REFUSED, not run (%d so far in this daemon). The sender "
                  "runs a build that does not put a Role's traffic in the frame." % (self.peer_ip, dest_host, role, n), flush=True)
        # [A_REFUSAL_STATES_THE_NUMBER_V1] the number is what a sequence's first frame states in the clear already. An
        # end that has just started holds no setting for the Role, cannot know it is sealed, and is refused here: with
        # the number it seals from the secret it holds and asks again (core/channel_setting.py). No key, no secret.
        return wrap_error(403, "the Role %r is sealed: its traffic is taken only inside the frame [SEALED_AT_NUMBER %d]"
                          % (role, int((channel_setting.setting_of(role) or {}).get("number") or 0)))

    def __init__(self, peer_ip: str, resolver, http_client=None):
        from core import channel_setting                 # [CHANNEL_SETTING_IS_A_TUPLE_V1] a session arriving is an event:
        channel_setting.current()                        # a hold on the channel's tuple that was not taken is held again
        self.peer_ip = peer_ip
        self.established = False      # [WRITER_GONE_V1] set once the permanent connection is up
        self.on_established = None    # the server's count of live sessions per peer
        self.resolver = resolver
        self._http_client = http_client or _get_http_client()
        self.engine = ExecutionEngine(resolver=self.resolver, http_client=self._http_client)
        self._request_seq = 0
        self._reply_q: queue.Queue[Tuple[int, bytes, int]] = queue.Queue()
        self._alive = True

    def _submit_frame(self, frame: bytes, seq: int, wire_in: int,
                      fast_exec, db_exec) -> None:
        """Classify and dispatch one frame.

        [NO_FALLBACK_V1] _is_fast_frame() now raises FrameMalformed instead of
        silently reclassifying a broken payload as an ordinary slow-path
        request. A malformed frame is a fact about the peer, not about this
        session, so it is named and dropped - the session keeps reading. It is
        NOT executed on either pool: running a request whose opcode could not be
        read is how a framing fault turns into a database query nobody asked
        for.
        """
        try:
            fast = _is_fast_frame(frame)
        except FrameMalformed as e:
            print(f"[DAEMON-SESSION] MALFORMED FRAME from {self.peer_ip} "
                  f"seq={seq} {wire_in}B dropped: {e} "
                  f"(first 32B: {frame[:32]!r})", flush=True)
            return
        # [REFERENCES_MOVE_IN_WIRE_ORDER_V1] The request reference moves HERE, on the socket thread, in arrival order:
        # decode and merge now, execute on the pool. A decode that fails is redone on the pool and answered there.
        prepared = None
        try:
            msg = try_parse(frame)
            self.engine.asker_says(getattr(msg, "order", None))      # [THE_FRAME_SAYS_ITS_FIELD_ORDER_V1] for begin()
            if msg is not None and msg.op in (OP_REQ_FULL, OP_REQ_DIFF) and msg.payload and len(msg.payload) >= SEM_HDR_V1_LEN:
                _o, _d, normalized = extract_origin_dest_and_normalize_packet(packet=msg.payload, peer_ip=self.peer_ip)
                prepared = self.engine.begin(normalized_packet=normalized, peer_ip=self.peer_ip,
                                             require_reference=(msg.op == OP_REQ_DIFF))
            elif msg is not None and msg.op == OP_REQ_REPEAT and msg.req_hash and msg.req_hash != HEALTH_CHECK_HASH:
                cached = semcache_db.lookup_for_repeat(msg.req_hash)
                if cached and not cached[3] and cached[0] and len(cached[0]) >= SEM_HDR_V1_LEN:
                    _o, _d, normalized = extract_origin_dest_and_normalize_packet(packet=cached[0], peer_ip=self.peer_ip)
                    prepared = self.engine.begin(normalized_packet=normalized, peer_ip=self.peer_ip)
        except Exception as e:
            print(f"[REFERENCES_MOVE_IN_WIRE_ORDER_V1] begin() on the socket thread failed seq={seq} peer={self.peer_ip}: {e!r}; the worker will decode it", flush=True)
            prepared = None
        (fast_exec if fast else db_exec).submit(
            self._process_frame, frame, seq, wire_in, prepared)


    def _process_frame(self, frame: bytes, seq: int, wire_in: int, prepared=None) -> None:
        """Called in executor thread.  Posts result to _reply_q - never raises."""
        # [PEER_LINK_QUALITY_V1 2026-05-25] Measure the full process
        # time for this frame and record one sample.  This is the
        # universal funnel for incoming frames: both success and
        # exception paths come through here.  exec_ms here is
        # daemon-side processing only - NOT network RTT (that's
        # measured on the proxy side where t0 happens before the
        # send and t1 after the reply).
        _t0_link = time.monotonic()
        _status = "ok"
        emit = _Emitter(seq, wire_in, self._reply_q)

        def _sample(reply_bytes, status="ok"):
            # bytes_out is the reply about to go on the wire, not "what actually went": the write_loop may later fail
            # to send it. That is fine: from the link's perspective this frame contributes (wire_in inbound,
            # len(reply) outbound) to demand on the path; a write_loop failure shows up downstream as session
            # teardown plus a gap in samples.
            bump_link_quality(
                peer_ip=self.peer_ip,
                rtt_ms=(time.monotonic() - _t0_link) * 1000.0,
                bytes_out=len(reply_bytes),
                bytes_in=wire_in,
                status=status,
            )
        emit.on_done = _sample                           # a reply finished by the writer is sampled there
        try:
            _, reply, _ = self._process_frame_inner(frame, seq, wire_in, emit=emit, prepared=prepared)
        except Exception as e:
            debug(f"[Daemon PROCESS ERROR] seq={seq} peer={self.peer_ip}: {e!r}")
            reply = wrap_error(503, f"process error: {e!r}")
            _status = "fail"
        if not emit.sent:
            if isinstance(reply, _Deferred):             # another request's execution, shared (coalescing)
                reply = reply.wait()
            _sample(reply, _status)
            self._reply_q.put((seq, reply, wire_in))

    def _process_frame_inner(self, frame: bytes, seq: int, wire_in: int, emit=_NO_EMIT, prepared=None) -> Tuple[int, bytes, int]:
        msg = try_parse(frame)

        if msg is None:
            _debug(f"non-FNW1 frame from {self.peer_ip}, {wire_in} bytes - rejecting")
            return (seq, wrap_error(400, "non-FNW1 frame rejected"), wire_in)

        if _DEBUG:
            print(f"[DBG-DAEMON] === FNW1 {op_name(msg.op)} from {self.peer_ip} seq={seq} wire={wire_in}B ===", flush=True)
            if msg.req_hash:
                print(f"[DBG-DAEMON] req_hash={msg.req_hash.hex()} (len={len(msg.req_hash)})", flush=True)
            if msg.payload:
                print(f"[DBG-DAEMON] payload_len={len(msg.payload)}", flush=True)

        req_hash = msg.req_hash
        can_coalesce = (
            req_hash is not None
            and len(req_hash) == REQ_HASH_LEN
            and req_hash != HEALTH_CHECK_HASH
        )

        if can_coalesce:
            inflight_key = (self.peer_ip, req_hash)          # [COALESCE_PER_PEER_V1]
            with _daemon_inflight_lock:
                existing = _daemon_inflight.get(inflight_key)
                if existing is not None:
                    _debug(f"COALESCE: waiting on in-flight exec for hash={req_hash.hex()} (from {self.peer_ip})")
                else:
                    entry = _DaemonInflight()
                    _daemon_inflight[inflight_key] = entry

            if existing is not None:
                if existing.event.wait(timeout=_COALESCE_WAIT_SEC):
                    if existing.error is None and existing.reply is not None:
                        _debug(f"COALESCE: served from in-flight result for hash={req_hash.hex()} ({len(existing.reply)}B)")
                        bump_daemon_coalesce(peer_ip=self.peer_ip)
                        return (seq, existing.reply.wait() if isinstance(existing.reply, _Deferred) else existing.reply, wire_in)
                _debug(f"COALESCE: timeout/fail for hash={req_hash.hex()}, executing independently")
                reply = self._dispatch_fnw1(msg, emit, prepared)
                return (seq, reply, wire_in)

            try:
                reply = self._dispatch_fnw1(msg, emit, prepared)
                entry.reply = reply
            except Exception as e:
                entry.error = e
                reply = wrap_error(503, f"handler error: {e!r}")
            finally:
                entry.event.set()
                with _daemon_inflight_lock:
                    _daemon_inflight.pop(inflight_key, None)

            return (seq, reply, wire_in)

        # No coalescing (health check, no hash, unknown op)
        reply = self._dispatch_fnw1(msg, emit, prepared)
        return (seq, reply, wire_in)

    def _dispatch_fnw1(self, msg, emit=_NO_EMIT, prepared=None) -> bytes:
        """Dispatch a parsed FNW1 message to the appropriate handler."""
        op_name = {OP_REQ_REPEAT: "REQ_REPEAT", OP_REQ_FULL: "REQ_FULL",
                   OP_REQ_DIFF: "REQ_DIFF", OP_REQ_RAW: "REQ_RAW"}.get(msg.op, f"OP_{msg.op:#04x}")
        print(f"[DAEMON-DISPATCH] {op_name} hash={msg.req_hash.hex()[:8] if msg.req_hash else 'none'} peer={self.peer_ip}", flush=True)
        self.engine.asker_says(getattr(msg, "order", None))          # [THE_FRAME_SAYS_ITS_FIELD_ORDER_V1] for execute()
        if msg.op == OP_REQ_REPEAT:
            return self._handle_req_repeat(msg.req_hash, emit, prepared)
        elif msg.op == OP_REQ_FULL:
            return self._handle_req_full(msg.req_hash, msg.payload, emit, prepared)
        elif msg.op == OP_REQ_DIFF:
            return self._handle_req_diff(msg.req_hash, msg.payload, emit, prepared)
        elif msg.op == OP_REQ_RAW:
            return self._handle_req_raw(msg.req_hash, msg.payload)
        elif msg.op == OP_REQ_SAME_MISS:
            return self._handle_req_same_miss(msg.same_id, emit)
        else:
            return wrap_error(400, f"unknown FNW1 op: {msg.op}")

    def _handle_req_same_miss(self, same_id: bytes, emit=_NO_EMIT) -> bytes:
        """[SAME_MISS_FROM_CACHE_V1] The proxy does not hold the answer a RESP_SAME named. Answer it from the cache;
        run nothing. A semantic answer goes as RESP_DIFF against NO reference: this side's response reference for the
        instance is not moved: the proxy clears its own and decodes this, which is the move a SAME hit makes."""
        a = semcache_db.answer_get(same_id)
        if a is None:
            return wrap_error(410, "REQ_SAME_MISS: the answer RESP_SAME named is no longer held; the request was not run again")
        if a[0] == "raw":
            _, status, headers_bytes, body = a
            return wrap_resp_raw(same_id, status, headers_bytes, body)
        if a[0] != "sem":
            return wrap_resp_diff(same_id, a[1])

        def _finish():                               # on the session's writer: it sets the reference aside and puts it back
            # encoded against NO reference, and the daemon's own reference left exactly as it is: later replies of
            # this instance may already have been encoded against it (the proxy applies them after this, in turn)
            _, resp_opcode, inst, dyn_vals, type_map = a
            _cur = _get_response_reference(self.peer_ip, resp_opcode, inst)
            _clear_response_reference(self.peer_ip, resp_opcode, inst)
            try:
                wire_resp = _diff_encode_response(self.peer_ip, resp_opcode, inst, dyn_vals, type_map or {})
            finally:
                if _cur is None: _clear_response_reference(self.peer_ip, resp_opcode, inst)
                else: _set_response_reference(self.peer_ip, resp_opcode, inst, _cur)
            return wrap_resp_diff(same_id, wire_resp)
        return emit.defer(_finish)

    # [SAME_IS_BACK_V1] Restored dispatcher. The purge stub returned REQ_MISS
    # unconditionally -- "Nothing is kept, so the honest answer is always
    # REQ_MISS" -- which meant _reexecute_semantic and _reexecute_raw, restored
    # in the first pass, were DEAD CODE: nothing could reach them. Every
    # REQ_REPEAT the proxy sent was answered with a miss, and the proxy then
    # resent REQ_FULL, so a static endpoint could never see RESP_SAME.
    #
    # semcache_db holds hashes and a bounded body cache, not replayed answers:
    # this path RE-EXECUTES the request and compares the result.
    def _handle_req_repeat(self, req_hash: bytes, emit=_NO_EMIT, prepared=None) -> bytes:
        t0 = time.time()
        if _DEBUG:
            print(f"[DBG-DAEMON] _handle_req_repeat hash={req_hash.hex() if req_hash else 'None'} len={len(req_hash) if req_hash else 0} expected_len={REQ_HASH_LEN}", flush=True)

        if req_hash == HEALTH_CHECK_HASH:
            if _DEBUG:
                print(f"[DBG-DAEMON] health check shortcut", flush=True)
            return wrap_resp_same(HEALTH_CHECK_SAME_ID)

        if not req_hash or len(req_hash) != REQ_HASH_LEN:
            if _DEBUG:
                print(f"[DBG-DAEMON] !!! HASH LENGTH REJECT: got {len(req_hash) if req_hash else 0}, need {REQ_HASH_LEN}", flush=True)
            return wrap_req_miss(req_hash or b"\x00" * REQ_HASH_LEN)

        cached = semcache_db.lookup_for_repeat(req_hash)
        if _DEBUG:
            print(f"[DBG-DAEMON] lookup_for_repeat result: {'HIT' if cached else 'MISS'}", flush=True)
        if cached:
            req_blob, old_raw_hash, old_same_id, is_raw = cached
            # Cache opcode for priority routing on future REQ_REPEAT
            if req_blob and len(req_blob) >= 4 and not is_raw:
                # [NO_FALLBACK_V1] This was `except (struct.error, IndexError):
                # pass`, inherited from the pre-purge original. The opcode drives
                # PRIORITY ROUTING for later REQ_REPEATs, so failing to read it
                # silently mis-routes every repeat of this request with no
                # symptom. The guard above requires >= 4 bytes while the unpack
                # reads bytes 2..6, i.e. needs SIX -- so a 4 or 5 byte blob threw
                # every time and the pass hid it. Check the real length and say
                # so if it is still wrong.
                if len(req_blob) < 6:
                    print("[Daemon] req_blob for %s is %d bytes; need 6 to read "
                          "the opcode - priority routing unavailable for this "
                          "request" % (req_hash.hex()[:8], len(req_blob)),
                          flush=True)
                else:
                    _remember_opcode(req_hash,
                                     struct.unpack("<I", req_blob[2:6])[0])
            if _DEBUG:
                print(f"[DBG-DAEMON]   req_blob_len={len(req_blob) if req_blob else 0} old_raw_hash={old_raw_hash.hex()[:16] if old_raw_hash else 'None'}... old_same_id={old_same_id.hex() if old_same_id else 'None'} is_raw={is_raw}", flush=True)
        if not cached:
            if _DEBUG:
                print(f"[DBG-DAEMON] !!! CACHE MISS for {req_hash.hex()}", flush=True)
            reply = wrap_req_miss(req_hash)
            bump_daemon_cache(
                peer_ip=self.peer_ip,
                req_type="req_repeat",
                resp_type="req_miss",
                bytes_in=REQ_HASH_LEN,
                bytes_out=len(reply),
                exec_ms=(time.time() - t0) * 1000,
            )
            return reply

        req_blob, old_raw_hash, old_same_id, is_raw = cached

        if is_raw:
            return self._reexecute_raw(req_hash, req_blob, old_raw_hash, old_same_id, t0)
        else:
            return self._reexecute_semantic(req_hash, req_blob, old_raw_hash, old_same_id, t0, emit, prepared)

    # [NO_CACHES_V1] _reexecute_semantic / _reexecute_raw deleted. Both existed
    # only to serve REQ_REPEAT by comparing a fresh execution against a cached
    # response hash and answering RESP_SAME when they matched.

    # [SAME_IS_BACK_V1] The RAW-signal reply path, restored with its RESP_SAME
    # branch. This is where a [RAW_SIGNAL_V1] execution lands, and it hashes the
    # BODY -- which the raw path always did correctly -- so it needs no change to
    # the comparison, only its SAME branch back.
    def _build_raw_reply(
        self,
        raw_info,
        req_hash: bytes,
        sem_req: bytes,
        cached,
        t0: float,
        req_type: str,
        bytes_in: int,
    ) -> bytes:
        """[RAW_SIGNAL_V1] Engine signaled RESP_RAW (no extractable
        template fields).  Build wire reply, update cache via
        upsert_raw.  Honors SAME shortcut when caller provides a prior
        cached entry."""
        body          = raw_info["body"]
        status        = raw_info["status"]
        headers_bytes = raw_info["headers_bytes"]

        new_raw_hash = hashlib.sha256(body).digest()
        exec_ms = (time.time() - t0) * 1000

        if cached is not None:
            _, old_raw_hash, old_same_id, _ = cached
            if (old_raw_hash and new_raw_hash == old_raw_hash
                    and old_same_id and len(old_same_id) == 16
                    and semcache_db.answer_held(old_same_id)):   # [SAME_MISS_FROM_CACHE_V1]
                _debug(f"{req_type}->RESP_SAME(raw) for {req_hash.hex()}")
                reply = wrap_resp_same(old_same_id)
                bump_daemon_cache(
                    peer_ip=self.peer_ip,
                    req_type=req_type,
                    resp_type="resp_same",
                    bytes_in=bytes_in,
                    bytes_out=len(reply),
                    bytes_full_response=len(body),
                    exec_ms=exec_ms,
                )
                return reply

        new_same_id = compute_same_id(req_hash, new_raw_hash)
        if status < 400:
            # [SAME_CACHE_IS_MEMORY_ONLY_V1] LRU only; see the REQ_FULL writer.
            semcache_db._lru_put(req_hash, (sem_req, new_raw_hash, new_same_id, True))
            semcache_db.answer_put(new_same_id, ("raw", status, headers_bytes, body), len(body))   # [SAME_MISS_FROM_CACHE_V1]
        else:
            _debug(f"SKIP CACHE: status={status} for {req_hash.hex()}")

        _debug(f"{req_type}->RESP_RAW for {req_hash.hex()}")
        reply = wrap_resp_raw(new_same_id, status, headers_bytes, body)
        bump_daemon_cache(
            peer_ip=self.peer_ip,
            req_type=req_type,
            resp_type="resp_raw",
            bytes_in=bytes_in,
            bytes_out=len(reply),
            exec_ms=exec_ms,
        )
        return reply

    # ================================================================
    # REQ_FULL handler - BUG 2 FIX
    # ================================================================

    def _reexecute_semantic(
        self,
        req_hash: bytes,
        sem_req: bytes,
        old_raw_hash: bytes,
        old_same_id: bytes,
        t0: float,
        emit=_NO_EMIT,
        prepared=None,
    ) -> bytes:
        """Re-execute a semantic request and compare to cached response."""

        try:
            opcode = struct.unpack("<I", sem_req[2:6])[0] if len(sem_req) >= 6 else None
        except (struct.error, IndexError):
            opcode = None

        origin_ip, dest_host, normalized = extract_origin_dest_and_normalize_packet(
            packet=sem_req,
            peer_ip=self.peer_ip,
        )
        no = self._sealed_role_outside_the_frame(dest_host)
        if no is not None:
            return no

        try:
            sem_resp, status, raw_info, resp_opcode, dyn_vals, type_map, inst = self.engine.execute(
                normalized_packet=normalized,
                peer_ip=self.peer_ip,
                origin_ip=origin_ip,
                dest_host=dest_host,
                remote=_remote_of(sem_req),
                prepared=prepared,
            )
        except Exception as e:
            debug(f"[Daemon EXEC ERROR] {e!r}")
            return wrap_error(500, f"exec error: {e!r}")

        # [RAW_SIGNAL_V1] Engine signaled RESP_RAW fallback.
        if isinstance(raw_info, dict) and raw_info.get("raw"):
            cached = (None, old_raw_hash, old_same_id, False)
            return self._build_raw_reply(
                raw_info, req_hash, sem_req, cached, t0,
                req_type="req_repeat", bytes_in=REQ_HASH_LEN,
            )

        # Engine-level errors (no templates, decode failures, etc.) produce
        # a legacy sem_resp that can't be diff-decoded.  Return OP_ERROR so
        # the proxy can parse and act on it (e.g. template mismatch -> raw fallback).
        if status >= 400 and dyn_vals is None:
            # [ENGINE_ERROR_PRESERVE_REASON_V1] Forward the engine's ACTUAL reason
            # (e.g. "no templates for opcode=...") instead of a generic string, so the
            # proxy's template-miss detector fires a RAW re-bootstrap rather than
            # dead-ending a recoverable opcode into a permanent 503.
            _er = self.engine.codec.decode_error_reply(sem_resp)
            return wrap_error(status, _er[1] if _er else f"engine error status={status}")

        # [SAME_COMPARES_THE_BODY_V1] was sha256(sem_resp) -- the ENCODED
        # reply, which is diff-encoded against the reply reference and so
        # changes when the reference changes even though the response has
        # not. That is the miss. Hash the response itself.
        new_raw_hash = response_body_hash(dyn_vals, status)
        exec_ms = (time.time() - t0) * 1000

        if new_raw_hash == old_raw_hash and semcache_db.answer_held(old_same_id):   # [SAME_MISS_FROM_CACHE_V1]
            # Response unchanged - RESP_SAME
            def _finish():                               # [REFERENCES_MOVE_IN_WIRE_ORDER_V1] on the session's writer
                if dyn_vals is not None and resp_opcode is not None:
                    new_ref = {k: v for k, v in dyn_vals}
                    _set_response_reference(self.peer_ip, resp_opcode, inst, new_ref)

                _debug(f"REQ_REPEAT->RESP_SAME for {req_hash.hex()}")
                reply = wrap_resp_same(old_same_id)
                bump_daemon_cache(
                    peer_ip=self.peer_ip,
                    req_type="req_repeat",
                    resp_type="resp_same",
                    bytes_in=REQ_HASH_LEN,
                    bytes_out=len(reply),
                    bytes_full_response=len(sem_resp),
                    exec_ms=exec_ms,
                )
                return reply
            return emit.defer(_finish)
        else:
            # Response changed - RESP_DIFF
            new_same_id = compute_same_id(req_hash, new_raw_hash)

            def _finish():                               # [REFERENCES_MOVE_IN_WIRE_ORDER_V1] on the session's writer

                if dyn_vals is not None and resp_opcode is not None:
                    wire_resp = _diff_encode_response(
                        self.peer_ip, resp_opcode, inst, dyn_vals, type_map or {}
                    )
                else:
                    wire_resp = sem_resp

                # CACHE POISON GUARD: never cache error responses
                if status < 400:
                    # [SAME_CACHE_IS_MEMORY_ONLY_V1] LRU only; see the REQ_FULL writer.
                    semcache_db._lru_put(req_hash, (sem_req, new_raw_hash, new_same_id, False))
                    semcache_db.answer_put(new_same_id, ("sem", resp_opcode, inst, dyn_vals, type_map) if (dyn_vals is not None and resp_opcode is not None) else ("blob", sem_resp), len(sem_resp))   # [SAME_MISS_FROM_CACHE_V1]
                else:
                    _debug(f"SKIP CACHE: status={status} for {req_hash.hex()}")
                _debug(f"REQ_REPEAT->RESP_DIFF for {req_hash.hex()}")
                reply = wrap_resp_diff(new_same_id, wire_resp)
                bump_daemon_cache(
                    peer_ip=self.peer_ip,
                    req_type="req_repeat",
                    resp_type="resp_diff",
                    bytes_in=REQ_HASH_LEN,
                    bytes_out=len(reply),
                    exec_ms=exec_ms,
                    opcode=opcode,
                )
                return reply
            return emit.defer(_finish)

    def _reexecute_raw(
        self,
        req_hash: bytes,
        http_req: bytes,
        old_raw_hash: bytes,
        old_same_id: bytes,
        t0: float
    ) -> bytes:
        """Re-execute a raw HTTP request and compare to cached response."""

        try:
            req_data = json.loads(http_req.decode("utf-8"))
            method = req_data.get("method", "GET")
            path = req_data.get("path", "/")
            headers = req_data.get("headers", {})
            body = req_data.get("body", "")
            host = req_data.get("host", "127.0.0.1")
            port = req_data.get("port", 8080)
            remote_ip = req_data.get("remote_ip") or None      # [THE_FRAME_SAYS_THE_REMOTE_V1]
            if remote_ip:
                port = int(req_data["remote_port"])
        except Exception as e:
            _debug(f"failed to parse cached REQ_RAW: {e!r}")
            return wrap_req_miss(req_hash)
        # [A_REFUSAL_STATES_THE_NUMBER_V1] the refusal itself is the answer, with the Role's number. Until 28 Nov 2026
        # this path raised inside the try above and answered REQ_MISS: the sender tried again, ran out of tries, was
        # told nothing, and an end that held no setting for the Role never learned it was sealed (the Roles exercise,
        # machines told auto: New-York-1's two ends 60 s behind, "REQ_MISS from daemon; exhausted retries").
        no = self._sealed_role_outside_the_frame(host)                   # [A_SEALED_ROLE_IS_NOT_TAKEN_UNSEALED_V1]
        if no is not None:
            return no

        http = self._http_client
        try:
            status, resp_headers, resp_body_bytes, resp_text = http.request(
                peer_ip=self.peer_ip,
                upstream_port=port,
                method=method,
                path=path,
                body_text=body,
                headers=headers,
                host_header=host,
                dest_ip=remote_ip,
            )
        except Exception as e:
            _debug(f"raw HTTP re-exec failed: {e!r}")
            status = 502
            resp_body_bytes = f"upstream error: {e!r}".encode("utf-8")
            resp_headers = {"Content-Type": "text/plain"}

        new_raw_hash = hashlib.sha256(resp_body_bytes).digest()
        exec_ms = (time.time() - t0) * 1000
        headers_bytes = _serialize_headers(resp_headers if isinstance(resp_headers, dict) else {})

        if new_raw_hash == old_raw_hash and semcache_db.answer_held(old_same_id):   # [SAME_MISS_FROM_CACHE_V1]
            _debug(f"REQ_REPEAT(raw)->RESP_SAME for {req_hash.hex()}")
            reply = wrap_resp_same(old_same_id)
            bump_daemon_cache(
                peer_ip=self.peer_ip,
                req_type="req_repeat",
                resp_type="resp_same",
                bytes_in=REQ_HASH_LEN,
                bytes_out=len(reply),
                bytes_full_response=len(resp_body_bytes),
                exec_ms=exec_ms,
            )
            return reply
        else:
            new_same_id = compute_same_id(req_hash, new_raw_hash)
            # [SAME_IS_BACK_V1] CACHE POISON GUARD, which the original lacked
            # here. The semantic path has guarded status >= 400 all along -- this
            # raw path did not, and it stores the BODY, so a transient 502 from
            # upstream became the thing later requests were declared "the same"
            # as. Same rule, both paths.
            if status >= 400:
                _debug(f"SKIP CACHE(raw): status={status} for {req_hash.hex()}")
            else:
                # [SAME_CACHE_IS_MEMORY_ONLY_V1] LRU only; see the REQ_FULL writer.
                semcache_db._lru_put(req_hash, (http_req, new_raw_hash, new_same_id, True))
                semcache_db.answer_put(new_same_id, ("raw", status, headers_bytes, resp_body_bytes), len(resp_body_bytes))   # [SAME_MISS_FROM_CACHE_V1]
            _debug(f"REQ_REPEAT(raw)->RESP_DIFF for {req_hash.hex()}")
            reply = wrap_resp_raw(new_same_id, status, headers_bytes, resp_body_bytes)
            bump_daemon_cache(
                peer_ip=self.peer_ip,
                req_type="req_repeat",
                resp_type="resp_raw",
                bytes_in=REQ_HASH_LEN,
                bytes_out=len(reply),
                exec_ms=exec_ms,
            )
            return reply

    def _handle_req_full(self, req_hash: bytes, sem_req: bytes, emit=_NO_EMIT, prepared=None) -> bytes:
        """
        Handle REQ_FULL: execute request and return RESP_DIFF.
        """
        t0 = time.time()
        opcode = None
        if _DEBUG:
            print(f"[DBG-DAEMON] _handle_req_full hash={req_hash.hex() if req_hash else 'None'} len={len(req_hash) if req_hash else 0} expected={REQ_HASH_LEN} sem_req_len={len(sem_req) if sem_req else 0}", flush=True)

        if not req_hash or len(req_hash) != REQ_HASH_LEN:
            if _DEBUG:
                print(f"[DBG-DAEMON] !!! HASH LENGTH REJECT in REQ_FULL: got {len(req_hash) if req_hash else 0}, need {REQ_HASH_LEN}", flush=True)
            return wrap_error(400, f"invalid req_hash length: {len(req_hash) if req_hash else 0}")

        if not sem_req or len(sem_req) < SEM_HDR_V1_LEN:
            _debug("invalid sem_req in REQ_FULL")
            return wrap_req_miss(req_hash)

        try:
            opcode = struct.unpack("<I", sem_req[2:6])[0] if len(sem_req) >= 6 else None
        except (struct.error, IndexError):
            opcode = None

        # FIX 15: REQ_FULL means proxy is starting fresh - clear our response
        # reference so _diff_encode_response sends ALL fields, not a partial diff.
        # [INSTANCE_REFERENCES_V1] That reference is the instance's; the instance is known once the engine has read
        # the location from the frame, so the clear happens right after execute(), before anything is encoded.
        origin_ip, dest_host, normalized = extract_origin_dest_and_normalize_packet(
            packet=sem_req,
            peer_ip=self.peer_ip,
        )
        no = self._sealed_role_outside_the_frame(dest_host)
        if no is not None:
            return no

        try:
            sem_resp, status, raw_info, resp_opcode, dyn_vals, type_map, inst = self.engine.execute(
                normalized_packet=normalized,
                peer_ip=self.peer_ip,
                origin_ip=origin_ip,
                dest_host=dest_host,
                remote=_remote_of(sem_req),
                prepared=prepared,
            )
        except Exception as e:
            debug(f"[Daemon EXEC ERROR] {e!r}")
            return wrap_error(500, f"exec error: {e!r}")
        if opcode is not None and inst is not None:
            _clear_response_reference(self.peer_ip, opcode, inst)
        # [REF_INCOMPLETE_IS_A_REQ_MISS_V1] The engine found the merged request
        # reference missing a declared url_query_key. That is exactly the
        # condition REQ_MISS names -- "I cannot serve this, clear your reference
        # and resend FULL" -- and the proxy has handled REQ_MISS, with a retry
        # budget, since long before this check existed.
        #
        # The engine used to answer it with encode_error_reply(409). The proxy
        # keys its retry on OP_REQ_MISS and has no 409 branch, so the status was
        # relayed to the HTTP caller, urllib raised HTTPError, and the Windows
        # Communicator died in App.__init__ on its first tuple read. It repeated
        # because the daemon cleared ITS reference while the proxy kept its own.
        if isinstance(raw_info, dict) and raw_info.get("req_miss"):
            print(f"[REF_INCOMPLETE_IS_A_REQ_MISS_V1] peer={self.peer_ip} "
                  f"opcode={raw_info.get('opcode')} "
                  f"missing={raw_info.get('missing')} "
                  f"declared={raw_info.get('declared')} - reference cleared, "
                  f"answering REQ_MISS so the proxy resends FULL", flush=True)
            return wrap_req_miss(req_hash or b"\x00" * REQ_HASH_LEN)

        # [RAW_SIGNAL_V1] Engine signaled RESP_RAW fallback.  REQ_FULL means
        # proxy starts fresh - no prior cache to honor SAME against.
        if isinstance(raw_info, dict) and raw_info.get("raw"):
            return self._build_raw_reply(
                raw_info, req_hash, sem_req, None, t0,
                req_type="req_full", bytes_in=len(sem_req),
            )

        # Engine-level errors: return OP_ERROR so proxy can parse it
        if status >= 400 and dyn_vals is None:
            # [ENGINE_ERROR_PRESERVE_REASON_V1] Forward the engine's ACTUAL reason
            # (e.g. "no templates for opcode=...") instead of a generic string, so the
            # proxy's template-miss detector fires a RAW re-bootstrap rather than
            # dead-ending a recoverable opcode into a permanent 503.
            _er = self.engine.codec.decode_error_reply(sem_resp)
            return wrap_error(status, _er[1] if _er else f"engine error status={status}")

        # [SAME_COMPARES_THE_BODY_V1] NOT the full-encoded response, whatever
        # the old comment said. This is the WRITER: REQ_FULL stores the entry a
        # later REQ_REPEAT compares against. If the two ends of that comparison
        # hash different things, SAME can never match -- and hashing the encoded
        # reply here means the stored value depends on the reference state at
        # write time, so it will not equal the value computed at compare time
        # even for a byte-identical response.
        new_raw_hash = response_body_hash(dyn_vals, status)
        if _DEBUG:
            print(f"[DBG-DAEMON] REQ_FULL executed: status={status} sem_resp_len={len(sem_resp)} new_raw_hash={new_raw_hash.hex()[:16]}...", flush=True)

        # ------------------------------------------------------------------
        # BUG 2 NOTE: The RESP_SAME shortcut for unchanged responses lives
        # ONLY in _handle_req_repeat.  REQ_FULL means the proxy needs the
        # actual payload (cold start, cache eviction, SAME miss recovery).
        # Always respond with RESP_DIFF here so the proxy can populate its
        # cache.  Cost: one extra RESP_DIFF on the rare REQ_FULL-after-miss.
        # ------------------------------------------------------------------

        # Response is new or changed - RESP_DIFF path
        sid = compute_same_id(req_hash, new_raw_hash)

        def _finish():                               # [REFERENCES_MOVE_IN_WIRE_ORDER_V1] on the session's writer

            if dyn_vals is not None and resp_opcode is not None:
                wire_resp = _diff_encode_response(
                    self.peer_ip, resp_opcode, inst, dyn_vals, type_map or {}
                )
            else:
                wire_resp = sem_resp

            # [SAME_IS_BACK_V1] Store the entry a later REQ_DIFF/REQ_REPEAT compares
            # against. Without this writer the SAME check above can never hit -- the
            # lookup returns nothing, forever.
            #
            # CACHE POISON GUARD: never store an error response, or a transient 500
            # becomes the thing every later request is declared "the same" as.
            if status < 400:
                # [SAME_CACHE_IS_MEMORY_ONLY_V1] (req_blob, raw_hash, same_id,
                # is_raw) -- the exact tuple lookup_for_repeat returns.
                semcache_db._lru_put(req_hash, (sem_req, new_raw_hash, sid, False))
                semcache_db.answer_put(sid, ("sem", resp_opcode, inst, dyn_vals, type_map) if (dyn_vals is not None and resp_opcode is not None) else ("blob", sem_resp), len(sem_resp))   # [SAME_MISS_FROM_CACHE_V1]
            else:
                _debug(f"SKIP CACHE: status={status} for {req_hash.hex()}")

            exec_ms = (time.time() - t0) * 1000

            _debug(f"REQ_FULL->RESP_DIFF for {req_hash.hex()}")
            reply = wrap_resp_diff(sid, wire_resp)
            _resp_type = "resp_diff"
            bump_daemon_cache(
                peer_ip=self.peer_ip,
                req_type="req_full",
                resp_type=_resp_type,
                bytes_in=len(sem_req),
                bytes_out=len(reply),
                exec_ms=exec_ms,
                opcode=opcode,
            )
            return reply
        return emit.defer(_finish)

    # ================================================================
    # REQ_DIFF handler - diff-encoded request (changed fields only)
    # ================================================================

    def _handle_req_diff(self, req_hash: bytes, diff_payload: bytes, emit=_NO_EMIT, prepared=None) -> bytes:
        """
        Handle REQ_DIFF: execute diff-encoded request, return RESP_SAME or RESP_DIFF.

        The proxy sent only the changed fields.  The execution engine merges
        them with its stored reference (per peer_ip, opcode) to reconstruct
        the full request.  If no reference exists (daemon restart, first
        contact), respond REQ_MISS so the proxy retries as REQ_FULL.
        """
        t0 = time.time()
        opcode = None

        if not req_hash or len(req_hash) != REQ_HASH_LEN:
            _debug(f"invalid req_hash in REQ_DIFF: got {len(req_hash) if req_hash else 0} bytes")
            return wrap_req_miss(req_hash or b"\x00" * REQ_HASH_LEN)

        if not diff_payload or len(diff_payload) < SEM_HDR_V1_LEN:
            _debug("invalid diff_payload in REQ_DIFF")
            return wrap_req_miss(req_hash)

        try:
            opcode = struct.unpack("<I", diff_payload[2:6])[0] if len(diff_payload) >= 6 else None
        except (struct.error, IndexError):
            opcode = None

        # Guard: execution engine must have a reference to merge the diff.
        # Without it, the diff payload is not self-contained.
        # [INSTANCE_REFERENCES_V1] Whether this side holds the reference is a question about the INSTANCE, which is in
        # the frame: execute(require_reference=True) answers it and signals REQ_MISS. Only an unreadable opcode is
        # decided here.
        if opcode is not None and prepared is None:
            _o, _d, _n = extract_origin_dest_and_normalize_packet(packet=diff_payload, peer_ip=self.peer_ip)
            prepared = self.engine.begin(normalized_packet=_n, peer_ip=self.peer_ip, require_reference=True)
        if opcode is None:
            _debug(f"REQ_DIFF->REQ_MISS for {req_hash.hex()} (no opcode)")
            reply = wrap_req_miss(req_hash)
            bump_daemon_cache(
                peer_ip=self.peer_ip,
                req_type="req_diff",
                resp_type="req_miss",
                bytes_in=len(diff_payload),
                bytes_out=len(reply),
                exec_ms=(time.time() - t0) * 1000,
            )
            return reply

        origin_ip, dest_host, normalized = extract_origin_dest_and_normalize_packet(
            packet=diff_payload,
            peer_ip=self.peer_ip,
        )
        no = self._sealed_role_outside_the_frame(dest_host)
        if no is not None:
            return no

        try:
            sem_resp, status, raw_info, resp_opcode, dyn_vals, type_map, inst = self.engine.execute(
                normalized_packet=normalized,
                peer_ip=self.peer_ip,
                origin_ip=origin_ip,
                dest_host=dest_host,
                remote=_remote_of(diff_payload),
                require_reference=True,     # [INSTANCE_REFERENCES_V1] a difference needs its instance's reference
                prepared=prepared,
            )
        except Exception as e:
            debug(f"[Daemon EXEC ERROR] REQ_DIFF {e!r}")
            return wrap_error(500, f"exec error: {e!r}")

        # [REF_INCOMPLETE_IS_A_REQ_MISS_V1] The engine found the merged request
        # reference missing a declared url_query_key. That is exactly the
        # condition REQ_MISS names -- "I cannot serve this, clear your reference
        # and resend FULL" -- and the proxy has handled REQ_MISS, with a retry
        # budget, since long before this check existed.
        #
        # The engine used to answer it with encode_error_reply(409). The proxy
        # keys its retry on OP_REQ_MISS and has no 409 branch, so the status was
        # relayed to the HTTP caller, urllib raised HTTPError, and the Windows
        # Communicator died in App.__init__ on its first tuple read. It repeated
        # because the daemon cleared ITS reference while the proxy kept its own.
        if isinstance(raw_info, dict) and raw_info.get("req_miss"):
            print(f"[REF_INCOMPLETE_IS_A_REQ_MISS_V1] peer={self.peer_ip} "
                  f"opcode={raw_info.get('opcode')} "
                  f"missing={raw_info.get('missing')} "
                  f"declared={raw_info.get('declared')} - reference cleared, "
                  f"answering REQ_MISS so the proxy resends FULL", flush=True)
            return wrap_req_miss(req_hash or b"\x00" * REQ_HASH_LEN)

        # [RAW_SIGNAL_V1] Engine signaled RESP_RAW fallback.
        if isinstance(raw_info, dict) and raw_info.get("raw"):
            return self._build_raw_reply(
                raw_info, req_hash, diff_payload, None, t0,
                req_type="req_diff", bytes_in=len(diff_payload),
            )

        # Engine-level errors: return OP_ERROR so proxy can parse it
        if status >= 400 and dyn_vals is None:
            # [ENGINE_ERROR_PRESERVE_REASON_V1] Forward the engine's ACTUAL reason
            # (e.g. "no templates for opcode=...") instead of a generic string, so the
            # proxy's template-miss detector fires a RAW re-bootstrap rather than
            # dead-ending a recoverable opcode into a permanent 503.
            _er = self.engine.codec.decode_error_reply(sem_resp)
            return wrap_error(status, _er[1] if _er else f"engine error status={status}")

        # [SAME_COMPARES_THE_BODY_V1] same writer, same rule.
        new_raw_hash = response_body_hash(dyn_vals, status)

        # [SAME_IS_BACK_V1] REQ_DIFF is the HOT PATH -- this is where a repeated
        # request actually lands once templates are warm. The first restoration
        # pass only brought back _reexecute_semantic/_reexecute_raw, which serve
        # REQ_REPEAT, and REQ_REPEAT only fires on the BOOTSTRAP path. So a live
        # run showed 8210 REQ_FULL, 4130 REQ_DIFF, 0 REQ_REPEAT and 0 RESP_SAME:
        # the branch had been restored somewhere the traffic never goes.
        cached = semcache_db.lookup_for_repeat(req_hash)
        # [SAME_SAYS_WHY_NOT_V1] One line naming why SAME did not fire.
        #
        # 5458 REQ_DIFF, 0 RESP_SAME, with req_hash cfb6c1d5 repeating 2165
        # times -- so the lookup had something to find. "No lookup entry" and
        # "entry found, hashes differ" need opposite fixes and were
        # indistinguishable from the outside. Rate-limited to the first
        # occurrence per req_hash so it names the case without flooding.
        # Keyed on (req_hash, REASON). Keying on req_hash alone meant the first
        # request logged "NO entry / WROTE" and thereby suppressed the
        # "hash differs" line on every request after it -- the one that says
        # what is actually wrong. The diagnostic hid its own finding.
        if not hasattr(self, "_same_why_seen"):
            self._same_why_seen = set()

        def _why(reason, msg):
            k = (req_hash, reason)
            if k not in self._same_why_seen:
                self._same_why_seen.add(k)
                print("[SAME-WHY] %s: %s" % (req_hash.hex()[:8], msg), flush=True)

        if cached:
            _, old_raw_hash, old_same_id, _ = cached
            if not (old_raw_hash and new_raw_hash == old_raw_hash):
                # Show the VALUES, not just the digests. If a single field is
                # varying between two supposedly identical responses, the digest
                # says only that something did.
                _why("hashdiff",
                     "entry FOUND but hash DIFFERS old=%s new=%s status=%s\n"
                     "             fields=%r"
                     % (old_raw_hash.hex()[:16] if old_raw_hash else None,
                        new_raw_hash.hex()[:16], status,
                        [(k, (v[:40] if isinstance(v, str) else v))
                         for k, v in (dyn_vals or [])][:10]))
            elif not (old_same_id and len(old_same_id) == 16):
                _why("sameid", "hash MATCHES but same_id is %r" % (old_same_id,))
            else:
                _why("ok", "hash MATCHES -> RESP_SAME")
        else:
            _why("noentry", "NO semcache entry for this req_hash")
        if cached:
            _, old_raw_hash, old_same_id, _ = cached
            if (old_raw_hash and new_raw_hash == old_raw_hash
                    and old_same_id and len(old_same_id) == 16
                    and semcache_db.answer_held(old_same_id)):   # [SAME_MISS_FROM_CACHE_V1]
                def _finish():                               # [REFERENCES_MOVE_IN_WIRE_ORDER_V1] on the session's writer
                    if dyn_vals is not None and resp_opcode is not None:
                        new_ref = {k: v for k, v in dyn_vals}
                        _set_response_reference(self.peer_ip, resp_opcode, inst, new_ref)
                    exec_ms = (time.time() - t0) * 1000
                    _debug(f"REQ_DIFF->RESP_SAME for {req_hash.hex()}")
                    reply = wrap_resp_same(old_same_id)
                    bump_daemon_cache(
                        peer_ip=self.peer_ip,
                        req_type="req_diff",
                        resp_type="resp_same",
                        bytes_in=len(diff_payload),
                        bytes_out=len(reply),
                        bytes_full_response=len(sem_resp),
                        exec_ms=exec_ms,
                        opcode=opcode,
                    )
                    return reply
                return emit.defer(_finish)

        # Response is new or changed - RESP_DIFF path
        sid = compute_same_id(req_hash, new_raw_hash)

        def _finish():                               # [REFERENCES_MOVE_IN_WIRE_ORDER_V1] on the session's writer

            if dyn_vals is not None and resp_opcode is not None:
                wire_resp = _diff_encode_response(
                    self.peer_ip, resp_opcode, inst, dyn_vals, type_map or {}
                )
            else:
                wire_resp = sem_resp

            # [NO_CACHES_V1] the response is not stored.

            # [SAME_IS_BACK_V1] REQ_DIFF writer. Same guard as REQ_FULL.
            # [SAME_CACHE_IS_MEMORY_ONLY_V1] LRU only -- no MySQL on the response
            # path. semcache_db.upsert() writes MySQL and does NOT populate the
            # daemon's own LRU, so it cost a disk round-trip HERE and the next
            # lookup_for_repeat still had to fault the row back in. Worst of both.
            # lookup_for_repeat's fast path is _lru_get, which is what actually
            # serves REQ_REPEAT.
            if status < 400:
                if not hasattr(self, "_same_wrote"):
                    self._same_wrote = set()
                if req_hash not in self._same_wrote:
                    self._same_wrote.add(req_hash)
                    print("[SAME-WHY] %s: WROTE semcache entry raw_hash=%s "
                          "fields=%r"
                          % (req_hash.hex()[:8], new_raw_hash.hex()[:16],
                             [(k, (v[:40] if isinstance(v, str) else v))
                              for k, v in (dyn_vals or [])][:10]), flush=True)
                # diff_payload is NOT self-contained: decoding it needs the request
                # reference in exactly the state it was at this moment. A future
                # REQ_REPEAT re-executes by handing this blob to engine.execute(),
                # which merges against the CURRENT reference -- and that will have
                # advanced. Re-encode the fully-merged values as a FLAG_DIFF=0 full
                # packet so it decodes correctly at any time.
                #
                # I stored diff_payload directly here; the original did not, and its
                # comment says why. A REQ_REPEAT against that entry would have
                # reconstructed the WRONG request and returned a confidently wrong
                # answer -- worse than a miss.
                trailer = diff_payload[len(normalized):]
                _req_blob = (_make_full_req_blob(self.engine, opcode, prepared, trailer) or diff_payload)
                # [SAME_CACHE_IS_MEMORY_ONLY_V1] (req_blob, raw_hash, same_id,
                # is_raw) -- the exact tuple lookup_for_repeat returns.
                semcache_db._lru_put(req_hash, (_req_blob, new_raw_hash, sid, False))
                semcache_db.answer_put(sid, ("sem", resp_opcode, inst, dyn_vals, type_map) if (dyn_vals is not None and resp_opcode is not None) else ("blob", sem_resp), len(sem_resp))   # [SAME_MISS_FROM_CACHE_V1]
            else:
                _debug(f"SKIP CACHE: status={status} for {req_hash.hex()}")

            exec_ms = (time.time() - t0) * 1000
            _debug(f"REQ_DIFF->RESP_DIFF for {req_hash.hex()}")
            reply = wrap_resp_diff(sid, wire_resp)
            bump_daemon_cache(
                peer_ip=self.peer_ip,
                req_type="req_diff",
                resp_type="resp_diff",
                bytes_in=len(diff_payload),
                bytes_out=len(reply),
                exec_ms=exec_ms,
                opcode=opcode,
            )
            return reply
        return emit.defer(_finish)

    # ================================================================
    # REQ_RAW handler
    # ================================================================

    def _handle_req_raw(self, req_hash: bytes, http_req: bytes) -> bytes:
        """Handle REQ_RAW: execute raw HTTP request and return RESP_RAW."""
        t0 = time.time()

        if not req_hash or len(req_hash) != REQ_HASH_LEN:
            _debug(f"invalid req_hash in REQ_RAW: got {len(req_hash) if req_hash else 0} bytes")
            return wrap_req_miss(req_hash or b"\x00" * REQ_HASH_LEN)

        if not http_req:
            _debug("empty http_req in REQ_RAW")
            return wrap_req_miss(req_hash)

        try:
            req_data = json.loads(http_req.decode("utf-8"))
            method = req_data.get("method", "GET")
            path = req_data.get("path", "/")
            headers = req_data.get("headers", {})
            body = req_data.get("body", "")
            host = req_data.get("host", "127.0.0.1")
            port = req_data.get("port", 8080)
            remote_ip = req_data.get("remote_ip") or None      # [THE_FRAME_SAYS_THE_REMOTE_V1]
            if remote_ip:
                port = int(req_data["remote_port"])
        except Exception as e:
            _debug(f"failed to parse REQ_RAW: {e!r}")
            return wrap_req_miss(req_hash)
        # [A_REFUSAL_STATES_THE_NUMBER_V1] the refusal itself is the answer, with the Role's number. Until 28 Nov 2026
        # this path raised inside the try above and answered REQ_MISS: the sender tried again, ran out of tries, was
        # told nothing, and an end that held no setting for the Role never learned it was sealed (the Roles exercise,
        # machines told auto: New-York-1's two ends 60 s behind, "REQ_MISS from daemon; exhausted retries").
        no = self._sealed_role_outside_the_frame(host)                   # [A_SEALED_ROLE_IS_NOT_TAKEN_UNSEALED_V1]
        if no is not None:
            return no

        http = self._http_client
        try:
            status, resp_headers, resp_body_bytes, resp_text = http.request(
                peer_ip=self.peer_ip,
                upstream_port=port,
                method=method,
                path=path,
                body_text=body,
                headers=headers,
                host_header=host,
                dest_ip=remote_ip,
            )
        except Exception as e:
            _debug(f"raw HTTP failed: {e!r}")
            status = 502
            resp_body_bytes = f"upstream error: {e!r}".encode("utf-8")
            resp_headers = {"Content-Type": "text/plain"}

        # [BOTH_ENDS_LEARN_A_REMOTES_TEMPLATE_V1] (John Fawcett, 12 Dec 2026: "what I should see is a port 80 FrogNet machine
        # that learns the shape of everything going through its hosts and templates it"; "It gets semantically
        # compressed as it passes through the FrogNet and is fully expanded on the subnet.") The near node's proxy
        # learns a template from this exchange. So does this node, from the same request and the same answer, with
        # the same code: the next request of this shape arrives as the template's values, and this node can open it.
        # Until this, only the near node had the template (simulation/brownfield_insertion_tier.py, 12 Dec 2026: each
        # templated request for a host was answered "no templates for opcode" and sent again whole).
        if remote_ip and status == 200:
            try:
                from proxy.templates import canonical_semantic_key, learn_templates_from_real, get_template_store
                _body_bytes = (body or "").encode("utf-8", "replace")
                learn_templates_from_real(method=method, semantic_path=canonical_semantic_key(method, path, _body_bytes), req_headers=headers,
                                          req_body=_body_bytes, upstream={"status": status, "body": resp_body_bytes, "headers": resp_headers},
                                          store=get_template_store(), raw_path=path)
            except Exception as e:
                print(f"[BOTH_ENDS_LEARN_A_REMOTES_TEMPLATE_V1] the template of {method} {path} for {remote_ip}:{port} was not learned here: {e!r}", flush=True)

        new_raw_hash = hashlib.sha256(resp_body_bytes).digest()
        sid = compute_same_id(req_hash, new_raw_hash)
        headers_bytes = _serialize_headers(resp_headers if isinstance(resp_headers, dict) else {})

        # [NO_CACHES_V1] the body is not stored.

        exec_ms = (time.time() - t0) * 1000

        _debug(f"REQ_RAW: {len(resp_body_bytes)}B for {req_hash.hex()}")
        reply = wrap_resp_raw(sid, status, headers_bytes, resp_body_bytes)
        bump_daemon_cache(
            peer_ip=self.peer_ip,
            req_type="req_raw",
            resp_type="resp_raw",
            bytes_in=len(http_req),
            bytes_out=len(reply),
            exec_ms=exec_ms,
        )
        return reply

# ---- DEPLOYMENT MARKER ----
# v2026-04-06: priority executor -- fast unlimited, db throttled to hardware
# (a fixed "BUILD=2026-03-24-v1" stamp was printed here; the service start line names the base build [BASE_BUILD_V1])


class TcpDaemonEnd(TransportDriver):
    """[WE_OWN_THE_WIRE_V1] The TCP driver's daemon end, as the six calls of core/transport_driver.py. Its permanent
    connection is a pair of TCP connections the proxy opens: one the proxy sends requests on (given here when this
    object is made), one the daemon sends replies on (the RETURN connection, delivered by the listener when it
    arrives). Its packing: a request is the frame as it is, numbered by its place in arrival order; a reply is the
    4-byte number of the request it answers and then the frame. A 4-byte length goes in front of every unit on the
    socket (_send_frame / _recv_frame). This is the code that was inside SemanticSession, unchanged in what it
    puts on the wire."""

    name = "tcp"

    def __init__(self, recv_sock: socket.socket, peer_ip: str, return_ip=None):
        self.peer_ip = peer_ip
        self._recv_sock = recv_sock
        self._send_sock: Optional[socket.socket] = None
        self._return_ip = return_ip
        self._send_sock_event = threading.Event()
        self._n = 0                                      # requests are numbered by arrival
        # [A_CONNECTION_IS_FOR_A_MEMORY_V1] the memory this session is for: the proxy's HELLO says it after an "@"
        # (ip#set@memory). [THE_TCP_DRIVER_SEALS_V1] request number -> (key name, algorithm) it arrived under.
        self.ram = (return_ip or "").split("@", 1)[1].lower() if "@" in (return_ip or "") else ""
        if self.ram:
            print(f"[DAEMON-SESSION] [A_CONNECTION_IS_FOR_A_MEMORY_V1] the TCP session from {peer_ip} is for {self.ram}", flush=True)
        # [LINK_POTENTIAL_PING_V1 2026-05-25] The server reads one
        # extra frame past the ping phase (the first non-ping frame
        # = first session frame) before the session exists.
        # That frame is handed in via preread() so receive() gives it
        # before pulling more frames from the socket.
        self._preread_frame: Optional[bytes] = None
        self.on_frame_unit = None       # [THE_FRAME_RIDES_THE_WIRE_SOCKET_V1] the session's: where a tagged packet goes

        # [NO_FALLBACK_V1] Same class as the keepalive block in
        # daemon/engine/server.py. A refused TCP_NODELAY means every reply on
        # this session is subject to Nagle - measurable latency on small FNWP
        # frames, attributed to the link rather than to a socket option nobody
        # knows was refused.
        try:
            self._recv_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError as e:
            print(f"[DAEMON-SESSION] TCP_NODELAY refused on recv sock for "
                  f"{self.peer_ip}: {type(e).__name__} errno={e.errno} "
                  f"({e.strerror}) - small frames on this session will be "
                  f"delayed by Nagle", flush=True)

    def preread(self, frame: bytes) -> None:
        self._preread_frame = frame

    def deliver_send_sock(self, sock) -> None:
        """The listener's call when the proxy opens the RETURN connection: the other half of this permanent connection.

        The proxy opens a second TCP connection to daemon:9009 with
        HELLO body 'RETURN:<ip>'.  The server routes it here.  This
        eliminates the need for the daemon to connect BACK to the proxy,
        which fails under WiFi client isolation.
        """
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError as e:
            print(f"[DAEMON-SESSION] TCP_NODELAY refused on RETURN send sock "
                  f"for {self._return_ip}: {type(e).__name__} errno={e.errno} "
                  f"({e.strerror}) - every reply on this return channel will "
                  f"be delayed by Nagle", flush=True)
        self._send_sock = sock
        # Send our HELLO so the proxy knows the return channel is live
        hello = wrap_hello(_get_local_gw())
        _send_frame(sock, hello)
        self._send_sock_event.set()
        print(f"[DAEMON-SESSION] send_sock delivered by proxy for "
              f"{self._return_ip} fd={sock.fileno()}", flush=True)

    def connect(self) -> None:
        """[RETURN_ONLY_V1] Wait for proxy to deliver a RETURN channel.

        The proxy opens a second TCP connection to daemon:9009 with
        HELLO body 'RETURN:<gw>'.  DaemonServer routes it here via
        deliver_send_sock().  No outbound callback - that path fails
        through firewalls / WiFi client isolation.
        """
        connect_ip = self._return_ip or self.peer_ip
        trace(f"[Daemon] [RETURN_ONLY_V1] waiting for RETURN from {connect_ip}")
        if self._send_sock_event.wait(timeout=15.0) and self._send_sock is not None:
            return
        raise RuntimeError(
            f"no RETURN connection from {connect_ip} after 15s")

    def send(self, data: bytes) -> None:
        _send_frame(self._send_sock, data)
        from core import chorus as _ch                       # [BYTES_ON_THE_CONNECTION_V1]
        if _ch.WIRE_BYTES:
            _ch.wire_bytes("tcp", self.ram, "rep", 4 + len(data))

    def receive(self) -> bytes:
        while True:
            if self._preread_frame is not None:
                frame, self._preread_frame = self._preread_frame, None
            else:
                frame = _recv_frame(self._recv_sock)
            # [THE_FRAME_RIDES_THE_WIRE_SOCKET_V1] the sniff, on each packet: one that begins with the frame layer's tag
            # is the frame layer's. It is not a request, takes no number, and is handed over. Everything else is
            # returned exactly as before.
            if self.on_frame_unit is not None and frame is not None and frame[:4] == b"FRM\x02":
                self.on_frame_unit(frame[4:])
                continue
            return frame

    def pack(self, n: int, frame: bytes) -> List[bytes]:
        return [struct.pack("!I", n) + frame]

    def unpack(self, data: bytes) -> Optional[Tuple[int, bytes]]:
        n = self._n
        self._n += 1
        return n, data

    def close(self) -> None:
        try:
            self._recv_sock.close()
        except Exception:
            pass
        try:
            if self._send_sock:
                self._send_sock.close()
        except Exception:
            pass


def _frame_end(session):
    """[THE_FRAME_RIDES_THE_WIRE_SOCKET_V1] The frame layer's end for a wire session that has carried its first tagged
    packet: this daemon's frame end (started here if no framed traffic had arrived before), given the session as its
    wire. What it sends goes on the session's return channel, numbered WIRE_SEQ, through the session's one writer."""
    from core import channel_carrier as CC
    from core import homa_transport as HT
    from daemon.engine import server as SV
    if not HT.frame_end_for(SV.THE_SERVER):
        raise RuntimeError("this daemon has no frame end, and a packet of the frame layer's arrived from %s" % session.peer_ip)
    pipe = CC.WirePipe(lambda u: session._reply_q.put((CC.WIRE_SEQ, u, 0)), session.peer_ip)
    CC.SERVER.adopt_pipe(pipe, session.peer_ip)
    return pipe


class SemanticSession(EngineSession):
    """The engine's session on the TCP driver. The driver (TcpDaemonEnd) holds the two sockets; this class is the
    engine's session plus the two threads that move frames between it and the driver's calls:

    Reader thread: driver.receive() -> driver.unpack() -> executor.submit(_process_frame).
    Writer thread: _reply_q.get() -> driver.pack() -> driver.send().
    """

    def _frame_unit(self, unit: bytes) -> None:
        if self._frame_pipe is None:
            self._frame_pipe = _frame_end(self)
        self._frame_pipe.feed(unit)

    def __init__(self, recv_sock: socket.socket, peer_ip: str, resolver, http_client=None, return_ip=None):
        EngineSession.__init__(self, peer_ip, resolver, http_client)
        self._return_ip = return_ip
        self.driver = TcpDaemonEnd(recv_sock, peer_ip, return_ip)
        self._frame_pipe = None
        self.driver.on_frame_unit = self._frame_unit

    # the sockets are the driver's; these names are kept for what reads them (tests, tiers)
    @property
    def _recv_sock(self):
        return self.driver._recv_sock

    @property
    def _send_sock(self):
        return self.driver._send_sock

    def set_preread_frame(self, frame: bytes) -> None:
        """[LINK_POTENTIAL_PING_V1] Hand the session a frame that the
        server already read off the socket during the ping phase: the
        driver's receive() gives it before any other. Called before run()."""
        self.driver.preread(frame)

    def set_send_sock(self, sock):
        """Called by DaemonServer when proxy opens a RETURN connection: it is the driver's."""
        self.driver.deliver_send_sock(sock)


    def run(self) -> None:
        start = time.time()
        trace(f"[Daemon] session start peer={self.peer_ip}")

        # [SAME_IS_BACK_V1] The semcache table must exist before the first
        # upsert. Not fatal if it fails -- the node still serves, it just never
        # answers RESP_SAME -- but it says so rather than failing every write in
        # silence.
        try:
            semcache_db.ensure_table()
        except Exception as e:
            print(f"[Daemon] semcache ensure_table failed: {e!r} -- this node "
                  f"will answer RESP_DIFF only", flush=True)

        # [RETURN_ONLY_V1] Wait for RETURN channel before starting threads.
        try:
            self.driver.connect()
            # [WRITER_GONE_V1] the permanent socket pair is up: this peer is on the network through us
            self.established = True
            if self.on_established is not None:
                self.on_established()
        except Exception as e:
            trace(f"[Daemon] [RETURN_ONLY_V1] no RETURN from {self.peer_ip}: {e!r}")
            self.driver.close()
            return

        # Start writer thread
        writer = threading.Thread(target=self._write_loop, daemon=True,
                                  name=f"daemon-writer-{self.peer_ip}")
        writer.start()

        # Reader loop runs in this thread
        try:
            self._read_loop()
        finally:
            self._alive = False
            if self._frame_pipe is not None:
                self._frame_pipe.close()      # [THE_FRAME_RIDES_THE_WIRE_SOCKET_V1] what rode this session ends with it
            # Sentinel to unblock writer
            self._reply_q.put((-1, b"", 0))
            self.driver.close()
            trace(
                f"[Daemon] session closed peer={self.peer_ip} "
                f"dt_ms={(time.time()-start)*1000.0:.1f}"
            )

    def _read_loop(self) -> None:
        """Takes request frames from the driver, routes to executor.

        Two pools:
          fast_exec (256 threads): echo, discovery -- no database, instant.
          db_exec   (4*cores threads): sensor data -- MySQL-bound, limited
                                   to what the hardware can sustain.

        Dashboard stampede puts 200 sensor queries into db_exec where they
        queue behind each other instead of saturating all 256 threads.
        Echo arrives, goes to fast_exec, responds in milliseconds."""
        fast_exec = _get_executor()
        db_exec = _get_db_executor()
        try:
            while self._alive:
                try:
                    data = self.driver.receive()
                except Exception as e:
                    _debug(f"recv error from {self.peer_ip}: {e!r}")
                    break
                got = self.driver.unpack(data)
                if got is None:
                    continue
                seq, frame = got
                self._request_seq = seq + 1
                self._submit_frame(frame, seq, len(frame), fast_exec, db_exec)

        except Exception as e:
            # [READER_EXIT_REASON_V1] This was `_debug(...)`, which is gated on
            # FROGNET_DEBUG and therefore invisible on every production node.
            # A read loop that dies takes the whole session's request path with
            # it; that must never be a silent event.
            print(f"[DAEMON-SESSION] read_loop for {self.peer_ip} exited on "
                  f"exception: {type(e).__name__}: {e!r} "
                  f"seq={self._request_seq} alive={self._alive}", flush=True)

    def _write_loop(self) -> None:
        """Drains _reply_q; the driver packs each reply and sends it."""
        print(f"[DAEMON-WRITER] started for {self.peer_ip}", flush=True)
        try:
            while True:
                try:
                    seq, reply, wire_in = self._reply_q.get(timeout=1.0)
                except queue.Empty:
                    if not self._alive:
                        break
                    continue

                # Sentinel
                if seq == -1:
                    break
                if isinstance(reply, _Deferred):         # [REFERENCES_MOVE_IN_WIRE_ORDER_V1] the reference moves here, in wire order
                    reply = reply.resolve()

                try:
                    for unit in self.driver.pack(seq, reply):
                        self.driver.send(unit)
                    bump_semantic(peer_ip=self.peer_ip, wire_in=wire_in, wire_out=len(reply))
                    print(f"[DAEMON-WRITER] SENT seq={seq} {len(reply)}B to {self.peer_ip}", flush=True)
                except Exception as e:
                    # [NO_SILENT_SEND_FAILURE_V1]
                    # This logged at _debug level and broke the loop. _debug is
                    # off unless FROGNET_DEBUG=1, so at normal log level a reply
                    # that could not be sent produced NOTHING -- the session
                    # died, the writer exited, and the only trace was a
                    # "[DAEMON-WRITER] exited" line indistinguishable from a
                    # clean shutdown. The peer's proxy then waited for a
                    # callback that would never arrive and reported a timeout,
                    # so the visible symptom was 503 on the requester and
                    # silence on the responder.
                    #
                    # A failure that kills a session is not debug information.
                    # It prints unconditionally, with everything needed to act
                    # on it: peer, seq, byte count, exception.
                    print(f"[DAEMON-WRITER] SEND FAILED seq={seq} "
                          f"{len(reply)}B to {self.peer_ip}: "
                          f"{type(e).__name__}: {e!r} — session is dead, the "
                          f"peer will get no reply for this request",
                          flush=True)
                    self._alive = False
                    raise
        except Exception as e:
            # Same rule for the outer guard: it swallowed queue and framing
            # errors at debug level and let the thread end quietly.
            print(f"[DAEMON-WRITER] ABORTED for {self.peer_ip}: "
                  f"{type(e).__name__}: {e!r}", flush=True)
            self._alive = False
            raise
        finally:
            print(f"[DAEMON-WRITER] exited for {self.peer_ip}", flush=True)
