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
  5  a port that is not trapped (8081): reported, not judged. Today it is plain routing: the origin sees the far
     host's own address.

A check that fails is printed with what was seen. Nothing is retried and nothing is excused.

Needs what wire_between_machines_tier needs (root, network namespaces, php, socat, MariaDB, the simulator's
DB_CONFIG) and iptables.

  python3 simulation/brownfield_insertion_tier.py [--topology topo_pair] [--transport tcp] [--hosts 2] [--keep]
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
OPEN_PORT = 8081                                           # a port the node does not trap (today)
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
        h.proc = subprocess.Popen(["ip", "netns", "exec", h.ns, PY, os.path.abspath(__file__), "--origin", h.name, "80", str(OPEN_PORT)],
                                  stdout=open(h.log, "w"), stderr=subprocess.STDOUT)
    # the node's trap for its LAN, as etc/setup_iptables writes it, and a rule that only counts: a port-80 packet
    # this node forwards raw (it has no target, so it changes nothing)
    for rule in (["-t", "nat", "-A", "PREROUTING", "-i", lan_dev, "-p", "tcp", "-d", "10.0.0.0/8", "--dport", "80", "-j", "REDIRECT", "--to-ports", "80"],
                 ["-A", "FORWARD", "-p", "tcp", "--dport", "80"]):
        r = node.exec(["iptables"] + rule)
        if r.returncode != 0:
            raise RuntimeError("iptables %s on %s: %s" % (" ".join(rule), node.name, r.stderr.strip()))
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
        if ns.startswith("fnbh"):
            sh(["ip", "netns", "del", ns])


def main():
    if "--origin" in sys.argv:
        i = sys.argv.index("--origin")
        return origin(sys.argv[i + 1], [int(p) for p in sys.argv[i + 2:]])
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
    ap.add_argument("--keep", action="store_true", help="leave the namespaces and their files up at the end")
    a = ap.parse_args()
    ok, said = True, []

    def check(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        print("  [%s] %s" % ("PASS" if cond else "FAIL", msg), flush=True)

    def note(msg):
        print("  [NOTE] %s" % msg, flush=True)

    need = W.missing() + ([] if shutil.which("iptables") else ["iptables"])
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
    try:
        W.bring_up(machines, dbc, net)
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

        # ---- 5. a port that is not trapped: reported
        r = h.ask(o.ip, port=OPEN_PORT)
        j = r.get("json") or {}
        note("port %d is not trapped today, %s -> %s: status %s; the origin saw the request come from %s, which is %s" % (
            OPEN_PORT, h.name, o.name, r.get("status"), j.get("saw_peer") or r.get("error"),
            "the far host itself: plain routing through the nodes, not the FrogNet's wire" if j.get("saw_peer") == h.ip else
            "its own node: carried by the FrogNet" if j.get("saw_peer") == o.node.ip else "neither the far host nor its own node"))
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
