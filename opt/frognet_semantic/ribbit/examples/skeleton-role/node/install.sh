#!/bin/sh
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
# node/install.sh -- the Role's own install step. fdf-app runs it once on each machine for each build of the Role,
# with ROLE, ROLE_HOME and FDF_BIN set, after the Role's handler has been placed. Install packages, run pip, write
# configuration: whatever the Role needs before it can run. Exit 0, or the Role is not installed on this machine.
# The skeleton needs nothing: it checks that this machine's python3 runs, and says so.
python3 -c 'import json, socket, threading' || { echo "skeleton: this machine has no working python3"; exit 1; }
echo "skeleton: $(head -1 "$ROLE_HOME/VERSION"): nothing to install on this machine"
