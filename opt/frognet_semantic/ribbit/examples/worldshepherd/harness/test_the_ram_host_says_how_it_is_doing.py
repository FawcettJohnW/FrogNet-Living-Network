#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""test_the_ram_host_says_how_it_is_doing.py -- [A_RAM_HOST_SAYS_HOW_IT_IS_DOING_V1] WorldShepherd's RAM host keeps its
stats cell, (worldshepherd, stats, <its address>), in its own memory: the base's numbers and WorldShepherd's own.

  1  the cell is there before any session, with the host's build, the platform's, its address and when it started
  2  a reader that HOLDS a read on the cell is given the new numbers after tickets are issued and claimed: nothing asks
     the host. Issued 40, consumed 40, 40 claims that lost are not counted as consumed
  3  the cell is written at most once a second while the host is busy (the writes a holder saw, against the seconds)
  4  with nothing happening the cell is not written again, and what it says is what is so (the last numbers, not the
     numbers of a second before)
"""
import json, os, subprocess, sys, threading, time
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [H, os.path.join(H, "lib"), os.path.join(H, "harness")]
os.environ.setdefault("WORLDSHEPHERD_LIB", os.path.join(H, "lib"))
T = os.path.abspath(os.path.join(H, "../../../.."))
sys.path.insert(0, os.path.join(T, "fdf/src/fdf-source/fdf/lib/python"))
import fdfram  # noqa: E402
FAILS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)
import socket
_s = socket.socket(); _s.bind(("127.0.0.1", 0)); port = _s.getsockname()[1]; _s.close()
at = "127.0.0.1:%d" % port
host = subprocess.Popen([os.environ.get("WS_RAM_HOST") or os.path.join(H, "bin", "worldshepherd-ram"), "--listen", at, "--api", fdfram.API],
                        stdout=subprocess.DEVNULL, stderr=open("/tmp/ws-stats-host.log", "w"))
for _ in range(100):
    try:
        socket.create_connection(("127.0.0.1", port), 0.2).close(); break
    except OSError:
        time.sleep(0.05)
try:
    rm = fdfram.Ram(at)
    def cell():
        cs = [c for c in rm.read("worldshepherd", "stats") if not c.get("gone")]
        return (cs[0]["bag"], cs[0]) if cs else ({}, None)
    b, c0 = cell()
    check(b.get("build", "").startswith("worldshepherd-ram " + open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "VERSION")).read().split()[1] + " ") and b.get("platform", "").startswith("ribbit-platform ") and b.get("at") == at
          and abs(b.get("started", 0) - time.time()) < 30 and b.get("tickets_issued") == 0,
          "1 the cell is there before any ticket: %s" % json.dumps(b, sort_keys=True)[:260])
    seen = []
    def hold():
        r2 = fdfram.Ram(at); after = c0["id"] if c0 else -1
        while True:
            try:
                rows = r2.read("worldshepherd", "stats", after=after, wait_s=20)
            except Exception:
                return
            for r in rows:
                after = max(after, r["id"]); seen.append((time.time(), r["bag"]))
    threading.Thread(target=hold, daemon=True).start()
    time.sleep(0.3)
    from ribbit_claim_store import RibbitClaimStore
    a, b2 = RibbitClaimStore(at, "sara-a"), RibbitClaimStore(at, "sara-b")
    t0 = time.time(); won = 0
    for i in range(40):
        tid = "T%03d" % i
        a.register(ticket_id=tid, ticket_sha256="sha-%d" % i, expires_at=time.time() + 600)
        won += 1 if a.claim(ticket_id=tid, ticket_sha256="sha-%d" % i, now=time.time()).ok else 0
        b2.claim(ticket_id=tid, ticket_sha256="sha-%d" % i, now=time.time())
        time.sleep(0.06)
    busy = time.time() - t0
    time.sleep(1.6)
    last = seen[-1][1] if seen else {}
    check(len(seen) >= 1 and last.get("tickets_issued") == 40 and last.get("tickets_consumed") == 40 and won == 40 and last.get("operations", 0) >= 80,   # 0.19: a claim is a call to the ticket, every one of them; none is answered from a local copy
            # 0.16: a claim for a ticket seen won makes no call
          "2 a reader holding a read on the cell was given the new numbers, asking nothing: issued %s, consumed %s, operations %s, sessions %s"
          % (last.get("tickets_issued"), last.get("tickets_consumed"), last.get("operations"), last.get("sessions")))
    gaps = [seen[i + 1][0] - seen[i][0] for i in range(len(seen) - 1)]
    check(len(seen) <= int(busy) + 3 and all(g > 0.8 for g in gaps),
          "3 at most one write a second: %d writes in %.1f s of 120 operations; the shortest time between two %.2f s" % (len(seen), busy, min(gaps or [9])))
    n = len(seen); time.sleep(3.0)
    now, _ = cell()
    check(len(seen) == n and now == last, "4 with nothing happening the cell was not written again in 3 s (%d writes still) and it says the last numbers" % len(seen))
finally:
    host.terminate()
print("RESULT", "PASS" if not FAILS else "FAIL: %d" % len(FAILS))
sys.exit(1 if FAILS else 0)
