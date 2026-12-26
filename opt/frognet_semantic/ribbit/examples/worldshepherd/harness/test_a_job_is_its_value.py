#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""test_a_job_is_its_value.py -- [A_JOB_IS_ITS_VALUE_V1] the job of worldshepherd_ram.cpp, with ribbit_job.py, on one
worldshepherd-ram this test starts. The rule is ARCHITECTURAL-HISTORY.md entry 33.

    python3 harness/test_a_job_is_its_value.py [--workbench DIR] [--say]

  1  a job's identity is the JSON its job tuple points to; its id and tag are derived from that, the same by the RAM
     host and by anyone, whatever order its keys are written in and whatever fields it has
  2  a job nobody has produced: its value is null, a read held on it is empty, its tuple says it is to be produced,
     and the jobs hold one read on the generic family (provider)
  3  the adapter says the provider has the run: the job's value is still not there, and the held read is still empty
  4  another holder asks the same job the same question: the same job, the same tag, the same answer
  5  the adapter says the run is complete: every holder has the value; the held read gives the value tuple
  6  the job is no longer to be produced; asked again it gives its value; it has one value tuple
  7  nobody but the job writes its value; an adapter's tuple is its own; a result that is not its digest's is refused;
     an identity that is not an object, holds a number that is not whole, or has a top-level key that is not ASCII, is refused
  8  a job of another identity is another job: a run complete under one's tag is not the other's value
  9  the job has one owner: another adapter is not given it, and a complete run it writes in its own space changes nothing in the job
 10  the memory is replaced under a holder's held read: the holder asks again where the memory is now and has the value
 11  the memory is replaced again and nobody asks: the owner asserts what it owns, and the job is there with its value;
     a job nobody has asked for has no owner, and nothing is said about it

--workbench DIR is Brandon Davis's offline provider workbench (provider.py, check_receipts.py), unmodified. With it:

 12  his mock provider (atomic-dedupe mode) behind an adapter, his lost-acknowledgement case: worker A's request is
     accepted and A is lost; worker B asks the same job, reads "not observed" and holds; the run becomes visible and
     completes; B has the value. His checker counts one acceptance and verifies the result claim made from the value
 13  his negative control: the provider is made to accept the same tag twice. The job still shows one value, and his
     checker rejects the provider's ledger

--say prints, for the one fixture job, its identity, id and tag, and the held read of it unknown and complete.
"""
import argparse, hashlib, json, os, signal, socket, subprocess, sys, tempfile, threading, time
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [H, os.path.join(H, "lib")]
import ribbit
import ribbit_job as J

ap = argparse.ArgumentParser()
ap.add_argument("--workbench", help="Brandon Davis's offline provider workbench, unpacked (provider.py, check_receipts.py)")
ap.add_argument("--say", action="store_true", help="print the fixture job's id, tag and held reads")
ap.add_argument("--ram", default=os.environ.get("WS_RAM_HOST") or os.path.join(H, "bin", "worldshepherd-ram"))
A = ap.parse_args()
T = tempfile.mkdtemp(prefix="ws-job-")
FAILS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)
def sha(b): return hashlib.sha256(b).hexdigest()


class RamOnAKeptSocket:
    """worldshepherd-ram on a listening socket this test keeps, so a memory can be replaced at the same address"""
    def __init__(self):
        self.sock = socket.socket(); self.sock.bind(("127.0.0.1", 0)); self.sock.listen(64); self.sock.set_inheritable(True)
        self.where = "127.0.0.1:%d" % self.sock.getsockname()[1]; self.proc = None; self.n = 0
    def start(self):
        self.n += 1; self.log = os.path.join(T, "worldshepherd-ram-%d.log" % self.n)
        self.proc = subprocess.Popen([A.ram, "--listen", self.where, "--api", J.API], pass_fds=[self.sock.fileno()],
                                     env=dict(os.environ, RIBBIT_LISTEN_FD=str(self.sock.fileno())), stdout=subprocess.DEVNULL, stderr=open(self.log, "w"))
        for _ in range(100):                                  # until it says it is listening, in its own log
            if "listening at" in open(self.log).read(): return
            if self.proc.poll() is not None: break
            time.sleep(0.05)
        sys.exit("worldshepherd-ram did not listen at %s: %s" % (self.where, open(self.log).read()[-400:]))
    def kill(self):
        self.proc.send_signal(signal.SIGKILL); self.proc.wait()
    def stats(self, m, until):
        """the host's stats cell, read and then held until `until(bag)` (the host writes it on its own schedule)"""
        cells = [c for c in m.read("worldshepherd", "stats") if c.get("bag")]
        for _ in range(4):
            if cells and until(cells[-1]["bag"]): break
            more = [c for c in m.read("worldshepherd", "stats", after=max([c["id"] for c in cells] + [0]), wait_s=10) if c.get("bag")]
            cells = more or cells
        return cells[-1]["bag"]

ram = RamOnAKeptSocket(); ram.start()
CIRCUIT = sha(b"offline-circuit-fixture-v2")
def a_job(run, **more): return dict({"scope": "fixture-project/fixture-backend", "circuit_sha256": CIRCUIT, "run": run}, **more)
IS = a_job("run-1")
RESULT = "fixture-shot-counts:00=32;11=32"
def host_said(what):
    """the RAM host's own log says it (the job's lines)"""
    return what in open(ram.log).read()
try:
    W = ram.where
    ram_a, ram_b, adapter = J.Ram(W), J.Ram(W), J.Adapter(W, "fixture")
    job_a, job_b = J.Job(ram_a, IS), J.Job(ram_b, dict(reversed(list(IS.items()))))    # one job, held by two; the second writes its keys the other way round
    job, tag = job_a.id, job_a.tag
    m = ram_a.session()

    first = job_a.ask()
    backwards = m.call("POST", m.api + "?op=job", ' { "run" : "run-1", "scope":"fixture-project/fixture-backend" ,\n "circuit_sha256": "%s" } ' % CIRCUIT)
    odd = J.Job(ram_a, {"what": ["a/b épreuve \U0001f438", -7, 0, True, None, {"z": 1, "é": "\t\"q\""}], "shots": 64})
    odd.ask()
    pointed = {c["instance"]: c["bag"] for c in m.read("worldshepherd", "job")}
    check(len(job) == 64 and len(tag) == 64 and job != tag and (job_b.id, job_b.tag) == (job, tag) and (backwards["job"], backwards["tag"]) == (job, tag)
          and J.Job(ram_a, a_job("run-2")).id != job and J.Job(ram_a, a_job("run-1", shots=64)).id != job and pointed == {job: IS, odd.id: odd.identity},
          "1 the job tuple points to the identity and nothing else; the RAM host and ribbit_job derive the same id and tag from it, keys in any order, any fields: job %s, tag %s" % (job, tag))
    unknown = job_a.held(wait_s=0.5)
    wanted = adapter.to_be_produced(wait_s=5)
    if len(wanted) < 2: wanted += adapter.to_be_produced(wait_s=5)     # the two were written by two calls: one read or two
    check(first is None and unknown == [] and sorted(wanted, key=lambda w: w["job"]) == sorted([{"job": job, "tag": tag, "identity": IS}, {"job": odd.id, "tag": odd.tag, "identity": odd.identity}], key=lambda w: w["job"])
          and host_said("the jobs hold one read on (provider)"),
          "2 not produced: value null, the held read is %s, the adapter's read of the jobs to be produced gives it, and the jobs hold one read on (provider)" % json.dumps(unknown))

    adapter.claim(wanted)                                     # it owns them: nobody else's word on them is taken
    adapter.says(tag, "provider-run-1")
    has_it = m.read("provider", adapter.who, "", after=0, wait_s=5)   # the adapter's write is posted: a read held until it is there
    check(job_a.ask() is None and job_a.held(wait_s=0.5) == [] and [(c["instance"], c["bag"]) for c in has_it] == [(tag, {"provider_id": "provider-run-1"})],
          "3 the adapter's own tuple says the provider has the run; the job's value is not there and the held read is still []")

    check(job_b.ask() is None and adapter.to_be_produced(wait_s=0.5) == [] and open(ram.log).read().count("the jobs hold one read on (provider)") == 1,
          "4 another holder asking is the same job: value null, it is not listed to be produced a second time, and the jobs still hold one read")

    got = {}
    ts = [threading.Thread(target=lambda k=k, j=j: got.__setitem__(k, j.value())) for k, j in (("A", job_a), ("B", job_b))]
    for t in ts: t.start()
    time.sleep(0.3)                                           # both are holding their reads (nothing has been written for them)
    held_before = dict(got)
    adapter.says(tag, "provider-run-1", RESULT)
    for t in ts: t.join(10)
    value = {"job": job, "tag": tag, "identity": IS, "provider_id": "provider-run-1", "result": RESULT, "result_sha256": sha(RESULT.encode()), "by": adapter.who}
    complete = job_a.held(wait_s=0.5)
    check(held_before == {} and got == {"A": value, "B": value} and [(c["variable"], c["instance"], c["bag"]) for c in complete] == [("value", job, value)]
          and [(c["instance"], c["bag"]) for c in ram_b.values(wait_s=0.5)] == [(job, value)],
          "5 the adapter said the run complete: the jobs' read told the job of its tag, and both holders' held reads gave them its value, as did one read on (jobmanager, value): provider id %s, result %s" % (value["provider_id"], value["result_sha256"]))
    check([c["instance"] for c in m.read("worldshepherd", "job")] == [odd.id] and job_b.ask() == value and len(m.read("jobmanager", "value", job)) == 1,
          "6 the job is no longer to be produced; asked again it gives its value; it has one value tuple")

    refused = []
    for who, s, v, i, bag in ((ram_a, "jobmanager", "value", job, {"result": "mine"}),
                              (ram_a, "provider", adapter.who, tag, {"provider_id": "x"}),
                              (adapter, "provider", adapter.who, tag, {"provider_id": "x", "result": "r", "result_sha256": "0" * 64}),
                              (adapter, "worldshepherd", "job", job, {"job": job})):
        try: who.session().write_landed(s, v, i, bag); refused.append(False)
        except ribbit.RibbitError: refused.append(True)
    for body in ('{"shots": 6.5}', '[1]', '{}', '{"a": 1, "a": 2}', '{"\\u00e9": 1}'):
        try: m.call("POST", m.api + "?op=job", body); refused.append(False)
        except ribbit.RibbitError as e: refused.append("HTTP 400" in str(e))
    try: J.job_id({"shots": 6.5}); refused.append(False)
    except ValueError: refused.append(True)
    check(refused == [True] * 10 and job_b.ask() == value,
          "7 refused: a holder writing the job's value; a holder writing the adapter's tuple; a result that is not its digest's; an adapter writing the job's tuple; an identity with a number that is not whole, one that is not an object, an empty one, one with a key twice, one with a top-level key that is not ASCII")

    j8, j8b = J.Job(ram_a, a_job("run-8")), J.Job(ram_a, a_job("run-8", shots=64))
    j8.ask(); j8b.ask()
    adapter.claim(adapter.to_be_produced(wait_s=5) + [{"job": j8b.id, "tag": j8b.tag, "identity": j8b.identity}])
    adapter.says(j8b.tag, "provider-run-8b", "the-other-job")
    check(j8.id != j8b.id and j8.tag != j8b.tag and j8b.value()["provider_id"] == "provider-run-8b" and j8.ask() is None and j8.held(wait_s=0.5) == [],
          "8 the same job with one more field is another job: a run complete under its tag is its value, and the first job's held read is still []")

    adapter2 = J.Adapter(W, "second")
    not_its_own = adapter2.claim([{"job": job, "tag": tag, "identity": IS}]) == []
    try: adapter2.says(tag, "provider-run-OTHER", RESULT); not_its_own = False
    except J.NotItsOwner: pass
    adapter2.session().write("provider", adapter2.who, tag, {"provider_id": "provider-run-OTHER", "result": RESULT, "result_sha256": sha(RESULT.encode())})
    both = {a.who: c["bag"]["provider_id"] for a in (adapter, adapter2) for c in m.read("provider", a.who, tag, after=0, wait_s=5)}   # posted: held until there
    st = ram.stats(m, lambda b: b.get("jobs_with_their_value", 0) >= 2)
    check(not_its_own and job_b.ask() == value and both == {adapter.who: "provider-run-1", adapter2.who: "provider-run-OTHER"} and st.get("jobs") == 4 and st.get("jobs_with_their_value") == 2,
          "9 the job has one owner: another adapter is not given it, and a complete run it writes in its own space all the same changes nothing in the job; each adapter's tuple is in the memory for anyone to read: %s" % sorted(both.values()))
    said = dict(identity=IS, canonical=J.canonical(IS), job=job, tag=tag, job_tuple=pointed[job], held_read_unknown=unknown, held_read_complete=complete)

    # ---- the memory is replaced ----------------------------------------------------------------------------------
    j10 = J.Job(ram_a, a_job("run-10")); j10.ask()
    got10 = {}
    def holds10():                                             # [A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1] its read fails when the memory
        while "v" not in got10:                                # goes; this holder then asks the same job where the memory is next
            try: got10["v"] = j10.value()
            except ribbit.RamNotAvailable as e: got10.setdefault("failed", []).append(str(e)); ram_a.held_until_served()
    t = threading.Thread(target=holds10); t.start()
    time.sleep(0.3)
    ram.kill(); ram.start()                                    # a new, empty memory at the same address
    adapter.gone("this test replaced the memory"); adapter2.close()
    wanted10 = []
    while {j10.id, odd.id, j8.id} - {w["job"] for w in wanted10}:    # the holder asked again in the new memory, and the owner asserted its own
        more = adapter.to_be_produced(wait_s=10)
        if not more: break
        wanted10 += more
    # what the adapter does then is its own business: it looks the tag up at the provider. Here the provider has the run complete.
    adapter.claim(wanted10)
    adapter.says(j10.tag, "provider-run-10", "run-10-result")
    t.join(10)
    check(bool(got10.get("failed")) and got10.get("v", {}).get("provider_id") == "provider-run-10" and got10["v"]["job"] == j10.id and got10["v"]["result"] == "run-10-result"
          and sorted(w["job"] for w in wanted10) == sorted([j10.id, odd.id, j8.id]),
          "10 the memory was replaced under a held read: the read failed at once (%s), the holder asked the same job again in the new memory and has its value; the only other jobs there are the two the adapter owns and has not finished, which it asserted" % (got10.get("failed") or ["it did not fail"])[0][:70])

    v10 = got10["v"]
    ram.kill(); ram.start(); adapter.gone("this test replaced the memory again")
    adapter.session()                                          # its owner attaches; no holder has asked in this memory
    seen = J.Ram(W); there = [c["bag"] for c in seen.session().read("jobmanager", "value", j10.id, after=0, wait_s=5)]
    j11 = J.Job(seen, a_job("run-11"))
    nobodys = adapter.claim([{"job": j11.id, "tag": j11.tag, "identity": j11.identity}]) == []
    try: adapter.says(j11.tag, "provider-run-11", "run-11-result"); nobodys = False
    except J.NotItsOwner: pass
    check(there == [v10] and nobodys and adapter.refused() == 0,
          "11 the memory was replaced again: its owner asserted the job and it is there with the same value, before anybody asked; a job nobody asked for has no owner")

    if A.workbench:
        sys.path.insert(0, os.path.abspath(A.workbench))
        import provider as P                                   # his, unmodified
        import check_receipts as C
        scope, circuit = "fixture-project/fixture-backend", sha(b"offline-circuit-fixture-v2")
        def observe(mock, writer):
            """the thin binding: what his provider shows a worker, said as the adapter's own tuple. "unknown" is said as nothing."""
            o = mock.read(writer)
            if o.status in ("queued", "running"): adapter.says(o.job.tag, o.provider_id)
            elif o.status == "done": adapter.says(o.job.tag, o.provider_id, o.result.decode("ascii"))
            return o
        ram_wa, ram_wb = J.Ram(W), J.Ram(W)
        mock = P.MockProvider(P.Mode.DEDUPE)
        his = {"scope": scope, "circuit_sha256": circuit, "run": "workbench-1"}     # the identity: here, what his Job is, and a name for the run
        ja = J.Job(ram_wa, his); ja.ask()                      # worker A asks the job; it is to be produced
        adapter.claim([{"job": ja.id, "tag": ja.tag, "identity": his}])     # his one provider's adapter owns it, whichever worker asks
        pjob = P.Job(scope, ja.tag, circuit)                   # his Job: the tag is the job's own
        wa = mock.claim(pjob, "worker-A")
        sent = mock.send(wa, "first"); pid = mock.arrive(pjob, "first")     # accepted by the provider before it is visible
        mock.link("worker-A", False); ram_wa.close()           # the acknowledgement is lost, and so is worker A
        wb = mock.claim(pjob, "worker-B")
        jb = J.Job(ram_wb, his); b_first = jb.ask()            # worker B asks the same job
        o1 = observe(mock, wb)                                 # his lookup cannot say: nothing is said
        held1 = jb.held(wait_s=0.5)
        mock.publish(pjob); o2 = observe(mock, wb)             # the run becomes visible
        held2 = jb.held(wait_s=0.5)
        mock.complete(pjob, b"fixture-shot-counts:00=32;11=32"); o3 = observe(mock, wb)
        v = jb.value()
        claim = {"scope": v["identity"]["scope"], "tag": v["tag"], "provider_id": v["provider_id"], "circuit_sha256": v["identity"]["circuit_sha256"], "result_sha256": v["result_sha256"]}
        plan = {(scope, ja.tag): (circuit, 1)}
        counted = C.verify(mock.receipts(), plan, [claim])
        check(sent and pid and (jb.id, jb.tag, b_first) == (ja.id, ja.tag, None) and (o1.status, held1) == ("unknown", []) and (o2.status, held2) == ("queued", [])
              and o3.status == "done" and v["provider_id"] == pid and counted == {"jobs": 1, "accepted": 1, "completed": 1, "verified_claims": 1},
              "12 his lost-acknowledgement case through the memory: worker B read not observed and held, then had the value of provider id %s; his checker: %s" % (pid, json.dumps(counted, sort_keys=True)))
        mock.inject_unsafe_retry_for_test(pjob)                # his negative control: the provider accepts the same tag twice
        try: C.verify(mock.receipts(), plan, [claim]); rejected = ""
        except ValueError as e: rejected = str(e)
        check(rejected == "duplicate provider acceptance" and jb.ask() == v and len(jb.held(wait_s=0.5)) == 1,
              "13 his negative control: the job still shows one value, and his checker rejects the provider's ledger: %s" % rejected)
    if A.say:
        print(json.dumps(said, indent=1))
finally:
    ram.kill()
    print("logs in", T)
print("ALL PASS" if not FAILS else "FAILED: %d" % len(FAILS)); sys.exit(1 if FAILS else 0)
