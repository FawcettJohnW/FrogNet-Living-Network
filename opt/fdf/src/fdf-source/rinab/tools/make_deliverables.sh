#!/bin/bash
# make_deliverables.sh -- [ONE_TARBALL_PER_MACHINE_V1] the three r-builds from this tree, every time, all three:
# Each file carries the build tag in its name (fdf-install-x86_64-<tag>.run ...): a re-sent file never lands as "name (1)".
#   fdf-install-aarch64.run   Pi nodes      /opt/fdf (aarch64 binaries) + the FrogNet region patch, behind header.sh
#   fdf-install-x86_64.run    x86 nodes     /opt/fdf (x86 static binaries) + the FrogNet region patch, behind header.sh
#   fdf-droplet.tgz           the droplet   /opt/fdf (x86 static binaries, fdf-ram static) + fdf-hub.service; the
#                                           machine's region (site key, hub.env, its RAM manager and member units) is
#                                           then made by /opt/fdf/bin/fdf-region-create AREA PUBLIC_IP, once, there
# Each carries /opt/fdf/BUILD (package=, build=, built=, for=). Tarred from / (paths are absolute-from-root).
# Never shipped: /opt/fdf/var (the machine's own state: join.env, site.env, area.env, facts.json, area.perm, the site
# key) and /opt/fdf/hub/hub.env (the region holder's hub settings, made by fdf-region-create -- shipping one would move
# the hub's port under its members). /opt/fdf/fdf.env ships and holds no operator setting (it sources var/area.env), so
# an update cannot overwrite one [OPERATOR_SETTINGS_SURVIVE_AN_UPDATE_V1]. No __pycache__.
# The FrogNet side of the node bundle (the "FrogNet region patch") is taken from the repo tree itself -- REPO, the
# directory holding opt/frognet_semantic, usr, etc and var -- never from a copy of it [MIRROR_IS_THE_TREE_V1]. The files
# it carries are listed here, explicitly (FROGNET_FILES); a file not listed is not shipped, a listed one missing stops
# the build.
# usage: tools/make_deliverables.sh OUTDIR      (after build.sh, build_static_host.sh, build_arm64.sh, the x86 clients)
set -eu
H=$(cd "$(dirname "$0")/.." && pwd); TOP=$(cd "$H/.." && pwd); OUT=${1:?usage: make_deliverables.sh OUTDIR}; mkdir -p "$OUT"
REPO=$(cd "$TOP/../../../.." && pwd)       # fdf-source is REPO/opt/fdf/src/fdf-source
for d in opt/frognet_semantic usr/local/bin etc var/www/html; do
  [ -d "$REPO/$d" ] || { echo "make_deliverables: $REPO/$d missing: $REPO is not the FrogNet repo top" >&2; exit 1; }; done
FROGNET_FILES=(
  etc/setup_iptables
  etc/NetworkManager/dispatcher.d/90-frognet-merge
  etc/apache2/sites-available/000-default.conf
  etc/sudoers.d/frognet-snapshot
  opt/frognet_semantic/BUILD
  opt/frognet_semantic/core/build_id.py
  opt/frognet_semantic/core/frognet_held.py
  opt/frognet_semantic/core/frognet_tuples.py
  opt/frognet_semantic/daemon/engine/server.py
  opt/frognet_semantic/daemon/engine/session.py
  etc/tmpfiles.d/frognet-held.conf
  var/www/html/api.php
  var/www/html/held_fire.php
  var/www/html/schema_fixups.sql
  var/www/html/Create_Database.sql
  usr/local/bin/installer/frognet_install.sh
  opt/frognet_semantic/core/frognet_role_elect.py
  opt/frognet_semantic/core/app_hosts.py
  opt/frognet_semantic/core/frognet_service_hosts.py
  opt/frognet_semantic/core/not_frognet.py
  opt/frognet_semantic/core/region_capability.py
  opt/frognet_semantic/core/role_publish.py
  opt/frognet_semantic/discovery/dbhost_switch_sim.py
  opt/frognet_semantic/discovery/descend.py
  opt/frognet_semantic/discovery/discovery.py
  opt/frognet_semantic/discovery/elect.py
  opt/frognet_semantic/discovery/hosts.py
  opt/frognet_semantic/discovery/live.py
  opt/frognet_semantic/discovery/mapinterfaces.py
  opt/frognet_semantic/discovery/orchestrate.py
  opt/frognet_semantic/discovery/real_backends.py
  opt/frognet_semantic/discovery/resolv.py
  opt/frognet_semantic/discovery/sources.py
  opt/frognet_semantic/discovery/test_region_backends_oracle.py
  opt/frognet_semantic/internet_tunnels_v3/__main__.py
  opt/frognet_semantic/internet_tunnels_v3/config.py
  opt/frognet_semantic/internet_tunnels_v3/gen.py
  opt/frognet_semantic/internet_tunnels_v3/graph_apply.py
  opt/frognet_semantic/internet_tunnels_v3/poll.py
  opt/frognet_semantic/internet_tunnels_v3/region.py
  opt/frognet_semantic/internet_tunnels_v3/test_region_oracle.py
  opt/frognet_semantic/internet_tunnels_v3/tests/__init__.py
  opt/frognet_semantic/internet_tunnels_v3/tests/graph_apply_oracle.py
  opt/frognet_semantic/internet_tunnels_v3/wg.py
  etc/systemd/system/frognet-host.service
  etc/systemd/system/fdf-inherit.service
  etc/systemd/system/frognet-recorder.service
  opt/frognet_semantic/core/node_recorder.py
  usr/local/bin/frognet-merge-watcher.sh
  usr/local/bin/frognet_setup_helper.bash
  usr/local/bin/frognet_dbhost_elector.py
  usr/local/bin/frognet_monitor
  usr/local/bin/frognet_monitor_py/__main__.py
  usr/local/bin/frognet_monitor_py/discovery.py
  usr/local/bin/frognet_monitor_py/draw_dashboard.py
  usr/local/bin/frognet_monitor_py/draw_ponds.py
  usr/local/bin/frognet_monitor_py/identity.py
  usr/local/bin/frognet_monitor_py/main_loop.py
  usr/local/bin/frognet_monitor_py/once.py
  usr/local/bin/frognet_monitor_py/probes.py
  usr/local/bin/frognet_monitor_py/state.py
  usr/local/bin/mergeHostsAndResolv.bash
  usr/local/bin/propogateNotificationInternal
  usr/local/bin/runMerge.bash
  var/www/html/fln_dashboard32.html
  var/www/html/frognet_echo.php
  var/www/html/frognet_node.inc.php
  var/www/html/frognet_setup_v4_api.php
  var/www/html/getHosts.php
  var/www/html/getSnapshot.php
  var/www/html/index.php
  var/www/html/setup_frognet.html
)
for f in "${FROGNET_FILES[@]}"; do [ -f "$REPO/$f" ] || { echo "make_deliverables: $REPO/$f missing" >&2; exit 1; }; done
TAG=$(sed -n 's/^#define FDF_BUILD_TAG "\(.*\)"/\1/p' "$H/src/fdf_version.hpp"); NOW=$(date -u +%Y-%m-%dT%H:%MZ)
for f in "$TOP/fdf/bin/fdf-facts" "$TOP/fdf/bin/fdf-hub" "$TOP/fdf/lib/python/fdf_graph.py" \
         "$REPO/opt/frognet_semantic/internet_tunnels_v3/region.py"; do
  grep -q "BUILD_TAG = \"$TAG\"" "$f" || { echo "make_deliverables: $f does not say BUILD_TAG = \"$TAG\"" >&2; exit 1; }; done
for b in "$H/build/static/"{fdf-client,fdf-events,fdf-participants,fdf-attention,fdf-where,ram} "$H/build/bin/fdf-ram-static" "$H/build/arm64/"{fdf-client,fdf-events,fdf-participants,fdf-attention,fdf-where,ram,fdf-ram}; do
  [ -x "$b" ] || { echo "make_deliverables: $b missing (build first)" >&2; exit 1; }
  [ "${b##*/}" = ram ] || strings "$b" | grep -q "$TAG" || { echo "make_deliverables: $b is not $TAG" >&2; exit 1; }; done
# [THE_COMMS_SERVERS_ARE_IN_THE_NODE_BUNDLE_V1] 28 Nov 2026 (John: one file per machine type; "hand me a set of changes
# for both this and the invitation inheritence threads"): the Communicator's servers, which fdf-comms.sh runs from
# /opt/fdf/comms on the SystemRam's node, ride in the node bundle (tools/build_comms_static.sh arm64|x86_64 builds them).
for b in "$H/build/comms-x86_64/"{comms-ram,comms-media,comms-channel} "$H/build/comms-arm64/"{comms-ram,comms-media,comms-channel}; do
  [ -x "$b" ] || { echo "make_deliverables: $b missing (tools/build_comms_static.sh first)" >&2; exit 1; }; done
# [THE_DAEMON_CALLS_THE_FRAME_LIBRARY_V1] 1 Dec 2026: the semantic daemon and proxy load the protocol layer's frame from
# the C++ library (core/channel_frame_lib.py -> ribbit/cpp/python/channel_codec.py -> libchannel_frame.so). Both ride
# in the node bundle, the library built for the node's machine (tools/build_frame_lib.sh arm64|x86_64); a bundle
# without them would end the node's daemon at its import.
for b in "$H/build/frame-x86_64/libchannel_frame.so" "$H/build/frame-arm64/libchannel_frame.so"; do
  [ -f "$b" ] || { echo "make_deliverables: $b missing (tools/build_frame_lib.sh first)" >&2; exit 1; }; done
[ -f "$REPO/opt/frognet_semantic/ribbit/cpp/python/channel_codec.py" ] || { echo "make_deliverables: ribbit/cpp/python/channel_codec.py missing" >&2; exit 1; }
frame_library() { mkdir -p "$1/opt/frognet_semantic/ribbit/cpp/bin" "$1/opt/frognet_semantic/ribbit/cpp/python"
  cp "$2/libchannel_frame.so" "$1/opt/frognet_semantic/ribbit/cpp/bin/"; cp "$REPO/opt/frognet_semantic/ribbit/cpp/python/channel_codec.py" "$1/opt/frognet_semantic/ribbit/cpp/python/"; }
comms_servers() { mkdir -p "$1/opt/fdf/comms"; cp "$2/comms-ram" "$2/comms-media" "$2/comms-channel" "$1/opt/fdf/comms/"; chmod 755 "$1/opt/fdf/comms/"*; }
# [ADDIN_V1] the Communicator's servers are an add-in now (src/bundles/make_addin.sh comms), not in the node bundles
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
fdf_tree() {   # $1 = root, $2 = binary dir, $3.. = binary names (as installed: fdf-ram-static -> fdf-ram)
  local R=$1 BD=$2; shift 2; mkdir -p "$R/opt"
  cp -a "$TOP/fdf" "$R/opt/fdf"; rm -rf "$R/opt/fdf/var" "$R/opt/fdf/hub/hub.env" "$R/opt/fdf/www/dc" "$R/opt/fdf/www/openeoc"; find "$R" -name __pycache__ -prune -exec rm -rf {} +
  for b in "$@"; do cp "$BD/${b%%:*}" "$R/opt/fdf/bin/${b##*:}"; done
  chmod 755 "$R/opt/fdf/bin/"*; }      # every /opt/fdf/bin entry runs (the installer execs fdf-region-join)
# [ONE_FILE_UPDATE_V1] a node bundle carries the DisasterComm pages and their door (/opt/fdf/www/dc, /opt/fdf/www/openeoc) and
# their Apache conf: every node is a device's edge, so every node's door answers (one file, John 2026-11-04)
node_pages() { local R=$1; cp -a "$TOP/fdf/www/dc" "$R/opt/fdf/www/dc"; cp -a "$TOP/fdf/www/openeoc" "$R/opt/fdf/www/openeoc"
  rm -f "$R/opt/fdf/www/openeoc/"*.py "$R/opt/fdf/www/openeoc/"*.mjs; find "$R/opt/fdf/www" -name __pycache__ -prune -exec rm -rf {} +
  mkdir -p "$R/etc/apache2/conf-available"; cp "$TOP/../bundles/addins/dc/fdf-dc.conf" "$R/etc/apache2/conf-available/"; }
# [FROGNET_RUNTIME_WHOLE_V1] (Seattle3B 2026-11-08: r50 shipped daemon/engine/server.py alone; the node's older
# core/semcache_wire.py has no OP_REQ_SAME_MISS and frognet-daemon died on import) the node patch carries FrogNet's
# whole runtime from one tree, never a mix: core, daemon, proxy, discovery, internet_tunnels_v3, frognet_route, the
# top-level modules, the web root, usr/local/bin and lib, the units, tmpfiles and sysctl -- the node manifest's files
# (frognet_node_files), less what is the node's own: the database password files (config.php, DB_CONFIG.json are
# placeholders in the tree), the simulator's env, tests and caches.
frognet_runtime() { ( . "$REPO/usr/local/lib/frognet_world_manifest.sh" && frognet_node_files "$REPO" ) | grep -E \
  '^(opt/frognet_semantic/(core|daemon|proxy|discovery|internet_tunnels_v3|frognet_route)/|opt/frognet_semantic/[^/]+\.py$|opt/frognet_semantic/BUILD$|var/www/html/|usr/local/bin/|usr/local/lib/|etc/systemd/system/[^/]+\.(service|socket|timer)$|etc/tmpfiles\.d/|etc/sysctl\.d/)' \
  | grep -vE '(^var/www/html/config\.php$|^opt/frognet_semantic/DB_CONFIG\.json$|/sim/sim\.env$|/__pycache__/|/\.pytest_cache/|/tests?/|\.pyc$)'; }
frognet_patch() { local R=$1 f; { printf '%s\n' "${FROGNET_FILES[@]}"; frognet_runtime; } | sort -u | while read -r f; do
  [ "$f" = var/www/html/config.php ] && continue; [ -f "$REPO/$f" ] || continue; mkdir -p "$R/$(dirname "$f")"; cp -p "$REPO/$f" "$R/$f"; done; }
# [EVERYTHING_IS_RECORDED_V1] the flight record. A region holder has no /opt/frognet_semantic of its own: its package
# carries the record's files there, and flight_install.sh is run on it once. Every native file a package holds must
# carry the record (ribbit/cpp/tools/flight_check.sh): a package with one that does not is not made.
FLIGHT_FILES="flight.py flight_site.py frognet_flight.pth flight.sh flight.php flight_show.py flight_install.sh"
flight_files() { mkdir -p "$1/opt/frognet_semantic/core"; for f in $FLIGHT_FILES; do cp -p "$REPO/opt/frognet_semantic/core/$f" "$1/opt/frognet_semantic/core/$f"; done; }
flight_checked() { local R=$1 e bad=0; for f in $FLIGHT_FILES; do [ -f "$R/opt/frognet_semantic/core/$f" ] || { echo "make_deliverables: $R has no opt/frognet_semantic/core/$f" >&2; bad=1; }; done
  while read -r e; do head -c 4 "$e" | grep -q "^.ELF" || continue
    case "$e" in */rlite-*|*/rina-*|*/rinaperf|*/isisd|*/zebra|*/transport-conformance|*/frognet_monitor_cpp/*|*/frognet_monitor_cs/*) continue;; esac   # not FrogNet's own programs, or not built from the platform
    "$REPO/opt/frognet_semantic/ribbit/cpp/tools/flight_check.sh" "$e" >/dev/null || { echo "make_deliverables: NOT RECORDED: ${e#$R/} does not carry the flight record" >&2; bad=1; }
  done < <(find "$R" -type f \( -perm -u+x -o -name '*.so' \))
  [ $bad = 0 ] || exit 1; }
build_file() { printf 'package=%s\nbuild=%s\nbuilt=%s\nfor=%s\n' "$1" "$TAG" "$NOW" "$2" > "$3/opt/fdf/BUILD"; }
# [FILES_ONLY_TAR_V1] files only, no directory entries: extracting at / must not reset the owner or mode of /etc, /usr,
# /var/www/html or any other existing directory (a missing one is created).
tarit() { (cd "$1" && find . \( -type f -o -type l \) | sed 's|^\./||' | sort | tar --owner=0 --group=0 --no-recursion -czf - -T -); }
# ---- x86 node
R=$W/node; fdf_tree "$R" "$H/build/static" fdf-client fdf-events fdf-participants fdf-attention fdf-where ram; cp "$H/build/bin/fdf-ram-static" "$R/opt/fdf/bin/fdf-ram"
node_pages "$R"; frognet_patch "$R"; frame_library "$R" "$H/build/frame-x86_64"; comms_servers "$R" "$H/build/comms-x86_64"; build_file fdf-node.tgz "x86_64 FrogNet node or leaf" "$R"; flight_checked "$R"
tarit "$R" > "$W/fdf-node.tgz"; cp "$W/fdf-node.tgz" "$OUT/fdf-node-x86_64-$TAG.tgz"; sed 's/__ARCH__/x86_64/' "$TOP/deliverables/header.sh" | cat - "$W/fdf-node.tgz" > "$OUT/fdf-install-x86_64-$TAG.run"
# ---- arm64 node
R=$W/arm; fdf_tree "$R" "$H/build/arm64" fdf-client fdf-events fdf-participants fdf-attention fdf-where ram fdf-ram
node_pages "$R"; frognet_patch "$R"; frame_library "$R" "$H/build/frame-arm64"; comms_servers "$R" "$H/build/comms-arm64"; build_file fdf-node-arm64.tgz "aarch64 FrogNet node (Pi)" "$R"; flight_checked "$R"
tarit "$R" > "$W/fdf-node-arm64.tgz"; cp "$W/fdf-node-arm64.tgz" "$OUT/fdf-node-aarch64-$TAG.tgz"; sed 's/__ARCH__/aarch64/' "$TOP/deliverables/header.sh" | cat - "$W/fdf-node-arm64.tgz" > "$OUT/fdf-install-aarch64-$TAG.run"
# ---- region holder, one per processor ([HOLDER_PER_ARCH_V1]: a Pi holds a LAN region as well as a droplet holds one)
R=$W/drop; fdf_tree "$R" "$H/build/static" fdf-client fdf-events fdf-participants fdf-attention fdf-where ram; cp "$H/build/bin/fdf-ram-static" "$R/opt/fdf/bin/fdf-ram"
mkdir -p "$R/etc"; cp -a "$TOP/deliverables/etc-droplet/systemd" "$R/etc/"
build_file fdf-droplet.tgz "x86_64 region holder (droplet or LAN machine): RAM manager + hub, made by fdf-region-create AREA PUBLIC_IP" "$R"; flight_files "$R"; flight_checked "$R"
tarit "$R" > "$OUT/fdf-droplet-x86_64-$TAG.tgz"
R=$W/droparm; fdf_tree "$R" "$H/build/arm64" fdf-client fdf-events fdf-participants fdf-attention fdf-where ram fdf-ram
mkdir -p "$R/etc"; cp -a "$TOP/deliverables/etc-droplet/systemd" "$R/etc/"
build_file fdf-droplet-arm64.tgz "aarch64 region holder (a Pi on a LAN): RAM manager + hub, made by fdf-region-create AREA PUBLIC_IP" "$R"; flight_files "$R"; flight_checked "$R"
tarit "$R" > "$OUT/fdf-droplet-aarch64-$TAG.tgz"
# [ADDIN_V1] the kart service, its race hosts and its players are the kart add-in, DisasterComm (/dc) the dc add-in, and
# the Communicator's servers the comms add-in: neither is in these bundles.
# ---- [FROGNET_TREE_TARBALL_V1] the FrogNet base for a node with no git: the tree's node file set (the manifest's
# frognet_node_files, what frognet_install.sh --from-repo copies), laid out as the checkout is. On the node:
#   mkdir /tmp/fntree && cd /tmp/fntree && tar xzf /tmp/frognet-tree-<tag>.tgz && bash usr/local/bin/installer/frognet_install.sh --from-repo --preserve
RR=$(cd "$TOP/../../../.." && pwd); [ -f "$RR/usr/local/lib/frognet_world_manifest.sh" ] || { echo "make_deliverables: no FrogNet tree at $RR" >&2; exit 1; }
grep -qx "build=$TAG" "$RR/opt/frognet_semantic/BUILD" || { echo "make_deliverables: $RR/opt/frognet_semantic/BUILD does not say build=$TAG" >&2; exit 1; }
# [TREE_IS_WHAT_GIT_TRACKS_V1] only the files the checkout tracks: a tree where examples were built or tested (their
# build/, bin/, results/ -- ignored by git) would otherwise ship those too (seen: 1,148 extra files, 30 -> 51 MB)
git -C "$RR" ls-files > "$W/tracked.list" || { echo "make_deliverables: $RR is not a git checkout: the tree tarball is what it tracks" >&2; exit 1; }
( . "$RR/usr/local/lib/frognet_world_manifest.sh"; frognet_node_files "$RR" ) | grep -Fxf "$W/tracked.list" > "$W/tree.list"
tar -C "$RR" --owner=0 --group=0 -czf "$OUT/frognet-tree-$TAG.tgz" -T "$W/tree.list"
chmod +x "$OUT"/*.run
# [DIST_IN_THE_TREE_V1] FDF_DIST=<dir> (the tree's opt/fdf/dist): the same three files under their fixed names, which is
# where frognet_install.sh --from-repo --invite takes the node installer from. Delivered files keep their tagged names.
if [ -n "${FDF_DIST:-}" ]; then mkdir -p "$FDF_DIST"
  cp "$OUT/fdf-install-x86_64-$TAG.run" "$FDF_DIST/fdf-install-x86_64.run"; cp "$OUT/fdf-install-aarch64-$TAG.run" "$FDF_DIST/fdf-install-aarch64.run"
  cp "$OUT/fdf-droplet-x86_64-$TAG.tgz" "$FDF_DIST/fdf-droplet.tgz"; cp "$OUT/fdf-droplet-aarch64-$TAG.tgz" "$FDF_DIST/fdf-droplet-aarch64.tgz"; echo "dist: $FDF_DIST holds $TAG under the fixed names"; fi
for f in "$OUT"/fdf-node-x86_64-$TAG.tgz "$OUT"/fdf-node-aarch64-$TAG.tgz "$OUT"/fdf-install-x86_64-$TAG.run "$OUT"/fdf-install-aarch64-$TAG.run "$OUT"/fdf-droplet-x86_64-$TAG.tgz "$OUT"/fdf-droplet-aarch64-$TAG.tgz "$OUT"/frognet-tree-$TAG.tgz; do printf '%s  %s bytes  sha256 %s\n' "${f##*/}" "$(stat -c %s "$f")" "$(sha256sum "$f" | cut -c1-16)"; done
echo "built $TAG at $NOW"
