#!/bin/bash
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
# core/flight_install.sh [remove] -- [EVERYTHING_IS_RECORDED_V1] puts every FrogNet program on this machine on the
# flight record, or (remove) takes them off it. The node installer runs it; on a region holder, which has no
# installer, it is run once by hand after the package is unpacked:   bash /opt/frognet_semantic/core/flight_install.sh
# It can be run any number of times. What it does, and nothing else:
#   /etc/frognet/flight                    the switch (off | events | io | calls), made as "events" if it is not there
#   /var/lib/frognet/flight                where the records are kept (any user's program may write its own file)
#   <site>/frognet_flight.pth              in each Python's site directory: Python programs (core/flight_site.py)
#   /etc/php/*/*/conf.d/99-frognet-flight.ini   auto_prepend_file: PHP pages (core/flight.php)
#   /etc/systemd/system/service.d/frognet-flight.conf and a line in /etc/environment: BASH_ENV, bash scripts
#                                          (core/flight.sh); every one of these returns at once for a program that is
#                                          not FrogNet's
# Native programs carry the record in themselves and need nothing here. Running programs are recorded from their
# next start: the installer restarts the services after this.
set -u
HERE=$(cd "$(dirname "$0")" && pwd); WHAT=${1:-install}; said() { echo "== flight: $*"; }
ENVLINE="BASH_ENV=$HERE/flight.sh"; DROP=/etc/systemd/system/service.d/frognet-flight.conf
pythons() { for p in /usr/bin/python3 /opt/frognet_semantic/venv/bin/python3; do [ -x "$p" ] && echo "$p"; done; }
site_of() { "$1" -c 'import site, sys; d = [p for p in site.getsitepackages() if "packages" in p]; print(d[0] if d else "")' 2>/dev/null; }
if [ "$WHAT" = remove ]; then
  for p in $(pythons); do d=$(site_of "$p"); [ -n "$d" ] && rm -f "$d/frognet_flight.pth"; done
  rm -f /etc/php/*/*/conf.d/99-frognet-flight.ini "$DROP"; rmdir /etc/systemd/system/service.d 2>/dev/null
  [ -f /etc/environment ] && sed -i '\|^BASH_ENV=.*/flight\.sh$|d' /etc/environment
  systemctl daemon-reload 2>/dev/null
  said "removed: no program started from now on is recorded (the records already written stay in /var/lib/frognet/flight)"; exit 0
fi
for f in flight.py flight_site.py flight.sh flight.php frognet_flight.pth; do [ -f "$HERE/$f" ] || { echo "flight_install: $HERE/$f is not there; nothing was changed" >&2; exit 1; }; done
mkdir -p /etc/frognet /var/lib/frognet/flight && chmod 1777 /var/lib/frognet/flight
[ -s /etc/frognet/flight ] || echo events > /etc/frognet/flight; chmod 644 /etc/frognet/flight
n=0; for p in $(pythons); do d=$(site_of "$p"); [ -n "$d" ] && mkdir -p "$d" && sed "s|/opt/frognet_semantic/core/flight_site.py|$HERE/flight_site.py|" "$HERE/frognet_flight.pth" > "$d/frognet_flight.pth" && n=$((n+1)) && said "Python programs run by $p ($d/frognet_flight.pth)"; done
[ $n -gt 0 ] || said "NO Python was found (/usr/bin/python3, /opt/frognet_semantic/venv/bin/python3): Python programs are NOT recorded"
n=0; for d in /etc/php/*/*/conf.d; do [ -d "$d" ] || continue
  other=$(grep -hsE '^\s*auto_prepend_file\s*=\s*\S' "$d"/*.ini "$(dirname "$d")/php.ini" 2>/dev/null | grep -v flight.php | head -1)
  if [ -n "$other" ]; then said "PHP in $d already has '$other': it is left alone and its pages are NOT recorded"; continue; fi
  printf '; [EVERYTHING_IS_RECORDED_V1] core/flight_install.sh\nauto_prepend_file = %s/flight.php\n' "$HERE" > "$d/99-frognet-flight.ini" && n=$((n+1)); done
if [ $n -gt 0 ]; then for u in apache2 $(systemctl list-units --plain --no-legend 'php*-fpm.service' 2>/dev/null | awk '{print $1}'); do systemctl is-active --quiet "$u" 2>/dev/null && systemctl reload "$u" 2>/dev/null; done; fi   # PHP reads its conf.d when its server (re)loads
[ $n -gt 0 ] && said "PHP pages ($n conf.d folder(s) under /etc/php)" || said "no PHP conf.d folder under /etc/php: PHP pages are not recorded (a region holder has none)"
mkdir -p "$(dirname "$DROP")" && printf '# [EVERYTHING_IS_RECORDED_V1] core/flight_install.sh: bash reads this file before every script a service runs;\n# it returns at once for a script that is not FrogNet'"'"'s\n[Service]\nEnvironment=%s\n' "$ENVLINE" > "$DROP"
touch /etc/environment; sed -i '\|^BASH_ENV=.*/flight\.sh$|d' /etc/environment; echo "$ENVLINE" >> /etc/environment
systemctl daemon-reload 2>/dev/null
said "bash scripts run by services ($DROP) and by logins and cron (/etc/environment)"
said "the switch is /etc/frognet/flight: $(head -1 /etc/frognet/flight) (off | events | io | calls; changed on a running node: echo io > /etc/frognet/flight)"
said "the records are in /var/lib/frognet/flight; read them with: python3 $HERE/flight_show.py --trouble /var/lib/frognet/flight /var/lib/frognet/recorder"
