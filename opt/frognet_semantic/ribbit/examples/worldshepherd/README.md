# WorldShepherd SARA on the memory

Brandon Ray Davis's SARA (`github.com/Bdavis1390/Sara_pro`) has one part meant to work across machines: the connector
read-ticket ledger, where a ticket issued by one SARA must be claimed exactly once by one host. This directory is
that ledger on FrogNet's shared memory, as a FrogNet Role: the Role `worldshepherd`, its one RAM `general`, served on
the machine the network elects by the Role's own RAM host, `worldshepherd-ram`.

A ticket is an object in that memory. From its creation until it is assigned it is a tuple in the family of
unassigned tickets. A machine that wants work asks for the next available ticket and is given one or told there is
none. Nobody asks for a ticket that is taken. Each machine sets how fast it sends from how long its own calls take.

Builds 0.32 to 0.38 (11 and 12 December 2026) add the Role's second object, the job: a value produced outside the memory, at a
provider. Its identity is the JSON data its job tuple points to. A worker asks the job for its value. A provider's adapter writes what it has seen at the provider, and the
job takes its value from that. `JOB-INTERFACE.md` is the contract. Since 0.46 (26 December 2026) a job has one owner, the
adapter that claimed it, and takes its value from its owner alone; a QCRYPTO decision follows its template or is refused.

Since build 0.31 (6 December 2026) the RAM manager takes plain connections on its own machine, and between machines its
traffic crosses on the nodes' one framed connection, sealed under WorldShepherd's own cipher and key (DESIGN.md, "How a
program reaches WorldShepherd's RAM manager"). The largest run, on 0.27: 2,000,000 tickets, seven claimant
machines in Seattle and New York, each won exactly once. On 0.43, 1,000,000 with the RAM moved five times and the
channel changed as it ran: none claimed twice (`RESULTS.md`).

| read | for |
|---|---|
| `DESIGN.md` | the design as the code is now, with diagrams |
| `ARCHITECTURAL-HISTORY.md` | why it is built this way: each thing that was done, right or wrong, and the rule that came of it. Written for a reader with no prior knowledge |
| `WHAT-CHANGED-FROM-SARA.md` | each difference from SARA's own stores, and why |
| `RESULTS.md` | what was measured, on real machines and in the simulator |
| `JOB-INTERFACE.md` | the job: its identity, id and tag, its tuples, its one operation, what a held read of it returns, what a provider's adapter does. Stands alone |
| `ACCEPTANCE.md` | the acceptance study: what was injected, what was measured, what is open |
| `node/NODE.md` | installing and running it on FrogNet nodes |
| `AUDIT-NO-HIDDEN-MESSAGING.md` | the review of this code for messaging, locks and copies hidden under the memory |

| file | |
|---|---|
| `role.json` | the Role's definition: its RAM, its RAM host, the tuple families it sets and their default policy, its installer |
| `worldshepherd_ram.cpp` | `worldshepherd-ram`, the Role's RAM host: the tickets, each an object; the operations `issue`, `next`, `claim`, `again`, `status` |
| `ribbit_claim_store.py` | `RibbitClaimStore`, a `SharedClaimStore`: what a creator and a claimant use. One session, many calls in flight, its own pacing, and what it does when the memory moves |
| `ribbit_job.py` | the job, for a holder (`Job`, on a `Ram`) and for a provider's adapter (`Adapter`); `canonical`, `job_id` and `job_tag` |
| `ticket_sql.py` | Brandon's `PostgresClaimStore`, unmodified, with no PostgreSQL: its four SQL calls done on the same tickets |
| `sara_ui.py` | SARA's browser page `/ui` for the memory: the tickets as they stand, as a held read |
| `admin/role.js` | WorldShepherd's panels in the Admin app (Participants, Tickets); the app itself is `opt/fdf/src/role-admin` |
| `harness/run_his_tests.py` | one command: Brandon's own tests, unmodified, on the memory with both stores |
| `harness/job_run.py` | the job run across machines: holders on many machines ask the same jobs for their values, an adapter stands for a provider, a controller starts a run and gives the verdict, all through the memory |
| `harness/reproduction_trial.py` | Brandon Davis's reproduction package (WS-RVP-001) run on several machines from one request in the memory: a clean trial, one with an altered copy, one while the RAM moves. The facts and who owns each are at the top of the file; `harness/test_a_reproduction_trial.py` runs it on the elected, moving RAM |
| `harness/race.py` | the load test: one controller registers tickets, claimants on many machines take them, coordinated through the memory |
| `harness/test_the_apphost_moves.py` | the service: configured, elected, served; the serving machine stops and then its RAM host is killed, with claims in flight |
| `harness/scenario_from_logs.py`, `harness/replay_scenario.py` | the `[WS-RECORD]` lines of every machine's log into what happened, in order, and into a scenario; the scenario run again on one machine |
| `harness/test_the_ram_moves_during_a_run.py` | held tickets said again a lot at a time through a memory that answers late; a claimant the go does not name sits out |
| `harness/test_copies_kept_by_two_threads.py` | four threads keeping and letting go of ticket copies past their expiry |
| `harness/test_a_job_is_its_value.py` | the job: 11 checks on one RAM host, and two more with Brandon's offline provider workbench (`--workbench DIR`) |
| `harness/test_*.py` | one rule each: a session ended, a candidate is a machine that is up, many threads on one session, and others |
| `harness/acceptance_sara.py`, `../../../simulation/worldshepherd_acceptance.py` | the acceptance study |
| `../../../simulation/worldshepherd_slow_tier.py` | the simulator tier: the race with every SARA on its own shaped link, against the Postgres store |
| `Makefile` | `make`: the RAM host and the session library. `make node`: both static for the nodes, aarch64 then x86_64. `make tarballs`: one tarball a machine type. Incremental |
| `node/` | for the nodes: `NODE.md`, `worldshepherd` (the one command), the install step |

**One ticket, start to finish:** `python3 harness/one_ticket.py` runs one ticket through assignment, a split into two new
memories, the two sides together again, and its owner being done with it. Each line is what the RAM host answered.

## Build

Needs Linux, g++ with C++20, `liblz4-dev`, `libssl-dev`, Python 3.10 or later with `pytest` and `fastapi`.

    git clone https://github.com/FawcettJohnW/FrogNet-Living-Network.git
    cd FrogNet-Living-Network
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

## Test 5: the job (no node needed, about 15 s)

    python3 harness/test_a_job_is_its_value.py [--workbench DIR] [--say]

It starts its own `worldshepherd-ram` and prints one line a check and `ALL PASS`. `DIR` is Brandon's offline provider
workbench, unpacked and unmodified; with it, checks 12 and 13 run his mock provider behind an adapter and give the
provider's ledger to his checker. `--say` prints one job's identity, id and tag and the held read of it before and
after its value is there.

### A QCRYPTO decision held as a job (0.46, about 15 s)

    python3 harness/test_a_qcrypto_decision_is_an_object.py --sara DIR

`DIR` is `deployments/sara_verified_local_v1` of Sara_pro at `b65302d2e849dcad67b553378d3fce11b404f3c5`, whose own rule for a decision
it uses. It needs `pydantic`. It prints 11 checks and `ALL PASS`.

### A signature held as a job's value (29 Dec 2026, about 5 s)

    python3 harness/test_a_signature_is_a_jobs_value.py --signer DIR

`DIR` is `deployments/qcrypto_external_signer` of Sara_pro at `2fa82d7c4279c26c14d7c58a2b0b0c02450eb167`. It needs a
`cryptography` that has ML-DSA. It uses synthetic requests and throwaway keys. It first prints what his own service does with
a request asked again while it is being signed, then 12 checks of `qcrypto_signer.py` and `ALL PASS`.

## Test 6: a job run across machines (0.37) `[A_JOB_RUN_ACROSS_MACHINES_V1]`

`harness/job_run.py` is to jobs what `harness/race.py` is to tickets. A holder asks jobs for their values, an adapter
stands for a provider that keys on the tag, and a controller starts a run. They find each other through the memory:
each holder and adapter writes `(ws.jobrun, can, <who>)`, the controller writes `(ws.jobrun, go, <controller>)` naming
the run, the number of jobs and the holders, each holder writes `(ws.jobrun, result.<run>, <who>)`, and each adapter
keeps its provider's ledger in `(ws.jobrun, ledger, <who>)`. Every read is held. In a run every holder asks every job,
so each job is asked once by each holder, which is a replacement worker asking the same job.

The verdict is PASS when every holder has a value for every job, every holder read the same values, the memory holds
one value for each job, and no provider ran a tag twice. Each job is run by the adapter that owns it, so the runs all the
providers accepted add up to the number of jobs. A memory replaced during the run fails the calls in flight (`RamNotAvailable`, 0.40); each
program says so, holds a read on where the RAM is served, and goes on: each holder
asks the jobs it has no value for again, and the adapter's provider answers a tag it has already run with that run.

Where it is run: on one machine with an address (`job_run.py holder HOST:PORT` and so on); with no address in
`harness/test_the_apphost_moves.py` steps 9 and 10 (the RAM found where `fdf-app` serves it, and the RAM host killed
while 3,000 jobs are being asked); over the wire in `simulation/role_port_tier.py` step 4b2; on nodes with
`worldshepherd job-holder`, `worldshepherd job-adapter` and `worldshepherd jobs --jobs N` (node/NODE.md).

## The browser page

    WS_RAM=HOST:PORT python3 -m uvicorn --factory sara_ui:standalone          # then open http://127.0.0.1:8000/ui

or, in SARA, in place of its `/ui`: `app.include_router(sara_ui.router(store))`. The page is one read held on the
memory: it shows where the RAM is served, the SARAs in it and every ticket as it stands, and it changes when a cell
is written. On a node leave `WS_RAM` unset.

## On FrogNet nodes

`node/NODE.md` is the procedure, with one tarball a machine type (`make tarballs` builds them, aarch64 first:
static `worldshepherd-ram`, the session library, this directory, and SARA's package from `SARA=DIR`).
A node needs no compiler. The commands below are what the tarball's `node/worldshepherd` runs.

On one node, once (the port is chosen and kept in the app's configuration tuple):

    fdf-app config worldshepherd general --host general=worldshepherd-ram --admin USER:PASSWORD

On every other node that may serve the RAM:

    fdf-app install worldshepherd --admin USER:PASSWORD

`bin/worldshepherd-ram` must be in `/opt/fdf/bin` on every node that may serve the RAM; a node elected without it
serves nothing and says so in its `fdf-app` log (it is not served by `fdf-ram` instead).
The app's own service on each node, `fdf-app@worldshepherd.service`, serves it when that node is elected; no other
app's service is involved ([EACH_APP_ITS_OWN_SERVICE_V1]). A SARA on any node:

    store = RibbitClaimStore()                                              # the memory model
    store = PostgresClaimStore(ticket_sql.connection_factory())             # SARA's own store, unmodified, on it

No address is configured anywhere: `fdf-app where worldshepherd general` prints where it is served now.

## The race across real machines

The largest run so far: 2,000,000 tickets, six machines in Seattle and New York, each ticket won exactly once
(3 December 2026). The numbers are at the top of `RESULTS.md`. On nodes, `node/NODE.md` has the one command for
each side; what follows is the same thing by hand.

On every machine that takes part (add `--name Seattle7` to see the node in each line), with `RAM=` what
`fdf-app where worldshepherd general` prints:

    WORLDSHEPHERD_LIB=$PWD/lib PYTHONPATH=$PWD/harness:$PWD:$PWD/lib:$SARA python3 harness/race.py claimant $RAM

Then on one machine:

    WORLDSHEPHERD_LIB=$PWD/lib PYTHONPATH=$PWD/harness:$PWD:$PWD/lib:$SARA python3 harness/race.py controller $RAM --claimants N --tickets 400 --store memory

`--work-ms N` on the controller gives taking in one ticket a cost of N ms at each claimant; `--lot N` is how many
next tickets a claimant asks for at once (default 1 with `--work-ms`, else 1000).

`--store sql` runs it on his `PostgresClaimStore` on the memory; `--store postgres` on a PostgreSQL (every participant
then needs `WS_PG_DSN`). `controller $RAM --end` tells the claimants to stop. The controller prints one JSON line with
`verdict` PASS or FAIL.
