#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# pack-more.sh STAGE ARCH -- what only WorldShepherd can gather for its tarball (role.json "pack"."more", run by
# `fdf-app pack`): Brandon Ray Davis's Sara_pro (John, 2026-11-25: "You can put his code in my tarball. It's not going
# anywhere except onto my machines": in the tarball only, never in this tree), and what its code imports.
# SARA=DIR names the Sara_pro checkout.
set -eu
S=${1:?pack-more.sh STAGE ARCH}; A=${2:?}; H=$(cd "$(dirname "$0")/.." && pwd); TREE=$(cd "$H/../../../../.." && pwd)
E=$S/opt/frognet_semantic/ribbit/examples/worldshepherd
: "${SARA:?pack: SARA=DIR, a checkout of Sara_pro at worldshepherd/connectors-distributed-claim-contract-v1-20260913}"
[ -f "$SARA/worldshepherd_sara/connector_ticket_shared.py" ] || { echo "pack-more.sh: $SARA is not that checkout" >&2; exit 1; }
mkdir -p "$E/Sara_pro/data" "$E/pydeps"
git -C "$SARA" ls-files data | (cd "$SARA" && xargs -d "\n" cp --parents -t "$E/Sara_pro/")   # the data files his tests read, as committed
cp -r "$SARA/worldshepherd_sara" "$SARA/tests" "$E/Sara_pro/"; find "$E/Sara_pro" -name __pycache__ -prune -exec rm -rf {} +
# [A_NODE_HAS_NO_INTERNET_V1] (Seattle7, 2026-11-25: `apt-get install python3-fastapi` could not resolve deb.debian.org.)
# What SARA's package and its tests import: pure Python, the same for every machine type, at the versions Debian 12
# has (its Python is 3.11). Nothing is fetched on a node.
PYDEPS="fastapi==0.92.0 starlette==0.25.0 pydantic==1.10.21 anyio==3.6.2 sniffio==1.3.1 idna==3.10 typing_extensions==4.12.2 pytest==7.4.4 pluggy==1.5.0 iniconfig==2.0.0 packaging==24.2"
WH="$H/build/pydeps-wheels"; mkdir -p "$WH"
if [ "$(cat "$WH/.pins" 2>/dev/null)" != "$PYDEPS" ]; then
    rm -f "$WH"/*.whl
    python3 -m pip download -q --no-deps --dest "$WH" --only-binary=:all: --platform any --implementation py --abi none --python-version 3.11 $PYDEPS
    echo "$PYDEPS" > "$WH/.pins"
fi
for w in "$WH"/*.whl; do case "$w" in *-py3-none-any.whl|*-py2.py3-none-any.whl) python3 -m zipfile -e "$w" "$E/pydeps/" ;; *) echo "pack-more.sh: $w is not pure Python" >&2; exit 1 ;; esac; done
echo "$PYDEPS" | tr ' ' '\n' > "$E/pydeps/VERSIONS.txt"
echo "Sara_pro $(git -C "$SARA" rev-parse HEAD 2>/dev/null || echo unknown), branch worldshepherd/connectors-distributed-claim-contract-v1-20260913 (Brandon Ray Davis, WorldShepherd R&D)" > "$E/Sara_pro/SOURCE.txt"
echo "worldshepherd-node $(cut -d' ' -f2 "$H/VERSION") $A; FrogNet $(git -C "$TREE" rev-parse --short HEAD)$([ -z "$(git -C "$TREE" status --porcelain --untracked-files=no)" ] || echo +uncommitted); built $(date -u +%Y-%m-%dT%H:%MZ)" > "$E/node/BUILD"
