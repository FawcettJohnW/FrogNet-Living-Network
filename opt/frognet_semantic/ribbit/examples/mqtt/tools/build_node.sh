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
# build_node.sh -- the MQTT Role's node programs, static, for one machine type (2026-12-07).
#
#   tools/build_node.sh aarch64      (the Pi; cross-built)
#   tools/build_node.sh x86_64
#
# Results: node/<arch>/mosquitto (the broker: Mosquitto 2.1.2 over the memory), node/<arch>/mqtt-ram (the memory),
# node/<arch>/mosquitto_pub and node/<arch>/mosquitto_sub (Mosquitto's own clients).
#
# The build is done in a copy (build/node-<arch>), so the tree's own x86 objects (tools/build.sh, the suite) are not
# touched. A static program cannot load a plugin, so the node broker is built without the plugins and without what
# needs libraries a node does not carry: the HTTP API (libmicrohttpd), the sqlite persistence plugin, the editline
# shell. MQTT on TCP and websockets, TLS, password and ACL files, bridges and persistence are in.
#
# cJSON (one C file, MIT) is compiled in from tools/deps/cjson (a copy of cJSON.c, cJSON.h and LICENSE from
# https://github.com/DaveGamble/cJSON). The aarch64 build takes lz4 and OpenSSL from the platform's own arm64
# dependencies (rinab/build/arm-deps, made by rinab/tools/build_arm64.sh).
set -euo pipefail
A=${1:?aarch64|x86_64}
HERE=$(cd "$(dirname "$0")/.." && pwd)
P=$(cd "$HERE/../../cpp" && pwd)
RINAB=$(cd "$HERE/../../../../fdf/src/fdf-source/rinab" && pwd)
CJSON_SRC=${CJSON_SRC:-$HERE/tools/deps/cjson}
[ -f "$CJSON_SRC/cJSON.c" ] || { echo "build_node.sh: no cJSON source at $CJSON_SRC (set CJSON_SRC)"; exit 1; }
S=$HERE/build/node-$A
JOBS=${JOBS:-$(nproc)}
if [ "$A" = aarch64 ]; then
  X=aarch64-linux-gnu-; ARM=${ARM:-$RINAB/build/arm-deps}
  [ -f "$ARM/openssl/libssl.a" ] || { echo "build_node.sh: no $ARM/openssl/libssl.a: run rinab/tools/build_arm64.sh first"; exit 1; }
  XI="-I$ARM/lz4/lib -I$ARM/openssl/include"; XL="-L$ARM/lz4/lib -L$ARM/openssl"
else
  X=""; XI=""; XL=""
fi
rm -rf "$S"; mkdir -p "$S/cpp/bin" "$S/deps/include/cjson" "$S/deps/lib" "$HERE/node/$A"
( cd "$HERE" && tar cf - --exclude='*.o' --exclude='*.so' --exclude='*.so.*' --exclude='*.a' --exclude='front/test' \
    --exclude='front/src/mosquitto' --exclude='front/src/mqtt-ram' front region VERSION ) | ( cd "$S" && tar xf - )
( cd "$P" && tar cf - include src ) | ( cd "$S/cpp" && tar xf - )
printf '// Copyright (C) 2016-2026 Fawcett Innovations LLC\n// SPDX-License-Identifier: GPL-2.0-only\n// written by tools/build_node.sh from VERSION\n#define RIBBIT_MQTT_VERSION "%s"\n' "$(cat "$HERE/VERSION")" > "$S/region/ribbit_mqtt_version.h"

echo "== cJSON ($A)"
cp "$CJSON_SRC/cJSON.h" "$S/deps/include/cjson/cJSON.h"
${X}gcc -O2 -c "$CJSON_SRC/cJSON.c" -o "$S/deps/cJSON.o"
${X}ar cr "$S/deps/lib/libcjson.a" "$S/deps/cJSON.o"

echo "== platform objects ($A)"
CXX="${X}g++ -std=c++20 -O2 -pthread -I$S/cpp/include $XI"
for f in frogram ram_client ribbit_space ribbit_pp ram_host; do
  $CXX -Wno-free-nonheap-object -c "$S/cpp/src/$f.cpp" -o "$S/cpp/bin/$f.o" &
done; wait

echo "== mqtt-ram ($A)"
$CXX -Wno-free-nonheap-object -I"$S/region" "$S/region/mqtt_ram.cpp" "$S/cpp/src/lf_ebr.cpp" "$S/cpp/bin/ram_host.o" "$S/cpp/bin/frogram.o" \
  $XL -llz4 -lcrypto -ldl -static -o "$S/mqtt-ram"

echo "== the broker and Mosquitto's clients ($A)"
OPTS="WITH_DOCS=no WITH_JEMALLOC=no WITH_HTTP_API=no WITH_SQLITE=no WITH_EDITLINE=no WITH_SHARED_LIBRARIES=no WITH_STATIC_LIBRARIES=yes WITH_SRV=no WITH_GMOCK=no WITH_ARGON2=no"
MK() { make -C "$S/front/$1" -j"$JOBS" $OPTS CROSS_COMPILE="$X" CC=gcc CXX="g++ $XI" AR=ar RIBBIT="$S/cpp" \
         CPPFLAGS="-I$S/deps/include $XI" LDFLAGS="-static -L$S/deps/lib $XL" "${@:2}"; }
MK libcommon libmosquitto_common.a
MK lib libmosquitto.a
MK src mosquitto
MK client static_pub static_sub

for p in mqtt-ram front/src/mosquitto front/client/mosquitto_pub front/client/mosquitto_sub; do
  cp "$S/$p" "$HERE/node/$A/$(basename $p)"; ${X}strip "$HERE/node/$A/$(basename $p)"
done
file "$HERE/node/$A"/*
echo "NODE PROGRAMS OK: node/$A (mosquitto, mqtt-ram, mosquitto_pub, mosquitto_sub)"
