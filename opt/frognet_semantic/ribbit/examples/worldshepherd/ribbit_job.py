# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# ribbit_job.py -- WorldShepherd's job, as memory: what a holder and a provider's adapter use. [A_JOB_IS_ITS_VALUE_V1]
#
# A job is a value produced outside the memory, at a provider (Brandon Davis's hybrid quantum jobs: a circuit run at
# a quantum provider). The job itself is an object in WorldShepherd's RAM host (worldshepherd_ram.cpp, which says how
# it works). The rule is ARCHITECTURAL-HISTORY.md entry 33: the job is a value named by its own identity; it is asked
# for its value; the value is there, or producing it is the job's own behaviour; an empty read is "not observed",
# never "no job"; nothing is acknowledged and nothing about what was done is kept.
#
# The identity of a job is the JSON data its job tuple points to: one JSON object, whatever its asker says the job
# is. WorldShepherd names no field of it. Anyone derives from it, before anything runs (canonical, job_id, job_tag):
#     canonical  the identity as text: json.dumps(identity, sort_keys=True, separators=(",", ":")). Its numbers are
#                whole numbers; any other number is refused, because two programs do not write it the same way.
#                Its top-level keys are ASCII: a standing read does not carry any other today.
#     its id     SHA-256 of  "worldshepherd.job.v1" \n canonical       (lowercase hex)
#     its tag    SHA-256 of  "worldshepherd.tag.v1" \n id        what the adapter labels the run with at the provider
#
# The tuples, each written only by its owner:
#     (worldshepherd, job, <id>)                    the identity, as it is
#         the job's: a job asked for whose value is not there. A provider's adapter holds a read on this family.
#     (provider, <adapter>, <tag>)                  {"provider_id"[,"result","result_sha256"]}
#         the adapter's: what it has seen at the provider under that tag. No result: the provider has the run.
#         A result (text, with the SHA-256 of its bytes): the run is complete. The jobs hold one read on the generic
#         family (provider); what it is given carries the tag, so the job is told directly. An adapter says what the
#         provider shows under a tag when the job's tuple says the job is to be produced.
#     (jobmanager, value, <id>)                     {"job","tag","identity","provider_id","result","result_sha256","by"}
#         the job's value, written once by the job. (jobmanager, value) is the one family of every job's value: a
#         read held on it naming an id is that job's; a read held on the family is every job's, each cell its id.
#
# A holder:    ram = Ram(where)                            one session to WorldShepherd's RAM
#              job = Job(ram, identity)                    the job of that identity: job.id, job.tag, job.identity
#              job.value()                                 its value; asked, and when it is not there, read held until it is
#              job.ask()                                   asked once: its value or None
#              job.held(wait_s)                            one read held on (jobmanager, value, <id>): [] is "not observed"
#              ram.values(after, wait_s)                   one read held on (jobmanager, value): every job's value written past `after`
# An adapter:  Adapter(where, name).to_be_produced()       each job to be produced, as it is asked for (a standing read)
#              Adapter(where, name).says(tag, provider_id[, result])     its own tuple
#
# Ram() and Adapter(name=...) are programs on a node: WorldShepherd's RAM is found where the network serves it now
# (fdf_appram), and when it moves the holder asks the same job the same question where it is now. Ram("HOST:PORT")
# names one RAM host directly, for the simulator and the tests. A failure raises (ribbit.RibbitError names the RAM
# manager, the call and the cause). There is no second way.
import hashlib
import json
import os
import secrets
import sys
import time

import ribbit

BUILD = "worldshepherd-job 0.38 2026-12-12a [THE_JOBS_HOLD_ONE_READ_V1] [A_HELD_READ_IS_AN_OBJECT_V1] [A_JOBS_IDENTITY_IS_ITS_TUPLES_JSON_V1] [A_JOB_IS_ITS_VALUE_V1]"
APP, RAM = "worldshepherd", "general"
API = "/FawcettInnovations.RINA.ram_interface.php"      # fdfram.API: the endpoint every app's RAM answers
SERVICE = "worldshepherd"
JOBS = "jobmanager"                                     # (jobmanager, value, <job id>): written by the job when its value is there
PROVIDER = "provider"                                   # (provider, <adapter>, <tag>): what an adapter has seen at the provider under a tag


def _whole_numbers(j):
    if isinstance(j, float): raise ValueError("a job's identity holds whole numbers only: %r is not one" % j)
    if isinstance(j, dict):
        for k, v in j.items():
            if not isinstance(k, str): raise ValueError("a job's identity is JSON: the key %r is not text" % (k,))
            _whole_numbers(v)
    elif isinstance(j, (list, tuple)):
        for v in j: _whole_numbers(v)


def canonical(identity):
    """a job's identity as text, the same from every program: keys in order, no spaces, ASCII"""
    if not isinstance(identity, dict) or not identity: raise ValueError("a job's identity is one JSON object, not empty")
    _whole_numbers(identity)
    for k in identity:                                   # the RAM host says why (worldshepherd_ram.cpp, op=job)
        if not k.isascii(): raise ValueError("a job's identity has the top-level key %r, which is not ASCII: a standing read does not carry such a key today" % k)
    return json.dumps(identity, sort_keys=True, separators=(",", ":"))


def job_id(identity):
    """a job's id, from its identity"""
    return hashlib.sha256(("worldshepherd.job.v1\n" + canonical(identity)).encode("ascii")).hexdigest()


def job_tag(job):
    """a job's tag, from its id: what the provider's adapter labels the run with at the provider"""
    return hashlib.sha256(("worldshepherd.tag.v1\n" + job).encode("utf-8")).hexdigest()


def said(line):
    """one line, with the time, on this program's stderr"""
    print("[WS-JOB] %s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), line), file=sys.stderr, flush=True)


class Ram:
    """One session to WorldShepherd's RAM, opened where the RAM is now."""

    def __init__(self, where=None):
        self.fixed, self.memory, self.served = where, None, None

    def session(self):
        if self.memory is None:
            where = self.fixed
            if not where:                                # on a node: [A_PROGRAM_WAITS_FOR_ITS_RAM_BY_EVENTS_V1]
                _OPT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
                for d in (os.environ.get("FDF_PY") or os.path.join(_OPT, "fdf", "lib", "python"),
                          os.environ.get("FROGNET_CORE") or os.path.join(_OPT, "frognet_semantic", "core")):
                    if d not in sys.path: sys.path.insert(0, d)
                import fdf_appram
                self.served = fdf_appram.wait_served(APP, RAM, self.served)
                where = fdf_appram.where(APP, RAM)
                while not where:                         # nothing serves it now: held until what is served changes
                    said("WorldShepherd's RAM is served nowhere now; holding until it is")
                    self.served = fdf_appram.wait_served(APP, RAM, self.served)
                    where = fdf_appram.where(APP, RAM)
            host, port = where.rsplit(":", 1)
            self.memory = ribbit.Memory(host, int(port), API)
            said("%s: on WorldShepherd's RAM at %s" % (BUILD, where))
        return self.memory

    def gone(self, why, session=None):
        """the session ended under a call: the memory moved, or its RAM host ended. The next call opens where it is now.
        session: the one the call was made on (another thread may already have opened the next)."""
        said("the session to WorldShepherd's RAM ended (%s)" % why)
        m = self.memory
        if m is not None and (session is None or session is m):
            self.memory = None; m.close()

    def close(self):
        if self.memory is not None:
            self.memory.close(); self.memory = None

    def values(self, after=0, wait_s=ribbit.HOLD_S):
        """One read held on the generic family (jobmanager, value): every job's value written past `after` (a cell's
        "id"), each cell carrying its job's id as its "instance". For a holder of many jobs: one read, not one a job."""
        return self.session().read(JOBS, "value", "", after=after, wait_s=wait_s)


class Job:
    """A job, for a holder. A holder is whoever wants the job's value: the worker that first asked, or any other.
    The job is its identity: two Job objects of the same identity, in one program or two, are the same job."""

    def __init__(self, ram, identity):
        self.ram, self.identity = ram, json.loads(canonical(identity))
        self.id = job_id(self.identity)
        self.tag = job_tag(self.id)

    def ask(self):
        """The job is asked for its value, once: its value, or None -- it is not there, the job's tuple in
        (worldshepherd, job) says it is to be produced, and the job is told what adapters say under its tag."""
        m = self.ram.session()
        r = m.call("POST", m.api + "?op=job", canonical(self.identity))
        if not r.get("ok") or r.get("job") != self.id or r.get("tag") != self.tag:
            raise ribbit.RibbitError("%s op=job for job %s (tag %s) answered %s" % (m.where, self.id, self.tag, r))
        return r["value"]

    def held(self, wait_s=ribbit.HOLD_S):
        """One read held on (jobmanager, value) for this job's id, until its value is written, at most wait_s: the
        job's value tuple in a list, or [] -- not observed. [] says nothing about whether the provider has a run."""
        return self.ram.session().read(JOBS, "value", self.id, after=0, wait_s=wait_s)

    def value(self):
        """The job's value. Asked; when it is not there, a read is held on it until it is. When the memory moves
        under the read, the same job is asked the same question where the memory is now: that is all recovery is."""
        while True:
            m = None
            try:
                m = self.ram.session()
                v = self.ask()
                while v is None:
                    cells = self.held()
                    if cells: v = cells[-1]["bag"]
                return v
            except ribbit.RibbitError as e:
                if m is None:                            # it could not be opened where it is said to be: that is the failure
                    raise
                self.ram.gone(str(e), m)


class Jobs:
    """[THE_HOLDER_ASKS_AT_ONCE_AND_HOLDS_ONE_READ_V1] (0.38) A holder's jobs, many of them: every job asked in one lot, the
    calls in flight together on the session, and then ONE read held on the generic family (jobmanager, value); each
    cell it is given carries its job's id. When the memory moves under it, the jobs that have no value are asked
    the same question where the memory is now. (0.37's test holder asked one call at a time: 5,000 jobs took
    2.2 s to ask.)"""

    def __init__(self, ram, identities):
        self.ram = ram
        self.jobs = [Job(ram, i) for i in identities]
        self.by_id = {j.id: j for j in self.jobs}
        self.values = {}                                     # job id -> its value, as each is read
        self.moved = 0                                       # how many times the memory moved under it

    def ask(self):
        """every job that has no value yet is asked, all at once; those that have one are taken in"""
        m = self.ram.session()
        asking = [j for j in self.jobs if j.id not in self.values]
        for j, (_, r) in zip(asking, m.call_many("POST", m.api + "?op=job", [canonical(j.identity) for j in asking])):
            if not r.get("ok") or r.get("job") != j.id or r.get("tag") != j.tag:
                raise ribbit.RibbitError("%s op=job for job %s (tag %s) answered %s" % (m.where, j.id, j.tag, r))
            if r["value"] is not None: self.values[j.id] = r["value"]

    def all(self, each=None):
        """every job's value: {job id: value}. each(n): called when more have their value, with how many do."""
        while len(self.values) < len(self.jobs):
            m = None
            try:
                m = self.ram.session(); self.ask(); after = 0
                if each: each(len(self.values))
                while len(self.values) < len(self.jobs):
                    for c in self.ram.values(after=after):
                        after = max(after, c["id"])
                        if c["instance"] in self.by_id and c.get("bag"): self.values[c["instance"]] = c["bag"]
                    if each: each(len(self.values))
            except ribbit.RibbitError as e:
                if m is None: raise
                self.moved += 1; self.ram.gone(str(e), m)
        return self.values


class Adapter(Ram):
    """What a provider's adapter uses. <who> is its name and a random token made when it opens; only its session
    writes (provider, <who>, <tag>).
    [AN_ADAPTER_SAYS_A_RUN_ONCE_V1] (0.38) What it has said is its own: kept here, outside the RAM, and said again first
    in a memory that replaces the one it was on ([A_PARTICIPANT_KEEPS_ITS_OWN_OUTSIDE_THE_RAM_V1]). A job takes a run
    said before it was asked, so nothing is said twice in one memory to be heard. Its writes are posted, as every
    write is: nothing answers them. A tuple the RAM host refuses is counted by the session (refused())."""

    def __init__(self, where=None, name="adapter"):
        super().__init__(where)
        self.who = "%s-%s" % (name, secrets.token_hex(4))
        self.standing = None
        self._said = {}                                      # tag -> the bag of its own tuple

    def session(self):
        new = self.memory is None
        m = super().session()
        if new and self._said:                               # its own, said again first
            for tag, bag in list(self._said.items()): m.write(PROVIDER, self.who, tag, bag)
            said("%s: its %d own tuple(s) said again in this memory" % (self.who, len(self._said)))
        return m

    def to_be_produced(self, wait_s=None):
        """The jobs to be produced, written since the last call (the first call: every one there now): a list of
        {"job": its id, "tag": its tag, "identity": what its tuple points to}. Waits for one (wait_s: at most that
        long, then []). A job whose value arrived is no longer there."""
        if self.standing is None:
            self.standing = self.session().standing(SERVICE, "job", after=0)
        return [{"job": c["instance"], "tag": job_tag(c["instance"]), "identity": c["bag"]} for c in self.standing.cells(wait_s) if c.get("bag")]

    def says(self, tag, provider_id, result=None):
        """This adapter's own tuple for a tag: what it has seen at the provider. result None: the provider has the
        run (its provider_id). result (text): the run is complete, and that is its result. Written once; the same
        thing said again is not written again."""
        bag = {"provider_id": provider_id}
        if result is not None:
            bag["result"] = result
            bag["result_sha256"] = hashlib.sha256(result.encode("utf-8")).hexdigest()
        m = self.session()
        if self._said.get(tag) == bag: return
        self._said[tag] = bag
        m.write(PROVIDER, self.who, tag, bag)

    def refused(self):
        """how many of its writes the RAM host has refused on this session"""
        return self.session().refused()

    def gone(self, why, session=None):
        self.standing = None
        super().gone(why, session)
