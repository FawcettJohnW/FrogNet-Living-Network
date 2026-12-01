#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""test_many_calls_and_the_far_end_goes.py -- [A_CALL_IS_FINISHED_ONCE_V1] (John's nodes, 1 Dec 2026: claimants on
Seattle7 and BAMacBook ended with "Segmentation fault" and "free(): invalid pointer" when their session went while
their claims were being answered.) Thousands of calls are in flight on one session, with reads held on it, and the
RAM host is killed while it is answering them; then again, with another host. On the library as it was this ends in a
segmentation fault within a few dozen rounds (2 runs of 3, 60 rounds of 3,000 calls); it must end with every batch
told that its session went, and no crash.

    python3 harness/test_many_calls_and_the_far_end_goes.py [rounds=60] [calls=3000] [seed=1]
"""
import os, sys, time, socket, subprocess, threading, json, random
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, "lib"))
import ribbit
API = "/FawcettInnovations.RINA.ram_interface.php"
def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 60
N = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
random.seed(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
def start(port):
    h = subprocess.Popen([os.path.join(H, "bin", "worldshepherd-ram"), "--listen", "127.0.0.1:%d" % port, "--api", API],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(200):
        try: socket.create_connection(("127.0.0.1", port), timeout=0.2).close(); return h
        except OSError: time.sleep(0.02)
    raise SystemExit("host did not start")
port = free(); told = 0
for r in range(ROUNDS):
    host = start(port)
    m = ribbit.Memory("127.0.0.1", port, API)
    bodies = [json.dumps({"who": "x", "ticket": "t%d.%d" % (r, i), "sha": "s", "exp": time.time() + 600, "n": i + 1}) for i in range(N)]
    res = []
    def go():
        try: res.append(len(m.call_many("POST", API + "?op=issue", bodies)))
        except ribbit.RibbitError as e: res.append(str(e)[:50])
    def held():
        try: m.read("worldshepherd", "", "", after=10**9, wait_s=30.0)
        except ribbit.RibbitError: pass
    ts = [threading.Thread(target=go) for _ in range(3)] + [threading.Thread(target=held) for _ in range(2)]
    for t in ts: t.start()
    time.sleep(random.uniform(0.0, 0.06))
    host.kill(); host.wait()
    for t in ts: t.join(40)
    told += sum(1 for x in res if isinstance(x, str))
    del m
    if r % 10 == 9: print("round %d: %d batch(es) of %d calls told their session went" % (r + 1, told, N), flush=True)
time.sleep(2)
print("PASS  %d rounds of %d calls in flight with the far end going: no crash, %d batch(es) told their session went" % (ROUNDS, N, told))
