# Audit: is anything message-based hiding under the memory? (build 0.23, 3 December 2026)

John, 24 November 2026: "Review the memory-based code and make sure it isn't hiding message-based shit under the
covers. No races. No locks. No copying shit around. All of it."

This is that review, done again on the code as it is now: `worldshepherd_ram.cpp`, `ribbit_claim_store.py`,
`ticket_sql.py` and `harness/race.py`, searched for every lock, condition, event, queue, sleep, wait and kept copy,
and each one read. The test for each: if this were a multithreaded program on one machine, would it be written this
way? What the first audit found in the earliest versions is in `ARCHITECTURAL-HISTORY.md`, entry 2.

## The RAM host (`worldshepherd_ram.cpp`)

No mutex, no lock, no condition variable, no queue of callers, no sleep, no deferred answer. A ticket's creation and
its winner are each set once by one compare-and-swap. The list of unassigned tickets is appended to and taken from
with compare-and-swap. Nothing is searched for but a ticket by its id.

## What is a call that is answered, and why it is there

Three things are calls to the RAM host that the caller waits on: creating a ticket (`op=issue`), being given the
next one (`op=next`), and claiming one by name (`op=claim`). This is by John's ruling of 2 December 2026: "A request
for a ticket is an API call to the RAM manager", and "Have an API that gives you the next available ticket, or
NULL." The ticket is an object and these are its methods. Nothing else in the Role asks anything of anybody:

- A claimant learns there is work from a held read, not from a message sent to it.
- The winner and the creator learn of a grant by reading the ticket's own tuple.
- `status` is asked of the ticket (`op=status`).
- The race's controller and claimants coordinate only through tuples each writes in its own name (`can`, `go`,
  `ready`, `result`), read by held reads.

## Everything found in the store (`ribbit_claim_store.py`)

| what | where | what it is |
|---|---|---|
| `threading.Lock` `_creator` | taken once, never released | starts the creator's one read the first time this process creates a ticket. Nothing waits on it |
| `threading.Condition` `_read_to`, `_granted_read` | `won_of_mine`, `holds` | a thread of this process waiting until this process's own held read has taken in what was written. No other participant is waited for |
| `threading.Event` `memory.replaced` | `_in_the_memory` | a call waiting for this process to be attached to the next memory |
| `time.sleep(0.25)` before attaching again | `_hold_the_saras` | John's ruling of 3 December: "pause a quarter second and try again" |
| `time.sleep(pause)`, 0.25 s doubling to 8 s | `_in_the_memory` | the same ruling: a call unanswered on a live session is slow, and the sender backs off |
| a call made again | `_in_the_memory` | the same ruling. A registration made again in another memory says so and is not a new ticket |
| `_mine`, `_kept` | the tickets this process holds | its own truth, kept to say again when the memory is replaced; let go ten minutes after a ticket's expiry |
| `_seen` | who this creator saw granted each of its tickets | its own truth, said in its own tuple when the memory is replaced |
| `_cells`, `_says` | this process's own tuples | written again in a new memory |

There is no lock around a read-then-write, no queue, and no copy of another participant's truth used to answer a
claim.

## Found and left as it is

- **`ticket_sql.py`, `_stood` (a thread-local).** Brandon's `PostgresClaimStore` makes an `UPDATE` and, when it changes
  no row, a second `SELECT` to say why. The shim keeps how the ticket stood when the claim was refused and gives it
  to that thread's next statement, so the reason matches the verdict. It is a copy held between two statements. It
  exists only in the shim that runs his store unmodified; `RibbitClaimStore` gets the verdict and the reason in one
  answer. Its build line still says 0.11.
- **`harness/race.py`, `SILENT_S` (10 s).** The controller stops waiting for a claimant that is present and has said
  nothing 10 s after the last one that spoke. That is a timer, in the test harness. A program that has stopped writes
  nothing, so there is no event to wait for.
- **Each machine reasserts its capability tuple once a minute** (platform, `fdf-app`). A timer, by John's ruling of
  3 December 2026, for the same reason.

## Not covered

The platform under the Role (`ram_host.cpp`, `frogram.cpp`, `fdf-app`) was not audited here.
