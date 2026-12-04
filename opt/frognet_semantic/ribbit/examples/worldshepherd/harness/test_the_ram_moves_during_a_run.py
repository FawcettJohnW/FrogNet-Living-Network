#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
"""What a claimant does when the RAM is served from somewhere else while a run is going (John's nodes, 4 Dec 2026):
[WHAT_IT_HOLDS_IS_SAID_AGAIN_A_LOT_AT_A_TIME_V1], [THE_GO_NAMES_WHO_IS_IN_THE_RUN_V1].

    SARA=/path/to/Sara_distclaim python3 test_the_ram_moves_during_a_run.py
"""
import os, subprocess, sys, time, hashlib, json
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [W, W + "/lib", W + "/harness", os.environ.get("SARA", ""), W + "/../../../simulation", W + "/../../../../fdf/src/fdf-source/fdf/lib/python", W + "/../../../core"]
PATHS = ":".join(sys.path[:7])
import ribbit, ribbit_claim_store, race
from ribbit_claim_store import RibbitClaimStore, SERVICE

FAILS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)

# 1. saying it again, against a memory that answers some lots late and some not in their time
class Memory:
    api, where = "/api", "a-memory"
    def __init__(self, unanswered_above): self.unanswered_above, self.lots, self.got = unanswered_above, [], []
    def call(self, method, path, body):
        lines = body.split("\n"); n = len(lines) - 1
        assert path.endswith("?op=again") and json.loads(lines[0]) == {"who": "me"}
        self.lots.append(n)
        if n > self.unanswered_above:
            raise ribbit.RibbitError("a-memory: no reply within the timeout")
        self.got += [json.loads(l)["ticket"] for l in lines[1:]]
        return {"ok": True}
s = RibbitClaimStore.__new__(RibbitClaimStore); s.who, s._again = "me", []
held = [{"ticket": "t%d" % k, "sha": "x", "exp": 9e9, "at": 1.0, "n": k} for k in range(63450)]
m = Memory(unanswered_above=600); sleeps = []; real = time.sleep; time.sleep = sleeps.append
try: s._says_again(m, held)
finally: time.sleep = real
check(m.got == [b["ticket"] for b in held] and m.lots[:4] == [2000, 1000, 500, 500] and max(m.lots[2:]) == 500 and len(sleeps) == 2,
      "63,450 held tickets, a memory that does not answer a lot of more than 600 in its time: every ticket is said once, in order, in lots of %s...; the two lots not answered were said again at half the size after a pause (%s s), no lot that large was made again, and the attach was not started over"
      % (m.lots[:5], sleeps))
m = Memory(unanswered_above=10**9)
class Ended(Memory):
    def call(self, *a): raise ribbit.RibbitError("a-memory: far end closed")
try: s._says_again(Ended(0), held); ended = False
except ribbit.RibbitError: ended = True
check(ended, "a session that has ended while it says them again raises: that attach is done again in the memory that answers next")

# 2. the RAM host replaced under a claimant that holds live and expired tickets
P = 61093
def ram_host(log):
    r = subprocess.Popen([W + "/bin/worldshepherd-ram", "--listen", "127.0.0.1:%d" % P, "--api", "/FawcettInnovations.RINA.ram_interface.php"], stdout=subprocess.DEVNULL, stderr=open(log, "w"))
    time.sleep(1); return r
ram = ram_host("/tmp/moves_ram_a.log")
creator, claimant = RibbitClaimStore("127.0.0.1:%d" % P, name="creator"), RibbitClaimStore("127.0.0.1:%d" % P, name="claimant")
now = time.time()
live, short = ["live-%d" % k for k in range(5000)], ["short-%d" % k for k in range(1000)]
creator.register_many([(t, hashlib.sha256(t.encode()).hexdigest(), now + 300) for t in live] + [(t, hashlib.sha256(t.encode()).hexdigest(), now + 4) for t in short])
given = []
while len(given) < 6000:
    g, _ = claimant.next_tickets(6000 - len(given)); given += g
check(len(claimant.holds(live + short)) == 6000, "before: the claimant holds 5,000 tickets that expire in 300 s and 1,000 that expire in 4 s")
time.sleep(max(0.0, now + 4.5 - time.time()))
ram.kill(); ram.wait(); ram = ram_host("/tmp/moves_ram_b.log")
t0 = time.time()
states = dict(claimant.status_many(live[:3] + short[:3])) if hasattr(claimant, "status_many") else {}
own = [c["bag"].get("own") for c in claimant.in_the_memory(lambda mm: mm.read(SERVICE, "sara")) if c["instance"] == claimant.who]
won = [k for k, v in states.items() if v.get("consumed")]
check(own == [6000] and len(won) == 6, "the RAM host is replaced after the 1,000 have expired: in the new memory the claimant says again all 6,000 it holds, expired or not (a ticket stands consumed by its one winner after its expiry too); its own cell says own=%r, %.1f s after; of three of each asked about, %d stand consumed" % (own, time.time() - t0, len(won)))

# 3. a claimant a go does not name sits that run out
env = dict(os.environ, PYTHONPATH=PATHS)
c = subprocess.Popen([sys.executable, W + "/harness/race.py", "claimant", "127.0.0.1:%d" % P, "--name", "left-out"], env=env, stdout=open("/tmp/moves_claimant.log", "w"), stderr=subprocess.STDOUT)
time.sleep(3)
creator.keep(race.S, "go", "run-x", {"run": "run-x", "store": "memory", "tickets": 10, "now": time.time(), "threads": 0, "offered": 1, "work_ms": 0, "lot": 0, "racers": ["somebody-else"]})
time.sleep(2)
creator.keep(race.S, "go", "end-x", {"end": True})
try: c.wait(10)
except subprocess.TimeoutExpired: c.kill()
log = open("/tmp/moves_claimant.log", errors="replace").read()
check("run run-x is run without this claimant" in log and "result" not in log and "told to end" in log,
      "a claimant the go does not name sits the run out: it claims nothing and writes no result (%s)" % [l[:110] for l in log.splitlines() if "run-x" in l])
ram.kill()
print("RESULT", "PASS" if not FAILS else "FAIL: %d" % len(FAILS), flush=True); os._exit(1 if FAILS else 0)
