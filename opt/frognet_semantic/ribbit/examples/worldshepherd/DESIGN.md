# WorldShepherd SARA on the memory: the design (0.45, 23 December 2026)

This is the design as the code is now. How it came to be this way is in `ARCHITECTURAL-HISTORY.md`. What it measured is
in `RESULTS.md` and `ACCEPTANCE.md`. What it changed from SARA's own stores is in `WHAT-CHANGED-FROM-SARA.md`.

## The model

John Fawcett, 12 December 2026: "There is no race and there are no orphans, save those never claimed. The creator
creates them. The ticket manager hands them out. The claimants claim and assert them. The claimants delete them
when they are done."

| Who | Does | On failover |
|---|---|---|
| The creator | creates tickets (`register`) | nothing, unless it has more tickets to create |
| The ticket manager (the Role's RAM manager) | hands the next ticket to whoever asks (`next_tickets`); says it has some in one tuple, `(worldshepherd, available, tickets)` | starts empty on the machine the election names |
| A claimant | asks for the next ticket and owns it: `(ticketmanager, <owner>, <ticket>)` and its own copy. Deletes it when it is done (`done`) | asserts every ticket it owns (`op=again`) |

A ticket's value carries who created it (`by`) and its owner is its address, so anything that reads a ticket knows
both. Nobody is sent a ticket it did not ask for. A ticket never claimed is not carried to a new memory. Brandon's
contract adds `claim` of a ticket by name: the same assignment, asked for by name.

Everything below is how that is built.

## What was converted

Incumbent: Brandon Ray Davis's SARA, `github.com/Bdavis1390/Sara_pro`, branch
`worldshepherd/connectors-distributed-claim-contract-v1-20260913`: the connector read-ticket ledger. A SARA issues a
read ticket (single use, 5 to 300 seconds). The host about to execute it claims it. Exactly one claim may succeed,
wherever the claimants are.

Contract kept, unmodified: `SharedClaimStore` (`register`, `claim`, `status`), `SharedReadTicketLedger`,
`ReadExecutionBroker`, the ticket format, the reason strings, and the branch's five connector test files (31 tests).

## The parts

```mermaid
flowchart LR
  subgraph any machine
    C[creator: RibbitClaimStore]
    K[claimant: RibbitClaimStore]
  end
  subgraph the machine the network elected
    R[worldshepherd-ram: the Role's RAM host, the tickets in it]
  end
  S[(SystemRam)]
  A[Admin app]
  C -- "op=issue" --> R
  K -- "op=next" --> R
  R -- "(ticketmanager, winner, ticket)" --> K
  R -- "(ticketmanager, *, ticket)" --> C
  A -- "the Role's configuration" --> S
  S -- "where the RAM is served; which machines are up" --> C
  S --> K
```

- **The Role.** `worldshepherd`, defined in `role.json`. It has one RAM, `general`, served by the Role's own RAM host,
  `worldshepherd-ram`, which `fdf-app` starts on the machine the network elects (`[THE_RAM_IS_A_SERVICE_V1]`). Nobody
  is given an address: a program finds the RAM with `fdf_appram.where`, and holds a read on what `fdf-app` says it
  serves when nothing listens yet.
- **`worldshepherd_ram.cpp`.** The platform's RAM host with the tickets in it. A ticket is an object there
  (`[A_TICKET_IS_AN_OBJECT_V1]`). Nothing is locked, nothing is searched for but a ticket by its id, and nothing is
  freed while the memory lives. It keeps no file.
- **`ribbit_claim_store.py`.** `RibbitClaimStore`, a `SharedClaimStore`. One session to the RAM host, many calls in
  flight on it. It is what a creator and a claimant both use.
- **`ticket_sql.py`.** Brandon's `PostgresClaimStore`, unmodified, with no PostgreSQL: its four SQL statements are done
  on the same tickets, and any other statement is refused by name.

## A ticket's life

```mermaid
stateDiagram-v2
  [*] --> Unassigned: op=issue (the creator)
  Unassigned --> Granted: op=next (a claimant is given it), or op=claim by its name
  Unassigned --> Expired: its time is past, by the RAM host's clock
  Granted --> [*]
  Expired --> [*]
```

| truth | owner (its one writer) | where it lives | readers, and their trigger |
|---|---|---|---|
| the ticket: digest, expiry, creator, winner | the ticket | one record in `worldshepherd-ram`, found by its id; its creation and its winner are each set once by one compare-and-swap | `op=status` |
| a ticket nobody has been assigned | the ticket | `(worldshepherd, unassigned, <ticket>)` `{"sha","exp","by","bn"}`, from its creation until it is assigned or its time is past | anyone, to see whether there are any; a waiting claimant's held read on the service is its trigger |
| which ticket is next | the RAM host | a first-in-first-out list of the tickets created here (`Unassigned`: appended once each, taken once each, lock-free) | `op=next` |
| a ticket assigned | the ticket | `(ticketmanager, <winner>, <ticket>)` `{"ticket","sha","exp","by","bn","claim","at"}` | its owner (a read on its own family); anyone, by its address |
| the tickets I own | the claimant | in its own process, made from the grant; dropped when it is done with the ticket (`done`), or ten minutes after the ticket's expiry | itself, to assert them after a failover |
| that I am here, and what I am doing | each participant | `(worldshepherd, sara, <who>)` | the others; the Admin app's Participants panel |

The operations, each one call on the caller's session:

    op=issue  {"who","ticket","sha","exp","n"[,"again":1]}  -> {"state"}
    op=next   {"who","n"[,"again":1]}                       -> {"ticket": the caller's granted tuple, or null}
    op=claim  {"who","ticket","sha","at","n"[,"held":1]}    -> {"outcome": claimed|consumed|digest|expired|absent|unknown, "state"}
    op=again  a line {"who"}, then a line for each ticket the caller holds
    op=unassigned  a line {"who"[,"again":1]}, then a line {"ticket","sha","exp","by","bn"} for each ticket a ticket
              manager that has left says nobody was assigned      -> {"memory", "taken"}
    op=status {"ticket"}                                    -> how the ticket stands

- **Creating.** A request for a ticket is a call to the RAM host. The caller is nothing at that point, neither a
  claimant nor anything else. The ticket is created and written into the unassigned family.
- **Being given one.** A claimant asks for the next available ticket and is given one or told there is none
  (`[A_TICKET_IS_UNASSIGNED_UNTIL_IT_IS_ASSIGNED_V1]`). Nobody else is given that ticket, so nobody asks for a ticket
  that is taken, and nobody reads every ticket (`[NOBODY_READS_EVERY_TICKET_V1]`). Told there is none, the claimant
  holds a read on the service and asks again when something is written.
- **Claiming by name.** `op=claim` is SARA's contract and Brandon's tests use it. The ticket takes the first valid
  claim. It refuses in this order: no such ticket; another digest; past its expiry; a winner already; its outcome
  unknown (below).
- **The grant.** The ticket writes the winner's tuple (`[THE_WINNER_IS_GRANTED_ITS_TICKET_V1]`). That tuple is "just
  enough to construct the object": a claimant's own copy of a ticket exists only once it holds the ticket.
- **Names.** `<who>` is the store's name and a random token made when it opens. A name belongs to the session that
  first used it, and an operation is refused unless `<who>` is the calling session's
  (`[A_SARA_WRITES_ONLY_ITS_OWN_SPACE_V1]`). `<n>` numbers the call; a call made again carries the same `<n>` and is
  answered as before.

## When nobody is waiting for a ticket (`[WHEN_NO_READER_V1]`, a platform feature)

A Role names the tuple families it sets, in `role.json` `"families"`. Its admin says what a write into each does when
nobody holds a read on it. There are four policies:

| policy | a write that finds no reader |
|---|---|
| none (No action, the default, and every family a Role does not name) | is written like any other. Writing into memory that nobody reads is not an error. |
| hold | is written, and counted (`families.<f>.held` in the RAM host's stats) |
| drop | is not written; the caller is told it was |
| error | is refused: 409 `ENOREADER` |

WorldShepherd names one family, `worldshepherd.unassigned`, and its default is hold: a ticket created while no claimant
is waiting is kept and given to the first claimant back. `fdf-app` hands the policies to the RAM host in a file
(`RIBBIT_FAMILIES`) and sends it SIGHUP when the admin changes one; the memory is kept. The Admin app's Tuple Config
tab is where the admin chooses.

## When the memory moves (`[A_SARA_REASSERTS_ITS_OWN_V1]`)

Find the current RAM, say your own again, hold your reads again, and proceed. Nothing is filed and nothing is restored.

- A participant holds a read on the participants' family. That read ending is the event.
- A new memory is told from the old one by when its RAM host started, said to the microsecond.
- **Every ticket is brought forward by its owner.** A ticket has one owner at every moment: the ticket manager until it
  is assigned, its claimant from then on. The ticket manager asserts the ones nobody was assigned (next section). Each
  claimant asserts the tickets it owns (`op=again`); a creator says nothing:
  1,000 lines to a call, every call launched at once on its one session, and no answer examined
  (`[ITS_OWN_IS_SAID_AGAIN_ALL_AT_ONCE_V1]`). The one check is a count, after everything is sent: a claimant compares
  how many tickets its own family in the new memory holds with how many it said, from the read it already holds,
  and records it.
- **A ticket brought into a new memory is not granted again** (`[A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1]`). It is a
  different kind of ticket (`BroughtFromAnEarlierMemory`) with no way to take a new claim. There is no guard: the
  operation that makes the ticket makes it of its kind. A claim on it is answered `unknown` in its life and `expired`
  after.
- **What a call that failed did is known when its RAM host left** (`[A_RAM_HOST_SAYS_WHAT_IT_RAN_V1]`,
  `[WHAT_WAS_ANSWERED_IS_KEPT_V1]`). A RAM host that leaves runs the requests it has read, sends their answers, and then
  one last frame on each session: how many requests it ran. A call it ran has its answer, and a claimant keeps the
  tickets those answers gave it, although others of the same lot failed. A call it did not run fails with "the RAM
  host left before it ran this request": it had no effect, so a registration made again after it is a new ticket.
- **A registration made again in another memory is not a new ticket**
  (`[A_REGISTRATION_MADE_AGAIN_IN_ANOTHER_MEMORY_IS_NOT_A_NEW_TICKET_V1]`). It is marked `"again"` and made as brought from
  an earlier memory.
- **A call is not first made in a memory known gone** (`[A_CALL_IS_NOT_FIRST_MADE_IN_A_MEMORY_KNOWN_GONE_V1]`). Once a
  participant's own read has told it the memory is gone, its calls wait for the next memory and are first made there. A
  call already on its way when the memory went is one that was sent before.
- The first to assert a ticket owns it in the new memory: the memory has only a claimant's word
  (`ACCEPTANCE.md`, `access:asserted-by-another`).

## The ticket manager leaves (0.45, 23 Dec 2026) `[THE_TICKET_MANAGER_ASSERTS_ITS_UNASSIGNED_TICKETS_V1]`

When a machine serves the Role's RAM no longer and goes on running (two networks merged, or the Role's admin moved
the RAM), its ticket manager asserts the tickets nobody was assigned in the RAM that is served now, and ends.

1. The election names another machine. The `fdf-app` on this one tells its RAM host with SIGUSR1, and keeps the RAM's
   present address in a file the RAM host was given when it started (`RIBBIT_LEAVING`). It does not wait for it.
2. The RAM host listens no more. It runs what its sessions have already sent, answers it, says how much it ran, and
   ends each session. A session whose far end takes nothing is closed after two seconds (`[A_RAM_HOST_LEAVES_V1]`).
   From here it can assign nothing.
3. It takes every ticket out of its unassigned queue, leaves out those whose time is past, opens a session to the RAM
   that is served now, as any participant does, and says them: `op=unassigned`, 1,000 to a call, every call at once.
4. Each is made there as a ticket issued there (`StillUnassigned`): it is listed, it is in the queue, and a claimant is
   given it once. It keeps its creator, its digest and its expiry.
5. It ends when every call has been answered, or when its last ticket has expired. Until the RAM is served it tries
   again every quarter second.

| what meets it there | what happens |
|---|---|
| the ticket is not there | it is made and is to be had |
| a claimant has asserted that ticket, before or after | the claimant has it; nobody else is given it |
| its creator registered it again there, its outcome unknown | the manager's word is the outcome: nobody was assigned it, so it is to be had |
| the call was not answered, and the same memory answers next | it is said again; what is there already is kept |
| the call was not answered, and another memory answers next | it is said with `again`: it may have been assigned in the memory that is gone, so it is kept there as unknown and given to nobody |

A RAM host that is killed, or whose machine is lost, asserts nothing: its unassigned tickets are lost with it and
their creator learns it when they expire. At a split nothing is asserted, because the machine that served is still
serving its own side. Measured on two cores: 100,000 tickets are asserted 1.04 s after the machine is told, 1,000,000
after 13.5 s. In 500,000 tickets created and claimed while the RAM moved five times, each was assigned once and none
was lost (`harness/test_the_unassigned_tickets_are_asserted.py`).

## Each sender paces itself (`[THE_SENDER_PACES_ITSELF_V1]`, `[SLOW_IS_NOT_GONE_V1]`)

Each machine throttles its own side from the measured performance of the other side.

- **The window** (`Pace`). A participant sends its calls in lots and times each lot with its own clock. It begins at
  32 calls at once. A full lot answered within 0.5 s doubles it, to at most 1,000. A lot that took over 2 s halves
  it, to at least 1. Registering, claiming by name and asking for the next ticket all go through it.
- **Slow.** A call not answered in its time on a session that is up is made again after a pause: a quarter of a
  second, doubling to 8 s, for as long as the session is up. `op=next` made again says `"again": 1` and is given the
  ticket it was given the first time.
- **Gone.** The session's socket ended. Pause a quarter of a second and attach again. The same RAM host is the same
  memory, carried on. Another is the next memory. Nothing there is `NoRamManager`.
- **What a claimant holds** is what its granted tuples say, whatever became of an answer.

The rule is the core's (`core/pace.py`): the proxy uses it toward each peer's daemon and the daemon toward its
upstream. This store uses its lot-at-a-time form.

## Which machines take part (`[A_CANDIDATE_IS_A_MACHINE_THAT_IS_UP_V1]`)

- **A machine is up while it keeps saying so** (`[A_MACHINE_REASSERTS_ITS_CAPABILITY_EVERY_MINUTE_V1]`, the platform,
  fdf-app r66). Each machine's `fdf-app` writes its capability tuple `(fdf-app, can, <app>.<ram>.<guid>)` again once a
  minute, exactly as it is. The request and the answer are the same bytes each time, the SystemRam renews the tuple's
  written time, and no held read is woken. `fdfram.machines_now()` takes each machine's age against the newest
  capability tuple in the SystemRam, on the SystemRam's clock. Three writes behind (180 s) is not up.
- **The race's controller** (`harness/race.py`) reads that. A claimant names its machine in its `can` cell. One whose
  machine is not up is printed as `NOT A CANDIDATE` and left out.
- **The go names who is in the run** (`[THE_GO_NAMES_WHO_IS_IN_THE_RUN_V1]`). The controller's go cell carries the list
  of claimants the run is run with. A claimant it does not name sits that run out, and a result is counted only from
  a claimant it names.
- **A claimant is waited for while its machine is up.** There is no timer on a claimant. While the controller waits
  for a claimant to say it is ready, or to say what it won, it reads which machines are up again each time its held
  read ends with nothing new. A claimant whose machine is no longer up is printed as `NO LONGER WAITED FOR` and
  the run goes on; one that had not written its result is printed as `NOT HEARD FROM`, and the verdict is given
  from the tickets.
- **One build.** A claimant on another build stops the run before it starts, named, with what differs.

## What the logs record (`[WHAT_HAPPENED_CAN_BE_RUN_AGAIN_FROM_THE_LOGS_V1]`)

Every participant writes one `[WS-RECORD]` line of JSON for each thing that happens to it, with its own clock, its
name, and every number the event stood on. The lines go to the program's own record file,
`/var/log/frognet/records/<program>.<pid>.log`, and not to its terminal (`[RECORDS_ARE_THEIR_OWN_LEVEL_V1]`;
`FROGNET_RECORDS=-` puts them on the terminal):

| record | written by | carries |
|---|---|---|
| `reasserted` | a claimant | how many tickets it said again and how many its family in the new memory holds |
| `attached` | every participant | how long each part of it took (`phases`), where, where it was, why, which memory, whether it replaced another, when the RAM host started, the round trip in ms, how many tickets it issued and holds, each lot it said again (size, seconds, answered or not), seconds since its session ended |
| `session-ended` | every participant | where, what the session said, what it held, its window |
| `attach-not-finished`, `nothing-answers`, `slow` | every participant | what was said, after how long, the pause |
| `window` | every participant | the window before and after, the lot's size and time |
| `claimant`, `go`, `ready`, `given` (each 50,000), `result`, `sits-out` | a claimant | its machine, the go as read, its progress and rate, its result |
| `machines`, `not-a-candidate`, `run`, `ready-read`, `racing`, `registered`, `no-longer-waited-for`, `result-read`, `verdict` | the controller | every machine's capability age, the run's arguments and racers, each step, the whole result |

`harness/scenario_from_logs.py LOG...` reads these lines from any number of machines' logs and prints what happened
in order; with `--scenario` it writes the run as JSON: its tickets, each claimant's round trip, when each session
ended, when the memory was replaced. `harness/replay_scenario.py scenario.json` runs that on one machine: each
claimant behind a link as slow as its own, its session ended when it ended, the RAM host replaced when it was.
A RAM that moved to another machine is replayed as its RAM host ended and an empty one answering at the same
address. Why a RAM moved is the platform's to say (fdf-app's log) and is not in these records.

## The Admin app (`opt/fdf/src/role-admin`, with WorldShepherd's `admin/role.js`)

| tab | panels |
|---|---|
| General | Role (its one configuration), Machines (each machine and its answer) |
| Channel and RAM | RAM host (where the memory is served, and Change RAM host), Channel (protocol, sealing and cipher, a new key), Tuple families (each family the Role sets, its policy, and what is in force) |
| Metrics | Nodes (each machine, and whether it is up), Stats (the numbers every RAM host reports, and their rate), Export |
| WorldShepherd | Settings (the Role's own, when it has any), Numbers (what WorldShepherd's RAM host reports beyond the platform's), Participants (what each is doing: registering, claiming, gathering, checking, done), Tickets |

The four tabs are the Admin app's for every Role (`role-admin-2026-12-06-r9`, John Fawcett, 6 Dec 2026: "One tab for
general configuration, one for setting the parameters or forcing the ram, one general metrics, one role specific").
The fourth carries the Role's name; what is on it is what the Role declares.

Everything on Metrics and on the Role's own tab is read from memory. Nothing is asked of a machine or a program. What Brandon Davis asked to see
on 1 December 2026, and the counter or panel that shows each, is the table in `ACCEPTANCE.md`, "What is shown".

## How a program reaches WorldShepherd's RAM manager (0.31, 6 Dec 2026) [A_ROLES_PORT_RIDES_THE_WIRE_V1]

WorldShepherd's RAM manager is its own program (the ticket manager, `worldshepherd-ram`), started by the Role's
service on the Role's elected machine. It listens on the Role's port there and takes plain connections. A SARA, the
race, the Admin app and the door are RAM clients: each connects to the manager's address and port with the session
library and knows nothing else about the network.

On the manager's own machine that connection is the manager. On any other machine the node diverts it to its proxy
(`core/role_stream.py`; every machine that has the Role defines the Role's port and its firewall rule, written by the
Role's service). The proxy carries it on the one framed connection to the manager's machine as WorldShepherd's own
sequence, under WorldShepherd's protocol, cipher and key, and the daemon there hands it to the manager. The Role's
setting is in the Role's own memory; the wire's ends run it. Nothing in WorldShepherd seals anything or holds the
Role's secret.

When the framed connection to the manager's machine ends, or the manager stops, the program's socket is closed. That
closed socket is how a SARA learns its RAM is gone; it then attaches where the Role's RAM is served now and says
again what it owns. There is no time limit on a session and no list of machines.

Measured between three simulated machines (`simulation/role_port_tier.py`, check 4b): the manager on New-York-1, the
controller and two claimants on Seattle5 over the wire and sealed, one claimant on New-York-1; 20,000 tickets, each
won once, registered 3,293 a second and claimed 12,018 a second.

## A job: a value produced outside the memory (0.36, 11 Dec 2026) [A_JOB_IS_ITS_VALUE_V1]

The Role's second object. A job is one run of one circuit at an outside provider (Brandon Davis's hybrid quantum
jobs). The rule it is built to is `ARCHITECTURAL-HISTORY.md` entry 33. `JOB-INTERFACE.md` is the contract, written to
stand alone for whoever builds a provider's adapter.

```mermaid
flowchart LR
  H[a holder: ribbit_job.Job] -- "op=job (asks the job for its value)" --> J[the job, an object in worldshepherd-ram]
  J -- "(worldshepherd, job, id): to be produced" --> A[the provider's adapter: ribbit_job.Adapter]
  A -- "(provider, adapter, tag): what it saw at the provider; the jobs hold one read on (provider)" --> J
  J -- "(jobmanager, value, id)" --> H
  A <--> P[(the provider)]
```

| truth | owner (its one writer) | where it lives | readers, and their trigger |
|---|---|---|---|
| the job: its identity and its value | the job | one record in `worldshepherd-ram`, found by its tag; its identity and its value are each set once by one compare-and-swap | `op=job` |
| a job to be produced | the job | `(worldshepherd, job, <id>)`, whose value is the identity and nothing else, from when it is asked for and has no value until it has one | a provider's adapter, by a read held on the family |
| whose the job is | the job's ticket | the ticket named by the job's tag, made when the job is asked for; `(ticketmanager, <adapter>, <tag>)` once it is claimed | the job, which takes its value from that adapter alone |
| what the provider shows under a tag | the adapter | `(provider, <adapter>, <tag>)` `{"provider_id"[,"result","result_sha256"]}` | the jobs, by the one read they hold on `(provider)`; anyone who wants to know whether the provider has the run |
| the job's value | the job | `(jobmanager, value, <id>)` `{"job","tag","identity","provider_id","result","result_sha256","by"}`, written once | a holder, by a read held on `(jobmanager, value)`: naming one id, or the whole family for all its jobs |

- **Identity** (`[A_JOBS_IDENTITY_IS_ITS_TUPLES_JSON_V1]`, John, 11 Dec 2026: "The identity of the job is the JSON data
  pointed to by the job tuple"). One JSON object, whatever its asker says the job is. The Role names no field of it
  and reads none, except in a QCRYPTO decision (below). Its canonical text is its JSON with keys in order, no spaces, ASCII. Its id is the SHA-256 of
  `worldshepherd.job.v1`, a newline and the canonical text; its tag is the SHA-256 of `worldshepherd.tag.v1`, a
  newline and the id. Both are derived by anyone before anything runs. The tag is what the adapter labels the run with
  at the provider. A number in it is a whole number, and its top-level keys are ASCII (a standing read hands a tuple
  with any other top-level key to its reader as `{"value": null}`; found here, in `cpp/include/semtpl.hpp`'s path).
- **Asking.** `op=job <the identity> -> {"job","tag","value"}`. The caller is nothing. `value` is null when it is not
  there, and the job's tuple then says it is to be produced. Asking again, from the same holder or another, is the
  same question of the same object.
- **Not observed.** A read held on `(jobmanager, value, <id>)` that returns nothing says the value has not been observed. It
  never says the provider has no run.
- **One read for all the jobs** (`[THE_JOBS_HOLD_ONE_READ_V1]`; John, 11 Dec 2026: "You can hold a read on a generic
  family. You do not need to hold a specific instance. When something in the family fires, it carries the instance
  that caused the trigger with it, so you don't have to look shit up."). The jobs hold one read on the generic family
  `(provider)`, hooked when the RAM host starts, at the family's beginning (0.38). It is a `ramm::HeldRead`, the platform's held read that is an
  object (`[A_HELD_READ_IS_AN_OBJECT_V1]`, `cpp/include/ram_memory.hpp`): a write there fires it on a thread of the
  pool's, and each cell it is given carries its instance, the tag, and its value. The job of that tag is told. A
  waiting job holds nothing of its own. Measured on a two-core machine, 100,000 jobs waiting at once, all valued:
  one read, 23 threads in the RAM host, 528 MB.
- **Its owner** (`[A_JOB_HAS_AN_OWNER_V1]`, 0.46). The job makes a ticket for itself (`ForItsJob`, a kind of `Issue`), named by its
  tag and not in the queue `op=next` takes from. The adapter whose claim wins it owns the job. The ticket is the same
  object SARA's tickets are, so one owner is what it already guarantees. An adapter claims before it submits, so a job
  is run once however many adapters are present.
- **A QCRYPTO decision** (`[A_QCRYPTO_DECISION_FOLLOWS_ITS_TEMPLATE_V1]`, 0.46). An identity whose `schema` says it is one follows
  the template in `against_its_template` or is refused. The template is Brandon's own rule for a decision.
- **The value.** The job takes the first complete run its owner says under its tag. The job object keeps its identity
  and its value and nothing else: no submission, no state, no acknowledgement, no list of what was said, no note that
  it wrote its tuple. Whether it is listed to be produced is read from the memory.
- **Submitting** is the adapter's, never the job's: it submits where the provider keys on the tag, or where it has
  established that no run exists.
- **Another complete run under the tag** changes nothing in the job. Every adapter's tuple stays in the memory for
  anyone to read. How many runs a provider accepted is read from the provider's own ledger.
- **When the memory moves.** The owner asserts what it owns before it does anything else: its claim on the job's ticket,
  its own tuple, then the job. The job looks at its owner's tuple before it says it is to be produced, so an executed job
  is there with its value from the first. It is a call a job, all the same size and all launched at once. A holder's
  held read ends, and it asks the same job again.
- **Who writes what** (`[THE_APPS_RAM_HOST_DECIDES_ITS_WRITES_V1]`). Only the job writes its two tuples. An adapter's
  tuple is written only by the session that owns the adapter's name, and a result whose digest is not its own is
  refused. The write rule only says yes or no; it does not call the job.
- **Tuple family.** `worldshepherd.job` is the Role's second named family (`role.json`), set to hold: a job asked for
  while no adapter is reading is kept for the first adapter back.

`harness/test_a_job_is_its_value.py` is its test: 13 checks, two of them with Brandon's offline provider workbench.
`harness/test_a_qcrypto_decision_is_an_object.py` holds a QCRYPTO decision as a job: identity, ownership, appearance, the RAM
moving, the network splitting, the result, and authority.

## A signature is a job's value (29 Dec 2026) [A_SIGNATURE_IS_A_JOBS_VALUE_V1]

`qcrypto_signer.py` is Brandon's external custody signer on the job. The request is the job's identity, the signer is an
adapter that claims it, and the receipt is the job's value. His checks, his key code and his receipt check are used
unmodified. His ledger file, its lock and its "indeterminate" state are not used.

- **Asked again while it is being signed.** It is the same object, so nothing changes. Everyone who asked reads the receipt
  when it is there. In his service the second call rewrites the first one's record, and the signature is thrown away.
- **Used once.** An approval, and a request id, is each a job of its own, owned by the signer that claims it for one request.
  Its value is the id of that request's job. A second request with the same approval is refused, by any signer.
- **The signer gives no answer.** The request stays its owner's and has no value. No signer signs it again.
- **The RAM moves.** The signer asserts the requests and the used names it owns, then its receipts. A signature finished while
  no RAM was there is asserted in the next.
- **Not settled.** If the RAM moves while a request is being signed and another signer with the same key claims it there before
  its owner has attached, it is signed twice. This is the job's ownership rule (JOB-INTERFACE.md, "When the memory is
  replaced"), not something the signer can see.

`harness/test_a_signature_is_a_jobs_value.py` is its test.

## The job's four words (0.38, 12 Dec 2026) [A_JOB_IS_MADE_BY_WHAT_COMES_FIRST_V1]

The job is one object for a tag, made by whichever comes first: a holder asking for its value or an adapter saying a
run under its tag. It holds four words, each changed by one compare-and-swap, and each of its tuples has one writer
at a time, decided by the object:

| word | set | what follows |
|---|---|---|
| its identity | once, by the first ask | |
| its run | once, by the first complete run its owner says under its tag | |
| its value | once, when it has both | the thread that set it removes the job's tuple and then writes `(jobmanager, value, <id>)`, the last write |
| its tuple's id | taken by whoever writes `(worldshepherd, job, <id>)`; taken out by whoever removes it | as the ticket's `cell_` |

An adapter says a run once. What it has said is its own: `ribbit_job.Adapter` keeps it outside the RAM and says it
again first in a memory that replaces the one it was on, and its writes are posted. A holder with many jobs
(`ribbit_job.Jobs`) asks them all in one lot, the calls in flight together, and holds one read on
`(jobmanager, value)`.

Measured on one machine, three holders each asking every job, one adapter:

| jobs | 0.37 jobs a second | 0.38 jobs a second |
|---|---|---|
| 5,000 | 1,744 | 4,136 |
| 20,000 | not run | 5,188 |

## What a SARA said again is not read back (0.38) [WHAT_IT_SAID_AGAIN_IS_NOT_READ_BACK_V1]

In a memory that replaces the one it was on, a SARA says the tickets it holds again (`op=again`, 1,000 to a call).
Each call answers how many of its tickets are that SARA's in this memory. When every call was answered and the sum is
all of them, the SARA's read of `(ticketmanager, <itself>)` begins after them. Until 0.37 that read began at the
family's beginning and read every one back, and the SARA did not say what it had won in a race until it had.
Measured here with three claimants holding about 150,000 tickets each from the race before, the RAM moved, then a
6,000-ticket race: on 0.37 the three results arrived 5 to 6 s after the last ticket was created; on 0.38 in the same
second.

## No thread of a SARA waits on another (0.39, 12 Dec 2026) [NO_THREAD_OF_A_SARA_WAITS_ON_ANOTHER_V1]

John, 12 Dec 2026, of the claim store's threads waiting on each other: "This should not be happening. That is
messaging." A SARA (`ribbit_claim_store.py`) has threads that each hold a read. Until 0.38 they shared state behind
two conditions and two locks, and a thread that wanted to know how far another had read waited on it. In 0.39 each
piece of state has one thread that writes it, the others read it as it stands, and there is no condition and no
lock in the store:

| state | written by | read by |
|---|---|---|
| its copy of a ticket it holds, `_mine[("claim", t)]` | whoever was given the ticket, one store into a dictionary | anyone, as it stands |
| which old copies are let go | the thread that reads its granted tuples, and no other (`_lets_go`) | |

`holds()` returns what the SARA holds as it stands and waits for nothing. `(sara, <who>, ...)` is written only by
the session that owns `<who>`; the RAM host refuses anyone else.

## A call fails when the RAM is not available (0.40, 12 Dec 2026) [A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1]

John Fawcett, 12 Dec 2026: "If the ram is not available the service fails. It does not wait. This is not
messaging." Through 0.39 a call made while the SARA was on no memory waited inside the store until it was on one.
It does not now. Nothing in a call waits for a RAM, and the store holds no lock, condition or event.

| What | Whose it is | How |
|---|---|---|
| A call (`register`, `claim`, `status`, `next_tickets`, the `_many` forms; `Job.value`, `Jobs.all`, an adapter's write) made when the memory is gone, or whose session ends under it | the store's | raises `RamNotAvailable` at once |
| Nothing answers at the address a test gave, or what answers is not this Role's RAM manager | the store's | raises `NoRamManager`: the abort |
| The memory is there and slow (the session is up, the call was not answered in its time) | the store's | the call is made again after a pause (John's ruling of 3 Dec, `[SLOW_IS_NOT_GONE_V1]`). The store's test of its session is a read; one not answered in time is slow, not ended (0.42: to 0.41 it was taken as ended) |
| What to do after `RamNotAvailable` | the program's | it holds a read for the event that says the RAM is there, then makes its call |

The events a program holds a read for:

- `RibbitClaimStore.held_until_on_a_memory()`: a held read on the SARA's own presence tuple
  `(worldshepherd, sara, <who>)` where the RAM is served now (found by a held read on the SystemRam's
  `(fdf-app, serving, worldshepherd.*)`). The SARA writes that tuple first in a new memory and says its own again
  behind it, so the tuple is there when the SARA is on that memory.
- `ribbit_job.Ram.held_until_served()`: the held read on where the RAM is served.

Each memory a SARA is on has its own held reads, started when the SARA gets there and ended with that memory. No
thread of the store outlives its memory or waits for the next one.

## The pattern: a factory (12 Dec 2026)

John Fawcett, 12 Dec 2026: "You should be able to describe this as a factory pattern. The tickets are created by
the factory and assigned on-demand by the factory. Once the object is in the world, it is owned by the thing that
claimed it and nobody else. The tuple memory families make it discoverable, and it stays with whatever side of the
split owned it."

| Factory pattern | Here |
|---|---|
| The factory | the ticket manager: the Role's RAM manager (`worldshepherd_ram.cpp`), one on the network, on the machine the Role's election names |
| It creates the objects | `register`: the `Ticket` object is made in the factory and listed in `(worldshepherd, unassigned, <ticket>)` |
| It says when it has some | one tuple of its own, `(worldshepherd, available, tickets)`, written when a ticket is put and it has not said so since somebody last found it empty. A consumer with nothing to do holds its read on that family and is sent that one small tuple, never a ticket (0.42) |
| It assigns them on demand | `next_tickets`: a consumer asks for the next one and is given it, first in first out. The ticket's own compare-and-swap sets its owner, once. Nobody picks, so nobody contends |
| The object in the world has one owner | the ticket leaves `unassigned` and writes itself into its owner's family, `(ticketmanager, <owner>, <ticket>)`. The owner keeps its own copy outside the RAM. Nobody else writes there: the RAM manager refuses it |
| Discoverable | by address, with no registry and no asking the owner: what an owner has is the family `(ticketmanager, <owner>)`; whether a ticket is unassigned is `(worldshepherd, unassigned, <ticket>)`; whether there are any to ask for is `(worldshepherd, available, tickets)`; who created a ticket is in its value (`by`). Held reads on those families are the notifications |
| It stays with its owner through a split | a memory on one side of a split holds what the owners on that side say again from their own copies. A ticket whose owner is on the other side is not there. An unassigned ticket is the factory's: it stays with the factory's machine, and when that machine serves the RAM no longer the factory asserts it in the RAM that is served then |

The same holds for the job: the factory makes the `Job` from the first thing that names it, and its value is the
first complete run its owner said; each adapter owns the jobs it claimed and asserts them.

Brandon's contract adds one entry point to the factory, `claim` of a ticket by name, for a holder that was handed
a specific ticket. It is the same assignment (the ticket's one compare-and-swap) asked for by name, and after it
the ticket is the caller's property in the same way.

## Tickets available is one tuple (0.42, 12 Dec 2026) [TICKETS_AVAILABLE_IS_ONE_TUPLE_V1]

John Fawcett, 12 Dec 2026: "The claimants should not be SENT anything. They should REQUEST the next ticket." "All
the claimants need to know is that there are tickets available. That is a held read."

- The ticket manager writes `(worldshepherd, available, tickets)` when a ticket is put and it has not said so since
  a request last found it empty (`Unassigned::put`, `take`, `say` in `worldshepherd_ram.cpp`; one flag, no lock).
- A claimant told there is none holds its read on the family `(worldshepherd, available)` and on nothing else
  (`wait_for_something`). To 0.41 that read was on the whole service and its answer carried whatever had been
  written since.
- A SARA with something to tell those waiting writes its own tuple there, `(worldshepherd, available, <who>)`
  (`tells_the_waiting`): the race's controller does, after its last ticket.
- The when-no-reader policy is on this family (`role.json`): a claimant holding this read is an available claimant.
  The unassigned family has no policy; it is there to be queried.

## A ticket it creates is its own from the first (0.42) [A_TICKET_IT_CREATES_IS_ITS_OWN_FROM_THE_FIRST_V1]

A creator's copy of a ticket is in `_mine` before anything is sent, with the memory it was first sent to. Its mark
"told" says its caller has been answered. Registering a ticket whose caller was told is his contract's duplicate.
Registering one whose call failed is the same registration, sent as it was (the same number; "again" in any other
memory). On John's nodes, 12 Dec 2026, a controller whose `register_many` failed when the RAM was moved made the
call again and ended with "duplicate ticket_id", twice.

## A consumed ticket is its claimant's (0.41, 12 Dec 2026) [A_CONSUMED_TICKET_IS_ITS_CLAIMANTS_V1]

John Fawcett, 12 Dec 2026: "The ticket must be first created and consumed from the ticket manager. After that it
is a property of the claimant. You find out if one exists by querying for it."

| Step | Where | Who decides |
|---|---|---|
| Created | the ticket manager (`register`) | its creator |
| Consumed, once | the ticket manager: `next_tickets` (the next one) or his contract's `claim` of a ticket that is not yet the caller's (that one, by name) | the ticket, by its one compare-and-swap |
| Owned | the claimant: the ticket wrote `(ticketmanager, <claimant>, <ticket>)` in the claimant's family, and the claimant's copy is in `_mine` | nobody: it is the claimant's property |
| Presented (his contract's `claim`) | the claimant, looking at its own copy | the claimant: granted the first time, "already consumed" after, with no call |

A claimant's copy arrives by the call's answer or by its held read on its own family, whichever is first
(`_mine.setdefault`: one copy). "Presented" is one mark on that copy. A ticket that is not the claimant's is
consumed from the ticket manager; the ticket answers who has it, and if that is the caller it is the caller's
property like any other.

Nothing tracks whether a call was answered. A call that failed because the RAM was not available, and had consumed
the ticket, left the ticket the claimant's, and the next look finds it there.

What the programs here do: `harness/race.py` (`GoesOn`, and `run_each` for calls made on its threads),
`harness/job_run.py` (`goes_on`) and `harness/acceptance_sara.py` say the call failed, hold the one read from their
main thread, and make the failed calls again. Brandon's SARA does what it chooses: fail the request, or hold the
read and call again.

## A ticket's tuple is its last write (0.38) [THE_TUPLE_THAT_SAYS_IT_IS_THERE_IS_WRITTEN_LAST_V1]

A ticket is put where `op=next` takes it and then its tuple in `(worldshepherd, unassigned)` is written. Claimants
hold their read on that tuple, so it is written last.

## A job run across machines (0.37, 11 Dec 2026) [A_JOB_RUN_ACROSS_MACHINES_V1]

`harness/job_run.py` exercises the job from several machines through the Role's RAM. Nothing in the RAM host was
changed for it. Its coordination tuples are in service `ws.jobrun`, each written only by its owner:

| tuple | bag | written by |
|---|---|---|
| `(ws.jobrun, can, <who>)` | `{"role": "holder" or "adapter", "build", "machine"}` | each holder and adapter; gone with its session |
| `(ws.jobrun, go, <controller>)` | `{"run", "jobs", "holders": [...]}` or `{"end": true}` | the controller |
| `(ws.jobrun, result.<run>, <who>)` | `{"jobs", "values", "wrong", "digest", "asked_s", "valued_s", "moved"}` | each holder |
| `(ws.jobrun, ledger, <who>)` | `{"accepted", "tags", "submitted", "said"}` | each adapter |

A holder holds a read on the go. For a run it asks each of the N jobs (identity `{"run": <run>, "n": k}`), then holds
one read on `(jobmanager, value)` and takes each cell by its instance, the job's id. An adapter holds the standing
read on `(worldshepherd, job)` and for each job it reads says what its provider shows under the tag. Its provider is
a dictionary keyed on the tag that lives in the adapter's process, so it outlives a memory: a tag it has run is
answered with that run. Each program keeps what it wrote outside the RAM and writes it again in a memory that
replaces the one it was on (`Mine`). The controller's digest check compares, across holders, the provider id and the
result hash of every job in id order.

## Not built

1. SARA's events to ECHO as cells ECHO holds a read on.
2. WS-SOE v0.1C: the intent as the coordinator's cell and the effect as the service's cell.
3. Relay idempotency (branch `hardening/relay-idempotency-v1`), the same shape as the ticket claim.
4. Removing an expired ticket's record from the RAM host. A record stays for the life of the memory: the host was at
   3,537 MB after 2,000,000 tickets.
5. Freeing a done ticket's memory in the RAM manager it was done in. Measured, 200,000 tickets: 912 bytes a ticket
   created, 1,882 owned, and nothing given back when their owner is done with them. A done ticket is in no memory
   after that one.

## The verdict of a race (0.43) [THE_VERDICT_IS_WHAT_THE_CLAIMANTS_OWN_V1]

Each claimant's result says which of the run's tickets it owns: one bit a ticket, in the run's order. The controller
puts them together: a ticket in exactly one is won once, in more than one twice, in none never. The controller reads
nothing else and asks nothing. When a claimant has written its result it is done with the run's tickets and deletes
them.

## A claimant deletes its ticket when it is done (0.43) [A_CLAIMANT_DELETES_ITS_TICKET_WHEN_IT_IS_DONE_V1]

`RibbitClaimStore.done(tickets)`: each ticket's tuple leaves its owner's family (`op=done`; only its owner can) and
the owner's copy is dropped, so it is not asserted in any memory after. In the memory it was done in, the ticket
stays consumed: asked for again it is refused.

## A SARA's own copies are read in one step, and a SARA that loses a thread ends (0.44) [A_COUNT_IS_OF_A_COPY_OF_THE_KEYS_V1] [A_SARA_WITHOUT_ONE_OF_ITS_THREADS_ENDS_V1]

`RibbitClaimStore._mine` is written by the SARA's claim threads and read by its attach thread, with no lock. Every
read of it is one dict operation (`get`, `setdefault`, `pop`, `in`) or is made from `list(self._mine)`, a copy of
the keys taken in one step; `_how_many(op)` is the only count. Nothing loops over the dict itself. The store's own
threads (attach, where-the-RAM-is, granted) run inside `_or_this_program_ends`: one that ends on an error in the
program prints `[WS-ENDED]` and the traceback, and the program exits with status 70.

## A run says the channel it ran under (0.31, 6 Dec 2026) [A_CHANGE_OF_THE_CHANNEL_IS_RECORDED_V1]

John Fawcett, 6 Dec 2026: "I was making key and protocol changes during this run. I need to have those reflected in
the log." The race's controller reads the Role's setting in the Role's own memory as it starts and holds a read on
it. It prints the protocol, cipher and key step the run starts under, each change with its time and how far
registration had got, and what the run ends under, and carries them in the result line
(`channel_as_the_run_started`, `channel_as_the_run_ended`, `channel_changes_during_the_race`). The setting's number
and check are never printed.
