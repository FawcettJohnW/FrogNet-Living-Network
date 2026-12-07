#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
# node/make-node.sh -- the kart's memory library for each machine type, where `fdf-app pack` takes it from:
# node/aarch64/libkartram.so and node/x86_64/libkartram.so (built by ../build_kartram.sh and ../build_kartram.sh --arm64).
set -eu
D=$(cd "$(dirname "$0")" && pwd); K=$(cd "$D/.." && pwd)
for pair in aarch64:arm64/libkartram.so x86_64:libkartram.so; do a=${pair%%:*}; f=${pair#*:}
  [ -f "$K/$f" ] || { echo "make-node.sh: no $K/$f: build it first (build_kartram.sh)"; exit 1; }
  mkdir -p "$D/$a"; cp "$K/$f" "$D/$a/libkartram.so"
done
echo "NODE LIBRARIES OK: node/aarch64 and node/x86_64 (libkartram.so)"
