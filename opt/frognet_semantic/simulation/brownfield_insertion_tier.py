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
brownfield_insertion_tier.py -- [BROWNFIELD_INSERTION_V1] two ordinary TCP subnets, each behind a FrogNet node.

John Fawcett, 12 Dec 2026: "I want you to set up a simulator run for brownfield insertion. Specifically, I want a
pair of standard TCP subnets whose egresses feed into FrogNet nodes that are bridged to each other, and I want to be
sure that the hosts on one subnet can route to the hosts on the other subnet through the FrogNet." "For now, we will
just trap the port 80 traffic, but I will want to extend that to all ports."

What is built, all on a real kernel (network namespaces), with nothing about a node stood in for:

  the FrogNet nodes   the machines of simulation/wire_between_machines_tier.py, unchanged: each a namespace with its
                      own address, hosts file, database, api.php on 8080, the node's own daemon (daemon_main.py, 9009)
                      and proxy (proxy_main, 80), brought up and merged as that tier does it (the simulator's merge,
                      frognet_sim.discover_routes, gives each node its routes and its hosts block). The topology is one
                      of the simulator's own with a hardware baseline (default topo_pair: two nodes, each serving its
                      own /24, joined by a peering LAN).
  the two subnets     the served /24 of two of those nodes (--sites; default the first and the last). Each is a
                      bridge with the node's LAN device on it and --hosts ordinary hosts.
  an ordinary host    a namespace with one device, an address in the subnet and a default route to the node's .1,
                      which is what the node's DHCP gives a device on its LAN. It runs NO FrogNet code: a plain HTTP
                      server on port 80 and on port 8081 (this file, --origin: standard library only), and a plain
                      HTTP client (--client).
  the trap            the one rule etc/setup_iptables adds for a node's LAN, on each of the two nodes:
                        nat PREROUTING -i <LAN device> -p tcp -d 10.0.0.0/8 --dport 80 -j REDIRECT --to-ports 80
                      A host's connection to port 80 of any FrogNet address arrives at the node's proxy.

What is checked, and what each check is evidence of:

  1  each site works as it did: a host reaches its node and the other host on its own subnet, directly.
  2  the hosts route to each other through the nodes: ping from every host to every host of the other subnet.
     (ICMP is not trapped: this is the kernel's routing over the routes the merge installed.)
  3  port 80 from every host to every host of the other subnet: the origin answers, the answer is the right
     host's, and the request went THROUGH THE FROGNET and not around it:
       - the first node's trap rule counted the connection (its packet counter rose);
       - no port-80 packet was forwarded raw by that node (a counting rule in its FORWARD chain stayed at 0);
       - the origin saw the request come from its own site's node, not from the far host.
  4  a POST with a body, and a large answer, each compared by SHA-256.
  5  any other port (8081, which no Role names): it crosses as port 80 does, in the system's channel, and the far
     node sends it to the Remote IP and Remote Port the frame carried. The origin sees its own node.
  6  [AN_ATTACHED_SUBNET_V1] a device on the first site's LAN at .35 with 192.143.133.0/24 below it (John's example),
     three ways: routing with a resolver of its own, routing with a resolver that hands what it does not know to
     the node, and hiding its subnet (NAT). The node runs real dnsmasq (DHCP and names) and the device runs its
     own. The node's tool, core/attached_subnet.py, is run on the node: what it says of the device and of the
     LAN's ordinary hosts, the route it makes, and whether the hosts below are then reached.

  7  [A_SITE_ACCEPTS_ONLY_ITS_OWN_MESSAGES_V1] the second site's node learns what the first site asks of it, the
     administrator makes that the site's protocol and enforces it (core/site_protocol.py, run on that node). The same
     traffic then passes, answered as before. A path, a query, a body, a JSON message, a binary message and a port the
     site does not use are each sent, and for each the machine behind is asked whether anything reached it: its own
     log must show no request and no byte. Ping into the site stops. Then the administrator adds one, and it passes.

A check that fails is printed with what was seen. Nothing is retried and nothing is excused.

Needs what wire_between_machines_tier needs (root, network namespaces, php, socat, MariaDB, the simulator's
DB_CONFIG), iptables, dnsmasq and udhcpc.

  python3 simulation/brownfield_insertion_tier.py [--topology topo_pair] [--transport tcp] [--hosts 2] [--keep]
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
OPEN_PORT = 8081                                           # a port no Role names
BLOB = 300000                                              # bytes of the large answer


# ------------------------------------------------------------------------------------------ an ordinary host (child)
def origin(name, ports):
    """A plain HTTP server, as any device on a site might run. It says who it is and who it saw connect."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    import urllib.parse

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _answer(self, body):
            q = urllib.parse.urlparse(self.path)
            n = int(urllib.parse.parse_qs(q.query).get("n", ["0"])[0])
            if q.path == "/blob":
                out = (name.encode() * (n // len(name) + 1))[:n]
                ctype = "application/octet-stream"
            else:
                out = json.dumps({"host": name, "saw_peer": self.client_address[0], "port": self.server.server_address[1],
                                  "method": self.command, "path": self.path, "host_header": self.headers.get("Host"),
                                  "body_bytes": len(body), "body_sha256": hashlib.sha256(body).hexdigest()}).encode()
                ctype = "application/json"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def do_GET(self):
            self._answer(b"")

        def do_POST(self):
            self._answer(self.rfile.read(int(self.headers.get("Content-Length") or 0)))

        def log_message(self, fmt, *a):
            print("%s %s:%d %s" % (time.strftime("%H:%M:%S"), self.client_address[0], self.server.server_address[1], fmt % a), flush=True)

    servers = [ThreadingHTTPServer(("0.0.0.0", p), H) for p in ports]
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    print("origin %s listening on %s" % (name, ports), flush=True)
    servers[0].serve_forever()


DEVICE_PORTS = {"json": 5020, "xml": 5021, "binary": 5022}     # a device's own protocols, one port each; no Role names them
_FIXED = hashlib.sha256(b"a device's record").digest() + hashlib.sha256(b"and the rest of it").digest()


def device_message(form, k):
    """the k-th message a client sends in a device's protocol: one shape, the values change"""
    temp, state = 20 + (k * 37 % 500) / 100.0, ("run", "idle", "fault")[k % 3]
    if form == "json":
        return json.dumps({"unit": k, "temp": temp, "state": state, "ok": k % 2 == 0, "tags": {"line": "A%d" % (k % 4), "seq": 100000 + k}}).encode() + b"\n"
    if form == "xml":
        return ('<?xml version="1.0"?>\n<reading unit="%d" line="A%d">\n  <temp scale="C">%.2f</temp>\n  <state>%s</state>\n  <seq>%d</seq>\n</reading>\n'
                % (k, k % 4, temp, state, 100000 + k)).encode()
    return struct.pack(">HHIHB", 0xA55A, 1, 100000 + k, k % 7, k % 2) + _FIXED[:21] + struct.pack(">f", temp) + _FIXED[21:61] + struct.pack(">I", zlib.crc32(b"%d" % k))


def device_answer(form, name, message):
    """what a device answers: the same form, made from the message and its own name"""
    if form == "json":
        m = json.loads(message)
        return json.dumps({"ack": True, "host": name, "unit": m["unit"], "seq": m["tags"]["seq"] + 1, "sha": hashlib.sha256(message).hexdigest()[:16]}).encode() + b"\n"
    if form == "xml":
        return ('<ack host="%s" sha="%s">\n  <bytes>%d</bytes>\n</ack>\n' % (name, hashlib.sha256(message).hexdigest()[:16], len(message))).encode()
    return struct.pack(">H", 0xA55B) + message[2:11] + hashlib.sha256(name.encode()).digest()[:12] + struct.pack(">I", zlib.crc32(message))


def _whole(form, buf):
    return buf.endswith(b"\n") if form == "json" else buf.endswith(b"</reading>\n") if form == "xml" else len(buf) >= len(device_message("binary", 0))


def device(name):
    """A device's own TCP protocols, as a controller or a sensor might speak: a message in, an answer out, the
    connection kept. JSON on one port, XML on another, a binary record on a third."""
    import socketserver
    import threading

    def serve(form, port):
        class H(socketserver.BaseRequestHandler):
            def handle(self):
                buf, n = b"", 0
                while True:
                    got = self.request.recv(65536)
                    if not got:
                        break
                    buf += got
                    if _whole(form, buf):
                        self.request.sendall(device_answer(form, name, buf))
                        buf, n = b"", n + 1
                print("%s %s port %d: %d %s messages from %s" % (time.strftime("%H:%M:%S"), name, port, n, form, self.client_address[0]), flush=True)
        socketserver.ThreadingTCPServer.allow_reuse_address = True
        socketserver.ThreadingTCPServer.daemon_threads = True
        socketserver.ThreadingTCPServer(("0.0.0.0", port), H).serve_forever()
    for form, port in list(DEVICE_PORTS.items())[1:]:
        threading.Thread(target=serve, args=(form, port), daemon=True).start()
    print("device %s listening on %s" % (name, DEVICE_PORTS), flush=True)
    serve(*list(DEVICE_PORTS.items())[0])


def talk(ip, form, name, connections, messages):
    """A client of a device's protocol: on each connection, one message at a time, each answer read and compared."""
    import socket
    out = {"right": 0, "wrong": 0, "sent": 0, "got": 0}
    try:
        for c in range(connections):
            s = socket.create_connection((ip, DEVICE_PORTS[form]), timeout=15)
            for k in range(messages):
                m = device_message(form, c * messages + k)
                want, got = device_answer(form, name, m), b""
                s.sendall(m)
                while len(got) < len(want):
                    piece = s.recv(len(want) - len(got))
                    if not piece:
                        break
                    got += piece
                out["right" if got == want else "wrong"] += 1
                out["sent"] += len(m)
                out["got"] += len(got)
            s.close()
    except Exception as e:
        out["error"] = "%s: %s" % (type(e).__name__, e)
    print(json.dumps(out))


def client(url, method, body_bytes):
    """A plain HTTP client. One JSON line: the status, the body as JSON or its SHA-256, or what went wrong."""
    import urllib.error
    import urllib.request
    body = (b"brownfield " * (body_bytes // 11 + 1))[:body_bytes] if method == "POST" else None
    t0 = time.time()
    out = {"url": url, "method": method}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, method=method), timeout=30) as r:
            data = r.read()
            out.update(status=r.status, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            try:
                out["json"] = json.loads(data)
            except ValueError:
                pass
    except urllib.error.HTTPError as e:
        out.update(status=e.code, error=e.read().decode("utf-8", "replace")[:300])
    except Exception as e:
        out.update(status=None, error="%s: %s" % (type(e).__name__, e))
    if body is not None:
        out["sent_sha256"] = hashlib.sha256(body).hexdigest()
    out["s"] = round(time.time() - t0, 3)
    print(json.dumps(out), flush=True)


# ------------------------------------------------------------------------------------------------------- the tier
def sh(cmd, check=False):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError("%s: %s" % (" ".join(cmd), r.stderr.strip()))
    return r


class Host:
    """An ordinary host on a site's subnet: no FrogNet code, a default route to the site's node."""
    def __init__(self, site, k, node, tmp):
        self.node, self.k = node, k
        self.name = "%s-host%d" % (node.name, k + 1)
        self.ip = node.ip.rsplit(".", 1)[0] + ".%d" % (50 + k)
        self.ns = "fnbh%d_%d" % (site, k)
        self.link = "fnbv%d_%d" % (site, k)
        self.log = os.path.join(tmp, self.name + ".origin.log")
        self.proc = None

    def exec(self, argv):
        return sh(["ip", "netns", "exec", self.ns] + argv)

    def ask(self, target_ip, port=80, method="GET", path="/hello", body_bytes=0):
        r = self.exec([PY, os.path.abspath(__file__), "--client", "http://%s:%d%s" % (target_ip, port, path), method, str(body_bytes)])
        try:
            return json.loads(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"status": None, "error": "the client on %s said nothing (%s)" % (self.name, r.stderr.strip()[-200:])}


def lan_of(node):
    """The bridge a node's served LAN is on, on this side: the segment wire_between_machines_tier put its LAN device
    on, or a new one when the topology has nobody else on that LAN."""
    dev = "fnwh%d_0" % node.n                               # the node's first device is its served LAN (frognet_sim.assign_identities)
    words = sh(["ip", "-o", "link", "show", dev], check=True).stdout.split()
    if "master" in words:
        return words[words.index("master") + 1]
    br = "fnbl%d" % node.n
    sh(["ip", "link", "add", br, "type", "bridge"], check=True)
    sh(["ip", "link", "set", br, "up"], check=True)
    sh(["ip", "link", "set", dev, "master", br], check=True)
    return br


def attach(site, node, hosts_n, tmp):
    """The site: --hosts ordinary hosts on the node's served LAN, and the node's own trap for that LAN."""
    br = lan_of(node)
    lan_dev = node.ifaces[0][0]
    hosts = [Host(site, k, node, tmp) for k in range(hosts_n)]
    for h in hosts:
        sh(["ip", "netns", "add", h.ns], check=True)
        sh(["ip", "link", "add", h.link, "type", "veth", "peer", "name", "eth0", "netns", h.ns], check=True)
        sh(["ip", "link", "set", h.link, "master", br], check=True)
        sh(["ip", "link", "set", h.link, "up"], check=True)
        for c in (["ip", "link", "set", "lo", "up"], ["ip", "addr", "add", h.ip + "/24", "dev", "eth0"], ["ip", "link", "set", "eth0", "up"],
                  ["ip", "route", "add", "default", "via", node.ip]):   # what the node's DHCP gives a device on its LAN
            r = h.exec(c)
            if r.returncode != 0:
                raise RuntimeError("%s on %s: %s" % (" ".join(c), h.name, r.stderr.strip()))
        h.device = subprocess.Popen(["ip", "netns", "exec", h.ns, PY, os.path.abspath(__file__), "--device", h.name],
                                    stdout=open(os.path.join(tmp, h.name + "-device.log"), "w"), stderr=subprocess.STDOUT)
        h.proc = subprocess.Popen(["ip", "netns", "exec", h.ns, PY, os.path.abspath(__file__), "--origin", h.name, "80", str(OPEN_PORT)],
                                  stdout=open(h.log, "w"), stderr=subprocess.STDOUT)
    # the node's trap for its LAN, as etc/setup_iptables writes it, and a rule that only counts: a port-80 packet
    # this node forwards raw (it has no target, so it changes nothing)
    for rule in (["-t", "nat", "-A", "PREROUTING", "-i", lan_dev, "-p", "tcp", "-d", "10.0.0.0/8", "--dport", "80", "-j", "REDIRECT", "--to-ports", "80"],
                 ["-A", "FORWARD", "-p", "tcp", "--dport", "80"]):
        r = node.exec(["iptables"] + rule)
        if r.returncode != 0:
            raise RuntimeError("iptables %s on %s: %s" % (" ".join(rule), node.name, r.stderr.strip()))
    # [A_PORT_NO_ROLE_NAMES_CROSSES_AS_PORT_80_DOES_V1] and every other TCP port of the LAN, by the node's own tool
    r = node.exec([PY, os.path.join(os.path.dirname(HERE), "core", "role_stream.py"), "divert-lan", lan_dev], env=node.env)
    if r.returncode != 0 or "NOT diverted" in r.stdout:
        raise RuntimeError("role_stream.py divert-lan %s on %s: %s" % (lan_dev, node.name, (r.stderr or r.stdout).strip()[-300:]))
    return hosts


def counted(node):
    """(connections this node's LAN trap took, port-80 packets it forwarded raw), from the kernel's own counters."""
    def packets(table, chain, has):
        for l in node.exec(["iptables"] + table + ["-L", chain, "-v", "-x", "-n"]).stdout.splitlines():
            if all(w in l for w in has):
                return int(l.split()[0])
        return None
    return packets(["-t", "nat"], "PREROUTING", ("REDIRECT", "dpt:80")), packets([], "FORWARD", ("dpt:80",))


def tear_down(hosts):
    for h in hosts:
        if h.proc and h.proc.poll() is None:
            h.proc.kill()
        pids = sh(["ip", "netns", "pids", h.ns]).stdout.split()
        if pids:
            sh(["kill", "-9"] + pids)
        sh(["ip", "netns", "del", h.ns])
    for l in sh(["ip", "-o", "link"]).stdout.splitlines():
        dev = l.split(":")[1].strip().split("@")[0]
        if dev.startswith(("fnbv", "fnbl")):
            sh(["ip", "link", "del", dev])
    for ns in sh(["ip", "netns", "list"]).stdout.split():
        if ns.startswith(("fnbh", "fnbr")):
            pids = sh(["ip", "netns", "pids", ns]).stdout.split()
            if pids:
                sh(["kill", "-9"] + pids)
            sh(["ip", "netns", "del", ns])
            shutil.rmtree("/etc/netns/%s" % ns, ignore_errors=True)


# ------------------------------------------------------------------------- a subnet behind a device on the node's LAN
ROUTER_AT, BEHIND = 35, "192.143.133"                      # John's example: the device at .35, 192.143.133.0/24 below it
ROUTER_MAC = "02:00:00:00:35:01"
UDHCPC = """#!/bin/sh
# what a DHCP client does with its lease: its address, its default route, its resolver
case "$1" in
  bound|renew)
    ip addr flush dev "$interface"
    ip addr add "$ip/${mask:-24}" dev "$interface"
    [ -n "$router" ] && ip route replace default via "${router%% *}" dev "$interface"
    : > /etc/resolv.conf
    for d in $dns; do echo "nameserver $d" >> /etc/resolv.conf; done
    [ -n "$domain" ] && echo "search $domain" >> /etc/resolv.conf
    ;;
esac
exit 0
"""


def ns_exec(ns, argv, **kw):
    return subprocess.run(["ip", "netns", "exec", ns] + argv, capture_output=True, text=True, **kw)


def new_ns(ns):
    """A namespace with its own hosts file and resolv.conf (ip netns exec puts /etc/netns/<ns>/* over /etc)."""
    os.makedirs("/etc/netns/%s" % ns, exist_ok=True)
    open("/etc/netns/%s/hosts" % ns, "w").write("127.0.0.1 localhost\n")
    open("/etc/netns/%s/resolv.conf" % ns, "w").write("")
    sh(["ip", "netns", "add", ns], check=True)
    ns_exec(ns, ["ip", "link", "set", "lo", "up"])


def lease(ns, dev, script, name):
    r = ns_exec(ns, ["udhcpc", "-i", dev, "-n", "-q", "-f", "-t", "8", "-T", "1", "-s", script, "-x", "hostname:" + name])
    if r.returncode != 0:
        raise RuntimeError("%s got no DHCP lease on %s: %s" % (ns, dev, (r.stderr or r.stdout).strip()[-300:]))
    return ns_exec(ns, ["ip", "-4", "-o", "addr", "show", "dev", dev]).stdout.split("inet ")[1].split("/")[0]


def node_dnsmasq(node, tmp):
    """The node's own dnsmasq on its LAN, with the options a node's has (usr/local/bin/setup_lillypad_v4.bash): its
    domain, expand-hosts, its DHCP range, itself as the router and the resolver. It reads the node's hosts file, as a
    node's does. The device of John's example is given .35 by its hardware address."""
    lan, pre = node.ifaces[0][0], node.ip.rsplit(".", 1)[0]
    d = os.path.join(tmp, node.name + "-dnsmasq.d")
    os.makedirs(d, exist_ok=True)
    conf = os.path.join(tmp, node.name + "-dnsmasq.conf")
    open(conf, "w").write("\n".join([
        "interface=%s" % lan, "bind-interfaces", "no-resolv", "user=root", "pid-file=",
        "domain=%s" % node.name, "local=/%s/" % node.name, "expand-hosts",
        "dhcp-range=%s.100,%s.200,24h" % (pre, pre), "dhcp-option=option:router,%s" % node.ip, "dhcp-option=option:dns-server,%s" % node.ip,
        "dhcp-host=%s,%s.%d" % (ROUTER_MAC, pre, ROUTER_AT), "dhcp-leasefile=%s" % os.path.join(tmp, node.name + ".leases"), "conf-dir=%s" % d]) + "\n")
    log = open(os.path.join(tmp, node.name + "-dnsmasq.log"), "a")
    return node.run(["dnsmasq", "-k", "--conf-file=" + conf], stdout=log, stderr=subprocess.STDOUT), d


def router_site(node, mode, dns, tmp):
    """The device at .35 on the node's LAN and the subnet below it, as ordinary equipment: a Linux router that takes
    its address from the node's DHCP, runs dnsmasq for its own subnet (DHCP, and the names of its hosts), and either
    routes (`routed`) or hides its subnet behind its own address and takes nothing new from above (`nat`). `dns`:
    `own` (it answers what it knows and nothing else) or `upstream` (what it does not know it asks the node)."""
    script = os.path.join(tmp, "udhcpc.sh")
    open(script, "w").write(UDHCPC); os.chmod(script, 0o755)
    r = "fnbr0"
    new_ns(r)
    sh(["ip", "link", "add", "fnbv_rw", "type", "veth", "peer", "name", "wan", "netns", r], check=True)
    sh(["ip", "link", "set", "fnbv_rw", "master", lan_of(node)], check=True)
    sh(["ip", "link", "set", "fnbv_rw", "up"], check=True)
    sh(["ip", "link", "add", "fnblr", "type", "bridge"], check=True)
    sh(["ip", "link", "set", "fnblr", "up"], check=True)
    sh(["ip", "link", "add", "fnbv_rl", "type", "veth", "peer", "name", "lan", "netns", r], check=True)
    sh(["ip", "link", "set", "fnbv_rl", "master", "fnblr"], check=True)
    sh(["ip", "link", "set", "fnbv_rl", "up"], check=True)
    for c in (["ip", "link", "set", "wan", "address", ROUTER_MAC], ["ip", "link", "set", "wan", "up"],
              ["ip", "addr", "add", BEHIND + ".1/24", "dev", "lan"], ["ip", "link", "set", "lan", "up"], ["sysctl", "-qw", "net.ipv4.ip_forward=1"]):
        x = ns_exec(r, c)
        if x.returncode != 0:
            raise RuntimeError("%s on the router: %s" % (" ".join(c), x.stderr.strip()))
    wan_ip = lease(r, "wan", script, "plant-gw")
    if mode == "nat":
        for rule in (["-t", "nat", "-A", "POSTROUTING", "-o", "wan", "-j", "MASQUERADE"],
                     ["-A", "INPUT", "-i", "wan", "-m", "conntrack", "--ctstate", "ESTABLISHED,RELATED", "-j", "ACCEPT"],
                     ["-A", "INPUT", "-i", "wan", "-p", "icmp", "-j", "ACCEPT"], ["-A", "INPUT", "-i", "wan", "-j", "DROP"],
                     ["-A", "FORWARD", "-i", "wan", "-m", "conntrack", "--ctstate", "ESTABLISHED,RELATED", "-j", "ACCEPT"],
                     ["-A", "FORWARD", "-i", "wan", "-j", "DROP"]):
            x = ns_exec(r, ["iptables"] + rule)
            if x.returncode != 0:
                raise RuntimeError("iptables %s on the router: %s" % (" ".join(rule), x.stderr.strip()))
    conf = os.path.join(tmp, "router-dnsmasq.conf")
    open(conf, "w").write("\n".join([
        "interface=lan", "interface=wan", "no-dhcp-interface=wan", "bind-interfaces", "no-resolv", "user=root", "pid-file=",
        "domain=plant.example", "local=/plant.example/", "expand-hosts",
        "dhcp-range=%s.100,%s.150,24h" % (BEHIND, BEHIND), "dhcp-option=option:router,%s.1" % BEHIND, "dhcp-option=option:dns-server,%s.1" % BEHIND,
        "dhcp-leasefile=%s" % os.path.join(tmp, "router.leases")] + (["server=%s" % node.ip] if dns == "upstream" else [])) + "\n")
    subprocess.Popen(["ip", "netns", "exec", r, "dnsmasq", "-k", "--conf-file=" + conf],
                     stdout=open(os.path.join(tmp, "router-dnsmasq.log"), "a"), stderr=subprocess.STDOUT)
    time.sleep(0.5)
    behind = []
    for k in range(2):
        ns, name = "fnbh9_%d" % k, "plc%d" % (k + 1)
        new_ns(ns)
        sh(["ip", "link", "add", "fnbv_b%d" % k, "type", "veth", "peer", "name", "eth0", "netns", ns], check=True)
        sh(["ip", "link", "set", "fnbv_b%d" % k, "master", "fnblr"], check=True)
        sh(["ip", "link", "set", "fnbv_b%d" % k, "up"], check=True)
        ns_exec(ns, ["ip", "link", "set", "eth0", "up"])
        ip = lease(ns, "eth0", script, name)
        subprocess.Popen(["ip", "netns", "exec", ns, PY, os.path.abspath(__file__), "--origin", name, "80"],
                         stdout=open(os.path.join(tmp, name + ".origin.log"), "w"), stderr=subprocess.STDOUT)
        behind.append({"ns": ns, "name": name, "ip": ip})
    return {"ns": r, "wan_ip": wan_ip, "behind": behind}


def router_gone(node):
    for ns in ["fnbr0", "fnbh9_0", "fnbh9_1"]:
        pids = sh(["ip", "netns", "pids", ns]).stdout.split()
        if pids:
            sh(["kill", "-9"] + pids)
        sh(["ip", "netns", "del", ns])
        shutil.rmtree("/etc/netns/%s" % ns, ignore_errors=True)
    for dev in ("fnbv_rw", "fnbv_rl", "fnbv_b0", "fnbv_b1", "fnblr"):
        sh(["ip", "link", "del", dev])
    node.exec(["ip", "route", "del", BEHIND + ".0/24"])
    node.exec(["ip", "neigh", "flush", "dev", node.ifaces[0][0]])


def router_shape(W, node, lan_hosts, far_host, tmp, check, note):
    """[AN_ATTACHED_SUBNET_V1] John, 12 Dec 2026: a device on the node's LAN at .35 with a subnet below it. The node's own
    tool (core/attached_subnet.py) is run on the node; what it says and what it did are checked against what is
    there."""
    lan = node.ifaces[0][0]
    _dm, dm_dir = node_dnsmasq(node, tmp)
    time.sleep(0.5)
    for mode, dns in (("routed", "own"), ("routed", "upstream"), ("nat", "upstream")):
        tag = "a %s device whose resolver is %s" % (mode, "its own" if dns == "own" else "handed what it does not know to the node")
        site = router_site(node, mode, dns, tmp)
        try:
            b0, b1 = site["behind"]
            names = ns_exec(b0["ns"], ["getent", "hosts", b1["name"] + ".plant.example"]).stdout.split()[:1]
            check(site["wan_ip"] == "%s.%d" % (node.ip.rsplit(".", 1)[0], ROUTER_AT) and all(b["ip"].startswith(BEHIND + ".1") for b in site["behind"]) and names == [b1["ip"]],
                  "%s: the node's DHCP gave it %s; its own DHCP gave its hosts %s; %s resolves %s.plant.example through it as %s" % (
                      tag, site["wan_ip"], ", ".join("%s %s" % (b["name"], b["ip"]) for b in site["behind"]), b0["name"], b1["name"], names))
            for h in lan_hosts:                              # the LAN's hosts are heard from, as on any LAN in use
                h.exec(["ping", "-c", "1", "-W", "1", node.ip])
            before = node.exec(["ping", "-c", "1", "-W", "1", b0["ip"]]).returncode != 0
            talk = [subprocess.Popen(["ip", "netns", "exec", b["ns"], "ping", "-c", "16", "-i", "0.4", "-W", "1", node.ip],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for b in site["behind"]]
            r = node.exec([PY, "-m", "core.attached_subnet", lan, "--listen", "4", "--apply", "--dnsmasq-dir", dm_dir], env=dict(node.env, PYTHONPATH=W.SEM))
            for t in talk:
                t.wait()
            said = {}
            for l in r.stdout.splitlines():
                if l.startswith("{"):
                    d = json.loads(l); said[d["device"]] = d
            dev = said.get(site["wan_ip"], {})
            others = [said.get(h.ip, {}) for h in lan_hosts]
            plain = all(o and not o["resolver"] and not o["subnets"] for o in others)
            conf = open(os.path.join(dm_dir, "attached_subnets.conf")).read()
            want_net = BEHIND + ".0/24"
            if mode == "routed":
                route = node.exec(["ip", "route", "get", b0["ip"]]).stdout.split("\n")[0].strip()
                check(before and dev.get("resolver") and dev.get("dns") == ("its own" if dns == "own" else "the FrogNet") and dev.get("subnets") == [want_net]
                      and dev.get("applied") == ["done"] and plain and ("via %s dev %s" % (site["wan_ip"], lan)) in route
                      and ("server=/133.143.192.in-addr.arpa/" in conf) == (dns == "own") and ("dhcp-option=121,%s,%s" % (want_net, site["wan_ip"])) in conf,
                      "%s: before, the node had no way to %s (%s). The node's tool said of %s: resolver %s, its names resolved by %s, subnets %s (%s), "
                      "and ran: %s -> %s. Of the LAN's ordinary hosts it said: %s. The node's route to %s now: %s. dnsmasq lines: %s" % (
                          tag, b0["ip"], before, site["wan_ip"], dev.get("resolver"), dev.get("dns"), dev.get("subnets"), dev.get("prefix"),
                          dev.get("routes"), dev.get("applied"), "; ".join("%s: %s" % (o.get("device"), o.get("said")) for o in others), b0["ip"], route,
                          [l for l in conf.splitlines() if not l.startswith("#")]))
                ping = node.exec(["ping", "-c", "2", "-i", "0.3", "-W", "2", b0["ip"]]).returncode == 0
                got = node.exec([PY, os.path.abspath(__file__), "--client", "http://%s:80/hello" % b0["ip"], "GET", "0"]).stdout.strip().splitlines()
                j = json.loads(got[-1]) if got else {}
                lanping = lan_hosts[0].exec(["ping", "-c", "2", "-i", "0.3", "-W", "2", b1["ip"]]).returncode == 0
                far = far_host.exec(["ping", "-c", "2", "-i", "0.3", "-W", "1", b0["ip"]]).returncode == 0
                note("%s: a host on the OTHER node's subnet, %s, %s %s. The other nodes are told of a node's own /24 and of nothing below it: "
                     "that is discovery's, and nothing here changes it" % (tag, far_host.name, "reaches" if far else "does not reach", b0["ip"]))
                check(ping and j.get("status") == 200 and (j.get("json") or {}).get("host") == b0["name"] and lanping,
                      "%s: with the route, the node reaches %s by ping (%s) and its port 80 (status %s, answered by %s, which saw %s); "
                      "an ordinary host on the node's LAN, %s, reaches %s through the node (%s)" % (
                          tag, b0["ip"], ping, j.get("status"), (j.get("json") or {}).get("host"), (j.get("json") or {}).get("saw_peer") or j.get("error"),
                          lan_hosts[0].name, b1["ip"], lanping))
            else:
                out = ns_exec(b0["ns"], [PY, os.path.abspath(__file__), "--client", "http://%s:80/hello" % lan_hosts[0].ip, "GET", "0"]).stdout.strip().splitlines()
                j = json.loads(out[-1]) if out else {}
                saw = (j.get("json") or {}).get("saw_peer")
                check(before and dev and not dev.get("subnets") and not dev.get("routes") and plain and saw == site["wan_ip"]
                      and node.exec(["ping", "-c", "1", "-W", "1", b0["ip"]]).returncode != 0,
                      "%s: the node's tool said of %s: resolver %s, subnets %s: %s. No route was made and the node does not reach %s. Its hosts reach "
                      "out: %s asked port 80 of %s, which saw the request come from %s (the device itself)" % (
                          tag, site["wan_ip"], dev.get("resolver"), dev.get("subnets"), dev.get("said"), b0["ip"], b0["name"], lan_hosts[0].name, saw or j.get("error")))
            if not said:
                note("the node's tool said nothing: %s" % (r.stderr or r.stdout).strip()[-400:])
        finally:
            router_gone(node)


def say_to(ip, port, blob):
    """a client that sends exactly these bytes to a port and says what came back: --say IP PORT HEX"""
    import socket
    out = b""
    try:
        s = socket.create_connection((ip, port), timeout=6)
        s.settimeout(6)
        s.sendall(blob)
        while True:
            got = s.recv(65536)
            if not got:
                break
            out += got
            if out.endswith(b"\n") or len(out) >= 29 and blob[:2] == b"\xa5\x5a":
                break
    except OSError as e:
        print(json.dumps({"error": type(e).__name__, "got": out.hex()}))
        return
    print(json.dumps({"got": out.hex()}))


def site_protocol_shape(node, h, o, tmp, check, note):
    tool = [PY, os.path.join(os.path.dirname(HERE), "core", "site_protocol.py")]
    lan = node.ifaces[0][0]

    def admin(*a):
        r = node.exec(tool + list(a), env=node.env)
        if r.returncode:
            raise RuntimeError("site_protocol.py %s on %s: %s" % (" ".join(a), node.name, (r.stderr + r.stdout).strip()[-300:]))
        return r.stdout

    def say(port, blob):
        r = h.exec([PY, os.path.abspath(__file__), "--say", o.ip, str(port), blob.hex()])
        try:
            return json.loads(r.stdout.strip().splitlines()[-1])
        except Exception:
            return {"error": (r.stdout + r.stderr)[-200:]}

    def talks(form, n):
        r = h.exec([PY, os.path.abspath(__file__), "--talk", o.ip, form, o.name, "1", str(n)])
        return json.loads(r.stdout.strip().splitlines()[-1])
    dev_log = os.path.join(tmp, o.name + "-device.log")

    def reached():
        """what the machine behind the node has seen: its web server's requests, and its device's connections"""
        time.sleep(0.5)
        return len(open(o.log, errors="replace").read()), len(open(dev_log, errors="replace").read())
    admin("learn")
    got = [h.ask(o.ip, path="/reading?unit=%d" % k).get("status") for k in range(3)] + [h.ask(o.ip, method="POST", path="/submit", body_bytes=512).get("status")]
    got2 = [h.ask(o.ip, port=OPEN_PORT, path="/reading?unit=%d" % k).get("status") for k in range(3)]
    dev = {f: talks(f, 30) for f in DEVICE_PORTS}
    check(got == [200] * 4 and got2 == [200] * 3 and all(d["right"] == 30 for d in dev.values()),
          "learning: the first site's requests of %s are all answered as before (%s, %s, %s)" % (o.name, got, got2, {f: d["right"] for f, d in dev.items()}))
    admin("make")
    said = admin("enforce", lan)
    note("the administrator, on %s: %s" % (node.name, said.strip().splitlines()[-1].split(": ", 1)[-1]))
    for l in admin("show").splitlines():
        if l.startswith("  "):
            note("  " + l.strip()[:200])
    got = [h.ask(o.ip, path="/reading?unit=%d" % k).get("status") for k in range(50, 55)] + [h.ask(o.ip, method="POST", path="/submit", body_bytes=512).get("status")]
    got2 = [h.ask(o.ip, port=OPEN_PORT, path="/reading?unit=%d" % k).get("status") for k in range(50, 55)]
    dev = {f: talks(f, 30) for f in DEVICE_PORTS}
    check(got == [200] * 6 and got2 == [200] * 5 and all(d["right"] == 30 for d in dev.values()),
          "enforced: the site's own messages pass, answered as before (port 80 %s; port %d %s; the device's messages %s of 30)" % (got, OPEN_PORT, got2, {f: d["right"] for f, d in dev.items()}))
    before = reached()
    R = {"port 80, a path the site never uses": h.ask(o.ip, path="/admin"), "port 80, a query it never makes": h.ask(o.ip, path="/reading?unit=1&reset=1"),
         "port 80, a body on a request that has none": h.ask(o.ip, method="POST", path="/reading?unit=1", body_bytes=64),
         "port %d, a path the site never uses" % OPEN_PORT: h.ask(o.ip, port=OPEN_PORT, path="/admin")}
    after = reached()
    check(all(r.get("status") != 200 for r in R.values()) and after == before,
          "refused, web requests: %s; the machine's own log shows %d bytes of requests for them" % ("; ".join("%s (%s)" % (k, r.get("status") or (r.get("error") or "")[:40]) for k, r in R.items()), after[0] - before[0]))
    good = device_message("json", 7)
    worse = json.loads(good)
    worse["command"] = "open all"
    rec = bytearray(device_message("binary", 7))
    rec[3] = 9                                       # the record's own kind: the site only ever sends kind 1
    R = {"JSON with a key the site does not send": say(5020, json.dumps(worse).encode() + b"\n"), "a good JSON message with another behind it": say(5020, good[:-1] + b'{"stop": 1}\n'),
         "a binary record of another kind": say(5022, bytes(rec)), "text": say(5020, b"HELP\n")}
    time.sleep(0.5)
    dlog = open(dev_log, errors="replace").read()[before[1]:]
    none = re.findall(r"port \d+: (\d+) ", dlog)
    check(all(not r.get("got") for r in R.values()) and all(n == "0" for n in none),
          "refused, the device's ports: %s; the device answered none and counted %s messages" % ("; ".join(R), sum(int(n) for n in none)))
    r = say(23, b"login\n")
    check(not r.get("got"), "refused, a port the site does not use: no answer, and %s's node did not connect to it" % o.name)
    p = h.exec(["ping", "-c", "2", "-i", "0.3", "-W", "1", o.ip]).returncode
    q = o.exec(["ping", "-c", "2", "-i", "0.3", "-W", "1", h.ip]).returncode
    check(p != 0 and q == 0, "ping into the site no longer passes (%s), and ping from the site outward still does (%s)" % (p != 0, q == 0))
    said = [l for l in open(node.daemon_log, errors="replace") if "REFUSED for %s" % o.ip in l]
    check(len(said) >= 9, "%s's daemon says why for each: %d lines" % (node.name, len(said)))
    for l in said[:12]:
        note("  " + l.split("REFUSED ", 1)[1].strip()[:190])
    rare = os.path.join(tmp, "rare.json")
    open(rare, "wb").write(json.dumps(worse).encode())
    admin("add", o.ip, "5020", rare)
    r = say(5020, json.dumps(dict(worse, unit=8)).encode() + b"\n")
    check(b'"ack": true' in bytes.fromhex(r.get("got") or ""), "the administrator adds the rare operation from a file: it passes at once, nothing restarted")
    admin("off", lan)
    check(h.ask(o.ip, path="/admin").get("status") == 200 and h.exec(["ping", "-c", "1", "-W", "2", o.ip]).returncode == 0, "the administrator ends it: everything passes as before")


def main():
    if "--say" in sys.argv:
        i = sys.argv.index("--say")
        return say_to(sys.argv[i + 1], int(sys.argv[i + 2]), bytes.fromhex(sys.argv[i + 3]))
    if "--origin" in sys.argv:
        i = sys.argv.index("--origin")
        return origin(sys.argv[i + 1], [int(p) for p in sys.argv[i + 2:]])
    if "--device" in sys.argv:
        return device(sys.argv[sys.argv.index("--device") + 1])
    if "--talk" in sys.argv:
        i = sys.argv.index("--talk")
        return talk(sys.argv[i + 1], sys.argv[i + 2], sys.argv[i + 3], int(sys.argv[i + 4]), int(sys.argv[i + 5]))
    if "--client" in sys.argv:
        i = sys.argv.index("--client")
        return client(sys.argv[i + 1], sys.argv[i + 2], int(sys.argv[i + 3]))
    sys.path.insert(0, HERE)
    import wire_between_machines_tier as W
    ap = argparse.ArgumentParser()
    ap.add_argument("--topology", default="topo_pair", choices=W.simulator_topologies(),
                    help="one of the simulator's topologies with a hardware baseline; the two sites are two of its nodes")
    ap.add_argument("--sites", default="", help="the two nodes whose served subnets are the sites, as A,B (default: the first and the last)")
    ap.add_argument("--transport", default="tcp", help="every node's transport setting, as wire_between_machines_tier takes it")
    ap.add_argument("--hosts", type=int, default=2, help="ordinary hosts on each subnet")
    ap.add_argument("--router", default="yes", choices=["yes", "no"],
                    help="also the device at .35 on the first site's LAN with a subnet below it (routed and NAT), and the node's tool for it")
    ap.add_argument("--keep", action="store_true", help="leave the namespaces and their files up at the end")
    a = ap.parse_args()
    ok, said = True, []

    def check(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        print("  [%s] %s" % ("PASS" if cond else "FAIL", msg), flush=True)

    def note(msg):
        print("  [NOTE] %s" % msg, flush=True)

    need = W.missing() + [t for t in ("iptables", "dnsmasq", "udhcpc") if not shutil.which(t)]
    if need:
        print("RESULT FAIL: this tier needs " + "; ".join(need))
        return 1
    dbc = json.load(open(os.environ["FROGNET_DB_CONFIG"]))
    tmp = tempfile.mkdtemp(prefix="brownfield-")
    net = W.net_of(a.topology)
    machines = [W.Machine(i, name, ip, roles, tmp, ifaces) for i, (name, ip, roles, ifaces) in enumerate(net["machines"])]
    by_name = {m.name: m for m in machines}
    pick = [s for s in a.sites.split(",") if s] or [machines[0].name, machines[-1].name]
    if len(pick) != 2 or pick[0] == pick[1] or any(p not in by_name for p in pick):
        print("RESULT FAIL: --sites names two different nodes of %s that serve a /24: %s" % (a.topology, ", ".join(sorted(by_name))))
        return 1
    sites = [by_name[p] for p in pick]
    hosts = []
    tear_down([]); W.tear_down(machines)                      # what an earlier run that was killed left behind
    print("== brownfield insertion on %s, transport %s: %s" % (a.topology, a.transport, ", ".join("%s %s" % (m.name, m.ip) for m in machines)), flush=True)
    print("   %s" % net["says"], flush=True)
    guard = sites[1]
    try:
        W.bring_up(machines, dbc, net)
        guard.env["FROGNET_SITE_PROTOCOL"], guard.env["FROGNET_SITE_PROTOCOL_LEARNED"] = os.path.join(tmp, "site_protocol.json"), os.path.join(tmp, "site_protocol_learned.json")
        per_site = [attach(k, node, a.hosts, tmp) for k, node in enumerate(sites)]
        hosts = [h for hs in per_site for h in hs]
        for k, node in enumerate(sites):
            print("   site %d: subnet %s.0/24 behind %s (%s): %s" % (k + 1, node.ip.rsplit(".", 1)[0], node.name, node.ip,
                                                                    ", ".join("%s %s" % (h.name, h.ip) for h in per_site[k])), flush=True)
        across = [(h, o) for h in hosts for o in hosts if h.node is not o.node]
        time.sleep(1.0)

        # ---- 1. each site works as it did
        for hs in per_site:
            for h in hs:
                gw = h.exec(["ping", "-c", "2", "-i", "0.3", "-W", "2", h.node.ip]).returncode == 0
                near = [o for o in hs if o is not h]
                same = [h.ask(o.ip) for o in near]
                check(gw and all(r.get("status") == 200 and r["json"]["host"] == o.name and r["json"]["saw_peer"] == h.ip for r, o in zip(same, near)),
                      "%s (%s): reaches its node %s, and port 80 of the other host(s) on its own subnet directly (%s)" % (
                          h.name, h.ip, h.node.ip, ", ".join("%s saw %s" % (r.get("json", {}).get("host"), r.get("json", {}).get("saw_peer") or r.get("error")) for r in same) or "none"))
        # before the nodes have found each other, a site reaches nothing beyond itself
        alone = [h.exec(["ping", "-c", "1", "-W", "1", o.ip]).returncode != 0 for h, o in across]
        check(all(alone), "before the nodes have found each other no host reaches a host of the other subnet (%d of %d pairs unreachable)" % (sum(alone), len(alone)))

        # ---- the nodes find each other, their wire comes up, and the election runs: as wire_between_machines_tier does it
        W.the_merge(net, machines, machines, "the nodes found each other; no election yet", roles=False, pause=0)
        time.sleep(1.5)
        for m in machines:
            m.setting = None
            m.start_wire(a.transport)
        up = [m.ask(None, wait_s=60) for m in machines]
        t_end = time.time() + 60
        ready = [False]
        while not all(ready) and time.time() < t_end:
            ready = [m.ask("req", target=m.ip, method="GET", path=W.RPATH % ("none", 1)).get("status") == 200 for m in machines]
            if not all(ready):
                time.sleep(0.5)
        heard = W.wait_daemons(machines, a.transport)
        check(all(u.get("ready") for u in up) and all(ready) and all(heard.values()),
              "every node's daemon is listening and its proxy answers, told %s (%s)" % (a.transport, ready))
        W.the_merge(net, machines, machines, "the election ran")
        time.sleep(1.0)

        # ---- 2. the hosts route to each other through the nodes
        pings = {(h.name, o.name): h.exec(["ping", "-c", "3", "-i", "0.3", "-W", "2", o.ip]).returncode == 0 for h, o in across}
        check(all(pings.values()), "every host reaches every host of the other subnet through the nodes, by ping (%d of %d pairs)" % (sum(pings.values()), len(pings)))
        hop = across[0][0].exec(["ip", "route", "get", across[0][1].ip]).stdout.strip().split("\n")[0]
        note("%s's route to %s: %s" % (across[0][0].name, across[0][1].ip, hop))

        # ---- 3. port 80, trapped: through the FrogNet, not around it
        for h, o in across:
            trap0, raw0 = counted(h.node)
            r = h.ask(o.ip, path="/hello?from=" + h.name)
            trap1, raw1 = counted(h.node)
            j = r.get("json") or {}
            right = r.get("status") == 200 and j.get("host") == o.name
            through = trap1 is not None and trap0 is not None and trap1 > trap0 and raw1 == raw0 and j.get("saw_peer") == o.node.ip
            check(right and through,
                  "port 80, %s (%s) -> %s (%s): status %s, answered by %s in %.2f s; %s's trap took %s connection(s), it forwarded %s port-80 packet(s) raw, "
                  "and the origin saw the request come from %s (its own node is %s)%s" % (
                      h.name, h.ip, o.name, o.ip, r.get("status"), j.get("host"), r.get("s", 0), h.node.name,
                      None if trap0 is None or trap1 is None else trap1 - trap0, None if raw0 is None or raw1 is None else raw1 - raw0,
                      j.get("saw_peer"), o.node.ip, "" if right else "; said: %s" % (r.get("error") or "")[:240]))

        # ---- 4. a POST with a body, and a large answer
        h, o = across[0]
        r = h.ask(o.ip, method="POST", path="/submit", body_bytes=4096)
        j = r.get("json") or {}
        check(r.get("status") == 200 and j.get("body_sha256") == r.get("sent_sha256") and j.get("body_bytes") == 4096,
              "a POST of 4,096 bytes, %s -> %s: status %s, the origin got %s bytes with the SHA-256 that was sent (%s)%s" % (
                  h.name, o.name, r.get("status"), j.get("body_bytes"), j.get("body_sha256") == r.get("sent_sha256"),
                  "" if r.get("status") == 200 else "; said: %s" % (r.get("error") or "")[:240]))
        want = hashlib.sha256((o.name.encode() * (BLOB // len(o.name) + 1))[:BLOB]).hexdigest()
        r = h.ask(o.ip, path="/blob?n=%d" % BLOB)
        check(r.get("status") == 200 and r.get("bytes") == BLOB and r.get("sha256") == want,
              "an answer of %d bytes, %s -> %s: status %s, %s bytes, SHA-256 as the origin made it (%s)%s" % (
                  BLOB, h.name, o.name, r.get("status"), r.get("bytes"), r.get("sha256") == want,
                  "" if r.get("status") == 200 else "; said: %s" % (r.get("error") or "")[:240]))

        # ---- 4b. the shape is learned at both ends: one way only, a path no other check uses
        h, o = across[0]
        def lines(m, what):
            return sum(1 for l in open(m.proxy_log, errors="replace") if what in l)
        miss0, full0 = lines(h.node, "TEMPLATE MISMATCH: signaling"), lines(h.node, "REQ_FULL to %s" % o.node.ip)
        got = [h.ask(x.ip, path="/status?unit=%d" % k) for k, x in enumerate([o, o, o, per_site[1][1], o])]
        right = all(r.get("status") == 200 and (r.get("json") or {}).get("host") == x.name and (r.get("json") or {}).get("path") == "/status?unit=%d" % k
                    for k, (r, x) in enumerate(zip(got, [o, o, o, per_site[1][1], o])))
        miss, full = lines(h.node, "TEMPLATE MISMATCH: signaling") - miss0, lines(h.node, "REQ_FULL to %s" % o.node.ip) - full0
        check(right and miss == 0 and full >= 4,
              "the shape of a request is learned at both ends: five requests of one shape with five values, %s -> two hosts behind %s, each answered by the "
              "right host with its own value (%s); after the first, %d crossed as the template's values (REQ_FULL) and %d were refused for want of the "
              "template%s" % (h.name, o.node.name, right, full, miss, "" if right else "; the answers: %s" % [
                  (r.get("status"), (r.get("json") or {}).get("host"), (r.get("json") or {}).get("path"), (r.get("error") or "")[:160]) for r in got]))

        # ---- 5. any other port: no Role names it, so it crosses as port 80 does, and the far node sends it to the
        #         Remote IP and Remote Port the frame carried
        for h, o in across:
            r = h.ask(o.ip, port=OPEN_PORT, path="/hello?from=" + h.name)
            j = r.get("json") or {}
            check(r.get("status") == 200 and j.get("host") == o.name and j.get("port") == OPEN_PORT and j.get("saw_peer") == o.node.ip,
                  "port %d (no Role names it), %s -> %s: status %s, answered by %s on port %s in %.2f s; the origin saw the request come from %s "
                  "(its own node is %s; the far host is %s)%s" % (OPEN_PORT, h.name, o.name, r.get("status"), j.get("host"), j.get("port"), r.get("s", 0),
                                                              j.get("saw_peer"), o.node.ip, h.ip, "" if r.get("status") == 200 else "; said: %s" % (r.get("error") or "")[:240]))
        h, o = across[0]
        want = hashlib.sha256((o.name.encode() * (BLOB // len(o.name) + 1))[:BLOB]).hexdigest()
        r = h.ask(o.ip, port=OPEN_PORT, path="/blob?n=%d" % BLOB)
        check(r.get("status") == 200 and r.get("bytes") == BLOB and r.get("sha256") == want,
              "port %d, an answer of %d bytes, %s -> %s: status %s, %s bytes, SHA-256 as the origin made it (%s)" % (
                  OPEN_PORT, BLOB, h.name, o.name, r.get("status"), r.get("bytes"), r.get("sha256") == want))
        for m in sites:                                      # what each node's proxy said of the ports it carried
            said_ports = [l.split("] ", 1)[-1].strip()[:200] for l in open(m.proxy_log, errors="replace") if "[ROLE-STREAM]" in l and "goes on the framed connection" in l]
            note("%s's proxy, of the connections it put on the wire (%d; the first): %s" % (m.name, len(said_ports), said_ports[:1]))

        # ---- 5b. what comes in over a socket is cracked: a device's own protocols, JSON, XML and a binary record
        h, o = across[0]
        CONNS, MSGS = 2, 100

        def carried(log, port):
            read = wire = 0
            forms = {}
            for l in open(log, errors="replace"):
                m = re.search(r"to %s:%d\b.*ended \(.*; (\d+) bytes this way, \d+ that way; this way went on the wire as (\d+) bytes \((.*)\)" % (re.escape(o.ip), port), l)
                if m:
                    read, wire = read + int(m.group(1)), wire + int(m.group(2))
                    for n, f in re.findall(r"(\d+) ([^,]+)", m.group(3)):
                        forms[f.strip()] = forms.get(f.strip(), 0) + int(n)
            return read, wire, forms
        note("a device's protocols, %s -> %s: %d connections of %d messages each, one shape, the values change; bytes the programs wrote and bytes "
             "handed to the framed connection for them (before its own compression and sealing)" % (h.name, o.name, CONNS, MSGS))
        for form, port in DEVICE_PORTS.items():
            r = h.exec([PY, os.path.abspath(__file__), "--talk", o.ip, form, o.name, str(CONNS), str(MSGS)])
            try:
                got = json.loads(r.stdout.strip().splitlines()[-1])
            except Exception:
                got = {"error": (r.stdout + r.stderr)[-300:]}
            ends = [(0, 0, {}), (0, 0, {})]
            for _ in range(50):                              # each end says what it carried when the connection ends
                ends = [carried(h.node.proxy_log, port), carried(o.node.daemon_log, port)]
                if ends[0][0] == got.get("sent") and ends[1][0] == got.get("got"):
                    break
                time.sleep(0.1)
            (q_read, q_wire, q_forms), (a_read, a_wire, a_forms) = ends
            check(got.get("right") == CONNS * MSGS and not got.get("wrong") and not got.get("error") and q_read == got.get("sent") and a_read == got.get("got")
                  and q_wire < q_read and a_wire < a_read,
                  "%s on port %d: %s of %d answers are the device's own, byte for byte%s; messages %d bytes written, %d on the wire (%.0f%%: %s); answers %d bytes "
                  "written, %d on the wire (%.0f%%: %s)" % (form, port, got.get("right"), CONNS * MSGS, " (%s)" % got["error"] if got.get("error") else "",
                                                           q_read, q_wire, 100.0 * q_wire / max(1, q_read), q_forms, a_read, a_wire, 100.0 * a_wire / max(1, a_read), a_forms))

        # ---- 7. the second site under a protocol of its own
        site_protocol_shape(guard, per_site[0][0], per_site[1][0], tmp, check, note)

        # ---- 6. a device on the node's LAN with a subnet below it
        if a.router == "yes":
            router_shape(W, sites[0], per_site[0], per_site[1][0], tmp, check, note)
    finally:
        if a.keep:
            print("kept: %s; node namespaces %s; host namespaces %s" % (tmp, ", ".join(m.ns for m in machines), ", ".join(h.ns for h in hosts)))
        else:
            for m in machines:                              # what each node's proxy and daemon said about the hosts' requests
                for which in ("proxy_log", "daemon_log"):
                    p = getattr(m, which, None)
                    if p and os.path.exists(p) and not ok:
                        lines = [l.rstrip() for l in open(p, errors="replace") if any(h.ip in l for h in hosts)]
                        if lines:
                            print("   %s %s, the lines naming a host (%d; the last 6):" % (m.name, which.replace("_", " "), len(lines)))
                            for l in lines[-6:]:
                                print("      " + l[:300])
            tear_down(hosts)
            W.tear_down(machines)
            shutil.rmtree(tmp, ignore_errors=True)
    print("RESULT", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
