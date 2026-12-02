#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""core/test_a_session_ending_ends_its_own_holds_oracle.py -- [A_SESSION_ENDING_ENDS_ITS_OWN_HOLDS_V1]

Seattle3B's journal, 1 Dec 2026, 16:14:51: the wire session to New-York-2 closed and was open again a second later, and
26 holds on Seattle3B ended with it, most of them taken at other machines. A hold is on the session to the machine it
was taken at:

  1  the proxy says the session to one machine ended: the holds taken there end, said with that reason
  2  the holds taken at other machines stand, and a fire still reaches them
  3  a message that names no machine (the proxy has just started) ends every hold, as before

    python3 -m core.test_a_session_ending_ends_its_own_holds_oracle
"""
import json
import os
import socket
import sys
import tempfile
import threading
import time

T = tempfile.mkdtemp(prefix="held-own-")
os.environ["FROGNET_HELD_DIR"] = T
from core import frognet_held as H                                        # noqa: E402

ok = True


def check(cond, what):
    global ok
    ok = ok and bool(cond)
    print("  %s  %s" % ("PASS" if cond else "FAIL", what), flush=True)


def main():
    H.HELD_DIR = T
    ids = iter(range(100, 10000))
    taken = []

    def hold(self, service, dbhost, name_like=None, name=None, timeout=10.0):
        n = next(ids); taken.append((dbhost, n)); return n, []
    H.Holder.hold = hold
    H._address_of = lambda dbhost: dbhost.split(":")[0]                   # the oracle's role hosts are named by address
    h = H.Holder()
    out = {}

    def waiter(key, dbhost):
        rows = h.wait_until("svc", dbhost, lambda rows: False, name="n." + key, wait_s=20.0)
        out[key] = time.monotonic()
    ts = {k: threading.Thread(target=waiter, args=(k, d), daemon=True) for k, d in
          (("ny2-a", "10.28.28.1"), ("ny2-b", "10.28.28.1"), ("sysram", "10.188.188.1"), ("own", "10.251.251.1"))}
    for t in ts.values():
        t.start()
    end = time.time() + 5
    while time.time() < end and (len(taken) < 4 or sum(len(v) for v in h.waits.values()) < 4):
        time.sleep(0.02)
    tell = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    tell.sendto(json.dumps({"ended": "the wire session to 10.28.28.1 ended"}).encode(), h.path)
    time.sleep(1.0)
    check("ny2-a" in out and "ny2-b" in out, "1 the two holds taken at 10.28.28.1 ended when its session did")
    check("sysram" not in out and "own" not in out, "2 the holds taken at 10.188.188.1 and at this node's own address stand")
    hid = next(n for d, n in taken if d == "10.188.188.1")
    tell.sendto(json.dumps({"hold": hid, "SensorName": "n.sysram"}).encode(), h.path)
    time.sleep(0.5)
    # (a fire wakes the wait, which holds again: it does not return until done() or its bound; it took a new hold)
    check(sum(1 for d, _ in taken if d == "10.188.188.1") == 2 and "sysram" not in out, "2 and a fire still reaches the one at 10.188.188.1: it was held again")
    tell.sendto(json.dumps({"ended": "this node's proxy has just started"}).encode(), h.path)
    time.sleep(1.0)
    check("sysram" in out and "own" in out, "3 a message that names no machine ends every hold")
    print("ALL SESSION-ENDS-ITS-OWN-HOLDS ORACLE CHECKPOINTS PASS" if ok else "SESSION-ENDS-ITS-OWN-HOLDS ORACLE FAILED", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
