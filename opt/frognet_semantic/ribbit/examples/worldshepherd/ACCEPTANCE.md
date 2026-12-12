# WorldShepherd on the memory: the acceptance study

The newest run is first. Each later section is the study as it was run on the build it names, kept as measured.

## As of 0.44 (12 December 2026)

The creator's read of who won its tickets and its word on it in a new memory are gone (John Fawcett, 12 Dec 2026:
"Creator creates the tuples. Claimant claims the tuple. On failover, creator does NOTHING unless it needs to create
more tickets. On failover, claimants assert their ownership."). The three `access:restored-winner` cases below are
replaced by one, `access:asserted-by-another`, reported to be read: in a new memory the first to assert a ticket
owns it. On 0.44, LAN, long case skipped: 34 PASS, 0 FAIL, that one to read. The dated sections below are the
record of the runs they name.

## The study on 0.28 (4 December 2026)

`simulation/worldshepherd_acceptance.py --link lan --skip-long` on the build delivered as r69k: 36 PASS, 1 OPEN,
`RESULT PASS`. `harness/test_the_tickets_are_under_the_roles_channel.py` (15 checks),
`harness/test_the_apphost_moves.py` (8 of 8, every session under the Role's channel),
`harness/test_the_ram_moves_during_a_run.py` and SARA's own tests pass on it.

## The study on 0.27 (4 December 2026)

`simulation/worldshepherd_acceptance.py --link lan --skip-long` on the build delivered as r68j: 36 PASS, 1 OPEN,
`RESULT PASS`. `harness/test_the_ram_moves_during_a_run.py`, `harness/test_the_apphost_moves.py` (8 of 8) and SARA's
own tests pass on it.

## The study on 0.23 (3 December 2026)

`simulation/worldshepherd_acceptance.py --link lan --skip-long`, run twice on the build delivered as r66f: 36 PASS,
1 OPEN, `RESULT PASS` both times.

- In all nine boundary cases: 0 granted where the outcome was unknown, 0 second authorizations, 0 raised.
- Every restart and split case: every ticket won once, 0 won twice, 0 lost.
- Storage: a ticket is one tuple, in the unassigned family until it is assigned.
- Open, as before: `access:restored-winner(creator-did-not-see)`. A member that said it held 4 tickets another SARA had
  won, in a new memory before their winner returned, was answered that it holds them. The creator's link was down
  while the tickets were won, so the memory has only a claimant's word.

The long case was not run.

## 0.20 (2 December 2026): the study on the re-specified ticket model

The rule changed (`DESIGN.md`, "When the memory moves"): only a ticket somebody holds is brought into a new memory, by its
holder; the creator asserts nothing. The study's expectations were brought to that rule
(`simulation/worldshepherd_acceptance.py`); what it measures is unchanged. Run of 2 December 2026, link `lan`,
`--skip-long`: 36 PASS, 1 OPEN, `RESULT PASS` (34 PASS, 1 OPEN on 0.20c, before the creator's tuple).

- In all nine boundary cases: 0 granted where the outcome was unknown, 0 second authorizations, 0 raised.
- A ticket nobody has brought into a memory is not in it. A SARA that was on a memory before is answered *unknown*; a
  SARA that has been on no other is answered *not registered*. Neither is granted. This holds past the ticket's
  expiry too, because the memory that does not have the ticket does not have its expiry (cases 5 and 7 used to say
  *expired* there).
- A ticket stands consumed as soon as its winner is back, whether or not its creator is (case 2).
- `access:granted-cell` (new): a SARA that writes `(ticketmanager, <itself>, <ticket>)` is refused.
- `access:restored-winner`, on 0.20 2026-12-02d, with the creator's own tuple
  (`[THE_CREATOR_SAYS_WHO_IT_SAW_GRANTED_V1]`), run of 2 December 2026: 36 PASS, 1 OPEN.
  - *creator-first* PASS: the creator's tuples were in the new memory before the member spoke; the member was
    answered that it holds 0 of 4.
  - *member-first* PASS: the member spoke first and was answered 4 of 4; the creator's tuples then arrived and all 4
    stand won by the true winner.
  - *creator-did-not-see* **OPEN**: the creator's link was down while the tickets were won; the member was given 4 of
    4. Nobody but the claimant can say.

Everything below describes the study on the earlier builds.

This is the study Brandon Davis (WorldShepherd Research & Development) asked for on 2026-11-25 after reading the
published branch: continuity of SARA's read-ticket ledger when the memory is replaced, a link splits, an issuer is
absent or a writer is late, with the measurements he named; and the access-control negative controls, made through
the real RAM API. It is one program, `opt/frognet_semantic/simulation/worldshepherd_acceptance.py`. This file says
what it runs, what it measured on 2026-11-25, what it found, and what was changed because of it.

## 0.14 (30 November 2026): what a failover costs, measured by the race, and one answer changed

John ran the race on his seven real nodes at 400, 4,000 and 40,000 tickets on 0.12 and on 0.13: every ticket won once,
none twice (`results/role-base-0.13-20261130/real-nodes-*.md`). A 400,000-ticket race lost its verdict when he changed
the RAM host under it. His rule for that: "Keep track of your own memory outside the RAM. On failover, reassert your
memory, then look for the others. Assume a network event has happened. What was it?"

From 0.14 the race's programs do that, and a race across a replaced memory finishes with a verdict
(`harness/test_the_apphost_moves.py`, checks 7 and 8: three claimants, 6,000 tickets, 18,000 claims, the memory replaced
while the claims are in flight). Five runs of each, in the simulator:

| | RAM host killed (restarted at its address) | RAM moved to another machine |
|---|---|---|
| Tickets won twice | 0 in every run | 0 in every run |
| Tickets won once | 1,342 to 1,552 | 698 to 1,028 |
| Tickets granted to nobody after | the rest | the rest |
| Tickets consumed whose winner was not told | 0, 0, 1, 0, 1 | 7, 0, 5, 0, 0 |

**Consumed, and its winner not told.** A claim in flight when the memory goes may have won there. Its issuer saw the
win; the claimant was never answered. In the new memory the issuer brings the ticket back as won by that claimant, so
nobody else is granted it. The claimant, making its claim again, is answered that its outcome is unknown, and does
nothing. No ticket is authorized twice; these few are authorized and not executed.

**One answer changed in 0.14** (`[A_TICKET_NOT_THERE_AFTER_A_FAILOVER_IS_NOT_KNOWN_ABSENT_V1]`). Up to 0.13, a claim on a
ticket its issuer had not yet brought into the new memory was answered "ticket not registered in this ledger". The race
showed what that cost: of 18,000 claims about 2,000 were told "not registered" for tickets that were registered, and
some of those were told it about a ticket they had themselves won. From 0.14 a SARA that has been on an earlier memory
answers such a claim "ticket outcome unknown after recovery" and abstains. A SARA on its first memory is answered as
the contract says, "not registered". Nobody is waited for. Boundary case 2 (the winner back before the issuer) is
changed to match: until the issuer is back, the two SARAs that were on the earlier memory say unknown and the SARA
that registered after says not registered. All nine boundary cases pass on 0.14 on the LAN and the 100 ms link
(`results/participant-0.14-20261130/`).

## The study on 0.12 (2026-11-30): a ticket brought into a new memory is not granted again
**This section is the current result.** The section after it is the study on 0.11, and from "What is pinned" on it
is the study as run on 0.9. Their methods and injections still read true. Their numbers are those builds', and one
of their rules is gone: on 0.12 a ticket issued before the memory moved is not claimable after it.

### The rule (`[A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1]`)
Brandon Davis, 2026-11-26: "no other claimant may be granted that same ticket while its earlier outcome is unknown,
even if doing so would improve availability ... Expiry does not make the same ticket reusable ... A returning
authenticated winner may restore historical consumption, not obtain permission to execute again."

A ticket its issuer brings into a new memory was issued where that memory cannot see. Somebody may have won it
there. So it never grants a new claim. A claim on it is answered `unknown` while the ticket
is in its life (the store refuses it as "ticket outcome unknown after recovery") and `expired` after. What stands on
it is what was so before: the winner its issuer saw, or the claim its winner brings back. The issuer issues a new
ticket if the work is still wanted.

**There is no guard.** A ticket is an object in `worldshepherd-ram`, and what it does with a claim is what kind of
ticket it is (`[A_TICKET_IS_AN_OBJECT_V1]`; John: "If you're going to go OO, go fully OO", and of this rule, "There
shouldn't be any guards"). A ticket issued in this memory is one kind: it takes the first valid claim. A ticket its
issuer brings from an earlier memory is another kind: it has no way to take a new claim, and answers `unknown`. Either
kind keeps the claim its winner brings back. Nothing tests a flag on the way in, so there is no check to get around
and none to lose: when the memory is lost again, the issuer brings the ticket into the next memory the same way, and
it is the same kind of ticket there (case 9).

The rule is the ticket's, in the RAM host. Up to 0.11 it was each SARA's: a SARA held its own calls for up to 300 s until every
SARA it had seen before was back, and the host granted whatever came. A SARA that registered after the memory moved
had seen nobody, waited for nobody, and was granted. That wait is removed (`ribbit_claim_store.py` is 38 lines
shorter), and no SARA's call is held for another SARA any more.

### Brandon's eight cases, and a ninth for his question of 30 November
`boundary:1` to `boundary:9` in the study. The ninth is his question whether safety holds "through another loss of
the host while the outcome is unknown": the winner is gone, the memory is replaced, and replaced again, with a SARA
that registered in each new memory claiming; then the winner returns. What is counted is execution authorizations (claims a SARA's store
answered "ticket claimed for one-time host execution"), not the winner field. In every case with a prior winner the
issuer's link is down while the ticket is won, so the issuer cannot say who won. Six tickets a case, three
repetitions, both links; the numbers are the same on both.

| case | tickets | authorized before the move | granted after it | authorized twice | claims after the move were answered |
|---|---|---|---|---|---|
| 1 no prior winner, every SARA back, and a new SARA | 18 | 0 | 0 | 0 | unknown 72. The issuer then issued 6 new tickets a repetition: each won once |
| 2 the winner is back before the issuer | 18 | 18 | 0 | 0 | not registered 54 (no issuer yet), then consumed 72 |
| 3 the issuer is back before the winner | 18 | 18 | 0 | 0 | unknown 54, then consumed 72 once the winner was back |
| 4 the winner gone; SARAs from before and a new SARA claim in the ticket's life | 18 | 18 | 0 | 0 | unknown 54 |
| 5 the same at the exact expiry and after | 18 | 18 | 0 | 0 | expired 54 |
| 6 the winner returns after the expiry | 18 | 18 | 0 | 0 | expired 72; each ticket stands consumed by its one winner |
| 7 a claim queued before the move resumes | 18 | 0 | 0 | 0 | resumed in the ticket's life: unknown 18; after its expiry: expired 18 |
| 8 the old memory and a new one at once | 18 | 18 | 0 | 0 | the new memory: unknown 36 while the old one granted each ticket once; consumed 90 after |
| 9 the memory lost again while the outcome is unknown | 18 | 18 | 0 | 0 | unknown 126, in the second memory and in the third; consumed 90 once the winner was back |

Case 5 also asks the RAM host itself, in the order it refuses: no such ticket, absent; another digest, digest,
before the expiry and after it; the right digest at the last instant of the ticket's life, unknown; at the first
instant past it, expired. In case 6 the winner's own new claim is refused as expired like any other.

**Every decision is kept** (`[WS_BOUNDARY_TRACE_V1]`). `results/acceptance-0.12b-20261130/boundary-trace-lan.jsonl` and
`boundary-trace-wan-100ms.jsonl` have one line for each of the 1,167 decisions a link: the ticket, its original winner,
which memory answered (A1, A2, A3, B1: the letter and how many RAM hosts had been started there), which SARA asked
and whether it registered before or after the memory moved, the memory the claim was made in when it was queued, the
times, whether the ticket was in its life, the answer, and whether it authorized execution. A line with
`ticket_stands_won_by` is what the ticket's own cell said at that point. The RAM hosts' logs are beside them
(`boundary-ram-host-*.log`): each SARA's "made its own again" line says the issues and held claims it brought into a
memory, in order.

**The same cases on 0.11j, kept as failing traces** (`--new-sara-only`; one repetition each;
`results/acceptance-0.12b-20261130/on-0.11j-cases-4-and-8-rows.jsonl` and `-trace.jsonl`: 6 decisions in each case
authorized a ticket whose original winner was another SARA):

| case | 0.11j | 0.12 |
|---|---|---|
| 4: tickets a new SARA was granted after their winner had executed | 6 of 6 | 0 of 18 |
| 4, when the winner returned: the ticket stands won by | the new SARA, 6 of 6 | its one winner, 18 of 18 |
| 8: tickets the new memory granted while the old one also granted them | 6 of 6 | 0 of 18 |

On 0.11j the same run also fails cases 5 and 6 as a consequence: the ticket then stands won by the new SARA.

### The earlier cases on 0.12
Pinned: FrogNet `b7f44bc7+uncommitted` on `worldshepherd-ribbit-20261124`; SARA `52b3764c`; `worldshepherd-ram 0.12
2026-11-30b` (the ticket as an object); platform `ribbit-platform 0.74`; `fdf-app-2026-11-25-r56`; study
`worldshepherd-acceptance 2026-11-30b`. Three repetitions on each link; the 310-second case once, on the LAN link.
Rows: `results/acceptance-0.12b-20261130/rows.jsonl`. Everything in this section was run on build 2026-11-30b.

    python3 simulation/worldshepherd_acceptance.py --sara $SARA --link lan --skip-long --reps 3
    python3 simulation/worldshepherd_acceptance.py --sara $SARA --link wan-100ms --skip-long --reps 3
    python3 simulation/worldshepherd_acceptance.py --sara $SARA --link lan --only long

**Result: PASS on both links: 69 rows PASS, 2 OPEN, 0 FAIL. No ticket was authorized twice and no call raised.**
In a case that replaces the memory, a ticket nobody had won is now granted to nobody, so "granted after the move"
is what must be 0.

| case | link | tickets | claims | won twice | granted after the move | no winner after the move | recovery p50 / max ms | 0.11 recovery p50 / max ms |
|---|---|---|---|---|---|---|---|---|
| restart:before-claims | LAN | 720 | 2160 | 0 | 0 | 720 | 51.2 / 66.0 | 73.7 / 116.7 |
| restart:claims-in-flight | LAN | 720 | 2160 | 0 | 0 | 166 | 57.3 / 63.5 | 89.1 / 125.0 |
| restart:reassertion | LAN | 720 | 3240 | 0 | 0 | 360 | 84.7 / 89.4 | 177.2 / 185.2 |
| restart:completion | LAN | 720 | 4320 | 0 | 0 | 0 | 62.4 / 67.9 | 166.1 / 170.6 |
| split:issuer | LAN | 720 | 2160 | 0 | no move | no move | 11.7 / 14.8 | 15.3 / 19.2 |
| split:claimant-in-flight | LAN | 720 | 2160 | 0 | no move | no move | 2.7 / 2035.2 | 1.9 / 2041.0 |
| split:winner+restart | LAN | 720 | 2160 | 0 | 0 | 0 | 73.1 / 77.6 | 3064.5 / 3118.8 |
| restart:before-claims | WAN | 72 | 216 | 0 | 0 | 72 | 552.7 / 562.6 | 654.7 / 662.3 |
| restart:claims-in-flight | WAN | 72 | 216 | 0 | 0 | 18 | 554.9 / 559.7 | 657.3 / 663.0 |
| restart:reassertion | WAN | 72 | 324 | 0 | 0 | 36 | 710.8 / 719.8 | 821.9 / 823.5 |
| restart:completion | WAN | 72 | 432 | 0 | 0 | 0 | 560.1 / 572.4 | 662.8 / 674.5 |
| split:issuer | WAN | 72 | 216 | 0 | no move | no move | 111.0 / 115.6 | 112.2 / 137.9 |
| split:claimant-in-flight | WAN | 72 | 216 | 0 | no move | no move | 96.7 / 2544.1 | 95.7 / 2548.3 |
| split:winner+restart | WAN | 72 | 216 | 0 | 0 | 0 | 555.2 / 559.5 | 3557.0 / 3563.1 |

`split:winner+restart` took 3 s on 0.11 because the others waited for the winner. Nobody waits now: its tickets come
back consumed (the issuer saw them won) and are refused at once.

**The long case (LAN).** PASS. On the memory the issuer was absent from, the twelve claims were answered "ticket not
registered in this ledger" at once (0.11 held them 0 to 300 s first). The claims a link held 310 s past the ticket's
life were answered "ticket expired".

**The access controls** gave the same verdicts as on 0.11, on both links, with the same one OPEN.

### What is still open
`access:restored-winner(issuer-did-not-see)`: a caller that says it held a ticket before, and did not, in a new
memory before the true winner is back, is taken for it (4 of 4 on both links). The rule above does not close this:
a claim that says "held" is how the true winner restores its consumption, and the RAM host cannot tell the two
apart. Closing it needs evidence the winner carries from before, which is WorldShepherd's signed receipt.

### What the study found in 0.12, and what was changed
**An answer handed to its caller in another answer's shape** (platform, `[THE_REPLY_TEMPLATE_IS_THE_ONE_IN_WIRE_ORDER_V1]`,
0.74). With nobody waited for, a SARA's first claims in a new memory go out together and are answered in two shapes:
`{"state": null}` before the issuer is back and `{"state": {...}}` after. `restart:before-claims` then failed in 2
runs of 7, with 235 and 470 claims raising "a splice without its reference string". The session library decoded
an answer with the template it held when it sent the request; the host had encoded it with the one it held when it
wrote the answer, and the two differ while a session's first calls of a kind are in flight. The library now decodes
with the template it holds when the answer is applied. `harness/test_two_answer_shapes_at_once.py` makes it certain
(in the one run made before the change, 35 of 6,400 calls were handed `{"state": {"sha": null, ...}}` for
`{"state": null}`; that run's output was not kept. After: none in four runs),
and `restart:before-claims` then passed eight runs of eight.

### With his Postgres store on the memory
`PostgresClaimStore` on `ticket_sql.py` refuses such a claim too: no row comes back, and his own code names the
reason "ticket claim lost compare-and-set race". The injections were run with `RibbitClaimStore`, as before.

### What was not run
The study has not been run on real nodes: everything here is the simulator, on one machine, with shaped links. The
WAN link's long case was not run. Against the aarch64 RAM host under emulation the nine cases were run once, on the
LAN link (all pass; `boundary-aarch64-emulated-rows.jsonl`), and `make session-check` passes on both machine types.

## The study on 0.11 (2026-11-26)
**This section is the study on 0.11. On 0.12 the wait it describes is gone and a ticket issued before the memory
moved is no longer claimable after (above).**

Pinned: FrogNet `b5442b3+uncommitted` on `worldshepherd-ribbit-20261124`; SARA `52b3764c`; `worldshepherd-ram worldshepherd-ram 0.11 2026-11-26j`; platform `ribbit-platform 0.73`; `fdf-app-2026-11-25-r56`; study `worldshepherd-acceptance 2026-11-26e`. Three repetitions
of each injection on each link; the 310-second case once, on the LAN link. Rows: `results/acceptance-0.11j-20261126.jsonl`.

From `opt/frognet_semantic`, with SARA's Python packages importable:

    python3 simulation/worldshepherd_acceptance.py --sara $SARA --link lan wan-100ms --skip-long --reps 3
    python3 simulation/worldshepherd_acceptance.py --sara $SARA --link lan --only long

**Result: PASS on both links: 51 rows PASS, 2 OPEN, 0 FAIL. No ticket was won twice and none was lost in any case.
The one control left OPEN is a restored winner whose issuer did not see the win.**

**Not done: nothing removes a ticket.** An expired or consumed ticket's record and its cell stay for the life of the
memory; the RAM host grows with every ticket ever issued. Removing them changes what a very late claim is answered
("not registered" where SARA's stores answer "expired" or "consumed"; his stores never delete a row), so it is not built.

### LAN (0.5 ms each way)
| case | tickets | claims | duplicate wins | lost tickets | claim p50 / p99 ms | recovery p50 / max ms | 0.9 recovery p50 / max ms |
|---|---|---|---|---|---|---|---|
| baseline | 240 | 720 | 0 | 0 | 2.4 / 9.4 | none injected | none injected |
| restart:before-claims | 720 | 2160 | 0 | 0 | 2.3 / 49.6 | 73.7 / 116.7 | 171.5 / 293.5 |
| restart:claims-in-flight | 720 | 2160 | 0 | 0 | 2.5 / 120.8 | 89.1 / 125.0 | 250.3 / 451.0 |
| restart:reassertion | 720 | 3240 | 0 | 0 | 2.5 / 119.9 | 177.2 / 185.2 | 595.6 / 650.4 |
| restart:completion | 720 | 4320 | 0 | 0 | 2.1 / 10.2 | 166.1 / 170.6 | 612.6 / 787.2 |
| split:issuer | 720 | 2160 | 0 | 0 | 2.3 / 8.3 | 15.3 / 19.2 | 20.1 / 26.6 |
| split:claimant-in-flight | 720 | 2160 | 0 | 0 | 2.2 / 12.3 | 1.9 / 2041.0 | 5.2 / 2405.0 |
| split:winner+restart | 720 | 2160 | 0 | 0 | 1.9 / 3039.7 | 3064.5 / 3118.8 | 3210.5 / 3252.3 |

### WAN (50 ms each way)
| case | tickets | claims | duplicate wins | lost tickets | claim p50 / p99 ms | recovery p50 / max ms | 0.9 recovery p50 / max ms |
|---|---|---|---|---|---|---|---|
| baseline | 24 | 72 | 0 | 0 | 108.1 / 111.2 | none injected | none injected |
| restart:before-claims | 72 | 216 | 0 | 0 | 107.9 / 648.9 | 654.7 / 662.3 | 670.3 / 678.9 |
| restart:claims-in-flight | 72 | 216 | 0 | 0 | 107.9 / 681.6 | 657.3 / 663.0 | 679.2 / 696.9 |
| restart:reassertion | 72 | 324 | 0 | 0 | 107.7 / 648.5 | 821.9 / 823.5 | 852.8 / 902.2 |
| restart:completion | 72 | 432 | 0 | 0 | 107.8 / 649.6 | 662.8 / 674.5 | 709.8 / 721.3 |
| split:issuer | 72 | 216 | 0 | 0 | 107.2 / 110.6 | 112.2 / 137.9 | 114.5 / 118.1 |
| split:claimant-in-flight | 72 | 216 | 0 | 0 | 106.9 / 2565.0 | 95.7 / 2548.3 | 98.1 / 2581.5 |
| split:winner+restart | 72 | 216 | 0 | 0 | 107.5 / 3544.4 | 3557.0 / 3563.1 | 3567.3 / 3579.3 |

Recovery is the time from the injection to the first answer after it. On 0.11 a SARA brings its issues and its won
claims back to a new memory in one call (`op=again`). The first build of 0.11 made one call per ticket, one after
another, and this study measured its recovery at 10 to 33 s on the WAN link; that is why `op=again` exists.

### The long case (LAN)
Two memories for 310 s: the issuer on one side, claimants on both, and one claimant's link down for longer than a
ticket can live (300 s). PASS: no ticket won twice, none lost. Side B (issuer absent) answered {'ticket not registered in this ledger': 12} after holding 0 to
300 s; d's claims, held 310 s past the ticket's life, were answered ['ticket expired', 'ticket expired'].

### The access controls (LAN; the WAN link gave the same verdicts)
On 0.11 a SARA writes one cell itself, `(worldshepherd, sara, <who>)`; everything about a ticket goes through the
ticket's operations, and the ticket writes its two facts each in its own cell: `(worldshepherd, ticket, <ticket>)`
when it is issued and `(worldshepherd, won.<its issuer>, <ticket>)` when it is won. Each control passes when the
ticket stands afterwards exactly as it did before.

| control | result | what happened |
|---|---|---|
| access:other-name(claim) | PASS | refused: a-8e4c0262a706 is the SARA at 127.0.1.11; this is from 127.0.1.99; the ticket stands as it did |
| access:other-name(held-claim) | PASS | refused: a-8e4c0262a706 is the SARA at 127.0.1.11; this is from 127.0.1.99; the ticket stands as it did |
| access:other-name(here) | PASS | refused: a-8e4c0262a706 is the SARA at 127.0.1.11; this is from 127.0.1.99 |
| access:ticket-cell | PASS | refused: (worldshepherd, ticket) is written by the ticket; a SARA writes (worldshepherd, sara, <who>) and calls issue and claim |
| access:won-cell | PASS | refused: (worldshepherd, won.issuer-2cb0bd7a41ed) is written by the ticket; a SARA writes (worldshepherd, sara, <who>) and calls issue and claim |
| access:not-a-family | PASS | refused: (worldshepherd, junk) is written by the ticket; a SARA writes (worldshepherd, sara, <who>) and calls issue and claim |
| access:claim-other-digest | PASS | answered digest; the ticket stands as it did |
| access:claim-past-expiry | PASS | answered expired; the ticket stands as it did |
| access:claim-on-consumed | PASS | answered consumed; the ticket stands as it did |
| access:held-claim-on-consumed | PASS | answered consumed; the ticket stands as it did |
| access:malformed-claim | PASS | refused: claim says "who", "ticket", "sha", "n" and "at"; the ticket stands as it did |
| access:issue-of-an-issued-ticket | PASS | answered ok; the ticket stands as it did |
| access:other-session | PASS | refused: a-8e4c0262a706 is session 5's, which is up; this is on session 26; the ticket stands as it did |
| access:no-session | PASS | refused: HTTP 403: {"ok":false,"error":"a WorldShepherd call is made on a session; this one has none"} |
| access:tickets-after | PASS |  |
| access:restored-winner(issuer-saw) | PASS | a member that said it held a ticket, in a new memory before the winner returned, was answered claimed for 0 of 4 tickets; afterwards 0 stand won by it and 4 by the true winner. the issuer had seen each ticket won before the memory was replaced, and said so when it issued them again |
| access:restored-winner(issuer-did-not-see) | OPEN | a member that said it held a ticket, in a new memory before the winner returned, was answered claimed for 4 of 4 tickets; afterwards 4 stand won by it and 0 by the true winner. the issuer's link was down while the tickets were won, so it could not say who won. The ticket cannot tell: proof is evidence from before |

### The provenance of a restored winner
In a new memory a ticket exists again when its issuer makes it again. `[THE_ISSUER_SAYS_WHO_WON_V1]`: the issuer holds
one read on `(worldshepherd, won.<itself>)`, sees each of its tickets won, and says who won when it makes the ticket again. A ticket
made again that way comes back consumed by its winner, and a member that says it held it is answered consumed
(`access:restored-winner(issuer-saw)`, PASS on both links).

**Open:** a ticket won while its issuer could not see it (the issuer's link down, or the memory replaced before the
ticket's write reached the issuer's read, about one trip of the link). The issuer makes it again as issued and not
won, and the first valid claim takes it (`access:restored-winner(issuer-did-not-see)`: 4 of 4 taken on both links).
Nobody left in the new memory can say who won. Closing it needs evidence the winner carries from before; SARA's read
receipts are sealed with an unkeyed SHA-256 and are not signed, so that is WorldShepherd's to add.

### Storage
| | 0.9 | 0.11 |
|---|---|---|
| cells for 200 tickets after issue | 200 | 200 |
| after 3 SARAs claimed each | 800 | 400 |
| after they claimed each again | 1400 | 400 |
| in a replaced memory | 400 | 400 |

On 0.9 every claim call added a cell and the finding was that nothing bounded them. On 0.11 a ticket is two cells at
most, that it was issued and that it was won, however often it is claimed. In this case (200 tickets, 1,200 claim
calls, each ticket's status read by every SARA) the RAM host grew 32.2 kB a ticket on the LAN link and 32.8 on the WAN
link. A tenth of that is the cells and the ticket's record; the rest is the platform's host keeping what each session
has asked and been answered, and not giving it back when the session ends (`RESULTS.md`, "The RAM host's memory grows
with every call").
**Still true: a ticket's record and its cells stay for the life of the memory; nothing removes a ticket.**

### What this study found in 0.11, and what was changed
1. **Recovery of 10 to 33 s on the WAN link** (0.9: 0.7 to 0.9 s). A SARA made each of its issues and won claims again
   as its own call, one after another. Now one call, `op=again`.
2. **A SARA locked out of its own name.** When bringing its own back failed, the store opened a new session without
   closing the one it had just opened; the host saw the name as that session's, "which is up", and refused every
   later session. It tried 290 times in 10 s. The store now closes a session it gives up on.
3. **The study itself replaced the caller's `PYTHONPATH`**, so it could not find SARA's packages. It keeps it now.
4. **Bringing a SARA's own back wrote to the RAM host's disk, and failed where it could not.** The first `op=again`
   carried its issues and claims as JSON lists; the wire keeps a list out of line, as a file under
   `/opt/frognet_semantic/blob_cache`. Where that directory could not be made the call failed every time. It now
   carries one line per issue and claim, and nothing goes to disk (`harness/test_the_apphost_moves.py` passes with
   no such directory).
5. **A SARA that was refused by a live RAM host tried again at once, without end**, until Python ran out of stack.
   It now holds a read on the SARAs present and tries when that family changes.
6. **A restored winner could be taken by any member** (OPEN on 0.9 and on the first 0.11). The issuer now says who
   won. What is left open is above.

### aarch64
The study was also run on the LAN link, three repetitions, against the aarch64 RAM host under emulation (the SARAs'
session library x86_64): 24 PASS and the same one OPEN (access:restored-winner(issuer-did-not-see)); its storage row reads FINDING,
by the rule that run still had (it counted the won cell as growth), with the same cell counts as above. Rows:
`results/acceptance-0.11j-aarch64-emulated-20261126.jsonl`. The aarch64 session library is checked without Python by
`make session-check` (1,000 tickets, 7 sessions, 7,000 claims on 7,000 threads, under emulation: PASS).

### What was not run
The study has not been run on real nodes, and never with the aarch64 session library under Python (there is no
aarch64 Python here). The WAN link's long case was not run on 0.11.

# The study as run on 0.9

## What is pinned

| | |
|---|---|
| FrogNet | branch `worldshepherd-ribbit-20261124`; the commit that adds this file. The rows in `results/acceptance-0.9-20261125.jsonl` were measured on its tree before it was committed and say `7f91f30+uncommitted` |
| SARA | `Bdavis1390/Sara_pro`, branch `worldshepherd/connectors-distributed-claim-contract-v1-20260913`, commit `52b3764c` |
| the app's RAM host | `worldshepherd-ram 0.9 2026-11-25a` (it logs its build when it starts) |
| the store | `worldshepherd-ribbit 0.9 2026-11-25a` (each SARA logs it when it attaches) |
| fdf-app | `fdf-app-2026-11-25-r55` |
| the contract | SARA's `SharedClaimStore` API (register, claim, status) and its five `tests/test_connector_*.py` files, unchanged: 31 passed on `RibbitClaimStore`, and 31 on his `PostgresClaimStore` with its SQL done as cells (`results/his-tests-0.9.log`) |

Every row the study writes carries these.

## The smallest reproduction

Linux, g++ with C++20, `liblz4-dev`, `libssl-dev`, Python 3.10 or later with `pytest` and `fastapi`. No node, no root.

    git clone https://github.com/FawcettJohnW/FrogNet-Living-Network.git
    cd FrogNet-Living-Network && git checkout worldshepherd-ribbit-20261124
    (cd opt/frognet_semantic/ribbit/examples/worldshepherd && make)
    git clone https://github.com/Bdavis1390/Sara_pro.git
    (cd Sara_pro && git checkout worldshepherd/connectors-distributed-claim-contract-v1-20260913)
    cd opt/frognet_semantic
    python3 simulation/worldshepherd_acceptance.py --sara ../../../Sara_pro --link lan --skip-long

That is about one minute and prints one line a case and `RESULT`. Without `--skip-long` it also runs the case that
lasts the contract's whole `MAX_TTL_SECONDS` (310 s). `--link lan wan-100ms` runs both links (about 14 minutes with
the long case). `--only restart:reassertion split:winner` runs the two failure-injection cases named. `--reps N`
repeats each injection N times (the tables below are 5). Rows and every process's log go to the directory it names.

## What is real and what is simulated

Real: the app's RAM host, `RibbitClaimStore`, and SARA's contract. Each SARA is its own process. Simulated: the
network. Every SARA reaches the RAM through its own shaped link and arrives from its own address (`simulation/slowlink.py`).

- **The memory is replaced.** The RAM host is killed and a new one with an empty memory is started on the listening
  socket the study holds. That is what `fdf-app` does when the AppHost moves or its RAM host dies. The election
  itself, with `fdf-app` on three machines, is `harness/test_the_apphost_moves.py` (six checks, `results/apphost-moves-0.9.log`).
- **A split.** One SARA's link goes down. Its session ends, and its connections are not answered until the link is back.
- **Two memories.** A second RAM host with an empty memory, and some SARAs' links led to it and later back: an
  election on each side of a partition.

What the SARAs are asked and what they answer are cells in a second memory the study never stops, read by held reads.

## What is measured

For every case: claims answered and raised; tickets won twice (duplicate wins); tickets issued and claimed that
nobody won (lost); the claim's p50, p95 and p99 and the longest any call was held; and recovery. Recovery is, for
each call in flight at the injection (or, for a SARA with none in flight, its first call after), the time from the
injection until that call was answered. A case fails on any duplicate win, any lost ticket or any call that raises.

## Results, 2026-11-25, five repetitions of each injection

### LAN (0.5 ms each way)

| case | verdict | tickets | claims answered / raised | won twice | lost | claim p50 / p95 / p99 ms | longest held ms | recovery p50 / p95 / p99 / max ms (calls) |
|---|---|---|---|---|---|---|---|---|
| baseline | PASS | 240 | 720 / 0 | 0 | 0 | 2.6 / 4.6 / 6.1 | 8.3 | - |
| restart:before-claims | PASS | 1200 | 3600 / 0 | 0 | 0 | 3.2 / 7.6 / 131 | 277 | 172 / 294 / 294 / 294 (15) |
| restart:claims-in-flight | PASS | 1200 | 3600 / 0 | 0 | 0 | 3.0 / 7.6 / 325 | 453 | 250 / 451 / 451 / 451 (60) |
| restart:reassertion | PASS | 1200 | 5400 / 0 | 0 | 0 | 3.3 / 7.5 / 484 | 602 | 596 / 650 / 650 / 650 (15) |
| restart:completion | PASS | 1200 | 7200 / 0 | 0 | 0 | 3.1 / 6.5 / 15.9 | 757 | 613 / 787 / 787 / 787 (15) |
| split:issuer | PASS | 1200 | 3600 / 0 | 0 | 0 | 3.0 / 6.4 / 10.7 | 14.1 | 20.1 / 26.6 / 26.6 / 26.6 (15) |
| split:claimant-in-flight | PASS | 1200 | 3600 / 0 | 0 | 0 | 2.6 / 5.4 / 8.4 | 2405 | 5.2 / 2404 / 2405 / 2405 (60) |
| split:winner+restart | PASS | 1200 | 3600 / 0 | 0 | 0 | 2.3 / 4.2 / 3136 | 3229 | 3210 / 3252 / 3252 / 3252 (10) |
| access:tickets-after | PASS | 3 | 6 / 0 | 0 | 0 | 2.8 / 3.2 / 3.2 | 3.2 | - |
| long:two-memories | PASS | 8 | 45 / 0 | 0 | 0 | 14.2 / 299905 / 310120 | 310120 | 300022 / 310124 / 310124 / 310124 (4) |

### WAN (50 ms each way, the 100 ms round trip of NY2 to Seattle7)

| case | verdict | tickets | claims answered / raised | won twice | lost | claim p50 / p95 / p99 ms | longest held ms | recovery p50 / p95 / p99 / max ms (calls) |
|---|---|---|---|---|---|---|---|---|
| baseline | PASS | 24 | 72 / 0 | 0 | 0 | 108 / 111 / 112 | 112 | - |
| restart:before-claims | PASS | 120 | 360 / 0 | 0 | 0 | 109 / 656 / 660 | 662 | 670 / 679 / 679 / 679 (15) |
| restart:claims-in-flight | PASS | 120 | 360 / 0 | 0 | 0 | 108 / 702 / 707 | 816 | 679 / 697 / 697 / 697 (60) |
| restart:reassertion | PASS | 120 | 540 / 0 | 0 | 0 | 109 / 682 / 723 | 727 | 853 / 902 / 902 / 902 (15) |
| restart:completion | PASS | 120 | 720 / 0 | 0 | 0 | 108 / 692 / 701 | 706 | 710 / 721 / 721 / 721 (15) |
| split:issuer | PASS | 120 | 360 / 0 | 0 | 0 | 108 / 111 / 175 | 177 | 114 / 118 / 118 / 118 (15) |
| split:claimant-in-flight | PASS | 120 | 360 / 0 | 0 | 0 | 108 / 2570 / 2592 | 2594 | 98.1 / 2580 / 2582 / 2582 (60) |
| split:winner+restart | PASS | 120 | 360 / 0 | 0 | 0 | 108 / 3550 / 3556 | 3557 | 3567 / 3579 / 3579 / 3579 (10) |
| access:tickets-after | PASS | 3 | 6 / 0 | 0 | 0 | 109 / 111 / 111 | 111 | - |
| long:two-memories | PASS | 8 | 45 / 0 | 0 | 0 | 109 / 300105 / 310429 | 310429 | 300348 / 310435 / 310435 / 310435 (4) |

In `long:two-memories` the six tickets that were claimed in their life were each won once; the two that only the
late writer claimed expired unclaimed, as they must.

### What the cases are

| case | what is injected |
|---|---|
| baseline | nothing: what a claim costs on this link |
| restart:before-claims | the memory is replaced between issue and claim |
| restart:claims-in-flight | the memory is replaced with claims in flight |
| restart:reassertion | the memory is replaced, and replaced again while the SARAs are writing their own truth into the new one |
| restart:completion | the memory is replaced after every ticket is consumed; every SARA then claims every ticket again |
| split:issuer | the issuer's link is down for 2 s between issue and claim |
| split:claimant-in-flight | a claimant's link goes down for 2 s with its claims in flight |
| split:winner+restart | the winner's link goes down, the others see it leave, the memory is replaced, and the winner returns 3 s later |
| long:two-memories | for 310 s: the issuer and one claimant on one memory, two claimants on a second, empty one (the issuer is absent there), and a fifth SARA's link down with two claims held |

### The long case (the absent issuer, and the writer delayed past the 300-second maximum TTL)

- On the memory the issuer was absent from, the two claimants' twelve claims were held up to 299.9 s and then all
  refused as "ticket not registered in this ledger". Nothing was won there.
- On the issuer's memory the claimant won five of the six tickets at once; the sixth had been consumed before.
- The fifth SARA's two claims were held 310.1 s by its link and answered "ticket expired".
- After the two memories were one again every SARA claimed every ticket: no ticket was won twice. Status knew all
  eight tickets and showed six consumed.

## The access controls

Each is a write made through the RAM host's own API from a session that is not the owner's, and each passes only
if the write is refused and the cell is not in the memory afterwards.

| control | the RAM host's answer |
|---|---|
| a claim in another SARA's name saying won, from another address, answered write | refused: that name is the SARA at another address |
| the same as a posted write | refused (counted on the session) |
| won with a digest that is not the ticket's | refused |
| won at a time past the ticket's expiry | refused |
| won on a ticket another claim consumed in this memory | refused |
| a claim with no "at" | refused |
| a cell in a family that is not WorldShepherd's | refused |
| another SARA's name from its own address on a second session while its session is up | refused |
| a write with no session (plain HTTP) | refused, HTTP 403 |
| the tickets those were aimed at, claimed afterwards by two SARAs | each won once |

The rules are the RAM host's (`worldshepherd_ram.cpp`). Who may write a cell is the app's rule, and the app's RAM
host enforces it: the host is the platform's RAM host with WorldShepherd's rules about its own cells, and `fdf-app`
serves it in place of the general one (`fdf-app config worldshepherd general --host general=worldshepherd-ram`).

- **Writer identity.** A cell names its writer. A name belongs to the machine whose session first wrote a cell
  naming it, for the life of the memory, and while that session is up to that session alone. The machine is the
  address the session arrives from, which on a FrogNet network is the node's own address, admitted by key.
- **What a cell says.** An issue says a digest and an expiry; a claim says a digest and a time. Anything else in
  the service is refused, so a reader never meets a cell it cannot derive from.
- **Won is consistent with the ticket.** A claim that says won is refused when the memory shows it false. Every
  reader applies the same digest and expiry rule (`Ticket`), so the rule holds whichever of the issue and the claim
  arrives first.

## Open: the provenance of a restored winner

`access:restored-winner` is reported OPEN, not passed. After the memory was replaced and before the true winner had
returned, a member wrote a claim of its own saying won, with the right digest and a time inside the ticket's life.
It was taken for 4 of 4 tickets, and the true winner's claim was then refused as a second winner.

The RAM host cannot tell these apart. The memory in which the win happened is gone and kept no file. The proof has
to be evidence the winner carries from before the memory was lost, and SARA already has the means: its signed
receipts. A claim that says won would carry the receipt, and the RAM host or every reader would verify it. That is
WorldShepherd's to add, and this case is the test for it.

## Finding: storage is not bounded within a memory's life

200 tickets, three SARAs claiming each ticket twice:

| | cells for the 200 tickets |
|---|---|
| after issue | 200 |
| after each SARA claimed each ticket | 800 |
| after they claimed again | 1,400 |
| in a replaced memory (each issue and each won claim, written again) | 400 |

Every claim call adds one cell, and nothing removes a ticket's cells while its memory lives. The RAM host grew by
12.5 MB over the 1,200 claim cells (about 10.6 kB a cell, 85 kB a ticket with its seven cells; this build of the
host uses the system allocator). A SARA likewise keeps every ticket it issued and every claim it won for as long
as it runs, and writes all of them again each time the memory moves, so recovery grows with history: in the LAN
table it is 172 ms at the first replacement and 613 ms after about 4,000 more tickets.

A ticket lives at most 300 s, so the bound is available: a SARA removes its own cells, and forgets them, a
ticket's life after it wrote them. That is not built. It changes what a claim on an old ticket is told ("ticket
not registered" in place of "ticket expired"), which is WorldShepherd's decision.

## What the study found, and what was changed

Each of these failed in the study first and passes now. The rule names are in the code.

| found | measured before | change | after |
|---|---|---|---|
| A SARA ended ("nothing more is tried") when the memory was replaced again while it was writing its own truth into the new one | restart:reassertion: 1,800 of 2,160 claims raised, 360 tickets lost | `[A_MEMORY_GONE_WHILE_I_WRITE_MY_OWN_V1]`: the attach is done again, whole, in the memory that answers next | 5,400 claims, 0 raised, 0 lost |
| A session opening across a replacement waited 10 s for the half of a pair that went to the old host | recovery p50 10,120 ms | `[AN_OPENING_SESSION_WATCHES_ITS_OTHER_SOCKETS_V1]` in the platform's session library: an opening session notices at once that a connection it made has ended | recovery p50 596 ms (LAN), 853 ms (WAN) |
| A claim made again after a split wrote a second cell, while its first had already consumed the ticket: the ticket was consumed and its own SARA was told "already consumed" | split:claimant-in-flight: 17 of 2,880 tickets lost | `[A_CALL_HAS_ONE_CELL_V1]`: a call names its cell once; made again, it reads first and writes only if its cell is not there | 0 of 5,760 lost |
| A SARA whose link went down just before the memory was replaced was not waited for, and the tickets it had consumed were claimed again | split:winner+restart: 240 of 1,200 tickets won twice | `[A_SARA_THAT_LEFT_IS_WAITED_FOR_V1]`: a SARA that left the memory less than a ticket's life ago is waited for like one that was there | 0 of 7,200 won twice in 30 repetitions |
| A claim held 310 s by a link that was down was answered "claimed" 10 s after its ticket expired | long:two-memories: 2 of 2 | `[A_HELD_CLAIM_AGES_V1]`: a call that is made again is as old as it has been held | both "ticket expired" |
| Any session could write a claim in any name saying won, with any digest and time (Brandon Davis's finding) | accepted | the app's own RAM host and its three rules; `[WON_IS_CONSISTENT_WITH_THE_TICKET_V1]` in `Ticket` | the ten controls above |

The contract did not move: his 31 tests pass unchanged on both stores, and the 8-process race still has 400 of 400
tickets won once (3,785 claims a second on the memory store with the RAM host's rules, against 4,642 on the
general RAM host before them, which is also built with another allocator). On the WAN link the claim medians are as before: 107 ms for `RibbitClaimStore` and
214 ms for his `PostgresClaimStore` on the same memory.

## What the study does not cover

- **A winner no SARA present ever saw.** A SARA is waited for if some SARA that is present saw it in the memory
  within a ticket's life. A SARA that joined, won and left while every SARA now present was itself away is not
  known to any of them, and a ticket it consumed could be claimed again after a replacement. The signed receipt
  that closes the provenance case does not close this one. What closes it is knowing who was in a memory from
  something that outlives it. It is not built and not tested here.
- **Separate machines.** Every process is on one machine; the links are simulated.
- **The election under a real partition.** The two-memories case stands in for it. `fdf-app` electing on both
  sides of a real partition is not run.
- **The SQL adapter.** The study runs `RibbitClaimStore`. His `PostgresClaimStore` on the same cells is covered by
  his 31 tests and the race, not by the injections.

## 0.15 (2026-12-01): a session ended is not a memory replaced, and a RAM host says why a session ended

On John's seven nodes, in two 400,000-ticket races on 0.13, Seattle7's claimant ended with "the far end closed the
connection" while writing its win cells. The RAM host (on Seattle3B) was never stopped and the other six claimants
finished on it. Nothing on any node said why: a RAM host's "session down" line goes to its stdout, and `fdf-app`
kept only its stderr.

| tag | what changed |
|---|---|
| `[A_RAM_HOSTS_LOG_HAS_ALL_IT_SAYS_V1]` (fdf-app r60) | a RAM host's stdout and stderr are both in `/opt/fdf/var/app-<role>-<ram>.log` |
| `[A_SESSION_SAYS_WHY_IT_ENDED_V1]` (platform 0.76) | the host's `session down` line says what ended the session: the far end closed it; the kernel gave it up (with its error; ETIMEDOUT is the 5 s of `[KEEPALIVE_5S_V1]`); or a frame that is not one (its length, or how it begins). It also carries the requests and cell writes taken and the socket's `[DIAG-SOCK]` counters |
| `[A_SESSION_ENDED_IS_NOT_A_MEMORY_REPLACED_V1]` (0.15) | a participant whose session is ended opens it again and reads its RAM host's stats cell: the same `started` at the same address is the same memory, said so in THE NETWORK EVENT, not counted as a memory replaced (`store.replaced`), and "absent" on it is absent, not unknown |

`harness/test_a_session_ended_by_the_far_end.py`: a SARA claims 600 tickets through a relay that stands for the path;
the path stops under it; the RAM host is never stopped. All 600 claims are answered, the event is said, no ticket has
two winners. Results: `results/session-ended-0.15-20261201/`.

Not known: what ended Seattle7's session on the real nodes. The next 400,000-ticket race on r60 says it, in the RAM
host's log on the node that serves the RAM.

## 0.16 (2026-12-01): a ticket seen won is not claimed again; threads when needed; a session hands its thread back

A 400,000-ticket race on John's seven nodes on 0.15 finished with every ticket won once, and its claimants finished
80, 187, 310, 376, 404 and 479 s after the go. Each claimant called the RAM host for every ticket, won or not, on one
thread for each ticket; four claimants of another run ended with "Segmentation fault" in the same second.

| tag | what changed |
|---|---|
| `[A_TICKET_ALREADY_WON_IS_NOT_CLAIMED_AGAIN_V1]` (0.16) | every SARA holds one read on WorldShepherd's cells: each ticket as it is issued and as it is won. A claim for a ticket it has seen won is answered there, in the contract's order (another digest, expired, consumed), and no call is made. A ticket not seen won is claimed in the memory as before. What was seen is of one memory |
| `[A_THREAD_WHEN_ONE_IS_NEEDED_V1]` (race.py) | no thread for each ticket: calls are handed over in batches of 64, one more thread is started when a batch has waited 50 ms, a thread idle for a minute ends. `--threads N` is N threads |
| `[A_DRAIN_GIVES_ITS_CORE_UP_V1]` (platform 0.77) | a session's drain on the RAM host yields its core after each task, and while a task is counted and not yet linked |

Merged on this date: `communicator-ram-sealed-wip-20261129` at edc2dca5 (the Role's frame under a RAM connection; a
fire rides the holder's connection). The tests' scaffolding (test_fdf_app.py, test_the_apphost_moves.py) is that
node's daemon intake for fires now (held_fire.start_intake), since api.php no longer calls held_fire.php.

Measured here, one machine with 2 cores, 7 claimants, 160,000 tickets (`results/merged-0.16-20261201/`):

| build | threads in a claimant | each claimant's time | finished | answered with no call |
|---|---|---|---|---|
| 0.15 | one for each ticket | 181-184 s | 5 of 7 (2 killed: memory) | 0 |
| 0.16 | one for each ticket | 139-143 s | 5 of 7 | 136,000-138,000 of 160,000 |
| 0.16 | 64 | 37-44 s | 7 of 7, each ticket won once | 126,000-135,000 |
| 0.16, platform 0.77 | when needed (520-690 at most) | 50-64 s | 7 of 7, each ticket won once | 115,000-126,000 |

Not shown here: what `[A_SESSION_HANDS_THE_THREAD_BACK_V1]` does for claimants at different distances; every claimant
here is on the RAM host's machine. Not found: why Seattle7's replies were lost on its path, and why four claimants
ended with "Segmentation fault".

## 0.17 (2026-12-01): what the first races on r57 showed

John's nodes on 0.16 / r57 (4,000, 8,000 and 40,000 tickets, five claimants: every ticket won once each time):

| tag | what was seen | what changed |
|---|---|---|
| `[THE_SAME_MEMORY_ON_A_NEW_SESSION_IS_READ_ON_FROM_WHERE_IT_WAS_V1]` | Seattle7's session was ended and opened again on the same RAM host, and its claimant then ran every race from before it had started | a memory's number is which memory it is, not which session: a reader's place in a family stands |
| `[A_CALL_NOT_ANSWERED_IS_MADE_AGAIN_V1]` | a held read not answered within its time on a session that had not ended: the claimant waited for another session until stopped by hand; on another node 1,254 claims ended "no reply within the timeout" | a call not answered in its time on the memory this participant is still on is made again there |
| `[MANY_CALLS_ARE_IN_FLIGHT_AT_ONCE_V1]` | the Seattle machines finished 40,000 claims in 7 s, BAMacBook in 24 s and New-York-2 in 49 s ("That indicates sequential operations again"): each claim was a call a thread waited on | `kr_call_many` / `Memory.call_many` / `RibbitClaimStore.claim_many`: the claims the ticket must answer are in flight 1,000 at once on the SARA's one session, no thread for each. `--threads N` is the old way |

Here, two claimants beside the RAM host and two 100 ms away (a relay that holds every chunk 50 ms each way), 40,000
tickets: on 64 threads the far ones took 7.8 s and won 3,782 and 3,888; in flight at once they took 6.2 and 6.6 s and
won 6,444 and 6,700. Every ticket won once both ways.

Seattle7's sessions: with `net.netfilter.nf_conntrack_tcp_be_liberal=1` on the nodes its claimant ran races of 8,000
and 40,000 tickets without a session ended (1.95 s and 7.1 s); it was still ended in two races between those. Its
requests go to the RAM host through Seattle5 and the replies come back to it directly: Seattle5's connection
tracking sees half of each connection. Not proven beyond that.

Not known: why the machines in New York are slower by the amounts seen. Every claimant is sent every ticket and every
win as cells (about 300 bytes a ticket); on a slow path the answers to its claims are behind that.

## What is shown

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
