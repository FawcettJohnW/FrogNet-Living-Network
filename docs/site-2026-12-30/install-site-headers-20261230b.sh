#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# install-site-headers-20261230b.sh -- the site's security headers, its page for an address that does not exist, and the character set of llms.txt, on this Apache. Run it after site build N is up.
#     sudo bash install-site-headers-20261230b.sh          puts them in
#     sudo bash install-site-headers-20261230b.sh --undo   takes them out
# It adds one file, /etc/apache2/conf-available/site-headers.conf, and changes no other. If Apache does not accept it,
# it is taken out again before anything is reloaded.
set -eu
HOST=${SITE_HOST:-fawcettinnovations.com}; CONF=/etc/apache2/conf-available/site-headers.conf
say() { echo "site-headers: $*"; }
[ "$(id -u)" = 0 ] || { say "run it with sudo"; exit 1; }
if [ "${1:-}" = --undo ]; then
    a2disconf -q site-headers >/dev/null; rm -f "$CONF"; apachectl configtest; systemctl reload apache2; say "taken out"; exit 0
fi
ROOTS=$(awk -v h="$HOST" 'FNR==1{r="";m=0} tolower($1)~/^<virtualhost/{r="";m=0} tolower($1)=="servername"||tolower($1)=="serveralias"{for(i=2;i<=NF;i++){x=$i;sub(/:.*/,"",x);if(x==h)m=1}} tolower($1)=="documentroot"{r=$2;gsub(/"/,"",r)} tolower($1)~/^<\/virtualhost/{if(m&&r!="")print r}' /etc/apache2/sites-enabled/*.conf | sort -u)
[ "$(echo "$ROOTS" | grep -c .)" = 1 ] || { say "expected one DocumentRoot for $HOST in /etc/apache2/sites-enabled, found: ${ROOTS:-none}. Nothing changed."; exit 1; }
[ -e "$ROOTS/assets/vendor/react-18.3.1.min.js" ] || { say "$ROOTS is not site build N or later: upload that first. Nothing changed."; exit 1; }
cat > "$CONF" <<EOF
# site-headers 20261230b
<Directory "$ROOTS">
    Header always set Strict-Transport-Security "max-age=31536000" "expr=%{HTTPS} == 'on'"
    Header always set Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; frame-src https://www.youtube-nocookie.com; object-src 'none'; base-uri 'self'; frame-ancestors 'self'; form-action 'self'"
    Header always set X-Content-Type-Options "nosniff"
    Header always set Referrer-Policy "strict-origin-when-cross-origin"
    AddCharset utf-8 .txt
    ErrorDocument 404 /404.html
</Directory>
EOF
a2enmod -q headers >/dev/null; a2enconf -q site-headers >/dev/null
if ! apachectl configtest; then a2disconf -q site-headers >/dev/null; rm -f "$CONF"; say "Apache did not accept it: taken out, nothing reloaded"; exit 1; fi
systemctl reload apache2
sleep 1
say "in, for $ROOTS. What the site sends now:"
curl -sSIk --resolve "$HOST:443:127.0.0.1" "https://$HOST/" | grep -iE "^HTTP|^strict|^content-security|^x-content|^referrer"
