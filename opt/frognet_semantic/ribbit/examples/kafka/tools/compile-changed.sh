#!/bin/bash
# Compile changed Kafka broker sources against the released jars into stock/overlay, which stock/cluster.sh puts
# ahead of the jars. This is how a phase-1 change to the incumbent is built: Kafka's own Gradle build needs
# plugins.gradle.org, which is not reachable from every sandbox, and a change to a few files does not need it.
#   tools/compile-changed.sh /path/to/kafka core/src/main/scala/kafka/server/ReplicaFetcherThread.scala server/src/main/java/...
set -eu
STOCK=$(cd "$(dirname "$0")/../stock" && pwd)
KAFKA=$1; shift
export JAVA_TOOL_OPTIONS= _JAVA_OPTIONS=
mkdir -p "$STOCK/overlay"
CP="$STOCK/overlay:$(ls "$STOCK"/libs/*.jar | tr '\n' ':')"
JAVA=(); SCALA=()
for f in "$@"; do case "$f" in *.java) JAVA+=("$KAFKA/$f");; *.scala) SCALA+=("$KAFKA/$f");; *) echo "not a source file: $f"; exit 2;; esac; done
if [ ${#SCALA[@]} -gt 0 ]; then
    java -Xmx1g -cp "$STOCK/scalac/libs/*" scala.tools.nsc.Main -nowarn -release 17 -cp "$CP" -d "$STOCK/overlay" "${SCALA[@]}" "${JAVA[@]}"
fi
if [ ${#JAVA[@]} -gt 0 ]; then
    javac -nowarn -d "$STOCK/overlay" -cp "$CP" "${JAVA[@]}"
fi
echo "$(find "$STOCK/overlay" -name '*.class' | wc -l) classes in $STOCK/overlay"
