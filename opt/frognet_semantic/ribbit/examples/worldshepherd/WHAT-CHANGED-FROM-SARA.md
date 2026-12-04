# SARA's read-ticket ledger on FrogNet shared memory: what changed, and why

For Brandon Ray Davis, from John Fawcett. First written 24 November 2026; this text describes build 0.23 of
3 December 2026. This document stands on its own: it says what was
converted, describes every difference between SARA's implementation and the one on memory, gives the reason for each,
and ends with how to build it and run the tests. The code is in this directory
(`opt/frognet_semantic/ribbit/examples/worldshepherd`, branch `worldshepherd-ribbit-20261124` of
`FawcettJohnW/FrogNet-Living-Network`).

## What was converted, and what was not

SARA runs on one machine. The one part of it that is written to work across machines is the connector read-ticket
ledger on the branch `worldshepherd/connectors-distributed-claim-contract-v1-20260913`: a SARA issues a read ticket
(single use, 5 to 300 seconds), and the host about to execute it claims it. Exactly one claim may succeed, wherever
the claimants are. That is the part converted here.

Nothing of SARA's was edited. Its contract is kept exactly: the `SharedClaimStore` protocol (`register`, `claim`,
`status`), `SharedReadTicketLedger`, `ReadExecutionBroker`, the ticket format, the reason strings, and the 31 tests
in `tests/test_connector_*.py`, which run unmodified and pass. The ticket's HMAC, the policy envelope and the receipts
are application logic and were not touched.

Not converted yet: SARA's events to ECHO (`event_outbox.py`, `/v1/reconcile`), WS-SOE v0.1C, and relay idempotency
(branch `hardening/relay-idempotency-v1`). `SqliteReadTicketLedger` is a one-host ledger and is left as it is.

## The words used here

- **The memory.** One shared memory for every machine on the network. A program on any machine reads and writes it
  the way threads of one program read and write their shared variables.
- **Cell.** One value in the memory, addressed by three names: service, variable, instance. Exactly one participant
  writes a given cell, ever. Nobody writes a cell in another participant's space.
- **Family.** The cells that share a service and variable. Here: the tickets nobody has been assigned are one family,
  and each claimant's granted tickets are one family.
- **Write order.** The memory numbers every write as it arrives. Within a family those numbers are the one order
  every participant sees.
- **Held read.** A read that says "everything in this family after number N" and stays open until something is
  written. It is how a program learns of a change. Nothing polls and nothing is notified by its writer.
- **RAM manager**, or RAM host. The process that holds the memory. Here it is `worldshepherd-ram`: the platform's RAM
  host with WorldShepherd's tickets in it. A ticket is an object there, and it settles its own winner.
- **SARA**, below, means one running SARA process using the ledger.

## The test that decides each difference

If the SARAs were threads of one program on one machine, sharing its memory, would the program be written this way?
A thread does not send another thread a request and wait for the reply in order to update a shared table. It does not
run a server so the other threads can ask what the table says. It does not acknowledge a memory write. Each difference
below is a place where SARA's stores do one of those things between machines, and what a shared-memory program does
instead.

## The differences

### 1. Where a ticket's state is

**SARA.** One record per ticket, `(ticket_sha256, expires_at, consumed_at)`, held by a store: a dict inside one
process (`ThreadSafeSharedClaimStore`, which its own docstring says is not a distributed backend), or a row in
PostgreSQL (`PostgresClaimStore`). Every SARA sends the store its operations and the store answers.

**In the memory model.** A table that every participant updates has no owner. Something has to stand over it and
arbitrate, and every use of the state becomes a request to that arbiter and a wait for its reply.

**On memory.** A ticket is an object in WorldShepherd's memory, found by its id, and it owns its own state. From its
creation until it is assigned it is a tuple in the family of unassigned tickets,
`(worldshepherd, unassigned, <ticket>)`. When it is assigned it leaves that family and writes its winner's tuple,
`(ticketmanager, <winner>, <ticket>)`. "Consumed" is the ticket having a winner. Nobody but the ticket writes either
tuple. `DESIGN.md`, "A ticket's life", has the table.

### 2. How "exactly once" is decided

**SARA.** Compare-and-set on the one record: a lock around read-check-write in the reference store, and in
PostgreSQL `UPDATE ... SET consumed_at = %s WHERE ... consumed_at IS NULL ... RETURNING`. Every claimant tries to
overwrite the same field, and the store lets one through.

**In the memory model.** Many participants competing to overwrite one field is contention that has to be refereed.
The work can be arranged so there is nothing to referee.

**On memory.** A machine that wants work asks for the next available ticket, and it is given one or told there is
none (`op=next`). The tickets are a first-in-first-out list; each is taken once. Nobody is given a ticket somebody
else has, so nobody fights over a ticket and nobody asks for one that is taken. A claimant with nothing to do holds
a read that tells it when something has been written, and asks again. Claiming a ticket by its name (`claim`, which
your contract and your tests use) is still there: the ticket takes the first valid claim with one compare-and-swap
and refuses every later one. There is no lock and no transaction.

### 3. What a claim costs on the wire

**SARA.** A claim on PostgreSQL opens a connection, sends the `UPDATE`, waits for its result, commits, and closes.
A refused claim then opens a second connection and sends a `SELECT` to find out why.

**In the memory model.** Across a network a claim's time is the number of round trips times the link.

**On memory.** Being given the next ticket is one call. Claiming by name is one call. Many calls are in flight at
once on a claimant's one session, and each machine sets how many it sends at once from how long its own calls take
(difference 11). The side-by-side numbers against PostgreSQL are under "Measured".

### 4. Why a claim was refused

**SARA.** The `UPDATE` only says that no row changed. The reason comes from a second query, made after the first, on
state that may have changed in between. The store has a sixth reason for that case: "ticket claim lost
compare-and-set race".

**In the memory model.** Two questions asked at two moments are answered from two states. The extra reason exists
only because the verdict and its explanation were read separately.

**On memory.** The verdict and the reason come from the ticket in the one answer, in the contract's order: not
registered, digest does not match, expired, already consumed, claimed. The sixth reason cannot occur.

### 5. Locks

**SARA.** `threading.Lock` in the reference store, `BEGIN IMMEDIATE` in the SQLite ledger, the row lock under
PostgreSQL's `UPDATE`.

**In the memory model.** A lock is a queue of callers waiting for one another. It is needed only when two
participants may write the same thing.

**On memory.** No two participants write the same tuple, and a ticket sets its own winner with one compare-and-swap,
so there is nothing to lock: none in `ribbit_claim_store.py`, none in `ticket_sql.py`, none in `worldshepherd_ram.cpp`.
`AUDIT-NO-HIDDEN-MESSAGING.md` is the review that checks this code for locks, queues, request/reply waits and copies
kept on the side.

### 6. Connections

**SARA.** `PostgresClaimStore` calls its connection factory for every operation. Each claim in flight is a connection.

**In the memory model.** A connection per operation is plumbing for request/reply. It also puts a ceiling on how many
claims can be in flight that has nothing to do with the work.

**On memory.** A SARA has one session to the memory for as long as it runs, used by all its threads at once.
Measured, with 8 SARAs over the 100 ms WAN and the number of claims in flight doubled each step: SARA's store on
PostgreSQL carried 96 and broke at 128 ("sorry, too many clients already", PostgreSQL's default of 100 connections).
Both stores on memory finished every step to 32,768 claims in flight on 24 connections, every ticket won exactly once.

### 7. Where the store is, and how a SARA finds it

**SARA.** The caller supplies a connection factory to one database at a configured address.

**In the memory model.** A configured address ties every SARA to one machine. Where the memory lives is the
network's business, and no participant should need the name of any other machine.

**On memory.** WorldShepherd's RAM is a FrogNet app service: the app `worldshepherd`, configured once with
`fdf-app config worldshepherd general`. The network elects the machine that serves it and every node's `/etc/hosts`
names that machine as `worldshepherdHost.frognet`. A SARA is constructed with no address, `RibbitClaimStore()`, and
finds it there. The one WorldShepherd program is its RAM host, `worldshepherd-ram`, which `fdf-app` starts; `make` builds it.

### 8. Failure and restart

**SARA.** The ledger survives because PostgreSQL keeps it on disk. If the database is down, every SARA's claims fail
until it is back. The store's docstring says distributed replay protection is not claimed until it has been validated
with multiple workers and reconnect and failure tests.

**In the memory model.** A file that is restored is one authority's copy of everyone's truth, and after a failure
everyone waits for that authority. In a shared memory each participant is the authority for its own truth and
nothing is restored.

**On memory.** The RAM host keeps no file. Each participant keeps what it owns for as long as it runs: a claimant
the tickets it holds, a creator who it saw granted each ticket it created. Each holds one read, on the family of
participants present. When the memory goes away (the serving machine stops, or its RAM host dies) that read ends and
the network elects another machine, whose memory is empty. Then each participant does three things, in this order:

1. It finds the RAM where it is served now.
2. It says its own again: a claimant the tickets it holds, a lot at a time, a creator who it saw granted.
3. It holds its read again, and its calls proceed. A call that was in flight when the memory went away is made
   again in the new memory. It does not raise. Nobody waits for anybody else.

Only a ticket somebody holds is brought forward; a ticket nobody was assigned is not. A ticket consumed before the
failure is still consumed after it. A ticket brought into a new memory is granted to nobody new (your rule of
26 November 2026): the new memory cannot see whether it was won in the old one, so it is a kind of ticket that has no
way to take a new claim. A claim on it is refused as "ticket outcome unknown after recovery" until it expires, and
"ticket expired" after. The creator creates a new ticket if the work is still wanted. Your eight cases and a ninth,
with their results, are in `ACCEPTANCE.md`.

Tested (`harness/test_the_apphost_moves.py`): the serving machine stopped with claims in flight, then the new
machine's RAM host killed with more in flight. Every claim was answered, none raised, and no ticket was won twice.

### 9. Observing the ledger

**SARA.** `status()` asks the store. The browser page `/ui` is a fixed page naming endpoints an operator can call.

**In the memory model.** A status call is a request for something the caller could simply read.

**On memory.** `status` asks the ticket how it stands. `sara_ui.py` replaces `/ui` with a page that holds a read on
the memory: where the RAM is served, the participants in it, the tickets nobody has been assigned and the tickets
each claimant holds. It changes when something is written and asks nothing on a timer. It writes nothing and shows
no digest or token. The Role also has an Admin app (`DESIGN.md`, "The Admin app") whose Metrics tab shows the RAM
host's counters and what each participant is doing.

### 10. SARA's PostgreSQL store, kept as written

`PostgresClaimStore` makes four SQL statements through a connection factory. `ticket_sql.py` is a connection factory
that recognizes those four statements, exactly as `connector_ticket_postgres.py` spells them, and carries each out on
the same tickets. So SARA's own store class runs unmodified, with no PostgreSQL:

    store = PostgresClaimStore(ticket_sql.connection_factory())

All 31 tests pass with it. It makes the two-step sequence of differences 3 and 4; it is there to show that the
contract, down to the SQL, is kept.

### 11. How fast a machine sends

**SARA.** A caller sends as fast as it can, and the database's connection limit is the ceiling.

**In the memory model.** Machines are not equal and neither are the links between them. A rate that suits one link
fails on another, and a rate set by configuration has to be set for every link.

**On memory.** Each machine throttles its own side from the measured performance of the other side. It sends its
calls in lots, times each lot, sends more at once when the answers come quickly and fewer when they slow down, and
comes back up when the other side recovers. A call that gets no answer on a session that is still up is slow, not
failed, and is made again after a pause. Nothing is configured for a link. On a machine with poor wifi this changed
the number of calls in flight 26 times in one run with no call lost (`RESULTS.md`).

### 12. Which machines take part

**SARA.** Whichever workers can reach the database.

**On memory.** Each machine says it is up by writing its capability tuple to the network's own memory again once a
minute. A machine that has stopped writing is not a candidate. A machine whose connection is open and whose program
is not answering is named and not waited for.

## What stayed exactly the same

The `SharedClaimStore` protocol and everything above it; the reason strings; a duplicate `ticket_id` raising
`ValueError("duplicate ticket_id")`; the store holding only the ticket id, digest, expiry and consumption time (no
connector context, result, policy envelope or credential enters the memory); and expiry being judged against the
`now` the claimant supplies, so the clock-skew bound between SARAs is the same question it was.

## Measured

**On real machines, 3 December 2026, build 0.22.** Six claimants in Seattle and New York (about 100 ms apart, two on
wifi), one creator, 2,000,000 tickets: every ticket won exactly once, none twice, none lost. 4,945 tickets registered
and 5,400 claims made a second; median time to claim 526 ms. The same day 800,000 tickets passed in about two
minutes. `RESULTS.md` has the tables. SARA's own store on PostgreSQL has not been run at this scale on these
machines.

**Against PostgreSQL, 24 November 2026, the first version of this conversion, in FrogNet's network simulator**
(`simulation/worldshepherd_slow_tier.py`: every SARA its own process on its own shaped link, 8 SARAs racing for the
same tickets, on one 2-core machine). Every run: each ticket won exactly once.

| 8 SARAs, 1 claim at a time each | claim, median | claims per second |
|---|---|---|
| WAN 100 ms: `RibbitClaimStore` on memory | 107 ms | 74 |
| WAN 100 ms: SARA's `PostgresClaimStore` on memory | 213 ms | 38 |
| WAN 100 ms: SARA's `PostgresClaimStore` on PostgreSQL 16 | 1,819 ms | 4.5 |
| LAN 0.5 ms: `RibbitClaimStore` on memory | 3.3 ms | 2,069 |
| LAN 0.5 ms: SARA's `PostgresClaimStore` on memory | 5.5 ms | 1,254 |

| claims in flight, WAN 100 ms | on PostgreSQL | on memory |
|---|---|---|
| 96 | completes | completes |
| 128 | breaks: too many clients | completes |
| 32,768 | | completes, 24 connections; about 5,300 claims per second |

| code lines (comments and blanks out) | |
|---|---|
| SARA: `connector_ticket_shared.py` 125, `connector_ticket_postgres.py` 128, `connector_ticket_sqlite.py` 143 | 396, plus a PostgreSQL server |
| memory: `ribbit_claim_store.py` 555, `worldshepherd_ram.cpp` 404 | 959, with no database. This now includes what the original does not have: finding the memory, carrying on when it moves, pacing, and the Role's RAM host |
| to run SARA's Postgres store as written: `ticket_sql.py` | 53 more |

## Build

Linux, g++ with C++20, `liblz4-dev`, `libssl-dev`, Python 3.10 or later with `pytest` and `fastapi`.

    git clone https://github.com/FawcettJohnW/FrogNet-Living-Network.git
    cd FrogNet-Living-Network && git checkout worldshepherd-ribbit-20261124
    (cd opt/frognet_semantic/ribbit/examples/worldshepherd && make)      # worldshepherd-ram and the session library Python loads

    git clone https://github.com/Bdavis1390/Sara_pro.git
    (cd Sara_pro && git checkout worldshepherd/connectors-distributed-claim-contract-v1-20260913)   # tested at 52b3764

## Run the tests

From `opt/frognet_semantic/ribbit/examples/worldshepherd`, with `SARA=` the path of the Sara_pro checkout.

**1. SARA's own tests on memory, and the race between processes.** No FrogNet node needed; about 10 seconds.

    python3 harness/run_his_tests.py --sara $SARA

It starts one RAM manager on a free local port and prints:

    PASS  1 his connector tests, WS_STORE=memory: ... 31 passed
    PASS  2 his connector tests, WS_STORE=sql: ... 31 passed
    PASS  3 one session, many threads: 2 passed
    PASS  4 the race, memory: 8 processes, 400 tickets: won once 400, twice 0, never 0; ...
    PASS  4 the race, sql: 8 processes, 400 tickets: won once 400, twice 0, never 0; ...
    RESULT PASS

Lines 1 and 2 are the unmodified files `tests/test_connector_*.py`. A pytest plugin (`harness/on_the_memory.py`) makes
the name `ThreadSafeSharedClaimStore` construct the store on memory instead: `RibbitClaimStore` in line 1, SARA's own
`PostgresClaimStore` on `ticket_sql.py` in line 2.

**2. The RAM as a service, and failover.** Needs root, MariaDB, and php with mysqli and curl;
`bash opt/frognet_semantic/simulation/setup.sh --yes` installs and builds what is missing. About 20 seconds.

    python3 harness/test_the_apphost_moves.py --sara $SARA

Six lines and `RESULT PASS`. Lines 5 and 6 are the claims in flight during each failure and must read
`0 raised` and `two 0`.

**3. Across a network, in the simulator.** From `opt/frognet_semantic`; about a minute.

    python3 simulation/worldshepherd_slow_tier.py --sara $SARA --deploy lan wan

Add `WS_PG_DSN="host=... dbname=... user=... password=..."` to the environment (and `pip install psycopg2-binary`)
to run SARA's store on your PostgreSQL beside the two on memory. Add `--ramp` to raise the claims in flight until a
store breaks.

**4. The browser page.**

    WS_RAM=HOST:PORT python3 -m uvicorn --factory sara_ui:standalone

and open `http://127.0.0.1:8000/ui`. `HOST:PORT` is a running `worldshepherd-ram`; test 1 prints nothing you can reuse, so
start one with
`bin/worldshepherd-ram --listen 127.0.0.1:45000 --api /FawcettInnovations.RINA.ram_interface.php`.
Inside SARA, mount it in place of `/ui` with `app.include_router(sara_ui.router(store))`.

## Using it in SARA

    from ribbit_claim_store import RibbitClaimStore
    ledger = SharedReadTicketLedger(RibbitClaimStore())

On FrogNet nodes the app is configured once on one node (`fdf-app config worldshepherd general --admin USER:PASSWORD`)
and installed on the others (`fdf-app install worldshepherd --admin USER:PASSWORD`). `README.md` has the rest.
