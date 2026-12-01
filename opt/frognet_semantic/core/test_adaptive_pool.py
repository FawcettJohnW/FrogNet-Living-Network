#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""core/test_adaptive_pool.py -- core/adaptive_pool.AdaptivePool.   python3 core/test_adaptive_pool.py <the frognet_semantic directory>"""
import sys, threading, time
sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else ".")
from core import adaptive_pool as AP
fails = 0
def check(ok, what):
    global fails
    print(("PASS  " if ok else "FAIL  ") + what, flush=True); fails += not ok
said = []
# 1 work that waits gets a thread each; work that only computes does not
p = AP.AdaptivePool("t-waits", idle_s=1.0, starve_s=0.002, say=said.append)
t = time.monotonic(); fs = [p.submit(time.sleep, 0.5) for _ in range(40)]; [f.result() for f in fs]; took = time.monotonic() - t
check(took < 1.5 and p.counts()["peak"] >= 30, "40 pieces of work that each wait 0.5 s finish in %.2f s on %d threads (one after another: 20 s)" % (took, p.counts()["peak"]))
def spin(n):
    x = 0
    for i in range(n): x += i
    return x
q = AP.AdaptivePool("t-computes", idle_s=1.0, starve_s=0.002, say=said.append)
fs = [q.submit(spin, 20000) for _ in range(2000)]; ok = all(f.result() == spin(20000) for f in fs)
check(ok and q.counts()["peak"] < 200, "2,000 pieces of work that only compute: every result right, on %d thread(s) at most" % q.counts()["peak"])
# 2 a thread with no work for idle_s ends
time.sleep(1.6)
check(p.counts()["threads"] == 0 and q.counts()["threads"] == 0 and p.counts()["retired"] == p.counts()["started"],
      "every thread has ended %.1f s after the last work (idle limit 1 s): %s" % (1.6, p.counts()))
# 3 and work handed in after that starts one again
check(p.submit(lambda: 7).result(timeout=2) == 7 and p.counts()["threads"] == 1, "work handed in afterwards starts a thread again")
# 4 a thread the machine will not start: the work waits and is done by the threads that are running
r = AP.AdaptivePool("t-refused", idle_s=1.0, starve_s=0.002, say=said.append)
r.submit(lambda: 1).result()
real = threading.Thread.start; allowed = {"n": 0}
def refuse(self, *a, **k):
    if self.name.startswith("t-refused_"): raise RuntimeError("can't start new thread")
    return real(self, *a, **k)
threading.Thread.start = refuse
try:
    fs = [r.submit(time.sleep, 0.01) for _ in range(50)]; [f.result(timeout=10) for f in fs]
    c = r.counts()
    check(c["peak"] == 1 and c["not_started"] >= 1 and any("could not be started" in s for s in said),
          "with no new thread to be had, 50 pieces of work are done by the one running; it is said once (%d refusals)" % c["not_started"])
finally:
    threading.Thread.start = real
fs = [r.submit(time.sleep, 0.2) for _ in range(10)]; t = time.monotonic(); [f.result(timeout=10) for f in fs]
check(time.monotonic() - t < 1.0 and r.counts()["peak"] > 1, "and when threads can be started again, they are (%d)" % r.counts()["peak"])
# 5 an exception goes to the work's own future and the thread goes on
def bad(): raise ValueError("this one")
f = p.submit(bad)
check(isinstance(f.exception(timeout=2), ValueError) and p.submit(lambda: 3).result(timeout=2) == 3, "a piece of work that raises gives its error to its own future, and the thread goes on")
print("RESULT", "PASS" if not fails else "FAIL %d" % fails, AP.BUILD)
sys.exit(1 if fails else 0)
