#!/bin/bash
# The stock Kafka cluster librdkafka's suite expects (its "default" scenario: three brokers, topics created on first
# use with 4 partitions and replication factor 3), from the released 4.4.0 jars in libs/. Settings follow what
# librdkafka's own launcher (tests/cluster_testing.py over trivup's server.properties.template) writes.
#   cluster.sh start | stop | status
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
LIBS="$HERE/overlay:$HERE/libs/*"
export JAVA_TOOL_OPTIONS= _JAVA_OPTIONS=
VOTERS="1@localhost:9093,2@localhost:9095,3@localhost:9097"

conf() {  # node number
    local n=$1 port=$((9090 + 2 * $1)) cport=$((9091 + 2 * $1))
    mkdir -p "$HERE/node$n"
    cat > "$HERE/node$n/server.properties" <<EOF
process.roles=broker,controller
node.id=$n
controller.quorum.voters=$VOTERS
listeners=PLAINTEXT://:$port,CONTROLLER://:$cport
advertised.listeners=PLAINTEXT://localhost:$port
inter.broker.listener.name=PLAINTEXT
controller.listener.names=CONTROLLER
listener.security.protocol.map=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
log.dirs=$HERE/node$n/data
num.partitions=4
auto.create.topics.enable=true
delete.topic.enable=true
default.replication.factor=3
offsets.topic.replication.factor=3
share.coordinator.state.topic.replication.factor=3
share.coordinator.state.topic.min.isr=2
group.share.min.record.lock.duration.ms=1000
transaction.state.log.replication.factor=3
transaction.state.log.min.isr=2
broker.rack=RACK$n
replica.selector.class=org.apache.kafka.common.replica.RackAwareReplicaSelector
EOF
}

case "${1:-}" in
start)
    ID=$(java -cp "$LIBS" kafka.tools.StorageTool random-uuid 2>/dev/null | tail -1)
    for n in 1 2 3; do
        conf $n
        java -cp "$LIBS" kafka.tools.StorageTool format -t "$ID" -c "$HERE/node$n/server.properties" > "$HERE/node$n/format.log" 2>&1 \
            || { echo "format failed on node $n"; tail -3 "$HERE/node$n/format.log"; exit 1; }
        nohup java -Xmx640m -Xms256m -cp "$LIBS" kafka.Kafka "$HERE/node$n/server.properties" > "$HERE/node$n/broker.log" 2>&1 &
        echo $! > "$HERE/node$n/pid"
    done
    for n in 1 2 3; do
        port=$((9090 + 2 * n))
        for i in $(seq 1 60); do (echo > /dev/tcp/127.0.0.1/$port) 2>/dev/null && break; sleep 1; done
        (echo > /dev/tcp/127.0.0.1/$port) 2>/dev/null && echo "node $n up on $port (pid $(cat "$HERE/node$n/pid"))" || { echo "node $n did not come up"; tail -5 "$HERE/node$n/broker.log"; exit 1; }
    done
    echo "cluster id $ID"
    ;;
stop)
    for n in 1 2 3; do [ -f "$HERE/node$n/pid" ] && kill "$(cat "$HERE/node$n/pid")" 2>/dev/null; done
    sleep 3
    for n in 1 2 3; do rm -rf "$HERE/node$n"; done
    ;;
status)
    for n in 1 2 3; do [ -f "$HERE/node$n/pid" ] && kill -0 "$(cat "$HERE/node$n/pid")" 2>/dev/null && echo "node $n running" || echo "node $n down"; done
    ;;
*) echo "usage: $0 start|stop|status"; exit 2 ;;
esac
