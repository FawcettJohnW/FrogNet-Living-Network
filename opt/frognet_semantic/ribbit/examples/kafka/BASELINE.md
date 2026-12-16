# Kafka on Ribbit: the stock baseline

Run 16 Dec 2026 in a two-core, 8 GB x86-64 sandbox. Everything a later number is compared with comes from here.

## What ran

- **Broker:** Apache Kafka 4.4.0 from its released jars (`stock/get-stock.sh`), three brokers that are also the
  three controllers, on localhost (`stock/cluster.sh`). The settings are the ones librdkafka's own launcher writes
  for its "default" scenario (`tests/cluster_testing.py` over trivup 0.15's `server.properties.template`): topics
  created on first use with 4 partitions and replication factor 3; the internal topics at replication factor 3
  with a minimum of 2 in sync; a rack per broker; the standard authorizer with everyone allowed where no ACL
  says otherwise; brokers and controllers talking to each other as `admin` over SASL PLAIN on their own
  listeners, and clients on a PLAINTEXT listener.
- **Suite:** librdkafka v2.16.0, `tests/test-runner -Q -p2` (quick mode, two tests at a time), classic group
  protocol, through `tools/run-suite.sh`.

## Result

| | tests |
|---|---:|
| passed | 179 |
| skipped | 13 |
| failed | 0 |
| in the test table but not run by this command | 7 |

Of those seven, three are marked manual (0190_share_consumer_telemetry, 8000_idle, 8001) and four belong to the
suite's `noautocreate` scenario, a cluster with topic creation on first use turned off
(0045_subscribe_update_topic_remove, 0045_subscribe_update_non_exist_and_partchange, 0107_topic_recreate,
0111_delay_create_topics).

Wall time 1,229 seconds. `KAFKA-SUITE-MAP.md` has every test. Of the tests that need a broker, 62 in the first
block and 27 in the later blocks passed.

The 13 skips, by the suite's own reason:

| test | reason it gave |
|---|---|
| 0028_long_topicnames, 0047_partial_buf_tmout, 0079_fork | filtered by the test's own flags (known issue) |
| 0082_fetch_max_bytes | skipped in quick mode |
| 0092_mixed_msgver | message version 1 was removed in Kafka 4.0 |
| 0097_ssl_verify | needs the SSL setup |
| 0126_oauthbearer_oidc, 0135_sasl_credentials, 0142_reauthentication | need a SASL listener for clients |
| 0102_static_group_rebalance_mock, 0147_consumer_group_consumer_mock, 0148_offset_fetch_commit_error_mock, 0153_memberid | for the other group protocol, or the mock cluster lacks the feature |

## What the suite needs from the setup

Each of these is a way the suite failed or skipped before the setup had it. A conversion's run needs the same.

- `BROKERS` in the environment, and `KAFKA_PATH` naming a Kafka install with `bin/`, `config/` and `libs/` in one
  place: some tests run `kafka-topics.sh` and `kafka-acls.sh` and build small Java helpers against the jars
  (`tools/run-suite.sh` makes `stock/home` for this).
- An authorizer, with the cluster's own traffic on an identity the tests' ACLs do not deny (0081, 0109, 0115,
  0119).
- RapidJSON when librdkafka is configured (0053, 0098, 0101, 0110).
- 0052_msg_timestamps timed out once, in a run started seconds after the cluster, and passed alone and in the
  run of record.

## Still to measure against stock

The side-by-side load harness (the guide's phase 1, step 1), the `noautocreate` scenario's four tests, and the
suite under the newer group protocol (`TEST_CONSUMER_GROUP_PROTOCOL=consumer`) and at full length (without `-Q`).
