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
##############################################################
# setup_lillypad_v4.bash - FrogNet node LAN setup (v4)
#
# The LAN side of a node: dnsmasq (the node's /24), hostname, gateways.conf. The identity addresses are
# frognet-netstart's ([NETSTART_OWNS_THE_IDENTITY_V1]): this writes the config and then runs it.
# It writes no tunnel config: the node comes up LAN-only, and a region is
# joined afterwards with fdf-region-join (/opt/fdf/var/join.env).
#
# Usage:
#   sudo bash setup_lillypad_v4.bash <NetworkName> <GatewayIP> [--norestart] [--copied-disk | --own-disk]
#
#   --copied-disk   this disk was copied from another node: this machine gets an identity of its own
#   --own-disk      it was not: the identity on it is this machine's
#   Neither is needed once a machine's identity has its hardware beside it (/etc/fnid.machine): a copy is then seen here.
#   Without that record, and at a terminal, this asks. ([A_COPIED_DISK_IS_A_NEW_NODE_V1])
#
# Example:
#   sudo bash setup_lillypad_v4.bash HardBox 10.101.100.1
##############################################################

# [NO_SET_X_V1] `set -x` traced every command; a trace is where secrets leak
# into logs and terminals. Same rule frognet_reset.sh states in its header: never trace.

log() { echo "[setup_lillypad] $(date '+%H:%M:%S') $*"; }
die() { log "FATAL: $*"; exit 1; }

_POS=()
# [SETUP_LILLYPAD_NORESTART_V1] --norestart: write all config but do NOT bounce
# services or run frognet-netstart (which re-addresses the live interface). Used when the installer calls this over SSH that rides the very
# interface being configured (a LAN-only gateway reached via its wlan0/AP link):
# restarting NetworkManager or flushing the interface drops that SSH mid-install.
# The install reboots at the end and cron @reboot runs frognet-netstart, so
# everything skipped here comes up on that reboot.
NO_RESTART=0
DISK=""          # what the caller says of this disk: copied | own | nothing said
# [SETUP_LILLYPAD_NORESTART_V1] restart wrapper: a no-op under --norestart, since
# the install reboots at the end and every service comes up then. Keeps SSH alive.
svc_restart() {
    if [[ "${NO_RESTART:-0}" -eq 1 ]]; then
        log "  [--norestart] not restarting: $* (applies on reboot)"
    else
        systemctl restart "$@" || log "  FAILED: systemctl restart $* (see journalctl -u $*)"
    fi
}
while [[ $# -gt 0 ]]; do
    case "$1" in
        --norestart) NO_RESTART=1; shift ;;
        --copied-disk) DISK=copied; shift ;;
        --own-disk)    DISK=own; shift ;;
        --)       shift; while [[ $# -gt 0 ]]; do _POS+=("$1"); shift; done ;;
        -*)       die "Unknown option: $1" ;;
        *)        _POS+=("$1"); shift ;;
    esac
done
NETWORK_NAME="${_POS[0]:-}"
GATEWAY_IP="${_POS[1]:-}"

LILLYPAD_BUILD="setup-lillypad-2026-12-31-r22"   # [EVERY_COMPONENT_LOGS_ITS_BUILD_V1]
log "build $LILLYPAD_BUILD"
[[ $EUID -eq 0 ]] || die "Must run as root"
[[ -n "$NETWORK_NAME" ]] || die "Usage: $0 <NetworkName> <GatewayIP>"
[[ -n "$GATEWAY_IP" ]] || die "Usage: $0 <NetworkName> <GatewayIP>"
[[ "$GATEWAY_IP" =~ ^10\.[0-9]+\.[0-9]+\.1$ ]] || die "Gateway IP must be 10.x.x.1 format"

[[ ${#_POS[@]} -le 2 ]] || die "Unexpected argument: ${_POS[2]} (usage: $0 <NetworkName> <GatewayIP> [--norestart] [--copied-disk | --own-disk])"

# ============================================================
# Resolve actual interface name via mapInterfaces
# ============================================================
. /usr/local/bin/mapInterfaces
# [WIRED_LAN_IS_NOT_THE_SERVED_LAN_V1] The wired LAN dev, not eth0Name: in wireless mode eth0Name is the AP radio
# (frognet-netstart's active_interface pin).
ETH0="${wiredLanName:-eth0}"
log "Resolved wired LAN interface: $ETH0 (serving now: ${eth0Name:-none})"
if ip link show "$ETH0" >/dev/null 2>&1; then
    log "Interface $ETH0 is present"
else
    log "WARNING: Interface '$ETH0' does not exist (wired mode cannot come up until it does)."
fi

# Extract subnet info
IP_BASE="${GATEWAY_IP%.*}"
SUBNET="${IP_BASE}.0/24"
ADMIN_IP="${IP_BASE}.2"
DHCP_START="${IP_BASE}.3"
DHCP_END="${IP_BASE}.254"

# ============================================================
# [LILLYPAD_RENAME_TEARDOWN_V1] Capture the PRIOR identity and the SSID that is
# actually on the air NOW, BEFORE any file below overwrites them. On a rename
# (foo -> bar) or an SSID->wired switch we use these to tear down the old
# projected network so we don't leave "foo" broadcasting for a node that no
# longer exists.
#   OLD_NAME  - previous node name (gateways.conf is overwritten in Step 10).
#   OLD_SSID  - SSID hostapd is currently broadcasting (truth of what is live;
#               frognet-netstart writes ssid=<node> into hostapd.conf).
#   PROJ_MODE - on/off from the persisted projection switch; "on" projects an
#               AP when eth0 has no carrier, "off" means wired (no hostapd).
# ============================================================
OLD_NAME=""
[[ -r /etc/frognet/gateways.conf ]] && \
    OLD_NAME="$(grep -E '^NETWORK_NAME=' /etc/frognet/gateways.conf 2>/dev/null \
                | tail -1 | cut -d= -f2- | tr -d '[:space:]')"
OLD_SSID=""
[[ -r /etc/hostapd/hostapd.conf ]] && \
    OLD_SSID="$(grep -E '^ssid=' /etc/hostapd/hostapd.conf 2>/dev/null \
                | tail -1 | cut -d= -f2-)"
PROJ_MODE="on"
if [[ -x /usr/local/bin/frognet-ssid-projection ]]; then
    PROJ_MODE="$(/usr/local/bin/frognet-ssid-projection get 2>/dev/null || echo on)"
fi
log "Identity transition: OLD_NAME='${OLD_NAME:-none}' NEW='${NETWORK_NAME}' OLD_SSID='${OLD_SSID:-none}' projection=${PROJ_MODE}"

log "Configuring FrogNet gateway: $NETWORK_NAME"
log "  Gateway IP: $GATEWAY_IP"
log "  Admin IP:   $ADMIN_IP"
log "  Subnet: $SUBNET"
log "  DHCP range: $DHCP_START - $DHCP_END"

# ============================================================
# Step 0: Is the identity on this disk this machine's?
# ============================================================
# [A_COPIED_DISK_IS_A_NEW_NODE_V1] A disk copied to another machine carries the first one's identity: its FNID
# (/etc/fnid), its WireGuard key and its place in the region. The region holds one member for an FNID, so of the
# machines that share one only the last to write is in it, each puts the others out, and every connection to them ends
# (31 Dec 2026: Seattle7's disk on three machines). The name and address below are not enough.
# /etc/fnid.machine is the hardware the FNID belongs to: the board's serial number and the addresses of the network
# cards that are part of the machine (a USB card moves between machines and is not counted). One of them in common is
# the same machine, so a changed board or card is not a new node, and neither is a new name.
FNID=/etc/fnid
FNID_MACHINE=/etc/fnid.machine
this_machine() {
    local f v d
    for f in /sys/firmware/devicetree/base/serial-number /sys/class/dmi/id/product_serial /sys/class/dmi/id/board_serial; do
        [[ -r "$f" ]] || continue
        v="$(tr -d '\0[:space:]' < "$f")"
        [[ "$v" =~ [1-9A-Za-z] && ${#v} -ge 6 && ! "$v" =~ ^(Default|ToBe|System|None|NotSpec|NotAppl|123456) ]] && echo "serial:$v"
    done
    for d in /sys/class/net/*; do
        [[ -e "$d/device" ]] || continue
        [[ "$(readlink -f "$d/device")" == */usb* ]] && continue
        # the card's own address: ip says it (permaddr) when the address in use is another (a Wi-Fi card given a random one)
        v="$(ip -o link show "${d##*/}" 2>/dev/null | sed -nE 's/.* permaddr ([0-9a-f:]{17}).*/\1/p')"
        [[ -n "$v" ]] || v="$(cat "$d/address")"
        [[ "$v" == 00:00:00:00:00:00 ]] || echo "mac:${v,,}"
    done
}
record_this_machine() {
    [[ -n "$HERE" ]] || { log "  WARNING: this machine shows no serial number and no built-in network card: a copy of its disk cannot be seen"; return; }
    printf '%s\n' "$HERE" > "$FNID_MACHINE" && chmod 0444 "$FNID_MACHINE" || die "cannot write $FNID_MACHINE"
}
HERE="$(this_machine | sort -u)"
if [[ -z "$DISK" && -s "$FNID" && -s "$FNID_MACHINE" && -n "$HERE" ]]; then
    if grep -qxFf <(echo "$HERE") "$FNID_MACHINE"; then DISK=own; else
        DISK=copied; log "Step 0: this disk's identity belongs to another machine ($(tr '\n' ' ' < "$FNID_MACHINE")); this one is $(tr '\n' ' ' <<< "$HERE")"; fi
fi
if [[ -z "$DISK" && -s "$FNID" && "$NO_RESTART" -eq 0 && -t 0 ]]; then
    read -rp "[setup_lillypad] Was this disk copied from another FrogNet node? [y/N] " _ans
    [[ "$_ans" =~ ^[Yy] ]] && DISK=copied || DISK=own
fi
NEW_NODE=0
case "$DISK" in
    copied)
        NEW_NODE=1
        log "Step 0: a copied disk: this machine becomes a node of its own"
        if [[ "$NO_RESTART" -eq 0 ]]; then
            # what announces the old identity stops first. The services of the Roles on it stay installed: joining starts them.
            for u in $(systemctl list-units --all --plain --no-legend 'fdf-app@*.service' 'fdf-client@*.service' 2>/dev/null | awk '{print $1}') \
                     fdf-client.service fdf-facts.service fdf-inherit.service frognet-host.service frognet-tunnel-daemon-v3.service; do
                systemctl cat "$u" >/dev/null 2>&1 || continue
                systemctl stop "$u" || die "systemctl stop $u failed: it would go on announcing the other node's identity"
            done
        fi
        # its keys, and its place in the region (what fdf-leave removes); this machine makes and is given its own
        rm -f /var/lib/frognet-tunnel/node_private.key /var/lib/frognet-tunnel/node_public.key
        rm -rf /opt/fdf/var/ponds /opt/fdf/var/attention
        rm -f /opt/fdf/var/{inherit.key,join.env,site.env,hub.json,login.json,forward,forward.want,facts.json,facts.json.lock} \
              /opt/fdf/var/{system-space.json,system-ram.env,lan-rams.json,lan-ram.perm,lan-ram.perm.daf,lan-ram.log}
        rm -f "$FNID_MACHINE"
        /usr/local/bin/frognet-node-guid.sh regenerate || die "no FNID was made (above)"
        record_this_machine
        log "  FNID: $(cat "$FNID")" ;;
    own)
        [[ -s "$FNID" ]] && record_this_machine
        log "Step 0: this disk's identity is this machine's: FNID $(cat "$FNID" 2>/dev/null || echo none)" ;;
    *)  log "Step 0: not known whether this disk was copied from another node (no $FNID_MACHINE, nobody to ask): its identity is kept."
        log "        If it was: run this again with --copied-disk" ;;
esac

# ============================================================
# Step 1: Stop services that might interfere
# ============================================================
log "Step 1: Stopping interfering services..."
systemctl stop dnsmasq 2>/dev/null || true
kill -9 $(pgrep dnsmasq) 2>/dev/null || true
systemctl stop systemd-resolved 2>/dev/null || true
systemctl disable systemd-resolved 2>/dev/null || true

# Prevent NetworkManager from pushing DNS to (now-dead) systemd-resolved
mkdir -p /etc/NetworkManager/conf.d
cat > /etc/NetworkManager/conf.d/no-resolved.conf << 'NMEOF'
[main]
dns=none
NMEOF
if [[ "${NO_RESTART:-0}" -eq 1 ]]; then
    log "  [--norestart] NOT restarting NetworkManager (would drop the install SSH; applies on reboot)"
else
    systemctl restart NetworkManager 2>/dev/null || true
fi
systemctl stop frognet-transit-boot 2>/dev/null || true

# ============================================================
# Step 1b: Purge stale identity from cloned image
# ============================================================
log "Step 1b: Purging stale config from prior identity..."

# dnsmasq configs
rm -f /etc/dnsmasq.d/opts_only.conf
rm -f /etc/dnsmasq.d/frognet_forwarders_auto.conf
rm -f /etc/dnsmasq.d/frognet_databasehost.conf

# sentinels
rm -f /etc/sentinels/frognet_hosts
rm -f /etc/sentinels/frognet_hosts_out
rm -f /etc/sentinels/frognet_resolv
rm -f /etc/sentinels/frog_resolv.conf
rm -f /etc/sentinels/expected_routes
rm -f /etc/sentinels/transit_upstream_seeds
rm -f /etc/sentinels/mergePending
rm -f /etc/sentinels/runAgain
rm -f /etc/sentinels/forwarded
rm -f /etc/sentinels/new_resolv.conf
rm -f /etc/sentinels/getFrog*

# frognet identity
rm -f /etc/frognet/gateways.conf
rm -f /etc/database_ip

# DHCP leases from prior subnet
rm -f /var/lib/misc/dnsmasq.leases

# resolv.conf - likely symlinked to systemd-resolved stub
rm -f /etc/resolv.conf
echo "nameserver 127.0.0.1" > /etc/resolv.conf

log "Step 1b: Purge complete"

# ============================================================
# Step 1c: Reconcile services for cloned image
# ============================================================
log "Step 1c: Reconciling cloned image to this machine..."

# -- MariaDB: remove provider plugins the clone had but we don't --
if ls /etc/mysql/mariadb.conf.d/provider_*.cnf >/dev/null 2>&1; then
    log "  Removing stale MariaDB provider plugin configs..."
    rm -f /etc/mysql/mariadb.conf.d/provider_*.cnf
fi

# -- MariaDB: ensure slow_query.log path exists --
mkdir -p /var/log/mysql
touch /var/log/mysql/slow_query.log
chown mysql:mysql /var/log/mysql /var/log/mysql/slow_query.log 2>/dev/null || true

# -- MariaDB: start it so we can fix FrogUser --
# [ONE_DB_UNIT_V1] FrogNet installs MariaDB; its unit is mariadb (there is no "mysql" unit to try after it).
systemctl start mariadb || die "systemctl start mariadb failed (journalctl -u mariadb)"
sleep 2

# -- MariaDB: sync FrogUser password from the two credential files --
# [ONE_CREDENTIAL_ONE_SOURCE_V1] config.php and DB_CONFIG.json are the two files that carry the password. They must
# both hold it, hold the SAME one, and neither may still be the build token -- otherwise there is nothing correct to
# sync, and this stops instead of guessing. (It used to take config.php, fall back to DB_CONFIG.json, and sync
# whatever it found: run on a tree laid over a node, it set MariaDB's FrogUser to the literal __FROGNET_DB_PASS__.)
# FrogUser is recreated at localhost, 127.0.0.1 and % -- a TCP connect to 127.0.0.1 matches 'localhost' with
# skip-name-resolve off and '127.0.0.1' with it on (frognet_fix_db.sh); missing one leaves a stale password there.
_PHP_PASS=$(grep -oP "define\('DB_PASS',\s*'\K[^']+" /var/www/html/config.php 2>/dev/null) \
    || die "no DB_PASS in /var/www/html/config.php"
_JSON_PASS=$(python3 -c "import json; print(json.load(open('/opt/frognet_semantic/DB_CONFIG.json'))['password'])") \
    || die "cannot read password from /opt/frognet_semantic/DB_CONFIG.json"
[[ "$_PHP_PASS" == "__FROGNET_DB_PASS__" || "$_JSON_PASS" == "__FROGNET_DB_PASS__" ]] && \
    die "a credential file still holds the build token __FROGNET_DB_PASS__ - put the real password in config.php and DB_CONFIG.json first"
[[ "$_PHP_PASS" == "$_JSON_PASS" ]] || die "config.php and DB_CONFIG.json hold different passwords - make them the same first"
FROG_PASS="$_PHP_PASS"
log "  Syncing FrogUser password from config.php / DB_CONFIG.json..."
mysql -u root <<SQLEOF || die "FrogUser password sync failed (mysql -u root)"
DROP USER IF EXISTS 'FrogUser'@'localhost';
DROP USER IF EXISTS 'FrogUser'@'127.0.0.1';
DROP USER IF EXISTS 'FrogUser'@'%';
CREATE USER 'FrogUser'@'localhost' IDENTIFIED BY '${FROG_PASS}';
CREATE USER 'FrogUser'@'127.0.0.1' IDENTIFIED BY '${FROG_PASS}';
CREATE USER 'FrogUser'@'%' IDENTIFIED BY '${FROG_PASS}';
GRANT ALL ON FrogNet.* TO 'FrogUser'@'localhost';
GRANT ALL ON FrogNet.* TO 'FrogUser'@'127.0.0.1';
GRANT ALL ON FrogNet.* TO 'FrogUser'@'%';
FLUSH PRIVILEGES;
SQLEOF
# Verify both ways in: the socket (localhost) and TCP to 127.0.0.1, which is how api.php and the Python readers connect
mysql -u FrogUser -p"${FROG_PASS}" FrogNet -e "SELECT 1" >/dev/null || die "FrogUser cannot authenticate over the socket after sync"
mysql -h 127.0.0.1 -u FrogUser -p"${FROG_PASS}" FrogNet -e "SELECT 1" >/dev/null || die "FrogUser cannot authenticate over TCP 127.0.0.1 after sync"
log "  FrogUser password sync OK (socket and 127.0.0.1)"

# -- Apache: fix PHP module version mismatch --
INSTALLED_PHP=$(php -r 'echo PHP_MAJOR_VERSION.".".PHP_MINOR_VERSION;' 2>/dev/null)
if [[ -n "$INSTALLED_PHP" ]]; then
    # Disable any PHP modules that don't match installed version
    for mod in /etc/apache2/mods-enabled/php*.load; do
        [[ -f "$mod" ]] || continue
        mod_name=$(basename "$mod" .load)
        if [[ "$mod_name" != "php${INSTALLED_PHP}" ]]; then
            log "  Disabling mismatched Apache module: $mod_name (have PHP $INSTALLED_PHP)"
            a2dismod "$mod_name" 2>/dev/null || true
        fi
    done
    # Enable the correct one
    if [[ -f "/usr/lib/apache2/modules/libphp${INSTALLED_PHP}.so" ]]; then
        a2enmod "php${INSTALLED_PHP}" 2>/dev/null || true
        log "  Enabled Apache module: php${INSTALLED_PHP}"
    else
        log "  WARNING: libphp${INSTALLED_PHP}.so not found - install libapache2-mod-php"
    fi

    # Disable any PHP-FPM configs that don't match installed version
    for fpm_conf in /etc/apache2/conf-enabled/php*-fpm.conf; do
        [[ -f "$fpm_conf" ]] || continue
        fpm_name=$(basename "$fpm_conf" .conf)
        if [[ "$fpm_name" != "php${INSTALLED_PHP}-fpm" ]]; then
            log "  Disabling mismatched FPM config: $fpm_name (have PHP $INSTALLED_PHP)"
            a2disconf "$fpm_name" 2>/dev/null || true
        fi
    done
else
    log "  WARNING: PHP not installed"
fi

svc_restart apache2
svc_restart frognet-proxy frognet-daemon

log "Step 1c: Reconciliation complete"

# ============================================================
# Step 2: Aggressively clean up NetworkManager connections
# ============================================================
log "Step 2: Cleaning up NetworkManager connections..."

# Delete ALL ethernet connections bound to $ETH0 - match by interface-name AND
# active device, not just active device. [ETH0_REAP_BY_IFNAME_V1] In `nmcli -t`
# an INACTIVE connection's DEVICE field is empty (not "--"), so the old
# ":${ETH0}$|:--$" device grep silently missed inactive profiles pinned to eth0
# by connection.interface-name. That left stale duplicates (e.g. a prior
# "Seattle5" at 10.250.250 alongside a new "SeattleFive" at 10.251.251, both
# autoconnect-priority 999 on eth0) racing for eth0 each boot -> the node's
# served /24 flapped between identities. Matching interface-name reaps them all.
for uuid in $(nmcli -t -f UUID,TYPE,connection.interface-name,DEVICE c show 2>/dev/null \
              | awk -F: -v e="$ETH0" '$2=="ethernet" && ($3==e || $4==e){print $1}'); do
    log "  Deleting eth0-bound connection UUID: $uuid"
    nmcli conn del "$uuid" 2>/dev/null || true
done

# Delete ALL connections named $NETWORK_NAME (loop until none remain)
while nmcli conn show "$NETWORK_NAME" >/dev/null 2>&1; do
    log "  Deleting connection named: $NETWORK_NAME"
    nmcli conn del "$NETWORK_NAME" 2>/dev/null || true
    sleep 0.5
done

# ============================================================
# Steps 3-7: (no NetworkManager identity profile)
# ============================================================
# [NETSTART_OWNS_THE_IDENTITY_V1] The gateway and admin addresses are frognet-netstart's, in both modes: wired ->
# on $ETH0, wireless -> on the AP radio with hostapd. It runs at boot (cron @reboot), on every carrier change
# (ifplugd), and at the end of this script. The installer marks $ETH0 NetworkManager-unmanaged, so the ethernet
# profile this used to create here never came up at boot anyway; and its `nmcli dev set $ETH0 managed yes` handed
# whatever $ETH0 resolved to -- the AP radio, in wireless mode -- to NetworkManager, which joined it to a WiFi
# network as a client. Step 2 still deletes the old profiles.

# ============================================================
# Step 8: Configure hostname
# ============================================================
log "Step 8: Setting hostname..."
FQDN="FrogNetHost.${NETWORK_NAME}"
# [SETUP_LILLYPAD_NORESTART_V1] hostnamectl emits a D-Bus signal NM reacts to,
# which can drop the install SSH; use the plain syscall under --norestart (the
# installer's E2 has already set the hostname anyway).
echo "$FQDN" > /etc/hostname
if [[ "${NO_RESTART:-0}" -eq 1 ]]; then
    hostname "$FQDN" 2>/dev/null || true
else
    hostnamectl set-hostname "$FQDN" || die "hostnamectl set-hostname $FQDN failed"
fi

# Update /etc/hosts
if ! grep -q "$FQDN" /etc/hosts 2>/dev/null; then
    echo "$GATEWAY_IP $FQDN FrogNetHost" >> /etc/hosts
fi

# ============================================================
# Step 9: Configure dnsmasq
# ============================================================
log "Step 9: Configuring dnsmasq..."
mkdir -p /etc/dnsmasq.d

cat > /etc/dnsmasq.d/opts_only.conf << EOF
# FrogNet dnsmasq configuration
# Generated by setup_lillypad_v4.bash on $(date)
domain=$NETWORK_NAME
local=/$NETWORK_NAME/
expand-hosts
dhcp-range=${DHCP_START},${DHCP_END},24h
dhcp-option=option:router,$GATEWAY_IP
dhcp-option=option:dns-server,$GATEWAY_IP
dhcp-authoritative
EOF

# [DHCP_SERVED_IF_ONLY_V3] DHCP is served on exactly ONE interface: the device
# PROJECTING THE LAN.  Every other interface is excluded.
#
# Selector, in strict order of authority:
#
#   1. The interface actually carrying GATEWAY_IP (a re-run: netstart placed it
#      before). It is the ONLY signal that reflects where the LAN really is.
#   2. hostapd.conf interface=, ONLY if (1) came back empty -- i.e. the address
#      is not up yet.
#   3. eth0Name from mapInterfaces, wired mode last resort.
#
# Order matters and was learned the hard way.  Keying on hostapd FIRST is wrong:
# on a wired gateway whose radio is present but NO-CARRIER, hostapd.conf names
# wlan0 while the LAN is on eth0 -- that scopes DHCP to a dead interface and the
# node answers nobody.  Keying on GATEWAY_IP alone is also wrong: it resolves to
# empty whenever the address is not up yet, and the old V2 code then wrote NO
# exclusions at all, leaving dnsmasq offering DHCP on every interface including
# somebody else's LAN segment.  Each source covers the other's blind spot.
#
# Nothing here depends on upstreams or Internet reachability -- a node with no
# uplink at all still serves its own LAN and must still scope DHCP to it.
#
# This MUST be written HERE and not left to frognet_fixup.sh: this script
# rm -f's opts_only.conf and rewrites it, so every rename /
# reinstall silently drops the exclusions until fixup happens to run again.
# It is the first scope only: frognet-netstart rescopes DHCP to the dev it puts
# the identity on, every time it runs ([NETSTART_SCOPES_DHCP_V1]), so a mode
# change moves DHCP with the LAN.
SERVED_IF="$(ip -4 -o addr show 2>/dev/null | awk -v g="$GATEWAY_IP" '$4 ~ ("^" g "/") {print $2; exit}')"
if [[ -n "$SERVED_IF" ]]; then
    log "  dnsmasq: LAN device $SERVED_IF resolved from GATEWAY_IP=$GATEWAY_IP"
elif [[ -f /etc/hostapd/hostapd.conf ]]; then
    SERVED_IF="$(awk -F= '/^interface=/{print $2; exit}' /etc/hostapd/hostapd.conf)"
    [[ -n "$SERVED_IF" ]] && log "  dnsmasq: GATEWAY_IP not up; LAN device $SERVED_IF from hostapd.conf"
fi
if [[ -z "$SERVED_IF" ]]; then
    . /usr/local/bin/mapInterfaces 2>/dev/null || true
    SERVED_IF="${eth0Name:-}"
    [[ -n "$SERVED_IF" ]] && log "  dnsmasq: falling back to wired LAN device $SERVED_IF"
fi
if [[ -z "$SERVED_IF" || ! -d "/sys/class/net/$SERVED_IF" ]]; then
    log "FATAL: cannot identify the LAN-projecting interface (hostapd.conf"
    log "       interface=, or eth0).  Refusing to write an unscoped DHCP"
    log "       config -- dnsmasq would answer DHCP on every interface."
    exit 1
fi
log "  dnsmasq: DHCP scoped to $SERVED_IF (LAN-projecting device)"
# [DHCP_EXCLUDE_FUTURE_IFACES_V1] The loop below can only exclude interfaces
# that EXIST right now. Tunnels are created later, by the tunnel daemon (a
# region's hub link) -- so a node that grows a wg iface after this runs serves DHCP
# across that tunnel, handing addresses out of THIS node's LAN pool to hosts on
# the far side of the mesh. The shipped opts_only.conf stops at wg4 for exactly
# this reason: it was written when the node had four tunnels.
#
# So pre-declare the tunnel namespace as well as what is currently up. wg0-wg31
# covers any plausible channel count; naming an interface that does not exist is
# harmless to dnsmasq. frognet0 is the on-link chorus device and never serves.
{
    for _IF in $(ip -o link show 2>/dev/null | awk -F': ' '{print $2}' | cut -d@ -f1); do
        [[ "$_IF" == "lo" || "$_IF" == "$SERVED_IF" ]] && continue
        echo "no-dhcp-interface=$_IF"
    done
    for _N in $(seq 0 31); do
        [[ "wg$_N" == "$SERVED_IF" ]] && continue
        echo "no-dhcp-interface=wg$_N"
    done
    [[ "frognet0" != "$SERVED_IF" ]] && echo "no-dhcp-interface=frognet0"
} | sort -u >> /etc/dnsmasq.d/opts_only.conf

if [[ "${NO_RESTART:-0}" -eq 1 ]]; then log "  [--norestart] not restarting dnsmasq (applies on reboot)"; else systemctl restart dnsmasq 2>/dev/null || service dnsmasq restart 2>/dev/null || true; fi

# ============================================================
# Step 9b: [LILLYPAD_RENAME_TEARDOWN_V1] Reconcile the projected SSID with the
# (possibly new) identity. frognet-netstart derives the broadcast SSID from the
# dnsmasq `domain=` directive, so:
#   - strip stale `domain=` from every OTHER dnsmasq conf, leaving opts_only.conf
#     (just written with the new name) the single source - otherwise get_node_name
#     can latch an old name and keep projecting it;
#   - on a rename, drop the OLD-name AP and the OLD NM wifi profile, then re-apply
#     projection so hostapd comes up with the NEW SSID;
#   - on a switch to wired (projection off), shut hostapd down so the old AP
#     stops broadcasting. ("If we switch from SSID to LAN mode, shut down hostapd.")
# ============================================================
log "Step 9b: Reconciling projected SSID (mode=${PROJ_MODE}, old='${OLD_NAME:-none}')..."

# Single source of truth for the node name: only opts_only.conf carries domain=.
for f in /etc/dnsmasq.d/*.conf; do
    [[ -e "$f" ]] || continue
    [[ "$f" == /etc/dnsmasq.d/opts_only.conf ]] && continue
    if grep -qE '^[[:space:]]*domain=' "$f" 2>/dev/null; then
        log "  Stripping stale domain= from $f"
        sed -i -E '/^[[:space:]]*domain=/d' "$f"
    fi
done

# Delete a stale NM wifi profile left from the old identity (by connection id or
# by SSID). Scoped to the OLD name/SSID so the current uplink is never touched.
_del_wifi_profile() {
    local want="$1"
    [[ -n "$want" ]] || return 0
    local id
    while IFS=: read -r id ctype; do
        [[ "$ctype" == "802-11-wireless" || "$ctype" == "wifi" ]] || continue
        local ssid
        ssid="$(nmcli -t -g 802-11-wireless.ssid connection show "$id" 2>/dev/null)"
        if [[ "$id" == "$want" || "$ssid" == "$want" ]]; then
            log "  Deleting stale wifi profile id='$id' ssid='${ssid:-?}' (old=$want)"
            nmcli conn del "$id" 2>/dev/null || true
        fi
    done < <(nmcli -t -f NAME,TYPE connection show 2>/dev/null)
}

if [[ "$PROJ_MODE" == "off" ]]; then
    # Wired mode: drop the projected AP entirely. frognet-ssid-projection off
    # runs netstart to drop the AP cleanly, then stops+masks hostapd.
    if [[ -x /usr/local/bin/frognet-ssid-projection ]]; then
        log "  Projection OFF -> dropping AP via frognet-ssid-projection off"
        /usr/local/bin/frognet-ssid-projection off >/dev/null 2>&1 || true
    else
        systemctl stop hostapd 2>/dev/null || true
        systemctl mask hostapd 2>/dev/null || true
    fi
    _del_wifi_profile "$OLD_NAME"
    _del_wifi_profile "$OLD_SSID"
elif [[ -n "$OLD_NAME" && "$OLD_NAME" != "$NETWORK_NAME" ]]; then
    # Rename while projecting: stop the old-SSID AP, remove the old profile,
    # then re-apply projection so hostapd rebuilds with the new node name.
    log "  Rename '$OLD_NAME' -> '$NETWORK_NAME' while projecting: cycling AP"
    systemctl stop hostapd 2>/dev/null || true
    _del_wifi_profile "$OLD_NAME"
    [[ "$OLD_SSID" != "$NETWORK_NAME" ]] && _del_wifi_profile "$OLD_SSID"
    if [[ -x /usr/local/bin/frognet-ssid-projection ]]; then
        /usr/local/bin/frognet-ssid-projection on >/dev/null 2>&1 || true
    fi
fi

# ============================================================
# Step 10: Create FrogNet config files
# ============================================================
log "Step 10: Creating config files..."
mkdir -p /etc/frognet /etc/sentinels

cat > /etc/frognet/gateways.conf << EOF
# FrogNet gateway configuration
# Generated by setup_lillypad_v4.bash on $(date)
NETWORK_NAME=$NETWORK_NAME
GATEWAY_IP=$GATEWAY_IP
ADMIN_IP=$ADMIN_IP
GW1=$GATEWAY_IP
GW2=0.0.0.0
EOF

echo "$GATEWAY_IP" > /etc/database_ip
echo "nameserver $GATEWAY_IP" > /etc/sentinels/frog_resolv.conf

# ============================================================
# Step 11: The identity, now: frognet-netstart
# ============================================================
# [NETSTART_OWNS_THE_IDENTITY_V1] netstart reads the dhcp-range and domain= written in Step 9, decides the mode
# (carrier, SSID_PROJECTION), puts the .1/.2 on the LAN dev, rescopes DHCP to it and restarts dnsmasq.
# The boot-time fixup unit was a second owner of the same addresses and is gone (frognet_prune_removed.sh).
if [[ "${NO_RESTART:-0}" -eq 1 ]]; then
    log "Step 11: [--norestart] frognet-netstart not run now (cron @reboot runs it)"
else
    log "Step 11: frognet-netstart..."
    /usr/local/bin/frognet-netstart || die "frognet-netstart failed (journalctl -t frognet-netstart)"
    have_gw=$(ip -4 -o addr show 2>/dev/null | awk -v g="$GATEWAY_IP" '$4 ~ ("^" g "/") {print $2; exit}')
    [[ -n "$have_gw" ]] || die "frognet-netstart ran but no interface holds $GATEWAY_IP"
    log "  $GATEWAY_IP is on $have_gw"
fi

# ============================================================
# Step 12: Update transit boot to skip eth0
# ============================================================
log "Step 12: Configuring transit to skip $ETH0..."

# Create exclusion file
echo "$ETH0" > /etc/frognet/transit_exclude_interfaces

# ============================================================
# Step 12b: System tuning (kernel, queueing, MariaDB, Apache, limits)
# ============================================================
# [FQ_CODEL_EVERYWHERE_V1] frognet-system-tune.sh sets fq_codel on every interface (and the rest of the node's
# tuning) before the restarts below pick up what it writes. Under --norestart it is left to the installer, which runs it
# in phase F7, because resetting an interface's queue here would touch the link the installer's SSH rides.
TUNE=/usr/local/bin/frognet-system-tune.sh
if [[ "${NO_RESTART:-0}" -eq 1 ]]; then
    log "Step 12b: [--norestart] system tuning left to the installer (phase F7)"
else
    log "Step 12b: System tuning..."
    [[ -x "$TUNE" ]] || die "$TUNE not found: it is part of the FrogNet tree; install the tree first"
    bash "$TUNE" || log "  FAILED: $TUNE (above); the node runs untuned until it is run again"
fi

# ============================================================
# Step 13: Restart services
# ============================================================
log "Step 13: Restarting services..."
svc_restart mariadb
svc_restart apache2
svc_restart dnsmasq
svc_restart frognet-proxy
svc_restart frognet-daemon
systemctl start frognet-transit-boot 2>/dev/null || true
if [[ "$NEW_NODE" -eq 1 ]]; then
    # [A_COPIED_DISK_IS_A_NEW_NODE_V1] fdf-inherit asks the node this one is connected to, and joins its region with a
    # key of its own ([INHERITED_ADMISSION_V1]). Off a region the store's elector runs; joining turns it off again.
    systemctl cat frognet-dbhost-elect.timer >/dev/null 2>&1 && systemctl enable --now frognet-dbhost-elect.timer
    for u in frognet-tunnel-daemon-v3 frognet-host fdf-inherit; do
        systemctl cat "$u" >/dev/null 2>&1 && svc_restart "$u"
    done
    log "This node is new to the region. It joins on the word of the node it is connected to: journalctl -u fdf-inherit -f"
    log "  Not connected to one: /opt/fdf/bin/fdf-invite $NETWORK_NAME on the region's machine, then fdf-region-join <its line> here"
fi

# ============================================================
# Final verification
# ============================================================
log ""
log "============================================"
log "Setup complete!"
log ""
log "Identity:"
ip -4 -o addr show 2>/dev/null | awk -v g="${IP_BASE}." 'index($4, g) == 1 {print "  " $2 " " $4}'
log ""
log "getEth0Address returns: $(/usr/local/bin/getEth0Address 2>&1 || echo "FAILED (rc=$?)")"
log ""
log "Service health:"
for svc in mariadb apache2 dnsmasq frognet-proxy frognet-daemon; do
    status=$(systemctl is-active "$svc" 2>/dev/null || echo "not found")
    log "  $svc: $status"
done
log ""
log "FrogUser auth:"
# [NO_HARDCODED_CREDENTIAL_V1] This defaulted to a live pond password when
# FROG_PASS was unset. A health check is not a place to keep a credential, and a
# default that happens to work hides the fact that nothing supplied one. Read it
# from the file that owns it, and say so plainly when it is not there.
_FROG_PASS="${FROG_PASS:-}"
if [ -z "$_FROG_PASS" ] && [ -r /var/www/html/config.php ]; then
    _FROG_PASS="$(sed -nE "s/.*define\('DB_PASS', *'([^']*)'.*/\1/p" /var/www/html/config.php | head -1)"
fi
if [ -z "$_FROG_PASS" ] || [ "$_FROG_PASS" = "__FROGNET_DB_PASS__" ]; then
    log "  SKIPPED - no DB password available (set FROG_PASS, or check that phase C1b injected /var/www/html/config.php)"
elif mysql -u FrogUser -p"$_FROG_PASS" FrogNet -e "SELECT 1" >/dev/null 2>&1; then
    log "  OK"
else
    log "  FAILED - check credentials"
fi
log ""
log "frognet_echo:"
ECHO_RESULT=$(curl -fsS --max-time 5 http://127.0.0.1/frognet_echo.php 2>&1) || true
log "  ${ECHO_RESULT:-FAILED}"
log "============================================"
