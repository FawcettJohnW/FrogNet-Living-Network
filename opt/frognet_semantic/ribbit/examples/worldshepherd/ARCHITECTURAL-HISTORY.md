# WorldShepherd on the memory: architectural history

**Who this is for.** An AI (or a person) who is about to work on this Role, or on another Role like it, and has never
seen this project. It assumes no prior knowledge. Read "What you need to know first", then the entries. Each entry is
one thing that was done, right or wrong, why, and the rule that came out of it. The rules are the point: every one of
them was learned by getting it wrong first or by being told.

**What this is not.** It is not the design (that is `DESIGN.md`, which describes the code as it is now) and it is not
the results (`RESULTS.md`, `ACCEPTANCE.md`). Those two do not repeat this.

## What you need to know first

- **FrogNet / CroakOS.** A network of machines ("nodes") that share one memory. A program on any node reads and
  writes that memory the way the threads of one program read and write shared variables. Programs do not send each
  other messages.
- **Tuple, cell.** One value in the memory, addressed by three names: service, variable, instance. Written
  `(service, variable, instance)`. Exactly one participant writes a given tuple.
- **Family.** All the tuples that share a service and a variable.
- **Held read.** A read that says "give me everything in this family after number N" and stays open until something
  is written. It is how a program learns that something changed. Nothing polls. A writer never finds out who its
  readers are.
- **RAM host** (also "RAM manager"). The process that holds a memory. If it is restarted or moves to another machine,
  the new one starts empty. That is called a new memory, a failover, or "the memory moved".
- **SystemRam.** The network's own memory, where machines say what they can do and where services are served.
- **Role.** An application on the network with its own memory and its own RAM host. WorldShepherd is one Role. The
  network elects which machine serves a Role's memory.
- **WorldShepherd, SARA.** Brandon Ray Davis's system for controlling what an AI assistant may do. A policy engine
  decides whether an action is allowed, and a yes issues a **ticket**: a single-use permission for exactly that
  action, good for at most five minutes. SARA is the program that issues and uses tickets. The one hard requirement:
  **a ticket is used exactly once, no matter how many machines ask for it and no matter what fails.**
- **Creator (issuer), claimant, winner.** The creator registers a ticket. Claimants are the machines that want to
  execute tickets. The winner is the one claimant a ticket is given to.
- **The contract.** SARA's own interface (`register`, `claim`, `status`), its ticket format, its error strings, and
  its 31 tests. None of these may be changed. The conversion is correct only if those tests pass unmodified.
- **The conversion.** SARA's original design used a database as the single referee for who won a ticket. This work
  replaced the database with the shared memory.
- **John.** John Fawcett, the author of FrogNet, who directed this work and made the rulings quoted below.
- **Tags.** A name in square brackets such as `[SLOW_IS_NOT_GONE_V1]` marks the place in the code where a rule is
  implemented. Search the source for the tag to find it.

## How to use the entries

Each entry has the same parts. **Situation**: what was going on. **What was done**: the approach taken. **Verdict**:
right or wrong, and why. **Rule now**: what the code does today. **Recognise it**: how to tell you are about to make
the same mistake. Entries are in the order they happened.

---

## 1. Convert the real system and keep its contract (24 November 2026)

- **Situation.** Brandon proposed a small synthetic workload as a first experiment.
- **What was done.** The real system was converted instead: the one part of SARA written to work across machines,
  the read-ticket ledger. Its interface and its 31 tests were kept exactly.
- **Verdict.** Right. A toy conversion proves nothing. The incumbent's own tests are the judge, because tests written
  by the same AI that wrote the code tend to agree with the code.
- **Rule now.** The contract is frozen. `harness/run_his_tests.py` runs Brandon's tests, unmodified, on the memory.
- **Recognise it.** If you are about to edit a test of the incumbent's so that it passes, stop. Change the
  conversion.

## 2. A server that decides, with callers waiting for its answer (24 November)

- **Situation.** The first versions (0.4, 0.5) had to decide which claim wins.
- **What was done.** Each SARA sent the RAM manager a request to decide a claim and waited for the reply. There was
  a queue per ticket and deferred answers.
- **Verdict.** Wrong. That is a message-passing server with the word "memory" on it. John had the code reviewed for
  exactly this: "make sure it isn't hiding message-based shit under the covers. No races. No locks. No copying shit
  around."
- **Rule now.** No participant asks another to do something and waits. A participant writes its own truth, and reads
  what others wrote.
- **Recognise it.** A request whose reply some participant waits on before answering its own caller. A queue. An
  acknowledgement between your own parts. A process whose job is to hold the state and answer operations about it.

## 3. A file to survive a restart (24 November)

- **Situation.** If the RAM host restarted, the tickets were gone.
- **What was done.** Version 0.6 wrote every cell to a file and restored from it.
- **Verdict.** Wrong. State was being kept outside the memory, by the wrong owner. John: "the ticket issued before
  the restart should be part of the memory that is asserted on failover."
- **Rule now.** Nothing is filed and nothing is restored. When the memory is replaced, each participant says its own
  truth again in the new one (`[A_SARA_REASSERTS_ITS_OWN_V1]`).
- **Recognise it.** You are adding persistence to a RAM host so that a restart "loses nothing". Ask instead who owns
  each fact, and have the owner say it again.

## 4. A RAM manager started by hand (24 November)

- **Situation.** The conversion needed a memory to run on.
- **What was done.** Versions 0.1 to 0.7 had their own RAM manager, started by hand and reached by a host and port
  given on the command line.
- **Verdict.** Wrong. John: "Why isn't the RAM a service? It should always be a service."
- **Rule now.** The Role's RAM is a FrogNet app service (`[THE_RAM_IS_A_SERVICE_V1]`). The network elects the machine
  that serves it. No program is given an address; it finds the RAM the way any program on a node does.
- **Recognise it.** A host and port in a command line or a configuration file.

## 5. Anybody could write anything (25 November)

- **Situation.** The general-purpose RAM host served WorldShepherd's memory.
- **What was done.** Any session could write any cell. Brandon read the code and found that any session could write
  a claim in any name saying it had won.
- **Verdict.** Wrong, and found by review, not by a test.
- **Rule now.** A Role's own RAM host decides its writes. A name belongs to the session that first used it, and an
  operation in a name is refused unless that session is the caller (`[A_SARA_WRITES_ONLY_ITS_OWN_SPACE_V1]`).
- **Recognise it.** A shared store with no rule about who may write what. Write the negative tests: try to write as
  someone else.

## 6. Every claimant writing into the ticket (25 November)

- **Situation.** A ticket was a family of cells, and every claimant wrote its claim into that family.
- **What was done.** The winner was derived by every reader from the cells.
- **Verdict.** Wrong. John: "That's not froggish. One thread is writing into the process space of another thread.
  The ticket should be writing into its own space, after it does what it needs to do. If you're going to go OO, go
  fully OO."
- **Rule now.** A ticket is an object in the RAM host (`[A_TICKET_IS_AN_OBJECT_V1]`). It settles its own winner by
  taking the first claim, with one compare-and-swap. Registering is one call and claiming is one call.
- **Recognise it.** Several participants writing into one shared structure and everyone deriving the answer from it.

## 7. Patching instead of starting again (25 November)

- **Situation.** Version 0.10 was made by patching 0.9 toward the new model. It kept the ticket as bookkeeping cells
  and read its state back as text on every call. It was slower.
- **What was done.** More patches were proposed.
- **Verdict.** Wrong. John: "Stop now and restart. You have the contract and the validation. The rest is now
  greenfield. Write it like a single machine multithreaded lockless system."
- **Rule now.** When the model changes, write the code for the new model from the contract and the tests. Do not
  carry the old model's structures forward.
- **Recognise it.** The third patch to make an old structure behave like a new idea.

## 8. A reclaimer that walked every thread (25 November)

- **Situation.** Four races in a row each ran slower than the last, while the RAM host's CPU stayed flat.
- **What was done.** The races were run back to back and timed, which showed the trend. The cause was in the session
  library every claimant uses: its memory reclaimer kept a record for every thread that ever took a guard and walked all of
  them twice per call, and the race started a thread per claim.
- **Verdict.** The diagnosis was right: measure where the time goes before theorising.
- **Rule now.** A guard counts itself into the current epoch and out again. There is no record of a thread and
  nothing is walked.
- **Recognise it.** Something that gets slower with every run and no component looks busy.

## 9. Granting a ticket whose history is unknown (26 to 30 November)

- **Situation.** After the RAM host moved, the new memory did not know which tickets had already been won.
- **What was done.** Each SARA waited up to 300 seconds for the SARAs it had seen before to come back, and then the
  host granted whatever claim came. A SARA that registered after the move was granted a ticket already won before.
- **Verdict.** Wrong: it broke the one hard requirement. Brandon stated the rule: no other claimant may be granted a
  ticket while its earlier outcome is unknown. A first fix was offered as a "guard" in front of the ticket; John:
  "There shouldn't be any guards."
- **Rule now.** A ticket brought into a new memory is a different kind of ticket
  (`BroughtFromAnEarlierMemory`, `[A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1]`). It has no way to take a new claim.
  Nobody waits for anybody.
- **Recognise it.** A check placed in front of an object to stop it doing something. Make it a kind of object that
  cannot do it.

## 10. A session ended is not a memory replaced (1 December)

- **Situation.** A node's connection to the RAM host dropped and came back. The RAM host had not restarted.
- **What was done.** The reconnect was treated as a new memory. A claimant read the family from its beginning and
  ran old races again.
- **Verdict.** Wrong: two different events were treated as one.
- **Rule now.** A memory has a number. The same RAM host found again (same start time, said to the microsecond) is
  the same memory with the same number, and a reader's place in it stands
  (`[A_SESSION_ENDED_IS_NOT_A_MEMORY_REPLACED_V1]`).
- **Recognise it.** Any state you key by the connection object instead of by the thing connected to. This mistake
  was made again (entry 18).

## 11. A thread per call (1 December)

- **Situation.** A claimant ended with "can't start new thread" in a 400,000-ticket race.
- **What was done.** A thread had been started for each call.
- **Verdict.** Wrong. John: "If it can't start a new thread, it should wait until it can."
- **Rule now.** Many calls are in flight on one session (`[MANY_CALLS_ARE_IN_FLIGHT_AT_ONCE_V1]`). A thread is started
  when one is needed and retired when idle.
- **Recognise it.** A fixed pool, or a thread created per unit of work.

## 12. Writing 400,000 tickets back at once (2 December)

- **Situation.** After a failover a claimant said its 400,000 tickets again in one call.
- **What was done.** The RAM host parsed all the lines into objects before applying them. It went from 1.8 GB to
  4.7 GB in one second and took the node down.
- **Verdict.** Wrong.
- **Rule now.** A write-back is applied line by line; each line is parsed where it is used and dropped
  (`[A_WRITE_BACK_IS_APPLIED_LINE_BY_LINE_V1]`).
- **Recognise it.** Any operation whose memory use is proportional to the size of a request.

## 13. Every claimant told of every ticket (2 December)

- **Situation.** All the tickets were taken in the first seconds, and the claimants went on working for minutes.
- **What was done.** Every claimant held a read that streamed it every ticket, and each claimed every one. All but
  one claim per ticket was refused. Before that was understood, a flag meaning "every ticket is taken" was added to
  stop the claimants early.
- **Verdict.** Wrong twice: the design, and then treating its symptom. John: "that is the fucking problem right
  there, and I've told you so more than once. Every claimant gets a held read that says there is a new ticket. Not
  the other way around." "Have an API that gives you the next available ticket, or NULL." "It's a FIFO."
- **Rule now.** A ticket is in the `unassigned` family from its creation until it is assigned. A claimant's held read
  only says that something happened. It then asks for the next available ticket and gets one or none
  (`[A_TICKET_IS_UNASSIGNED_UNTIL_IT_IS_ASSIGNED_V1]`). Nobody asks for a ticket that is taken.
- **Recognise it.** Work fanned out to every worker, with the workers fighting for it. Refusals that scale with the
  number of workers. A flag added to hide a design problem.

## 14. A ticket won twice across a failover (2 December)

- **Situation.** One ticket of 6,000 was won twice when the RAM host moved with claims in flight.
- **What was done.** A registration that was in flight when the memory went was sent again to the next memory, which
  made it as a new ticket. The old memory had already made it and granted it.
- **Verdict.** Wrong, and found by the failover test, not by reasoning.
- **Rule now.** A registration sent again to another memory says so, and is made there as a ticket brought from an
  earlier memory: nobody new is granted it
  (`[A_REGISTRATION_MADE_AGAIN_IN_ANOTHER_MEMORY_IS_NOT_A_NEW_TICKET_V1]`).
- **Recognise it.** Any call that is repeated after a failure. Ask what the first attempt may already have done.

## 15. Whose word is believed after a failover (2 December)

- **Situation.** After a failover a member said it held tickets that another claimant had won, and was given them.
- **What was done.** The new memory had only the claimants' own word.
- **Verdict.** Wrong. John: have the creator say who it saw granted, and "put that into the JSON that is the value of
  the tuple."
- **Rule now.** The creator holds a read on who is granted its tickets, and in a new memory writes its own tuple
  naming the winner it saw. Where a holder's word and the creator's differ, the creator's stands
  (`[THE_CREATOR_SAYS_WHO_IT_SAW_GRANTED_V1]`). Still open: a ticket whose creator's link was down when it was won.
- **Recognise it.** A claim accepted on the claimant's own say-so.

## 16. A timeout treated as a failure (2 and 3 December)

- **Situation.** With a slow RAM host, calls timed out and the run failed. An earlier ruling had been "no retries
  above TCP", so a timed-out call was handed back to its caller as failed.
- **What was done.** That ruling was followed literally.
- **Verdict.** The ruling was replaced by its author. John: "the RAM host is only down when the permanent socket to
  the other computer is down... If it's slow but still answering, it's just slow and we need to back off. If it's
  not there at all, we need to abort." And: do it "deterministically and from the reference of the machine making
  the requests, not the one running them."
- **Rule now.** Each machine throttles its own side from the measured performance of the other side. It sends calls
  in lots, times each lot, sends more when answers are quick and fewer when they are slow
  (`[THE_SENDER_PACES_ITSELF_V1]`). A call unanswered on a live session is made again after a pause
  (`[SLOW_IS_NOT_GONE_V1]`). Whether the slowness is the other machine or the path to it is irrelevant to the sender.
- **Recognise it.** A timeout used as the meaning of "gone". A rate set by configuration.
- **Also learned.** When a rule changes, change the tests and code that depended on the old rule. Do not bend the new
  rule back.

## 17. One expiry for two million tickets (3 December)

- **Situation.** A 2,000,000-ticket run stopped at 1,609,997.
- **What was done.** Every ticket carried one expiry, 300 seconds from the start of the run. Registering took 322
  seconds, so the last tickets were created already expired.
- **Verdict.** Wrong, in the test harness. John asked whether it was a 32-bit integer overflow; it was not. The
  number that looks like a limit was a time.
- **Rule now.** Each part of 20,000 tickets carries its own expiry.
- **Recognise it.** A value computed once before a loop that takes longer than the value is good for.

## 18. Progress kept by the session, again (3 December)

- **Situation.** A claimant did not finish a run after its session ended and came back.
- **What was done.** How far it had read its granted tickets was stored against the session object, which was new.
- **Verdict.** Wrong: the same mistake as entry 10. The first fix also changed the build's date string, which made
  the race controller refuse to run because not every machine had the same build.
- **Rule now.** Progress is kept by the memory's number
  (`[WHAT_IT_HOLDS_IS_KNOWN_AFTER_ITS_SESSION_ENDED_V1]`).
- **Recognise it.** As entry 10. And: on these nodes every participant must run the identical build, and the
  software says its own version. Do not explain a failure as "an old version"; make the software say what it is.

## 19. A machine that had stopped was still a candidate (3 December)

- **Situation.** One node (BABox) locked up after three large runs. Nobody could log in. It stayed in the list of
  claimants and every later run waited for it without end.
- **What was done, first.** The fact that the machine was "there" came from its connection being open. A locked-up
  machine's kernel keeps its connections open while its programs are stopped.
- **What was done, second.** A separate status tuple was added, written by each machine every 5 seconds. John
  replaced it the same morning: "It needs to reassert the capability tuple once a minute. That should be a REQ_SAME
  and RESP_SAME almost every time."
- **Verdict.** The first was wrong. The second worked but added a second heartbeat beside a tuple that already
  existed.
- **Rule now.** Each machine writes its capability tuple again once a minute, unchanged. The request and the answer
  are the same bytes each time, so they cost almost nothing on the wire, and no held read is woken. A machine three
  writes behind the newest capability tuple in the SystemRam is not up
  (`[A_MACHINE_REASSERTS_ITS_CAPABILITY_EVERY_MINUTE_V1]`). A claimant on a machine that is not up is not a candidate
  (`[A_CANDIDATE_IS_A_MACHINE_THAT_IS_UP_V1]`). (A third rule added the same day, a 10-second timer on a silent
  claimant, was wrong: entry 22.)
- **Not determined.** Why BABox locked up. A guess was offered (the claimant kept a copy of every ticket it ever
  won) and the next run weakened it. Say "not determined" when it is not.
- **Recognise it.** "Connected" used to mean "working". A wait with no end on a participant you cannot see. A new
  mechanism added where an existing one could carry the fact.

## 20. A call made in a memory already known to be gone (3 December)

- **Situation.** In the acceptance study, one run in six, 4 of 720 tickets were granted to nobody.
- **What was done.** It was first suspected to be an accident of the test's timing. Then every place that could cause it was instrumented,
  the test was run until it failed, and one run gave the cause: the registrations were first made 0.6 seconds after
  the RAM host had been replaced. The creator's own read had already ended and it was attaching to the next memory,
  but its calls still went to the memory that was gone. They failed there, were made again in the next memory, and by
  entry 14's rule counted as registrations sent before.
- **Verdict.** The instrumentation was right. Suspecting the test before looking was wrong: the cause was in the store.
- **Rule now.** Once a participant's own read has told it the memory is gone, a call is not made there. It waits for
  the next memory and is first made in it (`[A_CALL_IS_NOT_FIRST_MADE_IN_A_MEMORY_KNOWN_GONE_V1]`).
- **Recognise it.** A failure that happens "sometimes". Instrument every place it could come from, log every value
  the decision stands on, and run until it fails once. Do not guess between runs.

## 21. Where the record of failures goes (3 December)

- **Situation.** The failed attempts were written into the results, the design and a status report, at the top.
- **Verdict.** Wrong. John: "What possible purpose could that serve? ... only as a documentation of the detailed
  historical record, not front and center like some badge of honor." And: "It is part of the architecture and the
  failures are part of the record."
- **Rule now.** Results state results. The design states the code as it is now. The history is this one file, kept
  beside them.
- **Recognise it.** A results page or a design that tells the story of how it got there. A design document with a
  section per version, each saying which earlier sections it supersedes.

## 22. A 10-second timer on a silent claimant (3 and 4 December)

- **Situation.** With entry 19's rule in place, a claimant on a machine that is up could still be a program that had
  stopped. A timer was added: a claimant that said nothing for 10 s after the last one that spoke was left out.
- **What happened.** On 4 December the RAM moved during a run on six nodes. Three live claimants (BABox, New-York-1,
  New-York-2) were busy saying their tickets again and were dropped by the timer.
- **Verdict.** Wrong. It was a guess at how long "busy" lasts, and John's rule already answered the question.
- **Rule now.** No timer on a claimant. The controller waits for a claimant while its machine is up and stops when
  it is not, read from the capability tuples each time its held read ends with nothing new.
- **Recognise it.** A constant number of seconds standing in for "it has stopped". Busy and stopped look the same
  to a timer.

## 23. Leaving a claimant out without telling it (4 December)

- **Situation.** The controller decided which claimants a run was run with and kept the list to itself.
- **What happened.** A claimant it had left out (on another build) read the go, raced, took 352,878 tickets, and
  its result was counted in place of a racer's. Two racers were then printed as not heard from without being waited
  for.
- **Verdict.** Wrong. A decision that lives in one process is not a fact anybody else can act on.
- **Rule now.** The go names the racers (`[THE_GO_NAMES_WHO_IS_IN_THE_RUN_V1]`). One not named sits out. A result
  counts only from one named. A claimant on another build stops the run, as before 0.23.
- **Recognise it.** One participant holding a list the others need. Put it in the tuple they all read.

## 24. Saying 63,450 tickets again in one call (4 December)

- **Situation.** Entry 12 made the write-back one call so the RAM host would not hold every line as an object. The
  RAM moved during a run and New-York-2, 100 ms away, had 63,450 tickets to say again: one call of 7.6 MB.
- **What happened.** Its link carried that in about 14 s. A call is given 15 s. The store read "no reply within the
  timeout" as "the memory went", started the attach over, and did so at least eleven times, every 18 s. It never got
  onto the new memory. Entry 16's rule (slow is not gone) had been applied to ordinary calls and not to this one.
- **Verdict.** Wrong twice: a call whose size grows with the run, and a rule applied in one place and not another.
- **Rule now.** Held tickets are said again a lot at a time, each lot timed by the sender; a lot not answered on a
  live session is said again at half the size and that size is not tried again
  (`[WHAT_IT_HOLDS_IS_SAID_AGAIN_A_LOT_AT_A_TIME_V1]`).
- **Tried and withdrawn the same day.** "An expired ticket is not said again." It broke an accepted case: a winner
  that returns after its ticket's expiry must still find the ticket consumed by itself. The lots solve the problem
  without it.
- **Recognise it.** Any single call, read or write, whose size is "everything so far". Ask what it is at two million.

## 25. A read that began at the beginning of the memory (4 December)

- **Situation.** A creator holds a read on the granted tickets to learn who won each of its own. It began that read
  at the beginning of the memory.
- **What happened.** A 200-ticket run on six nodes had all six results in under a second and then took 766.8 s to
  give its verdict. Its controller was in New York and the memory, in Seattle, held the tickets of the run before.
  Measured on one machine: 200 tickets in 0.4 s in an empty memory, 5.8 s in one holding 300,000, and 0.5 s there
  after the change.
- **Rule now.** The read begins at what is newest when the creator creates its first ticket
  (`[THE_CREATOR_READS_FROM_ITS_FIRST_TICKET_V1]`). Still open: in a memory it comes to afterwards it reads from that
  memory's beginning, which holds every ticket every claimant said again.
- **Recognise it.** The same as entry 24, on the read side.

## 26. Logs that could not be run again (4 December)

- **Situation.** The logs were sentences. After the failover of 4 December they did not say why the RAM moved three
  times, how the run ended, or what each link was carrying. John: "You should be able to recreate any scenario from
  the log files and it doesn't look like it."
- **Rule now.** Each participant writes a `[WS-RECORD]` line of JSON for everything that happens to it, with every
  number it stood on. `harness/scenario_from_logs.py` turns the logs of all machines into a scenario and
  `harness/replay_scenario.py` runs it (`[WHAT_HAPPENED_CAN_BE_RUN_AGAIN_FROM_THE_LOGS_V1]`). A thing that cannot be
  replayed is a record that is missing: add the record.
- **Not yet recorded.** Why the platform moved a RAM (fdf-app's log says that it serves or stops serving, not what
  changed in the hosts file), and the RAM host's side of a session ending.
- **Recognise it.** A log line a person can read and a program cannot. A cause that is "not in the logs".

## 27. The pacing kept in one Role (3 and 4 December)

- **Situation.** Entry 16's rule (a sender sets how much it has in flight from how long its own calls take) was
  built in WorldShepherd's store, where the 2,000,000-ticket run proved it. The proxy still allowed a fixed 32
  requests in flight to every peer, fast or slow, and the daemon put every request to its upstream as it arrived.
- **What was done.** It was described as "in that Role's code today, not in the core" and left there for a day,
  after John had said to move it.
- **Verdict.** Wrong. A rule about one machine sending to another belongs to the layer every sender uses.
- **Rule now.** `core/pace.py` holds the rule. The proxy's per-peer limit and the daemon's upstream use its `Window`;
  this store uses its `Pace`. One implementation, one test (`core/test_pace_oracle.py`).
- **Recognise it.** A mechanism proven in one Role and described as that Role's. If it is about the wire, it is
  the core's.

## 28. Two threads letting go of the same copy (3 and 4 December)

- **Situation.** Entry 19's "not determined" guess led to a change in 0.23: a claimant lets go of its copy of a
  ticket ten minutes after the ticket's expiry. Two of its threads keep copies (the one that asks for tickets and
  the one that reads what it was granted), and both let old ones go.
- **What happened.** On 4 December, 912 s into a 2,000,000-ticket run, Seattle3B's read of what it was granted
  ended with `KeyError`: one thread removed a copy between the other's looking for it and deleting it. The claimant
  never said what it had won and the run waited on it without end. Every earlier run was shorter than 900 s
  (ticket life 300 s plus 600 s), so none reached it.
- **Verdict.** Wrong: shared state changed by two threads with no lock, and tested only by runs too short to get
  there.
- **Rule now.** One thread at a time keeps and lets go (`[A_COPY_IS_LET_GO_BY_ONE_THREAD_AT_A_TIME_V1]`), and a read
  that cannot take in what it was given says FAULT in the record and goes on. `harness/test_copies_kept_by_two_threads.py`
  fails on 0.24 three times in three and passes on 0.25.
- **Recognise it.** A change whose effect begins only after some time has passed. Test it with the clock moved,
  not by waiting for a run long enough.

## 29. A write a ticket, and calls of every size (4 December)

- **Situation.** When the memory is replaced, a creator writes its own tuple for each ticket it saw granted
  (entry 15). It made one write for each. And entry 24's lots doubled in size as they went: 2,000, 4,000, 8,000,
  16,000 lines.
- **What happened, on the nodes.** John changed the RAM host from the Admin app during a 100,000-ticket run. The
  controller, which had created 23,000 tickets, was 11.1 s getting onto the new memory, 9.7 s of it after the new
  RAM host was serving. In the run before, with 802,000 created, it had not got there when John stopped it.
- **What happened, in the sandbox.** Sending those tuples in lots like entry 24's, the replacement RAM host went
  from 144 MB to 3 GB in seconds and the kernel killed it. Its session layer keeps a template for each shape of
  call it has seen, and copies them as it answers; a call of N lines is a shape of its own, so four sizes from two
  participants were eight very large templates. 0.24 and 0.25 carry this hazard in entry 24's lots.
- **Rule now.** What a participant says again goes 1,000 lines to a call, every call the same size but the last,
  with a paced window of those calls in flight at once, 2 to 16 (`[WHO_IT_SAW_GRANTED_IS_SAID_A_LOT_AT_A_TIME_V1]`;
  the RAM host's `op=saw` takes the creator's lines and writes its tuples). Measured in the replay of that run,
  the controller 97 ms from the RAM host: 7.0 s to get onto the new memory on 0.25, 2.8 s on 0.26.
- **Recognise it.** A loop that makes one call for each thing it holds. A message whose shape changes with its
  size, sent through a layer that learns shapes.

## 30. Checking every call of a recovery (4 December)

- **Situation.** Entry 29's calls went a paced window at a time, 2 to 16 in flight, each answer examined before
  the next window was sent.
- **Verdict.** More care than a recovery needs. John: "have the recovery launch the 1,000 at a time as groups in
  parallel, and they don't need to be checked. Just reassert the memory as quickly as possible. If you must run a
  check, save it until all the uploads have been completed and check the count of the family."
- **Rule now.** Every call is launched at once and no answer is examined; only a session that has ended starts the
  attach over (`[ITS_OWN_IS_SAID_AGAIN_ALL_AT_ONCE_V1]`). The one check is a count afterwards, from the read the
  claimant already holds on its own family. In the replay of entry 29's run: 40,126 tickets said in 1.06 s, the
  controller on the new memory 2.1 s after losing the old one (7.0 s on 0.25), every claimant's count the same.
- **Recognise it.** Pacing and checking applied to a step whose only job is to put back what is already known.

## 31. The record printed on the terminal (4 December)

- **Situation.** Entry 26's record lines were printed with everything else. A controller's terminal became JSON
  with a few sentences in it, and each attach line carried every tag of the build.
- **Verdict.** Wrong place. John: "put the heavy logging on a separate level. The output of the test program is
  very difficult to read."
- **Rule now.** The record goes to the program's own file under `/var/log/frognet/records`
  (`[RECORDS_ARE_THEIR_OWN_LEVEL_V1]`), and the program says once where. The terminal carries what a person reads.
- **Recognise it.** One stream serving a person and a program at once.

---

## 32. Sealing that did not cover the tickets, and a secret placed by hand (4 December)

**What was built.** The Admin app's Channel panel (0.27) set the Role's protocol, sealing, cipher and key. The
serving machine carried it out with `core/channel_admin.py`.

**What happened.** John sealed WorldShepherd from the app. The serving machine answered: "this machine holds no
secret for 'worldshepherd' (/etc/frognet/channel_secrets/worldshepherd)". Placing that file on every node had been
left as a step done by hand. Reading the code then showed a second fault: with the secret in place, the panel would
have sealed only the Role's traffic through the proxies and daemons. WorldShepherd's RAM host and its claimants
talked on plain sessions. Only the Communicator's own RAM host had been put under the frame (29 November), in the
Communicator's code, although the rule it was built for covered every RAM host.

**Why it was wrong.** John, 4 December: "ALL client-server communications are from a client to a RAM host of one
sort or another. As such, there is a dedicated socket and all the rules apply." A rule stated for the platform had
been applied to one application. And a control was shipped whose effect on the application's own traffic had not
been checked.

**What replaced it.** The Role channel in the platform (`ribbit/cpp/src/role_channel.cpp`): any RAM host or client
started with its Role named is under that Role's frame. `fdf-app` makes the Role's secret from the admin key each
machine already holds, and starts a RAM host that carries the Role channel with the Role named. The Java RAM client
(`frognet-ram-java`, `RoleFrame.java`) speaks the frame for a RAM session, so the Admin app's own session is sealed.
(This was itself removed on 6 December: entries 35 and 38.)

**Two things an AI will get wrong here.**
1. Expecting "Sealed: off" to make a RAM connection plain. It does not: a RAM connection has no unsealed state
   (John, 29 November: "We have a key"). The first version of the test expected the marker on the wire before any
   setting and failed for that reason.
2. Porting the whole frame to Java. The Java frame in `opt/fdf/src/frognet-android` is the frame of 28 November and
   does not interoperate with the current one (the key is now made from the secret and the Role's name only). A RAM
   session needs one case of the frame: the end that opened the connection, one Role, sequence 0, protocol tcp,
   always sealed. `RoleFrame.java` is that case and nothing else.

**What a test rig must do.** A rig that installs a Role with an admin must give each simulated machine its own
secrets directory (`FROGNET_CHANNEL_SECRETS`). Without it `fdf-app` writes the secret into the real
`/etc/frognet/channel_secrets` of the machine the test runs on.

## 33. Recovering a value produced outside the memory (7 to 8 December 2026)

- **Situation.** Brandon proposed a next feature: recovering a hybrid quantum job. A worker submits a circuit to an
  outside provider and may be lost before it learns the submission was accepted. Another worker must recover the job
  and read its result without spending shots on a second run, and if it cannot tell whether the provider accepted, it
  must not resubmit. His proposal was written as a message exchange: submit, wait for an acknowledgement, record a
  submission state, and let another worker read that state to decide whether to resubmit.
- **What was done.** First the message exchange was carried into the memory almost unchanged — a job that kept a
  submission record and an "uncertain" state, a guard against a second submission, and a rule about what the
  provider's acknowledgement proved. Then it was taken out.
- **Verdict.** The message version was wrong. Every one of those parts — the record, the state, the guard, the
  acknowledgement — exists only because a fire-and-forget exchange has to remember what it is waiting on. It is a
  protocol wearing object syntax, the same mistake as entries 2 and 6.
- **Rule now.** The job is a value named by its own identity, and the only thing it does not assert about itself is
  who holds it and where it lives. Ask the job for its value: if it is there you get it, and if it is not, producing
  it — running the circuit at the provider, addressed by the job's own identity — is the job's own behaviour.
  Producing it again is the same production, because there is one object per identity, so safety against a second run
  comes from the identity, not from a record the job keeps. There is no acknowledgement. The handle the provider
  would return is derived from the identity before anything runs, and "the provider has it" is a change the provider's
  adapter writes and the job reads through a held read, not a message that comes back. Recovery is another holder
  asking the same job the same question. An empty read is "not observed", never "no job", so the job never acts on an
  absence; where the outside provider will not key on the identity itself, the job produces only after the adapter has
  positively established that no run exists. This is rules 1, 2 and 6 applied to a value whose production happens
  outside the memory.
- **Recognise it.** If the object is keeping track of what it did — a submitted flag, an uncertain state, a thing it
  is waiting for — you are back in the message model. A value does not remember. It is either there to be read or it
  is produced, and its identity is what makes producing it safe to repeat.
- **Built.** 0.32, 11 December 2026, `[A_JOB_IS_ITS_VALUE_V1]`: the job in `worldshepherd_ram.cpp`, `ribbit_job.py`, and
  the contract in `JOB-INTERFACE.md`.
- **What 0.32 got wrong, the same day.** It gave the job an identity of three fields the Role chose (`scope`, `circuit`,
  `run`), built the id from those three, and compared an adapter's `circuit` with the job's. That is the Role deciding
  what somebody else's job is. John: "The identity of the job is the JSON data pointed to by the job tuple." In 0.33
  (`[A_JOBS_IDENTITY_IS_ITS_TUPLES_JSON_V1]`) the job tuple's value is the identity, whatever JSON its asker gives; the
  id is derived from that JSON; and the Role reads no field of it. **Rule now:** an object's identity is its own data,
  as its owner wrote it. A Role that names the fields has put its own schema where the identity should be.
- **What 0.32 and 0.33 also got wrong.** The rule above says the job reads what the adapter writes through a held read.
  They did not hold one. The RAM host's write rule (`refuse_cell`) called the job when an adapter's tuple arrived,
  before that write had landed; the job kept a list of what adapters had said before it was asked for; and it kept a
  flag that it had written its own tuple. The first is a call dressed as a read, and the other two are the object
  keeping track of what happened, which the rule forbids. In 0.34 (`[A_JOB_HOLDS_ITS_OWN_READ_V1]`) the adapter's tuple
  is `(provider, <tag>, <adapter>)`, so one family is everything said about one job; the job holds its own read on
  that family from its start, on its own thread; the list and the flag are gone, and whether the job's tuple is there
  is read from the memory. On the Python side `Jobs(where).ask(identity)` became `Job(ram, identity)`, an object with
  its id, tag and value. **Rule now:** if an object must learn of a change, give the change a family that is about
  that object and let the object hold its read there. Do not call the object from the write path, and do not copy
  into the object what the memory already holds.
- **What 0.34 and 0.35 got wrong: one read a job.** 0.34 held each job's read as a thread asleep on the family's word:
  2,000 waiting jobs were 2,000 threads, and a job whose value never came kept its thread. Asked why, the answer was
  that the platform's held read is a sleeping thread, and that the platform's hook should be able to run something
  instead. John, asked whether that belongs in the platform or in a Role's own kind of family: "both of these things
  must be supported." It is now `ramm::HeldRead` in `cpp/include/ram_memory.hpp` (`[A_HELD_READ_IS_AN_OBJECT_V1]`): the
  platform fires it on a thread of the pool's, and a Role that writes its own `fire()` decides what a write does.
  0.35 then gave every job its own hook on its own family, `(provider, <tag>)`: no threads, but 100,000 waiting jobs
  were 100,000 families, 2.2 GB, and 85 s to value them. John: "You can hold a read on a generic family. You do not
  need to hold a specific instance. When something in the family fires, it carries the instance that caused the
  trigger with it, so you don't have to look shit up. I mean, get real here and look at how this thing actually
  works." A family read hands its reader each cell with its variable, instance and value (`Memory::read` on a
  cursor); that had been true all along. In 0.36 (`[THE_JOBS_HOLD_ONE_READ_V1]`) the adapter's tuple is
  `(provider, <adapter>, <tag>)`, the jobs hold ONE read on `(provider)`, and each cell's instance names its job.
  The values moved the same way, to `(jobmanager, value, <id>)`, so a holder of many jobs holds one read too.
  100,000 waiting jobs: one read, 528 MB. **Rule now:** hold one read on the generic family and let the cell say
  which object it is for. Put the object's key in the instance. A family, a hook or a thread for each object is the
  per-connection thinking of a message system.

- **What 0.34 to 0.37 got wrong (found by the audit of 11 to 12 December, `ribbit/docs/AUDIT-WORLDSHEPHERD-AGAINST-THE-MODEL-2026-12-11.md`).**
  Three things, all from reading "the job keeps nothing about what it did" as "the job keeps no word of its own".
  (1) The job kept no word for its tuple in `(worldshepherd, job)`. It read the memory to see whether the tuple was
  there and wrote it if not, so every asker that read it absent wrote it: two threads on one tuple. It removed it by
  reading it and removing by the id the read returned, and a tuple still being written is given the newest id in
  the family, which is another job's. (2) A run an adapter said before the job was asked was dropped ("said to
  nobody"), so an adapter had to write the same value a second time to be heard, and an adapter that said its own
  again first in a new memory, as every participant does, said it to nobody. (3) The jobs' one read was hooked by
  the first `op=job`, from what was written after, so everything said before it was never read. In 0.38
  (`[A_JOB_IS_MADE_BY_WHAT_COMES_FIRST_V1]`) the job holds four words, each changed by one compare-and-swap: its
  identity, the first complete run said under its tag, its value, and its tuple's id, taken by whoever writes the
  tuple and taken out by whoever removes it, as the ticket does. The jobs' read is hooked when the host starts.
  **Recognise it:** an object that reads the shared memory to find out what it has itself written is doing a
  read-modify-write in the open. A word the object owns and changes with one compare-and-swap is not a record of
  what it did; it is who writes next. And a writer that has to write an unchanged value again to be noticed is
  sending a message.
- **The same audit, in the claim store.** A SARA that came to a new memory read back, through its read on its own
  granted tuples, every ticket it had just said again there, and would not say what it won in a race until it had
  (`holds`). On John's nodes on 11 December Seattle5 held 784,683 tickets from the race before and was silent after
  the next race; here three claimants holding about 150,000 each said their results 5 to 6 s late. In 0.38
  (`[WHAT_IT_SAID_AGAIN_IS_NOT_READ_BACK_V1]`) the calls that say them again answer how many are that SARA's there,
  and its read begins after them. **Recognise it:** reading your own truth back from the memory to learn what you
  already hold.
- **The claim store's threads waited on each other (to 0.38).** A SARA's reading threads and its calling thread
  shared state behind two conditions and two locks. To learn how far a sibling thread had read, a thread asked the
  RAM host for the family's newest id and waited on a condition for the sibling to report it. This stopped a run
  three times: 4 December, Seattle3B, two threads letting copies go; 5 December, a controller waiting for a count;
  11 December, Seattle5, a claimant waiting for its own read. Each was fixed where it showed, with a lock or a
  bound, and the next one came. John, 12 December: "This should not be happening. That is messaging." In 0.39
  (`[NO_THREAD_OF_A_SARA_WAITS_ON_ANOTHER_V1]`) each piece of state has one thread that writes it and the others read
  it as it stands; how far a read has got is that thread's own cell in the memory, and whoever needs it holds a read
  on the cell. **Recognise it:** a condition variable, or a lock two threads take turns on, inside a participant.
  One thread asking where another has got to is a message, whatever it is made of. Give the state one writer, and
  publish what must be known as a cell.
- **A call that waited for the RAM (to 0.39).** When a SARA's memory was gone, a call made through its store waited
  inside the store, on an event, until the SARA was on a memory again, and was then made there. 0.39 removed the
  waits between the store's threads and kept this one, described as "not on a thread". John, 12 December, on that
  sentence: "Not possible." The first answer offered was standby RAM managers so that a memory would always be
  there; he refused it: "No. If the ram is not available the service fails. It does not wait. This is not
  messaging." In 0.40 (`[A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1]`) the call raises `RamNotAvailable` at once
  and the store has no lock, condition or event. What happens next belongs to the program: it holds a read for the
  event (its SARA's presence tuple in the memory served now) and makes its call. **Recognise it:** a call that
  blocks until a service comes back is a request held in a queue for a server, which is messaging. A memory that is
  not there is a failure the caller is told about.
- **Tracking unanswered calls (0.40, delivered and replaced the same day).** Once calls failed instead of waiting,
  a program made a failed claim again. A claim whose answer was lost had already consumed its ticket, so the new
  claim was answered "already consumed" and nobody had the ticket: 3 of 720 in the acceptance study's
  `split:claimant-in-flight`. 0.40 kept the number of the unanswered call so the ticket would answer the repeat as
  it had before; a next attempt kept a set of unanswered tickets and queried for each. Both were request-and-reply
  bookkeeping. John, 12 December: "A claim cannot fail. The claimant asks the ticket manager for the next ticket and
  it gets it." "The ticket must be first created and consumed from the ticket manager. After that it is a property
  of the claimant. You find out if one exists by querying for it." "This is basic OO stuff. Stop doing message
  passing and locks and contention." In 0.41 (`[A_CONSUMED_TICKET_IS_ITS_CLAIMANTS_V1]`) presenting a ticket is the
  claimant looking at its own copy; the ticket manager is called only to consume a ticket that is not yet the
  caller's, and its answer says who has it. No record of calls is kept. **Recognise it:** state named after a call
  ("unanswered", "retry number", "pending") is a message protocol. Ask whose property the thing is, and look there.
- **What a waiting claimant was sent (to 0.41).** A claimant with nothing to do held its read on the whole
  `worldshepherd` service, and the read's answer carried every row written since it last looked. John had ruled on
  2 December that the read only says there is activity, and again on 12 December: "The claimants should not be
  SENT anything. They should REQUEST the next ticket." "We have done this at least twice before. Why do you keep
  losing this." Nothing checked what a claimant is sent, so each rewrite drifted back to a read on a wider family.
  In 0.42 the ticket manager says it has tickets in one tuple and the claimant's read is on that family alone.
  **Recognise it:** a held read used as a signal must be on a tuple that carries nothing but the signal.
- **A wrong account of 10 MiB/s (12 December).** Asked what a 1,000,000-ticket run's 10 MiB/s at the RAM host was,
  the answer given was that every claimant is sent every ticket's row, "measured". The measurement was of the
  wrong session: 7.7 MB for 20,000 tickets was the creator's read of who its tickets went to. A claimant was sent
  about 390 bytes for each ticket it was given. Read which session a number belongs to before saying what it is.
- **Three programs that ended on John's nodes on 0.41 (12 December), all from the change to failing calls.**
  (1) A controller made its failed `register_many` again and ended with "duplicate ticket_id": the lots already
  answered were its own; fixed by `[A_TICKET_IT_CREATES_IS_ITS_OWN_FROM_THE_FIRST_V1]`. (2) A claimant ended with
  "the read on where worldshepherd's RAM is served was not taken at the SystemRam": that had been made an error in
  0.40 to stop a hang seen once in the sandbox, with its cause not found; the platform's wait already names the
  event for that case (the hosts file being written). (3) A claimant said "the RAM is not available" of a RAM host
  that had only not answered in time, because the store's test of its session was a read and a read timing out was
  taken as the session ended. **Recognise it:** when a failure moves from inside a library to its caller, read
  every path that used to be retried inside and ask what the caller's retry now does to it.
- **A RAM host that ran a machine out of memory (12 December, Seattle5).** The RAM was moved to Seattle5 while
  five claimants held 1,524,293 tickets between them, about 1,000,000 from a run already finished. They said them
  all again; the RAM manager went from 13 MB to 3,979 MB in 80 s, 2.7 KB a ticket, on a machine with 4,465 MB
  available, and the machine spent the next seven minutes 92 to 96% in disk wait with nothing on it answering.
  Not fixed in 0.42. What has to change: what a ticket costs in the RAM manager, and how long a finished ticket is
  kept and said again.
- **The creator's read and the creator's word (2 to 12 December; removed in 0.43).** A creator held a read on the
  whole `ticketmanager` service to learn who won each of its tickets, published how far that read had got, said who
  it had seen win in every new memory (`op=saw`, `(worldshepherd, created.<creator>)`), and the race's verdict
  waited on that read. On John's nodes on 12 December the last step of a 100,000-ticket run took 0.4 s with no RAM
  move, 8.5 s and 24.6 s with one, and 99.9 s with three: in each new memory the creator was sent every ticket
  every claimant asserted, from every run they still held, and kept its own. Asked why, the answer was that the
  creator is not in the tuple's address; the proposals were to stop claimants asserting tickets their creator had
  seen ("very very wrong") and to re-address the tuple by creator. John: "The creator does not need shit. Not one
  thing." "You are doing unnecessary work and you're letting 'rulings' get in the way of engineering. Just because
  I said something over a week ago does not mean it still applies. You have made this whole thing about 100X as
  complicated as it needs to be." "Creator creates the tuples. Claimant claims the tuple. On failover, creator does
  NOTHING unless it needs to create more tickets. On failover, claimants assert their ownership." "There is no race
  and there are no orphans, save those never claimed. The creator creates them. The ticket manager hands them out.
  The claimants claim and assert them. The claimants delete them when they are done." 0.43 removed the read, the
  word, the progress cell and the three acceptance cases that tested the word (356 lines out, 153 in, across the
  RAM manager, the store, the race and the study), and added `done`. **Recognise it:** a participant that is told
  things it has no use for. Ask what each participant does with what it is sent; if the answer is "checks", it
  should not be sent it. And an earlier ruling is evidence of what was wanted then, not a constraint on the design
  now: when two disagree, build the simpler one and say so.
- **The library edited where it is built to (0.40, before it was delivered).** `lib/ribbit.py` is copied from
  `node/ribbit.py` by the Makefile, and the tarball packs `node/ribbit.py`. `RamNotAvailable` was added to the copy
  in `lib/`; a node would have had a library without it. One test had also been loading the kart example's
  `ribbit.py` through its path and passed only while the two files agreed. Edit `node/ribbit.py`; tests load the
  Role's own library.

## Not determined

- Why Seattle7's session to the RAM host ended three times about 5 seconds apart at 07:55 on 3 December 2026.
- Why BABox locked up on 3 December 2026.
- Why the RAM moved three times in three minutes on 4 December 2026 (BAMacBook to Seattle3B at 12:17:21 Eastern,
  back at 12:19:00, to Seattle3B again at 12:20:12).
- Why Seattle7's session to the RAM host on Seattle3B ended three times, 6 seconds apart, after a 200-ticket run on
  4 December 2026 (09:35:22, 09:35:28, 09:35:34 Pacific), while it was idle.
- Why the controller's read of who won took 41.4 s after the RAM host was changed during the 100,000-ticket run of
  4 December 2026 (5 s in the replay).

## The rules that came up more than once

1. A participant writes its own truth, once, in its own space. Nobody writes into another's.
2. Nothing asks and waits. Held reads are the only trigger.
3. When the memory is replaced, each owner says its own again. Nothing is restored from anywhere else.
4. Key state by the thing itself (the memory, the machine), never by the connection to it.
5. Connected does not mean working. Slow does not mean gone.
6. Make a thing a kind that cannot do the wrong thing. Do not put a check in front of it.
7. When the cause is not known, say so, instrument, and run until it shows.
8. The incumbent's tests judge the work. A failing test after a rule change means the test changes.
9. No call, read or write, may grow with everything so far. No number of seconds may stand for "it has stopped".

## 33. Removing the 5-second limits from a RAM socket, with nothing in their place (5 Dec 2026): taken back

**The rule it was for.** John Fawcett, 4 Dec 2026: "The only way the RAM goes down is a closed socket, as in a socket
error. Just being slow is not an error." Every RAM socket, at both ends (`ribbit/cpp/src/ram_host.cpp`, `serve`;
`ribbit/cpp/src/frogram.cpp`, the connect), sets TCP keepalive (idle 2 s, 3 probes 1 s apart) and
`TCP_USER_TIMEOUT` 5000 ms (`[KEEPALIVE_5S_V1]`). On 5 Dec, in a 4,000,000-ticket run on his nodes, New-York-2's
session to a RAM host that was up was closed by the far end after lots of 4.9 s on a 150 to 300 ms path.

**What was tried.** Both settings were deleted at both ends (commit 9866a0cb).

**What happened.** The full simulator failed 3 of 46 tiers: `admin_state_tier --run all` ("while Seattle3B is away
... NOT every end is on it after 20 s"), `roles_exercise_tier --step system`, and with them the split-and-merge
checks. In those tiers a machine goes away without closing its sockets. With the limits gone, nothing told the other
ends the machine was gone: their sockets stayed open and they waited. With the limits restored (commit reverting
9866a0cb) the same two tiers passed, 28 of 28 and 21 of 21.

**What this means for whoever does it next.** The limit cannot simply be deleted. It is the only thing that ends a
session to a machine that vanished. To meet the rule, replace it with the platform's own event: a machine whose
capability tuple is gone from the SystemRam has its sessions closed (the RAM host must be told, by `fdf-app`, which
machines are gone; a client must leave a RAM host when the SystemRam says the RAM is served elsewhere). Then remove
the socket limits. Do not remove them first.

**What was built in its place, the same day, and removed the next.** A file of the machines that are up, written by
`fdf-app`, by which the RAM host and each client ended the sessions of a machine that had left (WorldShepherd 0.29,
commit 22176af3). It was removed on 6 Dec with the sockets it served: entry 35. A program's socket is now to its own
machine, and the wire reports a machine that has gone.

## 34. Saying a failover as runs and bitmaps (5 Dec 2026): taken out

A parallel session rewrote the reassert after a RAM loss (commit dfc6f681): a creator said its issuance as a run
`{run, base, count, exp}` (`op=run`) and each SARA said its wins as a bitmap over the run's index (`op=won`), with
every ticket's id and digest regenerated from `(run, k)`. It was taken out (commit c6be317a) for three reasons read
in the code. (1) The derivation is the race harness's (`harness/race.py`, `ticket_ids`: `<run>-<k>-<hash>`).
Brandon Davis's SARA makes ticket ids with `secrets.token_hex(24)` (`connector_ticket_lifecycle.py`): random, with
no run and no index, so `_run_and_k` raised on the first real ticket. (2) A set carried one expiry, one creator and
one claim time, so tickets that differed were said wrong: `harness/test_the_ram_moves_during_a_run.py` failed, with
none of the won tickets standing consumed in the new memory. (3) A bitmap is small only because the harness's ids can
be regenerated; real tickets would cross at full size, so the race would measure what production never does.
The goal stands (John Fawcett, 5 Dec 2026: "on split, the RAM does not need to reassert the world"). The way to it is
to say fewer tickets: each won ticket once, by its winner; the creator only for a winner whose machine is gone.
The rename from the same session was kept: the session library is `libworldshepherd.so`.

## 35. A Role's RAM manager reached by sockets of its own beside the wire (4 to 6 Dec 2026): removed

**What was built.** WorldShepherd's RAM manager listens on its own port (38035). From the first build, a SARA's
session library dialed that port on the manager's machine itself: three TCP connections from each program on each
machine straight to the manager, beside the node's one permanent connection (proxy to daemon). On 4 Dec John Fawcett
ruled "ALL client-server communications are from a client to a RAM host of one sort or another. As such, there is a
dedicated socket and all the rules apply", meaning the Role's protocol, cipher and key apply to that traffic. It was
read as "seal those sockets", and five things were built on them in two days:

1. a second frame on the RAM sockets: `ribbit/cpp/src/role_channel.cpp` and `sealed_stream.cpp` linked into the RAM
   host and the session library, a Java `RoleFrame` and a Python `roleframe` for the other clients;
2. a second way of giving that frame the Role's setting: `fdf-app` read it and wrote a file the RAM host watched and
   copied into its own memory, where every client held a read on it;
3. a door operation that sealed the Role's secret to a device so the device could seal its own socket;
4. 5-second kernel limits on those sockets, then (5 Dec) a file of machines that are up, written by `fdf-app`, by
   which the RAM host and each client ended the sessions of a machine that had left;
5. tests of each of these.

**Why it was wrong.** John's design, restated on 6 Dec: "Each RAM client is a library on the client machines. Its job
is to make the connection to the RAM manager it is using. That happens on both sides of the wire, but the wire itself
is set up between the proxy and daemon." And on 30 Nov, already: "We divert the previous port specific traffic to use
the permanent socket." A Role's port exists only between a program and its own machine. Told on 6 Dec that the
Role's RAM on its own port was a separate socket, he answered: "No it is not a separate socket." The wire already
carried each Role as its own sequence under its own protocol, cipher and key, with the setting in the Role's own
memory, and had worked on his nodes since 22 Nov. Everything in the list above duplicated it, and each duplicate had
its own faults (entries 36 and 37).

**What replaced it.** `core/role_stream.py`: the node diverts a connection to a Role's port to its proxy; it crosses
on the framed connection as that Role's sequence; the daemon hands it to the manager. All five items were deleted.
The rule: before building anything for a Role, find what the wire already does for it.

## 36. fdf-app read a Role's setting from the ControlRam (4 to 6 Dec 2026): it read a name nothing writes

Part of item 2 of entry 35. `fdf-app` read the tuple `(channel, setting.<role>)` in the ControlRam. The Admin's
command (`core/channel_admin.py set`) writes a Role's setting in the Role's own memory, as
`(channel, SD:setting.<role>)`; the ControlRam holds nothing of any Role. So on a node no RAM host was ever given a
setting, and a protocol or cipher an Admin set never reached the RAM sockets. It went unseen because
`tools/test_fdf_app.py` wrote the tuple by hand at the name `fdf-app` read. John's races of 6 Dec showed it: he
changed protocol and cipher during them and every line said `tcp`, `aes-256-gcm`. The rule: a test makes its input
the way the product does.

## 37. A setting's number taken through a double (4 to 6 Dec 2026)

Part of item 1 of entry 35. `role_channel.cpp` turned a setting's fields into text for its check. A number went
through a `double`; the Admin's command draws a 62-bit number, which came out as another number, so the check failed
and every sealed setting would have been ignored. The tests wrote seven-digit numbers. The rule: test with values of
the size the product makes.

## 38. A Role's secret made from the admin's password (4 to 6 Dec 2026): replaced by the Role's own phrase

**What was built.** On 4 Dec John Fawcett sealed WorldShepherd from its Admin app and the serving machine answered
"this machine holds no secret for 'worldshepherd'": placing the secret had been left as a step done by hand on every
node. To remove the step, `fdf-app` made the Role's secret on each machine from the Role's admin key (the admin's
password through PBKDF2): HMAC-SHA384(admin key, "fdf-channel-secret", role). The Admin apps made the same value on
the device.

**Why it was wrong.** The admin key's check value, HMAC(admin key, "fdf-admin-check"), is in the Role's configuration
tuple in the ControlRam, where every machine reads it, so that an Admin app can check a typed password. With the
Role's secret made from the same key, anyone who could read that tuple could test guesses of the password offline,
and a right guess gave the secret that seals the Role's traffic. John, 6 Dec 2026, on the first fix proposed (a
random secret): "The role's secret needs to be something a human can remember"; and on anything computed from it
kept where every machine reads it: "Why are you putting it in open memory?"

**What replaced it.** The Role's secret is the Role's own phrase (`core/channel_admin.py phrase ROLE`, or asked for
by `fdf-app install`; `fdf-app install ROLE --secret-phrase PHRASE` unattended). PBKDF2-HMAC-SHA256 over the phrase,
salted with the Role's name, 600,000 rounds, gives the secret; it is kept only in the node's secrets directory. The
phrase is not kept, and nothing made from the phrase or the secret is written to any memory, tuple or log: a machine
knows the phrase was right because the Role opens. It still reaches another machine by FrogNet secret line or QR code
(`line`, `take`). `fdf-app` and the Admin apps make no secret. A machine that already holds a secret keeps it. The
rule: nothing that guards a Role is computed from something whose check is public.


## A count made by going through the SARA's own copies while its other threads wrote them (0.43, removed in 0.44)

**What was built.** A SARA keeps its own copy of every ticket it created or was given in one Python dict
(`RibbitClaimStore._mine`). Its claim threads put copies in and take them out with single dict operations, which is
safe without a lock. Four places that only wanted a number for a log line or for the presence tuple counted the
copies with `len([1 for (op, _) in self._mine if op == "claim"])`: a loop over the dict itself.

**What happened.** John's nodes, 12 Dec 2026, a 1,000,000-ticket race on 0.43 with the RAM moved twice. On the
second move Seattle5's attach thread (the one thread that puts a SARA on the next memory) ran that count while its
claim threads were still being given tickets. Python raised `RuntimeError: dictionary changed size during
iteration` inside the thread and the thread ended. The program stayed up. Its main thread held a read on its own
presence tuple, which nothing would ever write, and printed every 30 s that the SARA "is saying its own again
there". The controller waited for Seattle5's result without end, because its machine was up.

**Why it was wrong.** Single operations on a dict another thread writes are safe; going through it is not one
operation. And a SARA that has lost its attach thread cannot do anything, yet nothing ended it or said so.

**What replaced it.** `_how_many(op)` counts over `list(self._mine)`, a copy of the keys taken in one step
([A_COUNT_IS_OF_A_COPY_OF_THE_KEYS_V1], `harness/test_a_count_is_of_a_copy_of_the_keys.py`). Each of the store's own
threads runs inside `_or_this_program_ends`: if one ends on an error in the program, it prints `[WS-ENDED]` with the
traceback and the program exits with status 70 ([A_SARA_WITHOUT_ONE_OF_ITS_THREADS_ENDS_V1]). The rule: anything
shared between a SARA's threads is read by single operations or from a one-step copy, never by a loop over it.


## Tickets nobody was assigned were left behind when the RAM moved (2 Dec 2026 to 0.44, replaced in 0.45)

**What was built.** On 2 Dec John Fawcett ruled: "Tickets not claimed are not brought forward after a split or merge.
Why would they be?" Only claimants asserted. The creator had been asserting everything it had registered, which made
tickets twice; that was removed, and nothing asserted the unassigned ones.

**What happened.** On 12 Dec a race of 1,000,000 tickets over seven machines, with the RAM moved five times, assigned
996,518 once each and 3,482 to nobody. Nothing was assigned twice.

**Why it was changed.** On 23 Dec John asked for "the ticket manager host" to "reassert the unassigned tickets after a
split". It follows from the pattern: every object is asserted by its owner, and until a ticket is assigned the ticket
manager is its owner. The mistake before was who asserted (the creator, which does not know what became of a ticket),
not that something did.

**What was wrong on the way.** Three things, each found by counting tickets and not by reading:

- *The manager was not what lost most of them.* With it asserting, 3,170 of 200,000 were still nobody's. A call that
  failed because the RAM moved may have been run or not, and its creator could not tell, so it registered again as
  "outcome unknown", which nobody is ever given. And when 1,000 calls were in flight and one failed, the answers to the
  others were dropped, with the tickets they gave. A RAM host that leaves now says how many of a session's requests it
  ran, after the last answer, and a client keeps what was answered.
- *The signal went to the wrong thread.* The flight recorder's watch thread starts before `main` and blocked nothing, so
  the kernel gave it SIGUSR1 and the process died. SIGTERM had been going the same way for weeks, unnoticed because the
  process was meant to end. A thread started before `main` blocks every signal the program waits for.
- *The session's writer could end with an answer still queued*: it looked at its queue, then at whether the session was
  closing. It looks at whether it is closing first, then empties the queue.

**The rule.** An object is asserted by its owner, and it has an owner at every moment. A call that fails says whether
it was run, or its caller cannot act on the failure.


## A job took its value from anyone (11 Dec 2026 to 0.45, replaced in 0.46)

**What was built.** The job took the first complete run any adapter said under its tag. Nothing said which adapter was
producing it. With one adapter that is the same thing as having an owner, and every test had one, or had several that
each stood for a different provider.

**What happened.** On 26 Dec Brandon's QCRYPTO decision was put in the memory as a job and its ownership was tested. While
one participant was executing it, another's result became its value. When the RAM moved, the participant that attached
first decided the value, and an executed decision came back with a different result. With three adapters, 20,000 jobs
were run 59,984 times. The RAM host also took a decision that said `execution_authority: true`, because the rule against
it was only in his Python.

**What replaced it.** `[A_JOB_HAS_AN_OWNER_V1]`: the job makes a ticket for itself and takes its value from whoever wins it. The
ticket object already guaranteed one owner. `[A_QCRYPTO_DECISION_FOLLOWS_ITS_TEMPLATE_V1]`: the decision's template is in the RAM
host. The same three adapters then ran 40,000 jobs 40,000 times, with the RAM moved five times.

**What was wrong on the way.** Three things, each found by running it:

- *What it owned was asserted in one call* (`op=again`, a line a job). That is entry 24's mistake. The session keeps a
  template for each shape of call, and each of the thousands of small calls behind it was coded against the large one:
  an adapter went from 144 MB to over 3 GB and was killed. It is now a call a job, all the same size.
- *The job was asserted before its result.* For an instant an executed job said it was to be produced. Its owner now says
  the result first, and the job looks at its owner's tuple before it says so.
- *The version was raised in the RAM host and not in the store.* The race refuses to run on a mix of builds, and did.

**The rule.** Anything that more than one participant can produce has an owner, and the object itself takes nothing from
anyone else. If a test for it has only one participant, it has not tested that.


## A session freed under a thread still using it (29 Dec 2026, found and replaced before release)

**What was built.** `qcrypto_signer.py` signs each request on its own thread, and its `end()` closed the session from whatever
thread called it.

**What happened.** The first run of its test passed. Repeated, about one in three aborted ("double free or corruption"): the
serving thread found the session ended and closed it while `end()` was closing it too. A signing thread writing at that
moment was open to the same thing.

**What replaced it.** Any thread may end a session (`Memory.end()`): every call on it then fails. It is freed when the last
thread that has it lets it go. There is no lock. 40 repeats passed.

**The rule.** `Memory.close()` frees. Only a thread that knows nobody else has the session may call it. And a test with threads
in it is run many times before it is believed.


## A reader of a family's log was handed a value already freed (found 11 Dec 2026, left; fixed 23 Dec 2026)

**What happened.** The audit of 11 Dec found it and showed it with a test (`cpp/tests/audit_memory.cpp freed`): a
reader that comes from behind, at the instant a row is being written, is given a value let go two writes before. It was
reported as finding F1 of ten and not fixed. On 23 Dec a RAM host ended by itself twice in ordinary races, once with
SIGSEGV in `Memory::read_log` and once with `bad_alloc`, and 902 tickets went with it.

**Why it happened.** A slot of the log keeps its pointer after its value is let go. The reader passed a slot over only
if the row's current value had a place further on, and while a value is landing it has no place yet.

**What replaced it.** `[A_READER_IS_GIVEN_NO_VALUE_LET_GO_V1]`: a slot is given only if it holds the row's current value,
or the current one has no place yet and the slot holds the one it took the place of.

**The rule.** A finding that crashes a RAM host is fixed when it is found. A list of ten findings with the crash among
them reads as a list of ten opinions.


## A trial program that passed its tests and was messages (30 Dec 2026, replaced before release)

**What was built.** `reproduction_trial.py` 0.1 ran Brandon Davis's package on several machines. Its controller wrote a request that
listed the machines, set a "stopped" flag in it and waited for that write to be confirmed, and had a command that told
the machines to end. Each machine returned its files as one ZIP, in base64, in numbered pieces. Two threads shared one
session under a lock. It also took a RAM host's address, and slept and tried again there.

**What happened.** Every check passed, the RAM moving during a run included. Read against the model, each part named above
was a message, a second owner or a place where a name belongs.

**What replaced it.** 0.2: the request belongs to the controller's session and goes when it goes, so there is no stop and no
command to end. Whoever sees the request runs it. A file is one tuple named by its path. Each thread has its own place
in the RAM and its own facts, and there is no lock. The RAM is found by name only. The kinds of trial, and the altered
package, are classes.

**One more, in 0.2, replaced in 0.3.** The working thread recorded the RAM's move when it next touched its session, seconds late, beside
the machine's own record of it. The test looked for the words and not their order. The move is the machine's fact: its
read is held and sees it at once.

**One more, in 0.4, replaced in 0.5.** A machine said it was ready when jsonschema's version could be read. A copy compiled for another
Python has the right version and does not load, so two machines said ready and their runs failed. It now loads it, and
keeps a copy of its own for each version of Python. The first run over the wire (`simulation/reproduction_trial_tier.py`)
found this. The direct test had not; it now begins with a copy that does not load.

**The rule.** Passing tests do not show that the model was followed. Read the code for it separately, fact by fact: who owns
it, who reads it, what wakes them.
