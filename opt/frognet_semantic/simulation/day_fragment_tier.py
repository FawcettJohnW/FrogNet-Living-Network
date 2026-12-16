#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""Run Day's fragment experiment over the actual CroakOS channel frame.

Example: python3 simulation/day_fragment_tier.py simulation/day_fragment_runs.json -o results/day_fragments.csv
"""
import argparse
import csv
import json
import queue
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import channel_frame as Frame
from simulation.day_fragment_handler import FragmentHandler, Settings, encode, decode, fragments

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
        result = self.inbox.get(timeout=10)
        if result[0] != ROLE or not result[3]:
            raise RuntimeError('wrong Role or missing reply')
        return decode(result[4])

    def close(self):
        self.a.close()
        self.b.close()


def run(pair, case):
    cfg = Settings(**case['settings'])
    cfg.validate()
    reply = pair.exchange(encode('configure', settings=case['settings']))
    assert reply['kind'] == 'configured'
    payload = int(case.get('payload_bytes', 8192))
    count = int(case.get('messages', 10))
    limit = int(case.get('retry_limit', 100))
    rtt_ms = float(case.get('rtt_ms', 100))
    bandwidth_kbps = float(case.get('bandwidth_kbps', 512))
    if rtt_ms < 0 or bandwidth_kbps <= 0:
        raise ValueError('invalid RTT or bandwidth')
    if min(payload, count, limit) < 1:
        raise ValueError('payload, messages, and retry limit must be positive')
    units = fragments(payload, cfg)
    before = pair.exchange(encode('status'))   # the handler's counts run across configurations
    failed = sent = acks = rounds = boundary_changes = 0
    wire = 0
    start = time.monotonic()
    for m in range(count):
        pending = [(i, *unit) for i, unit in enumerate(units)]
        attempts = {}
        next_id = len(units)
        for n in range(limit):
            rounds += 1
            missing = []
            current = pending if cfg.policy in ('selective-repair', 'reslice-repair') else [(i, *unit) for i, unit in enumerate(units)]
            for i, useful, size, offset in current:
                attempt = attempts.get(i, 0)
                response = pair.exchange(encode('fragment', message=m, index=i, attempt=attempt,
                                                offset=offset, sequence=offset % (1 << cfg.sequence_bits),
                                                useful=useful, wire_bytes=size))
                sent += 1
                wire += size
                acks += 1
                attempts[i] = attempt + 1
                if not response['accepted']:
                    missing.append((i, useful, size, offset))
            if not missing:
                break
            if cfg.policy == 'ip-drop':
                failed += 1
                break
            if cfg.policy == 'reslice-repair':
                pending = []
                header = 28 + (cfg.sequence_bits + 7) // 8
                for i, useful, size, offset in missing:
                    if useful > 1:
                        left = useful // 2
                        for part_useful, part_offset in ((left, offset), (useful-left, offset+left)):
                            part_size = header + part_useful
                            if cfg.minimum_layer == 'border':
                                part_size = max(part_size, cfg.minimum_size)
                            pending.append((next_id, part_useful, part_size, part_offset))
                            next_id += 1
                        boundary_changes += 1
                    else:
                        pending.append((i, useful, size, offset))
            else:
                pending = missing
        else:
            failed += 1
    elapsed = time.monotonic() - start
    status = pair.exchange(encode('status'))
    # One feedback opportunity per round; modeled ACK is a base header plus
    # enough bytes to identify the unit and sequence at this configured width.
    ack_bytes = acks * (12 + (cfg.sequence_bits + 7) // 8)
    modeled_ms = (wire + ack_bytes) * 8 / bandwidth_kbps + rounds * rtt_ms
    useful = (count - failed) * payload
    return dict(name=case['name'], policy=cfg.policy, loss=cfg.loss, source_mtu=cfg.source_mtu,
                border_mtu=cfg.border_mtu, minimum_layer=cfg.minimum_layer,
                minimum_size=cfg.minimum_size, sequence_bits=cfg.sequence_bits,
                payload_bytes=payload, messages=count, delivered=count-failed, failed=failed,
                fragment_attempts=sent, fragment_acks=acks, simulated_wire_bytes=wire,
                modeled_ack_bytes=ack_bytes, rtt_ms=rtt_ms, bandwidth_kbps=bandwidth_kbps,
                modeled_seconds=round(modeled_ms / 1000, 4),
                modeled_goodput_kbps=round(useful * 8 / modeled_ms, 3),
                rounds=rounds, boundary_changes=boundary_changes,
                sequence_wrap_within_message=payload >= 1 << cfg.sequence_bits,
                carrier_seconds=round(elapsed, 4), receiver_drops=status['lost'] - before['lost'])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('plan', type=Path)
    ap.add_argument('-o', '--output', type=Path, required=True)
    args = ap.parse_args()
    plan = json.loads(args.plan.read_text())
    pair = Pair()
    try:
        rows = [run(pair, case) for case in plan['runs']]
    finally:
        pair.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', newline='') as f:
        writer = csv.DictWriter(f, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    for r in rows:
        print(r['name'], r['delivered'], '/', r['messages'], 'delivered;',
              r['simulated_wire_bytes'], 'bytes;', r['fragment_attempts'], 'fragment attempts')
    print(args.output)


if __name__ == '__main__':
    main()
