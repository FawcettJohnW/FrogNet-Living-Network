#!/usr/bin/env bash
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
# full_tar.bash -- snapshot this node's FrogNet source into one tarball, paths relative to /, so it untars over the
# repository's root (or over another node's /). Self-contained: everything it takes and leaves is named below.
# [NO_MANIFEST_V1]
#
#   full_tar.bash [--output DIR]          writes DIR/frognet-source-<host>-<date>.tgz (DIR: your home)
#
# Taken: what FrogNet owns on a node. Left out: keys and secrets, this node's identity and per-board tuning, caches,
# logs and build output, and anything a .gitignore in the tree names. The database password in config.php and
# DB_CONFIG.json is replaced by __FROGNET_DB_PASS__ in the tarball (the node's own files are not touched).
set -eu
OUTPUT="$HOME"
while [ $# -gt 0 ]; do
    case "$1" in
        --output) OUTPUT="$2"; shift 2 ;;
        --output=*) OUTPUT="${1#*=}"; shift ;;
        *) echo "unknown argument: $1 (full_tar.bash [--output DIR])" >&2; exit 2 ;;
    esac
done
ROOT="${FULL_TAR_ROOT:-/}"                        # / on a node; another tree only to test this script

# ---- what FrogNet owns -------------------------------------------------------------------------------------------
TAKE=(
    docs
    opt/frognet_semantic
    opt/fdf
    usr/local/bin
    usr/local/sbin
    usr/local/frognet-ai
    usr/local/lib/frognet
    var/www/html
    etc/apache2/sites-available/000-default.conf
    etc/apache2/sites-available/default-ssl.conf
    etc/apache2/sites-available/databasehost.conf
    etc/apache2/sites-available/databasehost-ssl.conf
    etc/apache2/sites-available/frognet-ssl.conf
    etc/dnsmasq.d/frognet_dhcp_event.conf
    etc/dnsmasq.d/upstream_fallback.conf
    etc/frognet/transit.conf
    etc/logrotate.d/frognet
    etc/mysql/mariadb.conf.d/99-frognet.cnf
    etc/mysql/mariadb.conf.d/99-frognet-perf.cnf
    etc/NetworkManager/dispatcher.d/90-frognet-merge
    etc/setup_iptables
    etc/ssl/frognet-universal.cnf
    etc/sudoers.d/frognet-snapshot
    etc/sysctl.d/90-frognet-forwarding.conf
    etc/tmpfiles.d/frognet-held.conf
    etc/systemd/system/dnsmasq.service.d
)
# every FrogNet unit and its drop-ins, whatever they are called today (frognet*, fdf-*, frogtorch*)
for pat in frognet fdf- frogtorch; do
    for p in "$ROOT"/etc/systemd/system/${pat}*; do [ -e "$p" ] && TAKE+=( "${p#"$ROOT"/}" ); done
done
# every FrogNet library shim in usr/local/lib (frognet_log.sh, frognet_trace.sh, frognet_world_manifest.sh, ...)
for p in "$ROOT"/usr/local/lib/frognet*.sh; do [ -e "$p" ] && TAKE+=( "${p#"$ROOT"/}" ); done

# ---- what never leaves the node ----------------------------------------------------------------------------------
LEAVE=(
    # keys, secrets, certificates
    'opt/fdf/var'                                 # wg.key, site.env (site key), area.env (area password), facts
    'etc/wireguard' 'etc/ssl/private' 'etc/ssl/localCA' 'etc/ssl/certs'
    'etc/ssl/*.key' 'etc/ssl/*.pem' 'etc/ssl/*.crt' 'etc/ssl/*.csr'
    'etc/frognet/*secret*' 'etc/frognet/*.pem' 'etc/frognet/*.key'
    'opt/frognet_semantic/ribbit/examples/communicator/shell.json'
    # this node's identity and its per-board tuning (rewritten at every boot for its RAM and cores)
    'etc/frognet/node-id' 'etc/frognet/tunnel.conf' 'etc/frognet/db.env'
    'etc/mysql/mariadb.conf.d/99-frognet-tune.cnf'
    'etc/systemd/system/*.service.d/99-frognet-tune.conf'
    'var/www/html/index.html'
    # node-local state, caches, logs, build output
    'opt/frognet_semantic/etc' 'opt/frognet_semantic/bin' 'opt/frognet_semantic/usr' 'opt/frognet_semantic/var'
    'opt/frognet_semantic/blob_cache' 'opt/frognet_semantic/logs' 'opt/frognet_semantic/venv'
    'opt/frognet_semantic/codex_fullsuite/corpora' 'opt/frognet_semantic/_v1'
    'usr/local/bin/frognet_monitor_cpp/build' 'usr/local/bin/frognet_monitor_cpp/linux'
    '*/__pycache__' '*.pyc' '*.pyo' '*/venv' '*/.venv' '*/site-packages' '*/node_modules' '*/.git'
    '*/build/obj' '*.o'
    # pip's launchers in usr/local/bin: other projects' programs, installed by pip on each node
    'usr/local/bin/bottle' 'usr/local/bin/bottle.py' 'usr/local/bin/cbor2' 'usr/local/bin/cheroot' 'usr/local/bin/dotenv'
    'usr/local/bin/f2py' 'usr/local/bin/flask' 'usr/local/bin/futurize' 'usr/local/bin/gpsdclient' 'usr/local/bin/gunicorn'
    'usr/local/bin/gunicornc' 'usr/local/bin/httpx' 'usr/local/bin/isympy' 'usr/local/bin/markdown-it'
    'usr/local/bin/numpy-config' 'usr/local/bin/pasteurize' 'usr/local/bin/proton' 'usr/local/bin/proton-viewer'
    'usr/local/bin/pyav' 'usr/local/bin/torchfrtrace' 'usr/local/bin/torchrun'
    # somebody else's code and media
    'opt/frognet_semantic/ribbit/examples/lispers.net/third_party' 'var/www/html/php/php/PHPMailer/docs' 'var/www/html/media'
    '*.mp4' '*.webm' '*.mov' '*.mkv' '*.avi' '*.wav' '*.mp3' '*.flac' '*.iso' '*.img'
    # leftovers
    '*.log' '*.bak' '*.bak.*' '*.orig' '*.old' '*~' '*.rej' '*.swp' '*.lanonly-removed.*' '*.conf.20*'
)
TOKENIZE=( var/www/html/config.php opt/frognet_semantic/DB_CONFIG.json )

# ---- the tarball -------------------------------------------------------------------------------------------------
have=(); missing=()
for p in "${TAKE[@]}"; do if [ -e "$ROOT/$p" ]; then have+=( "$p" ); else missing+=( "$p" ); fi; done
EX=( --exclude-vcs-ignores ); for p in "${LEAVE[@]}"; do EX+=( "--exclude=$p" ); done
# [ONE_COPY_V1 - John 2026-11-01] "We should not be double committing for anything." What make_deliverables lays into
# /opt/fdf from opt/fdf/src/fdf-source/fdf (the scripts, lib, www, hub, templates) is a second copy of that source; the
# snapshot takes the source and not the copy. Built binaries in /opt/fdf/bin have no source twin there and are kept.
if [ -d "$ROOT/opt/fdf/src/fdf-source/fdf" ]; then
    while IFS= read -r _f; do EX+=( "--exclude=opt/fdf/${_f}" ); done < <(cd "$ROOT/opt/fdf/src/fdf-source/fdf" && find . -type f -printf '%P\n')
fi
if [ -d "$ROOT/opt/fdf/src/fdf-source/rinab/kart" ]; then                    # the kart add-in lays /opt/fdf/kart from it
    while IFS= read -r _f; do EX+=( "--exclude=opt/fdf/kart/${_f}" ); done < <(cd "$ROOT/opt/fdf/src/fdf-source/rinab/kart" && find . -maxdepth 1 -type f -printf '%P\n')
fi
STAGE="$(mktemp -d /tmp/.full_tar.XXXXXX)"; trap 'rm -rf "$STAGE"' EXIT
# [FULL_TAR_SAYS_WHAT_IT_IS_DOING_V1] (John Fawcett, 14 Dec 2026: "full_tar.bash appears to hang.") It said nothing until
# it had finished, and on the way it wrote the whole tarball uncompressed, compressed it, and then decompressed it six
# times to count what was in it: 92 s of silence on a two-core x86 machine for a 925 MB tree, and several times that on
# a Pi's SD card. Now every step says what it is and when; the tarball is written once, compressed as it is made; a
# line is said about every 100 MB; and the counts come from the list tar makes while it writes.
say() { printf '[%4ds] %s\n' "$SECONDS" "$*"; }
set -o pipefail
say "full_tar: ${#have[@]} trees and files of $ROOT, ${#EX[@]} exclusions"
# The tokenized and root copies are staged under tok/ and put at the archive's root by --transform. The node's own
# config.php and DB_CONFIG.json are excluded by their whole path (--anchored), so the staged copies are not.
tok=(); TOKEX=()
for t in "${TOKENIZE[@]}"; do
    [ -f "$ROOT/$t" ] || continue
    mkdir -p "$STAGE/tok/$(dirname "$t")"
    sed -E "s/(define\('DB_PASS', *')[^']*(')/\1__FROGNET_DB_PASS__\2/; s/(\"password\" *: *\")[^\"]*(\")/\1__FROGNET_DB_PASS__\2/" "$ROOT/$t" > "$STAGE/tok/$t"
    grep -q '__FROGNET_DB_PASS__' "$STAGE/tok/$t" || { echo "ERROR: $t: its password field did not match; not shipping a live credential" >&2; exit 1; }
    TOKEX+=( "--exclude=$t" ); tok+=( "tok/$t" )
done
# [ONE_COPY_V1 - John 2026-11-01] the node's copies become the repository's ONE copy, at its root; the snapshot
# does not also carry usr/local/share/frognet (the installer lays it from the root copies).
for l in LICENSE COPYRIGHT README.md CLAIMS.md AI_READ_FIRST.md; do   # the repository's root copies
    [ -f "$ROOT/usr/local/share/frognet/$l" ] && cp "$ROOT/usr/local/share/frognet/$l" "$STAGE/tok/$l" && tok+=( "tok/$l" )
done
say "the database password is replaced in ${#TOKEX[@]} files; ${#tok[@]} staged files in all"
OUT="$OUTPUT/frognet-source-$(hostname -s 2>/dev/null || echo node)-$(date +%Y%m%d-%H%M).tgz"
LIST="$STAGE/list"
say "writing $OUT (archived and compressed in one pass; a line about every 100 MB read)"
STAGED=(); [ ${#tok[@]} -eq 0 ] || STAGED=( -C "$STAGE" "${tok[@]}" )
tar -cf - "${EX[@]}" --anchored "${TOKEX[@]}" --no-anchored --transform='s,^tok/,,' --show-transformed-names -v --index-file="$LIST" \
    --checkpoint=10000 --checkpoint-action=echo='  ... %T' -C "$ROOT" "${have[@]}" "${STAGED[@]}" | gzip -1 > "$OUT"
say "wrote $OUT ($(du -h "$OUT" | cut -f1), $(grep -vc '/$' "$LIST") files)"
for p in opt/frognet_semantic opt/fdf usr/local/bin var/www/html etc; do
    printf '  %6d  %s\n' "$(grep -v '/$' "$LIST" | grep -c "^$p/")" "$p"
done
[ ${#missing[@]} -eq 0 ] || echo "not on this node (left out): ${missing[*]}"
# [FULL_TAR_SAYS_ITS_RELEASE_V1] the tarball carries THIS node's FrogNet: say which release that is, and say it loudly
# when this node has no release stamp (a node installed from such a tarball has no /opt/frognet_semantic/BUILD either,
# and its monitor says "/opt/frognet_semantic/BUILD: cannot be read"). Reported, not refused.
if [ -f "$ROOT/opt/frognet_semantic/BUILD" ]; then
    echo "release: $(grep -vE '^#' "$ROOT/opt/frognet_semantic/BUILD" | tr '\n' ' ')"
else
    echo "WARNING: this node has no /opt/frognet_semantic/BUILD: the tarball carries no release stamp. Make it on a node" >&2
    echo "         whose FrogNet was installed by the current installer (it writes BUILD), or the target's monitor says so." >&2
fi
