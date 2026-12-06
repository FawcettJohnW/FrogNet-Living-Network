# WorldShepherd SARA on the memory: the design (0.27, 4 December 2026)

This is the design as the code is now. How it came to be this way is in `ARCHITECTURAL-HISTORY.md`. What it measured is
in `RESULTS.md` and `ACCEPTANCE.md`. What it changed from SARA's own stores is in `WHAT-CHANGED-FROM-SARA.md`.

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
| a ticket assigned | the ticket | `(ticketmanager, <winner>, <ticket>)` `{"ticket","sha","exp","by","bn","claim","at"}` | its winner (a read on its own family) and its creator (a read on `ticketmanager`) |
| the tickets I hold | the claimant | in its own process, made from the grant; let go ten minutes after the ticket's expiry | itself, to say them again after a failover |
| who I saw granted each ticket I created | the creator | in its own process; in a memory that replaces the one it was on, `(worldshepherd, created.<creator>, <ticket>)` | the ticket |
| that I am here, and what I am doing | each participant | `(worldshepherd, sara, <who>)` | the others; the Admin app's Participants panel |

The operations, each one call on the caller's session:

    op=issue  {"who","ticket","sha","exp","n"[,"again":1]}  -> {"state"}
    op=next   {"who","n"[,"again":1]}                       -> {"ticket": the caller's granted tuple, or null}
    op=claim  {"who","ticket","sha","at","n"[,"held":1]}    -> {"outcome": claimed|consumed|digest|expired|absent|unknown, "state"}
    op=again  a line {"who"}, then a line for each ticket the caller holds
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
- **Only a ticket somebody holds is brought forward** (`[ONLY_A_TICKET_SOMEBODY_HOLDS_IS_BROUGHT_FORWARD_V1]`). Each
  claimant says the tickets it holds again (`op=again`), and each creator the tickets it saw granted (`op=saw`):
  1,000 lines to a call, every call launched at once on its one session, and no answer examined
  (`[ITS_OWN_IS_SAID_AGAIN_ALL_AT_ONCE_V1]`). The one check is a count, after everything is sent: a claimant compares
  how many tickets its own family in the new memory holds with how many it said, from the read it already holds,
  and records it. A ticket nobody was assigned is not brought forward.
- **A ticket brought into a new memory is not granted again** (`[A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1]`). It is a
  different kind of ticket (`BroughtFromAnEarlierMemory`) with no way to take a new claim. There is no guard: the
  operation that makes the ticket makes it of its kind. A claim on it is answered `unknown` in its life and `expired`
  after.
- **The creator says who it saw granted** (`[THE_CREATOR_SAYS_WHO_IT_SAW_GRANTED_V1]`). In the new memory the creator
  writes its own tuple for each of its tickets, naming the winner it saw. Where a holder's word and the creator's
  differ, the creator's stands.
- **A registration made again in another memory is not a new ticket**
  (`[A_REGISTRATION_MADE_AGAIN_IN_ANOTHER_MEMORY_IS_NOT_A_NEW_TICKET_V1]`). It is marked `"again"` and made as brought from
  an earlier memory.
- **A call is not first made in a memory known gone** (`[A_CALL_IS_NOT_FIRST_MADE_IN_A_MEMORY_KNOWN_GONE_V1]`). Once a
  participant's own read has told it the memory is gone, its calls wait for the next memory and are first made there. A
  call already on its way when the memory went is one that was sent before.
- Open: a ticket whose creator did not see it won has only its claimant's word
  (`ACCEPTANCE.md`, `access:restored-winner(creator-did-not-see)`).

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

## The creator's read (`[THE_CREATOR_READS_FROM_ITS_FIRST_TICKET_V1]`)

A participant that creates tickets holds a read on `ticketmanager` and is told whom each of its tickets was granted
to. That read begins at what is newest there when it creates its first ticket. In a memory it comes to afterwards it
reads from that memory's beginning.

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
| `creates` | a creator | where its read of granted tickets begins |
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
| Config | Role, Machines, RAM host (where the memory is served, and Change RAM host) |
| Tuple Config | Tuple families: each family the Role sets, its policy, and what is in force |
| Metrics | Nodes (each machine, and whether it is up), Stats (the RAM host's own numbers and their rate), Participants (what each is doing: registering, claiming, gathering, checking, done), Tickets, Export |

Everything on Metrics is read from memory. Nothing is asked of a machine or a program. What Brandon Davis asked to see
on 1 December 2026, and the counter or panel that shows each, is the table in `ACCEPTANCE.md`, "What is shown".

## Every session to the RAM is under the Role's channel (`[EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1]`, 0.28)

John, 4 December 2026: "ALL client-server communications are from a client to a RAM host of one sort or another. As
such, there is a dedicated socket and all the rules apply."

WorldShepherd's RAM host, every claimant, the controller and the Admin app talk on sessions that are under the
protocol layer's frame for the Role `worldshepherd`. The mechanism is the platform's, not WorldShepherd's:

| Piece | Where | What it does |
|---|---|---|
| The Role channel | `ribbit/cpp/src/role_channel.cpp` | A RAM host or a client started with `RIBBIT_CHANNEL_ROLE=<role>` puts every connection under that Role's frame (`sealed_stream.cpp`) and holds the Role's setting by a held read on `(channel, setting, <role>)` in that RAM. |
| The secret | `fdf-app`, `channel_secret_here` | A machine makes the Role's secret the moment it is given the Role's admin key: the first 32 bytes of HMAC-SHA384(admin key, "fdf-channel-secret\n" + role). Nothing is sent. The secrets are the same because the password was typed the same. |
| Starting the RAM host | `fdf-app`, `start` | A RAM host program that carries the Role channel (its build tag is in the binary) is started with the Role named, on a machine that holds the secret. `fdf-app` keeps the Role's setting, as the ControlRam holds it, in `/opt/fdf/var/app-<app>-<ram>.channel-setting`; the RAM host puts it in its own memory when it starts and each time the file is written. |
| The claimants and the controller | `ribbit_claim_store.py` | On a machine that holds the secret they name the Role before they open a session. |
| The Admin app | `opt/fdf/src/frognet-ram-java`, `RoleFrame.java` | Its own session to the RAM host is under the frame. It makes the secret from the admin key, which it makes from the password typed into it. |

Rules that follow from earlier rulings:

- A connection to a RAM has no unsealed state (`[THE_RAM_CONNECTION_HAS_NO_UNSEALED_STATE_V1]`, 29 November). It is
  sealed from its first byte with the key each end makes from the Role's secret. "Sealed" in the Admin app's Channel
  panel is for the Role's traffic carried on the SystemRam's wire. The cipher and a new key apply to both.
- A RAM on its own port has its own sockets, its own setting and its own failover. None of it touches the SystemRam.
  The setting is in the Role's RAM and moves with it: the machine that serves the RAM next gives its RAM host the
  setting from its own file.
- A RAM host that names its Role takes no connection that is not under the frame and answers no HTTP. `fdf-app status`
  says where its statistics are (its log).
- A client that starts when the Role's key has moved on knows only the secret at its first step. The RAM host cannot
  open what it sent, says where the Role is under the Role's own key, and ends the connection. The client moves its
  secret forward until that opens, and opens its session once more.

Measured in the sandbox, 20,000 tickets, one claimant beside the RAM host and one 100 ms away, one run each: plain
3.02 s and 3.00 s; under the channel 3.27 s and 3.32 s.

Tests: `harness/test_the_tickets_are_under_the_roles_channel.py` (a relay keeps every byte a client sends; no ticket
text is on the wire before any setting, sealed, after a new key, after another cipher, and with the setting saying
not sealed; a plain client and one with another secret get no session), `harness/test_the_apphost_moves.py` (the RAM
moves and is killed with every session under the frame), `opt/fdf/src/frognet-ram-java/test/test_role_frame.py` (the
Java session against the real RAM host), `rinab/tools/test_fdf_app.py` checks 19, 20, 20c and 20d.

Not under the channel yet: the platform's generic RAM host (`fdf-ram`) and the Python programs that read it over
HTTP. `fdf-app` says so in its log for each RAM host it starts.

## Not built

1. SARA's events to ECHO as cells ECHO holds a read on.
2. WS-SOE v0.1C: the intent as the coordinator's cell and the effect as the service's cell.
3. Relay idempotency (branch `hardening/relay-idempotency-v1`), the same shape as the ticket claim.
4. Removing an expired ticket's record from the RAM host. A record stays for the life of the memory: the host was at
   3,537 MB after 2,000,000 tickets.
5. Proof of a restored winner whose creator did not see the win.

## What ends a session to the RAM (0.29, 5 Dec 2026) [A_MACHINE_GONE_IS_SAID_BY_THE_PLATFORM_V1]

John Fawcett, 4 Dec 2026: "The only way the RAM goes down is a closed socket, as in a socket error. Just being slow
is not an error."

A WorldShepherd program on a node has no time limit on its session to the RAM, and the RAM host has none on its end
of it. A slow RAM host, or a slow path to it, ends nothing. Three things end the session, each as a socket error:

1. A real socket error.
2. The platform says this program's machine is gone: the RAM host shuts that machine's sessions.
3. The platform says the RAM host's machine is gone, or names another place for the RAM: this program shuts its own
   session (`_leave_when_the_ram_is_elsewhere`, and the session library) and attaches where the RAM is served now.

After any of them the program does what it always did after a loss: finds the RAM, says its own truth again, and
goes on. The whole design, and what still keeps the limit, is in
`opt/frognet_semantic/docs/SLOW-IS-NOT-GONE-20261205.md`. The gate is `harness/test_slow_is_not_gone.py`.

## The verdict of a race (0.28 2026-12-05e) [THE_VERDICT_IS_WHAT_THE_CREATOR_HAS_READ_V1]

The controller's verdict is every win it has read, in every memory it was on (`won_of_mine_as_read`). It waits for one
event: its read reaching the newest granted tuple written when it asked. It waits for no count. Before this it waited
until the memory it was then on held as many wins as the claimants had counted, and after a RAM host was reset in the
middle of a run that count was never reached (155 of 50,000 wins were only in the first memory), so it hung.
