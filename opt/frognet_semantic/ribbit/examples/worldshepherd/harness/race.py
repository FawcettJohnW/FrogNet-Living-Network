# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# race.py -- many SARAs, on as many machines as you like, claiming the same tickets at the same moment.
# Everything goes through the memory: nobody is told another machine's name, and nothing polls.
# [A_PARTICIPANT_KEEPS_ITS_OWN_OUTSIDE_THE_RAM_V1] Each program keeps what it wrote outside the RAM. When the RAM host is
# changed or restarted under a race, each says what the network event was, writes its own again in the new memory,
# then reads what the others wrote there, and the race finishes with a verdict. No RAM_HOST:PORT: the RAM is found
# and followed (on a node). A RAM_HOST:PORT is that one address (a test's).
#
#   on every machine that takes part (any number of times per machine):
#       python3 race.py claimant  [RAM_HOST:PORT]
#   on one machine, once the claimants are up:
#       python3 race.py controller [RAM_HOST:PORT] [--claimants N] --tickets K --store memory|sql|postgres [--threads T] [--label TEXT]
#
#   a claimant   writes (ws.race, can, <who>) = what it is, then holds a read on (ws.race, go): the controller's
#                instruction. When one is written it claims every ticket named, in its own random order (on T threads
#                when the go says so: a SARA serving T requests at once, on its one session), through the
#                store named, and writes (ws.race, result.<run>, <who>) = what it won and how long it took. Then it
#                holds the read again. It ends when a go says {"end": true}.
#   the controller  reads (ws.race, can): the claimants that are there (with --claimants N it holds a read until N are), registers K tickets (it is the
#                issuer), writes the go, holds a read on (ws.race, result.<run>) until N results are there, and says
#                whether every ticket was won exactly once, and the claims per second.
#
# RAM_HOST:PORT is an fdf-ram. --store memory: RibbitClaimStore, the tickets are its cells
# --store sql      Brandon's PostgresClaimStore, unmodified, its four SQL calls converted to cells (ticket_sql.py):
#                  no PostgreSQL anywhere
# claimant --store-ram HOST:PORT: the address this SARA reaches the store's RAM manager at, when it is not the one
#                  the race itself uses (the simulator gives each SARA its own shaped link to the store)
# --store postgres Brandon's PostgresClaimStore, unmodified: each claimant and the controller connect to the Postgres
#                  named by their own WS_PG_DSN (never written to the memory). The go still comes through the memory.
import faulthandler
import argparse, collections, hashlib, json, os, random, re, secrets, sys, threading, time

import ribbit
from ribbit_claim_store import APP, BUILD, RamNotAvailable, RibbitClaimStore, record

from ribbit_claim_store import API
S = "ws.race"


threading.stack_size(256 * 1024)   # a call in flight has its own thread; a call's thread needs little
# [A_THREAD_STARTS_WHEN_THE_MACHINE_CAN_START_IT_V1] (John's nodes, 2026-11-30: a claimant of a 400,000-ticket race on
# BABox asked for a thread for each claim in flight and ended in "can't start new thread". John: "If it can't start a
# new thread, it should wait until it can. The other threads will exit sooner or later.") A thread the machine
# cannot start now is started when one already started has ended: that ending is the event. Nothing is counted in
# advance and nothing polls; how many are in flight at once is what the machine gives.
def start_all(jobs, what, thread=threading.Thread):
    """a thread for each (function, arguments) of `jobs`, each started when the machine can start it; the threads"""
    started, said, reaped = [], False, 0
    for fn, args in jobs:
        while True:
            w = thread(target=fn, args=args)           # a thread whose start failed cannot be started again: a new one
            try:
                w.start(); started.append(w); break
            except RuntimeError as e:
                # a thread that has ended still holds its place until it is joined (Python 3.13): those are given back first
                ended = [x for x in started[reaped:] if not x.is_alive()]
                if ended:
                    for x in ended: x.join()
                    while reaped < len(started) and not started[reaped].is_alive(): reaped += 1
                    continue
                alive = next((x for x in started[reaped:] if x.is_alive()), None)
                if alive is None:
                    raise RuntimeError("race: this machine starts no thread at all for %s (%s)" % (what, e))
                if not said:
                    said = True
                    print("[race] %s: this machine starts no more threads now (%d in flight): each further one starts when one in flight has ended"
                          % (what, sum(1 for x in started[reaped:] if x.is_alive())), flush=True)
                alive.join()
    return started


def at_once(asked, count):
    """how many threads make `count` calls when a number was asked for"""
    return max(1, min(asked or count, count))


# [A_THREAD_WHEN_ONE_IS_NEEDED_V1] (John's nodes, 2026-12-01: a claimant started one thread for each of 400,000 tickets.
# Seattle7's kernel refused it more ("fork rejected by pids controller"), four claimants ended with "Segmentation
# fault", and here seven claimants of 160,000 tickets took 140 s that way and 40 s on 64 threads each.) John's rule
# for pools, 2026-10-17: "Up when you need one then down when idle for 1M", grown when work has waited. The calls are
# handed over in batches. A batch nobody has taken within WAITED_S has waited: one more thread is started. A thread
# with nothing to take for IDLE_S ends. --threads N is N threads, no more and no fewer.
WAITED_S, IDLE_S, BATCH = 0.05, 60.0, 64

def run_each(items, fn, asked, what, quiet=False):
    """fn(item) for every item, each started when a thread is free for it; what each returned, in no order"""
    import queue
    out, failed, lock, no_ram = [], [], threading.Lock(), []
    def some(mine):
        got = []
        try:
            for x in mine:
                try: got.append(fn(x))
                except RamNotAvailable: no_ram.append(x)       # [A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1] this thread's call failed: it goes on to its next
        except Exception as e:
            failed.append(e); raise
        finally:
            with lock: out.extend(got)
    if asked:
        n = at_once(asked, len(items))
        for w in start_all([(some, (items[k::n],)) for k in range(n)], what): w.join()
    else:
        q, took, live, most = queue.SimpleQueue(), threading.Event(), [0], [0]
        def worker():
            try:
                while True:
                    try: mine = q.get(timeout=IDLE_S)
                    except queue.Empty: return             # idle for a minute: this thread ends
                    if mine is None: return
                    took.set(); some(mine)
            finally:
                with lock: live[0] -= 1
        def one_more():
            w = threading.Thread(target=worker, daemon=True)
            try: w.start()
            except RuntimeError: return False                  # the machine starts no more now: those running take it
            with lock: live[0] += 1; most[0] = max(most[0], live[0])
            return True
        for k in range(0, len(items), BATCH):
            took.clear(); q.put(items[k:k + BATCH])
            while not took.wait(WAITED_S):                     # it has waited: a thread is needed
                if failed: break
                if not one_more() and not live[0]:
                    raise RuntimeError("race: %s: this machine starts no thread at all" % what)
        while True:                                            # every batch is taken; the threads end as they finish
            with lock: n = live[0]
            if not n: break
            for _ in range(n): q.put(None)
            time.sleep(0.01)
        if not quiet:
            print("[race] %s: %d call(s) on at most %d thread(s) at once, each started when a call had waited %d ms" % (what, len(items), most[0], int(1000 * WAITED_S)), flush=True)
    if failed:
        raise RuntimeError("race: %s: %d thread(s) failed; the first: %r" % (what, len(failed), failed[0]))
    if no_ram:                                                 # the calls that failed because the RAM was not available: this program's one
        sara = THIS_SARA[0]                                    # thread holds a read on its SARA's presence tuple, and they are made then
        print(time.strftime("%H:%M:%S ") + "[race] %s: %d call(s) failed because the RAM was not available; made again when this program's SARA is on a memory" % (what, len(no_ram)), file=sys.stderr, flush=True)
        sara.held_until_on_a_memory()
        out += run_each(no_ram, fn, asked, what, quiet)
    return out


def open_memory(hostport):
    """a session of one's own on the RAM at an address (the acceptance study's SARAs: their instructions and results)"""
    host, port = hostport.rsplit(":", 1)
    return ribbit.Memory(host, int(port), API)


def held(memory, variable, last):
    """the family's cells written after `last`, held until there are some"""
    while True:
        cells = memory.read(S, variable, "", after=last, wait_s=ribbit.HOLD_S)
        if cells:
            return cells


def make_store(kind, where, who):
    if kind == "memory":
        return GoesOn(RibbitClaimStore(where, name=who))
    if kind == "sql":
        import ticket_sql
        from worldshepherd_sara.connector_ticket_postgres import PostgresClaimStore
        return PostgresClaimStore(ticket_sql.connection_factory(where, name=who))
    if kind == "postgres":
        import psycopg2
        from worldshepherd_sara.connector_ticket_postgres import PostgresClaimStore
        dsn = os.environ.get("WS_PG_DSN")
        if not dsn:
            raise RuntimeError("race: --store postgres needs WS_PG_DSN in this process's environment")
        return PostgresClaimStore(lambda: psycopg2.connect(dsn))
    raise RuntimeError("race: no store called %r" % kind)


def ticket_ids(run, count):
    """the run's tickets: derived from the run's name by everyone, so the go carries a count and not a list"""
    return ["%s-%04d-%s" % (run, k, hashlib.sha256(("%s:%d" % (run, k)).encode()).hexdigest()[:24]) for k in range(count)]


THIS_SARA = []                                                 # this program's SARA (participant())


class GoesOn:
    """[A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1] (John, 12 Dec 2026: "If the ram is not available the service fails. It
    does not wait.") A SARA's call fails at once when its RAM is not available. This is what the race's programs do
    about it, and it is theirs, not the store's: the program says the call failed, holds a read on its own SARA's
    presence tuple where the RAM is served (held_until_on_a_memory: there when the SARA has said its own again), and
    then makes the call. Every call this program makes through its SARA goes through here."""

    def __init__(self, sara):
        object.__setattr__(self, "_sara", sara)

    def __setattr__(self, name, value):
        setattr(self._sara, name, value)

    def __getattr__(self, name):
        v = getattr(self._sara, name)
        if not callable(v) or name.startswith("_") or name == "held_until_on_a_memory":
            return v
        sara = self._sara

        def goes_on(*args, **kw):
            while True:
                try:
                    return v(*args, **kw)
                except RamNotAvailable as e:
                    if threading.current_thread() is not threading.main_thread():
                        raise                                 # a thread of run_each: its call failed, and run_each says which
                    record(sara.who, "call-failed-ram-not-available", call=name, said=str(e))
                    print(time.strftime("%H:%M:%S ") + "[race] %s: its call %s failed: %s. It holds a read on its own presence tuple where the RAM is served, and makes the call when it is there"
                          % (sara.who, name, str(e).split(": ", 1)[-1][:160]), file=sys.stderr, flush=True)
                    sara.held_until_on_a_memory()
        return goes_on


def participant(a, name):
    """[A_PARTICIPANT_KEEPS_ITS_OWN_OUTSIDE_THE_RAM_V1] (John, 2026-11-30: "Keep track of your own memory outside the RAM.
    On failover, reassert your memory, then look for the others. Assume a network event has happened. What was it?")
    This program in the race: a participant of WorldShepherd's RAM. What it writes is kept here (keep) and written
    again in the memory it is on next; it says what the network event was; then it reads what the others wrote there.
    With no RAM_HOST:PORT it finds the RAM and follows it when its RAM host is changed."""
    p = GoesOn(RibbitClaimStore(a.ram or None, name=name))
    if not THIS_SARA: THIS_SARA.append(p._sara)                # the first: this program's own
    return p


def this_machine():
    """this machine's guid, from its own facts (the name its status in the SystemRam is written under); "" off a node"""
    try:
        with open(os.environ.get("FDF_FACTS", os.path.join(os.environ.get("FDF_VAR", "/opt/fdf/var"), "facts.json"))) as f:
            return str(json.load(f).get("guid") or "")
    except OSError:
        return ""


def not_up(cans, machines, every=60):
    """[A_CANDIDATE_IS_A_MACHINE_THAT_IS_UP_V1] (John, 3 Dec 2026: "Its system status should be out of date. ... That's how
    you tell if the other machine is up and should be included as a candidate.") {claimant: why it is not a candidate}
    from each claimant's machine and the machines' capability tuples in the SystemRam, which each machine writes
    again every minute (fdfram.machines_now). A claimant
    that names no machine is not judged here: off a node nobody names one, and on a node it is a claimant from before
    0.23, which the build check names and stops the run for (it cannot be told to sit a run out)."""
    out = {}
    for who, bag in cans.items():
        g = bag.get("machine")
        if not g:
            continue
        m = machines.get(g)
        if m is None:
            out[who] = "its machine %s has no capability tuple in the SystemRam" % g
        elif not m["up"]:
            out[who] = "its machine %s last wrote its capability tuple to the SystemRam %d s before the newest one there (each machine writes its own again every %d s): the machine is not up" % (m.get("name") or g, m["age_s"], every)
    return out


def progress(who=None, phase=None, **said):
    """[A_CLAIMANT_WITHOUT_PROGRESS_SHOWS_ITS_THREADS_V1] (John's nodes, 11 Dec 2026: Seattle5's claimant, in a run, never said what
    it won; nothing said where it was.) Called at each step of a claimant's run: the step is recorded, and if 60 s pass
    before the next one, every thread's stack is printed on the terminal, by itself, and again each 60 s. Called with
    nothing when the claimant is in no run (it holds a read on the go, and silence there is nothing)."""
    faulthandler.cancel_dump_traceback_later()
    if phase:
        if said.pop("recorded", True): record(who, "phase", phase=phase, **said)
        faulthandler.dump_traceback_later(60, repeat=True, file=sys.stderr)


def claimant(a):
    p = participant(a, a.name); who = p.who
    p.keep(S, "can", who, {"build": BUILD, "pid": os.getpid(), "machine": this_machine()}, own=True)
    print("[race] claimant %s: %s, RAM %s; holding a read on the go" % (who, BUILD.split(" [")[0], a.ram or "found and followed"), flush=True)
    record(who, "claimant", machine=this_machine(), pid=os.getpid(), ram=a.ram or "found and followed", build=BUILD.split(" [")[0], argv=sys.argv[1:])
    marks = {p.memory.number: max([c["id"] for c in p.in_the_memory(lambda m: m.read(S, "go"))] + [0])}   # a go from before this claimant is not its
    stores, done = {}, set()
    while True:
        for go in sorted(p.cells_after(S, "go", marks), key=lambda c: c["id"]):
            g = go["bag"]
            if g.get("end"):
                print("[race] claimant %s: told to end" % who, flush=True); return
            if not g or g["run"] in done:
                continue                               # its controller wrote it again in a new memory: this run is run
            # [THE_GO_NAMES_WHO_IS_IN_THE_RUN_V1] (John's nodes, 4 Dec 2026: a claimant the controller had left out raced
            # anyway, took 352,878 tickets, and its result was counted in place of a racer's.) A go names the
            # claimants its run is run with. One it does not name sits that run out.
            if "racers" in g and who not in g["racers"]:
                done.add(g["run"]); record(who, "sits-out", run=g["run"], racers=g["racers"])
                print("[race] claimant %s: run %s is run without this claimant (its controller did not name it): sitting it out" % (who, g["run"]), flush=True)
                continue
            done.add(g["run"]); on = p.replaced
            record(who, "go", go=g, cell=go["id"], memory=p.memory.number)
            progress(who, "go", run=g["run"])
            here = getattr(p, "answered_here", 0)      # [A_TICKET_ALREADY_WON_IS_NOT_CLAIMED_AGAIN_V1] claims answered with no call
            if g["store"] == "memory" and not a.store_ram:
                store = p                              # this SARA: its tickets and its race cells on its one session
            else:
                store = stores.get(g["store"]) or stores.setdefault(g["store"], make_store(g["store"], a.store_ram or a.ram or fdf_where(), who))
            tickets = ticket_ids(g["run"], g["tickets"]); random.shuffle(tickets)
            if g.get("offered") and store is p:
                # [A_TICKET_IS_UNASSIGNED_UNTIL_IT_IS_ASSIGNED_V1] (John, 2 Dec 2026: "Every claimant gets a held read that says there is
                # a new ticket. Not the other way around. The ticket exists, therefore the claimant can see it." "Have an
                # API that gives you the next available ticket, or NULL.") This claimant asks for the next ticket and is
                # given one or told there is none. Nobody asks for a ticket that is taken. With none to be had it
                # holds a read on WorldShepherd's service: that is the trigger, and while it is held this claimant is
                # an available one. While it takes in what it was given it holds no read and asks for nothing.
                # --lot N: how many it asks for at once (each its own call, in flight together); 1 when taking a
                # ticket in costs something (--work-ms), else 1000.
                mine = set(tickets)
                lot_n = int(g.get("lot") or (1 if g.get("work_ms") else 1000))
                p.keep(S, "ready." + g["run"], who, {"at": time.time()})
                record(who, "ready", run=g["run"]); EVERY = 50000; marked = 0
                answers, t0, t1, told, calls, none, registered, full = [], None, None, [0.0], 0, 0, False, False
                while True:
                    progress(who, "asking", recorded=False)
                    since = store.here_now()
                    # after a wait, one call first: woken by something that was not a ticket, it asks once, not a lot
                    given, took = store.next_tickets(lot_n if full else 1)
                    full = len(given) == len(took)           # given all it asked for: there are more; it asks for its window of them next
                    calls += len(took); none += len(took) - len(given)
                    if given:
                        t0 = t0 or time.perf_counter() - max(took) / 1000.0
                        answers += [(t["ticket"], True, "", ms / 1000.0) for t, ms in zip(given, took) if t["ticket"] in mine]
                        if g.get("work_ms"):                   # taking in what it was given: it holds no read and asks for nothing
                            time.sleep(len(given) * float(g["work_ms"]) / 1000.0)
                        t1 = time.perf_counter()
                        if len(answers) // EVERY > marked:     # the record: how far, how fast, at what window, each 50,000
                            marked = len(answers) // EVERY
                            record(who, "given", run=g["run"], given=len(answers), calls=calls, none=none, s=round(t1 - t0, 3), window=store.pace.window, memory=p.memory.number, slow=getattr(store, "slow", 0))
                        if time.time() - told[0] >= 1.0:           # what this claimant is doing, in its own cell: at most once a second
                            told[0] = time.time(); p.say(doing="claiming: given %d ticket(s) in %d call(s)" % (len(answers), calls), run=g["run"], at=told[0])
                        continue
                    if registered:
                        break                                  # every ticket was created before this round, and it found none: all are assigned
                    registered = any(b.get("registered") == g["run"] for b in store.said().values())
                    if not registered:
                        progress(who, "waiting-for-a-ticket", recorded=False)
                        store.wait_for_something(since)        # the held read: something was written (a ticket, or the controller saying all are created)
                not_claimed = none
                progress(who, "told-there-are-none: reading what it holds", run=g["run"], answers=len(answers), calls=calls, none=none, memory=p.memory.number)
                # what it holds is what its granted tuples say: an answer lost under a session that ended, or one that
                # came after the call was made again, changes nothing
                # (a ticket it was answered with is its own; a copy long past its ticket's expiry is no longer kept)
                held = set(store.holds(tickets))
                progress(who, "it-holds: writing its result", run=g["run"], holds=len(held), answers=len(answers))
                answers = answers + [(t, True, "", 0.0) for t in held - {a_[0] for a_ in answers}]
                dt = (t1 - t0) if t0 else 0.0
                won, reasons, each = [t for t, ok, _, _ in answers if ok], {}, sorted(d for _, _, _, d in answers) or [0.0]
                for _, ok, why, _ in answers:
                    if not ok: reasons[why] = reasons.get(why, 0) + 1
                result = ({"won": len(won), "lost": reasons, "claims": calls, "s": dt, "memories": p.replaced - on, "answered_here": 0, "answered_none": none, "window": store.pace.window, "window_shrank": store.pace.shrank, "slowest_lot_s": round(store.pace.slowest, 3), "made_again_slow": store.slow,
                       "p50_ms": round(1000 * each[len(each) // 2], 2), "p99_ms": round(1000 * each[min(len(each) - 1, (99 * len(each)) // 100)], 2)})
                p.keep(S, "result." + g["run"], who, result); record(who, "result", run=g["run"], result=result, memory=p.memory.number)
                p.say(doing="done: %d call(s) for the next ticket in %.1f s, given %d; a call took p50 %.1f ms, p99 %.1f ms" % (calls, dt, len(won), 1000 * each[len(each) // 2], 1000 * each[min(len(each) - 1, (99 * len(each)) // 100)]),
                      run=g["run"], at=time.time(), claims=calls, won=len(won), claim_p50_ms=round(1000 * each[len(each) // 2], 2), claim_p99_ms=round(1000 * each[min(len(each) - 1, (99 * len(each)) // 100)], 2))
                progress()
                print("[race] claimant %s: run %s (%s): %d call(s) for the next ticket in %.3f s, given %d, told there was none %d time(s); its window ended at %d at once (grew %d time(s), shrank %d, its slowest lot %.2f s; %d call(s) made again for a slow RAM host)%s"
                      % (who, g["run"], g["store"], calls, dt, len(won), none, store.pace.window, store.pace.grew, store.pace.shrank, store.pace.slowest, store.slow, "; the memory was replaced %d time(s) during it" % (p.replaced - on) if p.replaced > on else ""), flush=True)
                continue
            def claim_one(t):
                t1 = time.perf_counter()
                c = store.claim(ticket_id=t, ticket_sha256=hashlib.sha256(t.encode()).hexdigest(), now=g["now"])
                return t, c.ok, c.reason, time.perf_counter() - t1
            t0 = time.perf_counter()
            if hasattr(store, "claim_many") and not int(g.get("threads", 0)):
                # [MANY_CALLS_ARE_IN_FLIGHT_AT_ONCE_V1] the memory's own store: every claim the ticket must answer is in
                # flight at once on this SARA's one session; no thread waits on any one (--threads N: N threads, as before)
                got = store.claim_many([(t, hashlib.sha256(t.encode()).hexdigest(), g["now"]) for t in tickets])
                answers = [(t, c.ok, c.reason, ms / 1000.0) for t, (c, ms) in zip(tickets, got)]
                print("[race] claimant %s's claims: %d, those the ticket had to answer in lots of 1000, each lot in flight together on one session, one lot after another, no thread for each" % (who, len(tickets)), flush=True)
            else:
                answers = run_each(tickets, claim_one, int(g.get("threads", 0)), "claimant %s's claims" % who)
            dt = time.perf_counter() - t0
            won, reasons, each = [t for t, ok, _, _ in answers if ok], {}, [d for _, _, _, d in answers]
            for _, ok, why, _ in answers:
                if not ok: reasons[why] = reasons.get(why, 0) + 1
            each.sort()
            if store is not p:                                 # another store: each win is said in a cell of the winner's own
                for t in won:                                  # (the memory's own store says it itself: (<winner>, claimed, <ticket>))
                    p.keep(S, "won." + g["run"], t + "|" + who, {"t": t})
            p.keep(S, "result." + g["run"], who, {"won": len(won), "lost": reasons, "claims": len(tickets), "s": dt, "memories": p.replaced - on,
                   "answered_here": getattr(store, "answered_here", 0) - (here if store is p else 0),
                   "p50_ms": round(1000 * each[len(each) // 2], 2), "p99_ms": round(1000 * each[min(len(each) - 1, (99 * len(each)) // 100)], 2)})
            progress()
            print("[race] claimant %s: run %s (%s): %d claims in %.3f s, won %d; %d answered here from the ticket as seen, with no call%s" % (who, g["run"], g["store"], len(tickets), dt, len(won),
                  getattr(store, "answered_here", 0) - (here if store is p else 0),
                  "; the memory was replaced %d time(s) during it" % (p.replaced - on) if p.replaced > on else ""), flush=True)


def fdf_where():
    import fdf_appram
    from ribbit_claim_store import APP, RAM
    return fdf_appram.where(APP, RAM)


def still_up(waited_for, cans, said):
    """[A_CANDIDATE_IS_A_MACHINE_THAT_IS_UP_V1] the claimants of `waited_for` whose machine is still up, as the SystemRam
    says now; one whose machine is not is printed and left. (John's nodes, 4 Dec 2026: a rule of mine that left a
    claimant after 10 s of silence dropped three live machines that were busy. There is no such timer now: a
    claimant is waited for while its machine is up.) A claimant that names no machine (off a node) is waited for."""
    named = {w: cans[w].get("machine") for w in waited_for if cans.get(w, {}).get("machine")}
    if not named:
        return set(waited_for)
    import fdfram
    try: machines = fdfram.machines_now()
    except fdfram.RamError as e:
        print("[race] controller: which machines are up could not be read just now (%s); still waiting for %s" % (e, " ".join(sorted(waited_for))), flush=True)
        return set(waited_for)
    gone = not_up({w: cans[w] for w in named}, machines, fdfram.CAPABILITY_S)
    for w, why in sorted(gone.items()):
        print("[race] controller: NO LONGER WAITED FOR: %s: %s" % (w, why), flush=True)
        record("controller", "no-longer-waited-for", claimant=w, why=why, waiting_for=said)
    left = set(waited_for) - set(gone)
    if left:
        print("[race] controller: still waiting for %s to say %s: its machine is up" % (" ".join(sorted(left)), said), flush=True)
    return left


def controller(a):
    p = participant(a, "controller")
    if a.end:
        p.keep(S, "go", "end-" + secrets.token_hex(3), {"end": True}); print("[race] end written"); return 0
    cans, marks = {}, {}
    def take(cells):
        for c in cells:
            if c["bag"]: cans[c["instance"]] = c["bag"]
            else: cans.pop(c["instance"], None)
    take(p.cells_after(S, "can", marks, wait_s=0))
    # [THE_CLAIMANTS_ARE_THE_ONES_THAT_ARE_THERE_V1] (John, 2026-11-30: "Why do I have to say how many claimants there
    # are?") Each claimant announces itself in this RAM, so the controller reads who is there and runs with them.
    # --claimants N is only for a controller started before its claimants: it then holds a read until N are there.
    want = a.claimants or max(1, len(cans))
    # [THE_CONTROLLER_SAYS_WHO_IT_WAITS_FOR_V1] it says who is in this RAM, and when it holds a read for more, how many
    said = lambda: print("[race] controller: %s; RAM at %s; %d claimant(s) present%s%s" % (BUILD.split(" [")[0], p.memory.where.split("/")[0], len(cans),
                         ": " + " ".join(sorted(cans)) if cans else "", "" if len(cans) >= want else
                         "; holding a read for %d more" % (want - len(cans))), flush=True)
    said()
    while len(cans) < want:
        take(p.cells_after(S, "can", marks)); said()
    if any(b.get("machine") for b in cans.values()):
        import fdfram
        try: machines = fdfram.machines_now()
        except fdfram.RamError as e:
            print("[race] controller: NOT RUN: which machines are up is read from their capability tuples in the SystemRam, and that read was not answered (%s)" % e, flush=True)
            return 2
        if not machines:
            print("[race] controller: NOT RUN: no machine has a capability tuple in the SystemRam", flush=True)
            return 2
        record(p.who, "machines", machines=machines, claimants={w: b.get("machine") for w, b in cans.items()})
        for who, why in sorted(not_up(cans, machines, fdfram.CAPABILITY_S).items()):
            print("[race] controller: NOT A CANDIDATE: %s: %s" % (who, why), flush=True)
            record(p.who, "not-a-candidate", claimant=who, why=why)
            cans.pop(who)
        if not cans:
            print("[race] controller: NOT RUN: no claimant is on a machine that is up", flush=True)
            return 2
    builds = sorted({b.get("build") for b in cans.values()})
    try: host = str(p.in_the_memory(lambda m: m.call("GET", API + "?op=version", "")).get("version")).split(" [")[0]
    except ribbit.RibbitError as e: host = "it did not say (%s)" % str(e).split(": ", 1)[-1]
    # [NOT_ONE_BUILD_SAYS_WHAT_DIFFERS_V1] (John's nodes, 2 Dec 2026: every line of this refusal read "0.17 2026-12-01d". Two
    # contents carried that name, one with a tag the other had not, and only the part before the tags was printed.)
    tags = lambda b: set(re.findall(r"\[[A-Z0-9_]+\]", str(b)))
    def differs(b):
        if b == BUILD: return ""
        more, less = sorted(tags(b) - tags(BUILD)), sorted(tags(BUILD) - tags(b))
        return "  <-- NOT this controller's build" + ("; it has " + " ".join(more) if more else "") + ("; it lacks " + " ".join(less) if less else "") + ("" if more or less else "; the same tags, another text: %r" % str(b)[:80])
    same = lambda b: str(b).split(" [")[0].split(" ", 1)[-1]   # "0.11 2026-11-26j" of "worldshepherd-ribbit 0.11 2026-11-26j [...]"
    if a.store != "postgres" and (builds != [BUILD] or same(host) != same(BUILD)):   # one build everywhere: a mix answers each other wrongly
        print("[race] controller: NOT RUN: the RAM host, the claimants and this controller are not all one build.\n  the RAM host at %s: %s\n  this controller: %s\n%s"
              % (p.memory.where.split("/")[0], host, BUILD.split(" [")[0], "\n".join("  %s: %s%s" % (w, str(cans[w].get("build")).split(" [")[0], differs(cans[w].get("build"))) for w in sorted(cans))), flush=True)
        return 2
    run = secrets.token_hex(4); now = time.time(); on = p.replaced
    # [A_CHANGE_OF_THE_CHANNEL_IS_RECORDED_V1] (John, 6 Dec 2026: "I was making key and protocol changes during this run. I
    # need to have those reflected in the log.") The Role's protocol, cipher and key step are the Role's one setting, in
    # the Role's own memory (core/channel_setting.py); the wire's ends run it and this program does not seal anything
    # itself ([A_ROLES_PORT_RIDES_THE_WIRE_V1]). This run reads that setting as it starts and holds a read on it: each
    # change is said with its time and how far the run had got, and all of it is in the result line. The setting's
    # number and check are never printed.
    def channel_words(bag):
        if not bag:
            return "no setting: tcp, not sealed"
        return "%s, %s, key step %s" % (bag.get("driver") or "tcp", "sealed with %s" % (bag.get("protection") or "aes-256-gcm") if bag.get("number") else "not sealed", bag.get("step") or 0)
    chan = {"start": "", "now": "", "changes": [], "wall0": time.time(), "news": [], "why": ""}
    clock = lambda at: time.strftime("%H:%M:%S", time.localtime(at)) + ".%03d" % int((at % 1) * 1000)
    try:
        import fdfram
        setting_ram = fdfram.role_ram("%sHost.frognet" % APP, "")
        read_setting = lambda held: next(iter([c["bag"] for c in setting_ram.read("channel", "SD:setting", APP.lower(), after=0 if held else -1, wait_s=ribbit.HOLD_S if held else 0)]), None)
        chan["start"] = chan["now"] = channel_words(read_setting(False))
    except Exception as e:
        setting_ram, chan["why"] = None, "%s: %s" % (type(e).__name__, str(e)[:160])
    print("[race] controller: the Role's channel as run %s starts: %s" % (run, chan["start"] or "its setting was not read from the Role's memory (%s)" % chan["why"]), flush=True)
    chan_done = threading.Event()
    def channel_held():
        while setting_ram is not None and not chan_done.is_set():
            try:
                words = channel_words(read_setting(True))
            except Exception:
                return                                 # the Role's memory is elsewhere or gone: the run's own lines say that
            if words != chan["now"] and not chan_done.is_set():
                chan["news"].append((time.time(), words))
    threading.Thread(target=channel_held, daemon=True, name="race-channel").start()
    def channel_said(when):
        while chan["news"]:
            at, words = chan["news"].pop(0)
            if words == chan["now"]:
                continue
            chan["changes"].append({"at": clock(at), "s_into_the_run": round(at - chan["wall0"], 1), "when": when, "now": words, "was": chan["now"]})
            print("[race] controller: THE ROLE'S CHANNEL CHANGED at %s, %.1f s into the run, %s: it is %s now; it was %s" % (clock(at), at - chan["wall0"], when, words, chan["now"]), flush=True)
            record(p.who, "channel-changed", run=run, at=at, now=words, was=chan["now"], when=when)
            chan["now"] = words
    store = p if a.store == "memory" else make_store(a.store, a.ram or fdf_where(), "issuer")   # the issuer: this participant
    # [MANY_CREATIONS_AT_ONCE_V1] (John, 4 Dec 2026: with six machines draining, one issuer's single session was the floor
    # -- claimants spent most calls told there was none. The controller issues from --creators sessions at once, each over
    # its own disjoint range of the run's tickets, so the unassigned pool carries a cushion.) Each creator is its own
    # issuer: its own session, its own pace, its own won family; a ticket is created once, by exactly one of them.
    creators = max(1, a.creators) if a.store == "memory" else 1
    issuers = [store] + [participant(a, "issuer%d" % k) for k in range(1, creators)]
    if a.store == "postgres": store.initialize()
    tickets = ticket_ids(run, a.tickets)
    print("[race] controller: [TICKETS_ARE_REGISTERED_AT_ONCE_V1] %s; %d claimant(s) present: %s; registering %d ticket(s); each claimant's claims on %s"
          % (BUILD.split(" [")[0], len(cans), " ".join(sorted(cans)), len(tickets), "%d threads" % a.threads if a.threads else "as many threads as its calls need: one more when a call has waited"), flush=True)
    racers = sorted(cans)                                    # the claimants this run is run with
    record(p.who, "run", run=run, tickets=len(tickets), store=a.store, argv=sys.argv[1:], ram=p.memory.where.split("/")[0], ram_host=host, memory=p.memory.number,
           machine=this_machine(), racers={w: {"machine": cans[w].get("machine"), "pid": cans[w].get("pid"), "build": str(cans[w].get("build")).split(" [")[0]} for w in racers})
    offered = hasattr(store, "next_tickets") and not a.threads
    if offered:
        # [A_TICKET_IS_UNASSIGNED_UNTIL_IT_IS_ASSIGNED_V1] (John, 2 Dec 2026: "The API in the RAM manager creates
        # the ticket object in the RAM manager, and all of the systems with a held read on the family are notified. The
        # first one to claim the ticket ... wins.") The go comes first: each claimant holds its read on the tickets and
        # says it is ready. Then the tickets are created, and each is claimed as it is offered.
        p.keep(S, "go", run, {"run": run, "store": a.store, "tickets": len(tickets), "now": now + 1, "threads": 0, "offered": 1, "work_ms": a.work_ms, "lot": a.lot, "racers": racers})
        # Every claimant named in the go says it is ready. One is waited for while its machine is up.
        ready, ymarks, waited = set(), {}, set(racers)
        while not waited <= ready:
            said_ready = {c["instance"] for c in p.cells_after(S, "ready." + run, ymarks, wait_s=ribbit.HOLD_S, once=True) if c["bag"]}
            if said_ready - ready: record(p.who, "ready-read", run=run, claimants=sorted(said_ready - ready), memory=p.memory.number)
            ready |= said_ready
            if not said_ready and not waited <= ready:
                waited = ready | still_up(waited - ready, cans, "it is ready")
        racers = sorted(waited & ready)
        record(p.who, "racing", run=run, racers=racers)
        print("[race] controller: run %s: go written; %d claimant(s) hold a read on the tickets; creating %d ticket(s)" % (run, len(racers), len(tickets)), flush=True)
    t0 = time.perf_counter()
    # [TICKETS_ARE_REGISTERED_AT_ONCE_V1] (2026-11-25: 4,000 tickets, one register() after another, each waiting for
    # its own read: the run's first minutes were the issuer's round trips.) A register is one cell of the issuer's own
    # and a read of it; no register waits on another. So every one is made at once, on the issuer's one session,
    # and so is every claim of a SARA unless --threads N says N at a time.
    done, lock = [0], threading.Lock()
    step = max(500, len(tickets) // 20)                      # twenty lines of progress, however many tickets
    def register_one(t):
        store.register(ticket_id=t, ticket_sha256=hashlib.sha256(t.encode()).hexdigest(), expires_at=now + 300)
        with lock:
            done[0] += 1
            if done[0] % step == 0 or done[0] == len(tickets):
                channel_said("before %d of %d were registered" % (done[0], len(tickets)))
                print("[race] controller: %d of %d registered, %.1f s" % (done[0], len(tickets), time.perf_counter() - t0), flush=True)
    # [A_TEST_SAYS_WHAT_IT_IS_DOING_V1] (John, 2 Dec 2026: "give me something on the metrics page that shows me what the test is
    # currently doing -- registering, gathering, post-processing, whatever, but right now it sits for a while after all
    # the nodes return before it prints the results.") This controller says what it is doing in its own presence cell,
    # (worldshepherd, sara, <itself>) "doing": the Admin app's Metrics tab holds a read on that family. At most one
    # write a second while a phase goes on; a new phase is said at once.
    said_at = [0.0, ""]
    def doing(text, now_=False):
        phase = text.split(":")[0]
        if not hasattr(p, "say") or (not now_ and phase == said_at[1] and time.time() - said_at[0] < 1.0):
            return
        said_at[0], said_at[1] = time.time(), phase
        p.say(doing=text, run=run, at=time.time())
    if hasattr(store, "register_many"):
        # [THE_ISSUER_REGISTERS_IN_LOTS_V1] the memory's own store: lots of 1,000, each lot in flight together on one
        # session, no thread for any ticket. [MANY_CREATIONS_AT_ONCE_V1] with --creators N, N issuers register at once,
        # each on its own session over its own disjoint range; said(n) is the running total across them.
        shown = [0]
        def said(n):
            doing("registering: %d of %d tickets" % (n, len(tickets)))
            if n // step > shown[0] or n == len(tickets):
                channel_said("between %d and %d of %d registered" % (shown[0] * step, n, len(tickets)))
                shown[0] = n // step
                print("[race] controller: %d of %d registered, %.1f s" % (n, len(tickets), time.perf_counter() - t0), flush=True)
                record(p.who, "registered", run=run, registered=n, s=round(time.perf_counter() - t0, 3), window=store.pace.window, memory=p.memory.number, slow=getattr(store, "slow", 0))
        # [A_TICKET_LIVES_FROM_ITS_OWN_CREATION_V1] a ticket's life is counted from when it is created: the tickets are
        # registered a part at a time, each part's expiry set when that part is sent.
        PART = 20000
        done2, lock2 = [0], threading.Lock()
        def bump(delta):
            with lock2:
                done2[0] += delta
                said(done2[0])
        def register_slice(iss, mine):
            prev = [0]
            def s(n): bump(n - prev[0]); prev[0] = n           # register_many's n is cumulative within its own call
            for k in range(0, len(mine), PART):
                prev[0] = 0
                ends = time.time() + a.ttl
                iss.register_many([(t, hashlib.sha256(t.encode()).hexdigest(), ends) for t in mine[k:k + PART]], said=s)
        if creators == 1:
            register_slice(store, tickets)
            print("[race] the controller's registering: %d call(s) a window of them at a time on one session (the window ended at %d at once), no thread for each" % (len(tickets), store.pace.window), flush=True)
        else:
            chunk = -(-len(tickets) // creators)               # ceil: each issuer a disjoint contiguous range
            for w in start_all([(register_slice, (issuers[i], tickets[i * chunk:(i + 1) * chunk])) for i in range(creators) if tickets[i * chunk:(i + 1) * chunk]], "the controller's registering"): w.join()
            print("[race] the controller's registering: %d call(s), a window at a time, on %d creator session(s) at once (each window ended at %d)" % (len(tickets), creators, store.pace.window), flush=True)
    else:
        run_each(tickets, register_one, 0, "the controller's registering")
    reg_s = time.perf_counter() - t0
    if offered:
        store.say(registered=run)                            # after the last ticket: its claimants read it there
        store.tells_the_waiting()                             # and those holding their read for tickets are woken to look
        print("[race] controller: run %s: every ticket created; waiting for %d result(s)" % (run, len(racers)), flush=True)
    else:
        p.keep(S, "go", run, {"run": run, "store": a.store, "tickets": len(tickets), "now": now + 1, "threads": a.threads or 0, "racers": racers})
        print("[race] controller: run %s: go written; waiting for %d result(s)" % (run, len(racers)), flush=True)
    channel_said("as the last tickets were registered")
    results, rmarks = {}, {}
    doing("claiming: every ticket is registered; waiting for %d claimant(s) to say what they won" % len(racers))
    waited = set(racers)
    while not waited <= set(results):
        # a result is a racer's: what a claimant this run was not run with says is not counted
        told = [c for c in p.cells_after(S, "result." + run, rmarks, wait_s=ribbit.HOLD_S, once=True) if c["bag"] and c["instance"] in waited and c["instance"] not in results]
        if not told:
            waited = set(results) | still_up(waited - set(results), cans, "what it won")
        for c in told: record(p.who, "result-read", run=run, claimant=c["instance"], result=c["bag"], cell=c["id"], memory=p.memory.number)
        for c in told:
            if c["bag"] and c["instance"] not in results:
                results[c["instance"]] = c["bag"]
                print("[race] controller: result %d of %d: %s: %d claims in %.3f s, won %d"
                      % (len(results), len(racers), c["instance"], c["bag"]["claims"], c["bag"]["s"], c["bag"]["won"]), flush=True)
                channel_said("with every ticket registered, while the claimants' results were read")
                doing("gathering: %d of %d claimant(s) have said what they won" % (len(results), len(racers)))
    silent = sorted(set(racers) - set(results))       # racers whose machine stopped being up before they said what they won
    for c in silent:
        print("[race] controller: NOT HEARD FROM: %s: its machine is no longer up. What the tickets say of it is below" % c, flush=True)
    said_won = sum(r["won"] for r in results.values())
    channel_said("after every result was read")
    chan_done.set()
    print("[race] controller: the Role's channel as run %s ends: %s; %d change(s) during the run" % (run, chan["now"] or "not read", len(chan["changes"])), flush=True)
    if hasattr(store, "won_of_mine_as_read"):
        # [THE_ISSUER_READS_WHO_WON_V1] (John, 2 Dec 2026: "Are we doing unnecessary queries for things like verification
        # when we don't need to?" Each winner wrote a cell for every win, this controller read them all back, then got
        # every ticket's status: three passes over every ticket.) This controller issued the tickets: its own family,
        # (worldshepherd, won.<this controller>), says who won each one, once, and it already holds a read on it. Won
        # once: every ticket is there. Nobody believes it holds a ticket it does not: each claimant's count of wins is
        # the count of tickets that name it.
        asked = time.perf_counter()
        doing("checking: reading who each of %d won ticket(s) was granted to" % min(said_won, len(tickets)))
        # [THE_VERDICT_IS_WHAT_THE_CREATOR_HAS_READ_V1] every creator's own read says who won its tickets, in every memory
        # it was on; each waits only for its read to reach the newest granted tuple written when it was asked. Nothing
        # waits for a count: a win a claimant counted that no creator read is a ticket the verdict says was never won.
        who_won = {}
        for iss in (issuers if len(issuers) > 1 else [store]):
            who_won.update(iss.won_of_mine_as_read())
        mine = set(tickets)
        wins = {t: [w] for t, w in who_won.items() if t in mine}
        named = collections.Counter(w[0] for w in wins.values())
        twice = {c: r["won"] - named.get(c, 0) for c, r in results.items() if r["won"] != named.get(c, 0)}   # a claimant and the tickets disagree
        never = [t for t in tickets if t not in wins]
        says = list(wins)
        print("[race] controller: its own tickets say %d of %d won, each once; read in %.1f s, with no call for any ticket" % (len(wins), len(tickets), time.perf_counter() - asked), flush=True)
    else:
        # every win is its winner's own cell. In the memory this controller is on they are there when the results are; in
        # a memory it came to after, each winner writes its own again, and this controller reads until every one is there.
        wins, wmarks = {}, {}
        while sum(len(w) for w in wins.values()) < said_won:
            for c in p.cells_after(S, "won." + run, wmarks):
                if c["bag"]:
                    t, who = c["instance"].split("|", 1)
                    if who not in wins.setdefault(t, []): wins[t].append(who)
        never = [t for t in tickets if t not in wins]; twice = {t: w for t, w in wins.items() if len(w) > 1}
        says, asked = [], time.perf_counter()                    # every ticket's status asked at once, as it was registered
        doing("checking: asking how each of %d ticket(s) stands" % len(tickets))
        def ask(t):
            if store.status(t).get("consumed"): says.append(t)
        if hasattr(store, "status_many"):
            # [THE_ISSUER_REGISTERS_IN_LOTS_V1] the memory's own store: every ticket's status from two reads of its cells by family
            says = [t for t, st in store.status_many(tickets, each=lambda items, fn: run_each(items, fn, 0, "the controller's asking")).items() if st.get("consumed")]
            print("[race] the controller's asking: %d ticket(s); %d it had read consumed already and %d asked for" % (len(tickets), len(tickets) - store.asked_for, store.asked_for), flush=True)
        else:
            run_each(tickets, ask, 0, "the controller's asking")
    consumed = len(says)
    print("[race] controller: the store says %d of %d consumed, asked in %.1f s" % (consumed, len(tickets), time.perf_counter() - asked), flush=True)
    total = sum(r["claims"] for r in results.values()); slowest = max(r["s"] for r in results.values())
    # [A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1] a memory replaced during the race: a ticket nobody had won is granted to
    # nobody after (its outcome is unknown there). That is the rule kept, not a ticket lost: the verdict says how many.
    replaced = max([p.replaced - on] + [int(r.get("memories") or 0) for r in results.values()])
    unknown = sum(int((r.get("lost") or {}).get("ticket outcome unknown after recovery", 0)) for r in results.values())
    lost = {}
    for r in results.values():
        for k, v in (r.get("lost") or {}).items(): lost[k] = lost.get(k, 0) + int(v)
    # a claim in flight when the memory went may have won there: its claimant was never answered, makes it again in the
    # next memory and is answered that its outcome is unknown. If its issuer saw that win, the ticket is consumed in
    # the new memory too and stays its winner's; nobody else is granted it, and its winner, not told, does nothing.
    untold = consumed - len(wins)
    for c in silent:
        if hasattr(store, "won_of_mine_as_read"):
            print("[race] controller: the tickets say %s was granted %d of them" % (c, named.get(c, 0)), flush=True)
    # [THE_CREATOR_SAYS_WHO_IT_SAW_GRANTED_V1] the other side of the same: this creator saw a ticket granted in the memory that
    # went, and said so in the next one (its own tuple). Its winner, never answered, is named by the ticket for one
    # more than it counted: a consumption restored, not an execution authorized anew. A claimant that counts MORE wins
    # than the tickets name it for believes it holds a ticket it does not: that fails, replaced or not.
    restored = 0
    if replaced > 0 and isinstance(twice, dict) and all(isinstance(v, int) for v in twice.values()):
        restored = -sum(v for v in twice.values() if v < 0)
        twice = {c: v for c, v in twice.items() if v > 0}
    ok = not twice and untold >= 0 and (replaced > 0 or (untold == 0 and not never))
    out = {"label": a.label, "store": a.store, "run": run, "claimants": len(results), "threads": a.threads or "as needed", "tickets": len(tickets),
           "claims": total, "won_once": len(tickets) - len(never) - len(twice), "won_twice": len(twice),
           "never_won": len(never), "store_says_consumed": consumed, "memory_replaced_during_the_race": replaced,
           "claims_answered_outcome_unknown": unknown, "consumed_but_its_winner_was_not_told": untold, "there_and_silent": ({c: named.get(c, 0) for c in silent} if hasattr(store, "won_of_mine_as_read") else silent), "consumptions_restored_by_the_creators_word": restored, "claims_lost_because": lost, "register_per_s": round(len(tickets) / reg_s, 1),
           "claims_per_s": round(total / slowest, 1), "slowest_claimant_s": round(slowest, 3),
           "claim_ms_p50": sorted(r["p50_ms"] for r in results.values())[len(results) // 2],
           "claim_ms_p99_worst": max(r["p99_ms"] for r in results.values()), "builds": [str(b).split(" [")[0] for b in builds],
           "channel_as_the_run_started": chan["start"], "channel_as_the_run_ended": chan["now"], "channel_changes_during_the_race": chan["changes"],
           "verdict": ("PASS" if not never else "PASS: no ticket won twice; the memory was replaced during the race and %d ticket(s) nobody had won were granted to nobody after" % len(never)) if ok else "FAIL"}
    doing("done: %s; %d ticket(s), %d won once, %d a claimant and the tickets disagree on; registered %.0f/s, claimed %.0f/s"
          % (out["verdict"].split(":")[0], len(tickets), out["won_once"], out["won_twice"], out["register_per_s"], out["claims_per_s"]), now_=True)
    record(p.who, "verdict", run=run, out=out, memory=p.memory.number, memories=p.replaced - on)
    print(json.dumps(out)); return 0 if ok else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("role", choices=["claimant", "controller"]); p.add_argument("ram", nargs="?", default="", help="RAM_HOST:PORT; none: WorldShepherd's RAM, found and followed")
    p.add_argument("--name", default="sara"); p.add_argument("--claimants", type=int, default=0)
    p.add_argument("--tickets", type=int, default=200); p.add_argument("--work-ms", type=float, default=0.0, help="what taking in one ticket costs a claimant, ms (it holds no read and asks for nothing meanwhile)"); p.add_argument("--ttl", type=float, default=300.0, help="how long a ticket lives from its creation, s"); p.add_argument("--lot", type=int, default=0, help="how many next tickets a claimant asks for at once; 0: 1 with --work-ms, else 1000"); p.add_argument("--store", default="memory"); p.add_argument("--creators", type=int, default=1, help="issuer sessions that register the tickets at once, each over its own disjoint range (memory store)")
    p.add_argument("--label", default=""); p.add_argument("--store-ram", default=""); p.add_argument("--threads", type=int, default=0, help="claims a SARA makes at once; 0: all of them"); p.add_argument("--end", action="store_true")
    a = p.parse_args()
    if a.role == "claimant":
        sys.exit(claimant(a))
    sys.exit(controller(a))
