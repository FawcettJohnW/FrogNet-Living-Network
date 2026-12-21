#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# [A_COPY_IS_LET_GO_BY_ONE_THREAD_AT_A_TIME_V1] (Seattle3B, 4 Dec 2026) no network: the store's own _keeps from four threads
#     SARA=/path/to/Sara_distclaim python3 test_copies_kept_by_two_threads.py
import os
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys; sys.path[:0] = [W, W + "/lib", os.environ.get("SARA", ""), W + "/../../../../fdf/src/fdf-source/fdf/lib/python", W + "/../../../core"]
# two threads keeping copies whose tickets are long past their expiry, as the claimant's two threads do
import threading, time
from ribbit_claim_store import RibbitClaimStore
import collections
s = RibbitClaimStore.__new__(RibbitClaimStore); s._mine, s._kept = {}, collections.deque()
errs, done = [], []
def keep(a):                                                  # any thread keeps a copy
    try:
        for k in range(200000):
            s._keeps({"ticket": "t%d" % (k % 50000), "sha": "x", "exp": time.time() - 700, "by": "c", "bn": 1, "n": k, "at": 1.0})
    except Exception as e: errs.append(repr(e))
def let_go():                                                 # one thread lets them go ([NO_THREAD_OF_A_SARA_WAITS_ON_ANOTHER_V1])
    try:
        while not done: s._lets_go()
        s._lets_go()
    except Exception as e: errs.append(repr(e))
g = threading.Thread(target=let_go); g.start()
ts = [threading.Thread(target=keep, args=(i,)) for i in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]
done.append(1); g.join()
print("RESULT", "PASS: 800,000 copies kept by 4 threads and let go by one, no lock, no error; %d left" % len(s._mine) if not errs and not s._mine and not s._kept else "FAIL: %s; %d copies and %d entries left" % (errs[:2], len(s._mine), len(s._kept)))
