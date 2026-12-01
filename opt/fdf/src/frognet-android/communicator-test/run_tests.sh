#!/usr/bin/env bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# run_tests.sh COMMS_DIR -- every test of the Android Communicator, against a built desktop Communicator
# (COMMS_DIR = ribbit/examples/communicator after ./build.sh: build/comms-ram, comms-media, comms-feed, comms-app,
# room_probe, test_feed_view, libcomms_tuples.so; python/ needs PyAV + numpy). Linux, JDK 17+, python3, ffmpeg, mvn.
#   1 vectors   the Java bearer / abort pad / reassembler == the Python ones (27,095 decisions)
#   2 core      the Java protocol core against comms-ram + comms-media + the C++ and Python Communicators
#   3 frame     the phone's frame (core/ChannelFrame.java) against the C++ library (ribbit/cpp), both directions
#   4 secure    the Java core in a sealed call: nine switches by its owner code, the memory moved, wrong secret, no frame
#   6 secret    the desktop's QR code of a secret, read by the phone's reader; the phone's reset
#   5 app       the app's CommunicatorActivity under Robolectric (the framework's own code): who is there, answer, eight
#               changes from the call's Channel panel, the other end hangs up, call again, two more changes, hang up
set -euo pipefail
cd "$(dirname "$0")/.."
C=$(cd "$1" && pwd); B=$C/build
T=${TOOLS:-$HOME/.cache/frognet-android-tools}
R=${ROBO:-$HOME/.cache/frognet-android-robolectric}
OUT=build/testout; mkdir -p $OUT build/jvm build/testmedia build/robo
# [COMMS_TEST_IN_THIS_TREE_V1] the Communicator's Java core is the app's (app/src/main/java/net/frognet/communicator/core),
# its tests are this directory's
CORE=app/src/main/java/net/frognet/communicator/core; TD=communicator-test

echo "== test media: VP8 1280x720 (fnav's settings) and 20 ms Opus at 660 Hz"
[ -f build/testmedia/phone720.ivf ] || ffmpeg -loglevel error -y -stream_loop 1 -i "$C/media/stock-720p.mp4" -t 12 -an -vf scale=1280:720,fps=24 \
    -c:v libvpx -b:v 1200k -maxrate 1200k -bufsize 600k -g 48 -deadline realtime -cpu-used 8 -lag-in-frames 0 build/testmedia/phone720.ivf
if [ ! -f build/testmedia/tone660.opus ]; then
    ffmpeg -loglevel error -y -f lavfi -i "sine=frequency=660:sample_rate=16000" -t 10 -ac 1 -ar 16000 -c:a libopus -b:a 24k -frame_duration 20 build/testmedia/tone660.ogg
    python3 -c "
import av, struct
c = av.open('build/testmedia/tone660.ogg')
with open('build/testmedia/tone660.opus', 'wb') as f:
    for p in c.demux(c.streams.audio[0]):
        b = bytes(p)
        if b: f.write(struct.pack('>I', len(b)) + b)"
fi

javac --release 8 -Xlint:-options -d build/jvm $(find $CORE -name '*.java') $TD/Probe.java $TD/Vectors.java $TD/FrameProbe.java
echo "== 1 vectors";  python3 $TD/gen_vectors.py "$C" build/jvm $OUT | tee $OUT/vectors.log | tail -1
echo "== 2 core";     python3 $TD/test_android_core.py "$B" "$C" build/jvm build/testmedia $OUT | tee $OUT/test_android_core.log | grep -E "FAIL|RESULT"

echo "== 3 frame";    CHANNEL_FRAME_LIB="$B" python3 $TD/test_android_frame.py "$C/third_party/ribbit/cpp" build/jvm | tee $OUT/test_android_frame.log | grep -E "FAIL|RESULT"
echo "== 4 secure";   python3 $TD/test_android_secure.py "$B" "$C" build/jvm build/testmedia | tee $OUT/test_android_secure.log | grep -E "FAIL|RESULT"

echo "== 5 app (Robolectric)"
# [SWITCHED_FROM_THE_CALL_V1] the app's own CommunicatorActivity on the Android framework's code, with no Android SDK:
# its Java compiled against Robolectric's android-all (robo/setup.sh fetches that once into $R), then the whole cycle
# against comms-ram, comms-media and the Python Communicator. tools/make_apk.sh (with the SDK) builds the APK.
bash $TD/robo/setup.sh "$R" 2>&1 | grep -v "JAVA_\|^WARNING" || true
rm -rf build/appcls build/robocls; mkdir -p build/appcls build/robocls
L=$(ls "$R"/lib/*.jar | tr '\n' ':')
javac -Xlint:-options -nowarn -cp "$R/android-all-13.jar:$R/lib/core-3.5.3.jar" -d build/appcls $(find app/src/main/java/net/frognet/communicator -name '*.java') 2>&1 | grep -v "^Note:" || true
javac -nowarn -cp "$L$R/android-all-13.jar:build/appcls" -d build/robocls $TD/robo/AppCycleTest.java 2>&1 | grep -v "^Note:" || true
python3 $TD/test_app_cycle.py "$B" "$C" "${L}build/appcls:build/robocls:$R/android-all-13.jar" "$R/deps" > $OUT/test_app_cycle.log 2>&1 || true
grep -E "^FAIL|^RESULT" $OUT/test_app_cycle.log

echo "== 6 secret by QR code"
# [A_SECRET_IS_SHOWN_TO_BE_SCANNED_V1][FROG_QR_V1] the desktop window shows its FrogNet QR code of a secret (the network's
# default, and a Role's own at a step) and the dialog is pictured (comms-app --security "qr FILE"); the phone's reader
# (QrRead, the scanner's) reads each as the screen shows it and out of a camera frame, and the phone must then say the
# hash the desktop says (comms-channel secret). Then the phone's reset.
SQ=$(mktemp -d); mkdir -p $SQ/a $SQ/b build/sqcls
head -c 32 /dev/urandom > $SQ/a/default
(printf 'FROGNET ROLE SECRET AT STEP 7\n'; head -c 48 /dev/urandom) > $SQ/b/mediahost
HA=$("$B/comms-channel" --secrets $SQ/a secret mediahost | grep -o 'hash [0-9a-f]*' | cut -d' ' -f2); HB=$("$B/comms-channel" --secrets $SQ/b secret mediahost | grep -o 'hash [0-9a-f]*' | cut -d' ' -f2)
"$B/comms-ram" --listen 127.0.0.1:24600 > /dev/null 2>&1 & QR_RAM=$!; sleep 1
for k in a b; do
  FROGNET_CHANNEL_SECRETS=$SQ/$k QT_QPA_PLATFORM=offscreen timeout 60 "$B/comms-app" --ram 127.0.0.1:24600 --media 127.0.0.1:24620 --name Desk --no-audio --synthetic 320x240 \
      --channel mediahost --tab security --security "qr $SQ/dialog-$k.png" --screenshot $SQ/tab.png --after 25 > $OUT/test_secret_qr_window_$k.log 2>&1 || true
done
kill $QR_RAM 2>/dev/null || true
javac -nowarn -cp "$R/lib/core-3.5.3.jar" -d build/sqcls app/src/main/java/net/frognet/communicator/core/*.java app/src/main/java/net/frognet/communicator/QrRead.java $TD/SecretQrTest.java 2>&1 | grep -v "^Note:" || true
java -cp "build/sqcls:$R/lib/core-3.5.3.jar" net.frognet.communicator.SecretQrTest $SQ/dialog-a.png "$HA" $SQ/dialog-b.png "$HB" > $OUT/test_secret_qr.log 2>&1 || true
grep -E "^FAIL|^RESULT" $OUT/test_secret_qr.log
rm -rf $SQ

echo "== 7 the link slider lowered and raised"
# [THE_PICTURE_COMES_BACK_V1] the phone's sender against the real servers, fed as CameraGl feeds it: the link at 100 kb/s
# (the picture walks down to the gray sizes), then unlimited. The picture must be out of the gray sizes at once; and
# again after the slider has been lowered and raised three times first (holds from earlier failures must not keep it).
"$B/comms-ram" --listen 127.0.0.1:24700 > /dev/null 2>&1 & SL_RAM=$!; sleep 1
"$B/comms-media" --listen 127.0.0.1:24720 --ram 127.0.0.1:24700 > /dev/null 2>&1 & SL_MEDIA=$!; sleep 1
for n in 1 4; do
  PROBE_CYCLES=$n java -cp build/jvm Probe slider 24700 24720 Phone 100000 15 0 30 $OUT/slider.dump > $OUT/test_slider_$n.log 2>&1 || true
  if grep -q "^RESULT the picture left the gray sizes [0-3] s after" $OUT/test_slider_$n.log; then echo "PASS lowered and raised $n time(s): $(grep '^RESULT' $OUT/test_slider_$n.log | cut -c8-)"
  else echo "FAIL lowered and raised $n time(s): $(grep '^RESULT' $OUT/test_slider_$n.log | cut -c8-)"; fi
done
kill $SL_RAM $SL_MEDIA 2>/dev/null || true

echo "== 8 a slow path walks the ladder down and the call stays up"
# [A_SLOW_PATH_SHEDS_IT_DOES_NOT_END_THE_CALL_V1] the phone's sender as on a real call (1280x720 from the first frame,
# the link slider untouched, audio every 20 ms) with a slow path between it and the real media server
# (slow_path_relay.py): 40 kB/s; then 110 kB/s that carries nothing at all for 700 ms in every 3 s (John's network,
# 29 Nov 2026: about 110 kB/s, and the phone's socket took nothing for 515 ms). The call must still be up after 30 s,
# the size sent must have come down from 1280x720, no audio may have been shed, and the media server must have read
# the phone's video without one unit it could not parse. Then the desktop's sender (comms-feed) over the worse of
# the two: still running after 25 s, every audio packet at the server.
"$B/comms-ram" --listen 127.0.0.1:24750 > /dev/null 2>&1 & SP_RAM=$!; sleep 1
"$B/comms-media" --listen 127.0.0.1:24770 --ram 127.0.0.1:24750 > $OUT/slow_media.log 2>&1 & SP_MEDIA=$!; sleep 1
for path in "40000" "110000 700 3000"; do
  python3 $TD/slow_path_relay.py 24771 24770 $path > /dev/null 2>&1 & SP_RELAY=$!; sleep 0.5
  L=$OUT/test_slow_path_$(echo $path | tr ' ' '_').log
  timeout 80 java -cp build/jvm Probe slowpath 24750 24771 Phone 30 $OUT/slow.dump > $L 2>&1 || true
  kill $SP_RELAY 2>/dev/null || true; sleep 0.5
  if grep -q "^RESULT UP" $L && ! grep -q "^RESULT SIZE 1280x720, held for the last 30" $L && grep -q "^RESULT AUDIO sent=[0-9]* shed=0$" $L && grep -Eq "^T .* (854x480|640x360|480x360|320x240|160x120|audio only)" $L
  then echo "PASS the phone over a path of ($path): $(grep '^RESULT' $L | cut -c8- | tr '\n' ';')"
  else echo "FAIL the phone over a path of ($path): $(grep '^RESULT' $L | cut -c8- | tr '\n' ';')"; fi
done
if grep "ENDED Phone video" $OUT/slow_media.log | grep -vq " bad=0 "; then echo "FAIL the media server could not parse something the phone sent after an aborted unit"
else echo "PASS the media server parsed everything the phone sent, the aborted units included ($(grep -c 'ENDED Phone video' $OUT/slow_media.log) connections)"; fi
python3 $TD/slow_path_relay.py 24771 24770 40000 700 3000 > /dev/null 2>&1 & SP_RELAY=$!; sleep 0.5
timeout 25 "$B/comms-feed" --ram 127.0.0.1:24750 --media 127.0.0.1:24771 --name "Chapel camera" --video "$C/media/stock-720p.mp4" --tone 440 > $OUT/test_slow_path_desktop.log 2>&1; FEED_RC=$?
sleep 1
AUD=$(grep 'Chapel camera audio' $OUT/slow_media.log | tail -1 | grep -o 'reading it): audio=[0-9]*' | cut -d= -f2)
if [ "$FEED_RC" = 124 ] && [ "${AUD:-0}" -ge 1100 ]; then echo "PASS the desktop's sender over a path of (40000 700 3000): still sending after 25 s; $AUD audio packets at the server; $(grep '^\[feed\] L' $OUT/test_slow_path_desktop.log | tail -1)"
else echo "FAIL the desktop's sender over a path of (40000 700 3000): ended with $FEED_RC; ${AUD:-0} audio packets at the server; $(tail -1 $OUT/test_slow_path_desktop.log)"; fi
kill $SP_RELAY $SP_RAM $SP_MEDIA 2>/dev/null || true
