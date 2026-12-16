#!/bin/bash
# Run librdkafka's own suite against whatever answers on localhost:9092, 9094 and 9096 (stock/cluster.sh, or the
# conversion). The output goes to the terminal and to results/suite-<label>.log.
#   tools/run-suite.sh /path/to/librdkafka /path/to/kafka <label> [test-runner options, e.g. -Q -p2, or TESTS=0012 in the environment]
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
LIBRDKAFKA=$1; KAFKA=$2; LABEL=$3; shift 3
mkdir -p "$HERE/results"
cd "$LIBRDKAFKA/tests"
printf 'metadata.broker.list=localhost:9092,localhost:9094,localhost:9096\n' > test.conf
# Some tests run Kafka's own command-line tools and build small Java helpers against its jars. They expect a
# Kafka install: bin/, config/ and libs/ in one place. stock/home is that, made of links.
rm -rf "$HERE/stock/home"
mkdir -p "$HERE/stock/home/bin"
for f in "$KAFKA"/bin/*.sh; do ln -s "$f" "$HERE/stock/home/bin/"; done   # a real bin/: the scripts find libs/ beside it
ln -sfn "$KAFKA/config" "$HERE/stock/home/config"
ln -sfn "$HERE/stock/libs" "$HERE/stock/home/libs"
export LD_LIBRARY_PATH=../src:../src-cpp KAFKA_PATH="$HERE/stock/home" TEST_KAFKA_VERSION=4.4.0
export BROKERS=localhost:9092,localhost:9094,localhost:9096
export JAVA_TOOL_OPTIONS= _JAVA_OPTIONS=
./test-runner "$@" 2>&1 | tee "$HERE/results/suite-$LABEL.log"
