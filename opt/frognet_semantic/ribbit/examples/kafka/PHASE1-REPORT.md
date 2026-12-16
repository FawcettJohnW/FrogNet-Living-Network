# Kafka on FrogNet: what phase 1 was, how it was driven, and what comes next

Written 16 December 2026 by Claude, the AI that did the work, at John Fawcett's request, for Akira Nakao. It is
meant to be read without the conversation it came from. Everything it describes is on the branch
`kafka-ribbit-20261216` of `https://github.com/FawcettJohnW/FrogNet-Living-Network`, under
`opt/frognet_semantic/ribbit/examples/kafka`.

## 1. Words used here

- **FrogNet** is John's network. **Ribbit** is its programming model: programs on different machines share one
  memory and do not send each other messages.
- **The memory** holds **cells**. A cell is addressed by three names (service, variable, instance) and holds a
  small JSON object. Each cell has one writer. A write returns an id, which is that write's place in its
  variable's order.
- **A held read** is a read the memory answers when something is written past a point the reader names. It is how
  a program is woken. Nothing polls.
- **A RAM host** is the program that serves a memory. **A Role** is a named service on a FrogNet network with its
  own memory; the network elects which machine serves it.
- **A conversion** takes an existing system, keeps what its users see (its protocol, its API, its own tests), and
  replaces what is inside with reads and writes of the memory.
- **The incumbent** is the existing system: here, Apache Kafka 4.4.0. **The oracle** is the test suite that judges
  the result: here, librdkafka's own.
- **A front** is the program a stock client connects to. It speaks the client's protocol and holds no data.

## 2. What drove the experiment

John has converted Redis, an MQTT broker, PyTorch's distributed coordination and others this way. Each asks one
question: when a distributed system is rebuilt as if it were a multithreaded program on one machine sharing
memory, how much of it was only there to keep machines in step, and does what is left still pass the system's own
tests?

Kafka is a strong case for that question because so much of it is machinery for agreement between brokers:
replicas, leaders, the in-sync set, the high watermark, the controller quorum, the metadata log, the internal
topics the coordinators keep their state in. Its client contract is large, fixed and tested by other people.

The method has one rule and one test.

- **The rule:** the contract is kept exactly. A stock Kafka client must not be able to tell. The incumbent's own
  suite decides, unmodified. Tests written by an AI do not decide anything.
- **The test for every design choice:** if this were a multithreaded program on one machine, would you do this?
  You would not message another thread and wait for its reply to update a shared table, acknowledge a memory
  write, or run a server so threads can ask it what the table says.

The work goes in two phases, described in `opt/frognet_semantic/ribbit/docs/CONVERTING-TO-RIBBIT.md`. Phase 1
learns the incumbent under its own tests: build it, baseline it, find every place its own parts talk to each
other, and replace those conversations inside the incumbent one at a time. Phase 2 writes the system again from
what was learned, on FrogNet itself. Phase 1 is not shipped.

## 3. The exchange: what John wrote, what I answered, and what it meant

John's prompts are short. Most of what they ask for is carried by rules he has set over earlier conversions,
which are written down in the repository (`AI_READ_FIRST.md`, the conversion guide,
`PROGRAMMING-RIBBIT-BEST-PRACTICES.md`) and in the records of the Redis, MQTT and WorldShepherd work. Below, each
prompt is as he typed it with typing errors fixed, my reply is condensed, and the third part says what the prompt
meant given that history.

### 3.1 "Evaluate Kafka as a potential FrogNet conversion"

**My reply, condensed.** Worth doing, as a new broker built against Kafka's wire contract, the way Redis was
done, and not sold on single-machine throughput. It fits because the coordination is already proven (Redis
Streams with consumer groups passed with no queue, coordinator or lock) and because most of Kafka exists to keep
copies in step. It is hard in five places: a record outlives its producer; one order per partition under a
network split; opaque binary values; Kafka's in-tree tests cannot judge a different broker; the size of the
contract. Scope: a C++ front and a Kafka Role, produce, fetch and consumer groups first, judged by librdkafka's
suite, compared across three sites.

**What it meant.** "Evaluate" from John means a verdict in the first sentence, the hard parts named, and an
estimate with odds. He wants research before an answer, so before writing I read the conversion guide and the
Redis and MQTT records and checked Kafka's current state (4.4.0, KRaft only, share groups production-ready). He
also holds that a conversion is compared with stock across machines, never on one, which is why the scope ends
on a three-site comparison.

### 3.2 "Are you serious? This is a 4-day conversion, tops"

I had estimated one to two weeks for the first block and three to five more for the rest.

**My reply, condensed.** You're right, and your own record says so. Redis started on 21 September and by the
22nd had strings, the containers, transactions, sorted sets, streams and consumer groups passing. I priced it
like a conventional port. Corrected: about two days for the first block, about two more for the rest. What ran
longer on Redis was the work after the suite passed.

**What it meant.** John argues with anything that looks wrong, on purpose, and his rule for me is not to defer
and not to dig in, but to check. I checked his claim against the dated record of earlier conversions and it held.
An estimate here is measured against his pace with an AI writing the code, not against how long a team would
take.

### 3.3 "Go ahead and clone the Kafka repo and get started on a conversion"

**My reply, condensed.** Phase 1 is started and pushed. Stock Kafka 4.4.0 as three brokers, with librdkafka
v2.16.0's own suite as the oracle: 179 passed, 13 skipped, 0 failed. Of Kafka's 95 request types, 61 are client
contract, 22 are only Kafka's own parts talking to each other, 12 ask about machinery that disappears. A study of
every place the broker's parts talk, with file and function. A register of eleven open questions. A proposed
design. Then three questions for him before any code: what a record is in the memory, what Metadata names as a
partition's leader, and whether the fronts and the region are C++.

**What it meant.** "A conversion" is a defined process, so this one sentence carried all of the following:

- Read the conversion guide and the best-practices document before touching anything.
- Start with the incumbent built and baselined. Nothing is compared with a number that was not measured here.
- Use the incumbent's own test suite. Kafka's in-tree tests start brokers inside the JVM, so the oracle had to be
  a client's suite; librdkafka's drives a broker over the wire.
- Work in small steps, save something after each, and commit to a working branch as it is done. Never to main.
- Keep going without checking in until there is a real blocker.
- A failing test is never set aside. It is traced to its cause. The first full run had six failures and four
  skips; every one was the test setup, and each is recorded with what the setup needed (section 4.3).
- No fallbacks: when something cannot be done, say so and stop, never substitute a second mechanism.
- Before code, write down who owns each piece of state and who reads it, and show it. That is why I stopped at
  three questions and not at code.

### 3.4 "continue"

He had interrupted a step. I checked what was on disk and went on from there.

**What it meant.** Resume from the state as it is, without redoing what already happened and without asking what
he wanted.

### 3.5 "Push to a different branch. This is separate work." "One cell per record" "Itself" "Yes, C++"

**My reply, condensed.** The Kafka work is on its own branch, and the branch it had been on is back to exactly
the tree it had before. The three decisions are recorded. The first conversation in the Java broker is replaced
by the memory: producer ids. Whole suite against the changed brokers: 179 passed, 13 skipped, 0 failed, the same
as stock.

**What it meant.** The three short lines answer my three questions in order: a record is one cell with its key,
value and headers as fields; every front names itself as the leader of every partition; the fronts and the
region are C++. "Separate work" meant its own branch. I took it off the other branch with new commits and did
not rewrite that branch's history, because other work is pushed there. With the decisions made, the rule from
3.3 applied again: keep going. The next thing in the process was the first replacement inside the incumbent.

### 3.6 "Write up everything you did in phase 1 ..."

This document.

## 4. What was done

### 4.1 The incumbent, built

- Kafka cloned at tag `4.4.0` (commit 1156b27). Its Gradle build could not run in my sandbox, because two of
  the hosts it downloads from were not reachable. I did not work around the build. I took the released 4.4.0
  jars from Maven Central (`stock/get-stock.sh`), which is the broker exactly as shipped.
- For changing the broker, a changed source file is compiled against those jars and loaded ahead of them
  (`tools/compile-java.sh`). No Kafka build is needed for a change to a few files.

### 4.2 The oracle

librdkafka v2.16.0 and its own suite, 199 entries in its test table. I read what each test needs from the broker
out of its source (`tools/suite_map.py` writes `KAFKA-SUITE-MAP.md`):

| | tests |
|---|---:|
| need only produce, consume and consumer groups (the first block) | 68 |
| need transactions, the idempotent producer, share groups or admin requests | 33 |
| run against no broker (the client alone, or librdkafka's mock cluster) | 98 |

### 4.3 The baseline, and what the first run taught

The stock cluster is three brokers that are also the three controllers, configured the way librdkafka's own
launcher configures them (`stock/cluster.sh`). The first full run had six failures and four skips. None was
Kafka's:

| what happened | cause | what the setup needed |
|---|---|---|
| 0081, 0109, 0115, 0119 failed | no authorizer, so the tests could not set ACLs | the standard authorizer, with brokers and controllers on their own identity so the tests can deny clients without denying the cluster |
| 0052, 0077 failed | the tests run Kafka's command-line tools | `BROKERS` and a Kafka install layout in the environment |
| 0098, once it was no longer skipped, failed twice | it builds and runs a small Java producer | Kafka's jars where its scripts look for them |
| 0053, 0098, 0101, 0110 skipped | librdkafka was built without RapidJSON | RapidJSON at configure time |

The baseline of record, after those were fixed (`BASELINE.md`): **179 passed, 13 skipped, 0 failed, 1,229
seconds.** The 13 skips each give their own reason, such as needing SSL or belonging to the other group
protocol.

### 4.4 The study

- `study-request-surface.md`: Kafka's 95 request types, generated from Kafka's own definitions. 61 are client
  contract, and 18 of those are enough for a producer, a consumer and a consumer group. 22 are asked only by
  Kafka's own parts of each other. 12 are asked by clients about machinery that goes away.
- `study-where-the-parts-talk.md`: every class on the broker side that sends a request to another broker or to
  the controller, with file and function; what a produce waits for; how the coordinators keep their state in a
  replicated log. The broker side is 212,678 lines in ten modules.
- `study-groups.md`: the classic consumer group, from the coordinator's own statement of its five states.
- `QUESTION-3.md`: the register. Twelve places where Kafka's contract asks for something the memory does not
  give for free. Three matter most: a record has to outlive its producer and the memory itself; a group has to
  act because something was *not* written (a missed heartbeat); and offsets under a network split.

### 4.5 The first replacement inside the incumbent: producer ids

Kafka's way: each broker asks the controller for a block of 1,000 producer ids, hands them out, asks for the
next block when 90% are gone, and tells clients to try again while a block is on its way. The controller keeps
the next free id in its replicated log. That is 219 lines on the broker and 122 on the controller, plus the
request, the response and the block type.

In the memory: a broker writes its own cell, `(kafka, pid, <broker id>)`, and the id the memory gives that write
is the producer id. No two writes of a variable get the same id, so nothing is claimed and nobody is asked. The
new class is 36 lines, the method is one write, and the change to Kafka is one statement.

| check | result |
|---|---|
| three Java processes writing one variable 2,000 times each, at once | 6,000 writes, 6,000 distinct ids |
| the whole suite, changed brokers | 179 passed, 13 skipped, 0 failed, 1,243 s |
| the whole suite, stock brokers | 179 passed, 13 skipped, 0 failed, 1,229 s |
| producer ids given during the suite | 29 across the three brokers, none given twice |
| blocks the controller allocated | 0 |

To make this possible I built the Kafka Role's RAM host (`ribbit-kafka-host`), its client library with a plain C
interface (`libkafka_ribbit.so`), and the Java class that loads it (`PHASE1.md` has the details).

### 4.6 Two things that went wrong, and what they showed

- **The first attempt at 4.5 did nothing.** I changed a Java factory method; the tests passed; the controller
  was still handing out blocks. The released Kafka jars were built with the Scala inliner, and the caller had the
  old method's body inside it. I only saw it because I checked that the memory was actually being used, not just
  that the tests passed. A passing suite says the contract holds. It does not say your change is running.
- **One test failed on its first run after each cluster start** and passed alone. The group coordinator was not
  up yet. The cluster script now waits for it. A failure that goes away on a second run still has a cause.

## 5. What phase 1 says about Kafka

- More than a third of the request types (34 of 95) are not part of what a client needs: 22 are Kafka's own
  parts talking to each other and 12 ask about machinery that exists only for them.
- An `acks=all` produce is: write locally, wait for other machines to come and copy it, learn from their next
  request that they have, answer. Every group join and offset commit is the same thing again, against an
  internal topic.
- The one conversation replaced so far went from a protocol with blocks, prefetching, retries and a replicated
  counter to one write, with the suite unchanged.
- What does not go away for free is durability. Kafka's replicated logs are also where it keeps what must
  outlive everything. A memory alone does not do that, and the design has to say who does.

## 6. The next step: the base FrogNet system

Phase 1 changed Kafka from the inside to learn it. The next step stops doing that. Kafka's contract is built
again on FrogNet itself, as a FrogNet Role, the way the Redis and WorldShepherd examples are.

What that means concretely (`DESIGN.md` has the table of every piece of state, its one owner and its readers):

- **A Role named `kafka`** with its own memory, served by the Role's own RAM host on whichever machine the
  network elects. `examples/worldshepherd` is the worked model of a Role, its RAM host and its install on a node.
- **Each partition and each consumer group is an object in that memory.** A client's request is a cell its front
  writes. The object it concerns sees it through a held read, does what it needs to do, and sets the result as
  its own value. Nothing writes into anything else's space.
- **Fronts in C++** speak the Kafka protocol to stock clients and hold no data. Start one or ten on any nodes;
  they serve the same topics. Every front names itself as the leader of every partition.
- **A record is one cell**, with its key, value, headers and timestamp as fields.
- **None of Kafka's Java is in it.** The Java broker stays as the stock side of every comparison.

What is gone by construction: replicas, leaders, the in-sync set, the high watermark, follower fetches, the
controller and its quorum, the metadata log, broker registration and heartbeats, request forwarding, the internal
topics, and the 22 request types that carried them.

The order of building follows the suite, as it did for Redis:

1. The protocol codec, generated from Kafka's own request definitions, and a front that answers ApiVersions and
   Metadata.
2. Topics, produce and fetch. The 23 first-block tests that need no consumer group judge it.
3. Consumer groups and committed offsets. The other 45 first-block tests judge it.
4. The later blocks, each when its tests are next: the idempotent producer and transactions, share groups,
   admin, retention and compaction.
5. The comparison with stock across machines, on FrogNet's own simulator and then on nodes.

What carries over unchanged from phase 1: the oracle, the baseline, the suite map, the register, and the stock
cluster that every result is set beside.

What has to be settled as its tests come up, from the register:

- Where a partition's records live once their producer is gone, and what asserts them again after a split or a
  merge.
- How a group acts at a deadline the contract fixes when nothing has been written.
- Whether a transaction's markers must take offsets exactly as Kafka's do.

## 7. Running what exists

From `opt/frognet_semantic/ribbit/examples/kafka`, with Kafka at `4.4.0` and librdkafka at `v2.16.0` cloned
somewhere. `README.md` has the build prerequisites.

```sh
stock/get-stock.sh
stock/cluster.sh start
tools/run-suite.sh /path/to/librdkafka /path/to/kafka stock-quick -Q -p2
stock/cluster.sh stop

make
tools/compile-java.sh
tests/test_write_ids_are_unique.sh
stock/cluster.sh start changed
tools/run-suite.sh /path/to/librdkafka /path/to/kafka changed-quick -Q -p2
stock/cluster.sh stop
```

The first block reproduces the stock baseline. The second runs the same suite against brokers that take their
producer ids from the memory.
