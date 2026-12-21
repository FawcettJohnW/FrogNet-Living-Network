#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""test_a_hold_not_taken.py -- [A_HOLD_NOT_TAKEN_IS_SAID_AND_HELD_AT_THE_NEXT_EVENT_V1] (John's nodes, 1 Dec 2026:
Seattle7's claimant ended with "HoldError: hold fdf-app at 10.188.188.1: timed out"; New-York-2's stopped following the
RAM when the thread that follows it ended with "HTTP 503 ... PeerGone".) The SystemRam does not answer the read a SARA
holds on where its RAM is served. The SARA is not ended:

  1  it says so, and looks for the RAM once where the hosts file names it
  2  with nothing there either, it does not try again until the hosts file is written (no loop)
  3  when the hosts file is written it looks for the RAM where the file now names it, and attaches
"""
import io, os, sys, contextlib
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [H, os.path.join(H, "lib"), os.path.join(H, "harness")]
import ribbit_claim_store as S
FAILS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)
log = []
class Done(Exception): pass
holds = iter(["timed out", "HTTP 503 Service Unavailable; the reply said: PeerGone", "ok"])
def wait_change(*a, **k):
    h = next(holds); log.append("hold:" + h.split(";")[0])
    if h != "ok": raise S.frognet_held.HoldError("hold fdf-app at 10.188.188.1: " + h)
    return [{"SensorName": "serving.worldshepherd.general.x", "data": {"at": "10.251.251.1:38035"}}]
class Watch:
    def __init__(self, d): log.append("watch:" + d)
    def read(self): log.append("hosts written")
opened = []
def memory(host, port, api):
    opened.append("%s:%d" % (host, port)); log.append("open")
    if len(opened) < 2: raise S.ribbit.RibbitError("%s:%d connect failed" % (host, port))
    raise Done()                                   # the session would open here: the rest is other tests' business
S.frognet_held.wait_change = wait_change
S.fdf_watch.Inotify = Watch
S.fdfram.system_ram = lambda: type("R", (), {"host": "10.188.188.1"})()
S.fdf_appram.where = lambda app, ram: "10.251.251.1:38035"
S.ribbit.Memory = memory
me = object.__new__(S.RibbitClaimStore); me.fixed = None; me.who = "test"; me._mine = {}; me._cells = {}
err = io.StringIO()
try:
    with contextlib.redirect_stderr(err): me._attach_once("opened")
    check(False, "the attach went on to open a session")
except Done:
    check(True, "the SARA was not ended by two holds that were not taken, and attached when the RAM was there")
said = err.getvalue()
check(log[:2] == ["hold:timed out", "open"] and "was not taken at the SystemRam" in said and "the RAM is looked for where" in said,
      "1 the first hold not taken is said, and the RAM is looked for once where the hosts file names it: %s" % log[:2])
check(log[2:5] == ["hold:HTTP 503 Service Unavailable", "watch:" + (os.path.dirname(S.fdf_appram.HOSTS) or "."), "hosts written"] and "held again when" in said,
      "2 the second is said, and nothing more is tried until the hosts file is written: %s" % log[2:5])
check(log[5:] == ["open"], "3 when the hosts file is written the RAM is looked for where it now names it, and opened: %s" % log[5:])
check(len(opened) == 2 and log.count("hosts written") == 1, "the RAM was dialled %d times and the hosts file waited on %d time(s) in all" % (len(opened), log.count("hosts written")))
print("ALL PASS" if not FAILS else "FAILED: %d" % len(FAILS)); sys.exit(1 if FAILS else 0)
