#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
# package_windows.sh ROLE_DIR OUTDIR -- [ROLE_ADMIN_BASE_V1] the Admin app of the Role whose files are in ROLE_DIR (its
# role.json), for Windows: <Name>-Admin-windows-x64-<build>.zip. Unzipped anywhere, <Name>-Admin.cmd opens it; nothing
# is installed. It carries its own Java runtime and JavaFX, the base's page and core, and the Role's own: its name and
# splash (role.json "installer"), its layer (ROLE_DIR/admin/role.js) and its icon (ROLE_DIR/admin/icon.png, .ico), when
# the Role has them. The same recipe as OpenEOC's bundle (openeoc-app/desktop/package_windows.sh).
set -eu
D=$(cd "$(dirname "$0")" && pwd); RD=$(cd "${1:?package_windows.sh ROLE_DIR OUTDIR}" && pwd); OUT=${2:?package_windows.sh ROLE_DIR OUTDIR}
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
J() { python3 -c "import json,sys; d=json.load(open('$RD/role.json')); v=d
for k in sys.argv[1].split('.'): v=(v or {}).get(k) if isinstance(v,dict) else None
print(v or '')" "$1"; }
ROLE=$(J role); NAME=$(J name); NAME=${NAME:-$ROLE}; PIC=$(J installer.splash.picture)
[ -n "$ROLE" ] || { echo "package_windows.sh: $RD/role.json names no role"; exit 1; }
BUILD=$(sed -n 's/.*BUILD = "\(role-admin-[^"]*\)".*/\1/p' $D/core/src/net/frognet/role/RoleAdminCore.java)
RB=$(head -1 "$RD/$(J build | sed 's/^$/VERSION/')" | cut -d' ' -f2)
T=$(mktemp -d); R=$T/$NAME-Admin; mkdir -p $R/lib
"$D/build.sh" >/dev/null
mkdir -p $D/build/fx-win      # kept between builds; Maven Central answers 429 when asked too fast, so each fetch retries
for m in base graphics controls web media; do f=$D/build/fx-win/javafx-$m-21.0.5-win.jar
  [ -s $f ] || curl -sf --retry 6 --retry-all-errors --retry-delay 5 -o $f https://repo1.maven.org/maven2/org/openjfx/javafx-$m/21.0.5/javafx-$m-21.0.5-win.jar; done
cp $D/build/fx-win/*.jar $R/lib/
pip download "jdk4py>=21,<22" --platform win_amd64 --only-binary=:all: --no-deps -d $T/whl -q
(cd $T && mkdir w && cd w && unzip -q ../whl/jdk4py-*.whl) && mv $T/w/jdk4py/java-runtime $R/runtime
JH=$(dirname "$(dirname "$(readlink -f "$(which java)")")")
jimage extract --dir $T/x --include "regex:/(jdk.jsobject|jdk.xml.dom)/.*" "$JH/lib/modules"
for m in jdk.jsobject jdk.xml.dom; do rm -f $T/x/$m/module-info.class; jar cf $R/lib/$m.jar -C $T/x/$m .; done
cp $D/build/frognet-ram.jar $D/build/role-admin-core.jar $D/build/role-admin-desktop.jar $R/lib/
cp -r $D/ui $R/ui
# the Role's own: what it is (no "pack": that is the node tarball's), its splash picture beside the page, its layer, its icon
python3 - "$RD/role.json" "$R/ui/role.json" "$PIC" <<'PY'
import json, os, sys
d = json.load(open(sys.argv[1])); d.pop("pack", None)
if sys.argv[3]: d.setdefault("installer", {}).setdefault("splash", {})["picture"] = os.path.basename(sys.argv[3])
json.dump(d, open(sys.argv[2], "w"), indent=1, sort_keys=True)
PY
[ -z "$PIC" ] || cp "$RD/$PIC" "$R/ui/"
for f in role.js icon.png; do [ ! -f "$RD/admin/$f" ] || cp "$RD/admin/$f" "$R/ui/"; done
[ ! -f "$RD/admin/icon.ico" ] || cp "$RD/admin/icon.ico" "$R/$NAME.ico"
printf "@echo off\r\nrem %s -- Admin, powered by the FrogNet Living Network (%s; %s %s)\r\nstart \"\" \"%%~dp0runtime\\\\bin\\\\javaw.exe\" -cp \"%%~dp0lib\\\\*\" net.frognet.role.desktop.RoleAdminLauncher --ui=\"%%~dp0ui\" %%*\r\n" "$NAME" "$BUILD" "$ROLE" "$RB" > "$R/$NAME-Admin.cmd"
printf '%s -- Admin for Windows (%s; %s %s), powered by the FrogNet Living Network\r\n\r\nUnzip anywhere (e.g. C:\\%s-Admin) and double-click %s-Admin.cmd. Nothing is installed.\r\n\r\nNode: any node of the network that has %s and the door (/dc/ram.php), by its address.\r\nAdministrator and password: the ones given when %s was first installed\r\n(fdf-app install %s --admin USER:PASSWORD). The password is checked on this computer and is sent nowhere.\r\n\r\nIt keeps the node and the administrator'"'"'s name in %%USERPROFILE%%\\.frognet-role-admin\\%s.json; never the password.\r\n' \
  "$NAME" "$BUILD" "$ROLE" "$RB" "$NAME" "$NAME" "$NAME" "$NAME" "$ROLE" "$ROLE" > "$R/README.txt"
Z="$OUT/$NAME-Admin-windows-x64-${RB}-${BUILD#role-admin-}.zip"; rm -f "$Z"
(cd $T && zip -qr "$Z" "$NAME-Admin")
rm -rf $T
echo "WINDOWS OK: $Z ($(du -h "$Z" | cut -f1))"
