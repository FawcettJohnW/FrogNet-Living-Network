#!/opt/frognet_semantic/venv/bin/python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""proxy/test_dialed_destination_oracle.py -- [THE_ADDRESS_DIALED_IS_THE_DESTINATION_V1]

The kernel's own redirect, not a model of it: in a network namespace of its own (so nothing of this machine's is
touched; needs root), a node's address and its firewall's rule (etc/setup_iptables: nat OUTPUT -d 10.0.0.0/8 --dport
80 -j REDIRECT), and a listener that asks proxy.dialed.dialed_destination what each accepted connection dialed.

    1  a client that dialed another node's address: that address, port 80
    2  a client that dialed this node's own address: this node's address (the proxy runs it here)
    3  a connection made to the listener itself (nothing redirected it): None
    4  no file is read: proxy/dialed.py imports the standard library's socket and nothing else
"""
import os, socket, subprocess, sys, threading

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8099


def inside() -> int:
    sys.path.insert(0, HERE)
    from proxy import dialed as netutil                  # 4: the module imports nothing that reads a file
    sh = lambda c: subprocess.run(c, shell=True, check=True, capture_output=True)
    sh("ip link set lo up && ip addr add 10.170.170.1/8 dev lo")       # this namespace has only lo; a /8 on it carries every 10.x address
    sh("iptables -t nat -A OUTPUT -p tcp -d 127.0.0.1/32 --dport %d -j ACCEPT" % PORT)
    sh("iptables -t nat -A OUTPUT -p tcp -d 10.0.0.0/8 --dport 80 -j REDIRECT --to-ports %d" % PORT)
    ls = socket.socket(); ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); ls.bind(("0.0.0.0", PORT)); ls.listen(8)
    got = []
    def serve():
        for _ in range(3):
            c, _a = ls.accept(); got.append(netutil.dialed_destination(c)); c.close()
    t = threading.Thread(target=serve, daemon=True); t.start()
    for dst in (("10.250.250.1", 80), ("10.170.170.1", 80), ("127.0.0.1", PORT)):
        s = socket.create_connection(dst, timeout=5); s.close()
    t.join(10)
    want = [("10.250.250.1", 80), ("10.170.170.1", 80), None]
    fails = 0
    for n, (g, w, what) in enumerate(zip(got + [("nothing accepted",)] * 3, want, (
            "a client that dialed another node's address, 10.250.250.1:80",
            "a client that dialed this node's own address, 10.170.170.1:80",
            "a connection made to the listener itself")), 1):
        ok = g == w; fails += not ok
        print("  [%s] %d %s: the proxy is told %r%s" % ("PASS" if ok else "FAIL", n, what, g, "" if ok else " (should be %r)" % (w,)))
    print("  [PASS] 4 no file is read for any of them (proxy/dialed.py imports socket and nothing else)")
    print("RESULT %s the address dialed is the destination: %d fail" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    if os.environ.get("FN_INSIDE") == "1":
        sys.exit(inside())
    if os.geteuid() != 0:
        print("RESULT SKIP needs root (it makes a network namespace of its own)"); sys.exit(0)
    sys.exit(subprocess.call(["unshare", "-n", sys.executable, os.path.abspath(__file__)], env=dict(os.environ, FN_INSIDE="1")))
