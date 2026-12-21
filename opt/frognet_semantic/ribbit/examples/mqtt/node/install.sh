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
# install.sh -- the MQTT Role's install step, run once on each node for each build by fdf-app install mqtt.
# It checks the package's programs are here and writes the broker's configuration if the node has none. A
# configuration already there is yours and is left as it is.
for p in "$FDF_BIN/mqtt-ram" "$FDF_BIN/mqtt-host" "${MQTT_HOME:-/opt/fdf/mqtt}/mosquitto"; do
  [ -x "$p" ] || { echo "mqtt: no $p on this machine: the Role's package was not unpacked here"; exit 1; }
done
CONF=${MQTT_CONF:-/etc/frognet/mqtt/mosquitto.conf}
if [ -f "$CONF" ]; then
  echo "mqtt: $CONF is already here and is left as it is"
else
  mkdir -p "$(dirname "$CONF")" && cp "$ROLE_HOME/node/mosquitto.conf" "$CONF" || { echo "mqtt: could not write $CONF"; exit 1; }
  echo "mqtt: wrote $CONF (port 1883, any client; change it as you would any mosquitto.conf)"
fi
echo "mqtt: $(head -1 "$ROLE_HOME/ROLE-VERSION"): ready on this machine"
