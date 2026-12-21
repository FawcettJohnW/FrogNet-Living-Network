# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# a claimant is given tickets, its session ends (the RAM host untouched), and it then asks what it holds
import os, subprocess, sys, time, threading, hashlib
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [W, W + "/lib", W + "/harness", os.environ.get("SARA", ""), W + "/../../../simulation", W + "/../../../../fdf/src/fdf-source/fdf/lib/python", W + "/../../../core"]
import slowlink
from ribbit_claim_store import RibbitClaimStore
P = 61088
ram = subprocess.Popen([W + "/bin/worldshepherd-ram", "--listen", "127.0.0.1:%d" % P, "--api", "/FawcettInnovations.RINA.ram_interface.php"], stdout=subprocess.DEVNULL, stderr=open("/tmp/holds_ram.log", "w"))
time.sleep(1)
r = slowlink.Relay(("127.0.0.1", P), slowlink.Link(latency_ms=5.0, jitter_ms=0.0, rate_Bps=12_500_000), name="x")
far = "%s:%d" % (r.addr[0], r.addr[1]) if hasattr(r, "addr") else "127.0.0.1:%d" % r.port
creator, claimant = RibbitClaimStore("127.0.0.1:%d" % P, name="creator"), RibbitClaimStore(far, name="claimant")
T = ["t-%d" % k for k in range(13)]
creator.register_many([(t, hashlib.sha256(t.encode()).hexdigest(), time.time() + 300) for t in T])
given = []
while len(given) < 13:
    g, _ = claimant.next_tickets(13 - len(given)); given += g
time.sleep(0.5)
r.cut(); time.sleep(0.5); r.restore()                      # its session ends; the RAM host is the same one
out = []
th = threading.Thread(target=lambda: out.append(claimant.holds(T)), daemon=True); t0 = time.time(); th.start(); th.join(20)
print("RESULT", "PASS: it holds %d of 13, answered %.1f s after its session ended" % (len(out[0]), time.time() - t0) if out and len(out[0]) == 13 else "FAIL: holds() had not answered after 20 s" if not out else "FAIL: %r" % out)
ram.kill(); os._exit(0)
