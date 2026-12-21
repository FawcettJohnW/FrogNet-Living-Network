#!/bin/bash
# build_comms_static.sh arm64|x86_64 COMMS_SRC -- [COMMS_ON_A_NODE_V1] static comms-ram and comms-media for the node tarballs
# (no Qt, no window: the servers only). Deps (static, per arch): DEPS = opus, libvpx, portaudio (no host APIs), FFmpeg
# (vpx+opus, no programs). arm64: lz4 and openssl from ARM (rinab/build/arm-deps); x86_64: the build machine's static
# liblz4/libcrypto. DEPS: tools/build_comms_deps.sh. Output: rinab/build/comms-<arch>/{comms-ram,comms-media}, which
# make_deliverables.sh puts in /opt/fdf/comms (fdf-comms.sh's COMMS_BIN default)
set -eu; H=$(cd "$(dirname "$0")/.." && pwd); A=${1:?arm64|x86_64}; cd "${2:?the Communicator source: ribbit/examples/communicator}"; R=third_party/ribbit; O=$H/build/comms-$A
if [ "$A" = arm64 ]; then
  DEPS=${DEPS:-$H/build/comms-deps/arm64}; ARM=${ARM:-$H/build/arm-deps}; GXX=aarch64-linux-gnu-g++
  XI="-I$ARM/lz4/lib -I$ARM/openssl/include"; XL="$ARM/lz4/lib/liblz4.a $ARM/openssl/libcrypto.a"
else
  DEPS=${DEPS:-$H/build/comms-deps/x86_64}; GXX=g++; XI=""; XL="-llz4 -lcrypto"
fi
CXX="$GXX -O2 -g1 -pthread -std=c++17 -D__STDC_CONSTANT_MACROS -I$R/cpp/include -I$R/defaults/api -Isrc -I$DEPS/include $XI"
mkdir -p $O/obj
# [EVERYTHING_IS_RECORDED_V1] every compile and every link carries the flight record (the tree's ribbit/cpp/tools/flight_flags.sh and src/flight.cpp; the Communicator's vendored platform has neither)
. $H/../../../../frognet_semantic/ribbit/cpp/tools/flight_flags.sh; CXX="$CXX $FLIGHT_CXX"; FLW="$(flight_obj "$CXX" $O/obj/flightobj) $FLIGHT_LD"
SRC="$R/cpp/src/frogram.cpp $R/cpp/src/ram_client.cpp $R/cpp/src/ram_host.cpp $R/defaults/api/tuples.cpp src/ram/comms_ram.cpp
     src/fnav/net.cpp src/fnav/frame.cpp src/fnav/plane.cpp src/fnav/segment.cpp src/fnav/bearer.cpp src/media/transcode.cpp
     src/media/server.cpp src/media/speed.cpp src/media/main.cpp src/comms/call.cpp src/comms/audio.cpp src/comms/room.cpp src/comms/devices.cpp
     src/comms/channel.cpp $R/cpp/src/channel_frame.cpp $R/cpp/src/sealed_stream.cpp tools/comms_channel.cpp"   # [THE_CALL_IS_UNDER_THE_FRAME_V1] 2026-11-27: the frame, the Role's setting, and comms-channel
pids=""; for s in $SRC; do o=$O/obj/$(echo $s | tr / _).o; $CXX -c $s -o $o & pids="$pids $!"; done; for p in $pids; do wait $p; done
ob() { for s; do printf '%s ' $O/obj/$(echo $s | tr / _).o; done; }
L="-L$DEPS/lib -lavdevice -lavfilter -lavformat -lavcodec -lswscale -lswresample -lavutil -lvpx -lopus -lportaudio $XL -lm -ldl -static"
# [A_PROCESS_NAMES_THE_ROLE_OF_ITS_RAM_CONNECTIONS_V1] 1 Dec 2026: comms-ram's connections are under the Role's frame: it
# links the sealed stream, the frame and where the secrets are (src/comms/channel.cpp names the folder only: secrets_dir.cpp)
$GXX -pthread $FLW -o $O/comms-ram $(ob src/ram/comms_ram.cpp $R/cpp/src/ram_host.cpp $R/cpp/src/frogram.cpp $R/cpp/src/sealed_stream.cpp $R/cpp/src/channel_frame.cpp src/comms/channel.cpp $R/cpp/src/ram_client.cpp $R/defaults/api/tuples.cpp) $XL -ldl -static
$GXX -pthread $FLW -o $O/comms-media $(ob $R/cpp/src/sealed_stream.cpp src/media/main.cpp src/media/server.cpp src/media/speed.cpp src/media/transcode.cpp src/fnav/net.cpp src/fnav/frame.cpp src/fnav/plane.cpp src/fnav/segment.cpp src/fnav/bearer.cpp src/comms/call.cpp src/comms/audio.cpp src/comms/room.cpp src/comms/devices.cpp src/comms/channel.cpp $R/cpp/src/channel_frame.cpp $R/cpp/src/frogram.cpp $R/cpp/src/ram_client.cpp $R/defaults/api/tuples.cpp) $L
$GXX -pthread $FLW -o $O/comms-channel $(ob $R/cpp/src/sealed_stream.cpp tools/comms_channel.cpp src/media/transcode.cpp src/fnav/net.cpp src/fnav/frame.cpp src/fnav/plane.cpp src/fnav/segment.cpp src/fnav/bearer.cpp src/comms/call.cpp src/comms/audio.cpp src/comms/room.cpp src/comms/devices.cpp src/comms/channel.cpp $R/cpp/src/channel_frame.cpp $R/cpp/src/frogram.cpp $R/cpp/src/ram_client.cpp $R/defaults/api/tuples.cpp) $L
# [A_SERVER_SAYS_WHY_IT_ENDED_V1] kept unstripped beside the build: `addr2line -Cfpe $O/unstripped/comms-media <addresses>` names where a FATAL line was
mkdir -p $O/unstripped && cp $O/comms-ram $O/comms-media $O/comms-channel $O/unstripped/
if [ "$A" = arm64 ]; then aarch64-linux-gnu-strip $O/comms-ram $O/comms-media $O/comms-channel; else strip $O/comms-ram $O/comms-media $O/comms-channel; fi
file $O/comms-ram $O/comms-media $O/comms-channel
