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
#     (worldshepherd, provider.<adapter>, <tag>)    {"provider_id"[,"result","result_sha256"]}
#         the adapter's: what it has seen at the provider under that tag. No result: the provider has the run.
#         A result (text, with the SHA-256 of its bytes): the run is complete.
#     (jobmanager, <id>, value)                     {"job","tag","identity","provider_id","result","result_sha256","by"}
#         the job's value, written once by the job.
#
# A holder:    Jobs(where).value(identity)                 the value; asked, and when it is not there, read held until it is
#              Jobs(where).ask(identity)                   asked once: {"job","tag","value": the value or None}
#              Jobs(where).held(job, wait_s)               one read held on (jobmanager, <job>): [] is "not observed"
# An adapter:  Adapter(where, name).to_be_produced()       each job to be produced, as it is asked for (a standing read)
#              Adapter(where, name).says(tag, provider_id[, result])     its own tuple
#
# Jobs() and Adapter(name=...) are programs on a node: WorldShepherd's RAM is found where the network serves it now
# (fdf_appram), and when it moves the holder asks the same job the same question where it is now. Jobs("HOST:PORT")
# names one RAM host directly, for the simulator and the tests. A failure raises (ribbit.RibbitError names the RAM
# manager, the call and the cause). There is no second way.
import hashlib
import json
import os
import secrets
import sys
import time

import ribbit

BUILD = "worldshepherd-job 0.33 2026-12-11b [A_JOBS_IDENTITY_IS_ITS_TUPLES_JSON_V1] [A_JOB_IS_ITS_VALUE_V1]"
APP, RAM = "worldshepherd", "general"
API = "/FawcettInnovations.RINA.ram_interface.php"      # fdfram.API: the endpoint every app's RAM answers
SERVICE = "worldshepherd"
JOBS = "jobmanager"                                     # (jobmanager, <job id>, value): written by the job when its value is there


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


class _OnTheMemory:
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

    def gone(self, why):
        """the session ended under a call: the memory moved, or its RAM host ended. The next call opens where it is now."""
        said("the session to WorldShepherd's RAM ended (%s)" % why)
        if self.memory is not None:
            self.memory.close(); self.memory = None

    def close(self):
        if self.memory is not None:
            self.memory.close(); self.memory = None


class Jobs(_OnTheMemory):
    """What a holder uses. A holder is whoever wants the job's value: the worker that first asked, or any other."""

    def ask(self, identity):
        """The job of that identity is asked for its value, once: {"job": its id, "tag": its tag, "value": its value, or None}.
        None: it is not there, and the job's tuple in (worldshepherd, job) says it is to be produced."""
        m = self.session()
        r = m.call("POST", m.api + "?op=job", canonical(identity))
        if not r.get("ok"):
            raise ribbit.RibbitError("%s op=job refused: %s" % (m.where, r))
        return {"job": r["job"], "tag": r["tag"], "value": r["value"]}

    def held(self, job, wait_s=ribbit.HOLD_S):
        """One read held on (jobmanager, <job>) until something is written there, at most wait_s: the job's value
        tuple in a list, or [] -- not observed. [] says nothing about whether the provider has a run."""
        return self.session().read(JOBS, job, "", after=0, wait_s=wait_s)

    def value(self, identity):
        """The job's value. Asked; when it is not there, a read is held on it until it is. When the memory moves
        under the read, the same job is asked the same question where the memory is now: that is all recovery is."""
        while True:
            try:
                asked = self.ask(identity)
                if asked["value"] is not None:
                    return asked["value"]
                while True:
                    cells = self.held(asked["job"])
                    if cells:
                        return cells[-1]["bag"]
            except ribbit.RibbitError as e:
                if self.memory is None:                  # it could not be opened where it is said to be: that is the failure
                    raise
                self.gone(str(e))


class Adapter(_OnTheMemory):
    """What a provider's adapter uses. <who> is its name and a random token made when it opens; only its session
    writes (worldshepherd, provider.<who>)."""

    def __init__(self, where=None, name="adapter"):
        super().__init__(where)
        self.who = "%s-%s" % (name, secrets.token_hex(4))
        self.standing = None

    def to_be_produced(self, wait_s=None):
        """The jobs to be produced, written since the last call (the first call: every one there now): a list of
        {"job": its id, "tag": its tag, "identity": what its tuple points to}. Waits for one (wait_s: at most that
        long, then []). A job whose value arrived is no longer there."""
        if self.standing is None:
            self.standing = self.session().standing(SERVICE, "job", after=0)
        return [{"job": c["instance"], "tag": job_tag(c["instance"]), "identity": c["bag"]} for c in self.standing.cells(wait_s) if c.get("bag")]

    def says(self, tag, provider_id, result=None):
        """This adapter's own tuple for a tag: what it has seen at the provider. result None: the provider has the
        run (its provider_id). result (text): the run is complete, and that is its result. Returns once the memory
        has it; a tuple the RAM host refuses raises."""
        bag = {"provider_id": provider_id}
        if result is not None:
            bag["result"] = result
            bag["result_sha256"] = hashlib.sha256(result.encode("utf-8")).hexdigest()
        return self.session().write_landed(SERVICE, "provider." + self.who, tag, bag)

    def gone(self, why):
        self.standing = None
        super().gone(why)
