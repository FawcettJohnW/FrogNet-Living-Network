#!/usr/bin/env python3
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
"""
core/attached_subnet.py -- [AN_ATTACHED_SUBNET_V1] what, if anything, is behind a device on this node's LAN.

John Fawcett, 12 Dec 2026: "If I have a FrogNet, say 10.101.101.1, and it has a subnet connected to eth0 at
10.101.101.35, and below that is a subnet 192.143.133.0/24 ... What we need to do is get the parameters of the subnet
and use those to configure the routes for the eth0 network...  ip r r 192.143.133.0/24 dev eth0 via 10.101.101.35  is
the right thing. Is there some way to tell what, if any, DNS or subnet is on an attached device?" And: "The device
attached to the FrogNet must be the egress device, which means that it must be a resolver. If it was depending on the
upstream for that, then the whole thing goes FrogNet."

For each device on the LAN this says three things, each from something observed, never from a guess about the device:

  resolver        it answered a DNS question on port 53 (any answer, a refusal included). A device that is the
                  egress of a subnet is that subnet's resolver; a device that does not answer has nothing behind it
                  that this node is told of.
  dns             "its own": it did not give this node's answer for a name only this node's resolver knows.
                  "the FrogNet": it did. It hands what it cannot answer to this node, so its whole subnet already
                  resolves through the FrogNet.
  subnets         the networks seen arriving FROM it: packets on the LAN device whose sender's hardware address is
                  this device's and whose source address is not on the LAN. A device that hides its subnet (NAT)
                  shows none, and there is nothing to route to: its hosts reach out and are not reached.
                  The prefix is not in a packet. Each source seen is taken as its /24 ("taken as /24" is said).

and, for a device with a subnet, the lines that configure the LAN for it:

  ip route replace <subnet> via <device> dev <LAN device>
  dhcp-option=121,<subnet>,<device>             (dnsmasq: the other hosts on the LAN are given the route)
  server=/<reverse zone>/<device>               (dnsmasq: names of that subnet's addresses are asked of its resolver;
                                                 only when its dns is its own)

  python3 -m core.attached_subnet <LAN device> [--listen SECONDS] [--apply] [--dnsmasq-dir DIR]

--apply runs the `ip route replace` lines. --dnsmasq-dir writes the dnsmasq lines to DIR/attached_subnets.conf; the
caller reloads dnsmasq. Without them it only says. One JSON line a device, then one line "RESULT ...".
Standard library only. Needs root for the listening (a packet socket) and for --apply.
"""
import argparse
import ipaddress
import json
import os
import random
import socket
import struct
import subprocess
import sys
import time

BUILD = "attached-subnet-v1-20261212a"


def sh(argv):
    return subprocess.run(argv, capture_output=True, text=True)


def lan_of(dev):
    """(this node's address on the device, the device's network)."""
    for l in sh(["ip", "-4", "-o", "addr", "show", "dev", dev]).stdout.splitlines():
        w = l.split()
        if "inet" in w:
            i = ipaddress.ip_interface(w[w.index("inet") + 1])
            return str(i.ip), i.network
    raise SystemExit("attached_subnet: %s has no IPv4 address" % dev)


def neighbours(dev, net, me):
    """{address: hardware address} of the devices on the LAN that the kernel has heard from."""
    out = {}
    for l in sh(["ip", "-4", "neigh", "show", "dev", dev]).stdout.splitlines():
        w = l.split()
        if "lladdr" in w and w[-1] not in ("FAILED", "INCOMPLETE"):
            if ipaddress.ip_address(w[0]) in net and w[0] != me:
                out[w[0]] = w[w.index("lladdr") + 1].lower()
    return out


def own_name(me):
    """A name only this node's resolver knows: this node's own, from its hosts file."""
    path = os.environ.get("FROGNET_HOSTS", "/etc/hosts")
    for l in open(path, errors="replace"):
        w = l.split("#", 1)[0].split()
        if len(w) >= 2 and w[0] == me:
            return w[1]
    return None


def dns_ask(server, name, wait_s=1.0):
    """Ask `server` for the A record of `name`. Returns None (no answer), or (rcode, [addresses])."""
    qid = random.randrange(1, 65535)
    q = struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode() for p in name.strip(".").split(".")) + b"\0" + struct.pack("!HH", 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(wait_s)
    try:
        s.sendto(q, (server, 53))
        data, _ = s.recvfrom(4096)
    except OSError:                                         # no answer in time, or the port is closed
        return None
    finally:
        s.close()
    if len(data) < 12 or struct.unpack("!H", data[:2])[0] != qid:
        return None
    flags, qd, an = struct.unpack("!HHH", data[2:8])

    def skip_name(i):
        while i < len(data):
            n = data[i]
            if n == 0:
                return i + 1
            if n & 0xC0 == 0xC0:
                return i + 2
            i += 1 + n
        return i
    i, got = 12, []
    for _ in range(qd):
        i = skip_name(i) + 4
    for _ in range(an):
        i = skip_name(i)
        if i + 10 > len(data):
            break
        rtype, _cls, _ttl, rdlen = struct.unpack("!HHIH", data[i:i + 10])
        i += 10
        if rtype == 1 and rdlen == 4:
            got.append(socket.inet_ntoa(data[i:i + 4]))
        i += rdlen
    return flags & 0x000F, got


def listen(dev, net, macs, seconds):
    """{device address: {source addresses not on the LAN that arrived from that device}}, heard on `dev` in `seconds`."""
    by_mac = {m: ip for ip, m in macs.items()}
    seen = {ip: set() for ip in macs}
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x0800))
    s.bind((dev, 0))
    s.settimeout(0.2)
    t_end = time.time() + seconds
    try:
        while time.time() < t_end:
            try:
                f = s.recv(2048)
            except socket.timeout:
                continue
            if len(f) < 34:
                continue
            mac = ":".join("%02x" % b for b in f[6:12])
            if mac not in by_mac:
                continue
            src = ipaddress.ip_address(f[26:30])
            if src not in net and not src.is_multicast and not src.is_unspecified and not src.is_loopback:
                seen[by_mac[mac]].add(str(src))
    finally:
        s.close()
    return seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dev", help="this node's LAN device (eth0)")
    ap.add_argument("--listen", type=float, default=5.0, help="seconds to listen for what arrives from each device")
    ap.add_argument("--apply", action="store_true", help="run the ip route replace lines")
    ap.add_argument("--dnsmasq-dir", default="", help="write the dnsmasq lines to DIR/attached_subnets.conf")
    a = ap.parse_args()
    me, net = lan_of(a.dev)
    macs = neighbours(a.dev, net, me)
    probe = own_name(me)
    print("[ATTACHED-SUBNET] %s [AN_ATTACHED_SUBNET_V1] %s on %s (%s): %d device(s) heard from; the name only this node's resolver knows: %s; "
          "listening %.0f s" % (BUILD, me, a.dev, net, len(macs), probe, a.listen), flush=True)
    heard = listen(a.dev, net, macs, a.listen) if macs else {}
    dnsmasq, routed = [], 0
    for ip in sorted(macs, key=lambda x: tuple(int(p) for p in x.split("."))):
        any_answer = dns_ask(ip, "attached-subnet-probe.invalid")
        d = {"device": ip, "mac": macs[ip], "resolver": any_answer is not None, "dns": None, "subnets": [], "sources_seen": sorted(heard.get(ip, ())),
             "routes": [], "applied": []}
        if d["resolver"] and probe:
            mine = dns_ask(ip, probe)
            d["dns"] = "the FrogNet" if mine and me in mine[1] else "its own"
        nets = sorted({str(ipaddress.ip_network(s + "/24", strict=False)) for s in d["sources_seen"]})
        d["subnets"] = nets
        d["prefix"] = "taken as /24: a packet does not carry its network's prefix" if nets else None
        if nets and not d["resolver"]:
            d["said"] = "packets from another network arrive from it and it is not a resolver: it is not the egress device of a subnet; no route is made"
        elif nets:
            for n in nets:
                line = ["ip", "route", "replace", n, "via", ip, "dev", a.dev]
                d["routes"].append(" ".join(line))
                dnsmasq.append("dhcp-option=121,%s,%s" % (n, ip))
                if d["dns"] == "its own":
                    o = n.split("/")[0].split(".")
                    dnsmasq.append("server=/%s.%s.%s.in-addr.arpa/%s" % (o[2], o[1], o[0], ip))
                if a.apply:
                    r = sh(line)
                    d["applied"].append("done" if r.returncode == 0 else "FAILED: " + r.stderr.strip())
                    routed += r.returncode == 0
            d["said"] = "the egress device of %s; its hosts' names are resolved by %s" % (", ".join(nets), d["dns"])
        elif d["resolver"]:
            d["said"] = ("a resolver from which nothing of another network arrived in %.0f s: it hides its subnet (NAT) or its hosts were silent; "
                         "there is nothing to route to" % a.listen)
        else:
            d["said"] = "an ordinary host: no resolver, nothing behind it"
        print(json.dumps(d), flush=True)
    if a.dnsmasq_dir:
        path = os.path.join(a.dnsmasq_dir, "attached_subnets.conf")
        with open(path, "w") as f:
            f.write("# written by core/attached_subnet.py (%s); one block a run\n%s\n" % (BUILD, "\n".join(dnsmasq)))
        print("[ATTACHED-SUBNET] %d dnsmasq line(s) written to %s" % (len(dnsmasq), path), flush=True)
    print("RESULT %d device(s), %d route(s) %s" % (len(macs), routed if a.apply else sum(1 for l in dnsmasq if l.startswith("dhcp-option")),
                                                  "applied" if a.apply else "to make (not applied: no --apply)"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
