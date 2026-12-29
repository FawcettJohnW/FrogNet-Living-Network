#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""test_a_signature_is_a_jobs_value.py -- Brandon Davis's external custody signer on WorldShepherd's job (qcrypto_signer.py),
on worldshepherd-ram programs this test starts.

    python3 harness/test_a_signature_is_a_jobs_value.py --signer DIR

DIR is deployments/qcrypto_external_signer of Bdavis1390/Sara_pro at 2fa82d7c4279c26c14d7c58a2b0b0c02450eb167. His checks, his
signer, his receipt check and his synthetic requests, unmodified. Synthetic data and throwaway keys only. The first lines printed
are his own service on the same case, for comparison; they are not part of the verdict.
"""
import argparse, json, os, signal, socket, subprocess, sys, tempfile, threading, time
from copy import deepcopy
from datetime import timedelta
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [H, os.path.join(H, "lib")]
ap = argparse.ArgumentParser(); ap.add_argument("--signer", required=True)
A = ap.parse_args(); sys.path.insert(0, A.signer)
import ribbit
import ribbit_job as J
import qcrypto_external_signer as Q
from qcrypto_external_signer.synthetic import build_synthetic_request as his_request
from qcrypto_signer import QcryptoSigner, used_once
T = tempfile.mkdtemp(prefix="ws-signer-"); FAILS = []; RAMS = []; SIGNERS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)
class RamHost:
    def __init__(self):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); self.where = "127.0.0.1:%d" % s.getsockname()[1]; s.close()
        log = os.path.join(T, "ram%d.log" % len(RAMS)); RAMS.append(self)
        self.proc = subprocess.Popen([os.path.join(H, "bin", "worldshepherd-ram"), "--listen", self.where, "--api", J.API], stdout=subprocess.DEVNULL, stderr=open(log, "w"))
        for _ in range(200):
            if "listening at" in open(log).read(): return
            time.sleep(0.05)
        sys.exit("worldshepherd-ram did not listen")
    def kill(self): self.proc.send_signal(signal.SIGKILL); self.proc.wait()
class Key(Q.EphemeralMlDsa65ReleaseSigner):
    """his signer, and it can be held while it signs"""
    def __init__(self): super().__init__(); self.at, self.go, self.made = threading.Event(), threading.Event(), []; self.go.set(); self.breaks = False
    def sign_release(self, m):
        self.at.set(); self.go.wait(30); s = super().sign_release(m); self.made.append(json.loads(m)["request_sha256"])
        if self.breaks: raise RuntimeError("simulated: no answer from the signer")
        return s
NOW = {}
def request(key, rid, chain=("SYNTHETIC", "CI"), **k):
    r, _, pub, now = his_request(signer=key, request_id=rid, chain=chain[0], network=chain[1], **k)
    NOW["now"] = now + timedelta(seconds=1)
    return r, {"HUMAN-MLDSA65-TEST": pub}
def signer(where, key, trust, name="signer", serve=True):
    s = QcryptoSigner(where, name, key, Q.CustodyPolicy.testnet_reference(), trust, now=lambda: NOW["now"]); SIGNERS.append(s)
    if serve: s.session(); threading.Thread(target=s.serve, daemon=True).start()
    return s
def value(ram, r, s=8):
    c = ram.session().read(J.JOBS, "value", J.job_id(r), after=0, wait_s=s)
    return json.loads(c[-1]["bag"]["result"]) if c else None
def asked(ram, r): J.Job(ram, r).ask()
def good(key, v): return bool(v) and Q.verify_release_receipt(v, key.public_key_bytes)

def his_service(chain):
    key = Key(); key.go.clear(); r, trust = request(key, "SAME", chain); at = os.path.join(T, "ledger-%s.json" % chain[0]); out = {}
    def call(n):
        try: out[n] = Q.ExternalCustodyService(ledger=Q.CustodyLedger(at), signer=key, policy=Q.CustodyPolicy.testnet_reference(), trusted_human_keys=trust).execute_release(deepcopy(r), now=NOW["now"])["state"]
        except Q.CustodyError as e: out[n] = type(e).__name__
    t = threading.Thread(target=call, args=("first",)); t.start(); key.at.wait(10); call("repeat"); key.go.set(); t.join(); call("afterwards")
    print("HIS   %-9s asked again while signing: %d signature made; first: %s; repeat: %s; afterwards: %s" % (chain[0], len(key.made), out["first"], out["repeat"], out["afterwards"]), flush=True)
try:
    chains = (("SYNTHETIC", "CI"), ("BITCOIN", "SIGNET"), ("ETHEREUM", "HOODI"))
    for c in chains: his_service(c)
    one = RamHost(); W = one.where; a, b = J.Ram(W), J.Ram(W)
    for c in chains:
        key = Key(); key.go.clear(); r, trust = request(key, "SAME-" + c[0], c); s = signer(W, key, trust)
        asked(a, r); key.at.wait(10)                         # the first is being signed
        asked(b, dict(reversed(list(r.items())))); asked(a, r); during = value(b, r, 0.3); key.go.set()
        va, vb = value(a, r), value(b, r)
        check(during is None and good(key, va) and va == vb and len(key.made) == 1, "1 %s: asked three times by two holders while it is being signed: one signature, and both read the same receipt, which his check verifies" % c[0]); s.end()
    # 2 many holders, three signers with the one key
    key = Key(); r, t = request(key, "M"); three = [signer(W, key, t, "s%d" % k) for k in range(3)]; hs = [J.Ram(W) for _ in range(8)]; got = {}
    ts = [threading.Thread(target=lambda k=k, h=h: (asked(h, r), got.__setitem__(k, value(h, r)))) for k, h in enumerate(hs)]; [x.start() for x in ts]; [x.join(20) for x in ts]
    check(len(key.made) == 1 and len(got) == 8 and all(v == got[0] for v in got.values()) and good(key, got[0]), "2 eight holders ask at once with three signers there: %d signature, one receipt" % len(key.made))
    # 3 it is asked for after the approval has expired
    keep = NOW["now"]; NOW["now"] += timedelta(hours=1); asked(b, r); check(value(b, r) == got[0] and len(key.made) == 1, "3 asked again an hour after its approval expired: the same receipt, not signed again"); NOW["now"] = keep
    # 4 an approval is used once: another request with the same approval, and another with the same request id
    r2 = dict(r, request_id="M-second"); asked(a, r2); v2 = value(a, r2)
    check("refused" in (v2 or {}) and len(key.made) == 1, "4 a second request with the same approval: %s; nothing signed" % (v2 or {}).get("refused"))
    name = a.session().read(J.JOBS, "value", J.job_id(used_once("approval", r["human_approval"]["approval_id"])), after=0, wait_s=3)
    check(bool(name) and name[-1]["bag"]["result"] == J.job_id(r), "4b the approval itself says which request it was used for")
    # 5 a request his rule refuses
    n = len(key.made); bad = []
    for f in (lambda q: q.__setitem__("broadcast_requested", True), lambda q: q["intent"].__setitem__("amount_atomic", 101), lambda q: q.__setitem__("unsigned_payload_b64url", "AAAA"), lambda q: q["preflight"].__setitem__("pause_ready", False)):
        q = deepcopy(r); q["request_id"] = "bad-%d" % len(bad); f(q); asked(a, q); bad.append(value(a, q))
    check(all("refused" in (v or {}) for v in bad) and len(key.made) == n, "5 four requests his rule refuses: refused, and nothing signed"); [s.end() for s in three]
    # 6 the signer gives no answer
    key = Key(); key.breaks = True; r, t = request(key, "NO-ANSWER"); s = signer(W, key, t); s2 = signer(W, key, t, "second"); asked(a, r); key.at.wait(10); time.sleep(0.5)
    asked(b, r); asked(a, r); check(value(b, r, 1) is None and len(key.made) == 1, "6 the signer gives no answer: not observed, however often it is asked, and neither signer signs it again"); s.end(); s2.end()
    # 7 the RAM moves while it is being signed
    key = Key(); key.go.clear(); r, t = request(key, "MOVES"); s = signer(W, key, t); asked(a, r); key.at.wait(10)
    two = RamHost(); s.fixed = two.where; one.kill(); c = J.Ram(two.where)
    for _ in range(100):                                     # its owner has asserted it there, before anybody asks
        if [x for x in c.session().read("ticketmanager") if x["instance"] == J.job_tag(J.job_id(r))]: break
        time.sleep(0.05)
    late = signer(two.where, key, t, "late"); asked(c, r); key.go.set(); v = value(c, r)
    check(good(key, v) and len(key.made) == 1, "7 the RAM moves while it is being signed, and it is asked for again where the RAM is next: %d signature, and its receipt is there" % len(key.made))
    # 8 the RAM moves after: request and approval are still used
    three = RamHost(); s.fixed = late.fixed = three.where; two.kill(); d = J.Ram(three.where)
    v3 = value(d, r); r2 = dict(r, request_id="MOVES-second"); asked(d, r2); w = value(d, r2)
    check(v3 == v and "refused" in (w or {}) and len(key.made) == 1, "8 the RAM moves again: the same receipt is there before anybody asks, and its approval is still used"); s.end(); late.end()
    # 9 many requests, one key, one human key each: three signers
    key = Key(); N = 300
    from cryptography.hazmat.primitives.asymmetric import mldsa
    human = mldsa.MLDSA65PrivateKey.generate(); real = mldsa.MLDSA65PrivateKey.generate
    import qcrypto_external_signer.synthetic as syn
    class One: generate = staticmethod(lambda: human)
    was, syn.MLDSA65PrivateKey = syn.MLDSA65PrivateKey, One
    rs = []
    for k in range(N): x, t = request(key, "MANY-%d" % k); rs.append(x)
    syn.MLDSA65PrivateKey = was
    ss = [signer(three.where, key, t, "m%d" % k) for k in range(3)]; t0 = time.time(); jobs = J.Jobs(d, rs); vals = jobs.all(); took = time.time() - t0
    ok = sum(good(key, json.loads(v["result"])) for v in vals.values()); by = [sum(v["by"] == s.who for v in vals.values()) for s in ss]
    check(len(vals) == ok == N == len(key.made) == len(set(key.made)), "9 %d requests, three signers (%s): %d signatures, each request signed once, %.2f s" % (N, " + ".join(map(str, by)), len(key.made), took)); [s.end() for s in ss]
finally:
    for r in RAMS:
        if r.proc.poll() is None: r.proc.kill()
print("ALL PASS" if not FAILS else "%d FAIL" % len(FAILS)); sys.exit(bool(FAILS))
