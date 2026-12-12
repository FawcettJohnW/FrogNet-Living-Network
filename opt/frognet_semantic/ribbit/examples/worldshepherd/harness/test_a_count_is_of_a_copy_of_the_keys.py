#!/usr/bin/env python3
"""[A_COUNT_IS_OF_A_COPY_OF_THE_KEYS_V1] One thread puts tickets in a SARA's own copies and takes them out while another
counts them, as the attach thread does when the memory goes during a race. On 0.43 the counting thread ended with
"dictionary changed size during iteration" (Seattle5, 12 Dec 2026). No RAM is needed: the count is of the store's own."""
import os, sys, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import ribbit_claim_store as rcs

s = object.__new__(rcs.RibbitClaimStore); s._mine = {}
stop = []
def puts():
    n = 0
    while not stop:
        for k in range(2000):
            s._mine.setdefault(("claim", "t%d-%d" % (n, k)), {})
        for k in range(2000):
            s._mine.pop(("claim", "t%d-%d" % (n, k)), None)
        n += 1
t = threading.Thread(target=puts, daemon=True); t.start()
end = time.time() + 5; counts = 0
try:
    while time.time() < end:
        s._how_many("claim"); s._how_many("issue"); counts += 2
except RuntimeError as e:
    print("FAIL: the count ended on: %s" % e); sys.exit(1)
stop.append(1); t.join()
print("PASS: %d counts while another thread put tickets in and took them out; none ended on an error" % counts)
