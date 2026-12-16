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
export LD_LIBRARY_PATH=../src:../src-cpp KAFKA_PATH="$KAFKA" CLASSPATH="$HERE/stock/libs/*" TEST_KAFKA_VERSION=4.4.0
export JAVA_TOOL_OPTIONS= _JAVA_OPTIONS=
./test-runner "$@" 2>&1 | tee "$HERE/results/suite-$LABEL.log"
