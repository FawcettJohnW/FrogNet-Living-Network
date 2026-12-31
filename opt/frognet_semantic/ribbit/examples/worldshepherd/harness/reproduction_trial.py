#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""reproduction_trial.py -- [A_REPRODUCTION_TRIAL_ACROSS_MACHINES_V1] Brandon Davis's reproduction package WS-RVP-001, run on
several machines from one request in WorldShepherd's RAM. The package is his and is run as it is supplied; what its results
mean is his to say. This program makes one request visible to the machines, and each machine's own files visible to everyone.

    reproduction_trial.py machine --label NAME --package ZIP     on each machine; leave it running (Ctrl-C ends it)
    reproduction_trial.py controller                             on one machine: the three trials, one after another
    reproduction_trial.py controller --trial clean|altered|moved     one of them

The facts (service "ws.reproduction"). Each has one owner, only its owner writes it, and it goes when its owner goes:
    (can, <label>)                       a machine's     what the package would run on there
    (request, <request>)                 the controller's    the package by its SHA-256, the experiment, the manifest and its SHA-256, the
                                         trial. It is there for as long as the trial is. It carries no command
    (running, <request>/<label>)         a machine's     it is running the package
    (file, <request>/<label>/<path>)     a machine's     one file it made, and its SHA-256
    (result, <request>/<label>)          a machine's     what it did, when, and the files it made. Written after them

A machine holds a read on (request). A request there is run, by every machine that sees it. A request that is gone is over:
the machine finishes the run it is in and takes its own facts of it away. The controller holds one read on the service and
knows the machines only by what they have written. When the RAM moves, each owner writes its own where the RAM is now. The
controller reads who is there when it writes the request, to say afterwards whose result is missing.

The kinds of trial are the classes below: Clean, Altered (one machine is given an extra copy of the ZIP with one byte changed;
a package whose hash is not the one named rejects itself, before it is unpacked) and Moved (the package is run again and again
until the RAM has moved; the run it was in when the RAM went is the one returned. The operator moves the RAM)."""
import argparse, base64, datetime, hashlib, io, json, os, platform, re, secrets, shutil, signal, socket, subprocess, sys, threading, time, zipfile
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in (H, os.path.join(H, "lib")):
    if d not in sys.path: sys.path.insert(0, d)
import ribbit
import ribbit_job as J

S = "ws.reproduction"
BUILD = "reproduction-trial 0.5 2026-12-30e [A_REPRODUCTION_TRIAL_ACROSS_MACHINES_V1]"
# what Brandon Davis named for revision 4.1 (30 Dec 2026)
PACKAGE = "7b5351f5b866043108d0998ec7844474990e78bb62603df613b0cb9a73768b6a"
EXPERIMENT = "synthetic-descriptive-run-001"
MANIFEST = "tools/research_validation/examples/frognet/manifest.json"
MANIFEST_SHA = "7b927734549ec3c33d78e7b6893d1e741239f233140ef699fddb3c5ba0a8ce34"
CAMPAIGN = "-m tools.research_validation.local_campaign --output local-campaign"     # the package's own one command, from its README
JSONSCHEMA = "4.26.0"
WORK = "/tmp/ws-reproduction"
LINE = 48000                                                     # one text on the wire is under 64 KB: a longer file is a list of them, in its one tuple


def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")
def say(who, text): print("[trial] %s %s: %s" % (time.strftime("%H:%M:%S"), who, text), flush=True)
def sha(b): return hashlib.sha256(b).hexdigest()


class Participant:
    """One thread's place in the RAM: its session, what it owns (kept here, outside the RAM) and its reads. No other thread
    uses it. What it owns goes with it. When the RAM moves it writes its own where the RAM is now, then reads."""

    def __init__(self, who):
        self.who, self.ram, self.own, self.on, self.read_to, self.moves, self.events = who, J.Ram(), {}, None, {}, 0, []

    def event(self, what, **more): self.events.append(dict({"at": now(), "event": what}, **more))

    def session(self):
        if self.on is None:
            m = self.ram.session()
            for (variable, instance), bag in self.own.items(): m.write(S, variable, instance, bag, own=True)
            self.on, self.read_to = m, {}
            if self.moves: self.moved_to()
        return self.on

    def owns(self, variable, instance, bag):
        self.own[(variable, instance)] = bag
        self.do(lambda m: m.write(S, variable, instance, bag, own=True))

    def gives_up(self, variable, instance):
        """it is no longer so: an empty cell is one that is gone"""
        if self.own.pop((variable, instance), None) is not None: self.do(lambda m: m.write(S, variable, instance, {}, own=True))

    def written(self, variable="", wait_s=ribbit.HOLD_S):
        """what was written to the family since this thread last read it in this memory: one read, held until there is something"""
        cells = self.do(lambda m: m.read(S, variable, "", after=self.read_to.get(variable, 0), wait_s=wait_s)) or []
        if cells: self.read_to[variable] = max(c["id"] for c in cells)
        return cells

    def do(self, what):
        """on the session. A session that has ended means the RAM went: that is said, and the next call is where it is now"""
        try: return what(self.session())
        except ribbit.RibbitError as e:
            if self.on is not None: self.moves += 1; self.moved_from()
            self.on = None; self.ram.gone(str(e).split(": ", 1)[-1]); self.ram.held_until_served()

    def moved_from(self): self.event("ram_gone")
    def moved_to(self): self.event("ram_there_again", own_facts_written_again=len(self.own))
    def close(self): self.ram.close(); self.on = None


class Worker(Participant):
    """The place of a machine's working thread. That the RAM moved is the machine's to say: its read is held, and it sees it at
    once. This thread comes to it when it next writes or reads, and says only that its own is written where the RAM is now."""
    def moved_from(self): pass
    def moved_to(self): self.event("its_facts_written_where_the_ram_is_now", facts=len(self.own))


# ---- the package ----------------------------------------------------------------------------------------------------

class Package:
    """The ZIP as this machine has it. It knows its own hash, and it is unpacked and run only when it is the one named."""
    copy = ""

    def __init__(self, path, here):
        self.path, self.here, self.zipped = path, here, open(path, "rb").read()
        self.sha256 = sha(self.zipped)

    def run(self, request, into, event):
        """[(what was seen, its files)]"""
        seen = {"expected_sha256": request["package_sha256"], "observed_sha256": self.sha256}
        if self.copy: seen["copy"] = self.copy
        if self.sha256 != request["package_sha256"]:
            event("package_rejected", observed_sha256=self.sha256)
            return dict(seen, status="REJECTED", why="the ZIP's SHA-256 is not the one named; it was not unpacked and nothing was run",
                        zip_on_the_machine_sha256_after=sha(open(self.path, "rb").read())), {}
        shutil.rmtree(into, ignore_errors=True); os.makedirs(into)
        try: return self._run(request, into, event, seen)
        finally: shutil.rmtree(into, ignore_errors=True)

    def _run(self, request, top, event, seen):
        with zipfile.ZipFile(io.BytesIO(self.zipped)) as z: z.extractall(top)
        while not os.path.isfile(os.path.join(top, "SHA256SUMS")):
            inside = os.listdir(top)
            if len(inside) != 1 or not os.path.isdir(os.path.join(top, inside[0])): return dict(seen, status="FAILED", why="no SHA256SUMS in the package"), {}
            top = os.path.join(top, inside[0])
        path = lambda name: os.path.join(top, name)
        listed = [(l.split(None, 1)[0], l.split(None, 1)[1].lstrip("*")) for l in open(path("SHA256SUMS"), encoding="utf-8").read().splitlines()]
        changed = lambda: [n for want, n in listed if not os.path.isfile(path(n)) or sha(open(path(n), "rb").read()) != want]
        seen.update(files_checked=len(listed), files_not_as_listed=changed(), manifest_sha256=sha(open(path(request["manifest"]), "rb").read()))
        if seen["files_not_as_listed"] or seen["manifest_sha256"] != request["manifest_sha256"]:
            return dict(seen, status="REJECTED", why="a file or the manifest is not what was named; the package was not run"), {}
        supplied = {os.path.relpath(os.path.join(d, f), top) for d, _, fs in os.walk(top) for f in fs}
        event("run_started"); t0, started = time.time(), now()
        p = subprocess.run([self.here.python] + self.here.campaign.split(), cwd=top, env=self.here.env, capture_output=True, text=True, errors="replace")
        event("run_finished", exit=p.returncode)
        files = {"console.log": (p.stdout + ("\n--- stderr ---\n" + p.stderr if p.stderr else "")).encode()}
        for d, _, fs in os.walk(top):
            for f in fs:
                name = os.path.relpath(os.path.join(d, f), top)
                if name not in supplied and "__pycache__" not in name: files["package-output/" + name] = open(os.path.join(d, f), "rb").read()
        return dict(seen, command="python " + self.here.campaign, exit=p.returncode, started_at=started, finished_at=now(), took_s=round(time.time() - t0, 3),
                    supplied_files_changed_by_the_run=changed(), status="COMPLETED" if p.returncode == 0 else "FAILED"), files


class AlteredCopy(Package):
    copy = "an extra copy of the ZIP, in memory, with one byte changed; the ZIP on the machine was not touched"

    def __init__(self, path, here):
        super().__init__(path, here); at = len(self.zipped) // 2
        self.zipped = self.zipped[:at] + bytes([self.zipped[at] ^ 1]) + self.zipped[at + 1:]; self.sha256 = sha(self.zipped)


# ---- the kinds of trial ----------------------------------------------------------------------------------------------

class Trial:
    number, name = 1, "clean"
    def __init__(self, request): self.request = request
    @classmethod
    def request_of(cls, a, machines): return {"trial": cls.name, "package_sha256": a.sha, "experiment": a.experiment, "manifest": a.manifest, "manifest_sha256": a.manifest_sha, "at": now()}
    def package(self, label): return Package                     # what a machine is given
    def expected(self, label): return "COMPLETED"                # what it should come to there
    def again(self, ram_moved): return False                     # whether a machine that has completed a run does another
    def every_machine_running(self, who): pass
    def performed(self, moves): return True

class Clean(Trial): pass

class Altered(Trial):
    number, name = 2, "altered"
    @classmethod
    def request_of(cls, a, machines): return dict(super().request_of(a, machines), altered_copy_on=a.altered or machines[-1])
    def package(self, label): return AlteredCopy if label == self.request["altered_copy_on"] else Package
    def expected(self, label): return "REJECTED" if label == self.request["altered_copy_on"] else "COMPLETED"

class Moved(Trial):
    number, name = 3, "moved"
    def again(self, ram_moved): return not ram_moved
    def every_machine_running(self, who):
        say(who, "EVERY MACHINE IS RUNNING. MOVE THE RAM NOW: in WorldShepherd's Admin, change the RAM host; or: fdf-app place worldshepherd general MACHINE --admin USER:PASSWORD   (Ctrl-C: this trial is not performed)")
    def performed(self, moves): return moves > 0

TRIALS = {t.name: t for t in (Clean, Altered, Moved)}


# ---- a machine -------------------------------------------------------------------------------------------------------

class Here:
    """what the package runs on, on this machine"""

    def __init__(self, a):
        self.python, self.campaign, self.work = a.python, a.campaign, os.path.join(WORK, a.label)
        os.makedirs(self.work, exist_ok=True)
        self.env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.work, "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
        self.look()                                              # which Python; then its own copy of jsonschema, a part of which is compiled for one Python
        self.lib = os.path.join(self.work, "jsonschema-%s-for-python-%s" % (JSONSCHEMA, self.version)); self.env["PYTHONPATH"] = self.lib; self.look()
        if not self.version: raise SystemExit("%s does not run here: name the Python the package is to run on with --python" % a.python)
        if tuple(int(x) for x in re.findall(r"\d+", self.version)[:2]) < (3, 12): raise SystemExit("the package needs Python 3.12 or newer and %s is %s: name a newer one with --python" % (a.python, self.version))
        if self.jsonschema != JSONSCHEMA:
            q = "The package needs jsonschema %s and this Python has %s that loads. Put it in %s, for this trial only? [y/N] " % (JSONSCHEMA, self.jsonschema or "none", self.lib)
            if not a.yes and input(q).strip().lower() not in ("y", "yes"): raise SystemExit("jsonschema %s is not here" % JSONSCHEMA)
            subprocess.run([a.python, "-m", "pip", "install", "-q", "--root-user-action=ignore", "--break-system-packages", "--upgrade", "--target", self.lib, "jsonschema==" + JSONSCHEMA]); self.look()
            if self.jsonschema != JSONSCHEMA: raise SystemExit("jsonschema %s could not be put in %s" % (JSONSCHEMA, self.lib))
        self.is_ = {"python": self.version, "jsonschema": self.jsonschema, "system": "%s %s" % (platform.system(), platform.machine())}

    def look(self):
        p = subprocess.run([self.python, "-c", "import sys\nfrom importlib.metadata import version\nprint(sys.version.split()[0])\ntry:\n import jsonschema\n print(version('jsonschema'))\nexcept ImportError: print('')"], env=self.env, capture_output=True, text=True)
        self.version, self.jsonschema = (p.stdout.split("\n") + ["", ""])[:2]


class Work(threading.Thread):
    """One request on this machine, from when it is seen until it is gone. Its own thread, with its own place in the RAM."""

    def __init__(self, machine, rid, request):
        super().__init__(daemon=True)
        self.machine, self.rid, self.trial, self.over = machine, rid, TRIALS[request["trial"]](request), False
        self.me = Worker(machine.who); self.at_first = machine.me.moves; self.me.event("request_seen")

    def run(self):
        me, label, request, mine = self.me, self.machine.who, self.trial.request, "%s/%s" % (self.rid, self.machine.who)
        package, runs = self.trial.package(label)(self.machine.path, self.machine.here), []
        me.event("package_hashed", observed_sha256=package.sha256)
        me.owns("running", mine, {"at": now()})
        while True:
            say(label, "%s: %s, run %d" % (self.trial.name, "an altered copy" if package.copy else "the package", len(runs) + 1))
            seen, files = package.run(request, os.path.join(self.machine.here.work, self.rid), me.event)
            runs.append({k: seen[k] for k in ("status", "exit", "started_at", "finished_at", "took_s") if k in seen})
            if seen["status"] != "COMPLETED" or self.over or not self.trial.again(self.machine.me.moves > self.at_first): break
        files["machine.json"] = (json.dumps(dict(seen, label=label, request=self.rid, trial=self.trial.name, environment=self.machine.here.is_, run_returned=len(runs), runs=runs), indent=2) + "\n").encode()
        for name, data in files.items(): me.owns("file", "%s/%s" % (mine, name), self.fact(data))
        me.event("files_written")
        events = sorted(me.events + [e for e in self.machine.me.events if e["at"] >= me.events[0]["at"]], key=lambda e: e["at"])
        me.owns("result", mine, {"status": seen["status"], "runs": len(runs), "files": {n: sha(d) for n, d in files.items()}, "environment": self.machine.here.is_, "events": events})
        say(label, "%s: %s; %d file(s)" % (self.trial.name, seen["status"], len(files)))
        while not self.over: me.written("request")               # its facts are there while the request is; when the RAM moves it writes them again
        for variable, instance in list(me.own): me.gives_up(variable, instance)
        me.close()

    @staticmethod
    def fact(data):
        try: text, kind = data.decode("utf-8"), "text"
        except UnicodeDecodeError: text, kind = base64.b64encode(data).decode(), "base64"
        return {"sha256": sha(data), kind: [text[i:i + LINE // 4] for i in range(0, len(text), LINE // 4)]}      # at most four bytes a character


class Machine:
    def __init__(self, a):
        self.who, self.path, self.here, self.work = a.label, os.path.abspath(a.package), Here(a), {}
        self.zip = Package(self.path, self.here).sha256; self.me = Participant(a.label)

    def run(self):
        self.me.owns("can", self.who, dict(self.here.is_, build=BUILD, package_sha256=self.zip))
        say(self.who, "%s; Python %s, jsonschema %s; its ZIP is %s; holding a read on the request" % (BUILD.split(" [")[0], self.here.version, self.here.jsonschema, self.zip[:16]))
        while True:
            for c in self.me.written("request"):
                rid, request = c["instance"], c.get("bag")
                if request and rid not in self.work: self.work[rid] = Work(self, rid, request); self.work[rid].start()
                elif not request and rid in self.work: self.work[rid].over = True        # its owner is done with it, or is gone

    def interrupted(self): shutil.rmtree(self.here.work, ignore_errors=True); say(self.who, "ended; nothing is left in %s" % self.here.work); return 0


# ---- the controller --------------------------------------------------------------------------------------------------

class Record:
    """One trial as the controller has read it. It writes itself down."""

    def __init__(self, me, trial, rid, machines, out):
        self.me, self.trial, self.rid, self.machines, self.moves0, self.first = me, trial, rid, machines, me.moves, len(me.events)
        self.running, self.gone, self.results, self.files = set(), set(), {}, {}; self.here = os.path.join(out, "trial-%d-%s" % (trial.number, trial.name)); self.out = out

    def read(self, c):
        variable, instance, bag = c["variable"], c["instance"], c.get("bag")
        if variable == "can":
            if not bag and instance in self.machines and instance not in self.results: self.gone.add(instance); self.me.event("machine_gone", machine=instance)
            elif bag: self.gone.discard(instance)
        elif instance.startswith(self.rid + "/") and bag:
            label, _, name = instance[len(self.rid) + 1:].partition("/")
            if variable == "running": self.running.add(label)
            elif variable == "file": self.files[(label, name)] = bag
            elif variable == "result" and label not in self.results:
                self.results[label] = bag; self.me.event("result_seen", machine=label); say(self.me.who, "%s: %s: %s, %d run(s)" % (self.trial.name, label, bag["status"], bag["runs"]))

    def whole(self, m): return m in self.results and all((m, n) in self.files for n in self.results[m]["files"])
    def every_machine_running(self): return self.running | set(self.results) | self.gone >= set(self.machines)
    def finished(self): return all(self.whole(m) or m in self.gone for m in self.machines)

    def write(self):
        """its files, a record of what happened, and whether it is what the trial expects"""
        core, not_what_it_said = {}, []
        for (m, name), bag in sorted(self.files.items()):
            data = "".join(bag["text"]).encode() if "text" in bag else base64.b64decode("".join(bag["base64"]))
            if sha(data) != bag["sha256"] or self.results.get(m, {}).get("files", {}).get(name) != bag["sha256"]: not_what_it_said.append("%s/%s" % (m, name)); continue
            p = os.path.join(self.here, m, name); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(data)
            if os.path.basename(name) == "result.json" and b'"deterministic_result"' in data: core.setdefault(sha(json.dumps(json.loads(data)["deterministic_result"], sort_keys=True).encode()), set()).add(m)
        moves = self.me.moves - self.moves0; status = {m: self.results[m]["status"] if m in self.results else "MISSING" for m in self.machines}
        performed = self.finished() and self.trial.performed(moves)
        ok = performed and not not_what_it_said and all(status[m] == self.trial.expected(m) for m in self.machines) and len(core) <= 1
        os.makedirs(os.path.join(self.out, "transport"), exist_ok=True)
        with open(os.path.join(self.out, "transport", "trial-%d-%s.json" % (self.trial.number, self.trial.name)), "w") as f:
            json.dump({"request_id": self.rid, "request": self.trial.request, "performed": performed, "as_expected": ok, "ram_moves": moves, "missing_outputs": [m for m in self.machines if not self.whole(m)], "files_not_what_their_machine_said": not_what_it_said,
                       "machines": {m: {"status": status[m], "runs": self.results.get(m, {}).get("runs", 0), "environment": self.results.get(m, {}).get("environment"), "events": self.results.get(m, {}).get("events", [])} for m in self.machines},
                       "deterministic_results": {k: sorted(v) for k, v in core.items()}, "controller_events": self.me.events[self.first:]}, f, indent=2)
        say(self.me.who, "trial %d, %s: %s; %s; %d different deterministic result(s); the RAM moved %d time(s)" % (self.trial.number, self.trial.name, "AS EXPECTED" if ok else "NOT AS EXPECTED" if performed else "NOT PERFORMED",
            ", ".join("%s %s" % (m, status[m]) for m in self.machines), len(core), moves))
        return ok, set(core)


class Controller:
    def __init__(self, a):
        self.who, self.a, self.me, self.record, self.done, self.core = "controller", a, Participant("controller"), None, {}, set()
        self.out = os.path.abspath(a.out or "ws-reproduction-" + time.strftime("%Y%m%d-%H%M%S")); os.makedirs(self.out)

    def run(self):
        there = {c["instance"]: c["bag"] for c in self.me.do(lambda m: m.read(S, "can")) or [] if c.get("bag")}; machines = sorted(there)
        say(self.who, "%s; %d machine(s) are there" % (BUILD.split(" [")[0], len(machines)))
        for m in machines: say(self.who, "%s: %s, Python %s, jsonschema %s, its ZIP is %s" % (m, there[m]["system"], there[m]["python"], there[m]["jsonschema"], there[m]["package_sha256"][:16]))
        if not machines: return 1
        for name in ([self.a.trial] if self.a.trial != "all" else TRIALS):
            rid = "%s-%s" % (name, secrets.token_hex(4)); trial = TRIALS[name](TRIALS[name].request_of(self.a, machines)); r = self.record = Record(self.me, trial, rid, machines, self.out)
            self.me.event("request_written", request=rid); self.me.owns("request", rid, trial.request); say(self.who, "trial %d, %s: request %s" % (trial.number, name, rid)); told = False
            while not r.finished():
                for c in self.me.written(): r.read(c)
                if r.every_machine_running() and not told: told = True; self.me.event("every_machine_running"); trial.every_machine_running(self.who)
            self.me.gives_up("request", rid); self.wrote(r)
        return self.end()

    def wrote(self, r): self.record = None; self.done[r.trial.name], core = r.write(); self.core |= core

    def interrupted(self):
        """the operator ended it. Its request goes with it, and the machines see that it is gone"""
        if self.record: self.record.finished = lambda: False; self.wrote(self.record)
        return self.end()

    def end(self):
        same = len(self.core) <= 1
        if len(self.done) > 1: say(self.who, "every completed run of every trial has the same deterministic result: %s" % same)
        for f in self.identifying(): say(self.who, "LOOK AT THIS BEFORE SENDING IT: %s" % f)
        made = shutil.make_archive(self.out, "zip", os.path.dirname(self.out), os.path.basename(self.out))
        say(self.who, "%s; the files are in %s" % ("; ".join("%s %s" % (n, "as expected" if k else "NOT as expected") for n, k in self.done.items()) or "no trial was finished", made))
        return 0 if self.done and all(self.done.values()) and same else 1

    def identifying(self):
        """a name of this machine or an address or a home directory in what is to be sent: said to the operator, never changed here"""
        name, found = socket.gethostname(), []
        for d, _, fs in os.walk(self.out):
            for f in fs:
                text = open(os.path.join(d, f), "rb").read().decode("utf-8", "replace")
                hits = ([name] if len(name) > 4 and name in text else []) + sorted(set(re.findall(r"\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2,3}\b|/(?:home|root)/[\w.-]*", text)))
                if hits: found.append("%s: %s" % (os.path.relpath(os.path.join(d, f), self.out), ", ".join(hits)))
        return found


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("role", choices=["machine", "controller"]); p.add_argument("--label", default="", help="machine: the name it is reported under"); p.add_argument("--package", default="")
    p.add_argument("--python", default="python3", help="machine: what the package runs on, 3.12 or newer"); p.add_argument("--yes", action="store_true", help="machine: put jsonschema in the trial's own directory without asking"); p.add_argument("--campaign", default=CAMPAIGN)
    p.add_argument("--trial", default="all", choices=["all"] + list(TRIALS)); p.add_argument("--altered", default="", help="controller: the machine given the altered copy (the last by name)")
    p.add_argument("--sha", default=PACKAGE); p.add_argument("--experiment", default=EXPERIMENT); p.add_argument("--manifest", default=MANIFEST); p.add_argument("--manifest-sha", default=MANIFEST_SHA); p.add_argument("--out", default="")
    A = p.parse_args()
    if A.role == "machine" and not (re.fullmatch(r"[A-Za-z0-9_-]+", A.label) and os.path.isfile(A.package)): p.error("machine needs --label NAME and --package ZIP")
    it = Machine(A) if A.role == "machine" else Controller(A); code = []
    def thread():
        try: code.append(it.run())
        except BaseException:
            import traceback; traceback.print_exc(); code.append(1)
    t = threading.Thread(target=thread, daemon=True); t.start()     # a read is held in the library: the program's first thread is free to hear the operator
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try: t.join()
    except KeyboardInterrupt: code.append(it.interrupted())
    sys.stdout.flush(); os._exit(code[-1] or 0)
