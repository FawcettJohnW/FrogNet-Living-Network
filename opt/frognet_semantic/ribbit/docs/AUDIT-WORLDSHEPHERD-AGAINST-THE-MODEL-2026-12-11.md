# Audit: WorldShepherd as a Ribbit program

11 December 2026, second pass. Tree: branch `worldshepherd-ribbit-20261124` at 4f88cc9 (WorldShepherd 0.37,
ribbit-platform 0.81).

## What this is, and what the first pass got wrong

The first pass (`AUDIT-LOCKLESS-MEMORY-2026-12-11.md`) audited the C++ under the memory the way any lock-free
library is audited: frees, orders of compare-and-swap, counters. It did not ask the question the model asks. Its
finding F3 ("two threads landing on one row") proposed making the memory tolerate two writers of one cell. Under the
model that is backwards: a cell has one owner, and where two threads write one cell the owner is wrong, not the
memory (`PROGRAMMING-RIBBIT-BEST-PRACTICES.md` 3b: "If two participants are writing the same cell, the address is
wrong, not the arbitration"). F3's proposed fix is withdrawn. F1, F2 and F7 of that pass are defects in the memory's
implementation that were run or read as stated there, and they stand.

This pass audits WorldShepherd, the Role and its programs, against the model in `AI_READ_FIRST.md`,
`PROGRAMMING-RIBBIT-BEST-PRACTICES.md`, `CONVERTING-TO-RIBBIT.md` and the rulings recorded in the Role's
`ARCHITECTURAL-HISTORY.md`. The test is the one the model gives: if this were one multithreaded lockless program on
one machine, whose shared memory is addressed by tuple, would it be written this way?

The questions asked of every part:

1. Each tuple has one owner, and only the owner writes it.
2. A contested truth is an object that decides with one compare-and-swap and then writes its own space.
3. A write is made once and is not answered, confirmed or made again to be noticed.
4. A reader holds a read on a family and decides from what it holds. Nothing is fetched to decide, and no
   participant waits for another to say it is done.
5. No lock, no condition variable, no private wait, no timer standing in for an event.
6. What can be read from the memory is not kept beside it; what a participant owns is kept outside the RAM and said
   again in a memory that replaces the one it was on.

Read: `worldshepherd_ram.cpp`, `ribbit_job.py`, `harness/job_run.py`, `lib/ribbit.py`, and in
`ribbit_claim_store.py` and `harness/race.py` every thread, lock, condition, event, sleep and wait and the code
around each. Not read line by line: the rest of `ribbit_claim_store.py` (931 lines) and `race.py` (680 lines).

## The tuples and who writes each

| tuple | owner | written by, in the code | one writer |
|---|---|---|---|
| `(worldshepherd, sara, <who>)` | the SARA | its session | yes |
| `(worldshepherd, created.<who>, <ticket>)` | the creator | its session; `op=saw` on its session | yes |
| `(worldshepherd, unassigned, <ticket>)` | the ticket | the call that made its issue; removed through `cell_`, one exchange | yes |
| `(ticketmanager, <winner>, <ticket>)` | the ticket | the call that won `won_` | yes, except W2 |
| `(worldshepherd, job, <id>)` | the job | every asker that reads it absent; removed by a read and a removal by id | **no: W1** |
| `(provider, <adapter>, <tag>)` | the adapter | its session, enforced by `refuse_cell` | yes |
| `(jobmanager, value, <id>)` | the job | the thread that won `value_` | yes |
| `(ws.jobrun, ...)`, `(ws.race, ...)` | each test program | its own session | yes |

## Findings

### W1. The job's tuple has no one writer, and the job decides by reading its own cell (mine, 0.34)

`worldshepherd_ram.cpp`, `Job::to_be_produced` (line 589 to 596) and `Job::not_to_be_produced` (line 597 to 599).

Every call of `op=job` that finds no value reads `(worldshepherd, job, <id>)`, and writes it if the read came back
empty. Two holders asking one job at once are two threads that both read it absent and both write it. Its removal
is a read of the same cell followed by a removal by the id the read returned. This is a read-modify-write on a
shared cell done by whichever thread is passing: the contested variable the model says does not exist. The first
pass showed its two consequences in the memory (two writes of one row out of order; a removal that hits another
job's tuple), and both are consequences of this.

I wrote it this way in 0.34 to keep no flag in the job about what it had done. That misread the rule. The ticket,
in the same file, does it correctly: the call that wins the compare-and-swap that makes the fact writes the fact's
cell, once, and the ticket keeps the id that write returned in one word (`cell_`) so that whoever removes it does so
by one exchange (`tell_issued`, `not_unassigned`).

Fix: the job does what the ticket does. The call that wins `is_` writes the job's tuple. One word holds the tuple's
id; it is taken by one compare-and-swap by whoever writes the tuple (again, under the drop policy) and by one
exchange by whoever removes it.

### W2. A complete run said before the job is asked is thrown away, so an adapter has to write the same value again to be heard (mine)

`worldshepherd_ram.cpp`, `Job::told` line 571 (`if (!is) return`), and the contract in `JOB-INTERFACE.md` ("a run
said before the job is asked in that memory is said to nobody").

The jobs' read is given an adapter's tuple once. If no holder has asked for that job in this memory yet, the cell
is dropped and never read again. The value is in the memory, in the adapter's own space, and the job does not have
it. The adapter is then required to write the unchanged tuple a second time when it reads the job's tuple. A write
made again so that somebody notices is a message.

It also contradicts the rule for a memory that replaces another: a participant says its own again first, then looks
for the others. An adapter that does that says every run it knows before any holder has asked, and all of it is
dropped. `harness/job_run.py` passes only because its adapter does not say its own again in a new memory; it waits
for each job tuple and answers it (line 168 to 172).

Fix: the job is made by whichever comes first, a holder's ask or an adapter's word under its tag, and holds two
words, each set once: its identity and the complete run it was told. Its value is there when both are. An adapter
says a run once, in each memory, whenever it likes.

### W3. The adapter's every write waits for an answer (mine)

`ribbit_job.py`, `Adapter.says` line 198 (`write_landed`).

`lib/ribbit.py` says of `write_landed`: "Only for a program about to end its session ... everything else posts."
The adapter uses it for every tuple, one answered write a job, so that a refused tuple raises where it was written.
A write is not answered. A refusal is what the session reports (`Memory.refused()`).

Fix: `write`. The adapter reads refusals from its session.

### W4. A ticket's tuple, the thing that says "there is a ticket", is written before the ticket can be taken

`worldshepherd_ram.cpp`, `Ticket::tell_issued` line 343 to 345.

The tuple in `(worldshepherd, unassigned)` is the visibility marker: claimants hold a read on it and then ask for
the next ticket. It is written first and the ticket is put where `op=next` takes it second. The model's rule is
that the marker is the last write. A claimant woken by the tuple that asks before the ticket is in place is told
there is none, and nothing else is written for that ticket. The comment on `Unassigned` describes the right order;
the code has the other.

Fix: put the ticket in place, then write the tuple. The last line of `tell_issued` already covers a ticket won
between the two.

### W5. The claim store synchronizes its own threads by asking the RAM host a question and waiting on a condition

`ribbit_claim_store.py`: `holds` (line 768 to 780), `_count_what_it_said_again` (line 724 to 737),
`won_of_mine_as_read` (line 822 to 836), `won_of_mine` (line 815 to 820), and `memory.replaced.wait()` at line 450
and 472.

A SARA runs at least three threads that each hold a read (`_hold_the_saras`, `_read_a_family` on its granted
tuples, `_leave_when_the_ram_is_elsewhere`, and a fourth for a creator), and they share state behind two
conditions, three locks and an event a memory. To learn whether its own reading thread has caught up, a calling
thread asks the RAM host for the family's newest id (`m.newest`) and waits on a condition until the reading thread
reports an id at least that large, asking again every 30 s. That is a question put to the host to coordinate two
threads of one program, a private wait, and a timer.

This construct has hung before. On 5 December a controller waited for a count that was never reached ("It seems to
be hung"), and the fix was made in that one function (`won_of_mine_as_read`). The same construct is still in
`holds`, which a claimant calls at the end of every run before it writes its result, and in
`_count_what_it_said_again`. `won_of_mine` and both `memory.replaced.wait()` have no bound and say nothing. These
are the places a claimant can stop without a word, which is what Seattle5 did on 11 December. The lines added in
0.37 cover `holds`, `_count_what_it_said_again` and `wait_for_something`; they do not cover the other three.

Under the model none of these waits exists. What a claimant holds is what its granted tuples have said so far. Its
result is its own truth, written when its run ends and written again if a grant arrives after. One thread holds the
program's reads (the trigger rule: "one thread waits for all triggers"), each slot has one writer, and readers take
a snapshot.

Fix: this is a rewrite of the participant's inside, not a patch to each wait. The contract and Brandon's tests do
not change.

### W6. The race's controller holds its verdict until every claimant has reported

`harness/race.py`, the controller: "every ticket created; waiting for N result(s)", and only then "its own tickets
say ... won, each once".

The verdict is what the creator has read on its own granted tuples (`[THE_VERDICT_IS_WHAT_THE_CREATOR_HAS_READ_V1]`).
The claimants' results carry their timings. In the run of 11 December four claimants had reported and the
controller never read its own tickets, because the fifth had not. One participant is waiting for another to say it
is done before deciding something it can read for itself.

Fix: the verdict is given when the controller's own read says every ticket is granted. A claimant's timings are in
the line when its result is there and said to be missing when it is not.

### W7. The job run's holder asks its jobs one call at a time (mine, 0.37)

`harness/job_run.py`, `holder` line 118 to 121.

Each job is asked, answered, and then the next is asked. 5,000 jobs were asked in 2.196 s of a 2.366 s run. The
session carries many calls in flight (`call_many`), and the ticket race registers that way. The adapter also opens a
second session and a second thread only to read the controller's "end" (line 155 to 165), where one read on the
service would carry both.

### W8. Locks on the paths of the RAM host

- `worldshepherd_ram.cpp` line 555 and 583: each job writes two lines to stderr through `said()`, which is the C
  library's lock and a system call, once when it is first asked and once when it has its value (mine). The ticket
  says one line a second, by whichever call notices (`count()`).
- `ram_host.cpp` line 451 (`ST_MU`) and line 399 (`FAM_MU`): when a second has passed, every thread then in an
  operation builds the stats cell and takes both. The stats cell has one writer because of that mutex; one
  compare-and-swap on the time would give it one writer without it.

### W9. A session's rows go while its own queued calls can still write

`ram_host.cpp` line 1499 to 1514 and `drain_in_order` line 942 to 958. Unchanged from the first pass (F5): a row
written by a call that runs after its session's rows were removed belongs to a participant that is no longer
there, and nothing removes it. The model's lifetime rule is that a session's facts stop being live when the session
ends.

## Added on 12 December: the rest read, and what 0.38 changes

After the first version of this page the rest of `ribbit_claim_store.py` was read line by line (every method), and
`harness/race.py`'s claimant and controller. Three more findings, and the state of each of the nine above.

### W10. A SARA read back from a new memory everything it had just said there, and said nothing of a race until it had

`ribbit_claim_store.py`, `_read_a_family` (a memory come to after another is read from its beginning),
`_count_what_it_said_again`, `holds`.

In a memory that replaces the one it was on, a SARA says the tickets it holds again, 1,000 to a call. Its read on
its own granted tuples then began at the family's beginning, so it was given every one of them back, and `holds`,
which a claimant calls before it writes its result, waited for that read to reach the newest. The count that
John's ruling of 4 December allows ("check the count of the family") was done by reading every tuple. Each
`op=again` call already answers how many of its tickets are that SARA's there, and those answers were thrown away.

Measured here: three claimants holding about 150,000 tickets each from the race before, the RAM moved, a
6,000-ticket race. On 0.37 the results arrived 5 to 6 s after the last ticket was created. On John's nodes on 11
December Seattle5 held 784,683. This is the measured cause of a claimant being silent after a race that follows a
move; whether it is all of what Seattle5 did is not shown, because its record file was not read.

### W11. The jobs' one read was hooked by the first `op=job`, from what was written after (mine)

`worldshepherd_ram.cpp`, `JobsRead`. Everything an adapter said before the first ask in a memory was never read.
Found when the RAM-as-a-service test's step 10 stopped: an adapter said its own again in a new memory before any
holder had asked there.

### W12. Nothing a ticket leaves behind is ever let go, in the RAM host or in the SARA that created it

`worldshepherd_ram.cpp`: `Table` ("never moved or freed"), every `Ticket`, `Issue`, `Claim` and the rows of its
tuples. `ribbit_claim_store.py`: `_mine[("issue", ticket)]`, `_won_ever` and `_seen` for every ticket a SARA ever
created (only its copies of tickets it holds are let go, `_keeps`).

A ticket is a single-use permission that lasts at most five minutes. A policy engine that issues one for each
action issues them for as long as it runs. Both the RAM host and the creating SARA grow by every ticket ever
issued. The races end and the memory is replaced, so they do not show it. Not measured per ticket. Not changed in
0.38: what a ticket past its life answers ("expired" today; "absent" if it is gone) is Brandon's contract.

### The private waits: three hangs of one kind

The construct of W5 has stopped a run three times: 4 December, Seattle3B, two threads keeping copies (`_keeps`,
fixed with a lock); 5 December, a controller waiting for a count (`won_of_mine_as_read`, fixed in that function);
11 December, Seattle5 (`holds`, W10). Each fix was made where it showed. The cause is the same each time: several
threads inside one participant sharing state and waiting on each other.

### State of each finding

| | finding | 0.38 |
|---|---|---|
| W1 | the job's tuple has no one writer | fixed: the job holds its tuple's id in one word, as the ticket does |
| W2 | a run said before the job is asked is thrown away | fixed: the job is made by what comes first and keeps its run |
| W3 | the adapter's every write waits for an answer | fixed: posted; the adapter keeps its own and says it again first |
| W4 | a ticket's tuple is written before the ticket can be taken | fixed: the tuple is the last write |
| W5 | the claim store's threads wait on each other | fixed in 0.39: no condition and no lock in the store; each piece of state has one writing thread; how far the creator's read has got is its own cell, `(sara, <who>, read.ticketmanager)`; `holds()` waits for nothing. In 0.40 nothing in a call waits for a RAM either: a call made when the RAM is not available fails at once (`RamNotAvailable`), and the program holds a read for the RAM and makes its call (John, 12 Dec 2026: "If the ram is not available the service fails. It does not wait.") |
| W6 | the controller holds its verdict for every claimant's report | not changed |
| W7 | the job run's holder asks one call at a time | fixed: `ribbit_job.Jobs` asks all at once and holds one read. 5,000 jobs, three holders: 1,744 jobs a second on 0.37, 4,136 on 0.38 |
| W8 | locks on the RAM host's paths | the job's two stderr lines are gone; `ST_MU` and `FAM_MU` not changed |
| W9 | a session's rows go while its queued calls can still write | not changed (platform) |
| W10 | what a SARA said again was read back | fixed: results in the same second as the last ticket, where 0.37 took 5 to 6 s |
| W11 | the jobs' read hooked late | fixed: hooked when the host starts, at the family's beginning |
| W12 | nothing a ticket leaves is let go | not changed |

From the first pass, in the memory itself and not changed: F1 (a log reader handed a freed value), F2 (`match` gives
a landing cell another cell's id; the job no longer uses it), F7 (a family's log holds 2^32 writes).

Checks run on 0.38: the job's test 13 of 13; Brandon's 31 tests and the 400-ticket race; the RAM-as-a-service test
11 of 11, including the job run with the RAM host killed and the two races with the RAM moved between; the five
one-rule tests for a session ending or a memory moving; the acceptance study on a LAN link (PASS, with the one
control it has always left to read); `simulation/role_port_tier.py` 24 of 24 on its second run. On its first run
that tier's check 2 failed once: a read held from Seattle5 on `(units, order, one)` was given nothing in 30 s though
the write was made. It did not repeat and its cause was not found. `simulation/run_all.py` was not run whole.

## What was checked and is as the model says

- The ticket: one object, its issue, its winner and its held claims each one compare-and-swap; it writes only its
  own space, after it has decided; its kind (issued here, brought from an earlier memory) is its behaviour.
- `op=next`: one call, the next ticket or none; claimants hold one read on the tickets' family and never scan.
- The jobs' one read on the generic family `(provider)`, the cell carrying the instance; the job's value written
  once by the thread that won it; the holder's one read on `(jobmanager, value)`.
- Who may write what is the Role's RAM host's (`refuse_cell`, `owns`), decided by one compare-and-swap on a name's
  session.
- A held read that is an object fires on a thread and releases the writer; the writer does not learn who reads.
- The test programs of the job run keep what they wrote outside the RAM and write it again in a new memory
  (`Mine`), and find each other only through the memory.
- A call not answered in its time is made again after a pause (`[SLOW_IS_NOT_GONE_V1]`), as ruled on 3 December.
