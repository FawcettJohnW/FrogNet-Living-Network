#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# install.sh -- [INSTALL_CUSTOMIZE_RUN_V1] WorldShepherd's own install step, run by `fdf-app install worldshepherd` once
# on each node for each build (role.json "install"). A node has no Internet ([A_NODE_HAS_NO_INTERNET_V1]): what SARA's
# code imports is in the tarball (pydeps/), so this step installs nothing. It proves that this node's python3 loads
# what the tarball carries and that the RAM host for this machine type runs. Either failing, the Role is not installed.
set -eu
H=${ROLE_HOME:?run by fdf-app install}; B=${FDF_BIN:-/opt/fdf/bin}
"$B/worldshepherd-ram" --version 2>&1 | cut -c1-110
PYTHONPATH=$H/pydeps:$H/harness:$H:$H/lib:$H/Sara_pro WORLDSHEPHERD_LIB=$H/lib python3 -c "
import sys, fastapi, pydantic, pytest, worldshepherd_sara.connector_ticket_shared, ribbit
print('python %d.%d; fastapi %s, pydantic %s, pytest %s from the tarball; SARA and the session library load' % (sys.version_info[0], sys.version_info[1], fastapi.__version__, pydantic.VERSION, pytest.__version__))"
