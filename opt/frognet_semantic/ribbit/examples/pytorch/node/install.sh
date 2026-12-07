#!/bin/bash
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#                                                              #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#                                                              #
#  This program is free software; you can redistribute it      #
#  and/or modify it under the terms of the GNU General Public  #
#  License as published by the Free Software Foundation;       #
#  version 2 of the License, and no other version.             #
#                                                              #
#  This program is distributed in the hope that it will be     #
#  useful, but WITHOUT ANY WARRANTY; without even the implied  #
#  warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR     #
#  PURPOSE.  See the GNU General Public License for details.   #
#                                                              #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
# install.sh -- the FrogTorch Role's install step, run once on each node for each build by fdf-app install frogtorch.
# The Role's service now runs FrogTorch's RAM, on the SystemRam's machine only. The service that ran one on every
# machine before (frogtorch-ram.service) is stopped and disabled here, so the two do not both announce a RAM.
S=${FROGNET_SEMANTIC:-/opt/frognet_semantic}
[ -x "$FDF_BIN/frogtorch-host" ] || { echo "frogtorch: no $FDF_BIN/frogtorch-host on this machine: the Role's package was not unpacked here"; exit 1; }
[ -f "$S/agent_workload/tuplespace/frogtorch_ram.py" ] || { echo "frogtorch: no $S/agent_workload/tuplespace/frogtorch_ram.py on this machine: the Role's package was not unpacked here"; exit 1; }
if command -v systemctl >/dev/null 2>&1 && systemctl list-unit-files frogtorch-ram.service 2>/dev/null | grep -q frogtorch-ram.service; then
  systemctl disable --now frogtorch-ram.service 2>/dev/null && echo "frogtorch: frogtorch-ram.service, which ran a RAM on every machine before this build, is stopped and disabled on this machine"
fi
echo "frogtorch: $(head -1 "$ROLE_HOME/VERSION"): ready on this machine"
