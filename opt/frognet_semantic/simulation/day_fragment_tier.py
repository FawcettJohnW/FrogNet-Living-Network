#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""Run Day's fragment experiment over the actual CroakOS channel frame.

Example: python3 simulation/day_fragment_tier.py simulation/day_fragment_runs.json -o simulation/results/day_fragment_results.csv
"""
import argparse
import base64
import csv
import hashlib
import itertools
import json
import queue
import random
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import channel_frame as Frame
from simulation.day_fragment_handler import (FragmentHandler, Settings, SEQUENCED, Unit, ack_bytes, capacities,
                                             decode, encode, header_bytes, layout, sequence_space_bytes)

ROLE = 'day-fragment-experiment'


class Pair:
    def __init__(self):
        a, b = socket.socketpair()
        setting = lambda role: {'driver': 'tcp', 'number': 0}
        self.inbox = queue.Queue()
        self.errors = queue.Queue()
        self.receiver = FragmentHandler()
        self.a = Frame.Link(a, ('experiment-sender', 0), True, setting,
                            deliver=lambda *m: self.inbox.put(m), say=lambda s: None)

        def received(role, stream, counter, reply, body):
            try:
                result = self.receiver.handle(body)
                self.b.submit_reply(role, stream, counter, result)
            except Exception as exc:
                self.errors.put(exc)

        self.b = Frame.Link(b, ('experiment-receiver', 0), False, setting,
                            deliver=received, say=lambda s: None)
        for link in (self.a, self.b):
            threading.Thread(target=self._pump, args=(link,), daemon=True).start()

    def _pump(self, link):
        try:
            link.pump()
        except Exception as exc:
            self.errors.put(exc)

    def exchange(self, request):
        if not self.errors.empty():
            raise self.errors.get()
        self.a.submit(ROLE, request)
        for waited in range(30):
            try:
                result = self.inbox.get(timeout=1)
                break
            except queue.Empty:
                if not self.errors.empty():
                    raise self.errors.get()
        else:
            raise RuntimeError('no reply on the channel frame in 30 seconds')
        if result[0] != ROLE or not result[3]:
            raise RuntimeError('wrong Role or missing reply')
        return decode(result[4])

    def close(self):
        self.a.close()
        self.b.close()


class Message:
    """One message in flight: what is still to send, and what the acknowledgements say the receiver holds."""
    def __init__(self, m, cfg, units, payload):
        self.m = m
        self.data = random.Random(f'{cfg.seed}:payload:{m}').randbytes(payload)
        self.original = list(enumerate(units))
        self.pending = list(self.original)
        self.attempts = {}            # unit id -> times sent (keys the loss draw)
        self.datagram_sends = {}      # source datagram -> times sent under a new identification
        self.accepted = set()         # unit ids acknowledged
        self.held = []                # byte ranges of the message acknowledged, for overlap-repair
        self.next_id = len(units)
        self.rounds = 0
        self.state = None             # 'delivered' or 'failed'

    def hold(self, unit):
        merged = []
        for a, b in sorted(self.held + [(unit.moff, unit.moff + unit.useful)]):
            if merged and merged[-1][1] >= a:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        self.held = merged


def run(pair, case):
    cfg = Settings(**case['settings'])
    cfg.validate()
    payload = int(case.get('payload_bytes', 8192))
    count = int(case.get('messages', 10))
    limit = int(case.get('retry_limit', 100))
    window = int(case.get('window', 1))
    rtt_ms = float(case.get('rtt_ms', 100))
    bandwidth_kbps = float(case.get('bandwidth_kbps', 512))
    if rtt_ms < 0 or bandwidth_kbps <= 0:
        raise ValueError('invalid RTT or bandwidth')
    if min(payload, count, limit, window) < 1:
        raise ValueError('payload, messages, retry limit and window must be positive')
    reply = pair.exchange(encode('configure', settings=case['settings'], payload_bytes=payload))
    assert reply['kind'] == 'configured'
    units = layout(payload, cfg)
    header = header_bytes(cfg)
    source_capacity, border_capacity = capacities(cfg)
    packets_per_message = -(-payload // source_capacity)
    space = 1 << cfg.sequence_bits
    sequenced = cfg.policy in SEQUENCED
    failed = sent = acks = rounds = boundary_changes = 0
    wire = 0
    believed = set()

    def send(msg, i, unit):
        nonlocal sent, wire, acks
        attempt = msg.attempts.get(i, 0)
        fields = dict(message=msg.m, index=i, attempt=attempt, wire_bytes=unit.wire,
                      truth=msg.m * payload + unit.moff,
                      data=base64.b64encode(msg.data[unit.moff:unit.moff + unit.useful]).decode())
        if not sequenced:      # a network identification; the transport's position rides inside the datagram
            fields.update(ident=f'{msg.m}.{unit.dg}.{msg.datagram_sends.get(unit.dg, 0)}', off=unit.doff,
                          length=unit.clen, more=unit.more, tpos=msg.m * payload + unit.moff - unit.doff)
        elif cfg.numbering == 'byte':
            fields.update(seq=(msg.m * payload + unit.moff) % space)
        else:
            fields.update(pkt=(msg.m * packets_per_message + unit.dg) % space, off=unit.doff)
        response = pair.exchange(encode('fragment', **fields))
        sent += 1
        wire += unit.wire
        acks += 1
        msg.attempts[i] = attempt + 1
        return response['accepted']

    def after_round(msg, missing):
        """Decide from this round's acknowledgements whether the message is through, and what goes next."""
        nonlocal boundary_changes
        msg.rounds += 1
        if cfg.policy == 'datagram-retry-keep':
            missing = [(i, u) for i, u in msg.original if i not in msg.accepted]
        if cfg.policy == 'overlap-repair':
            done = msg.held == [(0, payload)]
        else:
            done = not missing
        if done:
            msg.state = 'delivered'
        elif cfg.policy == 'ip-drop' or msg.rounds >= limit:
            msg.state = 'failed'
        elif cfg.policy == 'whole-retry':
            msg.pending = list(msg.original)
        elif cfg.policy in ('datagram-retry', 'datagram-retry-keep'):
            again = {u.dg for _, u in missing}
            msg.pending = [(i, u) for i, u in msg.original if u.dg in again]
        elif cfg.policy == 'selective-repair':
            msg.pending = missing
        elif cfg.policy == 'reslice-repair':
            msg.pending = []
            for i, u in missing:
                if u.useful > 1:
                    left = u.useful // 2
                    for part, shift in ((left, 0), (u.useful - left, left)):
                        size = header + part
                        if cfg.minimum_layer == 'border':
                            size = max(size, cfg.minimum_size)
                        msg.pending.append((msg.next_id, Unit(part, size, u.moff + shift, u.dg, u.doff + shift,
                                                              part, True)))
                        msg.next_id += 1
                    boundary_changes += 1
                else:
                    msg.pending.append((i, u))
        else:   # overlap-repair: send one source datagram's worth from the first byte not acknowledged, as TCP does
            hole = msg.held[0][1] if msg.held and msg.held[0][0] == 0 else 0
            end = min(hole + source_capacity, payload)
            datagram = msg.next_id
            msg.pending = []
            for part in range(0, end - hole, border_capacity):
                length = min(border_capacity, end - hole - part)
                msg.pending.append((msg.next_id, Unit(length, header + length, hole + part, datagram, part, length,
                                                      part + length < end - hole)))
                msg.next_id += 1
            boundary_changes += 1
        if not sequenced:
            for dg in {u.dg for _, u in msg.pending}:
                msg.datagram_sends[dg] = msg.datagram_sends.get(dg, 0) + 1

    start = time.monotonic()
    active, following = [], 0
    while following < count or active:
        # The window slides from the oldest message not yet through, so no more than `window` messages of flow are
        # ever outstanding; a message that is through does not make room past that.
        while following < count and (not active or following < active[0].m + window):
            active.append(Message(following, cfg, units, payload))
            following += 1
        rounds += 1
        for msg in active:
            missing = []
            for i, unit in msg.pending:
                if send(msg, i, unit):
                    msg.accepted.add(i)
                    msg.hold(unit)
                else:
                    missing.append((i, unit))
            after_round(msg, missing)
            if msg.state == 'delivered':
                believed.add(msg.m)
            elif msg.state == 'failed':
                failed += 1
                pair.exchange(encode('abandon', message=msg.m))
        active = [msg for msg in active if msg.state is None]
    elapsed = time.monotonic() - start
    # What the receiver actually reassembled, message by message, against the sender's digest.
    verified = wrong = 0
    for m in range(count):
        digest = hashlib.sha256(random.Random(f'{cfg.seed}:payload:{m}').randbytes(payload)).hexdigest()
        state = pair.exchange(encode('verify', message=m, sha256=digest))['state']
        verified += state == 'ok'
        wrong += m in believed and state != 'ok'
    status = pair.exchange(encode('status'))
    assert status['attempts'] == sent and status['wire_bytes'] == wire
    # One feedback opportunity per round; modeled ACK is a base header plus
    # enough bytes to identify the unit and sequence at this configured width.
    modeled_ack_bytes = acks * ack_bytes(cfg)
    modeled_ms = (wire + modeled_ack_bytes) * 8 / bandwidth_kbps + rounds * rtt_ms
    useful = (count - failed) * payload
    wrap_span = sequence_space_bytes(cfg)
    return dict(name=case['name'], policy=cfg.policy, loss=cfg.loss, source_mtu=cfg.source_mtu,
                border_mtu=cfg.border_mtu, minimum_layer=cfg.minimum_layer,
                minimum_size=cfg.minimum_size, sequence_bits=cfg.sequence_bits,
                payload_bytes=payload, messages=count, delivered=count-failed, failed=failed,
                fragment_attempts=sent, fragment_acks=acks, simulated_wire_bytes=wire,
                modeled_ack_bytes=modeled_ack_bytes, rtt_ms=rtt_ms, bandwidth_kbps=bandwidth_kbps,
                modeled_seconds=round(modeled_ms / 1000, 4),
                modeled_goodput_kbps=round(useful * 8 / modeled_ms, 3),
                rounds=rounds, boundary_changes=boundary_changes,
                sequence_wrap_within_message=payload >= wrap_span,
                carrier_seconds=round(elapsed, 4), receiver_drops=status['lost'],
                numbering=cfg.numbering if sequenced else 'datagram-id', layer_size=cfg.layer_size, window=window,
                retry_limit=limit, header_bytes=header, fragments_per_message=len(units),
                receiver_verified=verified, delivered_wrong=wrong,
                wire_bytes_per_useful_byte=round(wire / useful, 4) if useful else '',
                sends_per_delivered_message=round(sent / (count - failed), 3) if count > failed else '',
                duplicate_bytes=status['duplicate_bytes'], exact_duplicates=status['exact_duplicates'],
                partial_overlaps=status['partial_overlaps'],
                conflicting_overlaps=status['conflicting_overlaps'], max_ranges_held=status['max_ranges'],
                orphan_bytes=status['orphan_bytes'], misplaced_fragments=status['misplaced'],
                sequence_space_bytes=wrap_span, flow_wraps=count * payload // wrap_span,
                outstanding_bytes=window * payload)


def cases(plan):
    """The plan's named runs, then its sweep: every variant at every combination of the varied settings."""
    yield from plan.get('runs', ())
    sweep = plan.get('sweep')
    if not sweep:
        return
    base = sweep.get('base', {})
    names = list(sweep.get('vary', {}))
    for variant in sweep['variants']:
        for values in itertools.product(*(sweep['vary'][n] for n in names)):
            case = {**base, **{k: v for k, v in variant.items() if k != 'settings'}}
            case['settings'] = {**base.get('settings', {}), **variant.get('settings', {}), **dict(zip(names, values))}
            case['name'] = '-'.join([variant['name']] + [f'{n}{v}' for n, v in zip(names, values)])
            yield case


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('plan', type=Path)
    ap.add_argument('-o', '--output', type=Path, required=True)
    args = ap.parse_args()
    plan = json.loads(args.plan.read_text())
    pair = Pair()
    rows = []
    try:
        for case in cases(plan):
            r = run(pair, case)
            rows.append(r)
            print(r['name'], r['delivered'], '/', r['messages'], 'delivered;', r['receiver_verified'], 'verified;',
                  r['simulated_wire_bytes'], 'bytes;', r['fragment_attempts'], 'fragment attempts', flush=True)
    finally:
        pair.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', newline='') as f:
        writer = csv.DictWriter(f, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(args.output)


if __name__ == '__main__':
    main()
