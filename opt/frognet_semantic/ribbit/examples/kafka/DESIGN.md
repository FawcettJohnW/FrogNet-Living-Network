# Kafka on Ribbit: the design

Written 16 Dec 2026, from the study (`study-where-the-parts-talk.md`, `study-request-surface.md`) and the Redis and
WorldShepherd designs. The region and the fronts are not built yet; phase 1's changes to the Java broker are in `PHASE1.md`.

## The contract

Kafka's wire protocol as its clients speak it, and librdkafka's own suite passing unmodified against it
(`KAFKA-SUITE-MAP.md`). 61 of Kafka's 95 request types are client contract; 18 of them are the first block
(a producer, a consumer, a consumer group). 22 are Kafka's own parts talking to each other and are not built. 12
ask about machinery that is gone and are answered from what is there.

## The shape (the Redis shape)

    stock Kafka client --Kafka protocol--> front (a participant, on any node) --FNW1--> the Kafka Role's RAM manager

- A front speaks the Kafka protocol to clients and holds no data. Start ten and they serve one set of topics.
- The Kafka Role's RAM manager holds the logs and the groups. Each partition and each group is an object in it
  that writes only into its own space.
- A client's request is a cell in its front's own space. The object it concerns holds a read on those cells,
  does what it needs to do, and sets the result as its own value. The front's held read on that value answers
  the client.

What is not there: replicas, leaders, the in-sync set, the high watermark, follower fetches, the controller, the
controller quorum, the metadata log, broker registration and heartbeats, request forwarding, the internal topics,
transaction markers sent between brokers.

## The truth table (first block)

| truth | owner (its one writer) | indices | latest or distinct | readers | trigger family | derived instead? |
|---|---|---|---|---|---|---|
| a client's request that changes something (produce, create topic, join, commit) | the front that received it | `kafka.ask`, front, n | distinct | the object it names | the object holds one read on every front's asks for it | |
| a topic: name, id, partition count, configuration | the Kafka region | `kafka.topic`, topic, `meta` | latest | every front | every front holds `kafka.topic`, any, `meta` and answers Metadata from it | |
| a partition's records | that partition, in the region | `kafka.log`, topic.partition, offset | distinct; the write-order id is the offset | fronts serving a Fetch | a fetch with nothing to return holds a read past its offset on `kafka.log`, topic.partition, any | |
| a partition's log end | | | | | | yes: the last cell's id |
| a partition's log start | that partition (moved by DeleteRecords and retention) | `kafka.logstart`, topic, partition | latest | fronts (ListOffsets, out-of-range fetches) | | |
| a front is here, at this address | that front | `kafka.front`, front, `address` | latest, gone with its session | every front (the broker list in Metadata) | `kafka.front`, any, `address` | |
| a member is in a group, with its subscription and protocol data | the front holding that client's connection | `kafka.member`, group, member | latest, gone with the client's session | that group | the group holds `kafka.member`, group, any | |
| a group's state: generation or epoch, its leader, the protocol chosen | that group, in the region | `kafka.group`, group, `state` | latest | the members' fronts | each member's front holds it; a change answers a parked JoinGroup or turns a Heartbeat into "rebalance" | |
| a member's assignment | that group | `kafka.assign`, group, member | latest | that member's front | the member's front holds its own | |
| a group's committed offset for a partition | that group (a commit is an ask, checked against the generation) | `kafka.offset`, group, topic.partition | latest | the members' fronts (OffsetFetch) | none: read when asked | |
| the next producer id | the region | `kafka.pid`, `next`, `next` | latest | nobody: InitProducerId is an ask the region answers | | |
| how many members, how far behind a group is, which groups exist | | | | | | yes: read from the families when asked |

How each first-block request is answered:

- **Produce**: the front writes the batch as an ask; the partition takes it in arrival order, gives it its
  offset and writes it; the front answers with that offset when the partition's write has its id. `acks` 0, 1 and
  all get the same thing.
- **Fetch**: the front reads `kafka.log` from the fetch offset. With nothing to return it holds the read until
  there is, or until the request's own wait time passes, which is the contract's and not a retry.
- **Metadata**: from the held topic cells and the front cells.
- **JoinGroup, SyncGroup, Heartbeat, LeaveGroup, ConsumerGroupHeartbeat**: the front writes or removes its
  member cell; the group decides; the front answers from the group's state and the member's assignment.
- **OffsetCommit, OffsetFetch**: an ask to the group; a read of the group's offset cells.
- **FindCoordinator**: any front; the answer names the front that was asked.

## Decided (John, 16 Dec 2026)

- **A record is one cell**, with key, value, headers and timestamp as fields (decision 1 below, the second way).
- **Every front names itself** as the leader of every partition in Metadata (decision 3, the first way).
- **The fronts and the region are C++** on the Ribbit library; the Java broker reaches the memory through the
  same library during phase 1 (decision 5). It is loaded with JNA, which `cpp/include/ram_client.hpp` names.

## Decisions as they were put

1. **What a record is in the memory.** A Kafka record batch is binary and usually compressed by the producer, and
   a bag in the memory is ASCII. Two ways: (a) store the batch as the client sent it, encoded as text, and return
   the same bytes; or (b) open the batch, store one cell per record with key, value, headers and timestamp as
   fields, and build batches again on fetch. (a) is simpler and keeps every byte. (b) lets a JSON value be sent
   as a difference from the last one, which is the case the comparison is about, and costs a decode and an encode
   on the front. I would build (b), with a value that is not text stored encoded.
2. **Where a partition's records live when nobody is producing.** They outlive the producer and its front. The
   partition object in the Role's RAM manager keeps them, on disk past a size, and asserts them again after a
   split or a merge. This is the first thing a conversion adds to the model (`QUESTION-3.md`, 1).
3. **What Metadata says the leader is.** Clients send a produce or a fetch only to the broker Metadata names as
   the partition's leader. Either every front names itself as leader of every partition, or partitions are
   spread over the fronts by a rule every front computes the same way. The first sends each client to one
   front; the second spreads a client's connections.
4. **The classic group protocol's leader-side assignment.** In JoinGroup and SyncGroup the client that leads
   the group computes the assignment and sends it in; that is contract and the group stores what it is sent. In
   ConsumerGroupHeartbeat the group computes it.
5. **A front that is not a Java program.** The fronts and the region are C++ on the Ribbit library, as Redis's
   and MQTT's are. Phase 1's changes to the Java broker, made to learn from it, reach the memory through the same
   C++ library over JNI.

## Later blocks

Transactions and the idempotent producer (`QUESTION-3.md`, 6 and 7), share groups (the factory in best practices
6a: the share partition creates deliveries and assigns each on demand), streams groups, security and quotas,
retention and compaction. Each gets its rows when its tests are next.
