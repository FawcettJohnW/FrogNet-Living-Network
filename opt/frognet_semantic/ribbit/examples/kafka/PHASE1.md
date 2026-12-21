# Kafka on Ribbit: phase 1, the incumbent changed one conversation at a time

The guide's phase 1, step 4: each place Kafka's own parts talk to each other (`study-where-the-parts-talk.md`) is
replaced, in the Java broker itself, by a write to the memory or a read of it, and the suite is run after each one.
This is to learn how Kafka works under its own tests. It is not the product; `DESIGN.md` is.

## How a change is made and run

- The changed Kafka sources are whole files under `incumbent/`, each at its Kafka path, with their Apache license
  headers as they came. The example's own Java is under `java/`, its C++ under `src/`.
- `make` builds `build/ribbit-kafka-host` (the Kafka Role's RAM host) and `build/libkafka_ribbit.so` (its client,
  with a plain C interface). The Java broker loads the library through JNA
  (`java/org/frognet/kafka/RibbitMemory.java`) and opens one session to the host named by `RIBBIT_RAM`.
- `tools/compile-java.sh` compiles `java/` and `incumbent/` against the released jars into `stock/overlay`.
- `stock/cluster.sh start changed` starts the RAM host and three brokers with the overlay ahead of the jars.
  `stock/cluster.sh start` is the stock cluster, with no overlay.

**The released jars were built with the Scala inliner.** A changed Java method is not seen by a Scala caller that
had it inlined. Step 1's first attempt changed `ProducerIdManager.rpc`; the released `BrokerServer` class had that
method's body inside it and went on constructing the old class. Make the change at the caller, or put the caller's
source in `incumbent/` too so it is compiled again.

## Step 1: producer ids (16 Dec 2026)

**Kafka's way.** A broker asks the controller for a block of 1,000 producer ids (AllocateProducerIds), hands them
out, asks for the next block when 90% are gone, and tells clients to try again while a block is on its way. The
controller keeps the next free id in its replicated metadata log. Broker side:
`transaction-coordinator/.../RPCProducerIdManager.java`, 219 lines. Controller side:
`metadata/.../controller/ProducerIdControlManager.java`, 122 lines, with the request, the response and the block
type another 254.

**Here.** A broker writes its own cell, `(kafka, pid, <broker id>)`. The id the memory gives that write is the
producer id. A write's id is its place in the variable's own write order, so no two writes get the same one and
nothing is claimed ahead of time. `java/org/frognet/kafka/RibbitProducerIdManager.java` is 36 lines and the method
is one write. The change to Kafka is one statement in `incumbent/core/.../kafka/server/BrokerServer.scala`.

**Checked.**

| check | result |
|---|---|
| `tests/test_write_ids_are_unique.sh`: three Java processes write one variable 2,000 times each, at once | 6,000 writes, 6,000 distinct ids, each writer's ids ascending |
| suite tests that take a producer id, against the changed brokers: 0090_idempotence, 0094_idempotence_msg_timeout, 0098_consumer_txn, 0103_transactions, 0103_transactions_local | all passed |
| producer ids given during those tests, from the brokers' logs (`[RIBBIT-PID]`) | 21 across the three brokers, none given twice |
| blocks the controller allocated (`Replaying ProducerIdsRecord` in the brokers' logs) | 0; in the same tests with stock brokers, 3 |
| the whole suite against the changed brokers (`tools/run-suite.sh ... changed-quick -Q -p2`) | 179 passed, 13 skipped, 0 failed in 1,243 s; stock was 179, 13, 0 in 1,229 s (`BASELINE.md`) |
| producer ids given during the whole suite | 29 across the three brokers, none given twice; 0 blocks from the controller |

0090 failed once, on its first run seconds after the cluster started, with "Not coordinator" from a group
coordinator that was not up yet, and passed when run again. `stock/cluster.sh` now waits for a group coordinator
to answer before it returns.

**What it leaves open** is in `QUESTION-3.md`, 12.

## Next steps, in the order the study suggests

1. The broker's presence: its registration and heartbeat to the controller become its own cell, gone with its
   session.
2. A leader's in-sync set: AlterPartition becomes the leader's own cell.
3. The coordinators' state: what `CoordinatorRuntime` appends to `__consumer_offsets` and waits to see replicated
   becomes cells the coordinator owns.
4. A partition's log: the followers' fetches and the high watermark go when there is one copy.
