#!/bin/bash
# build_static_clients.sh -- [STATIC_CLIENTS_V1] the x86-64 member programs as fully static binaries in build/static
# (the node and droplet bundles' /opt/fdf/bin), the same list and flags as build_arm64.sh's. Until 2026-10-10 these
# were compiled by hand; make_deliverables.sh and the netns tests read build/static. Run after tools/build.sh.
# [FDF_RAM_ON_PLATFORM_V1] built on the platform's client (opt/frognet_semantic/ribbit/cpp), the same one fdf-ram speaks.
set -eu; cd "$(dirname "$0")/.."; PL=../../../../frognet_semantic/ribbit/cpp; L=/usr/lib/x86_64-linux-gnu; mkdir -p build/static
CXX="g++ -O2 -pthread -D_GNU_SOURCE"
# [EVERYTHING_IS_RECORDED_V1] every compile and every link carries the flight record (ribbit/cpp/tools/flight_flags.sh)
. $PL/tools/flight_flags.sh; CXX="$CXX $FLIGHT_CXX"; FL=$(flight_obj "$CXX" build/static/flightobj)
$CXX -std=c++20 -I$PL/include -c $PL/src/frogram.cpp -o build/static/frogram.o
# [EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] the client library carries the platform's Role channel: every program
# linked with frogram.o (the host and every client) is under its Role's frame when it is started with the Role named.
for s in role_channel sealed_stream channel_frame; do $CXX -std=c++20 -I$PL/include -c $PL/src/$s.cpp -o build/static/rc_$s.o; done
mv build/static/frogram.o build/static/rc_frogram.o; $CXX -r -nostdlib -o build/static/frogram.o build/static/rc_frogram.o build/static/rc_role_channel.o build/static/rc_sealed_stream.o build/static/rc_channel_frame.o; rm -f build/static/rc_*.o
$CXX -std=c++20 -I$PL/include -c $PL/src/lf_ebr.cpp -o build/static/lf_ebr.o
for t in fdf_client:fdf-client fdf_participants:fdf-participants ram_tool:ram fdf_events:fdf-events fdf_attention:fdf-attention fdf_where:fdf-where; do
  $CXX -std=c++20 -I$PL/include -Isrc src/${t%%:*}.cpp build/static/frogram.o build/static/lf_ebr.o $FL $FLIGHT_LD $L/liblz4.a $L/libcrypto.a -lresolv -static -o build/static/${t##*:} 2>&1 \
    | grep -v "statically linked applications requires at runtime\|in function" || true
done
rm -rf build/static/frogram.o build/static/lf_ebr.o build/static/flightobj
for b in fdf-client fdf-participants ram fdf-events fdf-attention fdf-where; do
  file build/static/$b | grep -q "statically linked" || { echo "build_static_clients: build/static/$b is not static" >&2; exit 1; }; done
echo "BUILD OK: build/static/{fdf-client,fdf-participants,ram,fdf-events,fdf-attention,fdf-where} (static x86-64)"
