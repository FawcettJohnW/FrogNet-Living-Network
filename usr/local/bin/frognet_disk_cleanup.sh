#!/bin/bash
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
# frognet_disk_cleanup.sh - free disk space on a FrogNet node.
#
#   sudo bash frognet_disk_cleanup.sh              show what would go and how big it is, ask once, remove it
#   sudo bash frognet_disk_cleanup.sh --dry-run    show it, remove nothing
#   sudo bash frognet_disk_cleanup.sh --yes        do not ask
#   --keep-hours N   keep ended programs' flight records written in the last N hours (default 24; 0 keeps none)
#
# What goes:
#   flight records of programs that have ended   /var/lib/frognet/flight   (a running program's record is never touched)
#   all but the newest of the backups the node installer makes   /opt/fdf-backup-*
#   the system journal beyond 100 MB, rotated logs, downloaded packages, crash dumps over a week old
#   the text logs over 50 MB in /var/log that repeat the journal, and MariaDB's slow-query log: emptied
# What never goes: databases, configuration, keys, Roles, home directories. What is large among them is listed at the end.
# It writes no file of its own, so it runs on a disk with nothing left.
set -u
BUILD=frognet-disk-cleanup-2026-12-31-r1
R="${CLEANUP_ROOT:-}"                      # a test's root; empty on a node
DRY=0; YES=0; HOURS=24
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --yes|-y)  YES=1 ;;
    --keep-hours) shift; HOURS="${1:-}"; [[ "$HOURS" =~ ^[0-9]+$ ]] || { echo "--keep-hours takes a number of hours"; exit 2; } ;;
    -h|--help) sed -n '8,22p' "$0"; exit 0 ;;
    *) echo "unknown option: $1 (see --help)"; exit 2 ;;
  esac; shift
done
[ "$(id -u)" = 0 ] || { echo "run it as root: sudo bash $0"; exit 1; }
size() { numfmt --to=iec "${1:-0}"; }
line() { printf '  %8s  %s\n' "$(size "$1")" "$2"; }
TOTAL=0
plan() { [ "$2" -gt 0 ] || return 0; TOTAL=$((TOTAL + $2)); line "$2" "$1"; }

# each list prints NUL-ended "<bytes> <path>"
flight() {     # <node>.<program>.<pid>.log and .log.1: only of a pid that is not running
  [ -d "$R/var/lib/frognet/flight" ] || return 0
  find "$R/var/lib/frognet/flight" -maxdepth 1 -type f \( -name '*.log' -o -name '*.log.1' \) -mmin "+$((HOURS * 60 - 1))" -printf '%b %p\0' |
  while IFS= read -r -d '' x; do
    p="${x%.1}"; p="${p%.log}"; p="${p##*.}"
    [[ "$p" =~ ^[0-9]+$ ]] || continue
    [ -d "/proc/$p" ] || printf '%s\0' "$(( ${x%% *} * 512 )) ${x#* }"
  done
}
backups() {    # every set but the newest complete one
  local new=""; new=$(ls -1 "$R"/opt/fdf-backup-*.restore 2>/dev/null | sort | tail -1); new="${new%.restore}"   # its .restore is written last
  [ -n "$new" ] || return 0
  find "$R/opt" -maxdepth 1 -type f -name 'fdf-backup-*' ! -name "${new##*/}.*" -printf '%b %p\0' | blocks
}
rotated() { find "$R/var/log" -xdev -type f \( -name '*.gz' -o -name '*.xz' -o -name '*.[0-9]' -o -name '*.old' \) ! -path '*/journal/*' -printf '%b %p\0' 2>/dev/null | blocks; }
crashes() { find "$R/var/lib/systemd/coredump" "$R/var/crash" -xdev -type f -mtime +7 -printf '%b %p\0' 2>/dev/null | blocks; }
packages() { find "$R/var/cache/apt/archives" -xdev -type f -name '*.deb' -printf '%b %p\0' 2>/dev/null | blocks; }
biglogs() { for f in syslog messages daemon.log user.log kern.log debug mysql/slow_query.log; do
              [ -f "$R/var/log/$f" ] && find "$R/var/log/$f" -size +50M -printf '%b %p\0'; done | blocks; }
blocks() { while IFS= read -r -d '' x; do printf '%s\0' "$(( ${x%% *} * 512 )) ${x#* }"; done; }
sum() { local t=0 x; while IFS= read -r -d '' x; do t=$((t + ${x%% *})); done; echo "$t"; }
gone() { sed -z 's/^[0-9]* //' | xargs -0 -r rm -f --; }

echo "$BUILD on $(hostname)"
df -h ${R:-/} "$R/var" "$R/tmp" 2>/dev/null | sort -u
echo; echo "To remove:"
plan "flight records of programs that have ended (kept: the last $HOURS h, and every running program's)" "$(flight | sum)"
plan "the installer's older backups in /opt (kept: the newest)" "$(backups | sum)"
J=0; [ -z "$R" ] && J=$(du -sB1 /var/log/journal 2>/dev/null | cut -f1); J=$(( ${J:-0} > 104857600 ? J - 104857600 : 0 ))
plan "the system journal beyond 100 MB" "$J"
plan "rotated logs in /var/log" "$(rotated | sum)"
plan "text logs over 50 MB in /var/log (emptied)" "$(biglogs | sum)"
plan "downloaded packages" "$(packages | sum)"
plan "crash dumps over a week old" "$(crashes | sum)"
if [ "$TOTAL" -gt 0 ]; then line "$TOTAL" "in all"; else echo "  nothing"; fi
if [ "$TOTAL" -gt 0 ] && [ $DRY = 0 ]; then
  if [ $YES = 0 ]; then read -rp "Remove it? [y/N] " a; [[ "$a" =~ ^[Yy] ]] || { echo "Nothing removed."; exit 0; }; fi
  flight | gone; backups | gone; rotated | gone; crashes | gone; packages | gone
  biglogs | sed -z 's/^[0-9]* //' | while IFS= read -r -d '' f; do : > "$f"; done
  [ "$J" -gt 0 ] && journalctl --rotate --vacuum-size=100M 2>&1 | tail -1
  echo; echo "Now:"; df -h ${R:-/} "$R/var" 2>/dev/null | sort -u
fi
echo; echo "The largest directories left on this disk (nothing here was touched):"
du -xh --max-depth=4 ${R:-/} 2>/dev/null | sort -rh | sed -n '1,20p'
