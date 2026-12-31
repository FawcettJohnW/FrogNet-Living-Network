#!/bin/bash
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
################################################################
# oracle_copied_disk.sh -- [A_COPIED_DISK_IS_A_NEW_NODE_V1] setup_lillypad_v4.bash on a disk copied from another node.
# The whole script runs, in a mount namespace with its own /etc, /opt/fdf/var, /var/lib/frognet-tunnel and /sys: the machine
# is what those say it is. systemctl, nmcli, mysql and the like are stand-ins that write down what they were asked.
# Run as root. Prints PASS or FAIL per check and RESULT.
set -u
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"; SETUP="${SETUP:-$REPO/usr/local/bin/setup_lillypad_v4.bash}"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; FAILS=0
check() { if [ "$1" = 0 ]; then echo "PASS  $2"; else echo "FAIL  $2"; FAILS=$((FAILS+1)); fi; }
mkdir -p $T/stub $T/ulb
for c in systemctl nmcli mysql hostnamectl hostname service pgrep curl php a2enmod a2dismod a2disconf chown; do
  printf '#!/bin/bash\necho "%s $*" >> $CALLS\n[ "%s $1" = "systemctl list-units" ] && echo "fdf-app@worldshepherd.service loaded active running"\nexit 0\n' $c $c > $T/stub/$c; done
printf '#!/bin/bash\ncase "$*" in "-4 -o addr show") echo "2: eth0 inet $(sed -n s/GATEWAY_IP=//p /etc/frognet/gateways.conf 2>/dev/null || echo 10.9.9.1)/24";; *"link show"*) echo "2: eth0: <UP>";; esac\n' > $T/stub/ip
printf '#!/bin/bash\necho "nmcli $*" >> $CALLS\n[ "$1 $2" != "conn show" ]\n' > $T/stub/nmcli     # no profiles here
# (python3 only reads the password from the config here; the one on some machines is in the /usr/local/bin replaced below)
printf '#!/bin/bash\necho x\n' > $T/stub/python3
chmod +x $T/stub/*
cp "$REPO/usr/local/bin/frognet-node-guid.sh" $T/ulb/
echo 'eth0Name=eth0; wiredLanName=eth0' > $T/ulb/mapInterfaces
for c in frognet-netstart frognet-system-tune.sh getEth0Address; do printf '#!/bin/bash\nexit 0\n' > $T/ulb/$c; done; chmod +x $T/ulb/*
OLD=93487f6f3e1a4bb9b8560968704ddafd
disk() {   # a node's disk, as Seattle7's was: no hardware beside its FNID
  rm -rf $T/$1; mkdir -p $T/$1/{etc/frognet,etc/dnsmasq.d,etc/sentinels,etc/NetworkManager,var,tun/x,www,sem}
  cp /etc/passwd /etc/group /etc/hosts $T/$1/etc/; cp -a /etc/alternatives $T/$1/etc/; echo $OLD > $T/$1/etc/fnid
  printf 'NETWORK_NAME=Seattle7\nGATEWAY_IP=10.120.120.1\n' > $T/$1/etc/frognet/gateways.conf
  echo OLDKEY > $T/$1/tun/node_private.key; echo OLDPUB > $T/$1/tun/node_public.key
  for f in inherit.key join.env site.env hub.json facts.json; do echo old > $T/$1/var/$f; done; echo role > $T/$1/var/apps
  echo "define('DB_PASS', 'x');" > $T/$1/www/config.php; echo '{"password": "x"}' > $T/$1/sem/DB_CONFIG.json; }
machine() { rm -rf $T/sys-$1; mkdir -p $T/sys-$1/{net/eth0/device,dmi/id,block}; echo "$3" > $T/sys-$1/net/eth0/address; echo "$2" > $T/sys-$1/dmi/id/product_serial; }
setup() {  # setup <disk> <machine> <args...>     (ANSWER: what is typed at the question; none: no terminal)
  local d=$T/$1 m=$T/sys-$2; shift 2; : > $T/calls
  local run="bash $SETUP $*"
  [ -n "${ANSWER:-}" ] && run="script -qec '$run' /dev/null <<< '$ANSWER'" || run="$run < /dev/null"
  mkdir -p /opt/fdf/var /var/lib/frognet-tunnel /var/www/html /opt/frognet_semantic
  CALLS=$T/calls PATH=$T/stub:$PATH unshare -m bash -c "mount --bind $d/etc /etc; mount --bind $d/var /opt/fdf/var; mount --bind $d/tun /var/lib/frognet-tunnel
    mount --bind $d/www /var/www/html; mount --bind $d/sem /opt/frognet_semantic; mount --bind $m /sys/class; mount --bind $T/ulb /usr/local/bin; $run" > $T/out 2>&1; echo $?; }
id() { cat $T/$1/etc/fnid; }
machine m7 PF0SEVEN1 02:00:00:00:00:07; machine m1 PF0ONE111 02:00:00:00:00:01; machine m7b PF0SEVEN1 02:00:00:00:00:99; machine blank "Default string" 02:00:00:00:00:42

disk a; rc=$(ANSWER=y setup a m1 Seattle1 10.101.101.1)
check $([ $rc = 0 ] && [ "$(id a)" != $OLD ] && [[ "$(id a)" =~ ^[0-9a-f]{32}$ ]]; echo $?) "a copied disk, asked and answered yes: an FNID of its own ($(id a)), rc $rc"
check $([ ! -e $T/a/tun/node_private.key ] && [ ! -e $T/a/var/inherit.key ] && [ ! -e $T/a/var/join.env ] && [ ! -e $T/a/var/facts.json ]; echo $?) "the other node's keys, invitation and facts are gone"
check $([ -e $T/a/var/apps ]; echo $?) "the Roles installed on it are still there"
check $(grep -q "serial:PF0ONE111" $T/a/etc/fnid.machine; echo $?) "this machine's hardware is beside its FNID: $(tr '\n' ' ' < $T/a/etc/fnid.machine)"
s=$(grep -n "systemctl stop fdf-app@worldshepherd\|systemctl stop fdf-client.service" $T/calls | wc -l); r=$(grep -n "systemctl restart fdf-inherit" $T/calls | wc -l)
check $([ $s = 2 ] && [ $r = 1 ]; echo $?) "what announced the old identity was stopped first, and fdf-inherit started to join"
NEW=$(id a); rc=$(setup a m1 Seattle1b 10.101.101.1)
check $([ $rc = 0 ] && [ "$(id a)" = $NEW ]; echo $?) "renamed later on the same machine: the same FNID, nothing asked"
cp -a $T/a $T/c; echo KEY > $T/c/tun/node_private.key; rc=$(setup c m7 SeattleX 10.99.99.1)
check $([ $rc = 0 ] && [ "$(id c)" != $NEW ] && [ ! -e $T/c/tun/node_private.key ]; echo $?) "its disk copied to another machine: seen, with nothing asked, and given an FNID of its own"
check $(grep -q "belongs to another machine" $T/out; echo $?) "and says so: $(grep -m1 -o 'this disk.s identity belongs.*' $T/out | cut -c1-120)"
disk b; rc=$(ANSWER=n setup b m7 Seattle7 10.120.120.1); echo K > $T/b/tun/node_private.key
check $([ $rc = 0 ] && [ "$(id b)" = $OLD ] && [ -e $T/b/var/join.env ]; echo $?) "the original, answered no: its FNID and its place in the region are kept"
rc=$(setup b m7b Seattle7 10.120.120.1)
check $([ $rc = 0 ] && [ "$(id b)" = $OLD ] && [ -e $T/b/tun/node_private.key ]; echo $?) "the original with a new network card: still the same node"
disk e; rc=$(setup e m1 Seattle1 10.101.101.1)
check $([ $rc = 0 ] && [ "$(id e)" = $OLD ] && grep -q "copied-disk" $T/out && [ ! -e $T/e/etc/fnid.machine ]; echo $?) "nobody to ask and no record: kept, and the log says how to say it was a copy"
rc=$(setup e m1 Seattle1 10.101.101.1 --copied-disk)
check $([ $rc = 0 ] && [ "$(id e)" != $OLD ]; echo $?) "--copied-disk: an FNID of its own, nothing asked"
disk f; rc=$(setup f blank SeattleF 10.98.98.1 --own-disk)
check $([ $rc = 0 ] && ! grep -q serial $T/f/etc/fnid.machine && grep -q mac: $T/f/etc/fnid.machine; echo $?) "a board whose serial number is the maker's filler is known by its network card"
[ $FAILS = 0 ] && echo "RESULT PASS" || { echo "RESULT FAIL ($FAILS)"; tail -20 $T/out; }
[ $FAILS = 0 ]
