#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""test_a_job_is_its_value.py -- [A_JOB_IS_ITS_VALUE_V1] the job of worldshepherd_ram.cpp, with ribbit_job.py, on one
worldshepherd-ram this test starts. The rule is ARCHITECTURAL-HISTORY.md entry 33.

    python3 harness/test_a_job_is_its_value.py [--workbench DIR] [--say]

  1  a job's identity is the JSON its job tuple points to; its id and tag are derived from that, the same by the RAM
     host and by anyone, whatever order its keys are written in and whatever fields it has
  2  a job nobody has produced: its value is null, a read held on it is empty, and its tuple says it is to be produced
  3  the adapter says the provider has the run: the job's value is still not there, and the held read is still empty
  4  another holder asks the same job the same question: the same job, the same tag, the same answer
  5  the adapter says the run is complete: every holder has the value; the held read gives the value tuple
  6  the job is no longer to be produced; asked again it gives its value; it has one value tuple
  7  nobody but the job writes its value; an adapter's tuple is its own; a result that is not its digest's is refused;
     an identity that is not an object, holds a number that is not whole, or has a top-level key that is not ASCII, is refused
  8  a job of another identity is another job: a run complete under one's tag is not the other's value
  9  a second complete run under the tag, with another provider id, changes nothing and is counted
 10  the memory is replaced under a holder's held read: the holder asks again where the memory is now and has the value
 11  in a memory where the adapter said the run before anybody asked, the job has its value when it is first asked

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
try:
    W = ram.where
    a_holder, b_holder, adapter = J.Jobs(W), J.Jobs(W), J.Adapter(W, "fixture")
    job, tag = J.job_id(IS), J.job_tag(J.job_id(IS))

    asked = a_holder.ask(IS)
    m = a_holder.session()
    backwards = m.call("POST", m.api + "?op=job", ' { "run" : "run-1", "scope":"fixture-project/fixture-backend" ,\n "circuit_sha256": "%s" } ' % CIRCUIT)
    odd = {"what": ["a/b \u00e9preuve \U0001f438", -7, 0, True, None, {"z": 1, "\u00e9": "\t\"q\""}], "shots": 64}
    odd_asked = a_holder.ask(odd)
    pointed = {c["instance"]: c["bag"] for c in m.read("worldshepherd", "job")}
    check(asked["job"] == job and asked["tag"] == tag and len(job) == 64 and len(tag) == 64 and job != tag
          and (backwards["job"], backwards["tag"]) == (job, tag) and J.job_id(a_job("run-2")) != job and J.job_id(a_job("run-1", shots=64)) != job
          and odd_asked["job"] == J.job_id(odd) and pointed == {job: IS, odd_asked["job"]: odd},
          "1 the job tuple points to the identity and nothing else; the RAM host and ribbit_job derive the same id and tag from it, keys in any order, any fields: job %s, tag %s" % (job, tag))
    unknown = a_holder.held(job, wait_s=0.5)
    wanted = adapter.to_be_produced(wait_s=5)
    if len(wanted) < 2: wanted += adapter.to_be_produced(wait_s=5)     # the two were written by two calls: one read or two
    check(asked["value"] is None and unknown == [] and sorted(wanted, key=lambda w: w["job"]) == sorted([{"job": job, "tag": tag, "identity": IS}, {"job": odd_asked["job"], "tag": odd_asked["tag"], "identity": odd}], key=lambda w: w["job"]),
          "2 not produced: value null, the held read is %s, and the adapter's read of the jobs to be produced gives it (with the other job asked for: %d)" % (json.dumps(unknown), len(wanted)))

    adapter.says(tag, "provider-run-1")
    has_it = a_holder.session().read("worldshepherd", "provider." + adapter.who)
    check(a_holder.ask(IS)["value"] is None and a_holder.held(job, wait_s=0.5) == []
          and [c["bag"] for c in has_it] == [{"provider_id": "provider-run-1"}] and has_it[0]["instance"] == tag,
          "3 the adapter's own tuple says the provider has the run; the job's value is not there and the held read is still []")

    second = b_holder.ask(IS)
    check(second == {"job": job, "tag": tag, "value": None} and adapter.to_be_produced(wait_s=0.5) == [],
          "4 another holder asking is the same job: same id, same tag, value null, and it is not listed to be produced a second time")

    got = {}
    ts = [threading.Thread(target=lambda k=k, h=h: got.__setitem__(k, h.value(IS))) for k, h in (("A", a_holder), ("B", b_holder))]
    for t in ts: t.start()
    time.sleep(0.3)                                           # both are holding their reads (nothing has been written for them)
    held_before = dict(got)
    adapter.says(tag, "provider-run-1", RESULT)
    for t in ts: t.join(10)
    value = {"job": job, "tag": tag, "identity": IS, "provider_id": "provider-run-1",
             "result": RESULT, "result_sha256": sha(RESULT.encode()), "by": adapter.who}
    complete = a_holder.held(job, wait_s=0.5)
    check(held_before == {} and got == {"A": value, "B": value} and [(c["variable"], c["instance"], c["bag"]) for c in complete] == [(job, "value", value)],
          "5 the adapter said the run complete: both holders' held reads gave the value, provider id %s, result %s" % (value["provider_id"], value["result_sha256"]))
    check([c["instance"] for c in a_holder.session().read("worldshepherd", "job")] == [odd_asked["job"]] and b_holder.ask(IS) == {"job": job, "tag": tag, "value": value}
          and len(a_holder.session().read("jobmanager", job)) == 1,
          "6 the job is no longer to be produced; asked again it gives its value; it has one value tuple")

    refused = []
    for who, s, v, i, bag in ((a_holder, "jobmanager", job, "value", {"result": "mine"}),
                              (a_holder, "worldshepherd", "provider." + adapter.who, tag, {"provider_id": "x"}),
                              (adapter, "worldshepherd", "provider." + adapter.who, tag, {"provider_id": "x", "result": "r", "result_sha256": "0" * 64}),
                              (adapter, "worldshepherd", "job", job, {"job": job})):
        try: who.session().write_landed(s, v, i, bag); refused.append(False)
        except ribbit.RibbitError: refused.append(True)
    for body in ('{"shots": 6.5}', '[1]', '{}', '{"a": 1, "a": 2}', '{"\\u00e9": 1}'):
        try: m.call("POST", m.api + "?op=job", body); refused.append(False)
        except ribbit.RibbitError as e: refused.append("HTTP 400" in str(e))
    try: J.job_id({"shots": 6.5}); refused.append(False)
    except ValueError: refused.append(True)
    check(refused == [True] * 10 and b_holder.ask(IS)["value"] == value,
          "7 refused: a holder writing the job's value; a holder writing the adapter's tuple; a result that is not its digest's; an adapter writing the job's tuple; an identity with a number that is not whole, one that is not an object, an empty one, one with a key twice, one with a top-level key that is not ASCII")

    j8 = a_holder.ask(a_job("run-8")); j8b = a_holder.ask(a_job("run-8", shots=64))
    adapter.says(j8b["tag"], "provider-run-8b", "the-other-job")
    check(j8["job"] != j8b["job"] and j8["tag"] != j8b["tag"] and a_holder.ask(a_job("run-8"))["value"] is None and a_holder.held(j8["job"], wait_s=0.5) == []
          and a_holder.ask(a_job("run-8", shots=64))["value"]["provider_id"] == "provider-run-8b",
          "8 the same job with one more field is another job: a run complete under its tag is its value, and the first job's held read is still []")

    adapter2 = J.Adapter(W, "second")
    adapter2.says(tag, "provider-run-OTHER", RESULT)
    st = ram.stats(a_holder.session(), lambda b: b.get("other_complete_runs_under_a_tag", 0) >= 1)
    check(b_holder.ask(IS)["value"] == value and st.get("other_complete_runs_under_a_tag") == 1 and st.get("jobs") == 4 and st.get("jobs_with_their_value") == 2,
          "9 a second complete run under the tag (another provider id) changes nothing and is counted: jobs %s, with their value %s, other complete runs under a tag %s"
          % (st.get("jobs"), st.get("jobs_with_their_value"), st.get("other_complete_runs_under_a_tag")))
    said = dict(identity=IS, canonical=J.canonical(IS), job=job, tag=tag, job_tuple=pointed[job], held_read_unknown=unknown, held_read_complete=complete)

    # ---- the memory is replaced ----------------------------------------------------------------------------------
    j10 = a_holder.ask(a_job("run-10"))
    got10 = {}
    t = threading.Thread(target=lambda: got10.__setitem__("v", a_holder.value(a_job("run-10")))); t.start()
    time.sleep(0.3)
    ram.kill(); ram.start()                                    # a new, empty memory at the same address
    adapter.gone("this test replaced the memory"); adapter2.close()
    wanted10 = []
    while j10["job"] not in [w["job"] for w in wanted10]:      # the holder asked again in the new memory: its job is to be produced there
        wanted10 += adapter.to_be_produced(wait_s=10)
        if not wanted10: break
    # what the adapter does then is its own business: it looks the tag up at the provider. Here the provider has the run complete.
    adapter.says(j10["tag"], "provider-run-10", "run-10-result")
    t.join(10)
    check(got10.get("v", {}).get("provider_id") == "provider-run-10" and got10["v"]["job"] == j10["job"] and got10["v"]["result"] == "run-10-result"
          and [w["job"] for w in wanted10] == [j10["job"]],
          "10 the memory was replaced under a held read: the holder asked the same job again in the new memory (the only job there), and has its value")

    j11_id = J.job_id(a_job("run-11")); j11_tag = J.job_tag(j11_id)
    adapter.says(j11_tag, "provider-run-11", "run-11-result")     # the adapter says its own again, before anybody asks
    first = b_holder_new = J.Jobs(W).ask(a_job("run-11"))
    check(first["job"] == j11_id and (first["value"] or {}).get("provider_id") == "provider-run-11" and adapter.to_be_produced(wait_s=0.5) == [],
          "11 the adapter said the run before anybody asked in this memory: the job has its value when first asked, and was never listed to be produced")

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
        holder_a, holder_b = J.Jobs(W), J.Jobs(W)
        mock = P.MockProvider(P.Mode.DEDUPE)
        his = {"scope": scope, "circuit_sha256": circuit, "run": "workbench-1"}     # the identity: here, what his Job is, and a name for the run
        ja = holder_a.ask(his)                                 # worker A asks the job; it is to be produced
        pjob = P.Job(scope, ja["tag"], circuit)                # his Job: the tag is the job's own
        wa = mock.claim(pjob, "worker-A")
        sent = mock.send(wa, "first"); pid = mock.arrive(pjob, "first")     # accepted by the provider before it is visible
        mock.link("worker-A", False); holder_a.close()         # the acknowledgement is lost, and so is worker A
        wb = mock.claim(pjob, "worker-B")
        jb = holder_b.ask(his)       # worker B asks the same job
        o1 = observe(mock, wb)                                 # his lookup cannot say: nothing is said
        held1 = holder_b.held(jb["job"], wait_s=0.5)
        mock.publish(pjob); o2 = observe(mock, wb)             # the run becomes visible
        held2 = holder_b.held(jb["job"], wait_s=0.5)
        mock.complete(pjob, b"fixture-shot-counts:00=32;11=32"); o3 = observe(mock, wb)
        v = holder_b.value(his)
        claim = {"scope": v["identity"]["scope"], "tag": v["tag"], "provider_id": v["provider_id"], "circuit_sha256": v["identity"]["circuit_sha256"], "result_sha256": v["result_sha256"]}
        plan = {(scope, ja["tag"]): (circuit, 1)}
        counted = C.verify(mock.receipts(), plan, [claim])
        check(sent and pid and jb == {"job": ja["job"], "tag": ja["tag"], "value": None} and (o1.status, held1) == ("unknown", []) and (o2.status, held2) == ("queued", [])
              and o3.status == "done" and v["provider_id"] == pid and counted == {"jobs": 1, "accepted": 1, "completed": 1, "verified_claims": 1},
              "12 his lost-acknowledgement case through the memory: worker B read not observed and held, then had the value of provider id %s; his checker: %s" % (pid, json.dumps(counted, sort_keys=True)))
        mock.inject_unsafe_retry_for_test(pjob)                # his negative control: the provider accepts the same tag twice
        try: C.verify(mock.receipts(), plan, [claim]); rejected = ""
        except ValueError as e: rejected = str(e)
        check(rejected == "duplicate provider acceptance" and holder_b.ask(his)["value"] == v and len(holder_b.held(jb["job"], wait_s=0.5)) == 1,
              "13 his negative control: the job still shows one value, and his checker rejects the provider's ledger: %s" % rejected)
    if A.say:
        print(json.dumps(said, indent=1))
finally:
    ram.kill()
    print("logs in", T)
print("ALL PASS" if not FAILS else "FAILED: %d" % len(FAILS)); sys.exit(1 if FAILS else 0)
