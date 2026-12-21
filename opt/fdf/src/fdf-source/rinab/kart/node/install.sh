#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
# node/install.sh -- [THE_KART_IS_A_ROLE_V1] the kart's own install step, run by fdf-app once on each machine for each
# build. From this build the kart memory and the kart service are run by the kart's Role service (fdf-app serve kart)
# on the machine the election names. The unit that ran them before on this machine (fdf-kart-ram.service) is stopped
# and disabled so the two do not both ask for port 8799.
[ -x "$FDF_BIN/fdf-ram" ] || { echo "kart: no $FDF_BIN/fdf-ram on this machine: the platform is not installed here"; exit 1; }
[ -x "$FDF_BIN/kart-host" ] && [ -f "$ROLE_HOME/kart_service.py" ] || { echo "kart: the kart's package was not unpacked on this machine"; exit 1; }
python3 -c 'import json, socket, threading, ctypes' || { echo "kart: this machine has no working python3"; exit 1; }
if command -v systemctl >/dev/null 2>&1 && systemctl list-unit-files fdf-kart-ram.service 2>/dev/null | grep -q fdf-kart-ram.service; then
  systemctl disable --now fdf-kart-ram.service 2>/dev/null && echo "kart: fdf-kart-ram.service, which ran the kart memory before this build, is stopped and disabled on this machine"
fi
echo "kart: $(head -1 "$ROLE_HOME/VERSION"): ready on this machine"
