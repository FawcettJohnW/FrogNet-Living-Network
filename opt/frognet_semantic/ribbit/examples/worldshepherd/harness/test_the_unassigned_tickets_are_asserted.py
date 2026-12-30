#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
"""[THE_TICKET_MANAGER_ASSERTS_ITS_UNASSIGNED_TICKETS_V1] (John Fawcett, 23 Dec 2026): a ticket nobody was assigned is the ticket
manager's. When its RAM is served by another host it asserts those tickets there, and ends.

    SARA=/path/to/Sara_distclaim python3 test_the_unassigned_tickets_are_asserted.py [how many tickets the first case moves [how many are created while it moves five times]]

The RAM hosts here are started, moved and told where the RAM is exactly as fdf-app does it (start, stop(moved=True) and
say_where): a listening socket handed in, a file with the RAM's address, SIGUSR1.
"""
import hashlib, os, signal, socket, subprocess, sys, tempfile, threading, time
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [W, W + "/lib", W + "/harness", os.environ.get("SARA", ""), W + "/../../../simulation", W + "/../../../../fdf/src/fdf-source/fdf/lib/python", W + "/../../../core"]
import ribbit
from ribbit_claim_store import API, RamNotAvailable, RibbitClaimStore

# a participant on a node goes where the platform says the RAM is, and waits there for it. Here a port stands for the RAM's
# name: NOW says which port it is served at, and a connection refused is tried again, as on a node.
NOW, real = {}, ribbit.Memory
class Memory(real):
    def __init__(self, host, port, *a, **k):
        by = time.time() + 15
        while True:
            try: real.__init__(self, host, NOW.get(port, port), *a, **k); return
            except ribbit.RibbitError:
                if time.time() > by: raise
                time.sleep(0.05)
ribbit.Memory = Memory

N = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
RACE = int(sys.argv[2]) if len(sys.argv) > 2 else 200000
T = tempfile.mkdtemp(prefix="unassigned-")
FAILS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)
def sha(t): return hashlib.sha256(t.encode()).hexdigest()
def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

class Ram:
    """one RAM host, as fdf-app starts it"""
    made = 0
    def __init__(self, port):
        Ram.made += 1
        self.port, self.told, self.log = port, "%s/where.%d" % (T, Ram.made), "%s/ram.%d.log" % (T, Ram.made)
        self.ls = socket.socket(); self.ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.ls.bind(("127.0.0.1", port)); self.ls.listen(1024)
        self.p = subprocess.Popen([W + "/bin/worldshepherd-ram", "--listen", "127.0.0.1:%d" % port, "--api", API], pass_fds=(self.ls.fileno(),),
                                  env=dict(os.environ, RIBBIT_LISTEN_FD=str(self.ls.fileno()), RIBBIT_LEAVING=self.told), stdout=open(self.log, "w"), stderr=subprocess.STDOUT)
    def ram_is_at(self, port):
        with open(self.told + ".new", "w") as f: f.write("127.0.0.1:%d\n" % port if port else "\n")
        os.rename(self.told + ".new", self.told)
    def leaves(self, port):
        self.ram_is_at(port); self.p.send_signal(signal.SIGUSR1)
        try: self.ls.shutdown(socket.SHUT_RDWR)
        except OSError: pass                                  # the host has shut it already: it is one socket in both
        self.ls.close()
    def kill(self):
        self.p.kill(); self.p.wait()
        try: self.ls.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.ls.close()
    def done(self, wait=60):
        try: return self.p.wait(wait)
        except subprocess.TimeoutExpired: return None
    def said(self, words): return [l.strip() for l in open(self.log, errors="replace") if words in l]

def at(port, name): return RibbitClaimStore("127.0.0.1:%d" % port, name=name)
def create(who, ids, life=280.0):
    exp = time.time() + life
    who.register_many([(t, sha(t), exp) for t in ids])
def take_all(who, patience=1.0):
    """every ticket to be had, until none has been for `patience` seconds"""
    got, last = [], time.time()
    while time.time() - last < patience:
        g, _ = who.next_tickets(1000)
        if g: got += [t["ticket"] for t in g]; last = time.time()
        else: time.sleep(0.02)
    return got
def once(got, ids): return len(got) == len(set(got)) and set(got) == set(ids)

# 1. the RAM moves with N tickets nobody was assigned, and some held
a, b = free(), free()
A = Ram(a); creator, holder = at(a, "creator"), at(a, "holder")
held = ["held-%d" % k for k in range(2000)]; ids = ["one-%d" % k for k in range(N)]
create(creator, held); g = take_all(holder, 0.3); create(creator, ids)
B = Ram(b); t0 = time.time(); A.leaves(b); rc = A.done(); took = time.time() - t0
taker = at(b, "taker"); got = take_all(taker)
check(once(g, held) and rc == 0 and once(got, ids), "%d unassigned tickets are asserted in the memory that replaces theirs, and each is assigned there once (%d assigned, %d different); the manager that left ended (%s) after %.2f s; the %d that were held are not among them"
      % (N, len(got), len(set(got)), rc, took, len(held)))
again = at(b, "again")
check(take_all(again, 0.3) == [], "and there is none left")
B.kill()

# 2. a split and its merge: two memories, tickets created and claimed on both sides, one manager leaves for the other
a, b = free(), free(); A, B = Ram(a), Ram(b)
ca, cb = at(a, "creator-a"), at(b, "creator-b"); ia, ib = ["a-%d" % k for k in range(20000)], ["b-%d" % k for k in range(20000)]
create(ca, ia); create(cb, ib)
some = [t["ticket"] for t in at(a, "taker-a").next_tickets(500)[0]]
rest = []; take = threading.Thread(target=lambda: rest.extend(take_all(at(b, "taker-b"), 2.0))); take.start(); A.leaves(b); rc = A.done(); take.join()
check(rc == 0 and len(some) > 0 and once(some + rest, ia + ib), "a split and its merge: 20,000 created on each side, %d claimed on the side that ends before it does; the other %d are claimed once each in the memory that stays (%d)" % (len(some), 40000 - len(some), len(rest)))
B.kill()

# 3. five moves while claimants take as fast as they can and creators create
P = free(); ram = Ram(P); store = at(P, "creator"); takers = [at(P, "taker-%d" % k) for k in range(3)]
ids, got, stop, left = [], [[] for _ in takers], threading.Event(), []
def takes(k):
    quiet = None
    while True:
        try: g, _ = takers[k].next_tickets(1000)
        except RamNotAvailable: takers[k].held_until_on_a_memory(); continue
        got[k] += [t["ticket"] for t in g]
        if g: quiet = None
        elif stop.is_set():
            quiet = quiet or time.time()
            if time.time() - quiet > 2: return
        else: time.sleep(0.01)
threads = [threading.Thread(target=takes, args=(k,)) for k in range(3)]
for t in threads: t.start()
def makes():
    for r in range(RACE // 5000):
        lot = ["race-%d-%d" % (r, k) for k in range(5000)]
        ids.extend(lot); exp = time.time() + 280
        while True:                                                          # the RAM went under it: the same registration again
            try: store.register_many([(t, sha(t), exp) for t in lot]); break
            except RamNotAvailable: store.held_until_on_a_memory()
m = threading.Thread(target=makes); m.start()
for _ in range(5):
    time.sleep(max(1.5, RACE / 100000)); ram.leaves(P); left.append(ram); ram = Ram(P)       # served at the same address by another process, as on one machine
m.join(); [x.done() for x in left]; stop.set()
for t in threads: t.join()
every = [t for g in got for t in g]
said = [int(l.split("leaves with ")[1].split()[0]) for x in left for l in x.said("leaves with")]
missing = len(set(ids) - set(every))
check(len(every) == len(set(every)), "five moves under claimants taking as fast as they can: of %d tickets, none is assigned twice (%d assigned; the managers left with %s)" % (len(ids), len(every), said))
if missing:                                                                   # what is known of them, for whoever reads this
    lost = sorted(set(ids) - set(every)); own = store._mine; import collections
    say = collections.Counter((t.rsplit("-", 1)[0], own[("issue", t)].get("in"), own[("issue", t)].get("sent"), str(s_)[:110]) for t, s_ in store.status_many(lost, each=None).items()) if isinstance(store.status_many(lost[:1]), dict) else store.status_many(lost[:3])
    print("      lost:", say, "\n      the creator's memories:", store.memories, flush=True)
check(missing == 0, "and none is lost: %d were assigned to nobody" % missing)
ram.kill()

# 4. the memory they are being asserted in is gone, and another one replaces it
a, b, c = free(), free(), free(); A = Ram(a); creator = at(a, "creator"); ids = ["four-%d" % k for k in range(100000)]; create(creator, ids)
B = Ram(b); tb = at(b, "taker"); A.leaves(b)
gb = []
while not gb: gb += [t["ticket"] for t in tb.next_tickets(1000)[0]]
B.p.send_signal(signal.SIGKILL); C = Ram(c); A.ram_is_at(c); B.kill(); rc = A.done()
gc = take_all(at(c, "taker"))
doubt = A.said("not in another memory yet")
check(rc == 0 and len(gb) > 0 and not set(gb) & set(gc) and len(gc) == len(set(gc)), "the memory they are asserted in is killed under it: %d were assigned there, %d in the memory after it, and none in both; %d are in doubt and nobody is given them (%s)"
      % (len(gb), len(gc), len(ids) - len(gb) - len(gc), doubt[:1]))
C.kill()

# 5. a ticket somebody holds, whichever is said first; and the creator's word made again before the manager's
X = free(); R = Ram(X); m = ribbit.Memory("127.0.0.1", X, API)
def op(name, body, *lines):
    import json
    return m.call("POST", API + "?op=" + name, "\n".join([json.dumps(body)] + [json.dumps(l) for l in lines]))
exp = time.time() + 100
line = lambda t, by="maker", bn=1: {"ticket": t, "sha": sha(t), "exp": exp, "by": by, "bn": bn}
def next_of(who, n):
    t = op("next", {"who": who, "n": n}).get("ticket"); return t and t["ticket"]
op("again", {"who": "h"}, dict(line("h1"), at=time.time(), n=1))
op("unassigned", {"who": "mgr"}, line("h1")); r1 = next_of("x", 1)
op("unassigned", {"who": "mgr"}, line("h2")); op("again", {"who": "h"}, dict(line("h2"), at=time.time(), n=2)); r2 = next_of("x", 2)
check(r1 is None and r2 is None, "a ticket its claimant says it holds is given to nobody, whether the claimant's word or the manager's comes first (%s, %s)" % (r1, r2))
op("issue", dict(line("c1"), who="maker", n=1, again=1)); before = next_of("x", 3); op("unassigned", {"who": "mgr"}, line("c1")); r3 = next_of("x", 4); r4 = next_of("x", 5)
check(before is None and r3 == "c1" and r4 is None, "a ticket its creator said again here is to be had once its manager says nobody was assigned it, once (%s, %s, %s)" % (before, r3, r4))
op("unassigned", {"who": "mgr"}, line("d1")); op("unassigned", {"who": "mgr"}, line("d1")); r5 = [next_of("x", 6), next_of("x", 7)]
check(r5 == ["d1", None], "said twice, it is to be had once (%s)" % r5)
op("unassigned", {"who": "mgr", "again": 1}, line("e1")); r6 = next_of("x", 8)
check(r6 is None, "said to a memory that did not answer before, it is given to nobody (%s)" % r6)
bad = 0
for lines in ([{"ticket": "z"}], [dict(line("z"), exp="soon")]):
    try: bad += 0 if op("unassigned", {"who": "mgr"}, *lines).get("error") else 1
    except ribbit.RibbitError: pass
check(not bad and next_of("x", 9) is None, "a line that lacks a part of a ticket is refused, and nothing of its call is taken")
R.kill()

# 6. nobody serves the RAM until some have expired; then the rest are asserted
a, b = free(), free(); A = Ram(a); creator = at(a, "creator"); short, long_ = ["short-%d" % k for k in range(1500)], ["long-%d" % k for k in range(1500)]
create(creator, short, 3.0); create(creator, long_); A.leaves(None); time.sleep(4); B = Ram(b); A.ram_is_at(b); rc = A.done()
got = take_all(at(b, "taker"))
check(rc == 0 and once(got, long_), "nobody serves the RAM for 4 s: the 1,500 that expired in it are not to be had after, the other 1,500 are, once each (%d)" % len(got))
B.kill()
a = free(); A = Ram(a); create(at(a, "creator"), ["gone-%d" % k for k in range(100)], 3.0); A.leaves(None); t0 = time.time(); rc = A.done(20)
check(rc == 0 and time.time() - t0 < 6, "no RAM is served again: the manager ends when its last ticket has expired (%.1f s, %s)" % (time.time() - t0, rc))

# 7. a claimant that takes nothing from its socket does not keep the manager
a, b = free(), free(); A = Ram(a); creator = at(a, "creator"); create(creator, ["s-%d" % k for k in range(1000)])
stuck = subprocess.Popen([sys.executable, "-c", "import sys,time;sys.path[:0]=%r;from ribbit_claim_store import RibbitClaimStore;s=RibbitClaimStore('127.0.0.1:%d',name='stuck');print('up',flush=True);time.sleep(99)" % (sys.path[:7], a)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
stuck.stdout.readline(); stuck.send_signal(signal.SIGSTOP); B = Ram(b); t0 = time.time(); A.leaves(b); rc = A.done(20); took = time.time() - t0
got = take_all(at(b, "taker"), 0.5); stuck.send_signal(signal.SIGKILL)
check(rc == 0 and took < 6 and len(got) == 1000, "a participant that is stopped does not keep it: it left in %.1f s and its %d tickets are to be had" % (took, len(got)))
B.kill()

# 8. the machine is lost with its memory: its unassigned tickets are lost, and what comes after is right
P = free(); A = Ram(P); creator, holder = at(P, "creator"), at(P, "holder"); create(creator, ["l-%d" % k for k in range(1000)]); g = [t["ticket"] for t in holder.next_tickets(300)[0]]
A.kill(); B = Ram(P); creator.held_until_on_a_memory(); create(creator, ["n-%d" % k for k in range(1000)]); got = take_all(at(P, "taker"))
check(not set(got) & set(g) and len(got) == len(set(got)) and set(got) == {"n-%d" % k for k in range(1000)}, "the serving machine is lost: its unassigned tickets are gone with it, what was held is nobody else's, what is created after is assigned once (%d)" % len(got))
B.kill()
print("logs in", T); print("RESULT", "PASS" if not FAILS else "FAIL: %d" % len(FAILS), flush=True); os._exit(1 if FAILS else 0)
