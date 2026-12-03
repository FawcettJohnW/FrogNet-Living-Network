#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
"""[A_CANDIDATE_IS_A_MACHINE_THAT_IS_UP_V1] the race controller's rule for who is a candidate, and fdfram's rule for which
machine is up, against capability tuples as the SystemRam hands them out. No network: the two rules are pure.

    python3 test_a_candidate_is_a_machine_that_is_up.py --sara /path/to/Sara_distclaim
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); WS = os.path.dirname(HERE)
OPT = os.path.abspath(os.path.join(WS, "..", "..", "..", ".."))
for d in (WS, HERE, os.path.join(OPT, "fdf", "src", "fdf-source", "fdf", "lib", "python"), os.path.join(OPT, "fdf", "lib", "python"),
          os.path.join(OPT, "fdf", "src", "fdf-source", "rinab", "kart"), os.path.join(OPT, "frognet_semantic", "core")):
    sys.path.insert(0, d)
if "--sara" in sys.argv: sys.path.insert(0, sys.argv[sys.argv.index("--sara") + 1])
elif os.environ.get("SARA"): sys.path.insert(0, os.environ["SARA"])
import fdfram, race

FAILS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)

class Memory:                                    # the SystemRam's answer to a read of (fdf-app, can)
    def __init__(self, cells): self.cells = cells
    def read(self, service, variable):
        assert (service, variable) == ("fdf-app", "can"); return self.cells
def cell(guid, name, updated):
    return {"instance": "worldshepherd.general." + guid, "updated": updated, "bag": {"guid": guid, "member": name, "addr": "10.0.0.1"}}

now = 1796300000
m = fdfram.machines_now(Memory([cell("g-s5", "Seattle5", now), cell("g-s7", "Seattle7", now - 59), cell("g-ny1", "New-York-1", now - int(fdfram.CAPABILITY_S * fdfram.CAPABILITY_MISSED)),
                                cell("g-ba", "BABox", now - 400), cell("g-ba", "BABox", now - 181), {"instance": "x.y.g-gone", "updated": now, "bag": {}}]))
check(m["g-s5"]["up"] and m["g-s7"]["up"] and m["g-ny1"]["up"] and not m["g-ba"]["up"] and m["g-ba"]["age_s"] == 181 and "g-gone" not in m,
      "a machine is up while its newest capability tuple is at most %d s behind the newest one in the SystemRam; BABox, 181 s behind, is not; a removed tuple is no machine"
      % (fdfram.CAPABILITY_S * fdfram.CAPABILITY_MISSED))
check(fdfram.machines_now(Memory([cell("g-s5", "Seattle5", now - 5000)]))["g-s5"]["up"], "ages are taken against the newest capability tuple there, not against the reader's clock")
cans = {"Seattle5-1": {"machine": "g-s5"}, "BABox-2": {"machine": "g-ba"}, "Old-3": {"build": "worldshepherd-ribbit 0.22 2026-12-03a [X]"}, "Elsewhere-4": {"machine": "g-none"}}
no = race.not_up(cans, m)
check(sorted(no) == ["BABox-2", "Elsewhere-4", "Old-3"] and "181 s" in no["BABox-2"] and "BABox" in no["BABox-2"] and "no capability tuple" in no["Elsewhere-4"] and "before 0.23" in no["Old-3"],
      "the claimants on Seattle5 are candidates; the one on BABox is not (%s); nor one whose machine has no capability tuple, nor one that names no machine" % no["BABox-2"])
print("RESULT", "PASS" if not FAILS else "FAIL: %d" % len(FAILS)); sys.exit(1 if FAILS else 0)
