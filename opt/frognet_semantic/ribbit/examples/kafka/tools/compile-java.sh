#!/bin/bash
# Compile this example's Java into stock/overlay, which `stock/cluster.sh start changed` puts ahead of the released
# jars: the example's own classes (java/) and the Kafka sources it changes (incumbent/, each at its Kafka path).
# Kafka's Gradle build is not needed: a changed file compiles against the released jars.
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
unset JAVA_TOOL_OPTIONS _JAVA_OPTIONS
rm -rf "$HERE/stock/overlay"; mkdir -p "$HERE/stock/overlay"
CP="$(ls "$HERE"/stock/libs/*.jar | tr '\n' ':')"
SCALA=$(find "$HERE/incumbent" -name '*.scala' 2>/dev/null || true)
JAVA=$(find "$HERE/java" "$HERE/incumbent" -name '*.java')
if [ -n "$SCALA" ]; then
    java -Xmx1g -cp "$HERE/stock/scalac/libs/*" scala.tools.nsc.Main -nowarn -release 17 -cp "$CP" -d "$HERE/stock/overlay" $SCALA $JAVA
fi
javac -nowarn -d "$HERE/stock/overlay" -cp "$HERE/stock/overlay:$CP" $JAVA
echo "$(find "$HERE/stock/overlay" -name '*.class' | wc -l) classes in $HERE/stock/overlay"
