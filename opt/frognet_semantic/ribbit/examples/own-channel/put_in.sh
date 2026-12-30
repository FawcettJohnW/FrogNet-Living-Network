#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# put_in.sh [x86_64|arm64] -- puts own_channel.cpp and own_channel.py into this source tree and builds the frame library
# with them. Every machine that carries the Role needs the result: build the node packages from this tree afterwards
# (rinab/tools/make_deliverables.sh). Run it again after a change; it puts nothing in twice.
set -eu; H=$(cd "$(dirname "$0")" && pwd); S=$(cd "$H/../../.." && pwd); T=$S/../fdf/src/fdf-source/rinab/tools; A=${1:-$(uname -m)}; [ "$A" = aarch64 ] && A=arm64
cp "$H/own_channel.cpp" "$S/ribbit/cpp/src/own_channel.cpp"; cp "$H/own_channel.py" "$S/core/own_channel.py"
grep -q own_channel "$T/build_frame_lib.sh" || sed -i 's#"$PL/src/channel_frame_c.cpp"#"$PL/src/channel_frame_c.cpp" "$PL/src/own_channel.cpp"#' "$T/build_frame_lib.sh"
grep -q own_channel "$S/core/homa_transport.py" || printf 'from core import own_channel as _own  # noqa: E402\n_own.register()\n' >> "$S/core/homa_transport.py"
grep -q '"padded"' "$S/core/channel_admin.py" || sed -i 's/^PROTOCOLS = ("tcp", "chorus", "openqasm")/PROTOCOLS = ("tcp", "chorus", "openqasm", "padded")\nfrom core import homa_transport as _own_names  # noqa: E402,F401  (own_channel registers there)/' "$S/core/channel_admin.py"
bash "$T/build_frame_lib.sh" "$A"
mkdir -p "$S/ribbit/cpp/bin"; [ "$A" = arm64 ] && [ "$(uname -m)" != aarch64 ] || cp "$T/../build/frame-$A/libchannel_frame.so" "$S/ribbit/cpp/bin/"
echo "own_channel is in: protocol padded, cipher two-ciphers ($A)"
