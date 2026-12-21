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
# daemon/engine/execution.py
#!/opt/frognet_semantic/venv/bin/python3
"""
daemon/engine/execution.py

Execute a semantic packet by:
  1) Decoding the semantic request (normalized packet; trailer already stripped)
  2) Resolving the explicit destination host (NO inference)
  3) Reconstructing HTTP (path/query/body/headers via templates)
  4) Executing either:
       - locally (Apache :8080) ONLY if dest resolves to a local interface
       - via local proxy (:80) preserving the explicit Host identity
  5) Encoding semantic reply using the reply template

ABSOLUTE INVARIANTS (ENFORCED):
  - dest_host MUST be explicit for non-control-plane requests
  - NO inference of destination host
  - NO fallback of unknown paths to databasehost.frognet
  - FAIL CLOSED on violations

DIFF ENCODING:
  - Incoming requests may have FLAG_DIFF set (only changed fields present)
  - We merge with stored request reference to reconstruct full request
  - Response is returned FULL-encoded (for stable hashing by session layer)
  - Response dynamic values are ALSO returned so session can diff-encode
    before sending on the wire
  - Request references are maintained per (peer_ip, opcode)
"""

from __future__ import annotations

import hashlib
import json
import struct
import threading
from typing import Any, Dict, List, Tuple, Optional

from core.codec import SemanticCodec
from core import tuple_key as _tuple_key    # [INSTANCE_REFERENCES_V1] the instance location, one definition
from core.template_order import order_print  # [THE_FRAME_SAYS_ITS_FIELD_ORDER_V1]
from core.tokens import TokenStore
from core.semcache_wire import wrap_resp_raw

# [DATA_CACHE_GEN_V2] Read-only materialization of Sensor + SensorData, proven
# current against a MySQL-maintained generation counter on every request. It
# falls through to Apache whenever currency cannot be proven or the filter
# cannot be expressed. See daemon/engine/data_cache.py.
# [NO_FALLBACK_V1] This was:
#     try:
#         from daemon.engine.data_cache import try_intercept as _cache_intercept
#         _HAS_CACHE = True
#     except ImportError:
#         _HAS_CACHE = False
#         def _cache_intercept(path, body_text): return None
#
# which is the exact shape the transition primer records as having already cost
# a day once: an ImportError guard on a FIRST-PARTY module turns the whole layer
# into a no-op that returns the "nothing to do" answer. [DATA_CACHE_GEN_V2]
# would silently stop existing, every request would go to Apache, the node would
# be slower for no visible reason, and nothing in the log would say the module
# had failed to load. The stub was indistinguishable from a genuine cache miss.
#
# A node either has its own modules or it is broken. There is no third state, so
# there is no flag: _HAS_CACHE is gone along with the guard, and every reference
# to it. If data_cache cannot be imported, the daemon does not start.
from daemon.engine.data_cache import try_intercept as _cache_intercept
from core.semcache_id import same_id as compute_same_id

from daemon.util.log import trace
from daemon.upstream.client import HttpClient
from daemon.engine.resolver import DestinationResolver
from daemon.templates.loader import TemplateLoader


def _serialize_headers(headers: Dict[str, str]) -> bytes:
    return json.dumps(headers, separators=(",", ":")).encode("utf-8")


SEM_HDR_V1_LEN = 8

# ====================================================================
# REQUEST REFERENCE CACHE (module-level, survives session reconnections)
# ====================================================================
# Keyed by (peer_ip, opcode) -> Optional[Dict[str, Any]] of last decoded values.
# None = never seen.  {} = seen with zero dynamic fields.
# When a diff-encoded request arrives with only N of M fields, the missing
# fields are filled from this reference.
#
# This MUST be module-level, not per-session, because the proxy may
# reconnect (new session) but keep sending diff-encoded requests that
# depend on the reference built up in the previous session.
# [INSTANCE_REFERENCES_V1] Keyed (peer_ip, opcode, instance). The template (opcode) is the recognized format; the
# instance is the location in the message's data (core/tuple_key.py), which travels in every frame. A template with no
# location fields has exactly one instance, "".
_request_refs: Dict[Tuple[str, int, str], Optional[Dict[str, Any]]] = {}
_request_refs_lock = threading.RLock()


def _get_request_ref(peer_ip: str, opcode: int, inst: str) -> Optional[Dict[str, Any]]:
    with _request_refs_lock:
        ref = _request_refs.get((peer_ip, opcode, inst))
        return ref.copy() if ref is not None else None


def _set_request_ref(peer_ip: str, opcode: int, inst: str, ref: Dict[str, Any]) -> None:
    with _request_refs_lock:
        _request_refs[(peer_ip, opcode, inst)] = ref.copy()


def get_request_ref(peer_ip: str, opcode: int, inst: str) -> Optional[Dict[str, Any]]:
    """Return a copy of the fully-merged request reference for (peer_ip, opcode, instance), or None."""
    with _request_refs_lock:
        ref = _request_refs.get((peer_ip, opcode, inst))
        return ref.copy() if ref is not None else None


def template_instance(req_tpl, explicit: Dict[str, Any]) -> str:
    """[INSTANCE_REFERENCES_V1] The instance of a message: its template's location fields, read from the fields the
    frame carries explicitly (they are sent in every frame)."""
    fields = _tuple_key.location_fields(str(req_tpl.method or "GET"), req_tpl.url_static,
                                        getattr(req_tpl, "url_query_keys", []) or [],
                                        (getattr(req_tpl, "fragment", {}) or {}).get("field_order", []) or [])
    return _tuple_key.instance(fields, explicit)

def _reply_proven(resp_tpl, dyn, body_text: str) -> bool:
    """[REPLY_EXTRACTION_PROVEN_V1] True when the response template rebuilds exactly this answer from the extracted
    fields (JSON compared as values: the rebuild orders keys its own way). A JSON template only: other modes are
    trusted as before."""
    frag = getattr(resp_tpl, "fragment", None) or {}
    if (frag.get("mode") or getattr(resp_tpl, "mode", "")) != "json":
        return True
    try:
        want = json.loads(body_text)
    except Exception:
        return False
    try:
        got = json.loads(resp_tpl.rebuild([(k, v) for k, v in dyn]))
    except Exception:
        return False
    return got == want

class Prepared:
    """[REFERENCES_MOVE_IN_WIRE_ORDER_V1] One decoded request, between begin() on the socket thread and execute() on a
    worker. early: a reply decided at decode time (the 7-tuple execute() returns), else None."""
    __slots__ = ("early", "req_tpl", "resp_tpl", "opcode", "inst", "url_vals", "json_vals")

    def __init__(self):
        self.early = None
        self.req_tpl = self.resp_tpl = self.opcode = self.inst = self.url_vals = self.json_vals = None


class ExecutionEngine:
    def __init__(self, resolver=None, http_client=None) -> None:
        self.codec = SemanticCodec()
        # [THE_FRAME_SAYS_ITS_FIELD_ORDER_V1] the asker's (request, reply) field-order fingerprints for the frame this
        # thread is handling, set by the session around begin() and around a handler; None when the frame had none.
        self._asker = threading.local()
        self.loader = TemplateLoader()
        self.resolver = resolver if resolver is not None else DestinationResolver()
        self.http = http_client if http_client is not None else HttpClient()

    def asker_says(self, order):
        """[THE_FRAME_SAYS_ITS_FIELD_ORDER_V1] The frame this thread is about to handle carried these fingerprints
        (None: it carried none). Set by the session; read by begin() and execute() on the same thread."""
        self._asker.order = order

    def _reply_order_differs(self, resp_tpl, opcode, peer_ip) -> bool:
        _ord = getattr(self._asker, "order", None)
        if _ord is None or _ord[1] == order_print(resp_tpl):
            return False
        print(f"[THE_FRAME_SAYS_ITS_FIELD_ORDER_V1] opcode={opcode} peer={peer_ip}: the asker's REPLY field order "
              f"{_ord[1].hex()} is not this side's {order_print(resp_tpl).hex()}; the answer goes raw", flush=True)
        return True

    def begin(self, *, normalized_packet: bytes, peer_ip: str, require_reference: bool = False) -> "Prepared":
        """[REFERENCES_MOVE_IN_WIRE_ORDER_V1] The decode half of execute(): template lookup, the explicit fields,
        the instance, the merge against the instance's reference and the reference commit. The session calls this
        on the SOCKET THREAD, in arrival order, so the request reference moves in wire order; execute(prepared=...)
        then runs on a worker. A decision made here (error, REQ_MISS) is carried in Prepared.early."""
        p = Prepared()
        def early(t):
            p.early = t; return p
        if not normalized_packet or len(normalized_packet) < SEM_HDR_V1_LEN:
            rep = self.codec.encode_error_reply(400, "short semantic packet")
            return early((rep, 400, len(rep), None, None, None, None))

        try:
            version, flags, opcode, nfields = struct.unpack("<BBIH", normalized_packet[:SEM_HDR_V1_LEN])
        except Exception as e:
            rep = self.codec.encode_error_reply(400, f"bad header: {e!r}")
            return early((rep, 400, len(rep), None, None, None, None))

        # Lookup request+reply templates by opcode
        req_tpl, resp_tpl = self.loader.lookup_by_opcode(opcode)
        if not req_tpl or not resp_tpl:
            rep = self.codec.encode_error_reply(503, f"no templates for opcode={opcode}")
            return early((rep, 503, len(rep), opcode, None, None, None))

        # Decode request values, merging with reference if FLAG_DIFF is set
        # [INSTANCE_REFERENCES_V1] The location travels in every frame: decode the explicit fields first, take the
        # instance, then that instance's reference. A difference for an instance this side does not hold is REQ_MISS
        # (the proxy resends FULL), exactly as a missing reference always was.
        try:
            u0, j0 = self.codec.decode_request(normalized_packet, req_tpl, TokenStore(req_tpl.tokens), reference=None)
            inst = template_instance(req_tpl, {k: v for k, v in list(u0) + list(j0) if v is not None})
        except Exception as e:
            trace(f"[DAEMON DECODE ERROR] opcode={opcode} instance err={e!r}")
            rep = self.codec.encode_error_reply(400, f"decode error: {e}")
            return early((rep, 400, len(rep), opcode, None, None, None))
        # [THE_FRAME_SAYS_ITS_FIELD_ORDER_V1] The asker encoded this request in ITS request template's field order. If
        # that is not this side's, the values would be read into the wrong fields: it is not decoded and not run,
        # and the answer is the one for an opcode this side has no template for, so the proxy sends the raw request
        # and both learn from it. (The explicit fields read above for the instance are the location only.)
        _ord = getattr(self._asker, "order", None)
        if _ord is not None and _ord[0] != order_print(req_tpl):
            print(f"[THE_FRAME_SAYS_ITS_FIELD_ORDER_V1] opcode={opcode} peer={peer_ip}: the asker's REQUEST field order "
                  f"{_ord[0].hex()} is not this side's {order_print(req_tpl).hex()}; not decoded, not run", flush=True)
            rep = self.codec.encode_error_reply(503, f"no templates for opcode={opcode} (the asker's request field order is not this side's)")
            return early((rep, 503, len(rep), opcode, None, None, None))
        # The codec marks every request FLAG_DIFF (a first send is a diff against nothing), so the wire op -- which the
        # session knows -- says whether a reference is required: REQ_DIFF passes require_reference=True.
        if require_reference and _get_request_ref(peer_ip, opcode, inst) is None:
            trace(f"[INSTANCE_REFERENCES_V1] opcode={opcode} peer={peer_ip} instance={inst!r} - no reference, REQ_MISS")
            return early((b"", 200, {"req_miss": True, "opcode": opcode, "missing": ["<instance reference>"],
                                     "declared": [inst]}, opcode, None, None, inst))
        try:
            req_ref = _get_request_ref(peer_ip, opcode, inst)
            url_vals, json_vals = self.codec.decode_request(
                normalized_packet,
                req_tpl,
                TokenStore(req_tpl.tokens),
                reference=req_ref if req_ref else None,
            )
            # [REQUEST_REF_COMPLETE_V1] Every declared url_query_key must have a
            # value after the merge. Proxy and daemon hold separate references for
            # (peer_ip, opcode); when they diverge the proxy omits a field it thinks
            # unchanged, the daemon fills it from a reference that never had it, and
            # build_url() silently drops it -- executing a DIFFERENT query with a 200.
            # Measured: fresh_s=30 and fresh_s=99999 both returned all 28 rows.
            #
            # This runs BEFORE build_url() and therefore before the data_cache
            # intercept, which keys on the built path: an incomplete reference would
            # otherwise be served a cached answer to the wrong question.
            _url_keys = getattr(req_tpl, "url_query_keys", []) or []
            _have = {k for k, v in url_vals if v is not None}
            _missing = [k for k in _url_keys if k not in _have]
            if _missing:
                # Clear it: it cannot satisfy this template, and keeping it would
                # fail every subsequent request the same way.
                _set_request_ref(peer_ip, opcode, inst, {})
                # [REF_INCOMPLETE_IS_A_REQ_MISS_V1] Signal this with REQ_MISS,
                # not a 409.
                #
                # This used to return `encode_error_reply(409, "... resend as
                # FULL")`. The instruction was correct and nobody could obey it:
                # the proxy has exactly one branch for "clear your reference and
                # resend full", and it keys on OP_REQ_MISS
                # (transport_semantic.py:2306 and :2475). A 409 is not a
                # REQ_MISS, so it fell through to "process response" and was
                # relayed to the HTTP caller as a status. urllib turns 4xx into
                # HTTPError, and on the Windows Communicator that killed
                # App.__init__ at the first _values_raw() call:
                #     urllib.error.HTTPError: HTTP Error 409: Conflict
                # Repeatedly, because we cleared OUR reference while the proxy
                # kept its own - so the two stayed diverged and the next request
                # arrived incomplete again.
                #
                # REQ_MISS already means precisely this and is already handled on
                # both sides, with a retry budget. Two in-band signals for one
                # condition, and the second one was invented for this single call
                # site with the other end left unwritten. One signal, one handler.
                #
                # The FRAME is built by the session, which owns wire framing and
                # holds req_hash; this layer owns execution and only names the
                # condition. Same shape as the existing [RAW_SIGNAL_V1] hand-off.
                trace(f"[REF_INCOMPLETE_IS_A_REQ_MISS_V1] opcode={opcode} "
                      f"peer={peer_ip} missing={_missing} declared={_url_keys} "
                      f"- ref cleared, REQ_MISS (was: 409, which nothing obeyed)")
                return early((b"", 200,
                              {"req_miss": True, "opcode": opcode,
                               "missing": list(_missing), "declared": list(_url_keys)},
                              opcode, None, None, inst))

            # Update request reference with all decoded values
            new_req_ref = {}
            for k, v in url_vals:
                new_req_ref[k] = v
            for k, v in json_vals:
                new_req_ref[k] = v
            _set_request_ref(peer_ip, opcode, inst, new_req_ref)

        except Exception as e:
            trace(f"[DAEMON DECODE ERROR] opcode={opcode} err={e!r}")
            rep = self.codec.encode_error_reply(400, f"decode error: {e}")
            return early((rep, 400, len(rep), opcode, None, None, inst))

        p.req_tpl, p.resp_tpl, p.opcode, p.inst = req_tpl, resp_tpl, opcode, inst
        p.url_vals, p.json_vals = url_vals, json_vals
        return p

    def execute(
        self,
        *,
        normalized_packet: bytes,
        peer_ip: str,
        origin_ip: str,
        dest_host: str,
        remote=None,
        require_reference: bool = False,
        prepared: Optional["Prepared"] = None,
    ) -> Tuple[bytes, int, int, Optional[int], Optional[List[Tuple[str, Any]]], Optional[Dict[str, str]], Optional[str]]:
        """
        Execute one semantic request packet and return:
          (semantic_reply_bytes, upstream_http_status, reply_len_bytes,
           opcode, dynamic_vals, type_map, instance)
        instance is [INSTANCE_REFERENCES_V1]'s location of this message (None before the template is known).
        prepared: the result of begin() when the session already decoded this packet on its socket thread
        ([REFERENCES_MOVE_IN_WIRE_ORDER_V1]); otherwise begin() runs here.
        """
        p = prepared if prepared is not None else self.begin(normalized_packet=normalized_packet, peer_ip=peer_ip, require_reference=require_reference)
        if p.early is not None:
            return p.early
        req_tpl, resp_tpl, opcode, inst = p.req_tpl, p.resp_tpl, p.opcode, p.inst
        url_vals, json_vals = p.url_vals, p.json_vals
        # Resolve destination STRICTLY from explicit dest_host (except control-plane paths)
        try:
            dest = self.resolver.resolve(
                req_tpl,
                peer_ip=peer_ip,
                origin_ip=origin_ip,
                dest_host=(dest_host or "").strip(),
                remote=remote,
            )
        except Exception as e:
            trace(f"[DAEMON RESOLVE ERROR] opcode={opcode} err={e!r}")
            rep = self.codec.encode_error_reply(502, f"resolve error: {e}")
            return rep, 502, len(rep), opcode, None, None, inst

        # Rebuild HTTP request
        try:
            path = req_tpl.build_url(url_vals)
            if not dest.is_local:
                # [THE_FRAME_SAYS_THE_REMOTE_V1] a template's key carries marks of its own (__dyn, __body: which values are
                # sent and the body's shape). This node's own api.php ignores them. An ordinary host is sent the
                # request its client made: the marks are taken out. (Found by simulation/brownfield_insertion_tier.py,
                # 12 Dec 2026: a host was asked for /status?__dyn=unit&unit=1.)
                from urllib.parse import parse_qsl as _pq, urlencode as _ue
                _p, _sep, _q = path.partition("?")
                _kept = [(k, v) for k, v in _pq(_q, keep_blank_values=True) if k not in ("__dyn", "__body")]
                path = _p + ("?" + _ue(_kept) if _kept else "")
            body_text = req_tpl.rebuild_body(json_vals)
            add_hdrs = req_tpl.build_headers(body_text)

            # Preserve any per-template headers; Host will be set by HttpClient
            headers = {}
            if isinstance(add_hdrs, dict):
                headers.update({str(k): str(v) for k, v in add_hdrs.items() if k})

        except Exception as e:
            trace(f"[DAEMON REBUILD ERROR] opcode={opcode} err={e!r}")
            rep = self.codec.encode_error_reply(502, f"rebuild error: {e}")
            return rep, 502, len(rep), opcode, None, None, inst

        # -- Read materialization --
        # [DATA_CACHE_GEN_V2] Reads only, and only when RAM is proven equal to
        # disk for THIS request. Anything else returns None and goes to Apache.
        # [NO_FALLBACK_V1] The `if _HAS_CACHE:` gate is gone with the import
        # guard that set it. try_intercept() returning None is the only "no"
        # this layer has, and it means "currency could not be proven" - a fact
        # about this request. It never meant "the module is missing", and the
        # two must not share a branch.
        # [THE_FRAME_SAYS_THE_REMOTE_V1] this node's own store answers only what is for this node: a request for a Remote
        # is another machine's, and is never answered from here
        _cached = _cache_intercept(path, body_text) if dest.is_local else None
        if _cached is not None:
            try:
                resp_vals = resp_tpl.extract_dynamic(_cached)
                if resp_vals and not _reply_proven(resp_tpl, resp_vals, _cached):   # [REPLY_EXTRACTION_PROVEN_V1]
                    raise ValueError("the cached answer is not the template's shape")
                if self._reply_order_differs(resp_tpl, opcode, peer_ip):           # [THE_FRAME_SAYS_ITS_FIELD_ORDER_V1]
                    raise ValueError("the asker's reply field order is not this side's")
                resp_pairs = [(k, v) for k, v in (resp_vals or [])]
                sem_reply = self.codec.encode_reply(
                    opcode=opcode,
                    dynamic_vals=resp_pairs,
                    type_map=resp_tpl.type_map or {},
                    tokens=TokenStore(resp_tpl.tokens),
                    compress=True,
                )
                trace(f"[DAEMON EXTRACT] opcode={opcode} status=200 src=data_cache "
                      f"resp_text_len={len(_cached)} resp_text={_cached[:120]!r}")
                return sem_reply, 200, len(sem_reply), opcode, resp_pairs, resp_tpl.type_map, inst
            except Exception:
                # [RAW_SIGNAL_V1] extraction failed - hand the body back raw
                # rather than wrapping an FNW1 frame inside another one.
                raw_info = {
                    "raw":           True,
                    "status":        200,
                    "headers_bytes": b'{"Content-Type":"application/json"}',
                    "body":          _cached.encode("utf-8"),
                }
                return b"", 200, raw_info, opcode, None, None, inst

        # Execute HTTP via local loopback (Apache:8080 if local, else proxy:80)
        try:
            status, resp_headers, resp_body_bytes, resp_text = self.http.request(
                peer_ip=peer_ip,
                upstream_port=dest.upstream_port,
                method=str(req_tpl.method or "GET"),
                path=str(path or "/"),
                body_text=str(body_text or ""),
                headers=headers,
                host_header=dest.host_header,
                dest_ip=dest.dest_ip,
            )
        except Exception as e:
            trace(f"[DAEMON HTTP ERROR] opcode={opcode} err={e!r}")
            rep = self.codec.encode_error_reply(502, f"http exec error: {e!r}")
            return rep, 502, len(rep), opcode, None, None, inst

        # Encode semantic reply - FULL encoding for stable hashing
        # Session layer uses sha256(sem_reply) to detect SAME vs DIFF.
        # We also return the dynamic values so session can diff-encode
        # before sending on the wire.
        try:
            trace(f"[DAEMON EXTRACT] opcode={opcode} status={status} resp_text_len={len(resp_text or chr(0))} resp_text={repr((resp_text or chr(0))[:120])}")
            dyn = resp_tpl.extract_dynamic(resp_text or "")
            # [REPLY_EXTRACTION_PROVEN_V1] (found 2026-11-02: the OpenEOC admin app, through a node's proxy, got
            # /dc/ram.php?op=admin's answer as op=roles' shape with every value null -- {"login":true,"ok":null,"roles":
            # {...null},"seq":null,"served":{...null}} -- because both share one response template and extraction keeps
            # only the template's paths, reading absent ones as null.) As the C++ engine does: the template must give
            # this answer back exactly before its fields are trusted; an answer of another shape goes RESP_RAW.
            if dyn and not _reply_proven(resp_tpl, dyn, resp_text or ""):
                trace(f"[REPLY_EXTRACTION_PROVEN_V1] opcode={opcode} the answer is not the template's shape: RESP_RAW "
                      f"(fields {list(resp_tpl.fragment.get('field_order') or [])[:8]}, answer {(resp_text or '')[:120]!r})")
                dyn = []

            # If extraction returns empty on a 200, the response template has
            # no extractable fields (e.g. HTML with no id-tagged elements, or
            # a mode mismatch).  Fall back to raw-body SAME/DIFF: hash the body
            # bytes for SAME detection, send RESP_RAW on the wire.
            # This is far better than poisoning with 502 which causes permanent
            # re-bootstrap storms.
            # [ERROR_ANSWER_IS_RAW_V1] (2026-11-02: a login the door refused -- HTTP 403, {"ok":false,"why":...} --
            # reached the client as HTTP 200 {"ok":[],"role":null,"station":null,"user":null}: an error answer the template
            # could not hold was sent as the fields [("value", [])], which the far end put in the template's first slot.)
            # Any answer the template cannot hold goes RESP_RAW, with its own status: never a made-up value.
            if not dyn:
                frag_fields = resp_tpl.fragment.get("fields", []) if hasattr(resp_tpl, "fragment") else []
                frag_mode   = resp_tpl.fragment.get("mode", "?") if hasattr(resp_tpl, "fragment") else "?"
                trace(f"[DAEMON EXTRACT EMPTY] opcode={opcode} mode={frag_mode} fields={frag_fields} resp_text_len={len(resp_text or '')} - raw body fallback")
                # [RAW_SIGNAL_V1] Return raw materials in the 3rd slot
                # (formerly an unused length int).  Session layer wraps
                # via wrap_resp_raw, caches via upsert_raw.  Do NOT wrap
                # here - wrapping then re-wrapping in session.py was
                # the version-70 bug.
                raw_info = {
                    "raw":           True,
                    "status":        int(status),
                    "headers_bytes": _serialize_headers(resp_headers if isinstance(resp_headers, dict) else {}),
                    "body":          resp_body_bytes,
                }
                return b"", int(status), raw_info, opcode, None, None, inst

            # [THE_FRAME_SAYS_ITS_FIELD_ORDER_V1] The asker will read this answer's values by ITS reply template's field
            # order. If that is not this side's, the answer goes raw, with its own status, headers and body, and the
            # asker learns from it. Never positional values it would put in the wrong fields.
            if self._reply_order_differs(resp_tpl, opcode, peer_ip):
                raw_info = {
                    "raw":           True,
                    "status":        int(status),
                    "headers_bytes": _serialize_headers(resp_headers if isinstance(resp_headers, dict) else {}),
                    "body":          resp_body_bytes,
                }
                return b"", int(status), raw_info, opcode, None, None, inst

            sem_reply = self.codec.encode_reply(
                opcode=int(resp_tpl.opcode),
                dynamic_vals=dyn,
                type_map=resp_tpl.type_map or {},
                tokens=TokenStore(resp_tpl.tokens),
            )
            return (sem_reply, int(status), len(sem_reply),
                    opcode, dyn, resp_tpl.type_map or {}, inst)

        except Exception as e:
            trace(f"[DAEMON REPLY ERROR] opcode={opcode} err={e!r}")
            rep = self.codec.encode_error_reply(502, f"reply encode error: {e!r}")
            return rep, 502, len(rep), opcode, None, None, inst

# ---- DEPLOYMENT MARKER ----
# (a fixed "BUILD=2026-03-24-v1" stamp was printed here; the service start line names the base build [BASE_BUILD_V1])
