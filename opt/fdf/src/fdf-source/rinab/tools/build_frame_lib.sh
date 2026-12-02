#!/bin/bash
# build_frame_lib.sh arm64|x86_64 -- [THE_DAEMON_CALLS_THE_FRAME_LIBRARY_V1] the nodes' build of the protocol layer's frame
# library (opt/frognet_semantic/ribbit/cpp: channel_frame.cpp, channel_frame_c.cpp), which the semantic daemon and proxy
# load through ribbit/cpp/python/channel_codec.py (core/channel_frame_lib.py). 1 Dec 2026: the daemon was moved onto the
# library and no node build of it existed; a node bundle made without it would end every node's daemon at its import.
# libcrypto is linked in (static), so the library needs nothing a node may not have. arm64: OpenSSL from
# rinab/build/arm-deps (tools/build_arm64.sh makes it); x86_64: the build machine's static libcrypto.
# Output: rinab/build/frame-<arch>/libchannel_frame.so, which make_deliverables.sh puts in
# /opt/frognet_semantic/ribbit/cpp/bin (where channel_codec.py looks, beside ribbit/cpp/python).
set -eu; H=$(cd "$(dirname "$0")/.." && pwd); A=${1:?arm64|x86_64}; PL=$H/../../../../frognet_semantic/ribbit/cpp; O=$H/build/frame-$A; mkdir -p "$O"
if [ "$A" = arm64 ]; then GXX=aarch64-linux-gnu-g++; XI="-I$H/build/arm-deps/openssl/include"; XL="$H/build/arm-deps/openssl/libcrypto.a"
else GXX=g++; XI=""; XL="-l:libcrypto.a"; fi
# [A_NODES_GLIBC_IS_OLDER_THAN_THE_BUILD_MACHINES_V1] (1 Dec 2026) built on glibc 2.39, the library asked for
# __isoc23_strtol, __isoc23_strtoul and __isoc23_strtoull (GLIBC_2.38); a Pi on Debian 12 has glibc 2.36 and would not
# load it. Those three are given here, inside the library, as the same functions every glibc has.
V=$([ "$A" = arm64 ] && echo GLIBC_2.17 || echo GLIBC_2.2.5); CC=${GXX%g++}gcc
cat > "$O/old_glibc.c" <<SHIM
extern long old_strtol(const char*, char**, int); extern unsigned long old_strtoul(const char*, char**, int);
extern unsigned long long old_strtoull(const char*, char**, int);
__asm__(".symver old_strtol,strtol@$V"); __asm__(".symver old_strtoul,strtoul@$V"); __asm__(".symver old_strtoull,strtoull@$V");
__attribute__((visibility("hidden"))) long __isoc23_strtol(const char* s, char** e, int b) { return old_strtol(s, e, b); }
__attribute__((visibility("hidden"))) unsigned long __isoc23_strtoul(const char* s, char** e, int b) { return old_strtoul(s, e, b); }
__attribute__((visibility("hidden"))) unsigned long long __isoc23_strtoull(const char* s, char** e, int b) { return old_strtoull(s, e, b); }
SHIM
$CC -O2 -fPIC -c "$O/old_glibc.c" -o "$O/old_glibc.o"
# [EVERYTHING_IS_RECORDED_V1] the library carries the flight record too: it has sockets and threads of its own inside the daemon and the proxy
. "$PL/tools/flight_flags.sh"; FL=$(flight_obj "$GXX -O2 -pthread -D_GNU_SOURCE -fPIC -fvisibility=hidden -DFLIGHT_IN_A_LIBRARY=\"frame\" $XI" "$O/flightobj")
$GXX -std=c++17 -O2 -fPIC -fvisibility=hidden $FLIGHT_CXX -I"$PL/include" $XI -shared -static-libstdc++ -static-libgcc "$PL/src/channel_frame.cpp" "$PL/src/channel_frame_c.cpp" "$O/old_glibc.o" "$FL" $FLIGHT_LD $XL -o "$O/libchannel_frame.so"
strings "$O/libchannel_frame.so" | grep -m1 "channel-frame-cpp-" || { echo "build_frame_lib: $O/libchannel_frame.so does not say its build" >&2; exit 1; }
NEWEST=$(${GXX%g++}objdump -T "$O/libchannel_frame.so" | grep -o "GLIBC_[0-9.]*" | sort -V | tail -1)
case "$NEWEST" in GLIBC_2.3[7-9]|GLIBC_2.[4-9][0-9]) echo "build_frame_lib: $O/libchannel_frame.so needs $NEWEST; a node on Debian 12 has 2.36" >&2; exit 1;; esac
echo "BUILD OK (needs no glibc newer than $NEWEST): $O/libchannel_frame.so ($A)"
