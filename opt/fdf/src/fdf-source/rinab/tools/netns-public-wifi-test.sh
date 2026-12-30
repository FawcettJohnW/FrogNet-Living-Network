#!/bin/bash
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
################################################################
# netns-public-wifi-test.sh -- [A_DEVICE_FROM_ANY_NETWORK_V1] a phone or a laptop on a cafe's Wi-Fi, and then on cellular.
# The device's member and packet engine are the ones the Android app and the Windows bridge run (Kotlin, fdf-tun), on the
# JVM; the region host, its hub and its door are the real programs.
#   A    198.18.0.1  the region host on the Internet. Its firewall lets in one UDP port and nothing else.
#   cafe 198.18.0.10 a router doing NAT for 10.0.0.0/24 (a cafe that uses the same 10.x addresses the region does)
#   cell 198.18.0.20 a carrier's NAT for 100.64.7.0/24
#   home 198.18.0.30 a home router doing NAT for 192.168.1.0/24
#   h    a machine behind home, serving a web page at its address in the region
#   s    another customer in the cafe, recording what is on its Wi-Fi
#   q    the device: on the cafe's Wi-Fi, then on cellular
# Checks:
#   1  from the cafe, no TCP port of the region host answers
#   2  h, behind its home router, and q, behind the cafe's, both log in; no port was opened on either router
#   3  q reads h's page through the region
#   4  what s recorded: only UDP to the region host (and the device's kernel turning away a late sealed packet), with none
#      of the page's or the request's words in it
#   5  s cannot reach h or q's address in the region
#   6  q's Wi-Fi goes away and cellular comes up: q reads h's page again, with nothing typed; how long it took
#   7  a cafe that blocks UDP: a device there does not join, and says so
#   8  q is stolen: the administrator revokes it. It reaches nothing, and logging in again is refused; h goes on
#   9  DEVICES more devices (8) walk into the cafe and log in at the same moment: every one is in, how long the last took
#      [A_KNOCK_BEGINS_WITH_ITS_OWN_HANDSHAKE_V1]
# Needs root, ip, wg, wireguard-go, python3, curl, iptables, tcpdump, java, the built fdf-member-kt and fdf-tun.
#   usage: tools/netns-public-wifi-test.sh [RINAB_DIR]   KT_MEMBER=<fdf-member-kt launcher> FDF_TUN=<fdf-tun-x86_64>
H=$(cd "$(dirname "$0")/.." && pwd); [ -n "$1" ] && H=$1
B=$H/build/static; PK=${PKG_FDF:-$H/../fdf}; FDFPY=$PK/lib/python
T=${T:-/tmp/claude-0/netns-publicwifi}; rm -rf $T; mkdir -p $T/bin
AND=$H/../../frognet-android; KT=${KT_MEMBER:-$AND/member-cli/build/install/fdf-member-kt/bin/fdf-member-kt}; FT=${FDF_TUN:-$AND/tun/out/fdf-tun-$(uname -m)}
[ -x "$KT" ] && [ -x "$FT" ] || { echo "FAIL  setup: $KT or $FT missing (build member-cli: gradle -Pfdf.jvmOnly=true :member-cli:installDist)"; exit 1; }
API=/FawcettInnovations.RINA.ram_interface.php; HA=10.253.253.254; RAM=$HA:8840
FAILS=0; check() { if [ "$1" = 0 ]; then echo "PASS  $2"; else echo "FAIL  $2"; FAILS=$((FAILS+1)); fi; }
DEVICES=${DEVICES:-8}; NODES="A cafe cell home h s q $(seq -f d%g $DEVICES | xargs)"
cleanup() { [ -f $T/svc.pids ] && kill $(cat $T/svc.pids) 2>/dev/null; rm -f $T/svc.pids
            for n in $NODES; do for k in $(seq 50); do p=$(ip netns pids $n 2>/dev/null); [ -z "$p" ] && break; echo $p | xargs -r kill -9 2>/dev/null; sleep 0.1; done
              ip netns del $n 2>/dev/null; done
            for n in $NODES; do ip link del v-$n-b 2>/dev/null; done; for x in v-A v-cafe cafe0 v-cell cell0 v-home home0 v-h v-s wifi0 cell0q $(seq -f v-d%g $DEVICES); do ip link del $x-b 2>/dev/null; done
            for x in br-inet br-cafe br-cell br-home; do ip link del $x 2>/dev/null; done; }
trap cleanup EXIT; cleanup
WGGO=$(command -v wireguard-go || ls $H/build/wg/wireguard-go-$(uname -m) 2>/dev/null)
[ -x "$WGGO" ] || { echo "FAIL  setup: wireguard-go not found"; exit 1; }
cp $B/fdf-events $B/fdf-client $B/fdf-ram $T/bin/ 2>/dev/null; [ -x $T/bin/fdf-ram ] || cp $H/build/bin/fdf-ram-static $T/bin/fdf-ram
cp $PK/bin/fdf-hub $PK/bin/fdf-org $PK/bin/fdf-login $T/bin/; cp "$WGGO" $T/bin/wireguard-go
export PATH=$T/bin:$PATH FDF_PY=$FDFPY
ip link add br-inet type bridge && ip link set br-inet up || { echo "FAIL  setup: br-inet exists from an earlier run"; exit 1; }
for x in cafe cell home; do ip link add br-$x type bridge; ip link set br-$x up; done
for n in $NODES; do ip netns add $n; ip netns exec $n ip link set lo up; done
port() { local n=$1 ifn=$2 br=$3 addr=$4; ip link add $ifn type veth peer name $ifn-b; ip link set $ifn netns $n; ip link set $ifn-b master $br up; ip netns exec $n ip addr add $addr dev $ifn; ip netns exec $n ip link set $ifn up; }
port A v-A br-inet 198.18.0.1/24
port cafe v-cafe br-inet 198.18.0.10/24; port cafe cafe0 br-cafe 10.0.0.1/24
port cell v-cell br-inet 198.18.0.20/24; port cell cell0 br-cell 100.64.7.1/24
port home v-home br-inet 198.18.0.30/24; port home home0 br-home 192.168.1.1/24
for r in cafe cell home; do ip netns exec $r sysctl -q -w net.ipv4.ip_forward=1; ip netns exec $r iptables -t nat -A POSTROUTING -o v-$r -j MASQUERADE
  ip netns exec $r iptables -P FORWARD DROP; ip netns exec $r iptables -A FORWARD -i ${r}0 -j ACCEPT; ip netns exec $r iptables -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT; done
port h v-h br-home 192.168.1.2/24; ip netns exec h ip route add default via 192.168.1.1
port s v-s br-cafe 10.0.0.66/24; ip netns exec s ip route add default via 10.0.0.1
port q wifi0 br-cafe 10.0.0.23/24; ip netns exec q ip route add default via 10.0.0.1
ip netns exec A iptables -A INPUT -i v-A -p udp --dport 51820 -j ACCEPT; ip netns exec A iptables -A INPUT -i v-A -j DROP
NS() { local n=$1; shift; ip netns exec $n "$@"; }
svc() { local log=$1; shift; ( while :; do "$@" >> $log 2>&1; echo "[svc] $(date +%T) ended rc=$?; restart in 2 s" >> $log; sleep 2; done ) & echo $! >> $T/svc.pids; }
mkdir -p /run/wireguard
ORG() { local n=$1; shift; NS $n sh -c "mount --bind $T/$n/run-wg /run/wireguard && exec env FDF_HUB_ENV=$T/$n/hub.env FDF_ADMITTED=$T/$n/admitted FDF_SITE_KEYS=$T/$n FDF_BIN=$T/bin python3 $T/bin/fdf-org \"\$@\"" sh "$@"; }
n=A; mkdir -p $T/$n/admitted $T/$n/run-wg; PUB=198.18.0.1
KEY=$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n'); printf '%s\n' "$KEY" > $T/$n/site-key-D; chmod 600 $T/$n/site-key-D
printf 'RINA_RAM=%s\nFDF_AREA=D\nFDF_HUB_NAME=hub%s\nFDF_ENDPOINT=%s:51820\nFDF_LISTEN=51820\nFDF_IFACE=wg-D\n' $RAM $n $PUB > $T/$n/hub.env; echo "FDF_FACTS=$T/$n/facts.json" >> $T/$n/hub.env   # [HUB_SAYS_ITS_PEERS_V1] the door answers once the hub holds the peer
NS $n sh -c "mount --bind $T/$n/run-wg /run/wireguard && exec env FDF_WG_IMPL=wireguard-go python3 $T/bin/fdf-hub --area D --iface wg-D --endpoint $PUB:51820 --listen 51820 --key $T/$n/wg.key --iface-only" > $T/$n/iface.log 2>&1
NS $n env RINA_REGION_FILE=$T/$n/area.perm RINA_NET_CONFIG=$T/$n/none $T/bin/fdf-ram --listen $RAM --api $API >> $T/$n/host.log 2>&1 &
for i in $(seq 100); do NS $n curl -s -m 1 -X POST -d '{"op":"version"}' "http://$RAM$API?op=rina" > /dev/null && break; sleep 0.05; done
NS $n curl -s -X POST -d "{\"op\":\"map_site\",\"name\":\"D\",\"key\":\"$KEY\"}" "http://$RAM$API?op=rina" > /dev/null
NS $n sysctl -q -w net.ipv4.ip_forward=1
svc $T/$n/hub.log ip netns exec $n sh -c "mount --bind $T/$n/run-wg /run/wireguard && exec env RINA_RAM=$RAM FDF_BIN=$T/bin FDF_WG_IMPL=wireguard-go python3 $T/bin/fdf-hub --area D --iface wg-D --endpoint $PUB:51820 --name hub$n --key $T/$n/wg.key --listen 51820 --facts $T/$n/facts.json --admitted $T/$n/admitted"
for i in $(seq 100); do grep -q "start (adopt)" $T/$n/hub.log && break; sleep 0.05; done
# [ADMISSION_WITH_THE_HUB_V1] nothing run by hand where the hub is: its fdf-org (which the hub's unit wants) makes the key,
# the generic credential and the door, and writes where the hub is
svc $T/A/org.log ip netns exec A sh -c "mount --bind $T/A/run-wg /run/wireguard && exec env FDF_HUB_ENV=$T/A/hub.env FDF_ADMITTED=$T/A/admitted FDF_SITE_KEYS=$T/A FDF_PY=$FDFPY FDF_BIN=$T/bin python3 -u $T/bin/fdf-org serve"
for i in $(seq 100); do grep -q "hub row written" $T/A/org.log && break; sleep 0.1; done
mkdir -p $T/elsewhere
RMT() { NS A env FDF_HUB_ROOT=$T/elsewhere RINA_RAM=$RAM FDF_PY=$FDFPY python3 $T/bin/fdf-org "$@"; }
RMT level Team --password --reach open > $T/rmt.out 2>&1; echo pw1 | ORG A user Team q >> $T/A/org.out 2>&1; echo pw2 | ORG A user Team h >> $T/A/org.out 2>&1
for i in $(seq 100); do [ "$(grep -c 'listening on' $T/A/org.log)" -ge 2 ] && break; sleep 0.1; done
L=$(RMT line Team 2>>$T/rmt.err); [ -n "$L" ] || { echo "FAIL  setup: no join line: $(tail -2 $T/rmt.err $T/rmt.out | tr '\n' ' ')"; exit 1; }
now() { date +%s%3N; }
dev() { local n=$1 u=$2 log=$3; mkdir -p $T/$n; [ -s $T/$n/facts.json ] || printf '{"name":"%s","guid":"g-%s"}\n' $n $n > $T/$n/facts.json
  NS $n ip link show fdf-$n >/dev/null 2>&1 || { NS $n wireguard-go fdf-$n >/dev/null 2>&1; for j in $(seq 100); do NS $n wg show fdf-$n >/dev/null 2>&1 && break; sleep 0.05; done; }
  # joined again when its session ends, as the app's service does
  ( while :; do echo "$u" | ip netns exec $n env FDF_TUN_BIN=$FT FDF_TUN_NAME=fdft-$n FDF_KEY_FILE=$T/$n/wg.key FDF_FACTS=$T/$n/facts.json FDF_DEVICE_ID=dev-$n FDF_LEAF_WG=fdf-$n FDF_ASSERT_SEC=5 "$KT" admit "$L" >> $log 2>&1; echo "[dev] ended" >> $log; sleep 1; done ) & echo $! >> $T/svc.pids; }
joined() { local log=$1; for i in $(seq 160); do grep -q "joined the region at" $log && return 0; sleep 0.25; done; return 1; }
edge() { grep -o 'ADMITTED as [^:]*: invitation: .*' $1 | tail -1 | grep -o 'edge [0-9.]*' | head -1 | awk '{print $2}'; }
# 1
OPEN=$(NS s python3 - <<'PY'
import socket
got=[]
for p in list(range(1,1025))+[3306,8080,8800,8840,8994,9009,51820,51888]:
    s=socket.socket(); s.settimeout(0.02)
    try: s.connect(("198.18.0.1",p)); got.append(p)
    except OSError: pass
    s.close()
print(got)
PY
)
check $([ "$OPEN" = "[]" ] && echo 0 || echo 1) "1 from the cafe, none of 1,032 TCP ports of the region host answers ($OPEN)"
# 2
NS s tcpdump -i v-s -w $T/cafe.pcap -U ip >/dev/null 2>&1 & sleep 0.5
ip link set br-cafe type bridge ageing_time 0           # an open Wi-Fi: every customer's radio hears every frame
dev h "h pw2" $T/h.log; T0=$(now); dev q "q pw1" $T/q.log; joined $T/h.log; JH=$?; joined $T/q.log; JQ=$?; T1=$(now); EH=$(edge $T/h.log); EQ=$(edge $T/q.log)
check $([ $JH = 0 ] && [ $JQ = 0 ] && [ -n "$EH" ] && [ -n "$EQ" ] && [ "$(NS cafe iptables -t nat -S | grep -c DNAT)$(NS home iptables -t nat -S | grep -c DNAT)" = 00 ] && echo 0 || echo 1) "2 h behind its home router is $EH in the region; q on the cafe's Wi-Fi (10.0.0.23) is $EQ, $((T1-T0)) ms from starting; no port opened on either router"
# 3
mkdir -p $T/www; echo "the pump is at forty percent" > $T/www/plant.txt; NS h sh -c "cd $T/www && exec python3 -m http.server 8088 --bind $EH" > $T/www.log 2>&1 & sleep 1
get() { NS q curl -s -m ${1:-3} "http://$EH:8088/plant.txt?asked=confidential"; }
for i in $(seq 40); do R=$(get); [ -n "$R" ] && break; sleep 0.25; done
check $([ "$R" = "the pump is at forty percent" ] && echo 0 || echo 1) "3 q reads h's page through the region: '$R'"
# 4
sleep 0.5; CAP=$(NS s tcpdump -nn -r $T/cafe.pcap src 10.0.0.23 or dst 10.0.0.23 2>/dev/null); N=$(echo "$CAP" | grep -c .); OTHER=$(echo "$CAP" | grep -v 'ICMP 10.0.0.23 udp port [0-9]* unreachable' | grep -vc '198.18.0.1.51820.*UDP\|UDP.*198.18.0.1.51820')   # the device's kernel answers a packet that comes after its tunnel closed; what that quotes is the sealed packet
WORDS=$(grep -a -c 'pump\|confidential\|plant.txt' $T/cafe.pcap)
check $([ "$N" -gt 20 ] && [ "$OTHER" = 0 ] && [ "$WORDS" = 0 ] && echo 0 || echo 1) "4 the customer beside it recorded $N of q's packets: $OTHER of them anything but UDP to the region host's one port, $WORDS with a word of the page or the request"
# 5
check $(! NS s curl -s -m 2 "http://$EH:8088/plant.txt" >/dev/null && ! NS s ping -c1 -W1 $EQ >/dev/null 2>&1 && echo 0 || echo 1) "5 that customer cannot reach h ($EH) or q's address in the region ($EQ)"
# 6
port q cell0q br-cell 100.64.7.9/24; J0=$(grep -c "joined the region at" $T/q.log)
T0=$(now); NS q ip link set wifi0 down; NS q ip route replace default via 100.64.7.1
R=; for i in $(seq 240); do R=$(get 1); [ "$R" = "the pump is at forty percent" ] && break; sleep 0.1; done; T1=$(now); J1=$(grep -c "joined the region at" $T/q.log); EQ2=$(edge $T/q.log)
SEEN=$(NS A sh -c "mount --bind $T/A/run-wg /run/wireguard && wg show wg-D endpoints" | grep -c '198.18.0.20')      # the hub now answers it at the carrier's address
check $([ "$R" = "the pump is at forty percent" ] && [ "$SEEN" -ge 1 ] && [ "$EQ2" = "$EQ" ] && echo 0 || echo 1) "6 Wi-Fi gone, cellular up (100.64.7.9 behind the carrier's NAT): q reads the page again after $((T1-T0)) ms, the same address $EQ2, nothing typed (joined $J0 time(s) before, $((J1-J0)) since)"
# 7
NS cafe iptables -I FORWARD 1 -i cafe0 -p udp ! --dport 53 -j DROP; T7=$T/q2; mkdir -p $T7; NS s wireguard-go fdf-s >/dev/null 2>&1; sleep 0.5; printf '{"name":"s2","guid":"g-s2"}\n' > $T7/facts.json
echo "q pw1" | timeout 40 ip netns exec s env FDF_TUN_BIN=$FT FDF_TUN_NAME=fdft-s FDF_KEY_FILE=$T7/wg.key FDF_FACTS=$T7/facts.json FDF_DEVICE_ID=dev-s2 FDF_LEAF_WG=fdf-s "$KT" admit "$L" > $T7/log 2>&1; RC=$?
check $([ $RC != 0 ] && ! grep -q "joined the region" $T7/log && grep -q "LOGIN FAILED\|NOT admitted" $T7/log && echo 0 || echo 1) "7 a cafe that blocks UDP: the device does not join (exit $RC) and says: $(grep -o 'LOGIN FAILED.*\|NOT admitted.*' $T7/log | head -1 | cut -c1-170)"
# 8
NM=$(grep -o 'ADMITTED as [^:]*' $T/q.log | tail -1 | awk '{print $3}'); T0=$(now); ORG A revoke $NM > $T/revoke.out 2>&1
for i in $(seq 60); do R=$(get 1); [ -z "$R" ] && break; sleep 0.1; done; T1=$(now); sleep 8; R=$(get 2); H=$(NS A curl -s -m 3 "http://$EH:8088/plant.txt")
check $([ -n "$NM" ] && [ -z "$R" ] && [ "$H" = "the pump is at forty percent" ] && grep -q "revoked: refused" $T/A/org.log && echo 0 || echo 1) "8 q is stolen and revoked ($NM): cut off after $((T1-T0)) ms; it tried to log in again and was refused: $(grep -o 'DOOR: .*revoked: refused' $T/A/org.log | tail -1); h still answers"
# 9
NS cafe iptables -D FORWARD -i cafe0 -p udp ! --dport 53 -j DROP
for k in $(seq $DEVICES); do port d$k v-d$k br-cafe 10.0.0.$((100+k))/24; NS d$k ip route add default via 10.0.0.1; mkdir -p $T/d$k; NS d$k wireguard-go fdf-d$k >/dev/null 2>&1; done; sleep 1
for k in $(seq $DEVICES); do dev d$k "h pw2" $T/d$k.log; done; T0=$(now); IN=0; for k in $(seq $DEVICES); do joined $T/d$k.log && IN=$((IN+1)); done; T1=$(now)
AGAIN=$(cat $T/d*.log | grep -c 'asking again'); FAILED=$(cat $T/d*.log | grep -c 'LOGIN FAILED'); EDGES=$(for k in $(seq $DEVICES); do edge $T/d$k.log; done | sort -u | grep -c .)
check $([ $IN = $DEVICES ] && [ $EDGES = $DEVICES ] && [ $FAILED = 0 ] && echo 0 || echo 1) "9 $DEVICES devices logged in at the same moment: $IN of $DEVICES are in, $EDGES addresses, the last after $((T1-T0)) ms; asked again $AGAIN time(s), a login given up $FAILED time(s)"
echo "--- q"; grep -E "ADMITTED|joined the region|ended|LOGIN|refused|REFUSED|session" $T/q.log | cut -c1-200 | sed 's/^/    /' | tail -14
[ $FAILS = 0 ] && echo "RESULT PASS" || echo "RESULT FAIL: $FAILS"
exit $FAILS
