#!/bin/bash
# Fetch the released Kafka 4.4.0 broker, its tools and everything they depend on from Maven Central into stock/libs,
# and the Scala compiler into stock/scalac (for tools/compile-changed.sh). Needs Maven and a JDK (17 or newer).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE"
mvn -q -B dependency:copy-dependencies -DoutputDirectory=libs
mkdir -p scalac
cat > scalac/pom.xml <<'POM'
<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion>
<groupId>local</groupId><artifactId>scalac</artifactId><version>1</version><packaging>pom</packaging>
<dependencies><dependency><groupId>org.scala-lang</groupId><artifactId>scala-compiler</artifactId><version>2.13.18</version></dependency></dependencies></project>
POM
(cd scalac && mvn -q -B dependency:copy-dependencies -DoutputDirectory=libs)
echo "$(ls libs | wc -l) jars in $HERE/libs; broker $(ls libs | grep '^kafka_2.13')"
