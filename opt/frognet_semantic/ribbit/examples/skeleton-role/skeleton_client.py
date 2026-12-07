#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""skeleton_client.py [--name NAME] [--once] -- a participant of the skeleton Role, to copy.

It shows the whole of what a Role's program does with the Role's RAM:

  1  finds where the Role's RAM is served now: skeletonHost.frognet in this machine's hosts file and the port in the
     Role's configuration (fdf_appram.where). It never asks another machine.
  2  WRITES ITS OWN: one cell, (skeleton, member, NAME), which only it writes. What it writes it keeps here, outside
     the RAM, so it can say it again.
  3  SETS ITS HOLD: a held read on the family (skeleton, member), every member's cell, from the point it has read to.
  4  READS: what the others wrote, and then whatever the hold is fired with. (The first read and the hold are one
     family read: the hold names the last cell the read saw, so a write between the two fires it.)

John Fawcett, 6 Dec 2026: "Write, then set holds, then read." And 30 Nov 2026: "Keep track of your own memory outside
the RAM. On failover, reassert your memory, then look for the others."

When the RAM is gone (the call fails: a closed socket) it waits for an event -- fdf-app saying in the SystemRam that
the Role's RAM is served somewhere, or this machine's hosts file being written by the election
(fdf_appram.wait_served) -- and does 1 to 4 again in the new memory. Nothing here polls.

Each thing it does is one line of JSON on its output: {"ev": "at"|"wrote"|"read"|"fired"|"gone", ...}."""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.environ.get("FDF_PY", "/opt/fdf/lib/python"))
import fdf_appram  # noqa: E402
import fdfram  # noqa: E402

ROLE = "skeleton"


def say(**ev):
    print(json.dumps(ev, sort_keys=True), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="%s-%d" % (os.uname().nodename, os.getpid()))
    ap.add_argument("--once", action="store_true", help="write, hold, read once and end (the Role's own test)")
    a = ap.parse_args()
    mine = {"name": a.name, "since": time.time(), "said": 0}      # this participant's own: kept here, outside the RAM
    seen, tried = None, None
    while True:
        seen = fdf_appram.wait_served(ROLE, "general", seen)      # at once the first time; after that, at the next event
        at = fdf_appram.where(ROLE, "general")                    # 1
        if (at, seen) == tried:
            continue                                              # nothing changed: nothing is tried again
        tried = (at, seen)
        if not at:
            say(ev="gone", why="this machine's hosts file names no %s yet" % fdf_appram.host_name(ROLE, "general"))
            continue
        ram = fdfram.Ram(at)
        say(ev="at", ram=at)
        try:
            mine["said"] += 1
            ram.write(ROLE, "member", a.name, mine)               # 2  write its own
            say(ev="wrote", own=mine)
            first = ram.read(ROLE, "member")                      # 4  the read: every member's cell as it is now ...
            seen_id = max([c["id"] for c in first] + [0])
            say(ev="read", members=sorted(c["instance"] for c in first if not c.get("gone")))
            if a.once:
                return 0
            while True:                                           # 3  ... and the hold, from that point on: nothing is missed
                cells = ram.read(ROLE, "member", after=seen_id, wait_s=fdfram.HOLD_S)
                if cells:
                    seen_id = max(seen_id, max(c["id"] for c in cells))
                    say(ev="fired", members=sorted(c["instance"] for c in cells if not c.get("gone")))
        except fdfram.RamError as e:
            say(ev="gone", ram=at, why=str(e)[:200])              # a closed socket: the RAM is gone from there

if __name__ == "__main__":
    sys.exit(main())
