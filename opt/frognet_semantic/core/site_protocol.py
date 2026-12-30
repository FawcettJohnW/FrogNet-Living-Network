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
"""[A_SITE_ACCEPTS_ONLY_ITS_OWN_MESSAGES_V1] a site's own protocol, at the node in front of the site.

John Fawcett's design (docs/CroakOS-End-to-End-Architecture, section 9 and Appendix B): "The Role's protocol handler
rejects any incoming request that does not have a template ... everything outside that profile is rejected before it
reaches the underlying equipment. In stricter environments the handler can also reject a request whose template it has
not seen enough instances of ... The protocol's author adds, deliberately, the operations that are legitimate but rare
... and sets the limits on the values the templates carry."

Two phases, on the node whose LAN the site is:

  learn     Every request another site makes of a machine here is let through, and its shape is written to
            /var/lib/frognet/site_protocol_learned.json. The daemon is that file's only writer.
  enforce   A request goes to a machine here only if it is, whole, a message of the site's protocol,
            /etc/frognet/site_protocol.json. The administrator's tool (this file) is that file's only writer. Nothing
            of a refused message is written to the machine, the connection it came on is ended, and the log says why.
            The firewall rule put in with it drops what would be forwarded into the LAN without passing here.

Where it is asked: every byte another site sends to a machine here is written by this node's daemon, at two places,
core/role_stream.py (every TCP port but 80) and daemon/upstream/client.py (port 80). Both ask here first. A machine
with no protocol file behaves as it did before this file existed.

A message of the protocol is for one address and port, and is one of:

  json, xml   the exact bytes that are not values, with a value of a kind that was seen in each place: a string, a
              number, true/false/null; text, an attribute's value. (core/crack.py says which bytes are values.)
  binary      a length, the bytes that never changed, and the places that did. Messages of one length that differ in a
              byte that says what the message IS are different messages: "select" names those bytes. For Modbus/TCP that
              byte is the function code, and it is known without being named; its first two bytes count transactions
              and always vary. A limit set on a place says a value goes there, whether or not it was seen to change.
  http        the method, the path, the names of the query's values, the names of the headers, and the body's own
              shape. What is sent to port 80 and what is sent to any other port are the same.

In enforce nothing is parsed as JSON or XML: the bytes are compared with the message's own bytes, and only the places
where values go are read, so there is no second reading of them for the machine behind to disagree with. A message cut
into pieces is held until it is whole or can no longer be one of the protocol's, and only then passed on or refused.

  site_protocol.py learn                         begin (or go on) learning
  site_protocol.py show                          the messages of the protocol, those learned and not in it, and what was refused
  site_protocol.py make [--instances N] [--any-machine]     what was learned (seen N times or more) becomes the protocol
  site_protocol.py add IP PORT FILE              one message from a file: a rare operation, without waiting for it
  site_protocol.py open IP PORT                  anything may be sent to that port: for a program that encrypts its own traffic
  site_protocol.py limit ID PLACE [min=N] [max=N] [longest=N] [oneof=A,B]
  site_protocol.py select PORT LENGTH OFFSET[,OFFSET]       binary: these bytes say what the message is
  site_protocol.py remove ID
  site_protocol.py enforce LAN_IFACE             only the protocol's messages from here on
  site_protocol.py off LAN_IFACE                 the administrator ends it
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) if os.path.dirname(os.path.dirname(os.path.abspath(__file__))) not in sys.path else None
from core import crack as _crack

BUILD = "site-protocol-v1-20261230a"
FILE = os.environ.get("FROGNET_SITE_PROTOCOL") or "/etc/frognet/site_protocol.json"
LEARNED = os.environ.get("FROGNET_SITE_PROTOCOL_LEARNED") or "/var/lib/frognet/site_protocol_learned.json"
MOST = 1024 * 1024                                     # bytes of one message held while it is not yet whole
HEAD_MOST = 64 * 1024                                  # of them, an HTTP request's head
_WS = b" \t\r\n"
NO, PART, YES = 0, 1, 2


class Refused(Exception):
    pass


def say(text: str) -> None:
    print("[SITE-PROTOCOL] %s %s" % (BUILD, text), flush=True)


def _b(s: str) -> bytes:
    return s.encode("latin-1")


def _s(b: bytes) -> str:
    return b.decode("latin-1")


# ---------------------------------------------------------------- the shape of a whole message
_REQUEST = re.compile(rb"([A-Z]{3,16}) (/[^\s\x00-\x20\x7f#]*) HTTP/1\.[01]\r\n")
_HEADER = re.compile(rb"([!#$%&'*+\-.^_`|~0-9A-Za-z]+):[ \t]*([^\x00-\x08\x0a-\x1f\x7f]*)\r\n")
_LITERAL = (b"true", b"false", b"null")
_NUMBER = re.compile(rb"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+\-]?\d+)?\Z")


def _modbus(m: bytes) -> bool:
    return len(m) >= 8 and m[2:4] == b"\0\0" and struct.unpack(">H", m[4:6])[0] == len(m) - 6 <= 254


def _kind(form: str, value: bytes, before: bytes) -> str:
    if form == "json":
        return "string" if before[-1:] == b'"' else "literal" if value in _LITERAL else "number"
    return "attribute " + _s(before[-1:]) if before[-1:] in (b'"', b"'") else "text"


def _places(form: str, parts: List[bytes]) -> List[str]:
    """a name for each place a value goes, for the administrator: the key or the tag before it"""
    out: List[str] = []
    for p in parts[:-1]:
        m = re.findall(rb'"((?:[^"\\]|\\.)*)"\s*:', p) if form == "json" else re.findall(rb"([\w:.\-]+)\s*=\s*[\"']\Z", p) or re.findall(rb"<([\w:.\-]+)[^<>]*>[^<>]*\Z", p)
        base = _s(m[-1]) if m else "value"
        n = sum(1 for x in out if x == base or x.startswith(base + "#"))
        out.append(base if not n else "%s#%d" % (base, n + 1))
    return out


def _body(m: bytes, selects: Dict[str, List[int]], port: int) -> dict:
    """the shape of a json, xml or binary message"""
    core = m.strip(_WS)
    form, parts, values = _crack.crack(core)
    name = _crack.NAME[form]
    if name != "binary":
        if name == "xml" and (b"<!DOCTYPE" in core or b"<!ENTITY" in core):
            raise Refused("an XML document that declares its own entities")
        return {"form": name, "parts": [_s(p) for p in parts], "kinds": [[_kind(name, v, p)] for v, p in zip(values, parts)], "places": _places(name, parts)}
    sel = list(selects.get("%d %d" % (port, len(m)), []))
    if _modbus(m) and 7 not in sel:
        sel.append(7)
    return {"form": "binary", "length": len(m), "bytes": m.hex(), "varies": [0, 1] if _modbus(m) else [], "select": sorted(i for i in sel if i < len(m))}


def _query(raw: bytes) -> List[Tuple[bytes, bytes]]:
    return [(k, v) for k, _, v in (x.partition(b"=") for x in raw.split(b"&"))] if raw else []


def _http(method: str, target: str, headers: List[Tuple[str, str]], body: bytes, selects, port: int) -> dict:
    path, _, q = target.partition("?")
    ctype = next((v for k, v in headers if k.lower() == "content-type"), "").split(";")[0].strip().lower()
    out = {"form": "http", "method": method, "path": path, "query": sorted(_s(k) for k, _v in _query(_b(q))),
           "headers": sorted({k.lower() for k, _v in headers}), "type": ctype if body else ""}
    if body and ctype == "application/x-www-form-urlencoded":
        out["body"] = {"form": "names", "names": sorted(_s(k) for k, _v in _query(body))}
    elif body:
        out["body"] = _body(body, selects, port)
    return out


def _key(ip: str, port: int, s: dict) -> str:
    """what makes two messages the same message"""
    def of(b):
        if b["form"] in ("json", "xml"):
            return [b["form"], b["parts"]]
        if b["form"] in ("names", "any"):
            return [b["form"], b.get("names")]
        whole = bytes.fromhex(b["bytes"])
        return ["binary", b["length"], b["select"], [whole[i] for i in b["select"]]]
    what = ["http", s["method"], s["path"], s["query"], s["type"], of(s["body"]) if s.get("body") else None] if s["form"] == "http" else of(s)
    return hashlib.sha256(json.dumps([ip, int(port), what]).encode()).hexdigest()[:10]


def _join(have: dict, new: dict) -> bool:
    """the same message seen again: what it adds to what is known of it. True when it added something."""
    before = json.dumps(have, sort_keys=True)
    if have["form"] in ("json", "xml"):
        have["kinds"] = [sorted(set(a) | set(b)) for a, b in zip(have["kinds"], new["kinds"])]
    elif have["form"] == "binary":
        a, b = bytes.fromhex(have["bytes"]), bytes.fromhex(new["bytes"])
        have["varies"] = sorted((set(have["varies"]) | set(new["varies"]) | {i for i in range(len(a)) if a[i] != b[i]}) - set(have["select"]))
    elif have["form"] == "http":
        have["headers"] = sorted(set(have["headers"]) | set(new["headers"]))
        if have.get("body"):
            _join(have["body"], new["body"])
    return json.dumps(have, sort_keys=True) != before


# ---------------------------------------------------------------- is this one of the protocol's messages
def _within(place: str, value: bytes, limit: dict) -> None:
    text = value.decode("utf-8", "replace")
    if "longest" in limit and len(text) > limit["longest"]:
        raise Refused("%s is %d characters; the protocol allows %d" % (place, len(text), limit["longest"]))
    if "oneof" in limit and text not in limit["oneof"]:
        raise Refused("%s is %r, which is not one the protocol allows" % (place, text[:60]))
    if "min" in limit or "max" in limit:
        if not _NUMBER.match(value):
            raise Refused("%s is %r, which is not a number" % (place, text[:60]))
        n = float(value)
        if not (limit.get("min", float("-inf")) <= n <= limit.get("max", float("inf"))):
            raise Refused("%s is %s; the protocol allows %s to %s" % (place, text[:60], limit.get("min", "any"), limit.get("max", "any")))


def _value(kinds: List[str], b: bytes, at: int) -> Tuple[int, int]:
    """(NO / PART / YES, where the value ends). PART: the bytes so far are the beginning of one."""
    k = kinds[0]
    if k == "string":
        i = at
        while i < len(b):
            c = b[i]
            if c == 0x22:
                return YES, i
            if c < 0x20:
                return NO, i
            i += 2 if c == 0x5C else 1
        return PART, at
    if k == "text" or k.startswith("attribute"):
        stop = b"<" if k == "text" else _b(k[-1])
        i = b.find(stop, at)
        if k != "text" and b"<" in b[at:i if i >= 0 else len(b)]:
            return NO, at
        return (YES, i) if i >= 0 else (PART, at)
    i = at                                            # a number, or true, false, null
    while i < len(b) and (b[i:i + 1].isalnum() or b[i:i + 1] in (b"-", b"+", b".")) and i - at < 400:
        i += 1
    v = b[at:i]
    if i == len(b):
        return PART, at
    return (YES if ("literal" in kinds and v in _LITERAL) or ("number" in kinds and _NUMBER.match(v)) else NO), i


def _match(m: dict, b: bytes, limits: dict) -> Tuple[int, int]:
    """(NO / PART / YES, bytes of b the message takes)"""
    if m["form"] == "any":
        return YES, len(b)
    if m["form"] == "binary":
        t, n = bytes.fromhex(m["bytes"]), min(len(b), m["length"])
        free = set(m["varies"])
        if any(b[i] != t[i] for i in range(n) if i not in free):
            return NO, 0
        if len(b) < m["length"]:
            return PART, 0
        for place, limit in limits.items():           # "OFFSET" or "OFFSET:SIZE", an unsigned number, high byte first
            at, _, size = place.partition(":")
            v = int.from_bytes(b[int(at):int(at) + int(size or 1)], "big")
            _within("the number at byte %s" % place, str(v).encode(), limit)
        return YES, m["length"]
    at = 0
    values = []
    parts = [_b(p) for p in m["parts"]]
    for i, p in enumerate(parts):
        got = b[at:at + len(p)]
        if got != p[:len(got)]:
            return NO, 0
        if len(got) < len(p):
            return PART, 0
        at += len(p)
        if i < len(parts) - 1:
            r, end = _value(m["kinds"][i], b, at)
            if r != YES:
                return r, 0
            values.append(b[at:end])
            at = end
    for place, v in zip(m["places"], values):
        if place in limits:
            _within(place, v, limits[place])
    return YES, at


def _names(what: str, have: List[str], raw: bytes, limits: dict) -> None:
    pairs = _query(raw)
    if sorted(_s(k) for k, _v in pairs) != have:
        raise Refused("%s has %s; the protocol's has %s" % (what, sorted(_s(k)[:40] for k, _v in pairs), have))
    for k, v in pairs:
        if _s(k) in limits:
            from urllib.parse import unquote_to_bytes
            _within(_s(k), unquote_to_bytes(v.replace(b"+", b" ")), limits[_s(k)])


def _http_ok(messages: List[dict], method: str, target: str, headers: List[Tuple[str, str]], body: bytes) -> dict:
    path, _, q = target.partition("?")
    near = [m for m in messages if m["shape"]["form"] == "http" and m["shape"]["method"] == method and m["shape"]["path"] == path]
    if not near:
        raise Refused("%s %s is not in the protocol" % (method, path[:120]))
    names = [k.lower() for k, _v in headers]
    ctype = next((v for k, v in headers if k.lower() == "content-type"), "").split(";")[0].strip().lower()
    why = None
    for m in near:
        s, limits = m["shape"], m.get("limits") or {}
        try:
            extra = sorted(set(names) - set(s["headers"]))
            if extra:
                raise Refused("%s %s has a header the protocol's has not: %s" % (method, path[:80], ", ".join(extra)[:160]))
            twice = sorted({n for n in names if names.count(n) > 1})
            if twice:
                raise Refused("a header given twice: %s" % ", ".join(twice)[:160])
            _names("the query of %s %s" % (method, path[:80]), s["query"], _b(q), limits)
            if bool(body) != bool(s.get("body")) or (body and ctype != s["type"]):
                raise Refused("the body of %s %s is not the protocol's (%s, %d bytes)" % (method, path[:80], ctype or "no type", len(body)))
            if body and s["body"]["form"] == "names":
                _names("the body of %s %s" % (method, path[:80]), s["body"]["names"], body, limits)
            elif body:
                core = body if s["body"]["form"] == "binary" else body.strip(_WS)
                r, n = _match(s["body"], core, limits)
                if r != YES or n != len(core):
                    raise Refused("the body of %s %s has no template" % (method, path[:80]))
            return m
        except Refused as e:
            why = why or e
    raise why


def _http_head(b: bytes) -> Optional[Tuple[str, str, List[Tuple[str, str]], int, int]]:
    """(method, target, headers, bytes of head, bytes of body), or None while the head is not whole"""
    end = b.find(b"\r\n\r\n")
    if end < 0:
        if len(b) > HEAD_MOST:
            raise Refused("an HTTP head of more than %d bytes" % HEAD_MOST)
        return None
    m = _REQUEST.match(b)
    if not m:
        raise Refused("not an HTTP request a machine would read one way only")
    at, headers = m.end(), []
    while at < end + 2:
        h = _HEADER.match(b, at)
        if not h:
            raise Refused("not an HTTP header a machine would read one way only")
        headers.append((_s(h.group(1)), _s(h.group(2)).strip()))
        at = h.end()
    if any(k.lower() == "transfer-encoding" for k, _v in headers):
        raise Refused("a body in chunks, whose length is not said first")
    n = [v for k, v in headers if k.lower() == "content-length"]
    if len(n) > 1 or (n and not n[0].isdigit()):
        raise Refused("a body whose length is not said once, as a number")
    size = int(n[0]) if n else 0
    if size > MOST:
        raise Refused("a body of %d bytes; the most held is %d" % (size, MOST))
    return _s(m.group(1)), _s(m.group(2)), headers, end + 4, size


# ---------------------------------------------------------------- the two files
_lock = threading.RLock()
_held: dict = {"stamp": None, "doc": None}
_learned: Optional[dict] = None


def _write(path: str, doc: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.new.%d" % (path, os.getpid())
    with open(tmp, "w") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def protocol() -> Optional[dict]:
    """The site's protocol as it is now: None when this node keeps none. Once this process has enforced one, only the
    administrator's "off" ends it: a file that is gone or cannot be read leaves a protocol that accepts nothing."""
    with _lock:
        was = _held["doc"]
        try:
            st = os.stat(FILE)
            stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
            if stamp == _held["stamp"]:
                return was
            with open(FILE) as f:
                doc = json.load(f)
            if doc.get("mode") not in ("learn", "enforce", "off") or not isinstance(doc.get("messages"), list):
                raise ValueError("it does not say a mode and its messages")
        except FileNotFoundError:
            if was is None or was["mode"] != "enforce":
                _held.update(stamp=None, doc=None)
                return None
            stamp, doc = ("gone",), {"mode": "enforce", "messages": [], "why": "the protocol's file is gone"}
        except Exception as e:
            stamp, doc = ("bad", str(e)), {"mode": "enforce", "messages": [], "why": "the protocol's file cannot be read (%s)" % e}
        if stamp != _held["stamp"]:
            _held.update(stamp=stamp, doc=doc)
            say("%s: %s, %d messages%s" % (FILE, doc["mode"], len(doc["messages"]), "; " + doc["why"] + ": nothing is accepted" if doc.get("why") else ""))
        return doc


def _of(doc: dict, ip: str, port: int) -> List[dict]:
    return [m for m in doc["messages"] if m["port"] == int(port) and m["to"] in (ip, "*")]


def _this_node(ip: str) -> bool:
    if ip.startswith("127.") or ip in ("", "localhost", "0.0.0.0"):
        return True
    try:
        t = socket.socket()
        t.bind((ip, 0))
        t.close()
        return True
    except OSError:
        return False


def _note(ip: str, port: int, shape: dict) -> None:
    """learn: this message was seen"""
    global _learned
    with _lock:
        if _learned is None:
            try:
                _learned = json.load(open(LEARNED))
            except FileNotFoundError:
                _learned = {"messages": {}}
        k = _key(ip, port, shape)
        m = _learned["messages"].get(k)
        if m is None:
            m = _learned["messages"][k] = {"to": ip, "port": int(port), "seen": 0, "shape": shape}
            new = True
            say("learned %s: %s" % (k, describe(m)))
        else:
            new = _join(m["shape"], shape)
        m["seen"] += 1
        if new or m["seen"] & (m["seen"] - 1) == 0 or m["seen"] < 64:
            _write(LEARNED, _learned)


def describe(m: dict) -> str:
    s = m["shape"]

    def of(b):
        if b["form"] in ("json", "xml"):
            return "%s with %s" % (b["form"], ", ".join(b["places"]) or "no values")
        if b["form"] == "any":
            return "ANYTHING: the administrator opened this port"
        if b["form"] == "names":
            return "a form with %s" % ", ".join(b["names"])
        return "binary, %d bytes%s, %s" % (b["length"], "".join(", byte %d = 0x%02x" % (i, bytes.fromhex(b["bytes"])[i]) for i in b["select"]),
                                            "bytes %s vary" % _spans(b["varies"]) if b["varies"] else "nothing varies")
    what = "%s %s%s%s" % (s["method"], s["path"], "?" + "&".join(s["query"]) if s["query"] else "", ", body " + of(s["body"]) if s.get("body") else "") if s["form"] == "http" else of(s)
    return "to %s port %d: %s" % ("any machine" if m["to"] == "*" else m["to"], m["port"], what)


def _spans(a: List[int]) -> str:
    out: List[List[int]] = []
    for i in a:
        if out and i == out[-1][1] + 1:
            out[-1][1] = i
        else:
            out.append([i, i])
    return ", ".join(str(x) if x == y else "%d-%d" % (x, y) for x, y in out)


def _refuse(ip: str, port: int, came_from: str, why) -> Refused:
    say("REFUSED for %s:%d from %s: %s" % (ip, port, came_from, why))
    return why if isinstance(why, Refused) else Refused(str(why))


# ---------------------------------------------------------------- what the daemon asks
def request(ip: Optional[str], port: int, method: str, path: str, headers: Dict[str, str], body: bytes, came_from: str) -> None:
    """daemon/upstream/client.py, before a request goes to a machine of the site. Raises Refused."""
    if not ip or _this_node(ip):
        return
    doc = protocol()
    if doc is None or doc["mode"] == "off":
        return
    pairs = [(str(k), str(v)) for k, v in headers.items()]
    if doc["mode"] == "learn":
        try:
            _note(ip, port, _http(method, path, pairs, body, doc.get("select") or {}, port))
        except Refused as e:
            say("not learned, for %s:%d from %s: %s" % (ip, port, came_from, e))
        return
    try:
        if not _REQUEST.fullmatch(_b("%s %s HTTP/1.1\r\n" % (method, path))) or any(not _HEADER.fullmatch(_b("%s: %s\r\n" % p)) for p in pairs):
            raise Refused("not an HTTP request a machine would read one way only")
        if any(k.lower() == "transfer-encoding" for k, _v in pairs):
            raise Refused("a body in chunks, whose length is not said first")
        _http_ok(_of(doc, ip, port), method, path, pairs, body)
    except UnicodeEncodeError:
        raise _refuse(ip, port, came_from, "a request line or header that is not plain text")
    except Refused as e:
        raise _refuse(ip, port, came_from, doc.get("why") or e)


class Gate:
    """One connection from another site to a machine of this one. feed() takes what arrived and returns what may be
    written to the machine now; it raises Refused, and then the connection is to be ended."""

    def __init__(self, ip: str, port: int, came_from: str):
        self.ip, self.port, self.came_from, self.buf, self.gave_up = ip, int(port), came_from, b"", False
        doc = protocol()
        if doc and doc["mode"] == "enforce" and not _of(doc, ip, port):      # the machine is not even connected to
            raise _refuse(ip, port, came_from, doc.get("why") or "the protocol has no message for that machine's port")

    def feed(self, piece: bytes) -> bytes:
        doc = protocol()
        if doc is None or doc["mode"] == "off":
            out, self.buf = (self.buf if self.gave_up is None else b"") + piece, b""
            return out
        if doc["mode"] == "learn":
            self._learn(doc, piece)
            return piece
        if self.gave_up is not None:                  # what was held only to learn from has been passed on already
            self.gave_up, self.buf = None, b""
        self.buf += piece
        out = b""
        try:
            while self.buf:
                n = self._one(_of(doc, self.ip, self.port))
                if not n:
                    break
                out, self.buf = out + self.buf[:n], self.buf[n:]
            if len(self.buf) > MOST + HEAD_MOST:
                raise Refused("%d bytes and not yet one whole message" % len(self.buf))
        except Refused as e:
            raise _refuse(self.ip, self.port, self.came_from, doc.get("why") or e)
        return out

    def _one(self, messages: List[dict]) -> int:
        """the bytes at the front that are one whole message of the protocol; 0 when more must arrive"""
        b, forms = self.buf, {m["shape"]["form"] for m in messages}
        if not forms & {"binary", "any"}:                     # white space between messages is nobody's
            ws = len(b) - len(b.lstrip(_WS))
            if ws:
                return ws
        best, part, why = 0, False, None
        if "http" in forms:
            starts = {_b(m["shape"]["method"]) + b" " for m in messages if m["shape"]["form"] == "http"}
            if any(b[:len(s)] == s[:len(b)] for s in starts):
                head = _http_head(b)
                if head is None or len(b) < head[3] + head[4]:
                    if head is not None:              # refused now if its head already is
                        near = [m for m in messages if m["shape"]["form"] == "http" and (m["shape"]["method"], m["shape"]["path"]) == (head[0], head[1].partition("?")[0])]
                        if not near:
                            raise Refused("%s %s is not in the protocol" % (head[0], head[1][:120]))
                    return 0
                _http_ok(messages, head[0], head[1], head[2], b[head[3]:head[3] + head[4]])
                return head[3] + head[4]
        for m in messages:
            if m["shape"]["form"] == "http":
                continue
            try:
                r, n = _match(m["shape"], b, m.get("limits") or {})
            except Refused as e:
                why = why or e
                continue
            if r == YES:
                best = max(best, n)
            part = part or r == PART
        if best:
            return best
        if part:
            return 0
        raise why or Refused("no template for what arrived: %d bytes beginning %r" % (len(b), b[:48]))

    def _learn(self, doc: dict, piece: bytes) -> None:
        if self.gave_up:
            return
        self.buf += piece
        try:
            while self.buf:
                b = self.buf
                if _REQUEST.match(b) or re.match(rb"[A-Z]{3,16} /", b):
                    head = _http_head(b)
                    if head is None or len(b) < head[3] + head[4]:
                        return
                    n = head[3] + head[4]
                    shape = _http(head[0], head[1], head[2], b[head[3]:n], doc.get("select") or {}, self.port)
                else:
                    n = _first(b)
                    if not n:
                        return
                    if not b[:n].strip(_WS):
                        self.buf = b[n:]
                        continue
                    shape = _body(b[:n], doc.get("select") or {}, self.port)
                _note(self.ip, self.port, shape)
                self.buf = b[n:]
        except Refused as e:
            self.gave_up, self.buf = True, b""
            say("not learned, for %s:%d from %s: %s" % (self.ip, self.port, self.came_from, e))


def _first(b: bytes) -> int:
    """learn: the bytes of the first message in b; 0 when it is not whole yet"""
    lead = len(b) - len(b.lstrip(_WS))
    c = b[lead:lead + 1]
    if not c:
        return len(b)
    if c in (b"{", b"["):
        try:
            _, end = json.JSONDecoder().raw_decode(b[lead:].decode("utf-8"))
            return lead + len(b[lead:].decode("utf-8")[:end].encode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            if len(b) <= MOST and all(x >= 0x20 or x in _WS for x in b):
                return 0
    elif c == b"<":
        from xml.parsers import expat
        p, depth, end = expat.ParserCreate(), [0], [0]

        def opened(*_a):
            depth[0] += 1

        def closed(_n):
            depth[0] -= 1
            if not depth[0]:
                end[0] = b.find(b">", lead + p.CurrentByteIndex) + 1
        p.StartElementHandler, p.EndElementHandler = opened, closed
        try:
            p.Parse(b[lead:], False)
        except expat.ExpatError:
            if not end[0]:
                return len(b)
        return end[0] or (0 if len(b) <= MOST else len(b))
    if len(b) >= 8 and b[2:4] == b"\0\0" and 2 <= struct.unpack(">H", b[4:6])[0] <= 254:      # Modbus/TCP says its own length
        n = 6 + struct.unpack(">H", b[4:6])[0]
        return n if len(b) >= n else 0
    return len(b)


# ---------------------------------------------------------------- the administrator's tool
def _rule(lan: str) -> List[str]:
    return ["FORWARD", "!", "-i", lan, "-o", lan, "-m", "conntrack", "--ctstate", "NEW,INVALID", "-j", "DROP"]


def firewall(lan: str, on: bool) -> None:
    """what is not carried by the daemon is not carried into the site: UDP, ICMP, and TCP sent around the wire"""
    there = subprocess.run(["iptables", "-w", "-C"] + _rule(lan), capture_output=True).returncode == 0
    if on != there:
        r = subprocess.run(["iptables", "-w"] + (["-I", "FORWARD", "1"] + _rule(lan)[1:] if on else ["-D"] + _rule(lan)), capture_output=True, text=True)
        if r.returncode:
            sys.exit("the firewall rule for %s was not %s: %s" % (lan, "put in" if on else "taken out", r.stderr.strip()))


def main(a: List[str]) -> int:
    def mine() -> dict:
        try:
            return json.load(open(FILE))
        except FileNotFoundError:
            return {"mode": "learn", "messages": [], "select": {}, "lans": []}

    def learned() -> dict:
        try:
            return json.load(open(LEARNED))["messages"]
        except FileNotFoundError:
            return {}
    doc, cmd = mine(), a[0] if a else ""
    by = {m["id"]: m for m in doc["messages"]}
    if cmd == "learn":
        for lan in doc.get("lans") or []:
            firewall(lan, False)
        doc["mode"], doc["lans"] = "learn", []
    elif cmd == "make":
        least = int(a[a.index("--instances") + 1]) if "--instances" in a else 1
        left = 0
        for k, m in sorted(learned().items()):
            if m["seen"] < least:
                left += 1
                continue
            to = "*" if "--any-machine" in a else m["to"]
            k = _key(to, m["port"], m["shape"])
            if k in by:
                _join(by[k]["shape"], m["shape"])
            else:
                by[k] = {"id": k, "to": to, "port": m["port"], "shape": m["shape"], "limits": {}}
        doc["messages"] = [by[k] for k in sorted(by)]
        print("%d messages in the protocol; %d learned but seen fewer than %d times and left out" % (len(by), left, least))
    elif cmd == "add" and len(a) == 4:
        b = open(a[3], "rb").read()
        if re.match(rb"[A-Z]{3,16} /", b):
            h = _http_head(b)
            if h is None or len(b) != h[3] + h[4]:
                sys.exit("%s is not one whole HTTP request" % a[3])
            shape = _http(h[0], h[1], h[2], b[h[3]:], doc.get("select") or {}, int(a[2]))
        else:
            shape = _body(b, doc.get("select") or {}, int(a[2]))
        k = _key(a[1], int(a[2]), shape)
        if k in by:
            _join(by[k]["shape"], shape)
        else:
            by[k] = {"id": k, "to": a[1], "port": int(a[2]), "shape": shape, "limits": {}}
            doc["messages"].append(by[k])
        print("%s: %s" % (k, describe(by[k])))
    elif cmd == "open" and len(a) == 3:
        k = _key(a[1], int(a[2]), {"form": "any"})
        if k not in by:
            doc["messages"].append({"id": k, "to": a[1], "port": int(a[2]), "shape": {"form": "any"}, "limits": {}})
        print("%s: anything may be sent to %s port %s" % (k, a[1], a[2]))
    elif cmd == "limit" and len(a) >= 4 and a[1] in by:
        s = by[a[1]]["shape"]
        body = s.get("body") or {} if s["form"] == "http" else s
        if body.get("form") == "binary" and re.fullmatch(r"\d+(:\d+)?", a[2]):
            at, _, size = a[2].partition(":")
            if int(at) + int(size or 1) > body["length"]:
                sys.exit("%s is past the message's %d bytes" % (a[2], body["length"]))
            place = set(range(int(at), int(at) + int(size or 1)))
            if place & set(body["select"]):
                sys.exit("byte %s says what the message is: it is not a value" % a[2])
            body["varies"] = sorted(set(body["varies"]) | place)      # the administrator says a value goes here, seen to change or not
        elif a[2] not in list(s.get("query") or []) + list(body.get("places") or []) + list(body.get("names") or []):
            sys.exit("%s has no place %r: %s" % (a[1], a[2], describe(by[a[1]])))
        lim = {}
        for x in a[3:]:
            k, _, v = x.partition("=")
            if k not in ("min", "max", "longest", "oneof") or not v:
                sys.exit("a limit is min=N, max=N, longest=N or oneof=A,B: not %r" % x)
            lim[k] = v.split(",") if k == "oneof" else int(v) if k == "longest" else float(v)
        by[a[1]].setdefault("limits", {})[a[2]] = lim
    elif cmd == "select" and len(a) == 4:
        doc.setdefault("select", {})["%d %d" % (int(a[1]), int(a[2]))] = sorted(int(x) for x in a[3].split(","))
        print("binary messages of %s bytes to port %s are told apart by byte %s from the next one learned" % (a[2], a[1], a[3]))
    elif cmd == "remove" and len(a) == 2 and a[1] in by:
        doc["messages"].remove(by[a[1]])
    elif cmd == "enforce" and len(a) == 2:
        if not doc["messages"]:
            sys.exit("the protocol has no messages: nothing would reach the site. Learn and make it first.")
        firewall(a[1], True)
        doc["mode"], doc["lans"] = "enforce", sorted(set(doc.get("lans") or []) | {a[1]})
    elif cmd == "firewall":                           # the node's own start: the rules of a protocol in force
        for lan in (doc.get("lans") or []) if doc["mode"] == "enforce" else []:
            firewall(lan, True)
        return 0
    elif cmd == "off" and len(a) == 2:
        doc["mode"] = "off"
        firewall(a[1], False)
        doc["lans"] = [x for x in doc.get("lans") or [] if x != a[1]]
    elif cmd == "show":
        print("%s, %d messages in the protocol" % (doc["mode"], len(by)))
        L = learned()
        for k, m in sorted(by.items(), key=lambda x: (x[1]["port"], x[1]["to"])):
            print("  %s  %s%s" % (k, describe(m), "; limits %s" % json.dumps(m["limits"], sort_keys=True) if m.get("limits") else ""))
        rest = [k for k, m in L.items() if k not in by and _key("*", m["port"], m["shape"]) not in by]
        print("learned and not in the protocol: %d" % len(rest))
        for k in rest:
            print("  %s  seen %d  %s" % (k, L[k]["seen"], describe(L[k])))
        return 0
    else:
        print(__doc__[__doc__.index("  site_protocol.py learn"):], file=sys.stderr)
        return 2
    _write(FILE, doc)
    print("%s: %s, %d messages" % (FILE, doc["mode"], len(doc["messages"])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
