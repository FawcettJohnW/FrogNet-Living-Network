# WorldShepherd SARA on the memory

Brandon Ray Davis's SARA (`github.com/Bdavis1390/Sara_pro`) has one part meant to work across machines: the
connector read-ticket ledger, where a ticket issued by one SARA must be claimed exactly once by one host. This
directory is that ledger on FrogNet's shared memory. WorldShepherd's RAM is a FrogNet app service: the app
`worldshepherd`, its one RAM `general`, served on the machine the network elects by the app's own RAM host,
`worldshepherd-ram`. That is the platform's RAM host with WorldShepherd's tickets in it (since 0.11): a ticket is one
record there, issued and won by one compare-and-swap each, and a SARA issues or claims in one call (`DESIGN.md`, "A
ticket is one record"). 0.9, where a ticket was cells that every reader derived, is what `WHAT-CHANGED-FROM-SARA.md`
sections 1 and 2 and the older sections of `RESULTS.md` and `ACCEPTANCE.md` describe; each says so where it does.

**Since 0.21 (2 December 2026) the ticket model is the one in `DESIGN.md`, "A ticket's life":** a ticket is a tuple in
`(worldshepherd, unassigned)` from its creation until it is assigned, then `(ticketmanager, <winner>, <ticket>)`. A
claimant asks the RAM manager for the next available ticket (`op=next`) and is given one or told there is none; with
none to be had it holds a read on the service, which is its trigger. Nobody asks for a ticket that is taken. What
creating a ticket does when no claimant is waiting is the unassigned family's policy (No action, Hold, Drop, Error),
chosen in the Admin app's **Tuple Config** tab. After a failover only tickets somebody holds are brought forward, by
their holders, and a ticket's creator says who it saw granted in its own tuple.

Why it is built this way, incident by incident: `ARCHITECTURAL-HISTORY.md`.

Read `WHAT-CHANGED-FROM-SARA.md` first (each difference from SARA's stores and why), then `DESIGN.md`, then
`ACCEPTANCE.md` (the acceptance study of 2026-11-25: what was injected, what was measured, what it found), then `RESULTS.md`.

| file | |
|---|---|
| `ribbit_claim_store.py` | `RibbitClaimStore`, a `SharedClaimStore`: register and claim are one call each to the ticket and status is two reads of one cell each; it holds one read on the wins of the tickets it issued and says who won them when it makes them again in a new memory. When the memory moves it finds it, brings its own issues and won claims back in one call, learns which SARAs are there, and proceeds |
| `worldshepherd_ram.cpp` | `worldshepherd-ram`, the app's RAM host: the tickets, each one record; the operations `issue`, `claim` and `again`; a name belongs to the session that first used it |
| `ticket_sql.py` | Brandon's `PostgresClaimStore`, unmodified, with no PostgreSQL: its four SQL calls done on the same tickets |
| `sara_ui.py` | SARA's browser page `/ui` for the memory: the tickets as they stand, as one held read |
| `harness/run_his_tests.py` | one command: Brandon's own tests, unmodified, on the memory with both stores, then the race between processes |
| `harness/test_the_apphost_moves.py` | the service: configured, elected, served; the serving machine stops and then its `worldshepherd-ram` is killed, with claims in flight |
| `harness/on_the_memory.py` | the pytest plugin `run_his_tests.py` uses (`WS_STORE=sql` for his Postgres store on the memory) |
| `harness/test_one_session_many_threads.py` | 16 threads of one process on one session, 300 tickets |
| `harness/test_two_answer_shapes_at_once.py` | a new session's first claims in flight together and answered in two shapes (the platform fault 0.12 found): `WS_RAM=host:port python3 -m pytest -q harness/test_two_answer_shapes_at_once.py` |
| `harness/session_check.cpp` | the session library (`libkartram.so`) driven from C++, so it is checked on a machine type with no Python here: `make session-check` runs it for aarch64 under emulation, then x86_64 |
| `harness/race.py` | many SARAs on many machines claiming the same tickets at once, coordinated through the memory |
| `../../../simulation/worldshepherd_acceptance.py`, `harness/acceptance_sara.py` | the acceptance study: the memory replaced, links split, two memories, the access controls, storage; every SARA its own process on its own link (`ACCEPTANCE.md`) |
| `../../../simulation/worldshepherd_slow_tier.py` | the simulator tier: the race with every SARA on its own shaped link, against the Postgres store |
| `Makefile` | `make`: `bin/worldshepherd-ram`, `lib/libkartram.so` (the session library) and `lib/ribbit.py`. `make node`: both static for the nodes, aarch64 then x86_64. `make tarballs`: one tarball a machine type. Incremental |
| `node/` | for the nodes: `NODE.md` (install and run), `worldshepherd` (the one command), `package.sh`, `glibc_shim.cpp` (the library loads on glibc 2.35 and later) |
| `WHAT-CHANGED-FROM-SARA.md`, `DESIGN.md`, `AUDIT-NO-HIDDEN-MESSAGING.md`, `study-ticket-claims.md`, `WORLDSHEPHERD-SUITE-MAP.md`, `QUESTION-3.md`, `RESULTS.md`, `VERSION` | the conversion's records |

## Build

Needs Linux, g++ with C++20, `liblz4-dev`, `libssl-dev`, Python 3.10 or later with `pytest` and `fastapi`.

    git clone https://github.com/FawcettJohnW/FrogNet-Living-Network.git
    cd FrogNet-Living-Network && git checkout worldshepherd-ribbit-20261124
    (cd opt/frognet_semantic/ribbit/examples/worldshepherd && make)      # worldshepherd-ram and the session library

    git clone https://github.com/Bdavis1390/Sara_pro.git
    (cd Sara_pro && git checkout worldshepherd/connectors-distributed-claim-contract-v1-20260913)   # tested at 52b3764

Both builds are incremental: after a change, the same command compiles only what changed. Everything below is run
from `opt/frognet_semantic/ribbit/examples/worldshepherd`, with `SARA=` the Sara_pro directory.

## Test 1: SARA's own tests on the memory, and the race (no node needed, about 10 s)

    python3 harness/run_his_tests.py --sara $SARA

It starts one `worldshepherd-ram` on a free local port and prints one line per check and `RESULT PASS`:

    PASS  1 his connector tests, WS_STORE=memory: ... 31 passed
    PASS  2 his connector tests, WS_STORE=sql: ... 31 passed
    PASS  3 one session, many threads: 2 passed
    PASS  4 the race, memory: 8 processes, 400 tickets: won once 400, twice 0, never 0; ...
    PASS  4 the race, sql: 8 processes, 400 tickets: won once 400, twice 0, never 0; ...

Lines 1 and 2 are the files `tests/test_connector_*.py` of his branch, not changed. In line 1 the name
`ThreadSafeSharedClaimStore` makes a `RibbitClaimStore`; in line 2 it makes his own `PostgresClaimStore`, constructed
with `ticket_sql.connection_factory(...)` in place of a PostgreSQL connection factory.

## Test 2: the RAM as a service, and what SARAs do when it moves (root, about 20 s)

Needs also MariaDB (running), `php` with mysqli and curl, and the static binaries (`bash opt/frognet_semantic/simulation/setup.sh --yes`
installs and builds all of it). As root:

    python3 harness/test_the_apphost_moves.py --sara $SARA

It configures the app with `fdf-app config worldshepherd general --host general=worldshepherd-ram`, installs and serves it on three machines, and
runs three SARAs that find the RAM with no address given. Then the serving machine stops (the RAM is elected onto
another machine, whose memory is empty), and then that machine's `worldshepherd-ram` is killed, each with 80 claims in flight.
Six lines and `RESULT PASS`; line 5 and line 6 must say `80 answered, 0 raised` and `two 0`. A ticket with no winner
is one whose claims met the new memory before anybody had won it: it is granted to nobody (line 4 says the same of
T2), and the line names how its claims were refused.

## Test 3: the acceptance study, in the simulator (4 minutes a link; 6 more with the long case)

From `opt/frognet_semantic`:

    python3 simulation/worldshepherd_acceptance.py --sara $SARA --link lan --skip-long

Brandon's eight cases for a ticket whose earlier outcome is unknown, and a ninth (the memory lost again), alone (about
3 minutes a link). Every decision is one line of `worldshepherd-boundary-trace.jsonl` in `--out`:

    python3 simulation/worldshepherd_acceptance.py --sara $SARA --link lan --skip-long --only boundary --out DIR

(SARA's Python packages, fastapi and pytest, must be importable: the study keeps the caller's `PYTHONPATH`.)

`ACCEPTANCE.md` says what each line is and has the measured tables.

## Test 4: the race across a network, in the simulator (about 1 minute; 4 minutes with all deployments)

From `opt/frognet_semantic`:

    python3 simulation/worldshepherd_slow_tier.py --sara $SARA --deploy lan wan

Every SARA is a process on its own shaped link (LAN 0.5 ms; WAN 50 ms each way). It runs `RibbitClaimStore` and his
`PostgresClaimStore` on the memory. With `WS_PG_DSN="host=... dbname=... user=... password=..."` in the environment
it also runs his store on that PostgreSQL as the control (`pip install psycopg2-binary`). `--ramp` raises the number
of claims in flight until a store breaks or the limit is reached.

## The browser page

    WS_RAM=HOST:PORT python3 -m uvicorn --factory sara_ui:standalone          # then open http://127.0.0.1:8000/ui

or, in SARA, in place of its `/ui`: `app.include_router(sara_ui.router(store))`. The page is one read held on the
memory: it shows where the RAM is served, the SARAs in it and every ticket as it stands, and it changes when a cell
is written. On a node leave `WS_RAM` unset.

## On FrogNet nodes

`node/NODE.md` is the procedure, with one tarball a machine type (`make tarballs` builds them, aarch64 first:
static `worldshepherd-ram`, the session library, fdf-app r56, this directory, and SARA's package from `SARA=DIR`).
A node needs no compiler. The commands below are what the tarball's `node/worldshepherd` runs.

On one node, once (the port is chosen and kept in the app's configuration tuple):

    fdf-app config worldshepherd general --host general=worldshepherd-ram --admin USER:PASSWORD

On every other node that may serve the RAM:

    fdf-app install worldshepherd --admin USER:PASSWORD

`bin/worldshepherd-ram` must be in `/opt/fdf/bin` on every node that may serve the RAM; a node elected without it
serves nothing and says so in its `fdf-app` log (it is not served by `fdf-ram` instead).
The app's own service on each node, `fdf-app@worldshepherd.service`, serves it when that node is elected; no other
app's service is involved ([EACH_APP_ITS_OWN_SERVICE_V1], fdf-app r56). A SARA on any node:

    store = RibbitClaimStore()                                              # the memory model
    store = PostgresClaimStore(ticket_sql.connection_factory())             # SARA's own store, unmodified, on it

No address is configured anywhere: `fdf-app where worldshepherd general` prints where it is served now.

## The race across real machines

The largest run so far: 2,000,000 tickets, six machines in Seattle and New York, each ticket won exactly once
(3 December 2026, 0.22). The numbers are at the top of `RESULTS.md`.

On every machine that takes part (add `--name Seattle7` to see the node in each line), with `RAM=` what
`fdf-app where worldshepherd general` prints:

    KARTRAM_LIB=$PWD/lib PYTHONPATH=$PWD/harness:$PWD:$PWD/lib:$SARA python3 harness/race.py claimant $RAM

Then on one machine:

    KARTRAM_LIB=$PWD/lib PYTHONPATH=$PWD/harness:$PWD:$PWD/lib:$SARA python3 harness/race.py controller $RAM --claimants N --tickets 400 --store memory

`--work-ms N` on the controller gives taking in one ticket a cost of N ms at each claimant; `--lot N` is how many
next tickets a claimant asks for at once (default 1 with `--work-ms`, else 1000).

`--store sql` runs it on his `PostgresClaimStore` on the memory; `--store postgres` on a PostgreSQL (every participant
then needs `WS_PG_DSN`). `controller $RAM --end` tells the claimants to stop. The controller prints one JSON line with
`verdict` PASS or FAIL.
