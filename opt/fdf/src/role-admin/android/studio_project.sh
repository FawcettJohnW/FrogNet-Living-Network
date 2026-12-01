#!/bin/bash
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
# studio_project.sh ROLE_DIR OUTDIR -- [ROLE_ADMIN_BASE_V1] <Name>-Admin-Android-Studio-<build>.zip: the Admin app of
# the Role whose files are in ROLE_DIR (its role.json), as a Gradle project with everything it compiles inside it, to
# open and run in Android Studio. One app module: the base's Activity, core and page, the RAM library, and the Role's
# own -- its name and splash (role.json), its layer (ROLE_DIR/admin/role.js). The app's identity is the Role's:
# net.frognet.role.<role>.admin, "<Name> Admin". The project's root folder is <Name>-Admin-Android-Studio whatever the
# build, so a later zip unzipped beside it lands in it.
# check: the project's sources compiled here against the Android 14 framework (robolectric's android-all, Maven
# Central), on a machine with no Android SDK. It proves they type-check; Android Studio builds the APK.
set -eu
D=$(cd "$(dirname "$0")" && pwd); RA=$(dirname "$D"); RD=$(cd "${1:?studio_project.sh ROLE_DIR OUTDIR}" && pwd); OUT=${2:?studio_project.sh ROLE_DIR OUTDIR}
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
J() { python3 -c "import json,sys; v=json.load(open('$RD/role.json'))
for k in sys.argv[1].split('.'): v=(v or {}).get(k) if isinstance(v,dict) else None
print(v or '')" "$1"; }
ROLE=$(J role); NAME=$(J name); NAME=${NAME:-$ROLE}; PIC=$(J installer.splash.picture); BG=$(J installer.splash.background); BG=${BG:-#ffffff}
[ -n "$ROLE" ] || { echo "studio_project.sh: $RD/role.json names no role"; exit 1; }
BUILD=$(sed -n 's/.*BUILD = "\(role-admin-[^"]*\)".*/\1/p' $RA/core/src/net/frognet/role/RoleAdminCore.java)
RB=$(head -1 "$RD/$(J build | sed 's/^$/VERSION/')" | cut -d' ' -f2)
ID=$(echo "$ROLE" | tr -c 'a-z0-9\n' '_')
R=$NAME-Admin-Android-Studio; T=$(mktemp -d); P=$T/$R; M=$P/admin; mkdir -p $M/src/main/java $M/src/main/assets $M/src/main/res/values $M/src/main/res/drawable $P/gradle/wrapper
cp -r $RA/core/src/. $M/src/main/java/; cp -r $RA/../frognet-ram-java/src/. $M/src/main/java/; cp -r $D/src/. $M/src/main/java/
cp -r $RA/ui $M/src/main/assets/ui
python3 - "$RD/role.json" "$M/src/main/assets/ui/role.json" "$PIC" <<'PY'
import json, os, sys
d = json.load(open(sys.argv[1])); d.pop("pack", None)
if sys.argv[3]: d.setdefault("installer", {}).setdefault("splash", {})["picture"] = os.path.basename(sys.argv[3])
json.dump(d, open(sys.argv[2], "w"), indent=1, sort_keys=True)
PY
[ -z "$PIC" ] || cp "$RD/$PIC" "$M/src/main/assets/ui/"
[ ! -f "$RD/admin/role.js" ] || cp "$RD/admin/role.js" "$M/src/main/assets/ui/"
W=$RA/../openeoc-app/android                                  # the Gradle wrapper the other Android projects here use
cp $W/gradlew $W/gradlew.bat $P/; cp $W/gradle/wrapper/* $P/gradle/wrapper/
cat > $P/settings.gradle.kts <<EOS
// [ROLE_ADMIN_BASE_V1] $NAME -- Admin for Android: the Admin app of the Role $ROLE ($BUILD; $ROLE $RB).
// Open this folder in Android Studio and Run, or ./gradlew :admin:assembleDebug (Android SDK and Google's Maven).
pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositories { google(); mavenCentral() } }
println("$NAME -- Admin: building $BUILD for $ROLE $RB in \$settingsDir")
rootProject.name = "$ID-admin-android"
include(":admin")
EOS
cat > $P/build.gradle.kts <<'EOS'
buildscript {
    repositories { google(); mavenCentral() }
    dependencies { classpath("com.android.tools.build:gradle:8.5.2") }
}
EOS
printf 'org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8\nandroid.useAndroidX=true\nandroid.nonTransitiveRClass=true\n' > $P/gradle.properties
cat > $M/build.gradle.kts <<EOS
// [ROLE_ADMIN_BASE_V1] $NAME -- Admin on the phone: the base's page (assets/ui), core (RoleAdminCore) and RAM library
// in a WebView, the same page and core as the Windows Admin app. Everything it compiles is in src/main.
plugins { id("com.android.application") }
android {
    namespace = "net.frognet.role.android"
    compileSdk = 34
    defaultConfig {
        applicationId = "net.frognet.role.$ID.admin"
        minSdk = 29
        targetSdk = 34
        versionCode = $(date -u +%y%m%d%H)
        versionName = "$BUILD ($ROLE $RB)"
    }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    buildTypes { release { isMinifyEnabled = false } }
}
EOS
cat > $M/src/main/AndroidManifest.xml <<EOS
<?xml version="1.0" encoding="utf-8"?>
<!-- [ROLE_ADMIN_BASE_V1] $NAME Admin: the Role's Admin app on the phone -->
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <application android:icon="@drawable/ic_role" android:roundIcon="@drawable/ic_role" android:label="$NAME Admin" android:usesCleartextTraffic="true" android:theme="@style/RoleTheme">
        <activity android:name="net.frognet.role.android.RoleAdminActivity" android:exported="true"
            android:configChanges="orientation|screenSize|keyboardHidden" android:windowSoftInputMode="adjustResize">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
EOS
cat > $M/src/main/res/values/styles.xml <<EOS
<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="RoleTheme" parent="android:Theme.Material.NoActionBar">
        <item name="android:windowBackground">@android:color/black</item>
        <item name="android:statusBarColor">#17241c</item>
    </style>
</resources>
EOS
# the launcher icon: the Role's own (ROLE_DIR/admin/ic_role.xml, an Android vector), or the base's: the Role's initial
if [ -f "$RD/admin/ic_role.xml" ]; then cp "$RD/admin/ic_role.xml" $M/src/main/res/drawable/ic_role.xml
else cat > $M/src/main/res/drawable/ic_role.xml <<'EOS'
<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">
    <path android:fillColor="#1f6f4a" android:pathData="M0,0h108v108h-108z"/>
    <path android:strokeColor="#ffffff" android:strokeWidth="9" android:strokeLineCap="round" android:strokeLineJoin="round" android:fillColor="#00000000" android:pathData="M34,56l14,14 28,-32"/>
</vector>
EOS
fi
printf '%s -- Admin for Android (%s; %s %s), powered by the FrogNet Living Network\n\nOpen the folder %s in Android Studio (File > Open) and press Run with the phone attached.\nThe app is "%s Admin" (net.frognet.role.%s.admin).\n\nOn the phone: join the Wi-Fi of a node that has %s, then give the node'"'"'s address, the administrator and the\npassword given when %s was first installed (fdf-app install %s --admin USER:PASSWORD). The password is checked\non the phone and is sent nowhere.\n' \
  "$NAME" "$BUILD" "$ROLE" "$RB" "$R" "$NAME" "$ID" "$NAME" "$NAME" "$ROLE" > $P/README.txt
# ---- check: the sources type-check against the Android 14 framework
AA=$RA/build/android-all-14.jar; mkdir -p $RA/build
[ -s $AA ] || curl -sf --retry 6 --retry-all-errors --retry-delay 5 -o $AA https://repo1.maven.org/maven2/org/robolectric/android-all/14-robolectric-10818077/android-all-14-robolectric-10818077.jar
rm -rf $T/classes; mkdir $T/classes
javac --release 17 -Xlint:-options -cp $AA -d $T/classes $(find $M/src/main/java -name '*.java') 2>&1 | grep -v "^Picked up" || true
N=$(find $T/classes -name '*.class' | wc -l); [ -f $T/classes/net/frognet/role/android/RoleAdminActivity.class ] || { echo "studio_project.sh: the sources do not compile (above)"; exit 1; }
Z="$OUT/$NAME-Admin-Android-Studio-${RB}-${BUILD#role-admin-}.zip"; rm -f "$Z"
(cd $T && zip -qr "$Z" "$R")
rm -rf $T
echo "ANDROID STUDIO OK: $Z ($(du -h "$Z" | cut -f1)); $N classes type-check against android-all 14"
