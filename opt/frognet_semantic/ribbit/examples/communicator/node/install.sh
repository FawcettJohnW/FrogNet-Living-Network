#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
# node/install.sh -- [THE_COMMUNICATOR_IS_A_ROLE_V1] the Communicator's own install step, run by fdf-app once on each
# machine for each build. From this build the Communicator's servers are run by its Role's service (fdf-app serve
# communicator), on the machine the election names: the SystemRam's. The service that ran them before
# (fdf-comms.service) is stopped and disabled on this machine, so the two do not both ask for ports 8800 and 8994.
for p in comms-ram comms-media communicator-host; do
  [ -x "$FDF_BIN/$p" ] || { echo "communicator: no $FDF_BIN/$p on this machine: the Role's package was not unpacked here"; exit 1; }
done
if command -v systemctl >/dev/null 2>&1 && systemctl list-unit-files fdf-comms.service 2>/dev/null | grep -q fdf-comms.service; then
  systemctl disable --now fdf-comms.service 2>/dev/null && echo "communicator: fdf-comms.service, which ran the servers before this build, is stopped and disabled on this machine"
fi
echo "communicator: $(head -1 "$ROLE_HOME/VERSION"): ready on this machine"
