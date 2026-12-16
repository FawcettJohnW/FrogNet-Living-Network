# Kafka on Ribbit: the register

Every red gets the three questions, in order: is the implementation wrong; was the contract misread; does Kafka
expose something the memory declines to reproduce. An entry is a decision with its reason.

There is no conversion code yet, so there are no reds. What follows is the list of places where the study
(`study-where-the-parts-talk.md`) says a question-3 answer is likely. Each is a candidate until a test makes it a
red and it is decided.

| # | what Kafka's contract says | why it is a candidate | where it will show |
|---:|---|---|---|
| 1 | A record outlives its producer. A consumer may start at offset 0 days later. | In the memory a writer's family goes when its session ends unless the family says it stays. A partition's log has to be a thing that owns its records, keeps them past the producer, and asserts them again after a split or a merge. Redis and MQTT did not need this. | every consume test that reads what an earlier client produced |
| 2 | One order per partition. An offset never changes once readable. | Many producers write to one partition: a contested truth. One owner applies their writes, and the write-order id is the offset. Offsets may have gaps in Kafka already (transaction markers, compaction), so they need not be dense. | 0005_order, 0012_produce_consume, every offset test |
| 3 | `acks=all` answers when every in-sync replica has the record. | With one memory there is one copy. The answer goes when the write has its id. `min.insync.replicas` and the replication factor are accepted and have no effect. | 0008_reqacks |
| 4 | A partition has a leader, replicas and an in-sync set, and Metadata reports them. Clients send to the leader. | There is no leader. Metadata has to name something a client can connect to; every front can serve every partition. What it reports as leader, replicas and in-sync set is a decision. | Metadata in every test; 0101, 0104 (fetch from follower) |
| 5 | A group's coordinator is the leader of one partition of `__consumer_offsets`; FindCoordinator names it. | The group is an object in the memory. FindCoordinator can name any front. The internal topics do not exist; a client that lists topics must not be surprised by that. | every consumer group test |
| 6 | The idempotent producer: the broker rejects a batch whose sequence it has already taken. | The client does retry on its own, so the check is contract and stays, per producer id and partition. | 0090, 0094 |
| 7 | A transaction's records become readable together, and a reader asking for committed data stops at the last stable offset. | A batch is one value in the memory. Whether WriteTxnMarkers' effect (control records that take an offset) must be reproduced exactly is the question. | 0098, 0103, 0129 |
| 8 | Record values are bytes, often compressed by the producer as a whole batch. | A bag stored in the memory is ASCII, and the wire sends differences against the last value. A compressed batch gains nothing from either. | the bench, not the suite |
| 9 | Retention by time and size, and compaction by key. | The log's owner runs it, on its schedule. Nothing in the first block tests it; 0077_compaction does. | 0077_compaction |
| 10 | On a network split, the side without a partition's leader cannot produce to it. | The partition is in view only on its owner's side, and a produce on the other side fails at once. Same availability as Kafka. Recorded so nobody claims otherwise. | no suite test; the simulator |
| 11 | A group drops a member whose heartbeats stopped, drops members that did not rejoin in time, and gives up on a leader that did not send the assignment (`study-groups.md`). | Each is a decision made because nothing was written. A held read fires on a write. The group object needs to act at a time the contract fixes; a member's connection staying open does not excuse it. This is a contract deadline, like a Fetch's wait time, not an expiry timer or a retry. | 0018_cgrp_term, 0106_cgrp_sess_timeout, 0089 and 0091 (max poll interval), 0113 |
| 12 | A producer id is never given twice, for the life of the cluster. Kafka keeps the next free one in its replicated metadata log. | Phase 1 step 1 takes the id from a write's place in the memory's write order (`PHASE1.md`). A new memory starts that order again at 1, while the brokers' logs on disk still hold records under the old ids. It is candidate 1 again: something that has to outlive every session and the memory itself. | no suite test restarts the memory; decided with candidate 1 |
