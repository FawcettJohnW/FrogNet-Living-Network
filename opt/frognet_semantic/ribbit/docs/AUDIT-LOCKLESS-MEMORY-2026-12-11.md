# Audit: the RAM host as a lockless multithreaded program over tuple-addressable memory

11 to 12 December 2026. Tree: branch `worldshepherd-ribbit-20261124` at ac3bd7e (ribbit-platform 0.81, WorldShepherd 0.37).

**Read `AUDIT-WORLDSHEPHERD-AGAINST-THE-MODEL-2026-12-11.md` first.** This pass audited the C++ under the memory as a lock-free
library and did not audit against the model. F3's proposed fix (make the memory tolerate two writers of one cell) is
withdrawn there: where two threads write one cell the owner is wrong. F1, F2 and F7 stand.

## What was audited

Read line by line:

- `ribbit/cpp/include/ram_memory.hpp`: the memory (rows, family logs, chunks, hooks, held reads, session lists).
- `ribbit/cpp/include/lf/ebr.hpp`, `ribbit/cpp/src/lf_ebr.cpp`: epoch reclamation.
- `ribbit/cpp/include/lf/primitives.hpp`: the wait word.
- `ribbit/examples/worldshepherd/worldshepherd_ram.cpp`: the ticket, the job, the jobs' one read.
- In `ribbit/cpp/src/ram_host.cpp`, only what decides which thread writes: the pool's ring, a session's order, the
  call into a Role's operation, the stats cell, the end of a session.

Not audited: the wire engine and codecs, `lf/lfmap.hpp`, the proxy and daemon, and the Python clients
(`ribbit_claim_store.py`, `ribbit_job.py`, `harness/*.py`), which use Python threads and conditions.

Each finding says whether it was run or only read. The three that were run are in `ribbit/cpp/tests/audit_memory.cpp`:

    cd opt/frognet_semantic/ribbit/cpp
    g++ -std=c++20 -O2 -pthread -Iinclude tests/audit_memory.cpp src/lf_ebr.cpp -o /tmp/audit_memory
    /tmp/audit_memory freed; /tmp/audit_memory wrong-row; /tmp/audit_memory two-writers
    g++ -std=c++20 -O1 -g -fsanitize=address -pthread -Iinclude tests/audit_memory.cpp src/lf_ebr.cpp -o /tmp/audit_memory_asan
    /tmp/audit_memory_asan freed

Each run is 5 s on two cores and exits 1 when it shows its finding.

## Findings, worst first

### F1. A reader of a family's log can be handed a row value that was already freed (run; crashes)

Fixed 23 Dec 2026 as below, `[A_READER_IS_GIVEN_NO_VALUE_LET_GO_V1]`.

`ram_memory.hpp`, `read_log` (line 559 to 564) and `land` (line 583 to 586).

A log slot keeps a pointer to the value written there. `read_log` passes a slot over when the row's current value has
a larger id (`cur->vid > id`). While a write is landing, its value is the row's current value and its id is still 0,
so that test is false and the reader is handed the slot's own value. `land` keeps the value it replaced alive until
the new one has its places, so this is safe for the slot of the value just replaced. It is not safe for an older
slot of the same row: that value was retired at the write before, and may be freed.

One writer, one row, rewritten; a reader that reads the family's log from behind. No rule is broken by either.

Run: `audit_memory freed` ends with a segmentation fault. Under the address sanitizer:
`heap-use-after-free ... ramm::Memory::cell ram_memory.hpp:486 ... ramm::Memory::read_log`, freed by
`ebr::retire<ramm::RowVal>`.

Who meets it in a RAM host: any read past an id (a follower, a held read, `Memory::read` on a cursor) that passes a
slot at least two writes old of a row that is being written at that instant. Rows written again and again are the
stats cell, each SARA's presence cell, and the adapters' tuples.

Fix: a slot is given to a reader only when its value is the row's current value, or the current value is still
landing and the slot's value is the one it replaced. `RowVal` gets one more word, the pointer it replaced (compared,
never followed). This also fixes F3.

### F2. `match()` gives a cell that is still landing an id that belongs to another cell, and `remove()` by that id removes the other cell (run)

`ram_memory.hpp`, `match` line 361 (`id ? id : prefix(...)`) and line 380 (`id && id <= h0 ? id : h0`); `remove`
line 333 to 345.

A cell read by its name, or as part of its family's state, whose write has not reached its log yet is given the
log's filled prefix as its id. That number is the id of the newest write in the family, which is some other cell.
`remove(s, v, id)` finds the slot by the id and removes whatever cell is current there.

Run: `audit_memory wrong-row`. One thread rewrites cell a, one rewrites cell b and reads it back each time, one reads
cell a by name and removes by the id it was given. Cell b, which nothing removes, was not there 1,616 times in
1,880,461 writes.

Where the product does this: `worldshepherd_ram.cpp`, `Job::not_to_be_produced` (line 597 to 599), which I wrote in
0.34. When a job's value arrives while another asker's write of the same job tuple is landing, it removes the tuple
of the job written most recently in `(worldshepherd, job)`. That job is then not listed for the adapters, has no
value, and stays that way until it is asked again. The ticket does it correctly: it keeps the id its own write
returned (`cell_`, `not_unassigned`).

Fix: `match()` gives a cell whose write is landing no id that can be used to address it (0), and the memory gets a
removal by name, `remove(s, v, instance)`, which is one compare-and-swap on that row. The job uses it.

### F3. Two threads landing on one row: the log's order is not the row's order (run)

`ram_memory.hpp`, `land` (line 577 to 584).

The row is won by a compare-and-swap, and then each winner takes its place in the logs. Two threads can win in one
order and reach the log in the other. A reader that follows the family is then given the older value last. The older
value's slots are also never passed (the replacer found no chunk recorded yet), so their chunks never retire.

The header says a row has one writer. That holds for a session's own rows written in its order. It does not hold in
these places:

- `Job::to_be_produced`: every asker that finds no job tuple writes it. Two holders asking one job at once are two
  threads on one row (0.36 and 0.37; mine).
- `Ticket::its_creator_saw` writes `{}` into another SARA's granted tuple while that SARA's win may be landing.
- A session's row removed by `gone_with` or `reap` on one thread while it is written on another (F5).
- A call whose body arrives on the data socket is run on the pool, not in its session's order
  (`ram_host.cpp` line 1127 to 1136), so one session can be writing on two threads.

Run: `audit_memory two-writers`. Two threads write one row 50 times each; in 114 of 27,467 rounds the last value a
follower is given is not the row's value.

Fix: the rule of F1 makes the log's reader independent of the order the two reached the log. The chunk count needs
the replacer to pass the replaced value's slots after that value has them (the replaced value's writer does it
itself when it finds it is no longer current).

### F4. A ticket's tuple is written before the ticket can be taken, so the trigger can come first and be the only one (read, not run)

`worldshepherd_ram.cpp`, `Ticket::tell_issued` (line 343 to 345) and `Unassigned::take` (line 240 to 247).

The comment on `Unassigned` says a taker that meets a place not yet filled is told there is none, and the ticket's
tuple, written after, brings it back. The code writes the tuple first and fills the place second. A claimant woken
by the tuple that asks before the place is filled is told there is none, and no write follows for that ticket. In a
race the next ticket's tuple or the controller's "all created" wakes it. A single ticket issued alone can sit
unassigned with a claimant holding a read until something else is written in WorldShepherd's service.

Fix: fill the place, then write the tuple. The last line of `tell_issued` already covers a ticket won between the
two.

### F5. A session's rows are removed while its own queued calls can still write (read, not run)

`ram_host.cpp`, the end of `serve` (line 1499 to 1514) and `drain_in_order` (line 942 to 958).

When a session's socket ends, `gone_with` runs on the thread that served the socket. The calls of that session still
queued in its order, parked on the pool, or running are not waited for and not dropped: the host's own line counts
them ("queued tasks"). A write one of them makes afterwards is a row written for a session that has already gone,
so nothing ever removes it. A write made at the same moment is the two-thread case of F3.

Fix: the removal is the last task in the session's own order, after its parked calls have ended.

### F6. A held read that is an object can never be destroyed safely (read, not run)

`ram_memory.hpp`, `HookList::add` (line 213), `HookList::fire` (line 221 to 223), `Memory::unhook` (line 462).

`unhook` marks the hook dead and leaves its `HeldRead*` in it. A hook taken again is marked live first and given its
new pointers second, so a write in between calls `fire()` on the previous owner's object. A write that read the
hook as live just before `unhook` also calls it. Nothing destroys a `HeldRead` today (the jobs' read is made once
and kept, and the test never frees its objects), so nothing fails now. The header's sentence "unhook it before it
goes" promises more than the code gives.

Fix: a hook has three states (free, being set, live) and is fired only when live; `unhook` clears the pointer; the
object is let go through epoch reclamation, since every `fire()` runs inside a writer's epoch.

### F7. A family's log holds 2^32 writes and then its writers never return (read, not run)

`ram_memory.hpp`, `chunk` (line 490 to 505), `append` (line 508 to 527).

A slot's number is addressed by 32 bits (four levels of 256). Slot 2^32 addresses slot 0's chunk again, which is
retired or full, and `append` goes on to the next slot for ever. A service's log takes every write of every family
in it. WorldShepherd's service takes at least two slots a ticket, so a 1,000,000-ticket race is over 2,000,000
slots and the log is full after about 2,000 such races in one memory.

Fix: the directory's top level is a list of 2^32-slot spans, added as they are needed.

### F8. Each job writes two lines to stderr under the C library's lock (read; mine)

`worldshepherd_ram.cpp`, `Job::asked` (line 555) and `Job::told` (line 583), through `said()` (line 109 to 112).

Every job says one line when it is first asked and one when it has its value: `fprintf` and `fflush` on stderr, which
is a lock every thread shares and a system call, on the path of every job. 100,000 jobs are 200,000 lines. The
ticket's `count()` says one line a second, by whichever call notices. The jobs should do the same.

### F9. Smaller

- `Memory::hook` and `Memory::hold` (line 453, 461) make the hook live and then count the reader. A write in between
  into a family set to drop or error sees no reader and is not written, though a read is on it. Count first.
- `append` (line 526): a writer that loses a slot takes its count back and does not check whether the chunk can now
  retire. A chunk can be left that never retires. One chunk, no wrong answer.
- A variable is in the table before it is in its service's list (`variable`, line 641 to 648). A second writer can
  find it and write in that gap, and a read of the service's state at that instant misses the write and goes on past
  it. The same for a row and its variable's list when two threads create one row.
- `families_read` (`ram_host.cpp` line 414 to 431) sets every family to no policy and then sets each again. A write in
  between is written under no policy.
- `stats_changed` (`ram_host.cpp` line 457 to 463): when a second has passed, every thread then in a call builds the
  whole stats cell (which opens `/proc/self/statm`) and waits on `ST_MU` and `FAM_MU`. It is once a second, and it
  is two mutexes on the path of an operation. A compare-and-swap on the time would let one thread do it.
- `WorldShepherdRam::stats` (line 638): `issued - again - authorized` is unsigned and the three are counted at
  different moments, so "tickets_unassigned" can read 18446744073709551615 for an instant.
- The wait word (`primitives.hpp`) and the hook list rely on a store followed by a load on the reader's side being
  ordered against the writer's fence. The reader's side has a full-barrier read-modify-write and then an acquire
  load, with no fence. That is ordered on x86 and on ARMv8 as GCC compiles it. The C++ standard does not promise it.

## Found sound

- Epoch reclamation (`lf_ebr.cpp`): entering is counted and checked again; the epoch moves only when nobody is in
  the one before; the mover is counted in while it frees; what is retired goes on the list of the epoch read while
  counted in. I found no order of events that frees something a counted-in reader can reach. F1 is a reader
  reaching a value through a log slot after it was retired, which is the memory's fault and not reclamation's.
- `HeldRead::fire` and `run`: however many writes land, `fired()` runs once for them, once more for a write that
  lands while it runs, and never twice at once.
- The wait word's order (register, read the word, evaluate; publish, fence, read the registration).
- `LockFreeTable` and WorldShepherd's `Table`: insert-only, one compare-and-swap, nothing freed.
- The ticket: its issue, its winner and its held claims are each one compare-and-swap; a claim that loses is freed
  only when it was never published; `not_unassigned` removes by the id its own write returned.
- `Unassigned::take` and `Given`: no ABA (nothing is reused), a taker never gets a ticket twice.
- The pool's ring (a bounded many-to-many ring) and a session's order (one drain at a time, a push counted before
  it tries to schedule).
- The job's two words (identity, value), each set once by one compare-and-swap; the jobs' one read is run by one
  thread at a time, so a job is told by one thread at a time.
