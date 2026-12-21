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
"""[WHAT_COMES_IN_OVER_A_SOCKET_IS_CRACKED_V1]

John Fawcett, 12 Dec 2026: "For things coming in over sockets, you're going to have to crack the thing and see if
it's a supported format (JSON, XML, etc.). If it is, then we can template and compress it. If not, then we still
template it but we do it as a binary object, serialized if necessary." "Our sockets are permanent TCP, so converting
a binary blob to ASCII and sending it in parts is perfectly fine. Encouraged, even."

What a program wrote to a socket, as it was read (a piece), is looked at here, at the end that read it. Three forms:

  json    one or more JSON values. The template is everything that is not a value: the braces, the keys, the
          punctuation, the white space. The values are the strings, numbers, true, false and null that are not keys.
  xml     one well-formed XML document. The template is the tags. The values are the text between tags and the
          attribute values.
  binary  anything else. The template is the first piece of that length seen for that port. The values of a later
          piece of that length are the runs of bytes where it differs.

A template is its parts in order; a piece is rebuilt by putting one value between each two parts (json, xml), or by
writing each run over the template (binary). Rebuilding gives back the bytes that were read, exactly, whatever this
file decided was a value: a wrong decision here costs size, never content.

The far end needs none of this file's cracking: it is sent the template once (core/role_stream.py, LEARN) and after
that the values (VALS), and it only rebuilds.

as_text() / from_text() are the serialisation: a binary object carried inside a message that is text is written as
ASCII (base64), and may be sent in parts.
"""
from __future__ import annotations

import base64
import json
import re
from typing import List, Optional, Tuple

BUILD = "crack-v1-20261212a"

JSON, XML, BINARY = 1, 2, 3
NAME = {JSON: "json", XML: "xml", BINARY: "binary"}
FILL, OVER = 1, 2                                     # how a piece is rebuilt from a template of that form
MODE = {JSON: FILL, XML: FILL, BINARY: OVER}

_WS = b" \t\r\n"
_JSON_TOKEN = re.compile(rb'"(?:[^"\\]|\\.)*"|-?\d[\d.eE+\-]*|true|false|null')
_JSON_DECODER = json.JSONDecoder()
_XML_TAG = re.compile(rb"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<\?.*?\?>|<[^>]*>", re.S)
_XML_ATTR = re.compile(rb"""=\s*(?:"([^"]*)"|'([^']*)')""")


# ---------------------------------------------------------------- numbers and lists on the wire
def put_n(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def get_n(b: bytes, at: int) -> Tuple[int, int]:
    n = shift = 0
    while True:
        c = b[at]
        at += 1
        n |= (c & 0x7F) << shift
        if not c & 0x80:
            return n, at
        shift += 7


def put_list(items: List[bytes]) -> bytes:
    return put_n(len(items)) + b"".join(put_n(len(i)) + i for i in items)


def get_list(b: bytes, at: int) -> Tuple[List[bytes], int]:
    n, at = get_n(b, at)
    out = []
    for _ in range(n):
        k, at = get_n(b, at)
        out.append(b[at:at + k])
        at += k
    return out, at


# ---------------------------------------------------------------- the three forms
def _json(piece: bytes) -> Optional[Tuple[List[bytes], List[bytes]]]:
    head = piece.lstrip(_WS)[:1]
    if head not in (b"{", b"["):
        return None
    try:
        text = piece.decode("utf-8")
        at, n = 0, len(text)
        while at < n:                                 # one value after another, white space between
            while at < n and text[at] in " \t\r\n":
                at += 1
            if at < n:
                _, at = _JSON_DECODER.raw_decode(text, at)
    except (UnicodeDecodeError, ValueError):
        return None
    parts, values, last = [], [], 0
    for m in _JSON_TOKEN.finditer(piece):
        a, b = m.span()
        if piece[a:a + 1] == b'"':
            after = piece[b:b + 16].lstrip(_WS)[:1]
            if after == b":":
                continue                              # a key: part of the template
            a, b = a + 1, b - 1                       # the quotes stay in the template
        parts.append(piece[last:a])
        values.append(piece[a:b])
        last = b
    parts.append(piece[last:])
    return parts, values


def _xml(piece: bytes) -> Optional[Tuple[List[bytes], List[bytes]]]:
    if piece.lstrip(_WS)[:1] != b"<":
        return None
    try:
        from xml.parsers import expat
        p = expat.ParserCreate()
        p.Parse(piece, True)
    except Exception:
        return None
    parts, values, last = [], [], 0

    def value(a: int, b: int) -> None:
        nonlocal last
        parts.append(piece[last:a])
        values.append(piece[a:b])
        last = b
    at = 0
    for m in _XML_TAG.finditer(piece):
        a, b = m.span()
        if a > at and piece[at:a].strip(_WS):         # text between two tags
            value(at, a)
        if piece[a + 1:a + 2] not in (b"!", b"?", b"/"):
            for q in _XML_ATTR.finditer(piece, a, b):
                g = 1 if q.group(1) is not None else 2
                value(q.start(g), q.end(g))
        at = b
    parts.append(piece[last:])
    return parts, values


def crack(piece: bytes) -> Tuple[int, List[bytes], List[bytes]]:
    """(the form, the template's parts, the values). A binary piece is one part and no values: it is its own template."""
    for form, look in ((JSON, _json), (XML, _xml)):
        got = look(piece)
        if got is not None:
            return form, got[0], got[1]
    return BINARY, [piece], []


def fill(parts: List[bytes], values: List[bytes]) -> bytes:
    if len(values) != len(parts) - 1:
        raise ValueError("a template of %d parts takes %d values, not %d" % (len(parts), len(parts) - 1, len(values)))
    out = [parts[0]]
    for v, p in zip(values, parts[1:]):
        out.append(v)
        out.append(p)
    return b"".join(out)


# ---------------------------------------------------------------- binary: where a piece differs from its template
_DIFFERS = re.compile(rb"[^\x00]+(?:\x00{1,3}[^\x00]+)*")      # runs, with up to three equal bytes inside taken along


def runs(template: bytes, piece: bytes) -> Optional[bytes]:
    """The runs of bytes where the piece differs from a template of its length, as bytes for the wire; None when they
    would not be smaller than the piece."""
    n = len(piece)
    x = (int.from_bytes(template, "big") ^ int.from_bytes(piece, "big")).to_bytes(n, "big")
    if x.count(0) * 2 < n:
        return None
    out, at = bytearray(), 0
    for m in _DIFFERS.finditer(x):
        a, b = m.span()
        out += put_n(a - at) + put_n(b - a) + piece[a:b]
        at = b
        if len(out) >= n:
            return None
    return bytes(out)


def over(template: bytes, the_runs: bytes) -> bytes:
    out, at, i, n = bytearray(template), 0, 0, len(the_runs)
    while i < n:
        skip, i = get_n(the_runs, i)
        k, i = get_n(the_runs, i)
        at += skip
        if at + k > len(out) or i + k > n:
            raise ValueError("a run of %d bytes at %d does not fit a template of %d bytes" % (k, at, len(out)))
        out[at:at + k] = the_runs[i:i + k]
        at += k
        i += k
    return bytes(out)


# ---------------------------------------------------------------- a binary object inside a message that is text
PART = 48 * 1024                                      # bytes of the object in one part (a multiple of 3: each part is whole base64)


def as_text(blob: bytes) -> List[str]:
    """The object as ASCII, in parts, in order."""
    return [base64.b64encode(blob[i:i + PART]).decode("ascii") for i in range(0, len(blob), PART)] or [""]


def from_text(parts: List[str]) -> bytes:
    return b"".join(base64.b64decode(p, validate=True) for p in parts)
