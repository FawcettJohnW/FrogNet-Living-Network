# Kafka 4.4.0: the classic consumer group, as the coordinator defines it

Phase 1, step 6: a core algorithm written down so the reader need not see the source. librdkafka's suite uses this
protocol by default (its tests for the newer one skip under "classic"), so it is the first-block group contract.
Source: `group-coordinator/src/main/java/org/apache/kafka/coordinator/group/` at tag 4.4.0. The states and what
each answers are from the comments in `classic/ClassicGroupState.java`, which are the coordinator's own statement
of its contract; the function names are from `GroupMetadataManager.java` (10,040 lines).

## What problem it solves

Several consumers with one group id share the partitions of the topics they subscribe to, each partition read by
one member at a time, and they agree again whenever a member comes, goes or stops answering. The coordinator does
not compute who gets what. It collects the members, picks one of them as leader, hands the leader the member
list, and takes back the leader's assignment for everyone.

## The five states and what each answers

| state | join | sync | heartbeat | offset commit | leaves the state when |
|---|---|---|---|---|---|
| Empty: no members; kept while it still has offsets | answered normally; a new member starts a rebalance | UNKNOWN_MEMBER_ID | UNKNOWN_MEMBER_ID | UNKNOWN_MEMBER_ID | a member joins (PreparingRebalance); its last offsets expire (Dead) |
| PreparingRebalance: collecting members | parked "until all expected members have joined" | REBALANCE_IN_PROGRESS | REBALANCE_IN_PROGRESS | allowed "from previous generation" | "some members have joined by the timeout" (CompletingRebalance); all have left (Empty) |
| CompletingRebalance: waiting for the leader's assignment | a new member, or one with changed metadata, starts again | followers' syncs parked until Stable; the leader's sync carries the assignment | REBALANCE_IN_PROGRESS | REBALANCE_IN_PROGRESS | the leader's sync arrives (Stable); a join, a leave or a member failure (PreparingRebalance) |
| Stable | a follower with unchanged metadata gets the current group back; the leader, or a follower with new metadata, starts a rebalance | answered with the current assignment | answered normally | allowed from a member of the current generation | a heartbeat is missed, a member leaves, the leader rejoins, a follower joins with new metadata (PreparingRebalance) |
| Dead: being removed | UNKNOWN_MEMBER_ID | UNKNOWN_MEMBER_ID | UNKNOWN_MEMBER_ID | UNKNOWN_MEMBER_ID | never |

Offset fetches are allowed in every state.

The only legal moves (`ClassicGroupState`, the static block): into PreparingRebalance from Stable,
CompletingRebalance or Empty; into CompletingRebalance from PreparingRebalance; into Empty from
PreparingRebalance.

## Where it is in the source

| step | function in `GroupMetadataManager.java` |
|---|---|
| a join arrives | `classicGroupJoin`, then `classicGroupJoinNewMember` (`...NewStaticMember`, `...NewDynamicMember`) or `classicGroupJoinExistingMember` |
| decide whether to start a rebalance or finish one | `maybePrepareRebalanceOrCompleteJoin`, `tryCompleteInitialRebalanceElseSchedule` |
| every expected member has joined, or the timeout passed | `completeClassicGroupJoin`: the generation goes up, the parked joins are answered, the leader's answer carries the member list |
| wait for the leader's assignment | `schedulePendingSync`, `expirePendingSync` |
| a sync arrives | `classicGroupSync`, `classicGroupSyncToClassicGroup` |
| a heartbeat arrives | `classicGroupHeartbeat`, `classicGroupHeartbeatToClassicGroup` |
| a member's heartbeats stop | `expireClassicGroupMemberHeartbeat` |
| a member leaves | `classicGroupLeave`, `classicGroupLeaveToClassicGroup` |

Each of these returns a `CoordinatorResult`: an answer and records. The records go to `__consumer_offsets` and the
answer is held until they are replicated (`study-where-the-parts-talk.md`, section 4).

## What the contract needs from whatever replaces it

- One decider per group. Members do not decide; they send what they have and get the group's state back.
- A generation number that goes up once per completed rebalance. A commit or a sync carrying an old one is
  refused.
- Four waits whose length the contract fixes, each ending in a decision made because something did **not**
  happen: the rebalance timeout (members that did not rejoin are dropped), the initial rebalance delay, the
  pending-sync timeout (the leader did not send the assignment), and the session timeout (a member's heartbeats
  stopped). A member whose connection is still open but which has stopped heartbeating is still dropped.
- Parked answers: a join is not answered until the rebalance completes, and a follower's sync is not answered
  until the leader's arrives.
- The newer protocol (`consumerGroupHeartbeat`, under `modern/`) moves the assignment into the coordinator and
  has the same shape of waits (`scheduleConsumerGroupSessionTimeout`, `...RebalanceTimeout`, `...JoinTimeout`,
  `...SyncTimeout`). It and the classic one can serve the same group during a migration
  (`classicGroupJoinToConsumerGroup`, `classicGroupSyncToConsumerGroup`).
