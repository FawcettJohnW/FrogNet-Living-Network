#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""test_a_qcrypto_decision_is_an_object.py -- Brandon Davis's QCRYPTO decision held as WorldShepherd's job object, on
worldshepherd-ram programs this test starts. Seven questions: identity, ownership, appearance, the RAM moves, the network
splits, the result, authority. The rules are JOB-INTERFACE.md and ARCHITECTURAL-HISTORY.md entry 33.

    python3 harness/test_a_qcrypto_decision_is_an_object.py --sara DIR

DIR is deployments/sara_verified_local_v1 of Bdavis1390/Sara_pro at b65302d2e849dcad67b553378d3fce11b404f3c5. The decision
and the rule for what a decision may say (_validated_projection) are his, unmodified. Synthetic data only.
"""
import argparse, hashlib, json, os, signal, socket, subprocess, sys, tempfile, threading, time
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [H, os.path.join(H, "lib")]
import ribbit
import ribbit_job as J
ap = argparse.ArgumentParser(); ap.add_argument("--sara", required=True)
A = ap.parse_args(); sys.path.insert(0, A.sara)
from worldshepherd_sara.qcrypto_audit_adapter import QCryptoAuditAdapterError, _validated_projection as his_rule
T = tempfile.mkdtemp(prefix="ws-qcrypto-"); FAILS = []; RAMS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)

class RamHost:
    def __init__(self, name):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); self.port = s.getsockname()[1]; s.close()
        self.where, self.log = "127.0.0.1:%d" % self.port, os.path.join(T, name + ".log")
        self.proc = subprocess.Popen([os.path.join(H, "bin", "worldshepherd-ram"), "--listen", self.where, "--api", J.API], stdout=subprocess.DEVNULL, stderr=open(self.log, "w"))
        RAMS.append(self)
        for _ in range(200):
            if "listening at" in open(self.log).read(): return
            time.sleep(0.05)
        sys.exit("worldshepherd-ram did not listen: " + open(self.log).read()[-400:])
    def kill(self): self.proc.send_signal(signal.SIGKILL); self.proc.wait()

class Link:
    """a machine's path to a RAM host; split() ends it and nothing crosses it again"""
    def __init__(self, to):
        self.to, self.up, self.socks = to, True, []
        self.l = socket.create_server(("127.0.0.1", 0)); self.where = "127.0.0.1:%d" % self.l.getsockname()[1]
        threading.Thread(target=self._take, daemon=True).start()
    def _take(self):
        while True:
            c, _ = self.l.accept()
            if not self.up: c.close(); continue
            u = socket.create_connection(("127.0.0.1", self.to.port)); self.socks += [c, u]
            for a, b in ((c, u), (u, c)): threading.Thread(target=self._carry, args=(a, b), daemon=True).start()
    def _carry(self, a, b):
        try:
            while True:
                d = a.recv(65536)
                if not d: break
                b.sendall(d)
        except OSError: pass
        for s in (a, b):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
    def split(self):
        self.up = False
        for s in self.socks:
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass

def decision(asset, **other):
    return dict(dict(schema="WS-QCRYPTO-CONTROL-DECISION-V1", asset_id=asset, echo_state="ECHO_PROVENANCE_ACCEPTED", prime_state="PRIME_RECOMMENDS_PRIORITY_MIGRATION_PLAN",
        sara_state="SARA_PLAN_AUTHORIZED", overwatch_state="OVERWATCH_TRACK_AUTHORIZED_PLAN", priority="P0_MIGRATION_PRIORITY", human_approval_required=True, migration_executed=False,
        execution_authority=False, live_value_authorized=False, federal_compliance_established=False, ws_cae_conformance_established=False,
        claim_boundary="INTERNAL_PQC_CONTROL_PLANE_NOT_FEDERAL_COMPLIANCE", correlation_id="synthetic-1"), **other)
def as_listed(j): return [{"job": j.id, "tag": j.tag, "identity": j.identity}]
def writes(ad, job, pid, result):
    """in its own space, whether or not the decision is its own"""
    bag = {"provider_id": pid, "result": result, "result_sha256": hashlib.sha256(result.encode()).hexdigest()}
    ad.session().write_landed(J.PROVIDER, ad.who, job.tag, bag)
def refused(f):
    try: f(); return False
    except ribbit.RibbitError as e: return not isinstance(e, ribbit.RamNotAvailable)
def there(ram, job, s=5): return [c["bag"] for c in ram.session().read(J.JOBS, "value", job.id, after=0, wait_s=s)]
def not_available(ram):
    t = time.time()
    try: J.Job(ram, decision("synthetic-asset-0")).value(); return None
    except ribbit.RamNotAvailable: return time.time() - t
try:
    D = his_rule(decision("synthetic-asset-1")); one = RamHost("one"); W = one.where
    creator, reader, late = J.Ram(W), J.Ram(W), J.Ram(W); owner = J.Adapter(W, "owner")
    # 1 identity
    d = J.Job(creator, D); d.ask(); d.ask(); again = J.Job(reader, dict(reversed(list(D.items())))); again.ask()
    held = [c["instance"] for c in creator.session().read("worldshepherd", "job")]
    others = {J.Job(creator, dict(D, **{k: (not v if isinstance(v, bool) else v + "x")})).id for k, v in D.items()}
    check(held == [d.id] and again.id == d.id and d.id not in others and len(others) == len(D),
          "1 identity: created three times by two participants, keys in any order: one object; changing any one of its %d fields names a different object" % len(D))
    # 3 appearance (and 6, its result, set while two reads are held)
    got = {}
    ts = [threading.Thread(target=lambda n=n, r=r: got.__setitem__(n, r.values(wait_s=10) if n == "family" else there(r, d, 10))) for n, r in (("family", J.Ram(W)), ("named", reader))]
    for t in ts: t.start()
    time.sleep(0.5); before = dict(got)
    mine = owner.claim(owner.to_be_produced(wait_s=5)); owner.says(d.tag, "executed-by-owner", "executed: synthetic result"); [t.join(12) for t in ts]
    V = there(late, d)[0]
    check([w["job"] for w in mine] == [d.id] and before == {} and [c["bag"] for c in got["family"]] == [V] and got["named"] == [V] and V["identity"] == D,
          "3 appearance: once set, it appeared to a read held on the family and to one held on the decision; a reader that started afterwards sees the same value")
    # 2 ownership
    x = reader.session(); other = J.Adapter(W, "other")
    r = [refused(lambda: x.write_landed(J.JOBS, "value", d.id, {"result": "x"})), refused(lambda: x.write_landed("worldshepherd", "job", d.id, D)),
         refused(lambda: x.write_landed(J.PROVIDER, owner.who, d.tag, {"provider_id": "x"})), refused(lambda: owner.session().write_landed(J.JOBS, "value", d.id, {"result": "x"}))]
    check(all(r) and there(late, d) == [V], "2 ownership: a write to the decision, or to its owner's tuple, by anyone else was refused (%d of %d); the decision is unchanged" % (sum(r), len(r)))
    # 2b who may execute it
    g = J.Job(creator, decision("synthetic-asset-5")); g.ask(); owner.claim(as_listed(g)); owner.says(g.tag, "owner-has-it")      # the owner has it and is executing it
    owner.session().read(J.PROVIDER, owner.who, g.tag, after=0, wait_s=5)
    not_given = other.claim(as_listed(g)) == []
    writes(other, g, "executed-by-other", "a result from a participant that is not executing it"); G = there(late, g, 2)
    owner.says(g.tag, "owner-has-it", "the owner's result"); G2 = there(late, g)
    check(not_given and G == [] and [v["by"] for v in G2] == [owner.who], "2b ownership: while its owner is executing it, a result said by another participant is not taken as the decision's; the owner's is")
    # 6 result
    owner.session().write_landed(J.PROVIDER, owner.who, d.tag, {"provider_id": "executed-by-owner"})
    writes(other, d, "executed-by-other", "a different result"); there_o = other.session().read(J.PROVIDER, other.who, d.tag, after=0, wait_s=5); time.sleep(0.3)
    check(len(there_o) == 1 and there(late, d) == [V] and d.ask() == V and len(late.session().read(J.JOBS, "value", d.id)) == 1, "6 result: the executed decision is that same object, set once; a different result said afterwards under it changed nothing")
    other.close()
    # 7 authority
    no = 0
    for f in ("migration_executed", "execution_authority", "live_value_authorized", "federal_compliance_established", "ws_cae_conformance_established"):
        try: his_rule(dict(D, **{f: True}))
        except QCryptoAuditAdapterError: no += 1
    granted = sorted((c["variable"], c["instance"]) for c in late.session().read("ticketmanager")); offered = late.session().read("worldshepherd", "unassigned")
    check(no == 5 and V["identity"]["execution_authority"] is False and granted == sorted((owner.who, j.tag) for j in (d, g)) and offered == [],
          "7 authority: his rule refuses a decision that claims any of the five; the only tickets in the RAM are the two decisions' own, each its owner's, and none is offered to anyone")
    wrong = [dict(D, **{f: True}) for f in ("migration_executed", "execution_authority", "live_value_authorized", "federal_compliance_established", "ws_cae_conformance_established")]
    wrong += [dict(D, human_approval_required=False), dict(D, execution_authority=0), dict(D, execution_authority="false"), dict(D, asset_id=""), dict(D, asset_id="x" * 257), dict(D, may_execute=True)]
    wrong += [{k: v for k, v in D.items() if k != f} for f in D if f not in ("schema", "correlation_id")]
    took = [w for w in wrong if not refused(J.Job(reader, w).ask)]
    right = [dict(D, asset_id="\u00e9" * 256), {k: v for k, v in D.items() if k != "correlation_id"}, {"scope": "another kind of job", "run": "1"}]
    kept_out = [w for w in right if refused(J.Job(reader, w).ask)]
    check(took == [] and kept_out == [], "7b authority, asked of the RAM host directly: %d identities that say they are a QCRYPTO decision and do not follow its template were refused; 2 that do, and a job of another kind, were taken" % len(wrong))
    # 8 many at once
    many = [J.Job(creator, decision("synthetic-asset-8-%d" % k)) for k in range(500)]; ads = [J.Adapter(W, "at-once-%d" % k) for k in range(4)]
    for j in many: j.ask()
    has = {}; go = threading.Barrier(4)
    def takes(ad, k):                                            # each from its own place in the list, so that they meet
        mine = [w for j in many[125 * k:] + many[:125 * k] for w in as_listed(j)]; ad.session(); go.wait(); has[ad.who] = [w["tag"] for w in ad.claim(mine)]
    ts = [threading.Thread(target=takes, args=(ad, k)) for k, ad in enumerate(ads)]; [t.start() for t in ts]; [t.join(30) for t in ts]
    every = [t for h in has.values() for t in h]
    check(sorted(every) == sorted(j.tag for j in many), "8 four participants claim the same 500 decisions at once: each decision has exactly one owner (%s)" % " + ".join(str(len(h)) for h in has.values()))
    # 4 the RAM moves
    one.kill(); fails = not_available(creator); owner.gone("moved")
    two = RamHost("two"); r2, own2 = J.Ram(two.where), owner; own2.fixed = two.where
    empty = r2.session().read(J.JOBS, "value") + r2.session().read(J.PROVIDER)
    own2.session(); V2 = (there(r2, J.Job(r2, D)) or [None])[0]        # nobody asks for it here: its owner asserted it
    check(fails is not None and fails < 1 and empty == [] and V2 == V, "4 the RAM moves: a call with no RAM failed in %.0f ms; the new RAM was empty; its owner asserted it, and before anybody asked it was there with the same identity and value" % (1000 * (fails or 0)))
    # 4b another participant has a result of its own under the decision; the RAM moves and that one writes first
    three = RamHost("three"); a, b = J.Adapter(three.where, "first"), J.Adapter(three.where, "second"); r3 = J.Ram(three.where); e = J.Job(r3, decision("synthetic-asset-2")); e.ask()
    a.claim(as_listed(e)); a.says(e.tag, "run-first", "result of the first"); E = e.value(); writes(b, e, "run-second", "result of the second"); b.session().read(J.PROVIDER, b.who, e.tag, after=0, wait_s=5)
    three.kill(); four = RamHost("four"); [p.gone("moved") or setattr(p, "fixed", four.where) for p in (b, a)]
    writes(b, e, "run-second", "result of the second"); a.session(); E2 = J.Job(J.Ram(four.where), e.identity).value()
    check(E2 == E, "4b the RAM moves and a participant that does not own it writes its result first: the result is still its owner's (before: %s; after: %s)" % (E["provider_id"], E2["provider_id"]))
    # 5 the network splits
    five = RamHost("five"); link = Link(five); o5, near, far = J.Adapter(five.where, "owner"), J.Ram(five.where), J.Ram(link.where)
    s = J.Job(near, decision("synthetic-asset-3")); s.ask(); o5.claim(as_listed(s)); o5.says(s.tag, "run-5", "result 5"); S = s.value(); seen = there(far, s)
    link.split(); six = RamHost("six"); cut = not_available(far); far.fixed = six.where
    far_sees = there(far, s, 1); mine = J.Job(far, decision("synthetic-asset-4")); mine.ask(); time.sleep(0.3)
    check(seen == [S] and cut is not None and far_sees == [] and there(near, s) == [S] and [c["instance"] for c in near.session().read("worldshepherd", "job")] == [],
          "5 the network splits: in view on both sides before; afterwards in view only on its owner's side, and what the other side created is not in view here")
finally:
    for r in RAMS:
        if r.proc.poll() is None: r.proc.kill()
print("ALL PASS" if not FAILS else "%d FAIL" % len(FAILS)); sys.exit(bool(FAILS))
