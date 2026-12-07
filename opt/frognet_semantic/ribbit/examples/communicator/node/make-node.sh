#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
# node/make-node.sh -- the Communicator's node programs for each machine type, where `fdf-app pack` takes them from:
# node/aarch64 and node/x86_64, copied from their static builds (rinab/tools/build_comms_static.sh arm64|x86_64 <this directory>: rinab/build/comms-arm64, comms-x86_64).
set -eu
D=$(cd "$(dirname "$0")" && pwd); R=$(cd "$D/../../../../../fdf/src/fdf-source/rinab" && pwd)
for pair in aarch64:arm64 x86_64:x86_64; do a=${pair%:*}; b=${pair#*:}
  mkdir -p "$D/$a"
  for p in comms-ram comms-media comms-channel; do
    [ -x "$R/build/comms-$b/$p" ] || { echo "make-node.sh: no $R/build/comms-$b/$p: build it first (rinab/tools)"; exit 1; }
    cp "$R/build/comms-$b/$p" "$D/$a/$p"
  done
done
echo "NODE PROGRAMS OK: node/aarch64 and node/x86_64 (comms-ram, comms-media, comms-channel)"
