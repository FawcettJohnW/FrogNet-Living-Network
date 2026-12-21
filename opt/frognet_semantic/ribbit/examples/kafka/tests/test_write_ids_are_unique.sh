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
# Three Java processes, each a session of its own, write their own cell of one variable 2,000 times at once. Every
# write must be given an id no other write was given, and each writer's ids must only go up. This is what lets a
# broker take a producer id from one write, with no block to claim and nobody to ask (PHASE1.md, step 1).
#   tests/test_write_ids_are_unique.sh        (after make, stock/get-stock.sh and tools/compile-java.sh)
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
unset JAVA_TOOL_OPTIONS _JAVA_OPTIONS
PORT=${PORT:-8891}
"$HERE/build/ribbit-kafka-host" --listen 127.0.0.1:$PORT > "$HERE/build/test-host.log" 2>&1 &
HOST=$!
trap 'kill $HOST 2>/dev/null' EXIT
for i in $(seq 1 50); do (echo > /dev/tcp/127.0.0.1/$PORT) 2>/dev/null && break; sleep 0.1; done
mkdir -p "$HERE/build/tests"
javac -nowarn -d "$HERE/build/tests" -cp "$HERE/stock/overlay:$HERE/stock/libs/*" "$HERE/tests/WriteIds.java"
for w in a b c; do
    RIBBIT_RAM=127.0.0.1:$PORT java -Djna.library.path="$HERE/build" -cp "$HERE/build/tests:$HERE/stock/overlay:$HERE/stock/libs/*" WriteIds $w 2000 > "$HERE/build/tests/ids-$w.txt" &
    eval "P$w=$!"
done
wait $Pa $Pb $Pc
total=$(cat "$HERE"/build/tests/ids-?.txt | wc -l)
distinct=$(cat "$HERE"/build/tests/ids-?.txt | sort -n | uniq | wc -l)
ordered=yes
for w in a b c; do sort -n -c "$HERE/build/tests/ids-$w.txt" 2>/dev/null && [ "$(sort -n "$HERE/build/tests/ids-$w.txt" | uniq -d | wc -l)" = 0 ] || ordered=no; done
echo "writes $total, distinct ids $distinct, each writer's ids ascending: $ordered, lowest $(cat "$HERE"/build/tests/ids-?.txt | sort -n | head -1), highest $(cat "$HERE"/build/tests/ids-?.txt | sort -n | tail -1)"
[ "$total" = 6000 ] && [ "$distinct" = 6000 ] && [ "$ordered" = yes ] && echo PASS || { echo FAIL; exit 1; }
