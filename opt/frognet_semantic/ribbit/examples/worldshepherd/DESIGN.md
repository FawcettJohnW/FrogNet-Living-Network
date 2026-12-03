# WorldShepherd SARA on the memory -- design (0.20, 2026-12-02: the section "0.20 ... the ticket model now" is current; first written for 0.9, 2026-11-25)

Incumbent: Brandon Ray Davis's SARA, `github.com/Bdavis1390/Sara_pro`.
- `main` (234ef0c, 7 Oct 2026): `deployments/sara_verified_local_v1`, three services on one machine. No network code.
- branch `worldshepherd/connectors-distributed-claim-contract-v1-20260913` (52b3764): the connector read-ticket
  ledger and its `SharedClaimStore` contract. This is the part meant to span machines, and its own text says it does
  not yet: "distributed replay protection is not claimed until it is validated against a live shared Postgres
  deployment with multiple SARA workers" (`connector_ticket_postgres.py`).

Contract kept: `SharedClaimStore` (`register`, `claim`, `status`), `SharedReadTicketLedger`, `ReadExecutionBroker`,
the ticket format, the reason strings, and the branch's five connector test files (31 tests), unmodified.

## What a ticket is, in SARA's terms
A SARA issues a read ticket (single use, 5-300 s). A host that is about to execute it claims it. Exactly one claim
may succeed, wherever the claimants are. The stock stores make that one claim with a lock (`ThreadSafeSharedClaimStore`),
a `BEGIN IMMEDIATE` transaction (`SqliteReadTicketLedger`) or `UPDATE ... WHERE consumed_at IS NULL` (`PostgresClaimStore`).

## WorldShepherd's RAM is a FrogNet app service (`[THE_RAM_IS_A_SERVICE_V1]`)
The app is `worldshepherd` and it has one RAM, `general`
(`fdf-app config worldshepherd general --host general=worldshepherd-ram --admin USER:PASSWORD`).
It is served by the app's own RAM host, `worldshepherd-ram`, started by `fdf-app` on the machine the election names
`worldshepherdHost.frognet` in `/etc/hosts`, on the port in the app's one configuration tuple. `fdf-app` holds its
listening socket. The RAM host runs no operation of WorldShepherd's: a ticket is cells SARAs write and read. It
keeps no file of them.

## The app's RAM host decides its writes (`[THE_APPS_RAM_HOST_DECIDES_ITS_WRITES_V1]`, 0.9)
Who may write a cell is the app's rule, and the app's RAM host enforces it. Every RAM host is derived from the
platform's and is not bound by it: `worldshepherd_ram.cpp` is the platform's `RamHost` with three rules about the
service `worldshepherd`, asked of every write once its coordinates and bag are known (the platform's `refuse_cell`).
Until 0.9 the general `fdf-ram` served this RAM and had none of them: any session could write a claim in any name
saying won (Brandon Davis, reading the code, 2026-11-25).

| rule | |
|---|---|
| `[A_SARA_WRITES_ONLY_ITS_OWN_CELLS_V1]` | a cell names its writer (`sara` `<who>`; `issue.<who>.<n>`, `claim.<who>.<n>`). A name belongs to the machine whose session first wrote it, for the life of the memory, and while that session is up to that session alone. Who owns a name is itself memory: the first cell, by write order, in the host's own `(#worldshepherd, who.<who>)` |
| `[A_CELL_SAYS_WHAT_ITS_KIND_SAYS_V1]` | an issue says `sha` and `exp`; a claim says `sha` and `at`; nothing else is in the service |
| `[WON_IS_CONSISTENT_WITH_THE_TICKET_V1]` | a claim that says won is refused when this memory shows it false; `Ticket` applies the same digest and expiry rule for every reader |

What the host cannot know is whether a consistent claim that says won in a new memory was the winner in the one
before. That is open, and `ACCEPTANCE.md` says what closes it.

## What the acceptance study changed in a SARA (0.9)
`ACCEPTANCE.md` has the measurements. Each rule is in `ribbit_claim_store.py` where it acts.

| rule | |
|---|---|
| `[A_MEMORY_GONE_WHILE_I_WRITE_MY_OWN_V1]` | a memory that goes while a SARA writes its own truth into it: the attach is done again, whole, in the next |
| `[A_CALL_HAS_ONE_CELL_V1]` | a call names its cell once. Made again after its session ended, it reads first and writes only if its cell is not there |
| `[A_SARA_THAT_LEFT_IS_WAITED_FOR_V1]` | removed in 0.12 (nobody is waited for). It was: a SARA that left the memory less than a ticket's life ago is waited for like one that was there when it was lost |
| `[A_HELD_CLAIM_AGES_V1]` | a claim that is made again is as old as it has been held: what it writes says so, and it is answered at that time |

## How long a cell stays
A cell stays for the life of that memory, not of its
writer's session: a ticket a SARA consumed is still consumed after that SARA has gone.

A SARA is given no address. It finds the RAM as any program on a node does (`fdf_appram.where`: the AppHost line and
the port). 0.1 to 0.7 had a RAM manager of their own (`worldshepherd-ram`), started by hand and named by HOST:PORT;
that is gone (John, 2026-11-24: "It should always be a service").

**One addition to the platform, `fdf-app` r54 (`[SERVING_SAID_V1]`).** Each machine's election writes its own
`/etc/hosts` at its own moment, so a program on another machine could read the new AppHost before that machine's
`fdf-ram` was listening, and nothing on the network said when it was (the `.up` file is on the serving machine only).
`fdf-app` now writes `(fdf-app, serving, <app>.<ram>.<guid>)` = where its socket listens and the pid behind it, in
the SystemRam, and removes it when it serves the RAM no longer. A SARA that finds nothing listening holds a read on
that family (`frognet_held`, which also ends when `/etc/hosts` is written). `rinab/tools/test_fdf_app.py` passes as
before (13 checks).

## A ticket is one record (`[A_TICKET_IS_ONE_RECORD_V1]`, 0.11)
**This replaces 0.9's truth table and its claim, and everything above that describes a ticket as "its cells, derived
by every reader": the sections "The app's RAM host decides its writes" and "What the acceptance study changed"
describe 0.9's cells (`ticket.<id>` holding `issue.<who>.<n>` and `claim.<who>.<n>`, a claim saying `won`).**

How it got here, in John's words on 2026-11-25. On 0.9, where every claimant wrote its claim into the ticket's
family: "That's not froggish. One thread is writing into the process space of another thread." "The ticket should be
writing into its own space, after it does what it needs to do. If you're going to go OO, go fully OO." On a rebuild
that walked the service's log and took four calls a claim: "You do not have to use what is in ram_memory.hpp. You
can derive or just write your own thing. You can combine things so there's only one call to the server." On 0.10,
which kept the ticket as bookkeeping cells and read its state back as text on every call: "There should be no walks.
No acks, no copying things around." "Stop now and restart. You have the contract and the validation. The rest is now
greenfield. Write it like a single machine multithreaded lockless system."

## 0.23 (3 December 2026, 2026-12-03b): a candidate is a machine that is up -- read this first

What happened on John's nodes: BABox locked up during a 2,000,000-ticket race. Nobody could log in to it. It stayed in
the list of claimants and every later run hung waiting for it. John: "Its system status should be out of date. Its
capability tuple or whatever the base heartbeat in the system ram is. That's how you tell if the other machine is up and
should be included as a candidate."

What the code said before this: nothing in the SystemRam was written on a schedule by a machine. A capability tuple is
written at start and when its slow part changes. The daemon and the proxy call `frognet_tuples.heartbeat`
(`[NODE_HEARTBEAT_TS_V1]`), which is not in core. Everything that said "this machine is here" stood on its permanent
socket, and a machine whose programs have stopped still has a kernel that keeps that socket up.

There are three rules now.

1. `[A_MACHINE_REASSERTS_ITS_CAPABILITY_EVERY_MINUTE_V1]` (platform, fdf-app r66). John: "It needs to reassert the
   capability tuple once a minute. That should be a REQ_SAME and RESP_SAME almost every time." Each machine's fdf-app
   writes its capability tuples `(fdf-app, can, <app>.<ram>.<guid>)` again every `fdfram.CAPABILITY_S` (60 s), as they
   are. The request is the same bytes and the answer (`{ok, sensor_id}`) is the same bytes. api.php renews the row's
   written time on every write; a held read's signature does not include the time, so no reader is woken.
   `fdfram.machines_now()` takes each machine's newest capability tuple and its age against the newest capability
   tuple in the same memory, on the SystemRam's clock, so no machine's clock is compared with another's. A machine
   `CAPABILITY_MISSED` (3) writes behind the newest, 180 s, is not up. The door (`ram.php`) puts `up`, `age_s` and
   `written` in each machine's `node`, and the Admin app's Nodes tab shows an Up column. (A first version of this
   wrote a separate status tuple every 5 s; John replaced it with this the same morning.)
2. `[A_CANDIDATE_IS_A_MACHINE_THAT_IS_UP_V1]` (`harness/race.py`). A claimant names its machine (its guid, from the
   node's facts) in its `can` cell. The controller reads `fdfram.machines_now()` and a claimant whose machine is not
   up, or has no capability tuple, or that names no machine while others do (a claimant from before 0.23), is printed as
   `NOT A CANDIDATE` with the reason and left out. A machine whose fdf-app is older than r66 does not write its
   tuple again, so beside r66 machines it reads as not up 180 s after it started.
3. `[THERE_AND_SILENT_IS_NOT_WAITED_FOR_V1]` (`harness/race.py`). The machine being up does not say the claimant
   program is working. A claimant that has not said it is ready `SILENT_S` (10 s) after the last one that did is
   printed as `NOT IN THIS RUN` and the run goes on. After the go, when every ticket is granted and a claimant has not
   written its result 10 s after the last one that did, it is printed as `NOT HEARD FROM`, the controller says how
   many tickets the tickets themselves say it was granted, and the verdict is given from the tickets.

And one repair: `[A_COPY_IS_KEPT_NO_LONGER_THAN_ITS_TICKET_COULD_MATTER_V1]`. A claimant kept its own copy of every
ticket it was granted for the life of its process (to say it again in a memory that replaces this one). BABox had
been granted about 1,200,000 over three runs. A copy is now let go ten minutes after its ticket's expiry. Whether
this is what locked BABox up is not confirmed: nobody could get into it.

Tests: `rinab/tools/test_fdf_app.py` check 14b (a machine's fdf-app stopped with SIGSTOP, sockets left up, is not up
three periods later and up again when continued; the period is 2 s in the test); `harness/test_a_candidate_is_a_machine_that_is_up.py`.

## 0.22 (3 December 2026, 2026-12-03a): slow is not gone, and the sender paces itself

John, 3 Dec 2026: "If we miss one, we miss it and the test fails. However, we didn't change RAM. ... the RAM host is
only down when the permanent socket to the other computer is down, or when the program on the other side is not
running fast enough ... In that case, the failure is not a failure but we're treating it like one. ... If it's slow
but still answering, it's just slow and we need to back off. If it's not there at all, we need to abort." "The timeout
to the RAM host is probably way too short, but also too long. If it goes past a few seconds, that means we have to back
off the requests to that machine ... deterministically and from the reference of the machine making the requests."

- **The window** (`Pace`, `[THE_SENDER_PACES_ITSELF_V1]`). A participant has so many calls in flight at once: it begins
  at 32, doubles after a full lot answered within 0.5 s (to 1,000), halves after a lot that took over 2 s (to 1). It
  measures with its own clock only. Registering, claiming by name and asking for the next ticket all go through it.
- **Slow** (`[SLOW_IS_NOT_GONE_V1]`). A call not answered in its time on a session that is up is made again after a
  pause: a quarter second, doubling to 8 s, for as long as the session is up. `op=next` made again says `"again": 1`
  and is given the ticket it was given the first time.
- **Gone.** The session's socket ended: pause a quarter second, reconnect. The same RAM host (same start time): the
  same memory, carried on. Another: the next memory. Nothing there: `NoRamManager`.
- **What a claimant holds** is what its granted tuples say (`holds`), whatever became of an answer.

Measured in the sandbox (40,000 tickets, one claimant beside the RAM host, one 100 ms away; the RAM host's program
stopped with SIGSTOP, its socket up):

| RAM host | run took | verdict | near's window | far's window | calls made again |
|---|---|---|---|---|---|
| never stopped | 6.6 s | PASS | grew to 1,000, never shrank | grew to 1,000, never shrank | 0 |
| stopped 4 s | 10.9 s | PASS | halved once (1,000 to 500), back to 1,000 | halved once (256 to 128), back to 1,000 | 0 |
| stopped 20 s | 26.9 s | PASS | halved once, back to 1,000 | halved once (64 to 32), back to 1,000 | 0 |

## 0.21 (2 December 2026, 2026-12-02e): a ticket is unassigned until it is assigned

John, 2 Dec 2026, on 0.20 (where every claimant's read was given every ticket and each made a claim for it): "Every
claimant gets a held read that says there is a new ticket. Not the other way around. The ticket exists, therefore the
claimant can see it." "When you create the tickets, you add them to a family tickets.unassigned.ticketnumber. Then when
you assign it, you remove it from tickets.unassigned.ticketnumber and put it where it belongs. To find out if there
are any tickets, you query ticket.unassigned.*" "Have an API that gives you the next available ticket, or NULL."
"They don't need to scan the list of registrations or anything like that. It's a FIFO."

| truth | owner (its one writer) | where it lives | readers, and their trigger |
|---|---|---|---|
| a ticket nobody has been assigned | the ticket | `(worldshepherd, unassigned, <ticket>)` `{"sha","exp","by","bn"}`, from its creation until it is assigned or its time is past | anyone, to see whether there are any; a waiting claimant's held read on the service is its trigger |
| a ticket assigned | the ticket | `(ticketmanager, <winner>, <ticket>)` `{"ticket","sha","exp","by","bn","claim","at"}` | its winner and its creator |
| which ticket is next | the RAM manager | a first-in-first-out list of the tickets created here (`Unassigned` in `worldshepherd_ram.cpp`: appended once each, taken once each, lock-free) | `op=next` |

- `op=next {"who","n"}` -> `{"ticket": the caller's granted tuple, or null}`. The next ticket to be had is the
  caller's. Nobody else is given it, so nobody asks for a ticket that is taken. `null`: there is none now.
- A claimant (`RibbitClaimStore.next_tickets(n)`: n calls in flight on its one session) asks; given none, it holds a
  read on WorldShepherd's service (`wait_for_something`) and asks again when something is written. While that read is
  held it is an available claimant (`[WHEN_NO_READER_V1]`: the family is `worldshepherd.unassigned`). While it takes
  in what it was given it holds no read and asks for nothing.
- `op=claim` by a ticket's name is still there (it is SARA's contract, and Brandon's tests use it); a ticket claimed
  that way leaves the unassigned family the same way.
- A ticket past its expiry by the RAM host's own clock leaves the unassigned family when it is next met. A caller's
  stated time does not remove it (`access:claim-past-expiry`).
- The platform's suspended standing read (below) is no longer what WorldShepherd uses; it stays a platform feature.
- Everything else of 0.20 below stands: the granted tuple, the creator's own tuple, what is brought forward after a
  failover, the policies, the Admin app.

Measured in the sandbox (one RAM host, one claimant beside it, one 100 ms away), 0.20 against 0.21:

| run | 0.20: near | 0.20: far | 0.21: near | 0.21: far |
|---|---|---|---|---|
| 40,000 tickets | won 40,000 in 7.8 s | won 0 in 10.5 s, 40,000 claims refused | given 34,773 in 5.6 s | given 5,227 in 5.4 s, none refused |
| 200,000 tickets | not run | not run | given 163,432 in 28.6 s | given 36,568 in 28.0 s |
| 4,000 tickets, 1 ms to take one in | won 2,374 in 2.9 s | won 1,626 in 3.0 s (4,000 claims) | given 3,640 in 4.2 s | given 360 in 3.9 s (381 calls, 20 at once) |

In 0.21 the claimants finish together and the run takes as long as registering the tickets does (about 7,000 a
second from one controller here). A claimant that asks for 1,000 at once when fewer are there is told "none" for the
rest: 20,241 and 6,776 such answers in the 40,000 run.

## 0.20 (2 December 2026): the ticket model now -- superseded by 0.21 above where the two differ

John re-specified the model on 2 December 2026 (his words are quoted in the code at each tag):

- **A request for a ticket is an API call to the RAM manager** (`op=issue`). The caller "is nothing at that point --
  not a claimant or anything". The call creates the ticket object in `worldshepherd-ram` and writes
  `(worldshepherd, ticket, <ticket>)`.
- **Claimants hold a standing read on the tickets** (`[A_CLAIMANT_HOLDS_A_STANDING_READ_ON_THE_TICKETS_V1]`,
  `ribbit_claim_store.Offered`, the platform's standing read: one request, the memory gives each ticket as it is
  created). Every claimant with a standing read is given the ticket.
- **A claim is another API call** (`op=claim`). The ticket takes the first; every later call fails. No claim is
  answered from a local copy (`[NOBODY_READS_EVERY_TICKET_V1]`).
- **The winner is granted its ticket** (`[THE_WINNER_IS_GRANTED_ITS_TICKET_V1]`): the ticket writes
  `(ticketmanager, <winner>, <ticket>)` `{"ticket","sha","exp","by","bn","claim","at"}`. The winner's read on
  `(ticketmanager, <itself>)` gives it "just enough to construct the object": its local copy exists only once it owns
  the ticket. The creator reads `ticketmanager` to learn who won. Nobody but the ticket writes there.
- **While a claimant takes in what it won, its standing read is suspended** (`with offers.working():`): "giving other
  machines a chance and evening out processing". Suspended, it is given nothing and the memory does not count it a
  reader of the tickets. Resumed, it reads on from where it stopped.
- **No reader means no claimant is available** (`[WHEN_NO_READER_V1]`, a platform feature, below). What `op=issue`
  does then is the ticket family's policy, chosen by the Role's admin: hold (the ticket is created and given to the
  first claimant back, and counted as waiting), drop (not created; the caller is told `"dropped": true`), error (not
  created; 409 `ENOREADER`). The ticket family's default is hold. A family a Role does not name is *No action*.
- **After a failover only tickets somebody holds are brought forward**
  (`[ONLY_A_TICKET_SOMEBODY_HOLDS_IS_BROUGHT_FORWARD_V1]`): each claimant says the tickets it owns again (`op=again`,
  one line a ticket, from its local copies). "Tickets not claimed are not brought forward after a split or merge. Why
  would they be?" A ticket not there in the new memory answers a claim `unknown`
  (`[A_TICKET_NOT_THERE_AFTER_A_FAILOVER_IS_NOT_KNOWN_ABSENT_V1]`).
- **The creator's own tuple says who it saw granted** (`[THE_CREATOR_SAYS_WHO_IT_SAW_GRANTED_V1]`, 0.20 2026-12-02d; John:
  "Put that into the JSON that is the value of the tuple."). The creator holds a read on `ticketmanager`, so it saw
  each of its tickets granted. In a memory that replaces the one it was on it writes, like everything else of its
  own, `(worldshepherd, created.<creator>, <ticket>)` `{"sha","exp","bn","won","claim","at"}`. Only the session that
  owns `<creator>` writes it. The ticket takes it: not there yet, it is made consumed by that winner; there already on
  a holder's word that names this creator, the creator's word stands and the other's granted tuple is written empty.
  Nobody is granted anything new by it. What stays open: a ticket whose creator did not see it won (its link was down)
  has only its claimant's word (`ACCEPTANCE.md`, `access:restored-winner(creator-did-not-see)`).
- **A registration sent again to another memory is not a new ticket**
  (`[A_REGISTRATION_MADE_AGAIN_IN_ANOTHER_MEMORY_IS_NOT_A_NEW_TICKET_V1]`). A registration in flight when the memory goes
  may have made the ticket there, and it may have been won there. The store sends it to the next memory marked
  `"again"`, and the ticket is made there as brought from an earlier memory: nobody new is granted it. Found by
  `test_the_apphost_moves.py` (a claimant and the tickets disagreed on one ticket in 6 of 10 runs; 15 of 15 pass after).
- (0.20's "nothing is retried above TCP" was replaced on 3 December 2026: see the section "0.22" at the top.)

| truth | owner (its one writer) | where it lives | readers, and their trigger |
|---|---|---|---|
| the ticket: digest, expiry, creator, winner | the ticket | one record in `worldshepherd-ram`, found by its id | `op=status` |
| that a ticket was created | the ticket | `(worldshepherd, ticket, <ticket>)` `{"sha","exp","by","bn"}` | every claimant: a standing read on the service |
| that a ticket was granted | the ticket | `(ticketmanager, <winner>, <ticket>)` | its winner (read on its own family) and its creator (read on `ticketmanager`) |
| the tickets I own | the claimant | in its own process, made from the grant | itself, to say them again after a failover |
| what a write does when nobody reads the family | the Role's admin | the Role's setting `families`, given to the RAM host by fdf-app | the memory, at each write |

Measured in the sandbox (one RAM host, one claimant beside it, one 100 ms away, `harness/race.py`):

| | near claimant | far claimant |
|---|---|---|
| 40,000 tickets, taking one in costs nothing | won 40,000 in 7.8 s | won 0 in 10.5 s |
| 4,000 tickets, taking one in costs 1 ms (`--work-ms 1`) | won 2,374 in 2.9 s | won 1,626 in 3.0 s |

The share follows who is free, not equal counts: a machine beside the RAM host hears of a ticket first and wins it
whenever it is not working.

### `[WHEN_NO_READER_V1]`: a Role names the families it sets; its admin says what a write does when nobody reads

John, 2 Dec 2026: "It kind of makes sense for the Role to, as part of its definition, identify the tuple families it
sets, and those can be designated by the admin as 'Hold for first available', 'Drop if none available', and 'Error if
none available'."

- `role.json` `"families": [{"service","variable" ("*": every family of the service),"sets","when_no_reader"}]`
  (`fdf_role.Role.families`).
- `fdf-app` writes `app-<app>-<ram>.families` (the definition's, overlaid by the configuration's own setting
  `families: {"SERVICE.VARIABLE": "hold|drop|error"}`), starts the RAM host with `RIBBIT_FAMILIES=<that file>`, and on
  adopting a configuration that changes it rewrites the file and sends the RAM host SIGHUP. The memory is kept.
- There are four policies: **none** (No action: a write like any other, nothing is looked at; the default, and every
  family a Role does not name -- John: "writing into memory that nobody reads is not an error. They may be
  intermediate values, or ones to be consumed later, perhaps by a dashboard"), **hold**, **drop**, **error**. Hold
  writes the tuple as none does and also counts the writes that found no reader (stats `families.<f>.held`).
- The memory counts the reads on each family (`ram_memory.hpp`: a held read while it is parked, a standing read while
  it is not suspended). A client's write into a family with no read is written (hold), not written and answered as
  written (drop), or refused 409 `ENOREADER` (error). Something said again as it was before a failover is written
  whoever reads (`ramm::WrittenAsItWas`).
- The RAM host says its families in its stats cell (`"families"`). The Admin app's **Tuple families** panel
  (`role-admin/ui/admin.js`) lists them with the three choices and what is in force; Apply sets the Role's setting.
- Tests: `rinab/tools/test_fdf_app.py` check 22 (through the Admin page, checked at the RAM host).

### `[A_STANDING_READ_IS_SUSPENDED_BY_ITS_READER_V1]` (ribbit-platform 0.79)

A reader suspends and resumes its standing read: wire op `0x7A` (u8 on, u16 service, u16 variable), C++
`frogram::Memory::follow_hold`, library `kr_follow` / `kr_follow_next` / `kr_follow_hold`, Python
`Memory.standing(service, variable, after)` -> `Standing.cells() / suspend() / resume()`. The answer to a suspend is
sent after any rows the read was already giving. Measured: 218 microseconds a suspend/resume pair on one machine.

### The Admin app (role-admin-2026-12-02-r3): three tabs

John, 2 Dec 2026: "For the GUI, separate into tabs. One for config, one for Tuple Config, and one for Metrics."

- **Config**: Role, Machines, RAM host.
- **Tuple Config**: Tuple families.
- **Metrics**: Nodes, Stats, Export, and the Role's own panels (WorldShepherd: Participants, Tickets).

Everything on Metrics is read from memory; nothing is asked of a machine or a program.

- *Nodes*: what each machine says of itself in its capability tuple (cores, memory, disk, load), with when it wrote
  it. Each machine writes its own on its own schedule. The door (`dc/ram.php`, `dc-door-2026-12-02-nodefacts1`) passes
  it through as `node`.
- *Stats*: the RAM host's own cell, with what each number did per second (from the two last cells the page was given).
- *Participants* (`[A_TEST_SAYS_WHAT_IT_IS_DOING_V1]`): each SARA's own cell `(worldshepherd, sara, <who>)`. The page asks
  the core to hold a read on that family (`RA.follow('sara')`, core op `follow`). The race's controller says its
  phase there (`registering`, `claiming`, `gathering`, `checking`, `done`) and each claimant what it is doing and, at
  the end, its claims, wins and claim p50/p99.
- *Export*: the builds, configuration, machines, where the RAM is served, every number and what each participant
  said, as one JSON text. No credential is in it.

What Brandon Davis asked to see (1 Dec 2026), and where it is. Where his metric assumes a queue or a retry, which this
design does not have, the nearest thing that exists is shown instead.

| He asked for | Shown as |
|---|---|
| registration attempts / unique completions | `registration_calls` / `tickets_issued` |
| completed authorizations, apart from restoration of consumption | `executions_authorized` / `consumptions_restored` |
| refusals, by kind | `claims_refused_already_consumed`, `_expired`, `_other_digest`, `_not_registered` |
| unresolved (unknown-outcome) holds | `claims_not_granted_outcome_unknown` |
| repeated authorization attempts | `claims_refused_already_consumed` |
| pending registrations, queue depth | no queue exists: a call is answered when it is made. Nearest: tickets not yet authorized (issued minus consumed), and for a hold family the writes that found no reader |
| retries / timeouts | no retry exists. Nearest: `tickets_brought_from_an_earlier_memory`, and sessions ever against sessions now |
| throughput | the per-second figure beside each counter |
| p50/p95/p99 latency | each claimant's own claim p50/p99 in Participants; the race's JSON line. No histogram is kept in the RAM host |
| per-node CPU/RSS | Nodes (each machine's own values); `rss_mb` and `cpu_s` of the RAM host |
| host epochs / transitions | the RAM host's `started` (to the microsecond) and where it is served, on Config |
| duplicate authorizations per ticket (target zero) | not a counter: the RAM host cannot count what its compare-and-swap prevents. The race's verdict and the acceptance study's `second_authorizations` measure it from outside |
| exportable run / build / configuration identifiers | Export |
| correlated event traces | the flight record on each node; `worldshepherd-boundary-trace.jsonl` from the acceptance study |
| same claimant authorized again after the RAM host is replaced | covered: the winner's ticket is brought forward consumed, and its own new claim is refused (`ACCEPTANCE.md`, cases 2, 3, 6, 9) |

### `[A_RAM_HOST_STARTED_IS_SAID_TO_THE_MICROSECOND_V1]` (ribbit-platform 0.80)

When a RAM host started is how a participant tells a new memory from the one it was on. It was said in whole
seconds: a host killed and started again within the second it first started in was taken for the same memory, and
the SARAs did not say their tickets again. Found by `test_the_apphost_moves.py` check 6.

## Before 0.19 (kept for the reasoning; superseded where it differs from the section above)

| truth | owner (its one writer) | where it lives | how it changes |
|---|---|---|---|
| the ticket: digest, expiry, issuer | the ticket | one record in `worldshepherd-ram`, found by its id | its issue is one word, set once by one compare-and-swap |
| who won it | the ticket | one word in that record | set once by one compare-and-swap |
| the ticket table | the RAM host | added to, never moved, never freed while the memory lives | a record is added once |
| that the ticket was issued | the ticket | `(worldshepherd, ticket, <ticket>)` `{"sha","exp","by","bn"[,"again":1]}` | written once, when it is issued; read by the ticket's name alone. `again`: its issuer brought it from an earlier memory |
| that the ticket was won | the ticket | `(worldshepherd, won.<its issuer>, <ticket>)` `{"won","wn","at"}` | written once, when it is won; the family is one issuer's won tickets, so the issuer's one held read on it fires for each |
| what I issued and what I won | the SARA | in its own process | it makes those calls again in a new memory |
| who won each ticket I issued | the issuing SARA | in its own process, with the issue; read from its held read on `(worldshepherd, won.<itself>)` | it says so when it makes the issue again in a new memory |

The ticket's two methods are region operations of `worldshepherd-ram`, each **one call** on the caller's session:

    op=issue {"who","ticket","sha","exp","n"}            -> {"state": the state, or null}
    op=claim {"who","ticket","sha","at","n"[,"held":1]}  -> {"outcome": claimed|consumed|digest|expired|absent|unknown, "state"}

A claim is refused in this order: no such ticket; another digest; `at` past the expiry; a winner already; its
outcome unknown (0.12, below: the ticket was brought into this memory from an earlier one). `<who>` is
the store's name plus a random token made when it opens; `<n>` is the number of the call. A call made again (its
session ended under it) carries the same `<n>` and is answered as before. An operation is refused unless `<who>` is
the calling session's (`[A_SARA_WRITES_ONLY_ITS_OWN_SPACE_V1]`): the name belongs to the machine whose session first
named it, and to that session alone while it is up. `status` is read, not asked: the cell `(worldshepherd, ticket, <ticket>)`, then the cell
`(worldshepherd, won.<by>, <ticket>)` in the family its issue names -- two reads of one cell each, each found by its
three indices.

**The indices** (`[EACH_FACT_ITS_OWN_CELL_V1]`; John 2026-11-26: "You are not locked into any specific tuple
indices. If the ones you have aren't working, use others."). Build 2026-11-25i kept both facts in one cell in the
issuer's family, `(worldshepherd, tickets.<issuer>, <ticket>)`, so the issuer's read was one family -- and then a SARA
that did not issue a ticket could not name its cell, and `status` became a call to the host. The two facts have
different readers, so each has its own cell: the issue under the ticket's name, which everyone knows; the win in its
issuer's family, which is the issuer's trigger and which the issue cell names. Nothing is stored twice, each cell is
written once, and no read names less than a family.

Nothing is locked. Nothing is searched for but a ticket by its id. Nothing is freed while the memory lives, so there
is no reclaimer in WorldShepherd and nobody is asked whether a free is safe.

**After the memory is replaced**, each SARA brings its own back to the new memory in one call, `op=again`
(a line `{"who"}`, then a line for each issue and each won claim; lines and not lists, because the wire keeps a
list out of line in a file on the RAM host's disk): its issues, and the claims it won, as held claims
(`[A_SARA_BRINGS_ITS_OWN_BACK_IN_ONE_CALL_V1]`: one call per ticket, one after another, measured 10 to 33 s of
recovery on a 100 ms link where 0.9 took 0.7 s). A held claim made before its ticket's issue is kept on the ticket; the issue, when
made, takes the first of them that names its digest within its expiry.

**A ticket brought into a new memory is not granted again** (`[A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1]`, 0.12,
2026-11-30). Brandon Davis, 2026-11-26: "no other claimant may be granted that same ticket while its earlier outcome
is unknown ... Expiry does not make the same ticket reusable ... A returning authenticated winner may restore
historical consumption." John chose this rule over a roster of SARAs kept by the host.

**The ticket is an object, and there is no guard** (`[A_TICKET_IS_AN_OBJECT_V1]`; John: "If you're going to go OO, go
fully OO and take advantage of all of it"; "There shouldn't be any guards"). In `worldshepherd_ram.cpp` a `Ticket`
has the methods `issued_as`, `claimed_anew`, `held_before` and `won_by`, and it asks its `Issue` what to do with a
new claim. `Issue` has two kinds. `IssuedHere` is made by `op=issue` and takes the first valid claim.
`BroughtFromAnEarlierMemory` is made by `op=again` when the ticket was not in this memory before; it has no way to
take a new claim, because this memory cannot see whether the ticket was won before. It answers `unknown` in the
ticket's life, and the ticket answers `expired` after. Neither authorizes anything. No call tests a flag: the
operation that makes the issue makes it of its kind, and from then on the ticket is that kind of ticket. In the next
memory the issuer makes it again the same way, so it is the same kind there (`ACCEPTANCE.md`, case 9). An issue that is in this memory already stands as it was
made, so a SARA whose link came back to the same memory changes nothing. What stands on a ticket brought back is
only what was so before:

- the winner its issuer saw (`[THE_ISSUER_SAYS_WHO_WON_V1]`: the issuer holds one read on its own tickets' family,
  keeps each winner with the issue, and says it in its `op=again` line, so the ticket is made again consumed);
- the claim its winner brings back in its own `op=again` (a held claim). It restores the consumption. The winner's
  next new claim is refused like anyone's.

The issuer issues a new ticket if the work is still wanted. Nobody waits for anybody: up to 0.11 each SARA held its
calls for up to 300 s until the SARAs it had seen before were back, and the host granted whatever came, so a SARA
that registered after the move was granted (`ACCEPTANCE.md`, cases 4 and 8 on 0.11j: 6 of 6).

Still open: a caller that says `held` and did not hold the ticket is taken for its winner when the issuer did not
see the win (`ACCEPTANCE.md`, access:restored-winner). Closing it needs proof from before the memory was lost.
SARA's read receipts are sealed with an unkeyed SHA-256 of their own fields, which anyone who has the ticket can
compute.

### The session library's reclaimer (`[NOBODY_IS_ASKED_V1]`, `cpp/include/ebr.hpp`)
Found by running four 4,000-ticket races in a row: each ran slower than the last (slowest claimant 5.8 s, 8.8 s,
11.4 s, 17.2 s) with the RAM host's CPU flat. `ribbit::Ebr` kept a record for every thread that ever took a guard and
walked all of them twice per finished call; the race starts a thread per claim. Now a guard counts itself into the
current epoch and out again; there is no record of a thread and nothing is walked. The same four races: 5.1 s,
5.7 s, 5.3 s, 5.3 s. `cpp/tests/ebr_stress.cpp` (8,000 threads, each new) passes under AddressSanitizer and
ThreadSanitizer. **The RAM host's own reclaimer (`cpp/src/lf_ebr.cpp`) still walks its fixed array of thread slots.**

### Measured (4,000 tickets, 7 claimants, every call in flight at once, x86, 2026-11-25)
| | 0.9 | 0.10 | 0.11 |
|---|---|---|---|
| slowest claimant, LAN link | 9.1 s | 6.4 s | 5.3 s |
| slowest claimant, 100 ms link | 10.5 s | 7.1 s | 5.4 s |
| RAM host CPU, LAN link | 4.6 s | 3.2 s | 2.7 s |
| worst p99 claim, first run | not kept | 808 ms | 73 ms |
| RAM host memory per 4,000 tickets | not kept | about 100 MB | about 27 MB |
Every ticket was won once in every run. Brandon's 31 connector tests pass on both stores. The acceptance study
passes on both links (`ACCEPTANCE.md`, "The study on 0.11").

## When the memory moves (`[A_SARA_REASSERTS_ITS_OWN_V1]`)
The operating rule (`opt/fdf/docs/APP-SETUP-AND-OPERATION.md`): find the current RAM, reassert your own truth, then
proceed. Nothing is filed and nothing is restored.

- **What a SARA owns, and keeps while it runs:** the tickets it issued, and the claims it won. A claim that lost is
  not its truth.
- **The read it holds:** the SARAs' family, `(worldshepherd, sara, *)`, where its own cell is. The read ends when the
  memory is gone (its AppHost moved, or its RAM host ended): that is the event.
- **Then, on that SARA's one attaching thread:**
  1. *Find the current RAM.* `fdf_appram.where`. If nothing listens there yet, hold a read on what `fdf-app` says it
     serves, which also ends when `/etc/hosts` is written.
  2. *Reassert.* Its issues and its won claims, in one call (`op=again`). A won claim says `held`, so it stands
     whichever of it and the issue arrives first. Then write its own cell in the SARAs' family, on the same session.
  3. *Hold the read again, and proceed.* A call that found the memory gone waited for this and is made again in the
     new memory. It does not raise. Nobody else is waited for (0.12).
- **So:** a ticket consumed before is consumed after. A ticket issued before and not known to be won is granted to
  nobody after: a claim on it is refused as "ticket outcome unknown after recovery" until it expires. A ticket whose
  issuer is gone is absent and a claim on it is refused. Claims in flight while the memory moves are answered, and
  no ticket has two winners (`harness/test_the_apphost_moves.py`, checks 4 to 6).
- Only the attaching thread replaces the session, so nothing guards it.
- `RibbitClaimStore("HOST:PORT")` names one RAM host directly, for the simulator and the tests. When nothing answers
  there it says so and its calls raise: nothing else is tried.

## Brandon's Postgres store, unmodified, with no PostgreSQL
`PostgresClaimStore` is handed a connection factory and makes four SQL calls. `ticket_sql.py` is that factory: each
of the four statements, recognized as his module spells it, is done as the cells above (`[THE_SQL_CALLS_ARE_CELLS_V1]`);
any other statement is refused by name. His store, his 31 tests and his reason strings run as written.

## What is gone
Brandon's side: the lock, the transaction, the compare-and-set statement, the connection per call, the table and
its schema, the database server, and the database's file.
This conversion's own 0.4 and 0.5: a region operation each SARA asked and waited on, a queue per ticket, deferred
answers, and a client-side copy between two SQL statements. `AUDIT-NO-HIDDEN-MESSAGING.md` has each one.
0.6's file of every cell, and its restore.
0.1 to 0.7's own RAM manager (`worldshepherd_ram.cpp`), and a call raising when the memory moved under it.

## Not built yet (next, in this order)
1. SARA's events to ECHO as cells ECHO holds a read on (`event_outbox.py`'s PENDING/DELIVERED, the drain and
   `/v1/reconcile` go). On `main`, nothing in the package carries an event from SARA to ECHO: the integration script
   does it with curl.
2. WS-SOE v0.1C: the intent as the coordinator's cell and the effect as the service's cell.
3. Relay idempotency (branch `hardening/relay-idempotency-v1`), the same shape as the ticket claim.
4. Removing expired tickets' cells (refused claims' too) from the memory, and a SARA forgetting the expired ones it owns.
   The acceptance study measured what not having it costs (`ACCEPTANCE.md`, storage).
5. A run on real nodes (the service test runs `fdf-app`, `worldshepherd-ram`, the role hosts and the election on one machine).
6. Proof of a restored winner whose issuer did not see the win (`ACCEPTANCE.md`, open). Knowing who was in a memory
   from something that outlives it is no longer needed: since 0.12 no grant depends on who was there.
