#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""job_run.py -- [A_JOB_RUN_ACROSS_MACHINES_V1] WorldShepherd's jobs across machines, through the Role's RAM where the
network serves it. The job is worldshepherd_ram.cpp's ([A_JOB_IS_ITS_VALUE_V1]); this is to jobs what race.py is to
tickets. Everything goes through the shared memory, and held reads are the only trigger.

    job_run.py holder   [RAM_HOST:PORT] [--name NAME]     on each machine that asks jobs for their values; leave it running
    job_run.py adapter  [RAM_HOST:PORT] [--name NAME]     on each machine that stands for a provider; leave it running
    job_run.py controller [RAM_HOST:PORT] --jobs N        on one machine: one run among the holders and adapters there
    job_run.py controller [RAM_HOST:PORT] --end           tell every holder and adapter to stop

With no RAM_HOST:PORT the RAM is found where the network serves it now and followed when it moves (a node). With one,
that RAM host is used (the simulator and the tests).

What a run is. The controller reads who is there, and writes one go that names the run, the number of jobs and the
holders. EVERY holder asks EVERY job of the run for its value -- N jobs, the same N identities from each holder, which
is a replacement worker asking the same job the same question, H times over -- and reads the values with one read on
(jobmanager, value). An adapter has a provider inside it that keys on the tag: a tag it has not run is run once and
given a provider id and a result; a tag it has run is answered with the run it has. It claims the jobs it reads in
(worldshepherd, job), and for each it owns it says what its provider shows. Each holder writes one result: how many values it has and a
digest of them. Each adapter keeps its ledger in its own tuple: runs accepted, and tags.

The verdict is PASS when every holder has a value for every job, every holder's digest is the same (they all read the
same value of each job), the memory holds exactly N values for the run, and no provider ran a tag twice. Each job is executed by its owner: with more than one adapter the runs are divided among them.

The tuples, each written only by its owner (service "ws.jobrun"):
    (ws.jobrun, can, <who>)             {"role": "holder" | "adapter", "build", "machine"}      who is there; gone with its session
    (ws.jobrun, go, <controller>)       {"run", "jobs", "holders": [...]}  or  {"end": true}    the controller's instruction
    (ws.jobrun, result.<run>, <who>)    {"jobs", "values", "digest", "asked_s", "valued_s", "moved"}   a holder's result
    (ws.jobrun, ledger, <who>)          {"accepted", "tags", "said"}                            an adapter's provider's ledger
"""
import argparse, hashlib, json, os, secrets, socket, sys, threading, time
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in (H, os.path.join(H, "lib")):
    if d not in sys.path: sys.path.insert(0, d)
import ribbit
import ribbit_job as J

S = "ws.jobrun"
BUILD = J.BUILD


def say(who, text):
    print("[jobs] %s: %s" % (who, text), flush=True)


def this_machine():
    """this machine's name: a node's, FrogNetHost.<name>, or the host's"""
    return socket.gethostname()


class Mine:
    """[A_PARTICIPANT_KEEPS_ITS_OWN_OUTSIDE_THE_RAM_V1] What this program has written, kept here and written again in the
    memory it is on next. (John, 30 Nov 2026: "Keep track of your own memory outside the RAM. On failover, reassert
    your memory, then look for the others.")"""

    def __init__(self, ram, who):
        self.ram, self.who, self.kept, self.said_in = ram, who, {}, None

    def keep(self, variable, instance, bag, own=False):
        self.kept[(variable, instance)] = (bag, own)
        self.session().write(S, variable, instance, bag, own=own)

    def session(self):
        """the session, with everything this program keeps written in the memory it is to"""
        m = self.ram.session()
        if self.said_in is not m:
            first = self.said_in is None
            self.said_in = m
            for (variable, instance), (bag, own) in list(self.kept.items()):
                m.write(S, variable, instance, bag, own=own)
            if not first:
                say(self.who, "THE NETWORK EVENT: WorldShepherd's RAM is a new memory; %d tuple(s) of its own written in it again" % len(self.kept))
        return m

    def after(self, variable, marks, wait_s=ribbit.HOLD_S):
        """the family's cells written after this program's mark in the memory it is on, held until there are some"""
        m = self.session()
        cells = m.read(S, variable, "", after=marks.get(id(m), 0), wait_s=wait_s)
        if cells: marks[id(m)] = max(c["id"] for c in cells)
        return cells


def goes_on(ram, who, e):
    """[A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1] (John, 12 Dec 2026: "If the ram is not available the service fails. It
    does not wait.") A call this program made failed. What it does about it is its own: it says so, lets the session
    go, holds a read on where the platform says the RAM is served, and goes round to make its call again. With one
    RAM host's address given and nothing answering there, it ends."""
    say(who, "a call failed: %s" % str(e).split(": ", 1)[-1][:200])
    ram.gone(str(e))
    if ram.fixed:
        there = J.Ram(ram.fixed)                             # does anything answer there. What this program asserts there is its next call's
        try: there.session(); there.close()
        except ribbit.RamNotAvailable as none:
            say(who, "no RAM manager at %s (%s): it ends" % (ram.fixed, none)); raise SystemExit(1)
        return
    ram.held_until_served()


def identity(run, n):
    return {"run": run, "n": n}


def holder(a):
    who = "%s-%s" % (a.name or this_machine(), secrets.token_hex(4)); ram = J.Ram(a.ram or None); mine = Mine(ram, who)
    mine.keep("can", who, {"role": "holder", "build": BUILD, "machine": this_machine(), "pid": os.getpid()}, own=True)
    say(who, "holder; %s; RAM %s; holding a read on the go" % (BUILD.split(" [")[0], a.ram or "found and followed"))
    marks, done = {}, set()
    marks[id(mine.session())] = max([c["id"] for c in mine.session().read(S, "go")] + [0])      # a go from before this holder is not its
    while True:
        try:
            gos = mine.after("go", marks)
        except ribbit.RibbitError as e:
            goes_on(ram, who, e); continue
        for go in gos:
            g = go.get("bag") or {}
            if g.get("end"):
                say(who, "told to end"); return
            if not g or g["run"] in done or who not in g.get("holders", []):
                continue
            done.add(g["run"])
            run, n = g["run"], int(g["jobs"])
            jobs = J.Jobs(ram, [identity(run, k) for k in range(n)]); by_id = jobs.by_id
            t0, first = time.time(), []
            say(who, "run %s: asking %d job(s) for their values, all at once" % (run, n))
            while True:
                try:
                    mine.session()
                    values = jobs.all(each=lambda have: first.append(time.time() - t0) if not first else None)   # asked at once; one read on (jobmanager, value)
                    break
                except ribbit.RibbitError as e:                 # the RAM went under it: the jobs with no value are asked where it is next
                    goes_on(ram, who, e)
                    say(who, "run %s: %d of %d valued; asking the rest where the RAM is served now" % (run, len(jobs.values), n))
            asked_s, moved = first[0], jobs.moved
            valued_s = time.time() - t0
            digest = hashlib.sha256("\n".join("%s %s %s" % (i, values[i]["provider_id"], values[i]["result_sha256"]) for i in sorted(values)).encode()).hexdigest()
            wrong = sum(1 for i, v in values.items() if v["identity"] != by_id[i].identity or v["tag"] != by_id[i].tag
                        or hashlib.sha256(v["result"].encode()).hexdigest() != v["result_sha256"])
            mine.keep("result." + run, who, {"jobs": n, "values": len(values), "wrong": wrong, "digest": digest, "asked_s": round(asked_s, 3), "valued_s": round(valued_s, 3), "moved": moved})
            say(who, "run %s: %d of %d valued in %.3f s (asked in %.3f s); %d not its own job's; the memory moved %d time(s)" % (run, len(values), n, valued_s, asked_s, wrong, moved))


class Provider:
    """A provider that keys on the tag: one run a tag, however many times it is submitted."""

    def __init__(self, name):
        self.name, self.runs, self.accepted, self.submitted = name, {}, 0, 0

    def submit(self, tag, what):
        self.submitted += 1
        if tag not in self.runs:
            self.accepted += 1
            self.runs[tag] = ("%s-run-%d" % (self.name, self.accepted), "result of " + J.canonical(what))
        return self.runs[tag]


def adapter(a):
    ad = J.Adapter(a.ram or None, a.name or this_machine()); who = ad.who; mine = Mine(ad, who); provider = Provider(who)
    mine.keep("can", who, {"role": "adapter", "build": BUILD, "machine": this_machine(), "pid": os.getpid()}, own=True)
    say(who, "adapter; %s; RAM %s; its provider keys on the tag; holding a read on the jobs to be produced" % (BUILD.split(" [")[0], a.ram or "found and followed"))
    ended = threading.Event()

    def told_to_end():                                              # the go, on its own session: an adapter is told only to end
        r = J.Ram(a.ram or None); marks = {}
        while not ended.is_set():
            try:
                m = r.session()
                for c in m.read(S, "go", "", after=marks.setdefault(id(m), max([x["id"] for x in m.read(S, "go")] + [0])), wait_s=ribbit.HOLD_S):
                    marks[id(m)] = max(marks[id(m)], c["id"])
                    if (c.get("bag") or {}).get("end"): ended.set()
            except ribbit.RibbitError as e:
                goes_on(r, who, e)
    threading.Thread(target=told_to_end, daemon=True).start()
    said = 0
    while not ended.is_set():
        try:
            mine.session()
            listed = ad.to_be_produced(wait_s=ribbit.HOLD_S)
            for job in ad.claim(listed):                            # for every job it owns: what its provider shows under the tag
                pid, result = provider.submit(job["tag"], job["identity"])
                ad.says(job["tag"], pid, result); said += 1         # written once: said before, it is in this memory already
            if listed:
                mine.keep("ledger", who, {"accepted": provider.accepted, "tags": len(provider.runs), "submitted": provider.submitted, "said": said})
        except ribbit.RibbitError as e:
            goes_on(ad, who, e)
            say(who, "its provider has %d run(s); it holds its read on the jobs where the RAM is served now" % provider.accepted)
    say(who, "told to end; its provider accepted %d run(s) for %d tag(s), submitted %d time(s)" % (provider.accepted, len(provider.runs), provider.submitted))


def controller(a):
    who = "controller-%s" % secrets.token_hex(4); ram = J.Ram(a.ram or None); mine = Mine(ram, who)
    if a.end:
        mine.keep("go", who, {"end": True, "at": time.time()}); mine.session().write_landed(S, "go", who, {"end": True, "at": time.time()})
        say(who, "every holder and adapter is told to end"); return 0
    m = mine.session()
    there = {c["instance"]: c["bag"] for c in m.read(S, "can") if c.get("bag")}
    holders = sorted(w for w, b in there.items() if b.get("role") == "holder"); adapters = sorted(w for w, b in there.items() if b.get("role") == "adapter")
    say(who, "%s; RAM %s; %d holder(s) present: %s; %d adapter(s) present: %s" % (BUILD.split(" [")[0], a.ram or "found and followed", len(holders), " ".join(holders), len(adapters), " ".join(adapters)))
    if not holders or not adapters:
        say(who, "a run needs at least one holder and one adapter: start them (job_run.py holder, job_run.py adapter) and run this again"); return 2
    run = secrets.token_hex(4); n = a.jobs; t0 = time.time()
    ledger0 = {c["instance"]: c["bag"] for c in m.read(S, "ledger") if c.get("bag")}
    mine.keep("go", who, {"run": run, "jobs": n, "holders": holders, "at": t0})
    say(who, "run %s: go written; %d holder(s) each ask %d job(s); waiting for %d result(s)" % (run, len(holders), n, len(holders)))
    results, marks, moved = {}, {}, 0
    while len(results) < len(holders):
        try:
            for c in mine.after("result." + run, marks):
                if c.get("bag") and c["instance"] not in results:
                    results[c["instance"]] = c["bag"]; b = c["bag"]
                    say(who, "result %d of %d: %s: %d of %d valued in %.3f s" % (len(results), len(holders), c["instance"], b["values"], b["jobs"], b["valued_s"]))
            waiting = [w for w in holders if w not in results]
            if waiting and not moved:                               # in the memory the run started in: a holder whose session ended is gone, and so is its result
                still = {c["instance"] for c in mine.session().read(S, "can")}
                for w in [w for w in waiting if w not in still]:
                    results[w] = {"jobs": n, "values": 0, "wrong": 0, "digest": "", "asked_s": 0, "valued_s": 0, "moved": 0, "gone": True}
                    say(who, "%s is no longer there: it has no result" % w)
            elif waiting and time.time() - t0 > 30:
                say(who, "run %s: still waiting for %s" % (run, " ".join(waiting)))
        except ribbit.RibbitError as e:
            moved += 1; goes_on(ram, who, e); marks = {}
    took = time.time() - t0
    in_memory, ledgers = None, {}
    while in_memory is None:
        try:
            m = mine.session()
            mine_ids = {J.job_id(identity(run, k)) for k in range(n)}
            in_memory = sum(1 for c in m.read("jobmanager", "value") if c["instance"] in mine_ids and c.get("bag"))
            ledgers = {c["instance"]: c["bag"] for c in m.read(S, "ledger") if c.get("bag")}
        except ribbit.RibbitError as e:
            moved += 1; goes_on(ram, who, e)
    digests = sorted({r["digest"] for r in results.values()})
    twice = {w: b["accepted"] - b["tags"] for w, b in ledgers.items()}
    accepted = {w: b["accepted"] - ledger0.get(w, {}).get("accepted", 0) for w, b in ledgers.items()}
    ok = (all(r["values"] == n and not r.get("wrong") for r in results.values()) and len(digests) == 1 and (in_memory == n or moved)
          and all(t == 0 for t in twice.values()) and bool(ledgers))
    slowest = max(r["valued_s"] for r in results.values())
    out = {"run": run, "jobs": n, "holders": len(holders), "adapters": len(adapters), "asks": n * len(holders),
           "valued_by_every_holder": sum(1 for r in results.values() if r["values"] == n), "values_not_their_jobs": sum(r.get("wrong", 0) for r in results.values()),
           "holders_read_the_same_values": len(digests) == 1, "values_in_the_memory": in_memory,
           "runs_accepted_by_each_provider": accepted, "tags_a_provider_ran_twice": sum(twice.values()),
           "memory_replaced_during_the_run": max([moved] + [r.get("moved", 0) for r in results.values()]),
           "jobs_per_s": round(n / slowest, 1) if slowest else 0, "asks_per_s": round(n * len(holders) / slowest, 1) if slowest else 0,
           "slowest_holder_s": slowest, "controller_s": round(took, 3), "builds": sorted({b.get("build", "").split(" [")[0] for b in there.values()} | {BUILD.split(" [")[0]}),
           "verdict": "PASS" if ok else "FAIL"}
    say(who, "run %s: %d job(s), each asked by %d holder(s): every holder has all its values: %s; all holders read the same values: %s; values in the memory %d; a provider ran a tag twice: %d"
        % (run, n, len(holders), out["valued_by_every_holder"] == len(holders), out["holders_read_the_same_values"], in_memory, out["tags_a_provider_ran_twice"]))
    print(json.dumps(out), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("role", choices=["holder", "adapter", "controller"]); p.add_argument("ram", nargs="?", default="", help="RAM_HOST:PORT; none: the RAM is found and followed (a node)")
    p.add_argument("--name", default=""); p.add_argument("--jobs", type=int, default=100); p.add_argument("--end", action="store_true")
    A = p.parse_args()
    sys.exit({"holder": holder, "adapter": adapter, "controller": controller}[A.role](A) or 0)
