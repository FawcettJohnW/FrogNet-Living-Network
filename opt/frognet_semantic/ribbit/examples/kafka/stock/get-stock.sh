#!/bin/bash
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#                                                              #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#                                                              #
#  This program is free software; you can redistribute it      #
#  and/or modify it under the terms of the GNU General Public  #
#  License as published by the Free Software Foundation;       #
#  version 2 of the License, and no other version.             #
#                                                              #
#  This program is distributed in the hope that it will be     #
#  useful, but WITHOUT ANY WARRANTY; without even the implied  #
#  warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR     #
#  PURPOSE.  See the GNU General Public License for details.   #
#                                                              #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
# Fetch the released Kafka 4.4.0 broker, its tools and everything they depend on from Maven Central into stock/libs,
# and the Scala compiler into stock/scalac (for tools/compile-java.sh). Needs Maven and a JDK (17 or newer).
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
