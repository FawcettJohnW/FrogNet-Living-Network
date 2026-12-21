#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""
test_per_peer_window_oracle.py -- [THE_SENDER_PACES_ITSELF_V1] the proxy's requests in flight to each peer's daemon.

The proxy's own dispatch (transport_semantic._dispatch_rpc) with a stand-in for the session to each peer: one peer
answers at once, one answers slower than the slow mark. The marks are scaled (slow 0.2 s, fast 0.05 s) so this runs
in seconds; the rule is the one in core/pace.py. Run from the tree root:

    python3 proxy/test_per_peer_window_oracle.py
"""
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from proxy import transport_semantic as T   # noqa: E402

T._pace.SLOW_S, T._pace.FAST_S = 0.2, 0.05
ok = True


def check(cond, what):
    global ok
    print(("PASS  " if cond else "FAIL  ") + what, flush=True)
    ok = ok and bool(cond)


class Peer:
    """the session to one peer's daemon: answers each request after `takes` seconds"""
    def __init__(self, takes):
        self.takes, self.now, self.most, self.lock = takes, 0, 0, threading.Lock()
        self._peer_latency = T._PeerLatency()

    def call(self, packet):
        with self.lock:
            self.now += 1
            self.most = max(self.most, self.now)
        time.sleep(self.takes)
        with self.lock:
            self.now -= 1
        return b"reply"


def load(ip, peer, n):
    """n requests to one peer, each from its own thread, each its own request; returns (answered, refused, seconds)"""
    answered, refused, lock = [0], [0], threading.Lock()

    def one(k):
        try:
            T._dispatch_rpc(ip, ("%s-%d" % (ip, k)).encode(), peer, b"request", "/x")
            with lock:
                answered[0] += 1
        except RuntimeError as e:
            assert "per-target limit" in str(e), e
            with lock:
                refused[0] += 1
    t0 = time.time()
    ts = [threading.Thread(target=one, args=(k,)) for k in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return answered[0], refused[0], time.time() - t0


fast, slow = Peer(0.02), Peer(0.3)
out = {}
a = threading.Thread(target=lambda: out.__setitem__("fast", load("10.0.0.1", fast, 2000)))
b = threading.Thread(target=lambda: out.__setitem__("slow", load("10.0.0.2", slow, 60)))
a.start(); b.start(); a.join(); b.join()
wf, ws = T._get_target_sem("10.0.0.1"), T._get_target_sem("10.0.0.2")
check(wf.window == T._PER_TARGET_MOST and wf.shrank == 0 and out["fast"][:2] == (2000, 0),
      "a peer that answers at once, 2,000 requests wanting it: its window went %d -> %d, never shrank, all %d answered, none refused, in %.1f s"
      % (T._PER_TARGET_MAX, wf.window, out["fast"][0], out["fast"][2]))
check(ws.window == T._PER_TARGET_LEAST and ws.shrank == 3 and ws.grew == 0,
      "a peer slower than the slow mark, at the same time: its window went %d -> %d in %d halvings; %d answered, %d refused as the proxy's back-pressure after waiting 5 s"
      % (T._PER_TARGET_MAX, ws.window, ws.shrank, out["slow"][0], out["slow"][1]))
slow.most = 0
load("10.0.0.2", slow, 12)
check(slow.most <= T._PER_TARGET_LEAST, "after that the slow peer has at most %d of this proxy's requests in flight at once (it was a fixed %d for every peer)" % (slow.most, T._PER_TARGET_MAX))
slow.takes = 0.02
load("10.0.0.2", slow, 3000)
check(ws.window == T._PER_TARGET_MOST, "the slow peer answers at once again: its window came back up, %d -> %d" % (T._PER_TARGET_LEAST, ws.window))

# a peer that refuses at once is not measured: its window is as it began
class Refuses(Peer):
    def call(self, packet):
        raise ConnectionRefusedError("refused")
dead = Refuses(0)
for k in range(40):
    try: T._dispatch_rpc("10.0.0.3", b"d%d" % k, dead, b"request", "/x")
    except Exception: pass
    T._nf_clear_strikes("10.0.0.3") if hasattr(T, "_nf_clear_strikes") else None
    if T._nf_is_marked("10.0.0.3"): break
wd = T._get_target_sem("10.0.0.3")
check(wd.window == T._PER_TARGET_MAX and wd.in_flight == 0, "a peer that refuses at once: nothing is measured, its window stays %d, and nothing is left in flight" % wd.window)

print("RESULT " + ("PASS" if ok else "FAIL"))
sys.exit(0 if ok else 1)
