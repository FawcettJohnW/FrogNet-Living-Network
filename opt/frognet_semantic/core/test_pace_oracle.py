#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""
test_pace_oracle.py -- [THE_SENDER_PACES_ITSELF_V1] core/pace.py: a sender's window toward one far end, from the times
of its own calls.

A far end that answers each call after a time this test sets, and senders on their own threads that each enter the
window, make the call and leave. No network: the rule is the thing under test.
"""
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from core import pace as P   # noqa: E402

ok = True


def check(cond, what):
    global ok
    print(("PASS  " if cond else "FAIL  ") + what, flush=True)
    ok = ok and bool(cond)


def run(w, senders, calls_each, answer_s, wait_s=None):
    """`senders` threads, each making `calls_each` calls that the far end answers after answer_s() seconds.
    Returns (most in flight at once, calls refused entry)."""
    most, refused, lock = [0], [0], threading.Lock()

    def sender():
        for _ in range(calls_each):
            t = w.enter(wait_s)
            if t is None:
                with lock:
                    refused[0] += 1
                continue
            with lock:
                most[0] = max(most[0], w.in_flight)
            time.sleep(answer_s())
            w.leave(t)
    ts = [threading.Thread(target=sender) for _ in range(senders)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return most[0], refused[0]


# 1. a fast far end and a sender that wants more than its window: the window grows, and never past its most
w = P.Window("test", "fast", begins=8, most=64, least=2)
most, _ = run(w, senders=100, calls_each=20, answer_s=lambda: 0.002)
check(w.window == 64 and w.grew == 3 and w.shrank == 0 and most <= 64,
      "100 senders, a far end that answers in 2 ms: the window went 8 -> %d in %d doublings, never shrank, and at most %d were in flight" % (w.window, w.grew, most))

# 2. a fast far end and a sender that never fills its window: nothing to grow for
w = P.Window("test", "idle", begins=8, most=64, least=2)
run(w, senders=3, calls_each=60, answer_s=lambda: 0.001)
check(w.window == 8 and w.grew == 0, "3 senders under a window of 8: 180 fast answers and the window stays 8 (it was never full)")

# 3. the far end turns slow: the window halves once for each window it was slow under, down to its least, not past it
P.SLOW_S, P.FAST_S = 0.10, 0.02                       # the marks, scaled so the test runs in seconds
w = P.Window("test", "slow", begins=32, most=64, least=4)
t0 = time.time()
most, _ = run(w, senders=40, calls_each=4, answer_s=lambda: 0.15)
check(w.window == 4 and w.shrank == 3 and w.grew == 0,
      "40 senders, every answer slower than the slow mark: the window went 32 -> %d in %d halvings (one for each window it was slow under), and stopped at its least" % (w.window, w.shrank))

# 4. it turns fast again: the window grows back
slow_until = [0.0]
run(w, senders=40, calls_each=40, answer_s=lambda: 0.001)
check(w.window == 64, "the same far end answers fast again: the window grew back to %d" % w.window)

# 5. a call that entered under the old window does not change the new one
w = P.Window("test", "old", begins=8, most=64, least=1)
olds = [w.enter() for _ in range(8)]
time.sleep(0.12)
w.leave(olds[0])                                       # slow: 8 -> 4
was = w.window
for t in olds[1:]:
    w.leave(t)                                         # seven more, as slow, all entered under the window of 8
check(was == 4 and w.window == 4 and w.shrank == 1, "eight slow calls that all entered under one window halve it once (8 -> %d), not eight times" % w.window)

# 6. a far end that is slow from its first answer (a radio link): it is sent to at the least, and no lower
w = P.Window("test", "radio", begins=8, most=64, least=4)
run(w, senders=8, calls_each=4, answer_s=lambda: 0.2)
check(w.window == 4 and w.shrank == 1, "a far end that takes twice the slow mark every time: the window went 8 -> %d and stayed at its least" % w.window)

# 7. a full window that stays full: the sender is told after its wait, and what it does is its own
w = P.Window("test", "full", begins=2, most=2, least=2)
a, b = w.enter(), w.enter()
t0 = time.time(); c = w.enter(0.2)
check(c is None and 0.18 < time.time() - t0 < 0.5 and w.waited == 1, "a window of 2 with 2 in flight: a third call is told there is no room after its 0.2 s wait")
w.leave(a); c = w.enter(0.2); check(c is not None, "one leaves: the next enters")
w.leave(b); w.leave(c)

# 8. a call that ended without an answer: slow counts, at once does not
w = P.Window("test", "failed", begins=8, most=64, least=1)
t = w.enter(); w.failed(t)
check(w.window == 8 and w.quickest is None, "a call that failed at once (nothing there) measures nothing")
t = w.enter(); time.sleep(0.12); w.failed(t)
check(w.window == 4, "a call that failed after longer than the slow mark (not answered in its time) halves the window")

# 9. a lot at a time (a Role's store)
P.Pace.SLOW_S, P.Pace.FAST_S = 0.10, 0.02
p = P.Pace("test", "lots"); sizes = []
for lot in p.lots(list(range(600))):
    sizes.append(len(lot)); time.sleep(0.001)
check(sizes[:4] == [32, 64, 128, 256], "lots answered fast: 32, 64, 128, 256 ... (%s)" % sizes)
p = P.Pace("test", "lots"); sizes = []
for lot in p.lots(list(range(80))):
    sizes.append(len(lot)); time.sleep(0.12)
check(sizes[:4] == [32, 16, 8, 4], "lots answered slowly: 32, 16, 8, 4 ... (%s)" % sizes)

print("RESULT " + ("PASS" if ok else "FAIL"))
sys.exit(0 if ok else 1)
