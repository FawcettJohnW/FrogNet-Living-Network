# Kafka on Ribbit

Apache Kafka 4.4.0 converted to FrogNet shared memory by `../../docs/CONVERTING-TO-RIBBIT.md`. Started 16 Dec 2026.
`VERSION` says where it stands. **Phase 1 is under way: the incumbent is built and baselined and its internal
conversations are mapped. There is no conversion code yet.**

A thread picking this up reads, in order: `../../docs/CONVERTING-TO-RIBBIT.md`,
`../../docs/PROGRAMMING-RIBBIT-BEST-PRACTICES.md`, `DESIGN.md`, `QUESTION-3.md`, `BASELINE.md`, then runs the
baseline again before changing anything.

| file | what it holds |
|---|---|
| `KAFKA-SUITE-MAP.md` | the oracle, test by test: what each needs from the broker and what stock did |
| `BASELINE.md` | how stock was stood up and the suite's result against it |
| `study-request-surface.md` | Kafka's 95 request types and whose each is |
| `study-where-the-parts-talk.md` | every conversation between the broker's own parts, with file and function |
| `study-groups.md` | the classic consumer group: its states, what each answers, and what the contract needs |
| `QUESTION-3.md` | the register |
| `DESIGN.md` | the proposed truth table and the decisions to make before code |
| `stock/`, `tools/` | the scripts below |

## The incumbent and the oracle

- **Incumbent:** Apache Kafka 4.4.0 (tag `4.4.0`, commit 1156b27), Apache License 2.0. Source:
  `https://github.com/apache/kafka`.
- **Oracle:** librdkafka v2.16.0 (commit c6c9973), its own suite, `tests/test-runner`. It is a real client
  driving a broker over the wire, so it judges any broker. Kafka's in-tree tests start brokers inside the JVM
  and cannot judge a different one.

## One command each

Clone Kafka at `4.4.0` and librdkafka at `v2.16.0` somewhere; the commands take their paths. Run from this
directory.

```sh
stock/get-stock.sh                       # the released broker jars from Maven Central, into stock/libs
stock/cluster.sh start                   # three stock brokers on localhost:9092, 9094, 9096 (the suite's default scenario)
(cd /path/to/librdkafka && ./configure --disable-sasl --disable-curl && make -j2 libs && make -C tests build)
tools/run-suite.sh /path/to/librdkafka /path/to/kafka stock-quick -Q -p2
python3 tools/suite_map.py /path/to/librdkafka results/suite-stock-quick.log > KAFKA-SUITE-MAP.md
python3 tools/request_surface.py /path/to/kafka > study-request-surface.md
stock/cluster.sh stop
```

librdkafka's `configure` must find RapidJSON (headers only; `rapidjson-dev`, or the `include/rapidjson` directory
of `https://github.com/Tencent/rapidjson` copied to `/usr/local/include`). Without it four tests skip.

`stock/get-stock.sh` takes the broker from its released jars. Kafka's own Gradle build needs
`services.gradle.org` and `plugins.gradle.org`; a sandbox that cannot reach them cannot run it.

## Changing the incumbent (phase 1, step 4)

```sh
tools/compile-changed.sh /path/to/kafka core/src/main/scala/kafka/server/ReplicaFetcherThread.scala
stock/cluster.sh stop; stock/cluster.sh start
```

A changed broker source is compiled against the released jars into `stock/overlay`, which the cluster puts
ahead of the jars. Both a Java and a Scala file of the broker have been compiled this way unchanged.
