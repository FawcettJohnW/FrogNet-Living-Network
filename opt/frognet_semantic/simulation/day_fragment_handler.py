#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""Day fragmentation experiment: a Role-message handler, carried by channel_frame.Link.

The existing channel frame supplies the ordered TCP carriage. All experimental
datagrams, feedback, policy changes, and impairments are messages *inside* that
carriage. `configure` is an in-band control message; it starts a new flow under
the new configuration. No kernel packet loss is claimed.

The receiver is a byte-range reassembler. Every fragment carries its real
bytes. The receiver files them using only what the configured numbering puts on
the wire (a byte sequence number, or a packet number and an offset, each modulo
2**sequence_bits), trims whatever overlaps bytes it already holds, and at the
end compares each reassembled message with the sender's SHA-256. The fields
`message`, `index`, `attempt` and `truth` in a fragment are the experiment's
own: the first three key the loss draw, and `truth` is only compared with where
the receiver put the bytes.
"""
from dataclasses import asdict, dataclass
import base64
import hashlib
import json
import random
from collections import namedtuple

POLICIES = ('ip-drop', 'whole-retry', 'datagram-retry', 'datagram-retry-keep',
            'selective-repair', 'reslice-repair', 'overlap-repair')
# In these the fragment is identified by the transport's own sequence number, so the receiver can combine what
# arrives in different attempts. In the others each send of a datagram has a new network identification.
SEQUENCED = ('datagram-retry-keep', 'selective-repair', 'reslice-repair', 'overlap-repair')
NUMBERINGS = ('byte', 'packet-offset')


@dataclass(frozen=True)
class Settings:
    policy: str = 'ip-drop'
    source_mtu: int = 1500
    border_mtu: int = 576
    minimum_size: int = 0
    minimum_layer: str = 'none'  # none, source, border
    sequence_bits: int = 32
    loss: float = 0.02
    seed: int = 7
    numbering: str = 'byte'      # byte, packet-offset (only the SEQUENCED policies use it)
    layer_size: int = 0          # a size every hop of the layer carries; 0 means the layer promises none

    def validate(self):
        if self.policy not in POLICIES:
            raise ValueError('unknown policy')
        if self.numbering not in NUMBERINGS:
            raise ValueError('unknown numbering')
        if self.minimum_layer not in ('none', 'source', 'border'):
            raise ValueError('unknown minimum layer')
        if not 0 <= self.loss < 1 or not 2 <= self.sequence_bits <= 64:
            raise ValueError('invalid loss or sequence width')
        if self.border_mtu < 64 or self.source_mtu < self.border_mtu:
            raise ValueError('invalid MTUs')
        if self.layer_size and not 64 <= self.layer_size <= self.border_mtu:
            raise ValueError('a size the layer guarantees cannot exceed the smallest MTU in it')
        limit = self.border_mtu if self.minimum_layer == 'border' else self.source_mtu
        if not 0 <= self.minimum_size <= limit:
            raise ValueError('minimum size exceeds its layer MTU')
        if self.policy == 'overlap-repair' and self.numbering != 'byte':
            raise ValueError('a retransmission that crosses packet boundaries needs byte numbering')
        if self.policy == 'overlap-repair' and self.minimum_layer != 'none':
            raise ValueError('overlap-repair is not combined with padding')


def encode(kind, **fields):
    return json.dumps({'kind': kind, **fields}, sort_keys=True, separators=(',', ':')).encode()


def decode(data):
    return json.loads(data)


def sequence_bytes(cfg):
    return (cfg.sequence_bits + 7) // 8


def header_bytes(cfg):
    """The experimental data header: 28 bytes, plus the sequence number where the transport's number identifies the
    fragment, plus a 16-bit offset where that number counts packets."""
    if cfg.policy not in SEQUENCED:
        return 28
    return 28 + sequence_bytes(cfg) + (2 if cfg.numbering == 'packet-offset' else 0)


def ack_bytes(cfg):
    return 12 + sequence_bytes(cfg) + (2 if cfg.policy in SEQUENCED and cfg.numbering == 'packet-offset' else 0)


def capacities(cfg):
    """(bytes of data in a source datagram, bytes of data in a fragment past the border)."""
    header = header_bytes(cfg)
    source_mtu = min(cfg.source_mtu, cfg.layer_size) if cfg.layer_size else cfg.source_mtu
    source, border = source_mtu - header, cfg.border_mtu - header
    if source <= 0 or border <= 0:
        raise ValueError('header exceeds MTU')
    return source, border


def sequence_space_bytes(cfg):
    """How many bytes of flow one trip round the sequence space covers."""
    space = 1 << cfg.sequence_bits
    return space * capacities(cfg)[0] if cfg.numbering == 'packet-offset' else space


# useful: message bytes carried.  wire: bytes on the wire.  moff: offset in the message.  dg: source datagram.
# doff, clen: offset and length inside that datagram as emitted (padding included).  more: not its last fragment.
Unit = namedtuple('Unit', 'useful wire moff dg doff clen more')


def layout(payload_size, cfg):
    """Source datagrams are re-fragmented at a smaller border MTU.

    Source minimum pads before the border. Border minimum pads each fragment after splitting. A layer_size makes the
    source build datagrams no larger than the size the layer guarantees, so the border has nothing to divide.
    """
    cfg.validate()
    header = header_bytes(cfg)
    source_capacity, border_capacity = capacities(cfg)
    result = []
    for dg, start in enumerate(range(0, payload_size, source_capacity)):
        useful = min(source_capacity, payload_size - start)
        emitted = max(useful, cfg.minimum_size - header) if cfg.minimum_layer == 'source' else useful
        for part in range(0, emitted, border_capacity):
            content = min(border_capacity, emitted - part)
            useful_content = max(0, min(content, useful - part))
            wire = header + content
            if cfg.minimum_layer == 'border':
                wire = max(wire, cfg.minimum_size)
            result.append(Unit(useful_content, wire, start + part, dg, part, content, part + content < emitted))
    return result


def fragments(payload_size, cfg):
    """(useful bytes, on-wire bytes, byte offset in the message) of each fragment."""
    return [(u.useful, u.wire, u.moff) for u in layout(payload_size, cfg)]


class Flow:
    """What the receiver holds for one configuration: the bytes of each message and where they came from."""
    def __init__(self, cfg, payload_bytes):
        self.cfg = cfg
        self.P = payload_bytes
        self.source_capacity = capacities(cfg)[0]
        self.K = -(-payload_bytes // self.source_capacity)   # source datagrams in a message
        self.M = 1 << cfg.sequence_bits
        self.messages = {}        # message -> [bytearray, sorted disjoint (start, end) ranges held]
        self.complete = set()
        self.abandoned = set()
        self.base = 0             # lowest message neither complete nor given up
        self.datagrams = {}       # network identification -> the fragments held under it
        self.attempts = self.lost = self.wire_bytes = 0
        self.duplicate_bytes = 0          # bytes that arrived for ranges already held
        self.exact_duplicates = 0         # fragments that were entirely already held
        self.partial_overlaps = 0         # fragments that had to be trimmed: part held, part new
        self.conflicting_overlaps = 0     # an overlap whose bytes differed from the bytes already held
        self.max_ranges = 0               # most disjoint ranges held for one message at once
        self.misplaced = 0                # fragments filed somewhere other than where the sender cut them

    # The receiver's reference point: the first byte of the flow it does not hold.
    def next_byte(self):
        store = self.messages.get(self.base)
        held = store[1][0][1] if store and store[1] and store[1][0][0] == 0 else 0
        return self.base * self.P + held

    def _nearest(self, number, reference):
        """The value congruent to `number` modulo the sequence space that is nearest the reference point."""
        delta = (number - reference) % self.M
        if delta >= self.M // 2:
            delta -= self.M
        return reference + delta

    def position(self, msg):
        """Where in the flow this fragment goes, from what is on the wire."""
        if self.cfg.numbering == 'byte':
            return self._nearest(msg['seq'], self.next_byte())
        m, rest = divmod(self.next_byte(), self.P)
        packet = self._nearest(msg['pkt'], m * self.K + rest // self.source_capacity)
        m, k = divmod(packet, self.K)
        return m * self.P + k * self.source_capacity + msg['off']

    def place(self, position, data, truth):
        if position != truth:
            self.misplaced += 1
        while data and position >= 0:
            m, off = divmod(position, self.P)
            piece = data[:self.P - off]
            self._insert(m, off, piece)
            data, position = data[len(piece):], position + len(piece)

    def _insert(self, m, off, data):
        buf, held = self.messages.setdefault(m, [bytearray(self.P), []])
        start, end = off, off + len(data)
        new, at, duplicate, conflict = [], start, 0, False
        for a, b in held:
            lo, hi = max(a, start), min(b, end)
            if lo < hi:
                duplicate += hi - lo
                conflict = conflict or buf[lo:hi] != data[lo - start:hi - start]
                if at < lo:
                    new.append((at, lo))
                at = max(at, hi)
        if at < end:
            new.append((at, end))
        self.duplicate_bytes += duplicate
        self.conflicting_overlaps += conflict            # the bytes held first are kept
        if duplicate == len(data):
            self.exact_duplicates += 1
        elif duplicate:
            self.partial_overlaps += 1
        for a, b in new:
            buf[a:b] = data[a - start:b - start]
        merged = []
        for a, b in sorted(held + new):
            if merged and merged[-1][1] >= a:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        self.messages[m][1] = merged
        self.max_ranges = max(self.max_ranges, len(merged))
        if merged == [(0, self.P)]:
            self.complete.add(m)
            self._advance()

    def _advance(self):
        while self.base in self.complete or self.base in self.abandoned:
            self.base += 1

    def datagram_fragment(self, msg, data):
        """A fragment under a network identification: nothing is delivered until the whole datagram is held under
        that one identification. `tpos` stands for the transport header inside the datagram."""
        held = self.datagrams.setdefault(msg['ident'], {'parts': {}, 'end': None})
        held['parts'][msg['off']] = (msg['length'], data)
        if not msg['more']:
            held['end'] = msg['off'] + msg['length']
        at, joined = 0, b''
        while at in held['parts']:
            length, piece = held['parts'][at]
            at, joined = at + length, joined + piece
        if held['end'] is not None and at == held['end']:
            del self.datagrams[msg['ident']]
            self.place(msg['tpos'], joined, msg['tpos'])

    def orphan_bytes(self):
        return sum(len(piece) for held in self.datagrams.values() for _, piece in held['parts'].values())


class FragmentHandler:
    """Runs on the receiving end of a Link; caller sends the returned message back on it."""
    def __init__(self):
        self.settings = Settings()
        self.flow = Flow(self.settings, 8192)
        self.changes = 0

    def handle(self, raw):
        msg = decode(raw)
        flow = self.flow
        if msg['kind'] == 'configure':
            cfg = Settings(**msg['settings'])
            cfg.validate()
            self.settings = cfg
            self.flow = Flow(cfg, int(msg.get('payload_bytes', 8192)))
            self.changes += 1
            return encode('configured', settings=asdict(cfg))
        if msg['kind'] == 'fragment':
            cfg = self.settings
            i, attempt, message = msg['index'], msg['attempt'], msg['message']
            digest = hashlib.sha256(f'{cfg.seed}:{message}:{i}:{attempt}'.encode()).digest()
            lost = random.Random(int.from_bytes(digest, 'big')).random() < cfg.loss
            flow.attempts += 1
            flow.wire_bytes += msg['wire_bytes']
            if lost:
                flow.lost += 1
            else:
                data = base64.b64decode(msg['data'])
                if cfg.policy in SEQUENCED:
                    flow.place(flow.position(msg), data, msg['truth'])
                else:
                    flow.datagram_fragment(msg, data)
            return encode('ack', message=message, index=i, accepted=not lost, next_byte=flow.next_byte())
        if msg['kind'] == 'abandon':          # the sender gave the message up; do not wait for it
            flow.abandoned.add(msg['message'])
            flow._advance()
            return encode('abandoned', message=msg['message'])
        if msg['kind'] == 'verify':
            store = flow.messages.get(msg['message'])
            if msg['message'] not in flow.complete:
                state = 'incomplete'
            else:
                state = 'ok' if hashlib.sha256(store[0]).hexdigest() == msg['sha256'] else 'corrupt'
            return encode('verified', message=msg['message'], state=state)
        if msg['kind'] == 'status':
            return encode('status', attempts=flow.attempts, lost=flow.lost, wire_bytes=flow.wire_bytes,
                          changes=self.changes, duplicate_bytes=flow.duplicate_bytes,
                          exact_duplicates=flow.exact_duplicates, partial_overlaps=flow.partial_overlaps,
                          conflicting_overlaps=flow.conflicting_overlaps, max_ranges=flow.max_ranges,
                          misplaced=flow.misplaced, orphan_bytes=flow.orphan_bytes())
        raise ValueError('unknown experimental message')
