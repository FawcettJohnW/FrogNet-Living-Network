# Results -- worldshepherd-ribbit (newest first)

## 0.43 and 0.44 on real nodes, the RAM moved and the channel changed during the run (12 December 2026)

What was run: `node/worldshepherd race` on John Fawcett's FrogNet nodes, five claimant machines in Seattle and New
York. While tickets were being created and claimed, the Role's RAM was moved by hand among up to four machines, and the
Role's protocol, cipher and key were changed.

| build | tickets | RAM moves | channel changes seen | claimed once | claimed twice | owned by nobody | claims a second | run time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.43 | 1,000,000 | 5 | 5 | 996,518 | 0 | 3,482 | 6,060 | 337 s |
| 0.44 | 10,000 | 0 | 0 | 10,000 | 0 | 0 | 8,020 | 1.6 s |
| 0.44 | 100,000 | 1 | 0 | 99,131 | 0 | 869 | 5,658 | 36 s |
| 0.44 | 1,000,000 | 4 | 1 | 997,583 | 0 | 2,417 | 5,877 | 333 s |
| 0.44 | 500,000 | 4 | 4 | 498,241 | 0 | 1,759 | 4,202 | 247 s |

In the 0.43 run the protocol went from tcp to openqasm, the cipher alternated between AES-256-GCM and
ChaCha20-Poly1305, and the key step went from 43 to 48. In the second 1,000,000-ticket run the test stopped following
the channel after the first move, so later changes in it were not counted; that was the test's reporting and is fixed.
One further 1,000,000-ticket run on 0.43 did not finish: a claimant stopped after the second move
(`ARCHITECTURAL-HISTORY.md`, the count over a dict other threads write). 0.44 fixes it.

"Owned by nobody" is every ticket that no claimant had been given when a memory was replaced. Since 0.45 the ticket
manager, which owns a ticket until it is assigned, asserts those in the new memory
(`harness/test_the_unassigned_tickets_are_asserted.py`).

## 0.27 on real nodes: 1,000,000 and 2,000,000 tickets, seven claimant machines (4 December 2026)

What was run: `node/worldshepherd race --claimants 7 --tickets 1000000`, then `--tickets 2000000`, on John Fawcett's
FrogNet nodes. The RAM was served on BAMacBook (10.188.188.1:38035). The claimants were BAMacBook, BABox, Seattle3B,
Seattle5, Seattle7, New-York-1 and New-York-2. These runs were on plain sessions (0.27); 0.28 seals them.

| | 1,000,000 tickets (run 325e89a6) | 2,000,000 tickets (run cd9ad37c) |
|---|---|---|
| registered in | 231.7 s (4,317 a second) | 474.9 s (4,211 a second) |
| claims made | 2,614,541 (11,271 a second) | 4,545,264 (9,572 a second) |
| won once / twice / never | 1,000,000 / 0 / 0 | 2,000,000 / 0 / 0 |
| the store says consumed | 1,000,000 | 2,000,000 |
| median claim | 201.5 ms | 223.2 ms |
| the controller read its own tickets in | 2.7 s | 6.1 s |
| verdict | PASS | PASS |

Won, of the 2,000,000: BAMacBook 822,176; BABox 474,170; Seattle7 166,939; Seattle3B 163,712; Seattle5 157,845;
New-York-1 127,767; New-York-2 87,391. No claimant's window shrank; the slowest lot on any claimant took 1.97 s
(Seattle7). The controller's window halved once, at 1,400,000 registered, when 1,000 calls took 2.1 s.

## 0.22 under load on real nodes: 2,000,000 tickets, six machines, two cities (3 December 2026)

What was run: `node/worldshepherd race --tickets 2000000` on John Fawcett's FrogNet nodes. One controller registers
the tickets; six claimants (Seattle5, Seattle7, Seattle3B in Seattle; New-York-1, New-York-2, BABox in New York, about
100 ms away) each ask the Role's RAM host for the next available ticket while the tickets are being registered. The
RAM host was BAMacBook. Seattle7 and Seattle3B reach the network over wifi through Seattle5, and Seattle7's wifi is
known to be poor. Build: `worldshepherd-ribbit 0.22 2026-12-03a` on every machine (the controller refuses a mix).

| run `de0ca632` | |
|---|---|
| tickets registered | 2,000,000 in 404.5 s (4,945 a second) |
| claim requests, all six machines together | 2,184,636 (5,400 a second) |
| tickets won exactly once | 2,000,000 |
| won twice | 0 |
| never won | 0 |
| claims whose outcome was unknown | 0 |
| calls made again for a slow RAM host | 0 |
| claim time, median / worst machine's 99th percentile | 526 ms / 2,881 ms |
| the controller's read of every ticket to verify | 203.7 s |
| verdict | PASS |

| claimant | where | tickets won |
|---|---|---|
| BABox | New York | 740,984 |
| New-York-1 | New York | 355,489 |
| Seattle5 | Seattle | 293,544 |
| Seattle3B | Seattle, wifi | 246,084 |
| New-York-2 | New York | 205,321 |
| Seattle7 | Seattle, poor wifi | 158,578 |
| all | | 2,000,000 |

The same day on the same nodes and build: 80,000 tickets PASS; 800,000 tickets PASS in about 123 s (6,831 registered a
second); and a second 2,000,000-ticket run (`363cf771`, the one in the demonstration video) PASS, with the RAM host at
3,537 MB at its end.

**The adaptive part.** Each machine throttles its own side from the measured performance of the other side. A machine
sends its calls in lots and times each lot. A lot answered in under 0.5 s doubles how many it sends at once (from 32,
to at most 1,000); a lot that takes more than 2 s halves it. Nothing is asked of the other machine, nothing is
configured for a link, and whether the time is the other machine's or the path's makes no difference to the sender.
In run `de0ca632` Seattle7's window grew 15 times and shrank 11 times, its slowest lot took 4.98 s, and none of its
calls was made again. A slow machine gets fewer tickets (Seattle7: 158,578); nothing fails from being slow. The code
is `Pace` in `ribbit_claim_store.py` (`[THE_SENDER_PACES_ITSELF_V1]`, `[SLOW_IS_NOT_GONE_V1]`); `DESIGN.md`, "Each sender paces itself".

The record of what went wrong on the way and what it changed: `ARCHITECTURAL-HISTORY.md`.

Not measured: Brandon Davis's database-backed SARA at 2,000,000 tickets across the same machines. There is no
side-by-side number for this scale.

Open: Seattle7's window saws between 500 and 1,000, because doubling returns it to the size that was just too slow.
The pacing is in WorldShepherd's store, not in core, so no other Role has it yet. The 0.5 s and 2 s thresholds are
constants.


## In the sandbox: the pacing, and asking for the next ticket (0.21 and 0.22)

Measured in the sandbox (40,000 tickets, one claimant beside the RAM host, one 100 ms away; the RAM host's program
stopped with SIGSTOP, its socket up):

| RAM host | run took | verdict | near's window | far's window | calls made again |
|---|---|---|---|---|---|
| never stopped | 6.6 s | PASS | grew to 1,000, never shrank | grew to 1,000, never shrank | 0 |
| stopped 4 s | 10.9 s | PASS | halved once (1,000 to 500), back to 1,000 | halved once (256 to 128), back to 1,000 | 0 |
| stopped 20 s | 26.9 s | PASS | halved once, back to 1,000 | halved once (64 to 32), back to 1,000 | 0 |

Measured in the sandbox (one RAM host, one claimant beside it, one 100 ms away), 0.20 against 0.21:

| run | 0.20: near | 0.20: far | 0.21: near | 0.21: far |
|---|---|---|---|---|
| 40,000 tickets | won 40,000 in 7.8 s | won 0 in 10.5 s, 40,000 claims refused | given 34,773 in 5.6 s | given 5,227 in 5.4 s, none refused |
| 200,000 tickets | not run | not run | given 163,432 in 28.6 s | given 36,568 in 28.0 s |
| 4,000 tickets, 1 ms to take one in | won 2,374 in 2.9 s | won 1,626 in 3.0 s (4,000 claims) | given 3,640 in 4.2 s | given 360 in 3.9 s (381 calls, 20 at once) |

In 0.21 the claimants finish together and the run takes as long as registering the tickets does (about 7,000 a
second from one controller here). A claimant that asks for 1,000 at once when fewer are there is told "none" for the
rest: 20,241 and 6,776 such answers in the 40,000 run.

## Measured (4,000 tickets, 7 claimants, every call in flight at once, x86, 2026-11-25)
| | 0.9 | 0.10 | 0.11 |
|---|---|---|---|
| slowest claimant, LAN link | 9.1 s | 6.4 s | 5.3 s |
| slowest claimant, 100 ms link | 10.5 s | 7.1 s | 5.4 s |
| RAM host CPU, LAN link | 4.6 s | 3.2 s | 2.7 s |
| worst p99 claim, first run | not kept | 808 ms | 73 ms |
| RAM host memory per 4,000 tickets | not kept | about 100 MB | about 27 MB |
Every ticket was won once in every run. Brandon's 31 connector tests pass on both stores. The acceptance study
passes on both links (`ACCEPTANCE.md`, "The study on 0.11").

## The 0.12 results of 2026-11-30 (worldshepherd-ribbit 0.12 (worldshepherd-ram 0.12 2026-11-30b; ribbit-platform 0.74; fdf-app r56), 2026-11-30)

**Not done: nothing removes a ticket.** An expired or consumed ticket's record and its cell stay for the life of the
memory; the RAM host grows with every ticket ever issued. Removing them changes what a very late claim is answered
("not registered" where SARA's stores answer "expired" or "consumed"; his stores never delete a row), so it is not built.


## 0.12: a ticket brought into a new memory is not granted again
What it is: `DESIGN.md`, "A ticket brought into a new memory is not granted again". The rule is Brandon Davis's
(2026-11-26). The ticket is an object in `worldshepherd-ram`, and a ticket brought from an earlier memory is a kind
of ticket that has no way to take a new claim: there is no guard. The SARAs' 300-second wait for one another is
removed. Everything here was run on build 2026-11-30b; the files are in `results/acceptance-0.12b-20261130/`.
Everything below this section is earlier versions, kept as measured. All of it was run in the simulator on one
machine; none of 0.12 has been run on real nodes.

| | 0.11j | 0.12 |
|---|---|---|
| Brandon's case 4: tickets a SARA that registered after the move was granted, their winner having executed | 6 of 6 | 0 of 18 (each link) |
| Brandon's case 8: tickets a new memory granted while the old one also granted them | 6 of 6 | 0 of 18 (each link) |
| his eight cases and a ninth (the memory lost again while the outcome is unknown), LAN and 100 ms links, 3 repetitions | not all can be run: its SARAs wait 300 s | 18 rows PASS; no ticket authorized twice |
| the earlier injections: tickets won twice | 0 | 0 |
| `split:winner+restart`, recovery p50, LAN / 100 ms link | 3,064 ms / 3,557 ms | 73 ms / 555 ms |
| claims on a memory the issuer is absent from | held 0 to 300 s, then refused | refused at once |
| a ticket issued before the memory moved and not won | claimable after | granted to nobody after; the issuer issues another |
| `ribbit_claim_store.py` | 345 lines | 307 lines |

- **The acceptance study** (`ACCEPTANCE.md`, "The study on 0.12"; `rows.jsonl`): PASS on
  both links and the 310-second case: 69 rows PASS, 2 OPEN, 0 FAIL. Every decision of the nine cases is one line of
  `boundary-trace-lan.jsonl` and `boundary-trace-wan-100ms.jsonl` (1,167 a link), with the RAM hosts' logs beside them;
  the failing traces of cases 4 and 8 on 0.11j are `on-0.11j-cases-4-and-8-trace.jsonl`. The OPEN control is the one 0.11 had: a caller
  that says it held a ticket and did not, when the issuer did not see the win.
- **The contract** (`harness/run_his_tests.py`, `his-tests-0.12b.log`): Brandon's 31 connector tests pass on
  `RibbitClaimStore` and on his unmodified `PostgresClaimStore`; one session, many threads passes; the 8-process race:
  400 of 400 tickets won once on both stores.
- **aarch64**: `make session-check` passes on both machine types (1,000 tickets, 7 sessions, 7,000 claims on 7,000
  threads, each ticket won once; aarch64 under emulation). The nine cases pass against the aarch64 RAM host under
  emulation, one repetition, LAN (`boundary-aarch64-emulated-rows.jsonl`).
- **The RAM as a service, and its machine stopping** (`harness/test_the_apphost_moves.py`, as root;
  `apphost-moves-0.12b.log`): 6 of 6. After the move the consumed ticket is refused as consumed, the ticket
  issued before and not won is granted to nobody, and a ticket issued after is won once. 80 claims made across the
  move and 80 across the RAM host being killed: all answered, none raised, no ticket with two winners.
- **The race across a network, in the simulator** (`simulation/worldshepherd_slow_tier.py`;
  `slow-tier.jsonl`): 16 of 16 runs pass.
- **Found on the way, in the platform** (0.74, `[THE_REPLY_TEMPLATE_IS_THE_ONE_IN_WIRE_ORDER_V1]`): the session
  library decoded an answer with the template it sent the request with. `harness/test_two_answer_shapes_at_once.py`:
  in the one run made before the change, 35 of 6,400 calls were handed an answer in another answer's shape (that
  run's output was not kept); after, none in four runs. The platform's own engine
  gates (`cpp/qualify.sh`, stages fnwp and dataplane) pass.

## 0.11: a ticket is one record, a claim is one call
What it is: `DESIGN.md`, "A ticket is one record".

**The contract.** Brandon's 31 connector tests pass on `RibbitClaimStore` and on his unmodified `PostgresClaimStore`
over the same tickets; the one-session-many-threads test passes; against the aarch64 RAM host under emulation and
the x86_64 one (`harness/run_his_tests.py`). The session library itself, on each machine type without Python
(`make session-check`; aarch64 under emulation): 1,000 tickets, 7 sessions, 7,000 claims on 7,000 threads, each
ticket won once, on both. The 4,000-ticket race with every call in flight at once passes against the emulated
aarch64 RAM host (50 s; it timed out before platform 0.72 counted a call's time from when it is sent).

**The acceptance study** (`ACCEPTANCE.md`, "The study on 0.11"): PASS on the LAN and WAN links, three repetitions,
and the 310-second case: 49 rows PASS, 2 OPEN, none FAIL; no ticket won twice or lost. A restored winner is now
kept when its issuer saw the win (`[THE_ISSUER_SAYS_WHO_WON_V1]`, PASS on both links); it is OPEN when the issuer
did not see it.

**The RAM as a service, and its machine stopping** (`harness/test_the_apphost_moves.py`, as root, fdf-app r56): 6 of 6
pass. The serving machine stops, the RAM is elected onto another, and all three SARAs are on the new memory 4.8 s
after the stop with their own issues and won claims brought back; 80 claims made across the move: 80 answered, each
ticket one winner. `results/apphost-moves-0.11.log`.

**The race across a network, in the simulator** (`simulation/worldshepherd_slow_tier.py`, lan, wan, 4g and mixed): 16
of 16 runs pass. On the 100 ms link a claim's median is 106.2 ms on `RibbitClaimStore` and 106.3 ms on Brandon's
`PostgresClaimStore` over the same tickets (0.9: 107.4 ms and 213.6 ms; build 2026-11-25i: 106.3 and 212.2). His
store's second trip, the status query after a claim that did not take, is now answered from that claim's own answer. `results/slow-tier-0.11.log`.

**The race, three versions side by side.** 4,000 tickets, 7 claimants, every call in flight at once, each party on
its own simulated link, x86, one run each. Every ticket was won exactly once in every run.

| | 0.9 | 0.10 | 0.11 |
|---|---|---|---|
| slowest claimant's 4,000 claims, LAN link | 9.1 s | 6.4 s | 5.3 s |
| slowest claimant's 4,000 claims, 100 ms link | 10.5 s | 7.1 s | 5.4 s |
| RAM host CPU, LAN link | 4.6 s | 3.2 s | 2.7 s |
| all nine processes' CPU, LAN link | 25.6 s | 19.4 s | 14.9 s |
| calls a claim makes | a write and a read | one | one |
| cells a ticket has after 7 SARAs claimed it | 8 | 2 and 3 bookkeeping cells | 1 |

**Four races in a row against one RAM host, the same claimants** (4,000 tickets each). Before: the session library's
reclaimer kept a record for every thread that ever used a session and walked them all per call. After:
`[NOBODY_IS_ASKED_V1]`, `cpp/include/ebr.hpp`.

| run | slowest claimant, before | after | worst p99 claim, before | after | the 7 claimants' CPU, before | after |
|---|---|---|---|---|---|---|
| 1 | 5.8 s | 5.1 s | 808 ms | 73 ms | 10.1 s | 8.4 s |
| 2 | 8.8 s | 5.7 s | 4,419 ms | 88 ms | 14.9 s | 8.0 s |
| 3 | 11.4 s | 5.3 s | 6,621 ms | 82 ms | 20.0 s | 7.6 s |
| 4 | 17.2 s | 5.3 s | 12,023 ms | 69 ms | 31.4 s | 7.3 s |

The table above was measured on build 2026-11-25g. On the final build (2026-11-26j, platform 0.73) the four runs
took 5.9, 6.3, 5.7 and 6.5 s (slowest claimant) with the RAM host at 2.6 to 3.0 s of CPU a run: flat. Its worst p99
claim was 758, 238, 187 and 248 ms; build g run again on the same machine the day before, the same hour as build i,
gave 476, 231, 182 and 183 ms against i's 506, 217, 193 and 185, so the higher p99 is the machine and not the build.

**On real nodes (John's network; 7 claimants on Seattle3B, Seattle5, Seattle7, BABox, BAMacBook, New-York-1,
New-York-2; the RAM on the x86 node BAMacBook, 10.188.188.1; 4,000 tickets, every call in flight at once; 28,000
claims a run).** 0.9 and 0.10 on 2026-11-25, 0.11 (build 2026-11-26j, platform 0.73) on 2026-11-26. Every run of
every version: each ticket won exactly once, none twice, none never.

| | 0.9, three runs | 0.10, four runs in a row | 0.11j, four runs in a row on the same claimants |
|---|---|---|---|
| controller | three nodes | four nodes | Seattle3B, Seattle7, New-York-1, BAMacBook |
| slowest claimant | 13.6 s, 13.5 s, 18.0 s | 3.8 s, 7.6 s, 12.1 s, 16.9 s | 3.7 s, 4.1 s, 4.2 s, 3.4 s |
| claims a second | 2,055, 2,070, 1,554 | 7,315, 3,670, 2,310, 1,655 | 7,598, 6,755, 6,737, 8,168 |
| claim median | | | 262, 303, 277, 266 ms |
| worst p99 claim | | | 1,239, 1,408, 1,834, 804 ms |

0.10's runs slow from one to the next (the session library's reclaimer kept a record per thread and walked them;
found from these four runs, fixed in platform 0.72). 0.11's do not. A fifth 0.11j run before these four, on freshly
started claimants, controlled from Seattle7: PASS, slowest claimant 5.1 s, 5,444 claims a second, claim median
255 ms. Brandon's 31 tests on both stores, the threads test and the 8-process race (`worldshepherd his-tests`) pass
on Seattle7 and on Seattle3B, both aarch64 Raspberry Pis.
The terminal records of these runs are kept as John pasted them: `results/real-nodes-0.11j-20261126-four-races-in-a-row.terminal.txt`,
`results/real-nodes-0.11j-20261126-fifth-race.terminal.txt`, and, for the record, the four runs made while two nodes
and the RAM host were still on 0.10 (`results/real-nodes-20261126-mixed-builds.terminal.txt`: every ticket won once in
each; the two controllers on 0.11 read 0 consumed from a 0.10 host and said FAIL).

**Storage.** A ticket is two cells at most, that it was issued and that it was won, however often it is claimed
(0.9: one more cell per claim call). Nothing removes them.

**The RAM host's memory grows with every call, and does not come back.** Measured on this build, 2,000 tickets, the
host's resident memory: +5.7 kB a ticket issued, +3.5 kB a ticket won, +7.0 kB a ticket when one more SARA reads its
status (two reads); when that SARA's session is closed, nothing is given back, and the next SARA's reads add 3.2 to
6.6 kB a ticket again. Over the four 4,000-ticket races above the host went from 261 MB to 512 MB. The same with the
memory's reclaimer as it was before platform 0.72, so it is not that change. The cells and the ticket's record are
about a tenth of it. A heap profile of a 300-ticket run (valgrind massif) shows the rest in the platform's host: the
semantic wire's engine keeps what it has seen of each distinct request and answer, per session, and the six
sessions' engines were all still held at the end, four of them closed. Not found further, not fixed.

**Lines** (code lines; comments and blanks out).

| | store | RAM host |
|---|---|---|
| 0.9 | 237 | 104 |
| 0.10 | 205 | 167 |
| 0.11 | 224 | 180 |

**aarch64.** His 31 tests on both stores, the threads test, the 400-ticket race, the 4,000-ticket race and the
acceptance study (LAN link) pass against the aarch64 RAM host under emulation; `make session-check` passes on the
aarch64 session library under emulation; and all of it ran on John's aarch64 Pis as above.

**Not done on real nodes.** The acceptance study's failure injections (the RAM host killed, a link cut, the RAM
moved, two memories) have run in the simulator only.

## 0.9: the app's RAM host and the acceptance study
`ACCEPTANCE.md` has the study: every case, both links, and what it found. What else was run on 0.9, all on `worldshepherd-ram`:

| check | result |
|---|---|
| Brandon's `tests/test_connector_*.py`, unmodified, `RibbitClaimStore` (`harness/run_his_tests.py`) | 31 passed |
| the same, his `PostgresClaimStore` on `ticket_sql.py` | 31 passed |
| one session, 16 threads, 300 tickets, both stores | 2 passed |
| the race, 8 processes, 400 tickets, no network: `RibbitClaimStore` | every ticket won once; 3,785 claims/s, claim median 1.65 ms (0.8, on `fdf-ram` with no rules: 4,642 and 1.5) |
| the same race, his store on the memory | every ticket won once; 2,279 claims/s, claim median 2.92 ms |
| simulator, lan, 8 SARAs, 8 claims at once each: `RibbitClaimStore` / his store on the memory | PASS; 3,451 / 1,736 claims/s; claim median 14.1 / 26.8 ms |
| simulator, wan-100ms, 8 SARAs, 1 claim at once each: `RibbitClaimStore` / his store on the memory | PASS; claim median 107.4 / 213.6 ms; 74.0 / 38.2 claims/s |
| simulator, wan-100ms, 8 SARAs, 8 claims at once each | PASS; claim median 109.7 / 218.7 ms; 455 / 227 claims/s |
| the service, `harness/test_the_apphost_moves.py`, with `fdf-app config --host general=worldshepherd-ram` | 6 checks pass (`results/apphost-moves-0.9.log`): the RAM on the new AppHost 4.7 s after the old one stopped; 80 claims in flight across the move and 80 across a killed RAM host, all answered, 40 tickets one winner each |
| `fdf-app`'s own test, `rinab/tools/test_fdf_app.py`, on r55 | 13 checks pass |
| the acceptance study, lan and wan-100ms, 5 repetitions (`results/acceptance-0.9-20261125.jsonl`) | PASS on both; no ticket won twice, none lost, no call raised; one case OPEN and one FINDING (`ACCEPTANCE.md`) |

Not run again on 0.9: the full simulator matrix, the PostgreSQL control and the ramp. Their 0.7 numbers are below.

## 0.8: the RAM is a service; on failover a SARA reasserts, learns the world again, and proceeds
Measured 2026-11-24 on `fdf-ram` (fdf-2026-11-15-r54, fdf-app r54), before the app had a RAM host of its own.
Sections below this one were measured on 0.7 with its own RAM manager (`worldshepherd-ram`), which 0.8 removed. What
was run again on 0.8, all on `fdf-ram`:

| check | result |
|---|---|
| Brandon's `tests/test_connector_*.py`, unmodified, `RibbitClaimStore` (`harness/run_his_tests.py`) | 31 passed |
| the same, his `PostgresClaimStore` on `ticket_sql.py` | 31 passed |
| one session, 16 threads, 300 tickets, both stores | 2 passed |
| the race, 8 processes, 400 tickets, no network: `RibbitClaimStore` | every ticket won once; 4,642 claims/s, claim median 1.5 ms |
| the race, the same: his `PostgresClaimStore` on the memory | every ticket won once; 2,977 claims/s, claim median 2.6 ms |
| simulator, lan, 8 SARAs: `RibbitClaimStore` / his store on the memory | PASS; claim median 3.3 ms / 5.5 ms; 2,069 / 1,254 claims/s |
| simulator, wan-100ms, 8 SARAs: `RibbitClaimStore` / his store on the memory | PASS; claim median 107 ms / 213 ms; 74 / 38 claims/s (0.7: 107 / 213) |
| `rinab/tools/test_fdf_app.py` with `fdf-app` r54 | PASS, 13 checks, as r53 |

The service (`harness/test_the_apphost_moves.py`, 4 runs, all PASS; log of one in `results/apphost-moves-0.8.log`):

| check | result |
|---|---|
| 1 `fdf-app config worldshepherd general`; installed and served on 3 machines | one configuration tuple; `worldshepherdHost.frognet` elected, `fdf-ram` answering about 300 ms after |
| 3 the serving machine's `fdf-app` stopped | the AppHost on another machine and all 3 SARAs on its memory about 4.75 s after the stop (`fdf-app`'s stop and the election; the SARAs follow in under 50 ms) |
| 4 after | the ticket consumed before is refused as consumed by all 3 SARAs; the ticket issued before is claimed once |
| 5 80 claims in flight across that move | 80 answered, 0 raised; 40 tickets, one winner each |
| 6 the new AppHost's `fdf-ram` killed, 80 claims in flight | all 3 SARAs on the memory `fdf-app` started 40 to 80 ms after; 80 answered, 0 raised; 40 tickets, one winner each |

Before `[THEN_LEARN_THE_WORLD_AGAIN_V1]` (a SARA proceeding as soon as it had reasserted its own), checks 5 and 6
failed: 1 ticket of 40 was refused to both claimants as not registered, its issuer not yet having written it.
(0.12 removes that wait: a ticket brought into a new memory is granted to nobody, so that refusal is now the rule
and checks 5 and 6 ask that no ticket has two winners.)

Not run again on 0.8: the full simulator matrix (24 runs), the PostgreSQL control, and the ramp. Their 0.7 numbers
are below; the store's claim path is unchanged and the two deployments run again match.


FrogNet tree: branch `homa-under-croakos-20261116` (b938ac9), ribbit-platform 0.71. Incumbent: Sara_pro branch
`worldshepherd/connectors-distributed-claim-contract-v1-20260913` (52b3764), unmodified.

## Qualification (the contract holds), 0.7
"Postgres store on the memory" is Brandon's `PostgresClaimStore`, unmodified, on `ticket_sql.py`: no PostgreSQL.

| | stock | RibbitClaimStore | Postgres store on the memory |
|---|---|---|---|
| the branch's five connector test files, unmodified | 31 passed | 31 passed, 20 runs of 20 | 31 passed, 20 runs of 20 |
| the same run with no RAM manager named | -- | refuses to start | refuses to start |
| 8 separate processes, each its own session, 400 tickets, every process claims every ticket | Postgres: 400 won once (3 runs) | 400 won once, 0 twice, 0 never | 400 won once, 0 twice, 0 never |
| the same race with the winner rule reversed on purpose (highest id wins) | -- | FAIL: 400 of 400 won more than once | FAIL: 400 of 400 |
| 16 threads of one process on one session, 300 tickets (`harness/test_one_session_many_threads.py`) | -- | every ticket won once (3 runs) | every ticket won once (3 runs) |
| the RAM manager killed and an empty one started on the same socket (`harness/test_the_memory_is_another_one.py`): each SARA writes its own truth again | -- | the issuer wrote its 2 tickets, the winner its 1 claim, the loser nothing; the consumed ticket is consumed and refuses a new claim; the ticket issued before and not yet claimed is claimed, once (3 runs) | the same (3 runs) |
| a claim that won, and its ticket, written into a memory in every order | -- | the won claim stands in all five orders | (the same derivation) |

## With no network between the parts -- one machine, a 2-core sandbox
8 claimants, 400 tickets, 3,200 claims a run (`harness/race.py`). PostgreSQL 16.15 on the same machine, default
settings, through `PostgresClaimStore` as written.
| | claims /s |
|---|---|
| stock, `PostgresClaimStore` on PostgreSQL (3 runs) | 83, 81, 75 |
| 0.3: cells each SARA wrote, on `fdf-ram` (3 runs) | 4,111, 4,305, 4,894 |
| 0.4: a region operation, since removed (3 runs) | 4,669, 5,098, 5,151 |
| 0.6: `RibbitClaimStore`, every cell synced to a file (1 run) | 2,748 |
| 0.7: `RibbitClaimStore`, no file (1 run) | 4,120 |
| 0.7: `PostgresClaimStore` on the memory (1 run) | 2,394 |

## In the simulator: every SARA on its own link (`simulation/worldshepherd_slow_tier.py`), 0.7
All stores unmodified. Each SARA is its own process, and everything it says to the store goes through its own
shaped link (`simulation/slowlink.py`): its one session to worldshepherd-ram, or its Postgres connections. The issuer
is beside the store. 8 SARAs, 40 tickets, 320 claims a run, the same driver (`harness/race.py`) for all. "at once" is
how many claims each SARA makes at a time. All 24 runs: every ticket won exactly once.
Rows: `results/worldshepherd-slow-tier-0.7-20261124.jsonl`.

| links | at once | store | claims /s | a claim, median | worst 99th pct | bytes per claim | connections |
|---|---|---|---|---|---|---|---|
| lan (0.5 ms) | 1 | Postgres store on PostgreSQL | 76.3 | 104.1 ms | 156 ms | 9,633 | 600 |
| lan (0.5 ms) | 1 | Postgres store on the memory | 1,366.6 | 5.5 ms | 13 ms | 2,345 | 24 |
| lan (0.5 ms) | 1 | RibbitClaimStore | 2,612.0 | 2.5 ms | 13 ms | 2,158 | 24 |
| lan (0.5 ms) | 8 | Postgres store on PostgreSQL | 82.0 | 765.3 ms | 1,191 ms | 9,633 | 600 |
| lan (0.5 ms) | 8 | Postgres store on the memory | 2,443.7 | 20.3 ms | 56 ms | 3,051 | 24 |
| lan (0.5 ms) | 8 | RibbitClaimStore | 3,802.2 | 12.7 ms | 32 ms | 2,209 | 24 |
| wan-100ms | 1 | Postgres store on PostgreSQL | 4.5 | 1,818.8 ms | 1,923 ms | 9,629 | 600 |
| wan-100ms | 1 | Postgres store on the memory | 38.4 | 212.8 ms | 221 ms | 2,369 | 24 |
| wan-100ms | 1 | RibbitClaimStore | 74.4 | 107.5 ms | 111 ms | 2,196 | 24 |
| wan-100ms | 8 | Postgres store on PostgreSQL | 33.0 | 1,857.5 ms | 2,247 ms | 9,633 | 600 |
| wan-100ms | 8 | Postgres store on the memory | 291.7 | 216.3 ms | 223 ms | 3,202 | 24 |
| wan-100ms | 8 | RibbitClaimStore | 573.7 | 109.0 ms | 118 ms | 2,236 | 24 |
| 4g | 1 | Postgres store on PostgreSQL | 5.1 | 1,651.0 ms | 1,741 ms | 9,633 | 600 |
| 4g | 1 | Postgres store on the memory | 41.7 | 194.4 ms | 221 ms | 2,363 | 24 |
| 4g | 1 | RibbitClaimStore | 79.7 | 99.8 ms | 111 ms | 2,157 | 24 |
| 4g | 8 | Postgres store on PostgreSQL | 36.0 | 1,710.5 ms | 2,034 ms | 9,633 | 600 |
| 4g | 8 | Postgres store on the memory | 303.7 | 203.7 ms | 219 ms | 3,093 | 24 |
| 4g | 8 | RibbitClaimStore | 586.9 | 106.2 ms | 111 ms | 2,202 | 24 |
| mixed | 1 | Postgres store on PostgreSQL | 4.4 | 1,647.8 ms | 1,849 ms | 9,629 | 600 |
| mixed | 1 | Postgres store on the memory | 37.4 | 192.7 ms | 221 ms | 2,316 | 24 |
| mixed | 1 | RibbitClaimStore | 74.3 | 99.9 ms | 111 ms | 2,169 | 24 |
| mixed | 8 | Postgres store on PostgreSQL | 32.9 | 1,672.9 ms | 2,399 ms | 9,633 | 600 |
| mixed | 8 | Postgres store on the memory | 292.4 | 200.9 ms | 224 ms | 2,639 | 24 |
| mixed | 8 | RibbitClaimStore | 581.0 | 103.3 ms | 112 ms | 2,204 | 24 |

Across a 100 ms round trip a claim through `RibbitClaimStore` takes one round trip (107 ms). Through Brandon's
store on PostgreSQL it takes 1,819 ms, about seventeen: it opens a connection for the claim and, when it loses,
another to ask why. His same store on the memory takes two (213 ms): the claim, and his status query after a refusal.
A SARA keeps three connections for its life (its session); PostgreSQL took 600 for 320 claims.
Over the slow links `RibbitClaimStore` is 16 to 17 times the claims a second of his store on PostgreSQL, and his own
store moved onto the memory is 8 to 9 times.

Against 0.4 (a region operation each SARA asked and waited on; removed, see `AUDIT-NO-HIDDEN-MESSAGING.md`; rows in
`results/worldshepherd-slow-tier-0.4-20261124.jsonl`): the same one round trip a claim over slow links (107 ms then
and now); 2,150 to 3,200 bytes a claim now against 236 to 421, because a claimant reads the ticket's cells; on the
LAN 2,612 claims a second now against 2,744.

What this is: the simulator's links, on one machine. Latency, jitter and rate are simulated; loss and outages were
not run. It is not a run on the nodes.

## How many claims at once: the ramp (`worldshepherd_slow_tier.py --ramp`), 0.7
Every SARA across a 100 ms round trip (wan-100ms), 8 SARAs, each making more and more claims at once on its one
session; at least two tickets for every claiming thread, every SARA claiming every ticket. A store that does not
finish a level is BROKE there, with what it said. Every finished run: every ticket won exactly once.
Rows: `results/worldshepherd-ramp-wan-0.7-20261124.jsonl`.

| claims in flight (8 SARAs x at once) | his store on PostgreSQL | his store on the memory | RibbitClaimStore |
|---|---|---|---|
| 64 | 33 /s, median 1,854 ms | 292 /s, median 217 ms | 567 /s, median 110 ms |
| 96 | 41 /s, median 1,927 ms | 362 /s, median 216 ms | 719 /s, median 110 ms |
| 128 | BROKE: PostgreSQL said "sorry, too many clients already" | 472 /s, median 220 ms | 921 /s, median 111 ms |
| 256 | not run (broke at 128) | 1,059 /s, median 224 ms | 1,814 /s, median 120 ms |
| 512 | not run (broke at 128) | 1,876 /s, median 229 ms | 3,172 /s, median 119 ms |
| 1,024 | not run (broke at 128) | 2,259 /s, median 337 ms | 3,708 /s, median 180 ms |
| 2,048 | not run (broke at 128) | 2,942 /s, median 526 ms | 4,279 /s, median 296 ms |
| 4,096 | not run (broke at 128) | 2,913 /s, median 982 ms | 5,266 /s, median 501 ms |
| 8,192 | not run (broke at 128) | 3,152 /s, median 1,787 ms | 5,224 /s, median 682 ms |
| 16,384 | not run (broke at 128) | 2,868 /s, median 3,636 ms | 5,515 /s, median 922 ms |
| 32,768 | not run (broke at 128) | 2,204 /s, median 9,635 ms | 4,636 /s, median 2,332 ms |

- His store on PostgreSQL carried 96 claims at once and broke at 128: it opens a connection per call and PostgreSQL's
  default `max_connections` is 100.
- Both stores on the memory finished every level up to 32,768 claims in flight (8 SARAs x 4,096 threads), still on 24
  connections, with no ticket won twice or never. No level broke them; the ramp stopped there.
- Their claims a second stop rising at about 5,300 (RibbitClaimStore) between 4,096 and 16,384 in flight, and a
  claim's median time rises from 110 ms to seconds. Everything in this run shares one 2-core machine: 8 Python
  processes of up to 4,096 threads, 8 Python relays and the RAM manager. Which of them sets that ceiling was not
  measured.

## Lines (code lines, comments and blanks out)
| | lines |
|---|---|
| original: `connector_ticket_shared.py` 125, `connector_ticket_sqlite.py` 143, `connector_ticket_postgres.py` 128 | 396, plus a PostgreSQL server |
| previous (0.4): `ribbit_claim_store.py` 44, `worldshepherd_ram.cpp` 96 | 140 |
| 0.6: `ribbit_claim_store.py` 74, `worldshepherd_ram.cpp` 44 (a file) | 118 |
| now (0.7): `ribbit_claim_store.py` 111, `worldshepherd_ram.cpp` 9 | 120: no server logic and no file; 37 of the store's lines are a SARA keeping and reasserting its own truth |
| 0.8: `ribbit_claim_store.py` 193, no C++ (the RAM is the platform's `fdf-ram`) | 193: about half is finding the RAM, reasserting and learning the SARAs after it moves |
| now, to run his Postgres store as written: `ticket_sql.py` | 49 more |
| the browser page: `sara_ui.py` | 105 |

## Not claimed
- A run on real machines. The simulator's links are above; the race has not been run on the nodes (`README.md` gives the commands).
- Lossy links, outages, and a link cut during a claim: not run.
- That most of the Postgres gap is the memory: much of it is the adapter's connection per call. A pooled Postgres
  would be faster than these figures. It is measured as Brandon wrote it.
- Anything about ECHO, WS-SOE, the outbox or relay idempotency: not converted yet (DESIGN.md, "Not built yet").
- After the memory is another one: between a consumed ticket's issuer reasserting it and its winner reasserting the
  claim, the ticket reads as not consumed, and a claim made then wins it. Not closed.
- A RAM manager that comes back at another address: a SARA attaches to the address it was given. Finding it where
  the role now is needs worldshepherd-ram to be a FrogNet service (DESIGN.md, "Not built yet").
- A SARA never forgets a ticket it issued or won: what it would reassert grows for as long as it runs.
- Cells of expired tickets and refused claims stay in the memory for its life; nothing removes them yet.

## Found on the way
- `fdf-ram` (fdf-2026-11-15-r54) brings Permanent cells back after a restart with new ids, not in their old order
  (a family written issue-then-claim came back claim 1, issue 2). worldshepherd-ram keeps no file: 0.7.
- The session library coalesces identical requests in flight, reads included. A read made right after one's own
  post can be answered with another thread's earlier read. 0.1 failed Brandon's concurrency test one run in six
  from this.
- Brandon's concurrency test (16 threads, 64 claims, one ticket) does not detect a wrong winner rule: it passed 0.1
  with the rule reversed. `harness/race.py` detects it.
- In the sandbox, `fdf-ram` refused a write with a large body: `[SEMTPL-TRAIN] learn FAILED: blob store: mkdir
  /opt/frognet_semantic/blob_cache: No such file or directory`. The sandbox has no `/opt/frognet_semantic`.
