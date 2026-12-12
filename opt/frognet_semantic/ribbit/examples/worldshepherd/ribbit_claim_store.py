# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# ribbit_claim_store.py -- WorldShepherd SARA's shared ticket-claim store, as memory. [A_TICKET_IS_ONE_RECORD_V1]
#
# It is a SharedClaimStore (worldshepherd_sara/connector_ticket_shared.py): register / claim / status, the contract
# Brandon's PostgresClaimStore and ThreadSafeSharedClaimStore implement.
#
# A ticket is one record in WorldShepherd's RAM host (worldshepherd_ram.cpp), which says how it works. Its two
# methods are that host's operations, run in the memory itself; each is one call:
#   register   op=issue {"who","ticket","sha","exp","n"} -> {"state"}. The state names my issue ("by", "bn"), or it
#              is another's ticket: a duplicate.
#   claim      op=claim {"who","ticket","sha","at","n"[,"held":1]} -> {"outcome", "state"}. The outcome: claimed,
#              consumed, digest, expired, absent or unknown.
#   status     two reads of one cell each: (worldshepherd, ticket, <ticket>), then (worldshepherd, won.<its issuer>, <ticket>).
# [EACH_FACT_ITS_OWN_CELL_V1] The ticket writes each of its two facts once, in its own cell. Every SARA holds one read
# on WorldShepherd's cells and so has each ticket as it is issued and as it is won. A claim for a ticket it has seen
# won is answered from that, with no call ([A_TICKET_ALREADY_WON_IS_NOT_CLAIMED_AGAIN_V1]). An issuer says who won its
# tickets when it makes them again in a new memory ([THE_ISSUER_SAYS_WHO_WON_V1]).
# The only cell this SARA writes itself is (worldshepherd, sara, <who>): it is here; it goes with its session.
#
# <who> is this store's name plus a random token made when it opens; <n> is the number of the call. A call that is
# made again -- its session ended under it -- carries the same <n>, and the ticket answers it as it answered before.
#
# [THE_RAM_IS_A_SERVICE_V1] WorldShepherd's memory is an app's RAM like any other on FrogNet: the app "worldshepherd",
# its one RAM "general" (fdf-app config worldshepherd general --host general=worldshepherd-ram). fdf-app serves it with
# the app's own RAM host (worldshepherd_ram.cpp: the platform's, with WorldShepherd's rules about its writes) on the machine the
# election names, on the port in the app's one configuration tuple, and holds its listening socket. A SARA finds it
# where it is now (fdf_appram.where: the AppHost line in /etc/hosts and that port). The RAM host runs no ticket
# operation. A cell stays for the life of that memory, not of its writer's session.
#
# [A_SARA_REASSERTS_ITS_OWN_V1] The operating rule (opt/fdf/docs/APP-SETUP-AND-OPERATION.md): find the current RAM,
# reassert your own truth, then learn the world again. A SARA owns two kinds of truth and keeps both for as long as
# it runs: the tickets it issued, and the claims it won (its own space, as it stands). It holds one read, on the SARAs' family (worldshepherd, sara, *):
# each SARA's own cell there says it is here and goes with its session. When that read ends the
# memory it was reading is gone (its AppHost moved, or its RAM host ended). Then this SARA's one attaching thread
#     finds the RAM where it is now -- and when nothing answers there yet, holds a read on what fdf-app says it
#       serves (fdf-app, serving, worldshepherd.general.*) in the SystemRam, which also ends when /etc/hosts is written,
#     writes its issues and its won claims into that memory (each won claim saying "held", so the ticket takes it
#       whichever of the issue and the claim arrives first; a claim that lost was withdrawn and is not written),
#     writes its own cell in the SARAs' family after them,
#     holds its read again,
# and the SARA's calls proceed: a call that found the memory gone waits for that and is made again in the new one.
# [A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1] (worldshepherd_ram.cpp; Brandon Davis 2026-11-26, John 2026-11-30) A
# ticket consumed before is consumed after. A ticket issued before and not known to be won is NOT claimable after: the
# RAM host answers a new claim on it "unknown", which here is refused as "ticket outcome unknown after recovery", until
# it expires; its issuer issues a new ticket if the work is still wanted. A ticket whose issuer is gone is absent, and
# a claim on it is refused. Nobody is waited for: up to 0.11 this SARA held its calls for up to a ticket's life until
# every SARA it had seen before was back ([THEN_LEARN_THE_WORLD_AGAIN_V1], [A_SARA_THAT_LEFT_IS_WAITED_FOR_V1]), and a
# SARA that had seen nobody waited for nobody. The rule is the host's now, and that wait is gone.
# Only the attaching thread replaces the session, so no lock guards it.
#
# RibbitClaimStore() is a SARA on a node. RibbitClaimStore("HOST:PORT") names one RAM host directly, for the simulator
# and the tests; when nothing answers there it says so and its calls raise.
#
# A failure raises (ribbit.RibbitError names the RAM manager, the call and the cause). There is no second way to claim.
import collections
import contextlib
import itertools
import json
import os
import re
import secrets
import sys
import threading
import time

_OPT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))   # /opt on a node
sys.path.insert(0, os.environ.get("FDF_PY") or os.path.join(_OPT, "fdf", "lib", "python"))   # fdfram, fdf_appram: the node's own
sys.path.insert(0, os.environ.get("FROGNET_CORE") or os.path.join(_OPT, "frognet_semantic", "core"))   # frognet_held: held reads at a role
import fdf_appram
import fdf_watch
import fdfram
import frognet_held
import pace
import ribbit
from worldshepherd_sara.connector_ticket_lifecycle import TicketClaim
from worldshepherd_sara.connector_ticket_shared import SharedClaimRecord

BUILD = "worldshepherd-ribbit 0.42 2026-12-12e [TICKETS_AVAILABLE_IS_ONE_TUPLE_V1] [A_TICKET_IT_CREATES_IS_ITS_OWN_FROM_THE_FIRST_V1] [A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1] [A_CONSUMED_TICKET_IS_ITS_CLAIMANTS_V1] [THE_JOBS_HOLD_ONE_READ_V1] [A_HELD_READ_IS_AN_OBJECT_V1] [A_JOBS_IDENTITY_IS_ITS_TUPLES_JSON_V1] [A_JOB_IS_ITS_VALUE_V1] [A_ROLES_PORT_RIDES_THE_WIRE_V1] [A_CHANGE_OF_THE_CHANNEL_IS_RECORDED_V1] [ITS_OWN_IS_SAID_AGAIN_ALL_AT_ONCE_V1] [WHO_IT_SAW_GRANTED_IS_SAID_A_LOT_AT_A_TIME_V1] [A_COPY_IS_LET_GO_BY_ONE_THREAD_AT_A_TIME_V1] [THE_CREATOR_READS_FROM_ITS_FIRST_TICKET_V1] [WHAT_HAPPENED_CAN_BE_RUN_AGAIN_FROM_THE_LOGS_V1] [THE_GO_NAMES_WHO_IS_IN_THE_RUN_V1] [WHAT_IT_HOLDS_IS_SAID_AGAIN_A_LOT_AT_A_TIME_V1] [A_CALL_IS_NOT_FIRST_MADE_IN_A_MEMORY_KNOWN_GONE_V1] [A_CANDIDATE_IS_A_MACHINE_THAT_IS_UP_V1] [A_COPY_IS_KEPT_NO_LONGER_THAN_ITS_TICKET_COULD_MATTER_V1] [WHAT_IT_HOLDS_IS_KNOWN_AFTER_ITS_SESSION_ENDED_V1] [THE_SENDER_PACES_ITSELF_V1] [A_REGISTRATION_MADE_AGAIN_IN_ANOTHER_MEMORY_IS_NOT_A_NEW_TICKET_V1] [THE_CREATOR_SAYS_WHO_IT_SAW_GRANTED_V1] [THE_WINNER_IS_GRANTED_ITS_TICKET_V1] [ONLY_A_TICKET_SOMEBODY_HOLDS_IS_BROUGHT_FORWARD_V1] [A_TICKET_IS_UNASSIGNED_UNTIL_IT_IS_ASSIGNED_V1] [NOBODY_READS_EVERY_TICKET_V1] [THE_ISSUER_REGISTERS_IN_LOTS_V1] [A_HOLD_NOT_TAKEN_IS_SAID_AND_HELD_AT_THE_NEXT_EVENT_V1] [A_CALL_IS_FINISHED_ONCE_V1] [MANY_CALLS_ARE_IN_FLIGHT_AT_ONCE_V1] [THE_SAME_MEMORY_ON_A_NEW_SESSION_IS_READ_ON_FROM_WHERE_IT_WAS_V1] [A_SESSION_ENDED_IS_NOT_A_MEMORY_REPLACED_V1] [A_PARTICIPANT_KEEPS_ITS_OWN_OUTSIDE_THE_RAM_V1] [A_ROLE_SAYS_WHAT_IT_IS_V1] [A_TICKET_IS_AN_OBJECT_V1] [A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1] [A_TICKET_IS_ONE_RECORD_V1] [A_SARA_BRINGS_ITS_OWN_BACK_IN_ONE_CALL_V1] [THE_ISSUER_SAYS_WHO_WON_V1] [A_SESSION_I_OPENED_AND_DROP_IS_CLOSED_V1] [AN_ANSWER_THAT_REFUSES_IS_WAITED_ON_V1] [A_SARA_WRITES_ONLY_ITS_OWN_SPACE_V1] [A_SARA_REASSERTS_ITS_OWN_V1] [THE_RAM_IS_A_SERVICE_V1] [A_MEMORY_GONE_WHILE_I_WRITE_MY_OWN_V1] [A_CALL_HAS_ONE_CELL_V1] [A_HELD_CLAIM_AGES_V1]"
APP, RAM = "worldshepherd", "general"

# [EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] (John, 4 Dec 2026: "ALL client-server communications are from a client
# to a RAM host of one sort or another. As such, there is a dedicated socket and all the rules apply.") On a machine
# that holds WorldShepherd's secret (fdf-app makes it from the admin key the machine was given at install), every
# session this program opens to WorldShepherd's RAM is under the Role's frame: sealed from its first byte, under the
# cipher and key its Admin sets (ribbit/cpp role_channel.cpp, in the session library). The RAM host is started the
# same way by fdf-app. A machine with no secret for the Role names none, and its sessions are as they were.
# [A_ROLES_PORT_RIDES_THE_WIRE_V1] (John, 6 Dec 2026: "Each RAM client is a library on the client machines. Its job is to
# make the connection to the RAM manager it is using. That happens on both sides of the wire, but the wire itself is
# set up between the proxy and daemon.") This program's session to WorldShepherd's RAM manager is a plain connection to
# the manager's address and port. On the manager's own machine that is the manager. On any other machine the node
# diverts it to its proxy and it crosses on the framed connection under the Role's protocol, cipher and key
# (core/role_stream.py). From 4 to 6 Dec this program named the Role and sealed its own sockets; it no longer does.
os.environ.pop("RIBBIT_CHANNEL_ROLE", None)
API = fdfram.API
SERVICE = "worldshepherd"
GRANTED = "ticketmanager"                # (ticketmanager, <winner>, <ticket>): "ticket granted", written by the ticket when it is won
READS = "sara"                           # (sara, <who>, read.<family>): how far that SARA's own read of a family has got; written by it alone


class NoRamManager(Exception):
    pass


RamNotAvailable = ribbit.RamNotAvailable    # [A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1] a call made when this SARA's memory is gone fails
#   with this, at once: nothing in a call waits for a memory. A program that goes on when the RAM is there again holds
#   a read on this SARA's own presence tuple (held_until_on_a_memory) and makes its call then.


def record(who, what, **said):
    """[WHAT_HAPPENED_CAN_BE_RUN_AGAIN_FROM_THE_LOGS_V1] (John, 4 Dec 2026: "You should be able to recreate any scenario from
    the log files and it doesn't look like it.") One line for each thing that happened to this participant, as JSON
    after [WS-RECORD], in this program's record (core/pace.py, [RECORDS_ARE_THEIR_OWN_LEVEL_V1]: its own file, not its
    terminal): when by this machine's clock ("t", seconds), who, what, and
    every number that went into it. harness/scenario_from_logs.py reads these lines from every machine's log and
    writes the scenario they describe; harness/replay_scenario.py runs it. A thing this participant does or
    decides that is not written here cannot be run again: it is added here, not worked out afterwards."""
    pace.write_record("WS-RECORD", dict({"t": round(time.time(), 3), "who": who, "what": what}, **said))


class Pace(pace.Pace):
    """[THE_SENDER_PACES_ITSELF_V1] How many calls this participant has in flight to the RAM host at once: its window. The
    rule is the core's (core/pace.py), the same one the proxy and the daemon use toward their far ends: a full lot
    answered within FAST_S doubles the window, one that took longer than SLOW_S halves it, timed with this machine's
    own clock. This is that rule with this Role's lines for its log. A call is never failed for being slow: only a
    session that has ended is a failure ([SLOW_IS_NOT_GONE_V1])."""

    def __init__(self, who):
        pace.Pace.__init__(self, who, "the RAM host", said=self._changed)

    def _changed(self, was, now, calls, seconds):
        record(self.who, "window", was=was, now=now, calls=calls, took_s=round(seconds, 3))
        if now < was:
            print(time.strftime("%H:%M:%S ") + "[WS-PACE] %s: %d call(s) at once took %.1f s, more than %.1f s: the RAM host is slow or the way to it is. %d at once from now"
                  % (self.who, calls, seconds, self.SLOW_S, now), file=sys.stderr, flush=True)


class RibbitClaimStore:
    def __init__(self, where=None, name="sara"):
        """This store is one SARA: one session, one attaching thread. where: None on a node (the app's RAM, wherever
        it is served now), or one RAM host's HOST:PORT."""
        self.fixed = where
        self.who = "%s-%s" % (name, secrets.token_hex(6))     # this participant's own space in every family
        self._n = itertools.count(1)                          # its own cells' numbers; shared with nobody
        # [NO_THREAD_OF_A_SARA_WAITS_ON_ANOTHER_V1] (0.39. John, 12 Dec 2026, of this store's threads waiting on each other:
        # "This should not be happening. That is messaging.") This SARA has threads that each hold a read, and until
        # 0.38 they shared state behind two conditions and two locks, and a thread that wanted to know how far another
        # had read waited on it. That stopped a run on 4 Dec (two threads letting copies go), on 5 Dec (a controller
        # waiting for a count) and on 11 Dec (a claimant waiting for its own read to read back what it had said).
        # Now each piece of state has one thread that writes it, the others read it as it stands, and nothing waits:
        #     _mine[("claim", t)]    a copy is put there by whoever was given the ticket (one store into a dict); the
        #                            thread that reads this SARA's granted tuples is the only one that lets copies go
        #     _seen, _won_ever       written only by the thread that reads the tickets this SARA created
        #     what it holds          read from _mine as it stands (holds): nothing is waited for
        #     how far its read of the tickets it created has got: that thread's own cell in the memory,
        #                            (sara, <this SARA>, read.ticketmanager), which it alone writes; whoever needs to
        #                            know holds a read on that cell (won_of_mine_as_read), as on any other truth
        # One wait is left, and it is not on a thread: a call made while this SARA is on no memory waits for it to be
        # on one (_in_the_memory), because there is no memory to make the call in.
        self._mine = {}                                       # the truth this SARA owns: ("issue" | "claim", ticket_id) -> the call that wrote it
        # [A_TICKET_ALREADY_WON_IS_NOT_CLAIMED_AGAIN_V1] (John, 2026-12-01, of a 400,000-ticket race in which every claimant
        # called the RAM host for every ticket, won long before or not: "But we have the ticket as an object, right?
        # Why don't we just check the object and not go through the claim process at all if the object is already
        # claimed?") This participant holds one read on WorldShepherd's cells: each ticket as it is issued and as it
        # is won. A claim for a ticket it has seen won is answered here, as the ticket would answer it, and no call is
        # made. A ticket it has not seen won is claimed in the memory, as before: the ticket decides. What it has seen
        # is of one memory; in a memory that replaced it, it begins again.
        self._seen = (None, {})                               # (the memory these were read in, ticket -> its state as its cells say)
        # [THE_VERDICT_IS_WHAT_THE_CREATOR_HAS_READ_V1] every ticket this SARA created and ever read as granted, in any
        # memory, and how far its read of the granted tuples has got in the memory it is on: (memory number, newest id read)
        self._won_ever, self._tickets_read_to = {}, (0, 0)    # written only by the thread that reads the tickets it created
        self.answered_here = 0                                # claims answered from what this participant had seen
        # [A_PARTICIPANT_KEEPS_ITS_OWN_OUTSIDE_THE_RAM_V1] (John, 2026-11-30, of a race whose RAM host was changed under it:
        # "Keep track of your own memory outside the RAM. On failover, reassert your memory, then look for the others.
        # Assume a network event has happened. What was it?") Any other cell of this participant's own (keep): here,
        # outside the RAM, and written again in whatever memory this participant is on next, after its tickets.
        self._cells = {}                                      # (service, variable, instance) -> (bag, goes with the session)
        self.memories = 0                                     # how many sessions this participant has had on a memory
        self.replaced = 0                                     # of those, how many were on a memory that replaced the one before
        self._where = None                                    # where the one before this was
        self._host_started = None                             # and when its RAM host said it started (its stats cell)
        self.memory = None
        self._kept = collections.deque()                      # (expiry, ticket) of each copy kept, in the order they were made
        self.slow = 0                                         # calls made again because the RAM host was there and slow
        self.pace = Pace(self.who)                            # [THE_SENDER_PACES_ITSELF_V1] how many calls it has in flight at once
        self._says = {}                                       # what this SARA says of itself in its presence cell, beside its build (say)
        self._creator_reads = False
        self._creating = itertools.count()                    # the first to take a number from it begins this SARA's creator's read
        # [A_MACHINE_GONE_IS_SAID_BY_THE_PLATFORM_V1] (John, 4 Dec 2026: "The only way the RAM goes down is a closed socket, as in
        # a socket error. Just being slow is not an error.") On a node, where this SARA follows the app's RAM by the
        # platform's word (fdf_appram.where: the AppHost line fdf-app keeps in /etc/hosts), its sessions name this
        # machine and have no time limit at either end: a slow RAM host, or a slow path to it, ends nothing. Two things
        # end a session: a socket error, and the platform. The RAM host ends this machine's sessions when the platform
        # says this machine is gone; and this SARA leaves a RAM host when the platform says the RAM is served somewhere
        # else (_leave_when_the_ram_is_elsewhere). With one RAM host's HOST:PORT given, nothing is followed and the
        # session keeps the socket's own limit.
        self._attach("opened")
        if not self.fixed:
            threading.Thread(target=self._leave_when_the_ram_is_elsewhere, daemon=True, name="worldshepherd-where-" + self.who).start()
        threading.Thread(target=self._hold_the_saras, daemon=True, name="worldshepherd-attach-" + self.who).start()

    # ---- the session, and this SARA's own truth in whatever memory answers ------------------------------------
    def _leave_when_the_ram_is_elsewhere(self):
        """[A_MACHINE_GONE_IS_SAID_BY_THE_PLATFORM_V1] held on the file the platform names the app's RAM host in: when it is
        written and names another place than the one this SARA is on, this SARA ends its session there. Its calls then
        fail as for a closed socket, and it attaches where the RAM is served now, as after any other loss. This is what
        moves it off a RAM host whose machine died without closing its sockets: no time limit does."""
        hosts = fdf_watch.Inotify(os.path.dirname(fdf_appram.HOSTS) or ".")
        while True:
            hosts.read()
            memory, on = self.memory, self._where
            try:
                now = fdf_appram.where(APP, RAM)
            except OSError:
                continue
            if now and on and now != on and memory is self.memory and not getattr(memory, "known_gone", False):
                print("%s [WS-ATTACH] %s: the platform says %s's RAM is served at %s now and this SARA's session is to %s: it ends that session and goes there"
                      % (time.strftime("%H:%M:%S"), self.who, APP, now, on), file=sys.stderr, flush=True)
                memory.end()

    def _attach_once(self, why):
        """one try: (the memory, where, my own, why) -- the memory None when it is to be tried again"""
        seen, tried, not_held = None, None, False
        t_attach = time.time()
        while True:
            if not self.fixed:                                # held: what fdf-app says is served, and /etc/hosts written
                # [A_HOLD_NOT_TAKEN_IS_SAID_AND_HELD_AT_THE_NEXT_EVENT_V1] (John's nodes, 1 Dec 2026: Seattle7's claimant
                # ended with a traceback, "HoldError: hold fdf-app at 10.188.188.1: timed out", and New-York-2's
                # stopped following the RAM when the thread that follows it ended the same way, "HTTP 503 ... PeerGone".)
                # The SystemRam not answering this read is not the end of this SARA. It is said. The first time, the
                # RAM is looked for where the hosts file names it, which needs no SystemRam; after that the read is
                # held again when the hosts file is next written, and not before: nothing is tried in a loop.
                try:
                    system = fdfram.system_ram().host
                    said = frognet_held.wait_change("fdf-app", system, seen, name_like="serving.%s.%s.%%" % (APP, RAM), wait_s=ribbit.HOLD_S)
                    seen, not_held = frognet_held.signature(said), False
                except (frognet_held.HoldError, fdfram.RamError) as e:
                    print(time.strftime("%H:%M:%S ") + "[WS-ATTACH] %s: the read held on where %s's RAM is served was not taken at the SystemRam (%s); %s"
                          % (self.who, APP, str(e)[:300], ("held again when %s is next written" % fdf_appram.HOSTS) if not_held
                             else ("the RAM is looked for where %s names it" % fdf_appram.HOSTS)), file=sys.stderr, flush=True)
                    if not_held:
                        fdf_watch.Inotify(os.path.dirname(fdf_appram.HOSTS) or ".").read()
                    seen, tried, not_held = None, None, True
            where = self.fixed or fdf_appram.where(APP, RAM)
            if (where, seen) == tried:
                continue                                      # the hold ended with nothing written: held again
            tried = (where, seen)
            try:
                if not where:
                    raise ribbit.RibbitError("%s names no AppHost for %s, or the app has no port for its RAM" % (fdf_appram.HOSTS, APP))
                host, port = where.rsplit(":", 1)
                memory = ribbit.Memory(host, int(port), API)
                break
            except ribbit.RibbitError as e:
                if self.fixed and "far end closed" in str(e):  # [A_MEMORY_GONE_WHILE_I_WRITE_MY_OWN_V1] something answered there and
                    tried = None                              # went as the session opened: a memory that is gone, not an address
                    continue                                  # with nothing at it. The next connect is to whatever is there next
                if self.fixed:
                    raise
                record(self.who, "nothing-answers", where=where or "", said=str(e))
                print(time.strftime("%H:%M:%S ") + "[WS-ATTACH] %s: nothing answers for %s's RAM at %s (%s); held until fdf-app says it is served or %s is written"
                      % (self.who, APP, where or "no address", str(e).split(": ", 1)[-1], fdf_appram.HOSTS), file=sys.stderr, flush=True)
        began = time.time(); self._again = []                 # for the record: this attach's lots of tickets said again
        self._phases = {"session_opened_s": round(began - t_attach, 3)}   # and how long each part of it took
        mine = list(self._mine.items())
        saw = dict(self._seen[1]) if self._seen[0] is not None else {}   # whom this SARA saw each ticket it created granted to
        try:
            # [ONLY_A_TICKET_SOMEBODY_HOLDS_IS_BROUGHT_FORWARD_V1] (John, 2 Dec 2026: "Tickets not claimed are not brought
            # forward after a split or merge. Why would they be?" "...the tickets themselves must be reasserted by the
            # claimants, only on failover.") What this SARA says again is the tickets it holds, from its own copies, in
            # one call ([A_SARA_BRINGS_ITS_OWN_BACK_IN_ONE_CALL_V1]: a line for this SARA, then a line a ticket) -- and
            # only into a memory that replaced the one it held them in. The same memory found again after only the
            # session ended still has them. A ticket it issued and nobody holds is said by nobody: it is not there.
            same = self.memories > 0 and self._where == where and self._host_started is not None and self._started(memory) == self._host_started
            held = [b for (op, _), b in mine if op == "claim"]
            if held and not same:
                self._says_again(memory, held)
                # [WHAT_IT_SAID_AGAIN_IS_NOT_READ_BACK_V1] (0.38. John's nodes, 11 Dec 2026: Seattle5 held 784,683 tickets of
                # the race before when the RAM host was changed; it said them again in 71 s, took part in the next
                # race, and did not say what it had won while its read of its granted tuples read all 784,683 back
                # from the new memory. Measured here: three claimants holding about 150,000 each said their result
                # 5 s after a 1.6 s race.) What this SARA said again is its own, and it has it. Each call that said a
                # lot again answered how many of them are this SARA's in this memory: when every call was answered
                # and that is all of them, the memory holds what this SARA holds, and its read of its granted
                # tuples begins after them. When it is not all of them, something there is not as this SARA has it
                # (its creator saw a ticket granted to another), and its read begins at the beginning and tells it.
                a = self._again[-1]
                memory.granted_begins = memory.newest(GRANTED, self.who) if not a["not_answered_in_their_time"] and a.get("its_here") == len(held) else 0
            self._phases["said_again_s"] = round(time.time() - began, 3); t1 = time.time()
            # [THE_CREATOR_SAYS_WHO_IT_SAW_GRANTED_V1] (John, 2 Dec 2026: "Put that into the JSON that is the value of the
            # tuple.") What this SARA created and saw granted is its own to say: in a memory that replaced the one it
            # saw it in, its own tuple for each ticket, whose value says who won. The ticket takes it over the word
            # of anyone who says it holds the ticket.
            if saw and not same:
                # [WHO_IT_SAW_GRANTED_IS_SAID_A_LOT_AT_A_TIME_V1] the same tuples, many to a call, a lot at a time, each lot
                # timed by this SARA: until 0.26 a write a ticket (23,000 of them: 11 s; 802,000: not finished).
                lines = [{"ticket": t, "sha": made["sha"], "exp": made["exp"], "bn": made["n"], "won": w["won"], "claim": w["wn"], "at": w["at"]}
                         for t, w in saw.items() for made in [self._mine.get(("issue", t))] if made]
                self._said_in_lots(memory, "saw", lines, "ticket(s) it created and saw granted")
            self._phases["said_who_it_saw_granted_s"] = round(time.time() - t1, 3); self._phases["saw_granted"] = len(saw) if not same else 0
            for (sv, va, inst), (bag, own) in list(self._cells.items()):     # [A_PARTICIPANT_KEEPS_ITS_OWN_OUTSIDE_THE_RAM_V1] its other
                if own or not same:                                          # cells: one that stays is still in the same memory
                    memory.write(sv, va, inst, bag, own=own)
            memory.newest(SERVICE, "sara")                    # (its own is in: one call there and back; its presence tuple is written by _attach, last)
        except ribbit.RibbitError as e:
            # [A_MEMORY_GONE_WHILE_I_WRITE_MY_OWN_V1] (the acceptance study, restart:reassertion, 2026-11-25: every SARA ended
            # here with "nothing more is tried") the memory this SARA was writing its own truth into is gone too. Nothing
            # of that attempt stands; it is done again, whole, in the memory that answers next.
            record(self.who, "attach-not-finished", where=where, said=str(e), after_s=round(time.time() - began, 3), held=len([1 for (op, _) in self._mine if op == "claim"]))
            print(time.strftime("%H:%M:%S ") + "[WS-ATTACH] %s: the memory at %s went while this SARA was writing its own truth into it (%s); done again in the next one"
                  % (self.who, where, str(e).split(": ", 1)[-1]), file=sys.stderr, flush=True)
            # [A_SESSION_I_OPENED_AND_DROP_IS_CLOSED_V1] (the acceptance study on 0.11, 2026-11-25: this session was left open,
            # so the host went on seeing this SARA's name as that session's, "which is up", and refused every session
            # this SARA opened after it: it tried 290 times in 10 s and never got in.)
            # [AN_ANSWER_THAT_REFUSES_IS_WAITED_ON_V1] (the app-host test on 0.11, 2026-11-25: a RAM host that answered every
            # try with the same error was tried again at once, without end, until Python ran out of stack.) A memory
            # that is gone is tried again at once: what is there next is another memory. A memory that ANSWERED and
            # refused is still there, so this SARA holds a read on the SARAs present until that family changes -- the
            # session its name belongs to going is such a change -- and tries then.
            if "HTTP " in str(e) or "ERROR" in str(e):
                try:
                    last = max([c["id"] for c in memory.read(SERVICE, "sara")] or [0])
                    memory.read(SERVICE, "sara", "", after=last, wait_s=ribbit.HOLD_S)
                except ribbit.RibbitError:
                    pass
            try: memory.close()
            except Exception: pass
            return None, where, mine, "%s; and the memory after it went during the writing" % why
        return memory, where, mine, why

    @staticmethod
    def _started(memory):
        """when the RAM host of this memory says it started (its stats cell), or None"""
        try:
            # (a RAM host writes its stats cell within a second of a change, and this session opening is one: a host
            # that has only just started may not have written it yet, so the read is held until it is there)
            cells = memory.read(APP, "stats") or memory.read(APP, "stats", "", after=0, wait_s=3.0)
            return next((c["bag"].get("started") for c in cells if isinstance(c.get("bag"), dict)), None)
        except ribbit.RibbitError:
            return None

    def _attach(self, why):
        """find the RAM, write my own truth into it, and only then let this SARA's calls use it"""
        self._attach_began = time.time()
        while True:
            memory, where, mine, why = self._attach_once(why)
            if memory is not None:
                break
        self._refused = memory.refused()
        self.memories += 1
        t_started = time.time()
        started = self._started(memory)                       # the RAM host's own stats cell: when this one started
        getattr(self, "_phases", {})["read_when_it_started_s"] = round(time.time() - t_started, 3)
        # a memory that replaced another: not the first, and not the same RAM host found again after only the session ended
        memory.after_another = self.memories > 1 and not (self._where == where and started is not None and started == self._host_started)
        self.replaced += 1 if memory.after_another else 0
        # [THE_SAME_MEMORY_ON_A_NEW_SESSION_IS_READ_ON_FROM_WHERE_IT_WAS_V1] (Seattle7, 1 Dec 2026: its session was ended and
        # opened again on the same RAM host, and its claimant then ran three races from before it had started -- their
        # go cells were still in that memory, and it read the family from its beginning.) A memory's number is which
        # memory it is, not which session: the same memory found again has the same number, and a reader's place in a
        # family of it (cells_after's marks) stands.
        memory.number = self.replaced + 1
        event = self._what_happened(self._where, where, self._host_started, started); self._where, self._host_started = where, started
        was, self.memory = self.memory, memory                # one store, replaced whole, by this thread only
        try:
            memory.write(SERVICE, "sara", self.who, dict({"build": BUILD, "own": len([1 for (op, _) in self._mine if op == "claim"])}, **self._says), own=True)
            self._last = max([c["id"] for c in memory.read(SERVICE, "sara")] or [0])   # where this SARA's one held read begins
        except ribbit.RibbitError:
            self._last = 0                                    # this memory went too: the read held on it says so, and it is done again
        print(time.strftime("%H:%M:%S ") + "[WS-ATTACH] %s: %s, %s's RAM at %s (%s)%s; %d of its own issue(s) and won claim(s) and %d other cell(s) of its own made again in this memory; nobody is waited for"
              % (self.who, BUILD.split(" [")[0], APP, where, why, event, len(mine), len(self._cells)), file=sys.stderr, flush=True)
        t = time.time(); rtt = None
        try: memory.newest(SERVICE, "sara"); rtt = round(1000 * (time.time() - t), 1)   # for the record: one small call there and back
        except ribbit.RibbitError: pass
        record(self.who, "attached", rtt_ms=rtt, phases=dict(getattr(self, "_phases", {}), whole_s=round(time.time() - getattr(self, "_attach_began", time.time()), 3)), where=where, was=getattr(was, "where", None) and was.where.split("/")[0], why=why, memory=memory.number, memories=self.memories,
               another_memory=bool(memory.after_another), ram_host_started=started, ram_host_cell=self._last, build=BUILD.split(" [")[0],
               issues=len([1 for (op, _) in self._mine if op == "issue"]), holds=len([1 for (op, _) in self._mine if op == "claim"]), cells=len(self._cells),
               said_again=getattr(self, "_again", []), since_gone_s=round(time.time() - self._gone_at, 3) if getattr(self, "_gone_at", None) else None,
               window=self.pace.window if hasattr(self, "pace") else None)
        self._gone_at = None
        # [ITS_OWN_IS_SAID_AGAIN_ALL_AT_ONCE_V1] the one check, a count, after all of it was sent: what the calls that said
        # it answered. Nothing is read back and nothing waits for it.
        for a in getattr(self, "_again", []):
            if a["what"] == "again":
                record(self.who, "reasserted", memory=memory.number, said=a["lines"], its_here=a["its_here"], not_answered_in_their_time=a["not_answered_in_their_time"],
                       same=a["its_here"] == a["lines"], granted_read_begins_after=getattr(memory, "granted_begins", 0))
                if a["its_here"] < a["lines"] and not a["not_answered_in_their_time"]:
                    print(time.strftime("%H:%M:%S ") + "[WS-ATTACH] %s: it said %d ticket(s) it holds again at %s and %d of them are its own there; its read of its granted tuples begins at the beginning and says which"
                          % (self.who, a["lines"], where, a["its_here"]), file=sys.stderr, flush=True)
        # [A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1] its own is said and its session is where its calls are made (self.memory,
        # above). Its presence tuple is written after that, the last write: whoever holds a read on it and is given it
        # finds this SARA's calls being made here. Then its held reads are set up in this memory, each on its own
        # thread, which ends with this memory.
        threading.Thread(target=self._read_a_family, args=(GRANTED, self.who, self._granted_to_me), daemon=True, name="worldshepherd-granted-" + self.who).start()
        if self._creator_reads:                               # it has created tickets: its read of them, in this memory from its beginning
            threading.Thread(target=self._read_a_family, args=(GRANTED, "", self._granted_of_mine), daemon=True, name="worldshepherd-tickets-" + self.who).start()

    @staticmethod
    def _what_happened(was, now, started_was=None, started=None):
        """[A_PARTICIPANT_KEEPS_ITS_OWN_OUTSIDE_THE_RAM_V1] "Assume a network event has happened. What was it?" Said from what
        this machine can read: where the RAM was, where it is, whether the machine it was on is still named in the
        hosts file, and whether the Role's configuration names a machine for it (its admin's Change RAM host)."""
        if was is None:
            return ""
        if was == now and started is not None and started == started_was:
            # (Seattle7, 2026-11-30 and 2026-12-01: its session alone was closed by the far end in two 400,000-ticket races
            # that the other six claimants finished on the same RAM host.) Both ends of a session give up on it when the
            # other has not answered for 5 s ([KEEPALIVE_5S_V1]): the far end closing this one, with its RAM host still
            # the same one, is that, or a frame it could not read.
            return (". THE NETWORK EVENT: this machine's session to the RAM host at %s was ended by the far end, and the RAM host is the same one "
                    "(started %s), its memory with it: nothing from this machine reached it for 5 s (the path between them stopped carrying, "
                    "or this machine stopped), or it could not read what this machine sent. The RAM host's log says which (session down)"
                    % (now, time.strftime("%H:%M:%S", time.localtime(started))))
        if was == now:
            return ". THE NETWORK EVENT: the RAM host at %s ended and one is serving at the same address again (it was restarted); this is a new, empty memory" % now
        ip = was.rsplit(":", 1)[0]
        try:
            still = any(l.split()[:1] == [ip] and "FrogNetHost" in l for l in open(fdf_appram.HOSTS))
        except OSError:
            still = None
        try:
            placed = bool(((fdf_appram.config_of(APP) or {}).get("placed") or {}).get(RAM))
        except Exception:
            placed = False
        return (". THE NETWORK EVENT: %s's RAM is served at %s now; it was at %s. %s; %s. This is a new, empty memory"
                % (APP, now, was, "The machine at %s is still on the network" % ip if still else "The machine at %s is no longer named in %s: it left the network" % (ip, fdf_appram.HOSTS)
                   if still is not None else "%s was not read" % fdf_appram.HOSTS,
                   "the Role's configuration names a machine for this RAM (its admin's Change RAM host)" if placed else "no machine is named for this RAM: the calculation chose"))

    def keep(self, service, variable, instance, bag, own=False):
        """one more cell of this participant's own: kept here, outside the RAM, and written in the memory it is on now
        and in every memory it is on after"""
        self._cells[(service, variable, instance)] = (bag, own)
        self._in_the_memory(lambda m: m.write(service, variable, instance, bag, own=own))

    def cells_after(self, service, variable, marks, wait_s=None, once=False):
        """the family's cells this participant has not been given yet, held until there are some (wait_s 0: what is
        there now). `marks` is the caller's: how far it has read in each memory this participant has been on. In a
        memory it has not read it begins at the beginning: what the others wrote again there is what it looks for."""
        def read(m):
            cells = m.read(service, variable, "", after=marks.get(m.number, 0), wait_s=ribbit.HOLD_S if wait_s is None else wait_s)
            if cells:
                marks[m.number] = max(c["id"] for c in cells)
            return cells
        while True:
            cells = self._in_the_memory(read)
            if cells or wait_s == 0 or once:                  # once: one held read of wait_s, and what it brought (nothing, if nothing was written)
                return cells

    def in_the_memory(self, call):
        """`call(memory)` in the memory this participant is on; if that memory goes under it, in the next one"""
        return self._in_the_memory(call)

    def _hold_the_saras(self):
        """the one read this SARA holds: the SARAs' family, where its own cell is. It ends when the memory is gone: that is the event."""
        while True:
            memory, last = self.memory, self._last
            try:
                while True:
                    for c in memory.read(SERVICE, "sara", after=last, wait_s=ribbit.HOLD_S):
                        last = max(last, c["id"])
            except ribbit.RibbitError as gone:
                memory.known_gone = True                      # [A_CALL_IS_NOT_FIRST_MADE_IN_A_MEMORY_KNOWN_GONE_V1]: from here its calls wait for the next
                self._gone_at = time.time()
                record(self.who, "session-ended", where=memory.where.split("/")[0], memory=getattr(memory, "number", None), said=str(gone),
                       issues=len([1 for (op, _) in self._mine if op == "issue"]), holds=len([1 for (op, _) in self._mine if op == "claim"]), window=self.pace.window)
                time.sleep(0.25)                              # [SLOW_IS_NOT_GONE_V1] "pause a quarter second and try again"
                try:
                    self._attach("the memory it was reading is gone: %s" % str(gone).split(": ", 1)[-1])
                except ribbit.RibbitError as e:               # a named address with nothing there: said, and this SARA's calls say it too
                    print(time.strftime("%H:%M:%S ") + "[WS-ATTACH] %s: no RAM manager at %s (%s). Its %d own cell(s) are in no memory; nothing more is tried"
                          % (self.who, self.fixed, str(e).split(": ", 1)[-1], len(self._mine)), file=sys.stderr, flush=True)
                    memory.nothing_there = str(e)
                    return

    def _in_the_memory(self, call):
        """make `call(memory)` in the memory this SARA is on. If that memory is gone the call fails, at once, with
        RamNotAvailable ([A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1]): nothing here waits for a memory. If the memory is
        there and slow, back off and make the call again ([SLOW_IS_NOT_GONE_V1])."""
        slow = 0
        while True:
            memory = self.memory
            # [A_CALL_IS_NOT_FIRST_MADE_IN_A_MEMORY_KNOWN_GONE_V1] (the acceptance study, 3 Dec 2026: registrations first made
            # 0.6 s after the RAM host had been replaced went to the memory that was gone.) Once this SARA's own read
            # has told it the memory is gone, a call is not made there.
            if getattr(memory, "known_gone", False):
                if getattr(memory, "nothing_there", None):
                    raise NoRamManager("%s: no RAM manager at %s: %s" % (self.who, self.fixed, memory.nothing_there))
                raise RamNotAvailable("%s: the RAM is not available: its memory at %s is gone, and this SARA is saying its own again where the RAM is served now" % (self.who, memory.where.split("/")[0]))
            try:
                return call(memory)
            except ribbit.RibbitError as e:
                # [SLOW_IS_NOT_GONE_V1] (John, 3 Dec 2026: "If we miss one, we miss it and the test fails. However, we didn't
                # change RAM. ... If you get a failure, pause a quarter second and try again. Really, the RAM host is
                # only down when the permanent socket to the other computer is down ... We need to be smarter about
                # this and not just drop because the other side is slow. If it's slow but still answering, it's just
                # slow and we need to back off. If it's not there at all, we need to abort." This replaces
                # of 2 Dec, which handed a call not answered in time to its caller.)
                #   the memory is gone (its session ended, or it was replaced): the call fails, RamNotAvailable
                #       ([A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1], John, 12 Dec 2026). No RAM manager at all, or
                #       what answers at the address is not this Role's RAM manager: NoRamManager, the abort.
                #   the session is up and the call was not answered in its time: the RAM host is there and slow. This
                #       SARA backs off -- a quarter second, then twice that each time, to 8 s -- and makes the call
                #       again, for as long as the session stays up. Said once each time the pause grows.
                #   the RAM host answered and refused the call: the caller's to know.
                if "not this service's API" in str(e):         # (12 Dec 2026: a RAM host started without this Role's API answered every
                    # call so, ended the session, and a program that held for its SARA and called again did so 75 times a second.)
                    raise NoRamManager("%s: what answers at %s is not worldshepherd's RAM manager (%s)" % (self.who, memory.where.split("/")[0], str(e).split(": ", 1)[-1][:120]))
                if "ESTALE" in str(e) or memory is not self.memory or self._session_ended(memory):
                    if getattr(memory, "nothing_there", None):
                        raise NoRamManager("%s: no RAM manager at %s: %s" % (self.who, self.fixed, memory.nothing_there))
                    raise RamNotAvailable("%s: the RAM is not available: the memory at %s went under this call (%s)" % (self.who, memory.where.split("/")[0], str(e).split(": ", 1)[-1][:200]))
                if "no reply within the timeout" not in str(e):
                    raise                                     # the memory is there and refused this call: the caller's to know
                pause = min(0.25 * (2 ** slow), 8.0)
                if slow < 6:
                    print(time.strftime("%H:%M:%S ") + "[WS-SLOW] %s: %s did not answer a call in its time and its session is up: it is slow, not gone. Pausing %.2f s and making the call again (%d time(s) so far)"
                          % (self.who, memory.where, pause, slow + 1), file=sys.stderr, flush=True)
                record(self.who, "slow", where=memory.where.split("/")[0], pause_s=pause, times=slow + 1, said=str(e))
                slow += 1
                self.slow += 1
                time.sleep(pause)

    def held_until_on_a_memory(self):
        """[A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1] For a program whose call failed with RamNotAvailable and that goes on
        when the RAM is there again. It holds a read, on a session of its own, on this SARA's own presence tuple
        (worldshepherd, sara, <who>) where the RAM is served now, and returns when that tuple is there: it is the last
        thing this SARA writes when it has said its own again, after its calls are being made in that memory. Where
        nothing answers yet it holds for the platform's word that the RAM is served (fdf_appram.wait_served). With one
        RAM host's address given and nothing there: NoRamManager. It waits on no thread of this SARA."""
        seen = None
        while True:
            m = self.memory
            if getattr(m, "nothing_there", None):
                raise NoRamManager("%s: no RAM manager at %s: %s" % (self.who, self.fixed, m.nothing_there))
            if not getattr(m, "known_gone", False) and not self._session_ended(m):
                return
            if not self.fixed and seen is None:
                # what is served as this begins: read before the RAM is tried, so a change made while it is being tried is
                # not held for again. (0.40 and 0.41 raised here when the SystemRam did not take the read. John's nodes,
                # 12 Dec 2026: Seattle5's claimant ended so, as its hosts file was being rewritten by a merge. The
                # platform's wait already says what the event is then: the hosts file being written, at which it asks
                # the SystemRam again. fdf_appram.wait_served, NOT_HELD.)
                seen = fdf_appram.wait_served(APP, RAM)
                if seen == fdf_appram.NOT_HELD:
                    print(time.strftime("%H:%M:%S ") + "[WS-ATTACH] %s: the SystemRam did not take the read on where %s's RAM is served; the next event is this machine's hosts file being written" % (self.who, APP), file=sys.stderr, flush=True)
                    record(self.who, "serving-read-not-taken")
            where = self.fixed or fdf_appram.where(APP, RAM)  # change made while it is being tried is not held for again
            try:
                host, port = where.rsplit(":", 1)
                mine = ribbit.Memory(host, int(port), API)
            except (ribbit.RibbitError, ValueError) as e:
                if self.fixed and "far end closed" not in str(e):
                    raise NoRamManager("%s: no RAM manager at %s: %s" % (self.who, self.fixed, str(e).split(": ", 1)[-1]))
                if not self.fixed:
                    seen = fdf_appram.wait_served(APP, RAM, seen)
                continue
            try:
                after = mine.newest(SERVICE, "sara")          # read first, so a tuple written between the two reads below is given
                there = any(c.get("bag") for c in mine.read(SERVICE, "sara", self.who))
                while not there:
                    cells = mine.read(SERVICE, "sara", self.who, after=after, wait_s=ribbit.HOLD_S)
                    if not cells:
                        self._waiting("held-until-on-a-memory", "this SARA's presence tuple (%s, sara, %s) at %s: it is saying its own again there" % (SERVICE, self.who, where))
                    for c in cells:
                        after = max(after, c["id"]); there = there or bool(c.get("bag"))
            except ribbit.RibbitError:
                pass                                          # that memory went too: where the RAM is served next
            finally:
                try: mine.close()
                except Exception: pass

    @staticmethod
    def _session_ended(memory):
        try:
            memory.read(SERVICE, "sara", "-")       # any read: a session that has ended says so
            return False
        except ribbit.RibbitError as e:
            # [SLOW_IS_NOT_GONE_V1] (John's nodes, 12 Dec 2026: Seattle7 said "the RAM is not available" of a RAM host on a
            # machine that had run out of memory and answered nothing in time; its socket was up.) A read that is not
            # answered in its time is a session that is up and slow. Only a session that says it has ended has ended.
            return "no reply within the timeout" not in str(e)

    # ---- a ticket -------------------------------------------------------------------------------------------
    @staticmethod
    def _ticket(memory, op, body):
        """one of the ticket's two operations, in the memory itself: {"state": ...} and, for a claim, {"outcome": ...}"""
        r = memory.call("POST", memory.api + "?op=" + op, json.dumps(body))
        if not r.get("ok"):
            raise RuntimeError("%s refused %s of %s: %s" % (memory.where, op, body.get("ticket", "this SARA's own"), r.get("error", r)))
        return r

    # [A_TICKET_IT_CREATES_IS_ITS_OWN_FROM_THE_FIRST_V1] (John's nodes, 12 Dec 2026: the RAM was moved while a controller was
    # registering 1,000,000 tickets; its register_many failed, as it must, and made again it ended with "duplicate
    # ticket_id": the tickets of the lots that had been answered were already its own.) A ticket this SARA sets out to
    # create is its own from then: its copy is in _mine before anything is sent, with the memory it was first sent to.
    # "told": its caller has been answered about it. Registering a ticket whose caller was told is the contract's
    # duplicate. Registering one that is this SARA's own and whose caller was not told -- the call that made it failed
    # -- is that same registration: the ticket is sent as it was (the same number; "again" in any memory but the one
    # it was first sent to, where it may have been made and granted), and the ticket answers that it is this SARA's.
    def _to_create(self, ticket_id, sha, exp):
        own = self._mine.get(("issue", ticket_id))
        if own is None:
            return self._mine.setdefault(("issue", ticket_id), {"who": self.who, "ticket": ticket_id, "sha": sha, "exp": float(exp), "n": next(self._n), "told": False})
        if own.get("told", True):
            raise ValueError("duplicate ticket_id")
        return own

    @staticmethod
    def _as_sent(own, memory):
        first = own.setdefault("in", memory.number)
        b = {k: own[k] for k in ("who", "ticket", "sha", "exp", "n")}
        if memory.number != first:                            # [A_REGISTRATION_MADE_AGAIN_IN_ANOTHER_MEMORY_IS_NOT_A_NEW_TICKET_V1]
            b["again"] = 1
        return b

    def _created(self, own, r):
        """the ticket's answer to being created: it is this SARA's, or the contract's duplicate"""
        if not r.get("ok"):
            raise RuntimeError("%s refused issue of %s: %s" % (self.memory.where, own["ticket"], r.get("error", r)))
        state = r["state"]
        if state is None or state["by"] != self.who or state["bn"] != own["n"]:
            self._mine.pop(("issue", own["ticket"]), None)    # another's, or not created: not this SARA's
            raise ValueError("duplicate ticket_id")

    def register(self, *, ticket_id, ticket_sha256, expires_at):
        own = self._to_create(ticket_id, ticket_sha256, expires_at)
        self._creates()
        self._created(own, self._in_the_memory(lambda memory: self._ticket(memory, "issue", self._as_sent(own, memory))))
        own["told"] = True

    def register_many(self, tickets, at_once=1000, said=None):
        """[THE_ISSUER_REGISTERS_IN_LOTS_V1] (John's nodes, 2 Dec 2026: the machine the controller ran on registered 400,000
        tickets with one call and one Python thread's wait for each, on up to 455 threads, and it alone had its session
        to the RAM host ended for saying nothing for 5 s. John: "the test needs to give up the CPU once in a while. Have
        the test program work in batches of 1K.") tickets: [(ticket_id, ticket_sha256, expires_at)]. Each is the register
        `register` makes, with the same answer; they are sent `at_once` at a time, all of a lot in flight together on
        this SARA's one session, no thread for any, one lot after another. said(n): called after each lot with how many
        are registered."""
        tickets = list(tickets)
        done, mine = 0, []
        self._creates()
        for some in self.pace.lots(tickets):                  # [THE_SENDER_PACES_ITSELF_V1] its window of them at once, not a fixed 1,000
            lot = [self._to_create(t, sha, exp) for t, sha, exp in some]
            def call(memory):
                return memory.call_many("POST", memory.api + "?op=issue", [json.dumps(self._as_sent(own, memory)) for own in lot])
            for own, (ms, r) in zip(lot, self._in_the_memory(call)):
                self._created(own, r)
            mine += lot
            done += len(lot)
            if said: said(done)
        for own in mine:                                      # the call returns: its caller is told of every one
            own["told"] = True

    def _read_a_family(self, service, variable, take, begins=None):
        """one read held on a family in the memory this SARA is on when it starts: take(memory, again, cells) for each answer --
        again: this is another memory, read from its beginning. take(None, False, None) when the read has ended.
        begins (memory, id): in that memory the read begins after that id, and not at the memory's beginning."""
        seen_in, last = (begins[0], begins[1]) if begins else (None, 0)
        on = begins[0] if begins else self.memory             # the memory this read is held in: it ends with it
        while True:
            def read(memory):
                if memory is not on:
                    raise RamNotAvailable("the memory this read was held in is gone")
                again = memory is not seen_in and (seen_in is None or memory.after_another)
                # (a memory this SARA came to after another: from the family's beginning, or, for its own granted tuples, after
                # those it said again itself [WHAT_IT_SAID_AGAIN_IS_NOT_READ_BACK_V1])
                first = getattr(memory, "granted_begins", 0) if (service, variable) == (GRANTED, self.who) else 0
                return memory, again, memory.read(service, variable, "", after=(first if again else last), wait_s=ribbit.HOLD_S)
            try:
                memory, again, cells = self._in_the_memory(read)
            except (ribbit.RibbitError, NoRamManager) as e:
                print(time.strftime("%H:%M:%S ") + "[WS-TICKETS] %s: the read held on (%s, %s) ended (%s); what it was given so far is kept" % (self.who, service, variable or "*", e),
                      file=sys.stderr, flush=True)
                take(None, False, None)
                return
            if again:
                last = getattr(memory, "granted_begins", 0) if (service, variable) == (GRANTED, self.who) else 0
            seen_in = memory
            for c in cells:
                last = max(last, c["id"])
            try:
                take(memory, again, cells)
            except Exception as e:
                # [A_READ_THAT_ENDS_SAYS_SO_V1] (the same run: the traceback was on the claimant's terminal and nowhere a
                # program could read.) What this read was given could not be taken in: said, with what it was, and
                # the read goes on. It is a fault in this program and is not hidden: the line says FAULT.
                record(self.who, "FAULT-in-a-read", family="%s.%s" % (service, variable or "*"), error=repr(e), cells=len(cells), last=last, memory=getattr(memory, "number", None))
                print(time.strftime("%H:%M:%S ") + "[WS-TICKETS] %s: FAULT: what the read held on (%s, %s) was given could not be taken in (%r); the read goes on"
                      % (self.who, service, variable or "*", e), file=sys.stderr, flush=True)

    def _granted_to_me(self, memory, again, cells):
        """[THE_WINNER_IS_GRANTED_ITS_TICKET_V1] (John, 2 Dec 2026: "The first one to claim the ticket, done through another
        call to the API on the RAM manager, wins and gets the held read on his 'Ticket granted' tuple set." "...only the
        winning one gets a callback with the claimed ticket info in it -- just enough to construct the object.") The
        read this SARA holds on its own family, (ticketmanager, <this SARA>): each ticket it was granted, as the ticket
        wrote it. From it this SARA makes its own copy of the ticket -- the copy it says again in a memory that replaces
        this one. A claim whose answer never reached it (its session ended) is known here all the same."""
        # how far this read has got, by the memory's number: the same memory on a new session has the same number and
        # its ids go on, so what was read before its session ended is still read
        # [WHAT_IT_HOLDS_IS_KNOWN_AFTER_ITS_SESSION_ENDED_V1] (Seattle7, 3 Dec 2026: its session ended after it was given its last
        # ticket, it was on the same RAM host again at once, and it never said what it had won: this was kept by the
        # session, a new one had read nothing, and nothing more was written for it to read. The run did not complete.)
        for c in cells or ():
            bag = c["bag"]
            if not bag:                                       # [THE_CREATOR_SAYS_WHO_IT_SAW_GRANTED_V1] its creator saw it granted to another: it is not this SARA's
                self._mine.pop(("claim", c["instance"]), None)
            if bag and ("claim", bag["ticket"]) not in self._mine:
                self._keeps({"ticket": bag["ticket"], "sha": bag["sha"], "exp": bag["exp"], "by": bag["by"], "bn": bag["bn"], "n": bag["claim"], "at": bag["at"]})
        self._lets_go()                                       # this thread, and no other, lets old copies go

    def _creates(self):
        """this SARA creates tickets: from its first, it holds a read on ticketmanager and is told who each went to"""
        if next(self._creating) == 0:
            # [THE_CREATOR_READS_FROM_ITS_FIRST_TICKET_V1] (John's nodes, 4 Dec 2026: a 200-ticket run had all six results and
            # never finished. Its controller, in New York, began this read at the beginning of a memory in Seattle that
            # held the tickets of the run before it. Measured here: 200 tickets in 0.4 s in an empty memory, 5.8 s in
            # one that held 300,000.) None of this SARA's tickets is granted before it creates its first: the read
            # begins at what is newest there now, in this memory. In a memory it comes to after, from its beginning.
            begins = self._in_the_memory(lambda m: (m, m.newest(GRANTED, "")))
            record(self.who, "creates", memory=begins[0].number, granted_read_begins_after=begins[1])
            self._tickets_read_to = (begins[0].number, begins[1])
            self._says_how_far(begins[0])                     # before its thread starts: from here on that thread alone writes it
            self._creator_reads = True                        # in each later memory _attach starts this read, from that memory's beginning
            threading.Thread(target=self._read_a_family, args=(GRANTED, "", self._granted_of_mine, begins), daemon=True, name="worldshepherd-creator-" + self.who).start()

    def _granted_of_mine(self, memory, again, cells):
        """[NOBODY_READS_EVERY_TICKET_V1] (John, 2 Dec 2026: "Are we tripping these tickets around for some reason?" Every
        participant held a read on the whole service: every ticket's issue and win went to every one of them.) Only a
        SARA that creates tickets holds this read, on ticketmanager: each ticket as it is granted, and to whom. What it
        keeps is its own tickets."""
        if memory is None:                                    # the read ended with its memory: the next one's is started by _attach
            return
        tickets = {} if again or self._seen[0] is None else self._seen[1]
        for c in cells:
            bag = c["bag"]
            if bag and bag.get("by") == self.who:
                tickets[c["instance"]] = {"won": c["variable"], "wn": bag["claim"], "at": bag["at"]}
                self._won_ever[c["instance"]] = c["variable"]
        was = 0 if again or self._tickets_read_to[0] != memory.number else self._tickets_read_to[1]
        self._tickets_read_to = (memory.number, max([was] + [c["id"] for c in cells or ()]))
        self._seen = (memory, tickets)
        self._says_how_far(memory)

    def _says_how_far(self, memory):
        """[NO_THREAD_OF_A_SARA_WAITS_ON_ANOTHER_V1] how far this SARA's read of the tickets it created has got, in its own
        cell: (sara, <this SARA>, read.ticketmanager) {"memory", "to"}. Written by the thread that reads them, after
        it has taken in what it was given. Whoever needs to know it has caught up holds a read on this cell."""
        try: memory.write(READS, self.who, "read." + GRANTED, {"memory": memory.number, "to": self._tickets_read_to[1]})
        except ribbit.RibbitError: pass                       # the session ended: the read that follows says so, and it is written in the next memory

    def say(self, **what):
        """something this SARA says of itself, in its own presence cell (worldshepherd, sara, <this SARA>): written now,
        and again with the cell in every memory it is on after. Whoever reads the service is given it in its place among
        the tickets -- after every ticket created before it."""
        self._says.update(what)
        self._in_the_memory(lambda m: m.write(SERVICE, "sara", self.who, dict({"build": BUILD, "own": sum(1 for op, _ in list(self._mine) if op == "claim")}, **self._says), own=True))

    # ---- [A_TICKET_IS_UNASSIGNED_UNTIL_IT_IS_ASSIGNED_V1] (John, 2 Dec 2026: "Every claimant gets a held read that says there is a new
    # ticket. Not the other way around. The ticket exists, therefore the claimant can see it." "Have an API that gives
    # you the next available ticket, or NULL.") A ticket is a tuple in (worldshepherd, unassigned) from its creation
    # until it is assigned; then it is (ticketmanager, <winner>, <ticket>). A claimant asks for the next one and is
    # given it or told there is none; a ticket that is taken is in nobody's sight, so nobody asks for it.
    def next_tickets(self, how_many=1):
        """`how_many` calls for the next available ticket, in flight together on this SARA's one session. Returns
        ([the tickets it was given, each as its granted tuple says it: {"ticket","sha","exp","by","bn","claim","at"}],
        [how long each call took, ms]). Fewer than asked: there were no more when the rest were answered. Each one given
        is this SARA's: its own copy is made here, as its granted tuple makes it."""
        how_many = min(how_many, self.pace.window)            # [THE_SENDER_PACES_ITSELF_V1] never more in flight than its window
        ns = [next(self._n) for _ in range(how_many)]
        made, began = [0], time.monotonic()
        def call(m):
            # made again (the RAM host was slow, or the session ended under it): each call says so, and the RAM
            # manager gives back the ticket it gave that call the first time, if it gave one
            made[0] += 1
            return m.call_many("POST", m.api + "?op=next", [json.dumps({"who": self.who, "n": n} if made[0] == 1 else {"who": self.who, "n": n, "again": 1}) for n in ns])
        given, took = [], []
        for ms, r in self._in_the_memory(call):
            if not r.get("ok"):
                raise RuntimeError("%s refused next: %s" % (self.memory.where, r.get("error", r)))
            took.append(ms)
            t = r.get("ticket")
            if t:
                self._keeps({"ticket": t["ticket"], "sha": t["sha"], "exp": t["exp"], "by": t["by"], "bn": t["bn"], "n": t["claim"], "at": float(t["at"])})
                given.append(t)
        if len(given) == how_many:                            # a lot with nothing to give says nothing of the way there
            self.pace.took(how_many, time.monotonic() - began)
        return given, took

    def _says_again(self, memory, held):
        self._said_in_lots(memory, "again", held, "ticket(s) it holds")

    LOT = 1000                                                # lines to a call when this SARA says its own again

    def _said_in_lots(self, memory, op, held, what):
        """[ITS_OWN_IS_SAID_AGAIN_ALL_AT_ONCE_V1] (John, 4 Dec 2026: "have the recovery launch the 1,000 at a time as groups in
        parallel, and they don't need to be checked. Just reassert the memory as quickly as possible. If you must run
        a check, save it until all the uploads have been completed and check the count of the family.")
        What this SARA says again in the memory it is attaching to -- the tickets it holds (op=again), the tickets it
        created and saw granted (op=saw) -- goes LOT lines to a call, and every call is launched at once on its one
        session. No answer is examined: a call not answered in its time on a session that is up was still sent, and
        slow is not gone ([SLOW_IS_NOT_GONE_V1]). Only a session that has ended raises, and the attach is done again.
        The one check is after everything is sent, and it is a count (_count_what_it_said_again).
        Every call but the last is the same size: the session layer keeps a template for each shape of call it has
        seen, and a call of N lines is a shape of its own (4 Dec 2026, in the sandbox: calls of 2,000 to 16,000 lines
        took the RAM host from 144 MB to 3 GB)."""
        lots = [held[k:k + self.LOT] for k in range(0, len(held), self.LOT)]
        head, out = json.dumps({"who": self.who}), {}

        def say(k, part):
            try:
                out[k] = memory.call("POST", memory.api + "?op=" + op, "\n".join([head] + [json.dumps(b) for b in part]))
            except ribbit.RibbitError as e:
                out[k] = e
        began = time.time()
        ts = [threading.Thread(target=say, args=(k, part), daemon=True) for k, part in enumerate(lots)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        late = [k for k in range(len(lots)) if isinstance(out[k], ribbit.RibbitError) and "no reply within the timeout" in str(out[k])]
        for k in range(len(lots)):
            if isinstance(out[k], ribbit.RibbitError) and k not in late:
                raise out[k]                                  # the session ended: this attach is done again in the memory that answers next
        self._again.append({"what": op, "lines": len(held), "calls": len(lots), "s": round(time.time() - began, 3), "not_answered_in_their_time": len(late),
                            "its_here": sum(int(r.get("held", 0)) for r in out.values() if isinstance(r, dict))})   # op=again answers how many are its own here

    def _keeps(self, copy):
        """[A_COPY_IS_KEPT_NO_LONGER_THAN_ITS_TICKET_COULD_MATTER_V1] (BABox, 3 Dec 2026: it had been given 1,200,000 tickets over
        three races, kept its own copy of every one for the life of the process, and stopped answering.) This SARA's
        own copy of a ticket it holds: kept to say the ticket again in a memory that replaces this one. A ticket past
        its expiry is refused by any memory whoever holds it, so its copy is let go: ten minutes after its expiry."""
        # [A_COPY_IS_LET_GO_BY_ONE_THREAD_AT_A_TIME_V1] (Seattle3B, 4 Dec 2026: 912 s into a 2,000,000-ticket run its read
        # of what it was granted ended with KeyError here, and it never said what it had won: the run waited on it
        # without end. Two threads keep copies -- the one that asks for tickets and the one that reads what was
        # granted -- and both let old ones go: one removed a copy between the other's looking for it and deleting
        # it.) One thread at a time, and letting go of a copy that is already gone is nothing.
        # [NO_THREAD_OF_A_SARA_WAITS_ON_ANOTHER_V1] keeping a copy is two stores, each whole by itself; any thread may. Letting
        # old ones go is the granted read's thread's alone (_lets_go), so there is nothing to take turns over.
        self._mine.setdefault(("claim", copy["ticket"]), copy)        # one copy: the one there first (its "presented" mark is on it)
        self._kept.append((float(copy["exp"]), copy["ticket"]))

    def _lets_go(self):
        """the copies whose tickets are ten minutes past their expiry are let go. Called by one thread only."""
        past = time.time() - 600.0
        while self._kept and self._kept[0][0] < past:
            _, t = self._kept.popleft()
            c = self._mine.get(("claim", t))
            if c is not None and float(c["exp"]) < past:
                self._mine.pop(("claim", t), None)

    def granted_so_far(self):
        """how many of the tickets this SARA created it has read as granted (its read on ticketmanager)"""
        return len(self._seen[1])

    def holds(self, tickets):
        """which of `tickets` this SARA holds, as it stands now: every ticket an answer gave it, and every ticket its
        granted tuples have said is its own. Nothing is waited for ([NO_THREAD_OF_A_SARA_WAITS_ON_ANOTHER_V1]). A call
        whose answer was lost with its session is made again and answered with the same ticket ([SLOW_IS_NOT_GONE_V1]),
        so what the answers gave is what it was given."""
        return [t for t in tickets if ("claim", t) in self._mine]

    def unassigned(self):
        """the tickets nobody has been assigned, as the family says now: {ticket: {"sha","exp","by","bn"}}. To see
        whether there are any; a claimant asks for the next one (next_tickets), it does not pick from these."""
        return {c["instance"]: c["bag"] for c in self._in_the_memory(lambda m: m.read(SERVICE, "unassigned")) if c["bag"]}

    def here_now(self):
        """where the family that says tickets are available stands now: pass it to wait_for_something after finding
        nothing to do"""
        return self._in_the_memory(lambda m: (m.number, m.newest(SERVICE, "available")))

    def wait_for_something(self, since):
        """[TICKETS_AVAILABLE_IS_ONE_TUPLE_V1] (John, 12 Dec 2026: "All the claimants need to know is that there are tickets
        available. That is a held read." "The claimants should not be SENT anything. They should REQUEST the next
        ticket.") The held read on (worldshepherd, available): the ticket manager's one tuple there, written when it
        has tickets after having had none, and a SARA's own tuple there when it has something to tell those waiting
        (tells_the_waiting). Returns when one is written after `since` (here_now()), or at once in another memory.
        What it is sent is that one small tuple: never a ticket. (To 0.41 this read was on the whole service, and its
        answer carried every ticket created since: 160 to 385 bytes a ticket to every claimant, measured.)
        While it is held, this SARA is an available claimant ([WHEN_NO_READER_V1])."""
        def read(m):
            if m.number != since[0]:
                return True
            return bool(m.read(SERVICE, "available", "", after=since[1], wait_s=ribbit.HOLD_S))
        while not self._in_the_memory(read):
            self._waiting("wait-for-something", "(%s, available) to be written after id %d in memory %d" % (SERVICE, since[1], since[0]))

    def tells_the_waiting(self):
        """this SARA has said something of itself (say) that a claimant waiting for tickets must look at: its own tuple
        (worldshepherd, available, <this SARA>), which their held read is on"""
        self._in_the_memory(lambda m: m.write(SERVICE, "available", self.who, {"at": time.time()}, own=True))

    def _waiting(self, where, what):
        """[A_WAIT_SAYS_WHAT_IT_WAITS_FOR_V1] (John's nodes, 11 Dec 2026: Seattle5's claimant never said what it won and its
        terminal said nothing: every wait it could have been in was silent.) A wait that has passed its hold with
        nothing says where it is and what it waits for, on the terminal and in the record, each time."""
        record(self.who, "waiting", where=where, waits_for=what, memory=getattr(self.memory, "number", None))
        print(time.strftime("%H:%M:%S ") + "[WS-WAITING] %s: %s: %.0f s more with nothing; waiting for %s" % (self.who, where, ribbit.HOLD_S, what), file=sys.stderr, flush=True)

    def said(self):
        """what each SARA on this memory says of itself now: {who: its presence cell}"""
        return {c["instance"]: c["bag"] for c in self._in_the_memory(lambda m: m.read(SERVICE, "sara")) if c["bag"]}

    def won_of_mine_as_read(self):
        """[THE_VERDICT_IS_WHAT_THE_CREATOR_HAS_READ_V1] (John, 5 Dec 2026, of a run whose RAM host was reset in the middle:
        "It seems to be hung". The controller waited until its family in the memory it was then on held as many wins as
        the claimants had counted. The claimants counted across both memories; 155 of 50,000 wins were never said in the
        second one, so the count was never reached and the wait never ended.)
        {ticket: who won it} for every ticket this SARA created and has read as granted, in any memory it has been on,
        once its read of the granted tuples has reached the newest one written in this memory when this was called.
        [NO_THREAD_OF_A_SARA_WAITS_ON_ANOTHER_V1] How far that read has got is its thread's own cell in the memory; this
        holds a read on that cell. It waits for no count and on no thread."""
        cell = "read." + GRANTED
        while True:
            def caught_up(m):
                newest = m.newest(GRANTED, "")
                if newest == 0: return True
                after = 0
                while True:
                    cells = m.read(READS, self.who, cell, after=after, wait_s=ribbit.HOLD_S) if after else m.read(READS, self.who, cell)
                    for c in cells:
                        after = max(after, c["id"]); b = c.get("bag") or {}
                        if b.get("ended") or (b.get("memory") == m.number and b.get("to", 0) >= newest): return True
                        if b.get("memory") not in (None, m.number): return False      # written in another memory's numbering: ask again
                    if not cells:
                        if not after: after = m.newest(READS, self.who)               # not written yet: held from here
                        else: self._waiting("won-of-mine", "its read of the tickets it created to reach id %d in memory %d, as (%s, %s, %s) says" % (newest, m.number, READS, self.who, cell))
            if self._in_the_memory(caught_up):
                return dict(self._won_ever)

    # ---- a claim: a call to the ticket; it takes the first, and any later call fails -----------------------
    # [A_CONSUMED_TICKET_IS_ITS_CLAIMANTS_V1] (John Fawcett, 12 Dec 2026: "The ticket must be first created and consumed from
    # the ticket manager. After that it is a property of the claimant. You find out if one exists by querying for it."
    # And, of what 0.40 did instead: "This is basic OO stuff. Stop doing message passing and locks and contention.")
    #
    # A ticket is created in the ticket manager and consumed from it, once, by the ticket's own compare-and-swap
    # (op=next: the next one; op=claim: the one named). From then on it is this SARA's: the ticket wrote itself into
    # this SARA's family, (ticketmanager, <this SARA>, <ticket>), and this SARA's copy of it is in _mine, put there by
    # the call's answer or by its read of its own family, whichever is first. Presenting a ticket (his contract's
    # `claim`) is then this SARA looking at its own property:
    #     it is mine and I have not presented it    -> granted, and it is marked presented. No call.
    #     it is mine and I have presented it        -> "ticket already consumed". No call.
    #     it is not mine                            -> it is consumed from the ticket manager, by name. The ticket
    #                                                  answers who has it. Mine: as above. Another's: consumed.
    # Nothing here knows whether an earlier call was answered. A call that failed because the RAM was not available
    # and had consumed the ticket left the ticket this SARA's, and that is what the next look finds: in _mine if its
    # read has brought it, and otherwise in the ticket's answer (its `won` is this SARA).
    def _my_copy(self, ticket_id, state, n):
        """this SARA's one copy of a ticket that is its own: the one there already, or this one"""
        return self._mine.setdefault(("claim", ticket_id), {"ticket": ticket_id, "sha": state["sha"], "exp": state["exp"], "by": state["by"], "bn": state["bn"],
                                                            "n": n, "at": float(state["at"])})

    def _presents(self, copy, ticket_sha256, now):
        """(TicketClaim, state) for a ticket that is this SARA's own, presented now: refused in his contract's order
        (another digest, past its expiry, presented before), else granted, once."""
        t = copy["ticket"]
        state = {"sha": copy["sha"], "exp": copy["exp"], "by": copy["by"], "bn": copy["bn"], "won": self.who, "wn": copy["n"], "at": copy["at"]}
        if copy["sha"] != ticket_sha256:
            return TicketClaim(False, t, self.REASON["digest"]), state
        if float(now) > float(copy["exp"]):
            return TicketClaim(False, t, self.REASON["expired"]), state
        mark = next(self._n)                                  # this presentation's own number
        if copy.setdefault("presented", mark) != mark:        # one store into its own copy: whichever thread is first has presented it
            return TicketClaim(False, t, self.REASON["consumed"]), state
        return TicketClaim(True, t, "ticket claimed for one-time host execution", float(copy["at"])), state

    def _claim_answered(self, body, r, after_another, now):
        """(TicketClaim, the ticket's state) from the ticket's answer to being consumed by name"""
        if not r.get("ok"):
            raise RuntimeError("%s refused the claim of %s: %s" % (self.memory.where, body["ticket"], r.get("error", r)))
        state, outcome = r["state"], r["outcome"]
        # [A_TICKET_NOT_THERE_AFTER_A_FAILOVER_IS_NOT_KNOWN_ABSENT_V1] in a memory that replaced the one this SARA was on, a
        # ticket that is not there is not known to be absent: it may have been consumed in the memory before.
        if outcome == "absent" and after_another:
            outcome = "unknown"
        if outcome == "claimed" or (outcome == "consumed" and state and state.get("won") == self.who):
            return self._presents(self._my_copy(body["ticket"], state, body["n"] if outcome == "claimed" else state["wn"]), body["sha"], now)[0], state
        return TicketClaim(False, body["ticket"], self.REASON[outcome]), state

    def claim_as_it_stands(self, ticket_id, ticket_sha256, now):
        """(TicketClaim, the ticket's state as it stands for this claim)"""
        mine = self._mine.get(("claim", ticket_id))
        if mine:                                              # this SARA's own: it looks at its own property
            self.answered_here += 1
            return self._presents(mine, ticket_sha256, now)
        n, made, began = next(self._n), [], time.monotonic()
        # [A_HELD_CLAIM_AGES_V1] a call made again after a pause (the RAM host was slow) is that much older, and says so
        def call(memory):
            made.append(memory)
            body = {"who": self.who, "ticket": ticket_id, "sha": ticket_sha256, "n": n,
                    "at": float(now) + (time.monotonic() - began if len(made) > 1 else 0.0)}
            return self._ticket(memory, "claim", body), body
        r, body = self._in_the_memory(call)
        return self._claim_answered(body, r, made[-1].after_another, now)

    REASON = {"absent": "ticket not registered in this ledger", "digest": "ticket digest does not match registered ticket",
              "expired": "ticket expired", "consumed": "ticket already consumed",
              # [A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1] not one of his stores' four: his stores do not lose their ledger
              "unknown": "ticket outcome unknown after recovery"}

    def claim(self, *, ticket_id, ticket_sha256, now):
        return self.claim_as_it_stands(ticket_id, ticket_sha256, now)[0]

    def claim_many(self, claims, at_once=1000):
        """[MANY_CALLS_ARE_IN_FLIGHT_AT_ONCE_V1] claims: [(ticket_id, ticket_sha256, now)]. Each is the claim `claim` makes,
        with the same answer. Those that are this SARA's own are answered from its own copies; the rest are consumed
        from the ticket manager, `at_once` of them in flight together on this SARA's one session; no thread waits on
        any one. Returns [(TicketClaim, milliseconds it took)] in order."""
        out = []
        for some in self.pace.lots(list(claims)):             # [THE_SENDER_PACES_ITSELF_V1]
            own = {t: c for t, _, _ in some for c in [self._mine.get(("claim", t))] if c}       # this SARA's own already
            lot = [(t, sha, float(now), next(self._n)) for t, sha, now in some if t not in own]
            made, began, answered = [], time.monotonic(), {}
            def call(memory):
                made.append(memory)
                older = time.monotonic() - began if len(made) > 1 else 0.0          # [A_HELD_CLAIM_AGES_V1]
                bodies = [{"who": self.who, "ticket": t, "sha": sha, "n": n, "at": now + older} for t, sha, now, n in lot]
                return bodies, memory.call_many("POST", memory.api + "?op=claim", [json.dumps(b) for b in bodies])
            if lot:
                bodies, answers = self._in_the_memory(call)
                for (t, sha, now, n), body, (ms, r) in zip(lot, bodies, answers):
                    answered[t] = (self._claim_answered(body, r, made[-1].after_another, now)[0], ms)
            for t, sha, now in some:
                if t in answered: out.append(answered[t])
                else:
                    self.answered_here += 1
                    out.append((self._presents(own[t], sha, now)[0], 0.0))
        return out

    def status(self, ticket_id):
        """how a ticket stands: asked of the ticket itself, by its name"""
        return self.status_of(ticket_id, self._in_the_memory(lambda memory: self._ticket(memory, "status", {"ticket": ticket_id}))["state"])

    def status_many(self, ticket_ids, each=None):
        """the status of many tickets. One this SARA created and has been told was granted is answered from that, with no
        call; any other is asked of the ticket, as `status` does. Returns {ticket_id: the contract's status}, and sets
        asked_for to how many were asked for."""
        seen, out, ask = self._seen[1], {}, []
        for t in ticket_ids:
            won, mine = seen.get(t), self._mine.get(("issue", t))
            if won and mine: out[t] = self.status_of(t, dict(mine, won=won["won"], at=won["at"]))
            else: ask.append(t)
        self.asked_for = len(ask)
        if ask:
            each = each or (lambda items, fn: [fn(x) for x in items])
            for t, st in each(ask, lambda t: (t, self.status(t))): out[t] = st
        return out

    @staticmethod
    def status_of(ticket_id, state):
        """the contract's status, from a ticket's state (read from its cells, or as its claim operation answered)"""
        if state is None:
            return {"known": False, "ticket_id": ticket_id}
        return {"known": True, "ticket_id": ticket_id, "ticket_sha256": state["sha"],
                "expires_at": float(state["exp"]), "consumed": bool(state["won"]),
                "consumed_at": float(state["at"]) if state["won"] else None}

    def record(self, ticket_id):
        """the ticket as the SharedClaimRecord the contract names: read from the ticket, kept nowhere"""
        s = self.status(ticket_id)
        if not s["known"]:
            raise KeyError(ticket_id)
        return SharedClaimRecord(ticket_sha256=s["ticket_sha256"], expires_at=s["expires_at"],
                                 consumed_at=s["consumed_at"])
