# Kafka 4.4.0: where its own parts talk to each other

Phase 1, step 3 of `docs/CONVERTING-TO-RIBBIT.md`: every place the incumbent's parts talk to each other or share
state, with file and function. Read from the source at tag 4.4.0 (commit 1156b27). Paths are relative to the Kafka
tree. A row is here only if its file was opened and the function found; the last section lists what has been located
but not yet read through.

The broker side of Kafka is ten modules, 212,678 lines of Java and Scala (`core`, `server`, `server-common`,
`metadata`, `raft`, `storage`, `group-coordinator`, `coordinator-common`, `transaction-coordinator`,
`share-coordinator`, main sources only). The clients are another 199,101.

## 1. The classes that send a request to another node

These are every class on the broker side that builds a request for another broker or for the controller
(found by searching for `InterBrokerSendThread` subclasses, `NodeToControllerChannelManager.sendRequest`, and
`new NetworkClient(`).

| conversation | from | to | request | file |
|---|---|---|---|---|
| a follower copies its leader's log | follower broker | partition leader | Fetch with `replicaId` | `core/.../server/ReplicaFetcherThread.scala`, `RemoteLeaderEndPoint.scala`, `AbstractFetcherThread.scala` (`doWork`, `maybeFetch`, `processFetchRequest`), `BrokerBlockingSender.scala` |
| a leader reports a change to its in-sync set | partition leader | controller | AlterPartition | `server/.../partition/DefaultAlterPartitionManager.java` (`sendRequest`; "We will not time out AlterPartition request, instead letting it retry indefinitely") |
| a broker joins and stays in the cluster | broker | controller | BrokerRegistration, BrokerHeartbeat | `server/.../BrokerLifecycleManager.java` (an event queue; registers, then heartbeats on a period) |
| a controller joins | controller | active controller | ControllerRegistration | `server/.../controller/ControllerRegistrationManager.java` |
| a broker says which disk holds a replica | broker | controller | AssignReplicasToDirs | `server/.../AssignmentsManager.java` |
| a client request the broker cannot decide | broker | controller | Envelope (the client's request inside) | `server/.../ForwardingManagerImpl.java` |
| a topic created on first use | broker | controller | CreateTopics, forwarded | `server/.../KRaftTopicCreator.java` |
| any of the five above | broker | controller | the channel they share | `server/.../NodeToControllerChannelManagerImpl.java`, `NodeToControllerRequestThread.java` |
| the controllers agree on the metadata log | controller | controller | Vote, BeginQuorumEpoch, EndQuorumEpoch, Fetch, FetchSnapshot | `raft/.../KafkaRaftClient.java` (4,162 lines), `KafkaNetworkChannel.java`, `core/.../raft/KafkaRaftManager.scala` |
| a block of producer ids | broker | controller | AllocateProducerIds | `transaction-coordinator/.../RPCProducerIdManager.java` |
| a transaction ends | transaction coordinator | every leader of a partition in it | WriteTxnMarkers | `core/.../coordinator/transaction/TransactionMarkerChannelManager.scala` (`generateRequests`, `addTxnMarkersToSend`, `addTxnMarkersToBrokerQueue`), `TransactionMarkerRequestCompletionHandler.scala` |
| a produce inside a transaction is checked | partition leader | transaction coordinator | AddPartitionsToTxn (verify only) | `server/.../transaction/AddPartitionsToTxnManager.java` |
| a share group's delivery state is kept | broker holding the share partition | share coordinator | Initialize/Read/Write/DeleteShareGroupState, ReadShareGroupStateSummary | `server-common/.../share/persister/PersisterStateManager.java` (1,740 lines) |
| a share group's dead letters | broker | partition leaders | Produce and metadata requests | `server/.../share/dlq/ShareGroupDLQStateManager.java`, `server/.../util/NetworkPartitionMetadataClient.java` |

Of Kafka's 95 request types, 22 exist only for these conversations (`study-request-surface.md`).

## 2. A produce, and what it waits for

`core/src/main/scala/kafka/server/KafkaApis.scala` `handleProduceRequest` calls
`ReplicaManager.handleProduceAppend`, which calls `appendRecords` (`ReplicaManager.scala`):

1. `appendRecordsToLeader` appends the batch to the leader's own log (`Partition.appendRecordsToLeader`,
   `cluster/Partition.scala`). The offsets are assigned inside that append, by the leader, in arrival order
   (`storage/.../log/UnifiedLog.java`, `LogValidator.validateMessagesAndAssignOffsets`).
2. `maybeAddDelayedProduce`: if the producer asked for `acks=all` (`delayedProduceRequestRequired`), the answer is
   not sent. A `DelayedProduce` (`server/.../purgatory/DelayedProduce.java`) is parked in
   `delayedProducePurgatory` under the partition's key. Otherwise the answer goes at once.
3. The parked produce completes when `Partition.checkEnoughReplicasReachOffset(requiredOffset)` says the
   partition's high watermark has passed the batch, or with an error when this broker stops being the leader or
   the replica is no longer assigned (`DelayedProduce.tryComplete`, cases A, B, C), or on the request's timeout.

What moves the high watermark is the followers' own fetches. Each follower's Fetch arrives at the leader like a
consumer's (`KafkaApis.handleFetchRequest`, `fetchRequest.isFromFollower`), and for it the leader calls
`Partition.updateFollowerFetchState`: it records how far that follower has read, calls `maybeExpandIsr`, and then
`maybeIncrementLeaderHW`, which sets the high watermark to the lowest log end among the leader and the in-sync
followers. A raised high watermark is what wakes the parked produces
(`delayedProducePurgatory.checkAndComplete`).

So an `acks=all` produce is: write locally, wait for other machines to come and copy it, learn from their next
request that they have, answer. The follower side is a loop (`AbstractFetcherThread.doWork`): truncate if the
leader's history diverged from its own (`maybeTruncate`, `truncateToEpochEndOffsets`, `truncateOnFetchResponse`),
then fetch and append (`processFetchRequest`, `processPartitionData`).

The in-sync set shrinks when a follower stops keeping up (`Partition.maybeShrinkIsr`) and grows when it catches up
(`maybeExpandIsr`); each change is proposed to the controller with AlterPartition (`prepareIsrShrink`,
`prepareIsrExpand`, `submitAlterPartition`).

## 3. A consumer's fetch

The same `handleFetchRequest`, to `ReplicaManager.fetchMessages`. How far a fetch may read is its isolation
(`storage/.../log/FetchIsolation.java`): a follower reads to the log end, a consumer to the high watermark, and a
consumer that asked for committed transactions only to the last stable offset (`TXN_COMMITTED`). A fetch that
cannot yet be answered is parked as a `DelayedFetch` (`core/.../server/DelayedFetch.scala`); it completes when the
accumulated bytes pass the request's minimum (its case G), on one of seven leadership or log changes (cases A to
F and H), or when its wait time passes.

## 4. The coordinators keep their state in a replicated log

`coordinator-common/.../runtime/CoordinatorRuntime.java` (2,541 lines) is the frame the group coordinator and the
share coordinator run in. Its own description: it maps each partition of an internal topic that this broker
leads to "a coordinator replicated state machine". A write operation produces a response and a list of records;
the records are applied to the state machine in memory and appended to the partition
(`partitionWriter.append`), and the response is held in a `DeferredEventQueue` until the partition's high
watermark passes those records (`HighWatermarkListener`). So every group join, heartbeat that changes anything,
and offset commit is itself an `acks=all` produce to an internal topic, with section 2's wait inside it.

- Which broker is a group's coordinator: `GroupCoordinatorService.partitionFor` is
  `abs(groupId.hashCode) % numPartitions` of `__consumer_offsets`; the leader of that partition is the
  coordinator, and FindCoordinator tells the client which broker that is.
- The entry points a client reaches (`GroupCoordinatorService.java`): `joinGroup`, `syncGroup`, `heartbeat`
  (the classic protocol), `consumerGroupHeartbeat` (the newer one), `shareGroupHeartbeat`,
  `streamsGroupHeartbeat`, `commitOffsets`, `fetchOffsets`. The group logic itself is
  `GroupMetadataManager.java` (10,040 lines) and `OffsetMetadataManager.java` (1,342).
- The internal topics: `__consumer_offsets`, `__transaction_state`, `__share_group_state`,
  `__cluster_metadata` (`clients/.../common/internals/Topic.java`).

## 5. What this says about the conversion

Stated as the guide asks, for each piece of shared state: who changes it, who reads it, and what order readers
need.

| state | who changes it in Kafka | who reads it | order readers need |
|---|---|---|---|
| a partition's records | its leader, appending what producers send | consumers; followers | one order per partition, the leader's arrival order; an offset never changes once a consumer could have read it |
| how far a partition is safe to read (high watermark) | its leader, from what followers report | consumers, parked produces, the coordinators | only moves forward |
| a partition's leader and in-sync set | the controller, on a leader's proposal or a broker's absence | every broker (through the metadata log), clients (through Metadata) | by leader epoch |
| which brokers exist | the controller, from registrations and heartbeats | every broker, clients | by metadata offset |
| topics and their configuration | the controller, from client requests forwarded to it | every broker, clients | by metadata offset |
| a group's members and assignment | that group's coordinator | the group's members | by group epoch or generation |
| a group's committed offsets | that group's coordinator, on a member's commit | the group's members | last commit per partition |
| a transaction's state | its transaction coordinator | the leaders of its partitions (through markers), readers of committed data | begin, then commit or abort, once |

Rows 2, 3 and 4 exist to keep copies of a log in step across brokers. With one memory there is one copy of a
partition's log, so there is nothing to report, propose or elect. Rows 1 and 6 to 8 are the contract.

## 6. Located, not yet read through

`metadata/.../controller/QuorumController.java` (2,248 lines) and `ReplicationControlManager.java` (2,583): how
the controller decides leaders. `core/.../server/metadata/BrokerMetadataPublisher.scala`: how a broker applies
the metadata log. `core/.../coordinator/transaction/TransactionCoordinator.scala` (1,116) and
`TransactionStateManager.scala` (830). `core/.../server/share/SharePartition.java` (3,656) and
`SharePartitionManager.java` (991). `storage/.../log/UnifiedLog.java` (2,811) and `ProducerStateManager.java`
(713): the log itself, segments, retention, compaction and producer sequence numbers.
