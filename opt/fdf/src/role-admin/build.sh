#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
# build.sh -- [ROLE_ADMIN_BASE_V1] build/frognet-ram.jar, build/role-admin-core.jar (Java 8: Android and any JVM),
# build/role-admin-desktop.jar (JavaFX 21, from Maven Central into build/fx) and the tests' classes (build/test)
set -eu; D=$(cd "$(dirname "$0")" && pwd); B=$D/build; mkdir -p $B/fx
"$D/../frognet-ram-java/build.sh" >/dev/null; cp "$D/../frognet-ram-java/build/frognet-ram.jar" $B/
rm -rf $B/core $B/desktop $B/test; mkdir -p $B/test
javac --release 8 -Xlint:-options -cp $B/frognet-ram.jar -d $B/core $(find $D/core/src -name '*.java')
jar cf $B/role-admin-core.jar -C $B/core .
for m in base graphics controls web media; do f=javafx-$m-21.0.5-linux.jar
  [ -s $B/fx/$f ] || curl -sf --retry 6 --retry-all-errors --retry-delay 5 -o $B/fx/$f https://repo1.maven.org/maven2/org/openjfx/javafx-$m/21.0.5/$f; done
javac --release 21 -cp "$B/frognet-ram.jar:$B/role-admin-core.jar:$(ls $B/fx/*.jar | tr '\n' ':')" -d $B/desktop $(find $D/desktop/src -name '*.java')
jar cf $B/role-admin-desktop.jar -C $B/desktop .
javac -cp "$B/frognet-ram.jar:$B/core" -d $B/test $D/test/*.java
ls -la $B/*.jar
