#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# oracle_disk_cleanup.sh -- frognet_disk_cleanup.sh removes what it says and nothing else, on a tree made for it.
set -u; S="$(cd "$(dirname "$0")/../../.." && pwd)/usr/local/bin/frognet_disk_cleanup.sh"; T=$(mktemp -d); F=0
sleep 300 & LIVE=$!; trap 'kill $LIVE; rm -rf "$T"' EXIT
check() { if eval "$1"; then echo "PASS  $2"; else echo "FAIL  $2"; F=1; fi; }
fl=$T/var/lib/frognet/flight; mkdir -p $fl $T/opt/fdf $T/var/log/mysql $T/var/log/journal $T/var/cache/apt/archives $T/var/lib/mysql $T/tmp $T/home/john
mk() { head -c "${2:-20000}" /dev/zero | tr '\0' x > "$1"; [ -z "${3:-}" ] || touch -d "$3" "$1"; }
mk $fl/n.proxy.$LIVE.log 20000 '5 days ago'; mk $fl/n.proxy.$LIVE.log.1 20000 '5 days ago'; mk $fl/n.bash.4999999.log 20000 '3 days ago'; mk $fl/n.bash.4999999.log.1 20000 '3 days ago'
mk "$fl/n.a b.4999998.log" 20000 '3 days ago'; mk $fl/n.php-api.4999997.log 20000 '1 hour ago'; mk $fl/notes.txt 9 '9 days ago'
for b in 20261201T000000Z 20261230T000000Z; do for e in tgz list had new restore; do mk $T/opt/fdf-backup-$b.$e; done; done
mk $T/opt/fdf-backup-20261231T000000Z.tgz; mk $T/var/log/syslog 53000000; mk $T/var/log/syslog.1; mk $T/var/log/auth.log; mk $T/var/log/x.gz; mk $T/var/cache/apt/archives/a.deb; mk $T/var/lib/mysql/ibdata1; mk $T/home/john/a.log.1; mk $T/opt/fdf/keep
export CLEANUP_ROOT=$T
before=$(find $T -type f | sort | xargs -d '\n' ls -l | md5sum); bash $S --dry-run > $T/../dry.$$; after=$(find $T -type f | sort | xargs -d '\n' ls -l | md5sum); rm -f $T/../dry.$$
check '[ "$before" = "$after" ]' "--dry-run changes nothing"
echo n | bash $S >/dev/null; check '[ "$before" = "$(find $T -type f | sort | xargs -d "\n" ls -l | md5sum)" ]' "answered no: nothing changes"
bash $S --yes > /dev/null; check '[ $? = 0 ]' "--yes runs to the end"
check '[ -e $fl/n.proxy.$LIVE.log ] && [ -e $fl/n.proxy.$LIVE.log.1 ]' "a running program's records are kept, however old"
check '[ ! -e $fl/n.bash.4999999.log ] && [ ! -e $fl/n.bash.4999999.log.1 ] && [ ! -e "$fl/n.a b.4999998.log" ]' "ended programs' old records are gone"
check '[ -e $fl/n.php-api.4999997.log ] && [ -e $fl/notes.txt ]' "the last day's records, and a file that is no record, are kept"
check '[ "$(ls $T/opt | grep -c 20261230)" = 5 ] && [ "$(ls $T/opt | grep -c 20261201)" = 0 ] && [ ! -e $T/opt/fdf-backup-20261231T000000Z.tgz ]' "the newest complete backup is kept whole; an older one, and one cut short by a full disk, are gone"
check '[ -e $T/var/log/syslog ] && [ ! -s $T/var/log/syslog ] && [ ! -e $T/var/log/syslog.1 ] && [ ! -e $T/var/log/x.gz ] && [ -s $T/var/log/auth.log ]' "a large syslog is emptied, rotated logs are gone, a small log is kept"
check '[ -s $T/var/lib/mysql/ibdata1 ] && [ -s $T/home/john/a.log.1 ] && [ -s $T/opt/fdf/keep ] && [ ! -e $T/var/cache/apt/archives/a.deb ]' "the database, a home directory and /opt/fdf are untouched; downloaded packages are gone"
bash $S --yes --keep-hours 0 >/dev/null; check '[ ! -e $fl/n.php-api.4999997.log ] && [ -e $fl/n.proxy.$LIVE.log ]' "--keep-hours 0: every ended program's record goes, a running one's stays"
[ $F = 0 ] && echo "RESULT PASS" || echo "RESULT FAIL"; exit $F
