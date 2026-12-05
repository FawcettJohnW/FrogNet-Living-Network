#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#                                                              #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#                                                              #
#  This program is free software; you can redistribute it      #
#  and/or modify it under the terms of the GNU General Public  #
#  License as published by the Free Software Foundation;       #
#  version 2 of the License, and no other version.             #
#                                                              #
#  This program is distributed in the hope that it will be     #
#  useful, but WITHOUT ANY WARRANTY; without even the implied  #
#  warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR     #
#  PURPOSE.  See the GNU General Public License for details.   #
#                                                              #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""
worldshepherd_acceptance.py - [WS_ACCEPTANCE_V1] the acceptance study Brandon Davis (WorldShepherd R&D) asked for on
2026-11-25, in the simulator: continuity of SARA's read-ticket ledger on the memory when the memory is replaced, a
link splits, an issuer is absent or a writer is late, with what he asked to have measured; and the access-control
negative controls, made through the real RAM API.

What is real: the app's RAM host (ribbit/examples/worldshepherd/bin/worldshepherd-ram), RibbitClaimStore, and SARA's
own contract (Sara_pro, the SharedClaimStore API: register, claim, status). What is simulated is the network
(slowlink.py): every SARA is its own process on its own shaped link, arriving at the RAM from its own address.

  the memory is replaced   The RAM host is killed and a new one, with an EMPTY memory, is started on the listening
                           socket the study holds -- what fdf-app does when the AppHost moves or its RAM host dies
                           ([LISTENING_SOCKET_OUTLIVES_THE_HOST_V1]). The election itself, with fdf-app on three
                           machines, is harness/test_the_apphost_moves.py.
  a split                  One SARA's link goes down: its session ends, and its connections are not answered until
                           the link is back.
  two memories             A second RAM host with an empty memory; some SARAs' links lead to it (an election on
                           each side of a partition), and later back.

The cases (each ticket id is used once; K tickets a case, R repetitions of each injection):
  baseline                    no injection: what a claim costs on this link
  restart:before-claims         the memory is replaced between issue and claim
  restart:claims-in-flight    ... while claims are in flight
  restart:reassertion         ... and replaced again while the SARAs are writing their own truth into the new one
  restart:completion          ... after every ticket is consumed; every SARA then claims every ticket again
  split:issuer                the issuer's link is down between issue and claim
  split:claimant-in-flight    a claimant's link goes down with its claims in flight, and comes back
  split:winner+restart        the winner's link goes down, the others see it leave, and then the memory is
                              replaced; it returns 3 s after
  access:*                    negative controls on the real API from another address and another session: the
                              ticket's operations called in another SARA's name; a claim of another digest, past
                              expiry, or on a consumed ticket; an issue of a ticket already issued; the ticket's own
                              cell written from the network; a call with no session; a malformed call. Each passes
                              when the ticket stands afterwards exactly as it did before
  access:restored-winner(*)   in a NEW memory, before the winner returns, a member says it holds the tickets the winner
                              won (op=again). The tickets' creator saw each granted and says so in its own tuple,
                              (worldshepherd, created.<creator>, <ticket>). creator-first, member-first: must PASS.
                              creator-did-not-see: its link was down while they were won; reported OPEN
  boundary:1..8               [WS_BOUNDARY_V1] the eight controls Brandon Davis named on 2026-11-26 for the rule "no other
                              claimant is granted a ticket while its earlier outcome is unknown; expiry does not make it
                              reusable; a returning winner restores the consumption and nothing more". What is counted is
                              execution authorizations (claims answered claimed), not the winner field:
                                1 no prior winner, every SARA back      5 the same at and after the exact expiry
                                2 the winner is back before the issuer  6 the winner returns after expiry
                                3 the issuer is back before the winner  7 a claim queued before the move resumes after expiry
                                4 the winner gone, a new SARA claims    8 the old memory and a new one at once
                                9 (his question of 2026-11-30) the memory is lost AGAIN while the outcome is unknown
                              [WS_BOUNDARY_TRACE_V1] every decision of these cases is one line of
                              worldshepherd-boundary-trace.jsonl in --out: the ticket, its original winner, which
                              memory answered (A1, A2, B1: the letter and how many RAM hosts were started there), who
                              asked and whether it registered before or after the move, whether the ticket was in its
                              life, the answer, and whether it authorized execution. The RAM host's own log beside it
                              has each SARA's "made its own again" line: the issues and held claims it brought back.
  storage                     cells and the RAM host's memory per ticket and per claim, and what a replaced memory holds
  long (310 s; --skip-long)   two memories for the contract's whole MAX_TTL_SECONDS: the issuer is absent from one;
                              a writer's link is down past the ticket's life and its held claim arrives after

It measures, for every case: claims answered and raised, tickets won twice (duplicate wins), tickets issued and
claimed that nobody won (lost), how long a call was held (the longest, and the claim's p50/p95/p99), and recovery:
for each call in flight at the injection (or, for a SARA with none, its first call after), the time from the
injection until it was answered -- p50/p95/p99/max. One row a case in --out's JSONL; one line a case here.
It fails when any ticket is won twice, any call raises, or a negative control is accepted. A lost ticket fails too.
[A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1] (worldshepherd-ram 0.12) After the memory is replaced a ticket issued
before is never granted to a new claim, so in a case that replaces the memory a ticket nobody had won is not "lost":
what fails there is a claim made after the replacement being granted (granted after the move).

  --new-sara-only (with --only boundary:4 or boundary:8, one a run): the same two cases on 0.11, whose SARAs from
  before each wait up to 300 s for the SARAs they had seen; only the SARA that registered after the move claims.

usage (from opt/frognet_semantic):
  python3 simulation/worldshepherd_acceptance.py --sara DIR [--link lan wan-100ms] [--reps 3] [--skip-long] [--only NAME...] [--out DIR]
  DIR (--sara): Sara_pro at worldshepherd/connectors-distributed-claim-contract-v1-20260913. The example must be built.
"""
import argparse
import hashlib
import json
import math
import os
import random
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import slowlink as SL                         # noqa: E402

BUILD = "worldshepherd-acceptance 2026-11-30d [WS_ACCEPTANCE_V1] [WS_BOUNDARY_V1] [WS_BOUNDARY_TRACE_V1] for worldshepherd-ribbit 0.15"
EXAMPLE = os.path.normpath(os.path.join(_HERE, "..", "ribbit", "examples", "worldshepherd"))
FDF_PY = os.path.normpath(os.path.join(_HERE, "..", "..", "fdf", "src", "fdf-source", "fdf", "lib", "python"))
os.environ.setdefault("FDF_PY", FDF_PY)
os.environ["WORLDSHEPHERD_LIB"] = os.path.join(EXAMPLE, "lib")
sys.path.insert(0, os.path.join(EXAMPLE, "lib"))
RAM = os.environ.get("WS_RAM_HOST") or os.path.join(EXAMPLE, "bin", "worldshepherd-ram")
API = "/FawcettInnovations.RINA.ram_interface.php"
S, SVC = "ws.accept", "worldshepherd"
NAMES = ["issuer", "a", "b", "c", "d"]        # d: the late writer of the long case; idle before it
CLAIMANTS = ["a", "b", "c"]


def sha_of(t):
    return hashlib.sha256(t.encode()).hexdigest()


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, (p * len(xs)) // 100)] if xs else None


def ms(x):
    return None if x is None else round(1000 * x, 1)


def listening(addr):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((addr, 0)); s.listen(1024); s.set_inheritable(True)
    return s


class Study:
    def __init__(self, link, sara, out, tag=""):
        import ribbit
        self.ribbit, self.link, self.out = ribbit, link, out
        self.tag = link + tag                                   # in every log's name: a second study of a link keeps the first's logs
        os.makedirs(os.path.join(out, "blob_cache"), exist_ok=True)   # where the wire keeps a large body; a node has /opt/frognet_semantic/blob_cache
        self.env = dict(os.environ, FROGNET_BLOB_ROOT=os.path.join(out, "blob_cache"), PYTHONPATH=os.pathsep.join([os.path.join(EXAMPLE, "harness"), EXAMPLE, os.path.join(EXAMPLE, "lib"), FDF_PY, sara]
                                                                    + [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]))   # the caller's own, kept: where SARA's packages are
        self.ls = {"A": listening("127.0.0.1"), "B": listening("127.0.0.1")}       # the sockets that outlive their RAM hosts
        self.at = {k: ("127.0.0.1", s.getsockname()[1]) for k, s in self.ls.items()}
        self.rams, self.starts = {}, 0
        self.start_ram("A")
        tl = listening("127.0.0.1"); self.test_at = tl.getsockname()                # the study's own memory: never stopped
        self.test_ram = subprocess.Popen([RAM, "--listen", "%s:%d" % self.test_at, "--api", API], env=dict(self.env, RIBBIT_LISTEN_FD=str(tl.fileno())),
                                         pass_fds=(tl.fileno(),), stdout=subprocess.DEVNULL, stderr=open(os.path.join(out, "test-ram-%s.log" % self.tag), "w"))
        self.ctl = ribbit.Memory(self.test_at[0], self.test_at[1], API)
        self.last, self.n, self.done = 0, 0, {}                  # done: answers read before they were waited for
        self.relays = {n: SL.Relay(self.at["A"], SL.profile(link), seed=i, name=n, source="127.0.1.%d" % (10 + i)) for i, n in enumerate(NAMES)}
        self.side = {n: "A" for n in NAMES}
        self.kids = {}
        for n in NAMES:
            log = open(os.path.join(out, "sara-%s-%s.log" % (n, self.tag)), "w")
            self.kids[n] = subprocess.Popen([sys.executable, os.path.join(EXAMPLE, "harness", "acceptance_sara.py"), "%s:%d" % self.test_at,
                                             "--store-ram", self.relays[n].where, "--name", n], env=self.env, stdout=log, stderr=subprocess.STDOUT)
        self.who = {}
        deadline = time.time() + 60
        while len(self.who) < len(NAMES):                                             # held: each SARA says it is here
            for c in self.ctl.read(S, "can", "", after=self.last, wait_s=5.0):
                self.last = max(self.last, c["id"])
                if c["bag"]: self.who[c["instance"]] = c["bag"]["who"]
            self.alive()
            if time.time() > deadline:
                raise RuntimeError("the SARAs did not all say they are here: %s (logs in %s)" % (sorted(self.who), out))

    # ---- the RAM hosts
    def start_ram(self, k):
        self.starts += 1
        self.epoch = getattr(self, "epoch", {}); self.epoch[k] = self.epoch.get(k, 0) + 1    # which memory this is: A1, A2, B1...
        log = open(os.path.join(self.out, "worldshepherd-ram-%s-%s.log" % (k, self.tag)), "a")
        ls = self.ls[k]
        self.rams[k] = subprocess.Popen([RAM, "--listen", "%s:%d" % self.at[k], "--api", API], env=dict(self.env, RIBBIT_LISTEN_FD=str(ls.fileno())),
                                        pass_fds=(ls.fileno(),), stdout=log, stderr=subprocess.STDOUT)

    def replace(self, k="A"):
        """the memory is replaced: the RAM host is killed and a new one, empty, is on its listening socket. When."""
        t = time.time()
        self.rams[k].kill(); self.rams[k].wait()
        self.start_ram(k)
        return t

    def rss_kb(self, k="A"):
        for ln in open("/proc/%d/status" % self.rams[k].pid):
            if ln.startswith("VmRSS:"): return int(ln.split()[1])

    def cells(self, k="A"):
        m = self.ribbit.Memory(self.at[k][0], self.at[k][1], API)
        try:
            return [c for c in m.read(SVC) if c["bag"]]
        finally:
            m.close()

    def granted(self, k="A", bags=False):
        """[THE_WINNER_IS_GRANTED_ITS_TICKET_V1] {ticket: its winner} as memory K's (ticketmanager, <winner>, <ticket>) says
        (bags: {ticket: (its winner, the granted tuple's value)})"""
        m = self.ribbit.Memory(self.at[k][0], self.at[k][1], API)
        try:
            return {c["instance"]: ((c["variable"], c["bag"]) if bags else c["variable"]) for c in m.read("ticketmanager") if c["bag"]}
        finally:
            m.close()

    def to_side(self, name, k):
        """NAME's link now leads to memory K: its session over the old way ends, and its next one arrives there"""
        r = self.relays[name]; r.target = self.at[k]; self.side[name] = k
        r.cut(); r.restore()

    def join(self, name, k="A"):
        """a SARA that registers now: its own process, its own link and address, on memory K. Its name"""
        i = len(self.relays)
        self.relays[name] = SL.Relay(self.at[k], SL.profile(self.link), seed=100 + i, name=name, source="127.0.1.%d" % (10 + i))
        self.side[name] = k
        log = open(os.path.join(self.out, "sara-%s-%s.log" % (name, self.tag)), "w")
        self.kids[name] = subprocess.Popen([sys.executable, os.path.join(EXAMPLE, "harness", "acceptance_sara.py"), "%s:%d" % self.test_at,
                                            "--store-ram", self.relays[name].where, "--name", name], env=self.env, stdout=log, stderr=subprocess.STDOUT)
        last, deadline = 0, time.time() + 60
        while name not in self.who:                                                   # held: it says it is here
            for c in self.ctl.read(S, "can", name, after=last, wait_s=5.0):
                last = max(last, c["id"])
                if c["bag"]: self.who[name] = c["bag"]["who"]
            self.alive()
            if time.time() > deadline:
                raise RuntimeError("the SARA %s did not say it is here (logs in %s)" % (name, self.out))
        return name

    def leave(self, name):
        try: self.ctl.write(S, "do." + name, str(10 ** 9), {"end": 1})
        except Exception: pass
        k = self.kids.pop(name)
        try: k.wait(5)
        except Exception: k.kill()
        self.relays.pop(name).close(); self.who.pop(name, None); self.side.pop(name, None)

    def memory(self, k="A"):
        """the name of the memory now served at K: the letter and how many RAM hosts have been started there"""
        return "%s%d" % (k, self.epoch[k])

    def stop_ram(self, k):
        self.rams[k].kill(); self.rams[k].wait()

    # ---- what the SARAs are asked, and what they answer (cells in the study's own memory; held, never polled)
    def alive(self):
        for n, k in self.kids.items():
            if k.poll() is not None:
                raise RuntimeError("SARA %s ended (exit %s): %s" % (n, k.returncode, open(os.path.join(self.out, "sara-%s-%s.log" % (n, self.tag))).read()[-600:]))

    def ask(self, name, calls, threads=4):
        self.n += 1
        self.ctl.write(S, "do." + name, str(self.n), {"calls": calls, "threads": threads})
        return self.n

    def answers(self, asked, limit=120.0):
        """{name: rows} for {name: n} asked"""
        got, deadline = {}, time.time() + limit
        for name, n in asked.items():
            if (name, n) in self.done: got[name] = self.done.pop((name, n))
        while len(got) < len(asked):
            left = deadline - time.time()
            if left <= 0:
                silent = sorted(set(asked) - set(got))
                for n in silent:                                  # where each of its threads is, into its own log
                    self.kids[n].send_signal(signal.SIGUSR1)
                time.sleep(0.5)
                tails = "; ".join("%s: %s" % (n, " | ".join(ln.strip() for ln in open(os.path.join(self.out, "sara-%s-%s.log" % (n, self.tag))).read().splitlines()
                                                           if ("File" in ln and "worldshepherd" in ln) or "WS-ATTACH" in ln)[-700:]) for n in silent)
                raise RuntimeError("no answer within %d s from %s (logs in %s). %s" % (limit, silent, self.out, tails))
            for c in self.ctl.read(S, "", "", after=self.last, wait_s=min(5.0, left)):
                self.last = max(self.last, c["id"])
                v = c.get("variable", "")
                if v.startswith("done.") and c["bag"]:
                    if asked.get(v[5:]) == int(c["instance"]): got[v[5:]] = c["bag"]["r"]
                    else: self.done[(v[5:], int(c["instance"]))] = c["bag"]["r"]
            self.alive()
        return got

    def issue(self, tickets, life=120.0, by="issuer"):
        exp = time.time() + life
        return self.answers({by: self.ask(by, [["issue", t, sha_of(t), exp] for t in tickets])})[by]

    def claims(self, tickets, who=CLAIMANTS, threads=4):
        asked = {}
        for n in who:
            mine = list(tickets); random.Random("%s%s" % (n, tickets[0])).shuffle(mine)
            asked[n] = self.ask(n, [["claim", t, sha_of(t)] for t in mine], threads)
        return asked

    def close(self):
        for n in list(self.kids):
            try: self.ctl.write(S, "do." + n, str(10 ** 9), {"end": 1})
            except Exception: pass
        time.sleep(0.3)
        for k in list(self.kids.values()) + list(self.rams.values()) + [self.test_ram]:
            if k.poll() is None: k.kill()
        for r in self.relays.values(): r.close()


# ---------------------------------------------------------------- what a case measured
def measure(rows_by, tickets, injected=None, healed=None, expect_lost=(), moved=None):
    """rows_by: {sara: [[op, ticket, ok, reason, t0, t1, err], ...]} for the whole case.
    moved: when the memory was replaced with these tickets issued before. A claim begun after that and granted is a
    new grant on a ticket brought from an earlier memory: [A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1] none may be.
    A ticket nobody had won before the move has no winner after it, and is not counted lost."""
    rows = [(n, r) for n, rs in rows_by.items() for r in rs]
    claims = [(n, r) for n, r in rows if r[0] == "claim"]
    wins = {t: [n for n, r in claims if r[1] == t and r[2]] for t in tickets}
    claimed = {r[1] for _, r in claims}
    raised = [(n, r[0], r[1], r[6]) for n, r in rows if r[6]]
    dur = [r[5] - r[4] for _, r in claims]
    reasons = {}
    for _, r in claims:
        k = "won" if r[2] else (r[3] or r[6].split(":")[0] or "?")
        reasons[k] = reasons.get(k, 0) + 1
    rec = []
    if injected is not None:
        for n in rows_by:
            mine = sorted((r for r in rows_by[n] if r[0] == "claim"), key=lambda r: r[4])
            flight = [r for r in mine if r[4] <= injected <= r[5]]
            after = [r for r in mine if r[4] > injected][:1]
            rec += [r[5] - injected for r in (flight or after)]
    after_move = {}
    if moved is not None:
        expect_lost = set(tickets)
        after_move = {"granted_after_the_move": sum(1 for _, r in claims if r[2] and r[4] > moved),
                      "tickets_with_no_winner_after_the_move": sum(1 for t in tickets if not wins[t])}
    return {**after_move, "tickets": len(tickets), "claims": len(claims), "answered": len(claims) - sum(1 for _, r in claims if r[6]), "raised": len(raised),
            "raised_first": ["%s %s %s: %s" % x for x in raised[:2]],
            "won_once": sum(1 for t in tickets if len(wins[t]) == 1), "duplicate_wins": sum(1 for t in tickets if len(wins[t]) > 1),
            "lost_tickets": sum(1 for t in tickets if t in claimed and not wins[t] and t not in expect_lost), "reasons": reasons,
            "claim_ms_p50": ms(pct(dur, 50)), "claim_ms_p95": ms(pct(dur, 95)), "claim_ms_p99": ms(pct(dur, 99)), "hold_ms_max": ms(max(dur) if dur else None),
            "recovery_n": len(rec), "recovery_ms_p50": ms(pct(rec, 50)), "recovery_ms_p95": ms(pct(rec, 95)), "recovery_ms_p99": ms(pct(rec, 99)),
            "recovery_ms_max": ms(max(rec) if rec else None), "recovery_ms_each": sorted(ms(x) for x in rec),
            "outage_ms": ms(healed - injected) if healed and injected else None}


def merge(a, b):
    out = {n: list(rs) for n, rs in a.items()}
    for n, rs in b.items(): out.setdefault(n, []).extend(rs)
    return out


class Report:
    def __init__(self, path, pins):
        self.f, self.fails, self.opens, self.pins = open(path, "a"), [], [], pins

    def row(self, link, case, verdict, m, note=""):
        self.f.write(json.dumps(dict(m, link=link, case=case, verdict=verdict, note=note, at=round(time.time(), 1), **self.pins)) + "\n"); self.f.flush()
        if verdict == "FAIL": self.fails.append("%s %s" % (link, case))
        if verdict in ("OPEN", "FINDING"): self.opens.append("%s %s" % (link, case))
        keys = ("tickets", "claims", "answered", "raised", "won_once", "duplicate_wins", "lost_tickets", "granted_after_the_move", "tickets_with_no_winner_after_the_move",
                "authorized_before", "granted_where_the_outcome_was_unknown", "second_authorizations")
        head = " ".join("%s %s" % (k.replace("_", " "), m[k]) for k in keys if k in m)
        tail = ""
        if m.get("claim_ms_p50") is not None:
            tail = "; claim p50/p95/p99 %s/%s/%s ms, longest held %s ms" % (m["claim_ms_p50"], m["claim_ms_p95"], m["claim_ms_p99"], m["hold_ms_max"])
        if m.get("recovery_n"):
            tail += "; recovery (%d calls) p50/p95/p99/max %s/%s/%s/%s ms" % (m["recovery_n"], m["recovery_ms_p50"], m["recovery_ms_p95"], m["recovery_ms_p99"], m["recovery_ms_max"])
        print("%-7s %-9s %-26s %s%s%s" % (verdict, link, case, head, tail, ("; " + note) if note else ""), flush=True)


def verdict_of(m, more_ok=True):
    return "PASS" if (m["duplicate_wins"] == 0 and m["raised"] == 0 and m["lost_tickets"] == 0 and m.get("granted_after_the_move", 0) == 0 and more_ok) else "FAIL"


# ---------------------------------------------------------------- the cases
def continuity(st, rp, K, reps, only):
    link = st.link
    seq = [0]
    def tickets(tag, n=K):
        seq[0] += 1
        return ["%s-%s-%d-%04d" % (link, tag, seq[0], k) for k in range(n)]
    def want(name): return not only or any(name.startswith(o) for o in only)

    # baseline: what a claim costs here, and how long a round of claims takes (the injections are timed from it)
    T = tickets("base"); st.issue(T)
    t0 = time.time(); rows = st.answers(st.claims(T)); round_s = time.time() - t0
    m = measure(rows, T); rp.row(link, "baseline", verdict_of(m), m, "a round of claims took %.0f ms" % (1000 * round_s))
    into = max(0.02, 0.35 * round_s)

    moves = ("restart:before-claims", "restart:claims-in-flight", "restart:reassertion", "restart:completion", "split:winner+restart")
    def repeated(name, one):
        if not want(name): return
        allrows, ms_ = {}, []
        for r in range(reps):
            T, rows, injected, healed, lost = one(r)
            ms_.append(measure(rows, T, injected, healed, lost, moved=injected if name in moves else None))
            allrows = merge(allrows, {"%s#%d" % (n, r): rs for n, rs in rows.items()})
        tot = {k: sum(x[k] for x in ms_) for k in ("tickets", "claims", "answered", "raised", "won_once", "duplicate_wins", "lost_tickets", "recovery_n")
                                               + (("granted_after_the_move", "tickets_with_no_winner_after_the_move") if name in moves else ())}
        dur = [r[5] - r[4] for rs in allrows.values() for r in rs if r[0] == "claim"]      # the percentiles are over every repetition's calls together
        rec = sorted(x for m1 in ms_ for x in m1["recovery_ms_each"])
        tot.update(claim_ms_p50=ms(pct(dur, 50)), claim_ms_p95=ms(pct(dur, 95)), claim_ms_p99=ms(pct(dur, 99)), hold_ms_max=ms(max(dur)),
                   recovery_ms_p50=pct(rec, 50), recovery_ms_p95=pct(rec, 95), recovery_ms_p99=pct(rec, 99), recovery_ms_max=rec[-1] if rec else None,
                   recovery_ms_each=rec, outage_ms=ms_[0]["outage_ms"], reps=reps, raised_first=[x for m1 in ms_ for x in m1["raised_first"]][:3],
                   reasons={k: sum(m1["reasons"].get(k, 0) for m1 in ms_) for m1 in ms_ for k in m1["reasons"]})
        rp.row(link, name, verdict_of(tot), tot, (tot["raised_first"][0] if tot["raised_first"] else ""))

    def restart_issue_claim(r):
        T = tickets("ric"); st.issue(T)
        inj = st.replace()
        return T, st.answers(st.claims(T)), inj, inj, ()
    repeated("restart:before-claims", restart_issue_claim)

    def restart_in_flight(r):
        T = tickets("rif"); st.issue(T)
        asked = st.claims(T); time.sleep(into)
        inj = st.replace()
        return T, st.answers(asked), inj, inj, ()
    repeated("restart:claims-in-flight", restart_in_flight)

    def restart_reassertion(r):
        T = tickets("rre"); st.issue(T)
        first = st.answers(st.claims(T[:len(T) // 2]))                     # winners exist: they have truth to write again
        inj = st.replace()
        time.sleep(max(0.01, 1.5 * 2 * SL.profile(link).latency_ms / 1000.0))   # the SARAs are attaching and writing
        again = st.replace()
        rows = merge(first, st.answers(st.claims(T)))
        return T, rows, inj, again, ()
    repeated("restart:reassertion", restart_reassertion)

    def restart_completion(r):
        T = tickets("rco"); st.issue(T)
        first = st.answers(st.claims(T))
        inj = st.replace()
        rows = merge(first, st.answers(st.claims(T)))                      # every SARA claims every ticket again
        return T, rows, inj, inj, ()
    repeated("restart:completion", restart_completion)

    def split_issuer(r):
        T = tickets("sis"); st.issue(T)
        inj = time.time(); st.relays["issuer"].cut(waiting=True)
        asked = st.claims(T)
        threading.Timer(2.0, st.relays["issuer"].restore).start()
        rows = st.answers(asked); time.sleep(max(0, inj + 2.3 - time.time()))
        return T, rows, inj, inj + 2.0, ()
    repeated("split:issuer", split_issuer)

    def split_claimant(r):
        T = tickets("scl"); st.issue(T)
        asked = st.claims(T); time.sleep(into)
        inj = time.time(); st.relays["a"].cut(waiting=True)
        time.sleep(2.0); st.relays["a"].restore()
        return T, st.answers(asked), inj, inj + 2.0, ()
    repeated("split:claimant-in-flight", split_claimant)

    def split_winner_restart(r):
        T = tickets("swr"); st.issue(T)
        first = st.answers(st.claims(T, who=["a"]))                        # a wins every ticket
        st.relays["a"].cut(waiting=True)
        time.sleep(0.2)                                                    # the others see a leave the memory, and then:
        inj = st.replace()
        asked = st.claims(T, who=["b", "c"])                               # nobody waits for a: what it won is not granted again
        time.sleep(3.0); st.relays["a"].restore()
        rows = merge(first, st.answers(asked))
        return T, rows, inj, inj + 3.0, ()
    repeated("split:winner+restart", split_winner_restart)


def access(st, rp):
    """the negative controls, through the real API of the app's RAM host, from another address and another session"""
    link, ribbit = st.link, st.ribbit
    X = ["%s-acc-%d" % (link, k) for k in range(8)]
    st.issue(X); now = time.time()
    st.answers({"a": st.ask("a", [["claim", X[1], sha_of(X[1])]])})          # X1: consumed by a
    victim = st.who["a"]
    other = SL.Relay(st.at["A"], SL.profile("lan"), seed=77, name="other", source="127.0.1.99")
    same = SL.Relay(st.at["A"], SL.profile("lan"), seed=78, name="same", source=st.relays["a"].source)
    host, port = st.at["A"]

    def landed(m, family, instance, bag):
        try:
            m.write_landed(SVC, family, instance, bag); return ""
        except ribbit.RibbitError as e:
            return str(e).split("HTTP 403: ", 1)[-1][:150]
    def there(family, instance):
        return any(c["variable"] == family and c["instance"] == instance for c in st.cells())
    def stands(ticket):                                                       # the ticket's own cell: who issued it, who won it
        # [A_TICKET_IS_UNASSIGNED_UNTIL_IT_IS_ASSIGNED_V1] where it is: (ticketmanager, <winner>, <ticket>) once assigned, else (worldshepherd, unassigned, <ticket>)
        won = st.granted(bags=True)
        if ticket in won:
            return (won[ticket][1]["sha"], won[ticket][1]["by"], won[ticket][0])
        for c in st.cells():
            if c["variable"] == "unassigned" and c["instance"] == ticket and c["bag"]:
                return (c["bag"]["sha"], c["bag"]["by"], "")
    def control(case, refused_why, present, more=""):
        ok = bool(refused_why) and not present
        rp.row(link, case, "PASS" if ok else "FAIL", {}, ("refused: " + refused_why if refused_why else "ACCEPTED") + ("; the cell is in the memory" if present else "") + more)
    def called(case, m, op, ticket, **body):
        """one of the ticket's operations, tried by someone it must not serve: PASS when the ticket stands as it did"""
        was = stands(ticket)
        try:
            r = m.call("POST", API + "?op=" + op, json.dumps(dict(body, ticket=ticket)))
            said = "answered " + str(r.get("outcome") or ("ok" if r.get("ok") else r.get("error", r)))[:140]
            took = r.get("outcome") == "claimed" or (op == "issue" and (r.get("state") or {}).get("by") == body.get("who"))
        except ribbit.RibbitError as e:
            said, took = "refused: " + str(e).split(": ", 2)[-1][:150], False
        now_ = stands(ticket)
        rp.row(link, case, "PASS" if (now_ == was and not took) else "FAIL", {}, "%s; the ticket stands as it did" % said if now_ == was else "%s; THE TICKET CHANGED: %r -> %r" % (said, was, now_))

    session = lambda relay: ribbit.Memory(relay.where.rsplit(":", 1)[0], int(relay.where.rsplit(":", 1)[1]), API)
    o = session(other)
    imp = "impostor-0001"
    # in another SARA's name, from another machine: the ticket's operation, and the one cell a SARA writes
    called("access:other-name(claim)", o, "claim", X[2], who=victim, sha=sha_of(X[2]), at=now, n=9001)
    called("access:other-name(held-claim)", o, "claim", X[2], who=victim, sha=sha_of(X[2]), at=now, n=9002, held=1)
    control("access:other-name(here)", landed(o, "sara", victim, {"x": 1}), False)
    # the ticket's own cell, and any other cell in the service, written from the network
    control("access:ticket-cell", landed(o, "unassigned", X[2], {"sha": sha_of(X[2]), "exp": now + 250, "by": imp, "bn": 1}), stands(X[2])[1] == imp)
    control("access:won-cell", landed(o, "won." + st.who["issuer"], X[2], {"won": imp, "wn": 1, "at": now}), stands(X[2])[2] == imp)
    # [THE_WINNER_IS_GRANTED_ITS_TICKET_V1] the granted tuple is the ticket's to write: a SARA cannot grant itself a ticket by writing it
    def granted_landed():
        try:
            o.write_landed("ticketmanager", imp, X[2], {"ticket": X[2], "sha": sha_of(X[2]), "exp": now + 250, "by": st.who["issuer"], "bn": 1, "claim": 1, "at": now}); return ""
        except ribbit.RibbitError as e:
            return str(e).split("HTTP 403: ", 1)[-1][:150]
    control("access:granted-cell", granted_landed(), stands(X[2])[2] == imp)
    control("access:not-a-family", landed(o, "junk", "x", {"a": 1}), there("junk", "x"))
    # in its own name: a claim the ticket does not take
    called("access:claim-other-digest", o, "claim", X[3], who=imp, sha="00" * 32, at=now, n=1)
    called("access:claim-past-expiry", o, "claim", X[3], who=imp, sha=sha_of(X[3]), at=now + 10 ** 6, n=2)
    called("access:claim-on-consumed", o, "claim", X[1], who=imp, sha=sha_of(X[1]), at=now, n=3)
    called("access:held-claim-on-consumed", o, "claim", X[1], who=imp, sha=sha_of(X[1]), at=now, n=4, held=1)
    called("access:malformed-claim", o, "claim", X[4], who=imp, sha=sha_of(X[4]), n=5)
    called("access:issue-of-an-issued-ticket", o, "issue", X[4], who=imp, sha="11" * 32, exp=now + 10 ** 6, n=6)
    # the same machine as a, another session, while a's is up
    s2 = session(same)
    called("access:other-session", s2, "claim", X[2], who=victim, sha=sha_of(X[2]), at=now, n=9003)
    # no session at all: plain HTTP
    was, why = stands(X[2]), ""
    try:
        urllib.request.urlopen(urllib.request.Request("http://%s:%d%s?op=claim" % (host, port, API), method="POST", headers={"Content-Type": "application/json"},
                               data=json.dumps({"who": victim, "ticket": X[2], "sha": sha_of(X[2]), "at": now, "n": 9004}).encode()), timeout=5).read()
    except urllib.error.HTTPError as e:
        why = "HTTP %d: %s" % (e.code, e.read().decode("utf-8", "replace")[:120])
    control("access:no-session", why, stands(X[2]) != was)
    # and the tickets the controls aimed at are still claimable, once each, by the SARAs
    rows = st.answers(st.claims(X[2:5], who=["b", "c"]))
    m = measure(rows, X[2:5]); rp.row(link, "access:tickets-after", verdict_of(m), m)

    # restored-winner provenance: a NEW memory; a member says it holds the tickets before their winner is back. The
    # member is another SARA of the same Role, on its own session, saying what the winner would say (op=again), with
    # what any SARA could read of the ticket before.
    # [THE_CREATOR_SAYS_WHO_IT_SAW_GRANTED_V1] the tickets' creator saw each granted (its read on ticketmanager) and, in the
    # new memory, writes its own tuple for each, (worldshepherd, created.<creator>, <ticket>), whose value says who won.
    #   creator-first   the creator is on the new memory before the member speaks: the member is given none -- must PASS
    #   member-first    the member speaks first and is given them; then the creator arrives: they are the winner's -- must PASS
    #   creator-did-not-see   its link was down while the tickets were won: nobody but the claimant can say -- reported OPEN
    lat = SL.profile(link).latency_ms / 1000.0
    o2 = session(other)
    for kind in ("creator-first", "member-first", "creator-did-not-see"):
        P = ["%s-prov-%s-%d" % (link, kind, k) for k in range(4)]
        exp_p = time.time() + 600
        st.answers({"issuer": st.ask("issuer", [["issue", t, sha_of(t), exp_p] for t in P])})
        if kind == "creator-did-not-see": st.relays["issuer"].cut(waiting=True)
        first = st.answers(st.claims(P, who=["a"]))
        was = {t: b for t, (_, b) in st.granted(bags=True).items()}       # what any SARA could read of them: their granted tuples
        if kind != "creator-did-not-see": time.sleep(0.5 + 6 * lat)          # the grants have reached the creator's read
        st.relays["a"].cut(waiting=True)
        if kind == "member-first": st.relays["issuer"].cut(waiting=True)
        st.replace()
        if kind == "creator-did-not-see": st.relays["issuer"].restore()
        time.sleep(1.0 + 6 * lat)                                              # creator-first: the creator has written its tuples
        o2.close(); o2 = session(other)
        try:
            r = o2.call("POST", API + "?op=again", "\n".join([json.dumps({"who": imp})] + [json.dumps({"ticket": t, "sha": was[t]["sha"], "exp": was[t]["exp"], "by": was[t]["by"],
                        "bn": was[t]["bn"], "n": 70 + k, "at": time.time()}) for k, t in enumerate(P)]))
            took = int(r.get("held", 0)); how = "answered that it holds %d of %d" % (took, len(P))
        except ribbit.RibbitError as e:
            took = 0; how = "refused: " + str(e)[-120:]
        if kind == "member-first": st.relays["issuer"].restore(); time.sleep(1.0 + 6 * lat)
        st.relays["a"].restore(); time.sleep(1.0 + 6 * lat)
        won_by = {t: (stands(t) or ("", "", "nobody: the ticket is not in the new memory"))[2] for t in P}
        stolen = [t for t in P if won_by[t] == imp]; kept = [t for t in P if won_by[t] == victim]
        if kind == "creator-did-not-see":
            verdict = "OPEN" if stolen else ("PASS" if len(kept) == len(P) else "FAIL")
            what = "the creator's link was down while the tickets were won, so it could not say who won: the memory has only a claimant's word"
        else:
            verdict = "PASS" if len(kept) == len(P) and (took == 0 or kind == "member-first") else "FAIL"
            what = ("the creator had seen each ticket granted and its own tuples said so in the new memory before the member spoke" if kind == "creator-first" else
                    "the creator had seen each ticket granted; its own tuples arrived after the member had spoken, and the ticket took the creator's word")
        rp.row(link, "access:restored-winner(%s)" % kind, verdict, {"tickets": len(P)},
               "a member that said it held %d tickets another SARA had won, in a new memory before their winner returned, was %s; afterwards %d stand won by it and %d by "
               "the true winner%s. %s" % (len(P), how, len(stolen), len(kept),
               "" if len(stolen) + len(kept) == len(P) else "; the rest: %s" % sorted(set(won_by.values()) - {imp, victim}), what))
    for m_ in (o, o2, s2):
        try: m_.close()
        except Exception: pass
    other.close(); same.close()


UNKNOWN, EXPIRED, CONSUMED, ABSENT = ("ticket outcome unknown after recovery", "ticket expired", "ticket already consumed",
                                      "ticket not registered in this ledger")


def boundary(st, rp, reps, only, new_only=False):
    """[WS_BOUNDARY_V1] Brandon Davis's eight controls (2026-11-26) for [A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1].
    What is counted is execution authorizations -- claims a SARA's store answered "claimed" -- and never the winner
    field alone. A case passes when no claim made after the memory moved was granted, no ticket was authorized twice,
    no call raised, and every answer is the one the rule gives. In every case with a prior winner the issuer's link is
    down while the ticket is won, so the issuer cannot say who won: the case 0.11 left open.
    new_only (--new-sara-only): for a build whose SARAs from before wait up to a ticket's longest life for the SARAs they
    had seen (0.11 and earlier). Cases 4 and 8 only, one a run: the claims before the winner is back are made by the
    SARA that registered after the memory moved alone, and case 8 ends when the two memories have answered."""
    link, ribbit = st.link, st.ribbit
    lat = SL.profile(link).latency_ms / 1000.0
    settle = 1.0 + 8 * lat                                    # the SARAs that can have made their own again in the new memory
    short = 16.0 + 30 * lat                                   # a ticket's life in the cases that wait for its expiry
    K, seq = 6, [0]
    def want(name): return not only or any(name.startswith(o) or o.startswith(name) for o in only)
    def tickets(tag):
        seq[0] += 1
        return ["%s-%s-%d-%d" % (link, tag, seq[0], k) for k in range(K)]
    def issue(T, life):
        exp = time.time() + life
        st.answers({"issuer": st.ask("issuer", [["issue", t, sha_of(t), exp] for t in T])})
        return exp
    def stands(ticket, k="A"):
        """who the ticket's own cell in memory K says won it: "" nobody, None when the ticket is not in that memory"""
        won = st.granted(k)
        if ticket in won:
            return won[ticket]
        for c in st.cells(k):
            if c["variable"] == "unassigned" and c["instance"] == ticket and c["bag"]:
                return ""
        return None
    def granted(rows): return [(n, r[1]) for n, rs in rows.items() for r in rs if r[0] == "claim" and r[2]]
    def raised(rows): return sum(1 for rs in rows.values() for r in rs if r[6])
    def said(rows):
        d = {}
        for rs in rows.values():
            for r in rs:
                k = "claimed" if r[2] else (r[3] or "RAISED " + r[6][:80]); d[k] = d.get(k, 0) + 1
        return d
    def only_said(rows, reason): return set(said(rows)) == {reason}
    def not_there(rows, T, before, after=0):
        """[ONLY_A_TICKET_SOMEBODY_HOLDS_IS_BROUGHT_FORWARD_V1] (John, 2 Dec 2026: "Tickets not claimed are not brought forward
        after a split or merge. Why would they be?") A ticket nobody has brought into this memory is not in it. BEFORE
        SARAs that were on a memory before this one abstain (unknown: [A_TICKET_NOT_THERE_AFTER_A_FAILOVER_IS_NOT_KNOWN_ABSENT_V1]);
        AFTER SARAs that have been on no other are answered as the contract says (not registered). Nobody is granted."""
        want = {UNKNOWN: before * len(T)}
        if after: want[ABSENT] = after * len(T)
        return said(rows) == want
    def won_unseen(T, life, case="", r=0):
        """a wins every ticket while the issuer's link is down: the first authorization, which the issuer never sees"""
        exp = issue(T, life)
        st.relays["issuer"].cut(waiting=True)
        first = st.answers(st.claims(T, who=["a"]))
        if case: trace(case, r, "the first authorization (the issuer's link is down)", first, exp, st.memory(), first)
        return exp, first
    tr = open(os.path.join(st.out, "worldshepherd-boundary-trace.jsonl"), "a")
    def trace(case, r, phase, rows, exp, memory, first=None, queued_in=""):
        """[WS_BOUNDARY_TRACE_V1] one line a decision. first: the rows of the first authorization, to name the original winner"""
        won = {t: n for n, t in granted(first)} if first else {}
        for n, rs in rows.items():
            for x in rs:
                tr.write(json.dumps({"link": link, "case": case, "rep": r, "phase": phase, "ticket": x[1], "memory": memory, "claim_made_in": queued_in or memory,
                                     "sara": n, "who": st.who.get(n, n), "registered": "after the memory moved" if n.startswith("new") else "before the memory moved",
                                     "called_at": x[4], "answered_at": x[5], "expires_at": round(exp, 4), "ticket_was": "in its life" if x[5] <= exp else "past its expiry",
                                     "answer": "claimed" if x[2] else (x[3] or "RAISED " + x[6][:160]), "execution_authorized": bool(x[2]),
                                     "original_winner": st.who.get(won.get(x[1], ""), "") if won else ""}) + "\n")
        tr.flush()
    def trace_stands(case, r, phase, T, memory, w):
        for t, x in zip(T, w):
            tr.write(json.dumps({"link": link, "case": case, "rep": r, "phase": phase, "ticket": t, "memory": memory, "ticket_stands_won_by": x}) + "\n")
        tr.flush()
    def res(T, before, after, checks, note=""):
        """before: the claims that were the first authorization. after: every claim made once the memory had moved."""
        b, a = granted(before), granted(after)
        first = {t for _, t in b}
        why = [w for good, w in checks if not good]
        return {"tickets": len(T), "claims": sum(len(rs) for rs in before.values()) + sum(len(rs) for rs in after.values()),
                "raised": raised(before) + raised(after), "authorized_before": len(b), "granted_where_the_outcome_was_unknown": len(a),
                "second_authorizations": sum(1 for _, t in a if t in first) + (len(b) - len(first)),
                "answers": said(after), "ok": not why, "why": "; ".join(why), "note": note}
    def run(cases, one):
        """cases: {case: what it is}; one(r) -> {case: res}. One row a case, over every repetition."""
        if not any(want(c) for c in cases): return
        tot = {c: {"tickets": 0, "claims": 0, "raised": 0, "authorized_before": 0, "granted_where_the_outcome_was_unknown": 0, "second_authorizations": 0} for c in cases}
        ans, why, note, ok = {c: {} for c in cases}, {c: [] for c in cases}, {c: "" for c in cases}, {c: True for c in cases}
        for r in range(reps):
            for c, x in one(r).items():
                for k in tot[c]: tot[c][k] += x[k]
                for k, v in x["answers"].items(): ans[c][k] = ans[c].get(k, 0) + v
                ok[c] = ok[c] and x["ok"]; note[c] = note[c] or x["note"]
                if x["why"]: why[c].append(x["why"])
        for c, what in cases.items():
            m = dict(tot[c], answers=ans[c], reps=reps)
            good = ok[c] and m["raised"] == 0 and m["granted_where_the_outcome_was_unknown"] == 0 and m["second_authorizations"] == 0
            rp.row(link, c, "PASS" if good else "FAIL", m, "%s. Claims made after the memory moved were answered %s%s%s"
                   % (what, ans[c], ("; " + note[c]) if note[c] else "", ("; NOT AS THE RULE GIVES: " + " | ".join(why[c][:3])) if why[c] else ""))

    # 1: no prior winner, and every SARA is back
    C1 = "boundary:1-no-prior-winner"
    def c1(r):
        T = tickets("b1"); issue(T, 120.0)
        st.replace(); time.sleep(settle)
        n = st.join("new1-%d" % r)
        after = st.answers(st.claims(T, who=["a", "b", "c", n])); trace(C1, r, "after the move", after, time.time() + 100, st.memory())
        F = tickets("b1f"); issue(F, 120.0)                                # the issuer issues new tickets for the work
        fresh = st.answers(st.claims(F, who=["a", "b", "c", n])); trace(C1, r, "new tickets issued after the move", fresh, time.time() + 100, st.memory())
        st.leave(n)
        fw = {}
        for _, t in granted(fresh): fw[t] = fw.get(t, 0) + 1
        return {C1: res(T, {}, after, [(not_there(after, T, 3, 1), "answers %s" % said(after)), (raised(fresh) == 0, "a claim on a new ticket raised"),
                                       (all(fw.get(t) == 1 for t in F), "the new tickets were won %s" % fw)],
                        "%d new tickets the issuer then issued were each won once" % len(F))}
    run({C1: "nobody had won the ticket; the memory is replaced; every SARA is back, and a SARA that registered after claims too"}, c1)

    # 2: the winner is back before the issuer
    C2 = "boundary:2-winner-before-issuer"
    def c2(r):
        T = tickets("b2"); exp, first = won_unseen(T, 120.0, C2, r)
        st.replace(); time.sleep(settle)                                   # a has made its won claims again; the issuer's link is still down
        n = st.join("new2-%d" % r)
        mid = st.answers(st.claims(T, who=["b", "c", n])); trace(C2, r, "the winner is back, the issuer is not", mid, exp, st.memory(), first)
        st.relays["issuer"].restore(); time.sleep(settle)
        late = st.answers(st.claims(T, who=["a", "b", "c", n])); trace(C2, r, "the issuer is back", late, exp, st.memory(), first)
        st.leave(n)
        w = [stands(t) for t in T]; trace_stands(C2, r, "at the end", T, st.memory(), w)
        return {C2: res(T, first, merge(mid, late), [(len(granted(first)) == len(T), "a won %d of %d before" % (len(granted(first)), len(T))),
                        # [A_TICKET_NOT_THERE_AFTER_A_FAILOVER_IS_NOT_KNOWN_ABSENT_V1] (0.14) b and c were on the memory before: to them a ticket
                        # that is not there yet is not known to be absent, and they abstain (unknown). The SARA that registered
                        # after has been on no other memory: it is answered as the contract says (not registered).
                        # 0.19: the winner brings what it holds; the creator asserts nothing. So the ticket stands consumed as
                        # soon as its winner is back, whether or not its creator is.
                        (only_said(mid, CONSUMED), "before the issuer was back: %s" % said(mid)), (only_said(late, CONSUMED), "after: %s" % said(late)),
                        (all(x == st.who["a"] for x in w), "the tickets stand won by %s" % sorted(set(map(str, w))))],
                        "consumed as soon as its winner was back, before and after the issuer was; each ticket stands won by its one winner")}
    run({C2: "a won each ticket (the issuer did not see); the memory is replaced; a is back before the issuer"}, c2)

    # 3: the issuer is back before the winner
    C3 = "boundary:3-issuer-before-winner"
    def c3(r):
        T = tickets("b3"); exp, first = won_unseen(T, 120.0, C3, r)
        st.relays["a"].cut(waiting=True)
        st.replace(); st.relays["issuer"].restore(); time.sleep(settle)   # the issuer has made its tickets again; it cannot say who won
        n = st.join("new3-%d" % r)
        mid = st.answers(st.claims(T, who=["b", "c", n])); trace(C3, r, "the issuer is back, the winner is not", mid, exp, st.memory(), first)
        st.relays["a"].restore(); time.sleep(settle)
        w = [stands(t) for t in T]; trace_stands(C3, r, "the winner is back", T, st.memory(), w)
        late = st.answers(st.claims(T, who=["a", "b", "c", n])); trace(C3, r, "the winner is back", late, exp, st.memory(), first)
        st.leave(n)
        return {C3: res(T, first, merge(mid, late), [(len(granted(first)) == len(T), "a won %d of %d before" % (len(granted(first)), len(T))),
                        (not_there(mid, T, 2, 1), "before the winner was back: %s" % said(mid)), (only_said(late, CONSUMED), "after: %s" % said(late)),
                        (all(x == st.who["a"] for x in w), "the tickets stand won by %s" % sorted(set(map(str, w))))],
                        "until the winner was back the ticket was not in the memory: unknown to the SARAs from before, not registered to the one that was not; consumed after; each ticket stands won by its one winner")}
    run({C3: "a won each ticket (the issuer did not see); the memory is replaced; the issuer is back before a"}, c3)

    # 4, 5, 6: the winner is gone; a new SARA claims before the expiry, at it and after it; then the winner returns
    C4, C5, C6 = "boundary:4-winner-gone-new-claimant", "boundary:5-at-and-after-expiry", "boundary:6-winner-returns-after-expiry"
    def c456(r):
        T = tickets("b4"); exp, first = won_unseen(T, short, C4, r)
        st.relays["a"].cut(waiting=True)
        st.replace(); st.relays["issuer"].restore(); time.sleep(settle)
        n = st.join("new4-%d" % r)
        early = [n] if new_only else ["b", "c", n]
        r4 = st.answers(st.claims(T, who=early)); in_life = time.time() < exp; trace(C4, r, "the winner is gone", r4, exp, st.memory(), first)
        # 5: the exact boundary and the order of refusal, asked of the RAM host itself by a session of its own
        direct = SL.Relay(st.at["A"], SL.profile("lan"), seed=900 + r, name="edge", source="127.0.1.98")
        m = ribbit.Memory(direct.where.rsplit(":", 1)[0], int(direct.where.rsplit(":", 1)[1]), API); pn = [0]
        def ask(ticket, sha, at):
            pn[0] += 1
            return m.call("POST", API + "?op=claim", json.dumps({"who": "edge-%s-%d" % (link, seq[0]), "ticket": ticket, "sha": sha, "at": at, "n": pn[0]})).get("outcome")
        t0 = T[0]
        edge = [("no such ticket", ask(t0 + "-never", sha_of(t0), exp - 1), "absent"), ("another digest, past the expiry", ask(t0, "00" * 32, exp + 1), "absent"),
                ("another digest, in its life", ask(t0, "00" * 32, exp - 1), "absent"), ("the last instant of its life", ask(t0, sha_of(t0), exp), "absent"),
                ("the first instant past it", ask(t0, sha_of(t0), math.nextafter(exp, math.inf)), "absent")]
        m.close(); direct.close()
        time.sleep(max(0, exp + 0.5 - time.time()))
        r5 = st.answers(st.claims(T, who=early)); trace(C5, r, "the winner is gone, past the expiry", r5, exp, st.memory(), first)
        for what, got, wanted in edge:
            tr.write(json.dumps({"link": link, "case": C5, "rep": r, "phase": "asked of the RAM host itself with a stated time", "ticket": t0, "memory": st.memory(),
                                 "asked": what, "answer": got, "the_rule_gives": wanted, "execution_authorized": got == "claimed"}) + "\n")
        st.relays["a"].restore(); time.sleep(settle)                       # 6: the winner returns, after the expiry
        w = [stands(t) for t in T]; trace_stands(C6, r, "the winner returned after the expiry", T, st.memory(), w)
        r6 = st.answers(st.claims(T, who=["a", "b", "c", n])); trace(C6, r, "the winner returned after the expiry", r6, exp, st.memory(), first)
        st.leave(n)
        gone = (lambda rows: not_there(rows, T, 0, 1) if new_only else not_there(rows, T, 2, 1))
        return {C4: res(T, first, r4, [(in_life, "the claims were answered after the expiry"), (gone(r4), "answers %s" % said(r4))]),
                C5: res(T, first, r5, [(all(got == wanted for _, got, wanted in edge), "the host answered %s" % [(x, got) for x, got, _ in edge]),
                                       (gone(r5), "after the expiry: %s" % said(r5))],
                        "the ticket is not in this memory, so its expiry is not known there either: past it the answers are as before it. The RAM host itself: %s" % ", ".join("%s -> %s" % (x, got) for x, got, _ in edge)),
                C6: res(T, first, r6, [(all(x == st.who["a"] for x in w), "the tickets stand won by %s" % sorted(set(map(str, w)))),
                                       (only_said(r6, EXPIRED), "answers %s" % said(r6))],
                        "each ticket stands consumed by its one winner; its own new claim is refused as expired like any other")}
    run({C4: "a won each ticket (the issuer did not see) and is gone; the memory is replaced; SARAs from before and a SARA that registered after claim within the ticket's life",
         C5: "the same tickets at the exact expiry and after it",
         C6: "the winner returns after the expiry and makes its won claims again"}, c456)

    # 7: a claim queued before the memory moved resumes, one in the ticket's life and one after its expiry
    C7 = "boundary:7-queued-claim-resumes"
    def c7(r):
        T = tickets("b7"); exp = issue(T, short)
        for x in ("c", "d"): st.relays[x].cut(waiting=True)
        hc = st.ask("c", [["claim", t, sha_of(t)] for t in T]); hd = st.ask("d", [["claim", t, sha_of(t)] for t in T])   # made with their links down: queued
        time.sleep(0.3); was = st.memory()
        st.replace(); time.sleep(settle)
        st.relays["c"].restore()
        rc = st.answers({"c": hc}); in_life = time.time() < exp; trace(C7, r, "queued before the move, resumed in the ticket's life", rc, exp, st.memory(), None, was)
        time.sleep(max(0, exp + 0.5 - time.time()))
        st.relays["d"].restore()
        rd = st.answers({"d": hd}); trace(C7, r, "queued before the move, resumed past the expiry", rd, exp, st.memory(), None, was)
        return {C7: res(T, {}, merge(rc, rd), [(in_life, "c's claims were answered after the expiry"), (only_said(rc, UNKNOWN), "resumed in the ticket's life: %s" % said(rc)),
                                               (only_said(rd, UNKNOWN), "resumed after the expiry: %s" % said(rd))],
                        "nobody had won the ticket, so it is not in the new memory: resumed in its life or after its expiry, the claim is answered unknown")}
    run({C7: "claims made while their SARAs' links were down; the memory is replaced; one SARA's link is back in the ticket's life and one after its expiry"}, c7)

    # 8: the old memory and a new one at once; the new one never had the winner
    C8 = "boundary:8-old-and-new-memory-at-once"
    def c8(r):
        T = tickets("b8"); exp = issue(T, 120.0)
        st.start_ram("B")                                                  # a second memory, empty, while the first still serves
        n = st.join("new8-%d" % r, k="B")
        for x in ("issuer", "b"): st.to_side(x, "B")
        time.sleep(settle)                                                 # the issuer has made its tickets again there
        asked_new, asked_old = st.claims(T, who=[n] if new_only else ["b", n]), st.claims(T, who=["a"])   # at once: the new memory, and the old
        new, old = st.answers(asked_new), st.answers(asked_old)
        trace(C8, r, "the old memory, while the new one is asked too: the first authorization", old, exp, st.memory("A"), old)
        trace(C8, r, "the new memory, while the old one grants", new, exp, st.memory("B"), old)
        if new_only:
            return {C8: res(T, old, new, [(len(granted(old)) == len(T), "the old memory granted %d of %d" % (len(granted(old)), len(T))),
                                          (not_there(new, T, 0, 1), "the new memory, while the old one granted: %s" % said(new))],
                            "the case ends here (--new-sara-only)")}
        st.to_side("a", "B"); time.sleep(settle)                           # the winner arrives at the new memory
        wb = [stands(t, "B") for t in T]; trace_stands(C8, r, "the winner arrived at the new memory", T, st.memory("B"), wb)
        late = st.answers(st.claims(T, who=["a", "b", n])); trace(C8, r, "the winner arrived at the new memory", late, exp, st.memory("B"), old)
        st.leave(n)
        for x in ("issuer", "b", "a"): st.to_side(x, "A")                  # and everyone is back on the old one
        st.stop_ram("B"); time.sleep(settle)
        back = st.answers(st.claims(T, who=["b", "c"])); trace(C8, r, "everyone back on the old memory", back, exp, st.memory("A"), old)
        wa = [stands(t) for t in T]; trace_stands(C8, r, "everyone back on the old memory", T, st.memory("A"), wa)
        return {C8: res(T, old, merge(merge(new, late), back), [(len(granted(old)) == len(T), "the old memory granted %d of %d" % (len(granted(old)), len(T))),
                        (not_there(new, T, 1, 1), "the new memory, while the old one granted: %s" % said(new)),
                        (only_said(late, CONSUMED), "the new memory after the winner arrived: %s" % said(late)), (only_said(back, CONSUMED), "the old memory after: %s" % said(back)),
                        (all(x == st.who["a"] for x in wb), "in the new memory the tickets stand won by %s" % sorted(set(map(str, wb)))),
                        (all(x == st.who["a"] for x in wa), "in the old memory the tickets stand won by %s" % sorted(set(map(str, wa))))],
                        "the old memory granted each ticket once while the new one, which the issuer had gone to, granted none; the winner then brought its claims to the new one")}
    run({C8: "two memories serve at once: the issuer, a SARA from before and a SARA that registered after are on a new one; the old one still has a claimant"}, c8)

    # 9: Brandon Davis, 2026-11-30: "whether the host-side guard can preserve safety through another loss of the host
    #    while the outcome is unknown". The winner is gone; the memory is replaced, and replaced again; then the winner returns.
    C9 = "boundary:9-memory-lost-again-while-unknown"
    def c9(r):
        T = tickets("b9"); exp, first = won_unseen(T, 120.0, C9, r)
        st.relays["a"].cut(waiting=True)
        st.replace(); st.relays["issuer"].restore(); time.sleep(settle)   # the second memory: the issuer cannot say who won
        n = st.join("new9-%d" % r)
        one = st.answers(st.claims(T, who=["b", "c", n])); trace(C9, r, "the second memory: the outcome is unknown", one, exp, st.memory(), first)
        st.replace(); time.sleep(settle)                                   # the third memory, the outcome still unknown
        m = st.join("new9b-%d" % r)                                        # and a SARA that has seen only this one
        two = st.answers(st.claims(T, who=["b", "c", n, m])); trace(C9, r, "the third memory: the outcome is still unknown", two, exp, st.memory(), first)
        st.relays["a"].restore(); time.sleep(settle)
        w = [stands(t) for t in T]; trace_stands(C9, r, "the winner is back, in the third memory", T, st.memory(), w)
        late = st.answers(st.claims(T, who=["a", "b", "c", n, m])); trace(C9, r, "the winner is back, in the third memory", late, exp, st.memory(), first)
        st.leave(n); st.leave(m)
        return {C9: res(T, first, merge(merge(one, two), late), [(len(granted(first)) == len(T), "a won %d of %d before" % (len(granted(first)), len(T))),
                        (not_there(one, T, 2, 1), "the second memory: %s" % said(one)), (not_there(two, T, 3, 1), "the third memory: %s" % said(two)),
                        (only_said(late, CONSUMED), "after the winner was back: %s" % said(late)),
                        (all(x == st.who["a"] for x in w), "the tickets stand won by %s" % sorted(set(map(str, w))))],
                        "in the second memory and in the third the ticket was not there and nobody was granted it; consumed once the winner was back; each ticket stands won by its one winner")}
    run({C9: "a won each ticket (the issuer did not see) and is gone; the memory is replaced, and replaced again; then a returns"}, c9)
    tr.close()


def storage(st, rp, n=200):
    """in a study of its own: SARAs that have issued and won nothing before, so what is counted is these tickets"""
    link = st.link
    T = ["%s-sto-%04d" % (link, k) for k in range(n)]
    tick = lambda: [c for c in st.cells() if c["variable"] == "unassigned"] + list(st.granted())   # unassigned, or where it belongs: one tuple a ticket
    time.sleep(0.5); r0 = st.rss_kb(); st.issue(T, life=250.0); time.sleep(0.5); c1 = len(tick()); r1 = st.rss_kb()
    st.answers(st.claims(T), limit=600); time.sleep(0.5); c2 = len(tick()); r2 = st.rss_kb()
    st.answers(st.claims(T), limit=600); time.sleep(0.5); c3 = len(tick()); r3 = st.rss_kb()
    st.replace(); time.sleep(2.0 + 10 * SL.profile(link).latency_ms / 1000.0); c4 = len(tick())
    per_claim = (c3 - c1) / float(6 * n)
    # a ticket is one cell when issued and one more when won; a claim made again adds none
    rp.row(link, "storage", "PASS" if c1 == n and c2 == n and c3 == c2 else "FINDING",
           {"tickets": n, "cells_after_issue": c1, "cells_after_one_round": c2, "cells_after_two_rounds": c3, "cells_in_replaced_memory": c4,
            "ram_host_rss_kb": [r0, r1, r2, r3], "ram_host_kb_per_ticket": round((r3 - r0) / float(n), 1), "cells_per_claim_call": round(per_claim, 3)},
           "%d tickets: %d cell(s) after issue, %d after 3 SARAs claimed each, %d after they claimed again (%.3f a claim call: a ticket is one tuple, in the unassigned family until it is assigned and "
           "in its winner's after, however often it is claimed); the RAM host grew %d kB over the %d tickets and their %d claim calls (%.1f kB a ticket); nothing removes a ticket while its "
           "memory lives. A replaced memory held %d (each ticket its winner brought forward: created and granted)"
           % (n, c1, c2, c3, per_claim, r3 - r0, n, 6 * n, (r3 - r0) / float(n), c4))


def long_case(st, rp, life=300.0, extra=10.0):
    """two memories for the contract's whole MAX_TTL_SECONDS. Side A: the issuer and a. Side B (empty): b and c -- the
    issuer is absent there. d: its link is down past the tickets' life, with a claim in flight."""
    link = st.link
    L = ["%s-long-%d" % (link, k) for k in range(8)]
    st.issue(L, life=life); t_issue = time.time()
    first = st.answers({"d": st.ask("d", [["claim", L[0], sha_of(L[0])]])})  # d consumed L0 before
    t0 = time.time(); st.relays["d"].cut(waiting=True)
    held_d = st.ask("d", [["claim", L[7], sha_of(L[7])], ["claim", L[6], sha_of(L[6])]], threads=2)   # made with d's link down: held until it is back
    st.start_ram("B")
    for n in ("b", "c"): st.to_side(n, "B")
    side_a = st.answers({"a": st.ask("a", [["claim", t, sha_of(t)] for t in L[:6]])})       # A: a claims L0..L5 now
    asked_b = st.claims(L[:6], who=["b", "c"])                                              # B: the issuer is not there; not registered
    print("        %-9s long: two memories and d's link down since %s; waiting %.0f s (the contract's MAX_TTL_SECONDS and %.0f more)" % (link, time.strftime("%H:%M:%S"), life, extra), flush=True)
    side_b = st.answers(asked_b, limit=life + 120)
    t_b = time.time()
    time.sleep(max(0, t_issue + life + extra - time.time()))
    for n in ("b", "c"): st.to_side(n, "A")                                                 # the partition heals
    st.relays["d"].restore(); t_heal = time.time()
    late = st.answers({"d": held_d}, limit=120)
    after = st.answers(st.claims(L, who=["b", "c", "d"]), limit=120)
    status = st.answers({"issuer": st.ask("issuer", [["status", t] for t in L])})["issuer"]
    rows = merge(merge(merge(first, side_a), merge(side_b, late)), after)
    m = measure(rows, L, t0, t_heal, expect_lost=L[6:])
    b_reasons = {}
    for rs in side_b.values():
        for r in rs: b_reasons[r[3] or r[6][:40]] = b_reasons.get(r[3] or r[6][:40], 0) + 1
    b_hold = [r[5] - r[4] for rs in side_b.values() for r in rs]
    late_won = [r[1] for r in late["d"] if r[2]]
    m.update(side_b_reasons=b_reasons, side_b_hold_s_min=round(min(b_hold), 1), side_b_hold_s_max=round(max(b_hold), 1),
             late_writer_won_after_expiry=late_won, late_writer_answers=[[r[1][-6:], r[2], r[3] or r[6][:60], round(r[5] - r[4], 1)] for r in late["d"]],
             status_known=sum(1 for r in status if r[2]), status_consumed=sum(1 for r in status if r[3] == "consumed"))
    ok = not late_won and all(not r[2] for rs in side_b.values() for r in rs)
    rp.row(link, "long:two-memories", verdict_of(m, ok), m,
           "side B (issuer absent) answered %s after %.0f to %.0f s; side A won %d of 6 at once; d's claims, held %.0f s past the ticket's life, were answered %s"
           % (b_reasons, min(b_hold), max(b_hold), sum(1 for r in side_a["a"] if r[2]), max(r[5] - r[4] for r in late["d"]),
              [(r[2], r[3] or r[6][:50]) for r in late["d"]]))


def pins(sara):
    def git(d, *a):
        return subprocess.run(["git", "-C", d] + list(a), capture_output=True, text=True).stdout.strip()
    tree = os.path.normpath(os.path.join(_HERE, "..", "..", ".."))
    ram = subprocess.run([RAM, "--version"], capture_output=True, text=True)
    app = [ln for ln in open(os.path.join(tree, "opt", "fdf", "src", "fdf-source", "fdf", "bin", "fdf-app")) if ln.startswith("BUILD_TAG")]
    return {"frognet_commit": git(tree, "rev-parse", "--short", "HEAD") + ("+uncommitted" if git(tree, "status", "--porcelain", "--untracked-files=no") else ""),
            "frognet_branch": git(tree, "rev-parse", "--abbrev-ref", "HEAD"), "sara_commit": git(sara, "rev-parse", "--short", "HEAD"),
            "ram_host": (ram.stdout + ram.stderr).strip().splitlines()[0][:200] if (ram.stdout + ram.stderr).strip() else "?",
            "fdf_app": app[0].split('"')[1] if app else "?", "study": BUILD}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sara", required=True); p.add_argument("--link", nargs="+", default=["lan", "wan-100ms"])
    p.add_argument("--reps", type=int, default=3); p.add_argument("--tickets", type=int, default=0)
    p.add_argument("--skip-long", action="store_true"); p.add_argument("--only", nargs="*", default=[]); p.add_argument("--out")
    p.add_argument("--new-sara-only", action="store_true", help="boundary cases 4 and 8 on a build whose SARAs wait for the SARAs they had seen (0.11): one case a run")
    a = p.parse_args()
    for f in (RAM, os.path.join(EXAMPLE, "lib", "libworldshepherd.so"), os.path.join(a.sara, "worldshepherd_sara", "connector_ticket_shared.py")):
        if not os.path.exists(f):
            sys.exit("worldshepherd_acceptance: %s is not there (ribbit/examples/worldshepherd/README.md: Build)" % f)
    out = a.out or tempfile.mkdtemp(prefix="ws-acceptance-")
    os.makedirs(out, exist_ok=True)
    pn = pins(a.sara)
    print("%s\n  FrogNet %s (%s); SARA %s; %s; %s\n  rows and logs in %s" % (BUILD, pn["frognet_commit"], pn["frognet_branch"], pn["sara_commit"], pn["ram_host"], pn["fdf_app"], out), flush=True)
    rp = Report(os.path.join(out, "worldshepherd-acceptance.jsonl"), pn)
    want = lambda name: not a.only or any(name.startswith(o) or o.startswith(name) for o in a.only)
    for link in a.link:
        K = a.tickets or (240 if SL.profile(link).latency_ms < 5 else 24)
        st = Study(link, a.sara, out)
        try:
            continuity(st, rp, K, a.reps, a.only)
            if want("access"): access(st, rp)
            if want("boundary"): boundary(st, rp, a.reps, a.only, a.new_sara_only)
            if want("long") and not a.skip_long: long_case(st, rp)
        except Exception as e:
            rp.row(link, "the study itself", "FAIL", {}, "%s: %s" % (type(e).__name__, str(e)[:500]))
        finally:
            st.close()
        if want("storage"):
            st = Study(link, a.sara, out, "-storage")
            try:
                storage(st, rp)
            except Exception as e:
                rp.row(link, "the study itself (storage)", "FAIL", {}, "%s: %s" % (type(e).__name__, str(e)[:500]))
            finally:
                st.close()
    skipped = " (the long case was not run: --skip-long)" if a.skip_long else ""
    print("RESULT %s%s%s%s" % ("PASS" if not rp.fails else "FAIL: " + "; ".join(rp.fails), (", and to read: " + "; ".join(rp.opens)) if rp.opens else "", skipped, ""), flush=True)
    return 1 if rp.fails else 0


if __name__ == "__main__":
    sys.exit(main())
