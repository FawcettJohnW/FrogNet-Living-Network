#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""Day fragmentation experiment: a Role-message handler, carried by channel_frame.Link.

The existing channel frame supplies the ordered TCP carriage. All experimental
datagrams, feedback, policy changes, and impairments are messages *inside* that
carriage. `configure` is an in-band control message; the next data message
uses the new configuration. No kernel packet loss is claimed.
"""
from dataclasses import asdict, dataclass
import hashlib
import json
import random


@dataclass(frozen=True)
class Settings:
    policy: str = 'ip-drop'       # ip-drop, whole-retry, selective-repair, reslice-repair
    source_mtu: int = 1500
    border_mtu: int = 576
    minimum_size: int = 0
    minimum_layer: str = 'none'  # none, source, border
    sequence_bits: int = 32
    loss: float = 0.02
    seed: int = 7

    def validate(self):
        if self.policy not in ('ip-drop', 'whole-retry', 'selective-repair', 'reslice-repair'):
            raise ValueError('unknown policy')
        if self.minimum_layer not in ('none', 'source', 'border'):
            raise ValueError('unknown minimum layer')
        if not 0 <= self.loss < 1 or not 2 <= self.sequence_bits <= 64:
            raise ValueError('invalid loss or sequence width')
        if self.border_mtu < 64 or self.source_mtu < self.border_mtu:
            raise ValueError('invalid MTUs')
        limit = self.border_mtu if self.minimum_layer == 'border' else self.source_mtu
        if not 0 <= self.minimum_size <= limit:
            raise ValueError('minimum size exceeds its layer MTU')


def encode(kind, **fields):
    return json.dumps({'kind': kind, **fields}, sort_keys=True, separators=(',', ':')).encode()


def decode(data):
    return json.loads(data)


class FragmentHandler:
    """Runs on the receiving end of a Link; caller sends returned ACK on it.

    The sequence number is a byte offset modulo 2**sequence_bits. The absolute
    offset is also included as experimental metadata, so wrap can be measured
    rather than silently making reassembly ambiguous. This is not a proposed
    wire format for TS or TP4.
    """
    def __init__(self):
        self.settings = Settings()
        self.received = {}
        self.wire_bytes = 0
        self.lost = 0
        self.attempts = 0
        self.changes = 0

    def handle(self, raw):
        msg = decode(raw)
        if msg['kind'] == 'configure':
            cfg = Settings(**msg['settings'])
            cfg.validate()
            self.settings = cfg
            self.received.clear()
            self.changes += 1
            return encode('configured', settings=asdict(cfg))
        if msg['kind'] == 'fragment':
            cfg = self.settings
            i, attempt, message = msg['index'], msg['attempt'], msg['message']
            digest = hashlib.sha256(f'{cfg.seed}:{message}:{i}:{attempt}'.encode()).digest()
            lost = random.Random(int.from_bytes(digest, 'big')).random() < cfg.loss
            self.attempts += 1
            self.wire_bytes += msg['wire_bytes']
            if lost:
                self.lost += 1
            else:
                self.received.setdefault(message, set()).add(i)
            return encode('ack', message=message, index=i, accepted=not lost,
                          count=len(self.received.get(message, ())))
        if msg['kind'] == 'status':
            return encode('status', attempts=self.attempts, lost=self.lost,
                          wire_bytes=self.wire_bytes, changes=self.changes)
        raise ValueError('unknown experimental message')


def fragments(payload_size, cfg):
    """Source datagrams are re-fragmented at a smaller border MTU.

    Return (useful bytes, on-wire bytes, absolute byte offset). Source minimum
    pads before the border. Border minimum pads each fragment after splitting.
    The experimental data header is 28 bytes plus sequence width for selective
    repair, making header cost an explicit variable.
    """
    cfg.validate()
    header = 28 + ((cfg.sequence_bits + 7) // 8 if cfg.policy in ('selective-repair', 'reslice-repair') else 0)
    source_capacity = cfg.source_mtu - header
    border_capacity = cfg.border_mtu - header
    if source_capacity <= 0 or border_capacity <= 0:
        raise ValueError('header exceeds MTU')
    result = []
    for start in range(0, payload_size, source_capacity):
        useful = min(source_capacity, payload_size - start)
        emitted = max(useful, cfg.minimum_size - header) if cfg.minimum_layer == 'source' else useful
        for part in range(0, emitted, border_capacity):
            content = min(border_capacity, emitted - part)
            useful_content = max(0, min(content, useful - part))
            wire = header + content
            if cfg.minimum_layer == 'border':
                wire = max(wire, cfg.minimum_size)
            result.append((useful_content, wire, start + part))
    return result
