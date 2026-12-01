#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""[AN_END_THAT_IS_BEHIND_TAKES_WHAT_IT_LEARNED_V1] core/channel_setting.py.

New-York-1, 29 Nov 2026: an end held the Role's setting at step 249 after the network had moved on, and a memory on its
own node held that same old setting. It opened the others' frames by advancing its secret and went on sending under
step 249, which nobody could open. What a frame proves by opening only with the secret moved forward is what the end
runs, over a setting at a lower step, until a setting at that step or later is read.

Run: python3 core/test_an_end_that_is_behind_oracle.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import channel_setting as S           # noqa: E402

RESULTS = []


def check(ok, what):
    RESULTS.append(bool(ok))
    print("  [%s] %s" % ("PASS" if ok else "FAIL", what), flush=True)


def fresh(held, cell):
    """One end: it holds `held` for units, and the Role's memory on its own node holds `cell`."""
    S._rams.clear(); S._learned.clear(); S._secrets.clear(); S._mem.clear(); S._mem_holds.clear(); S._ignored.clear()
    S.report = lambda *a, **k: None              # nothing is written anywhere in this oracle
    S._where = lambda *a, **k: None
    S._put_cell = lambda *a, **k: WROTE.append(a)   # a memory host's own cell (_keep_local): none may be written here
    S._hosted = lambda: {m: S.role_of(m) or 'units' for m in S._mem}   # this machine hosts every memory named here
    S._stamps.clear(); S._own.clear()
    if held is not None:
        S._rams["units"] = dict(held)
    S._mem_holds["unitsHost.here"] = None if isinstance(S._mem_holds, dict) else None
    S._mem["unitsHost.here"] = ((1, 1), dict(cell)) if cell is not None else None


WROTE = []
OLD = {"driver": "openqasm", "number": 4375448925753342500, "protection": "aes-256-gcm", "step": 249, "check": "c" * 96}
NOW_NUMBER, NOW_STEP = 2584286099270723656, 252


def main():
    print("[AN_END_THAT_IS_BEHIND_TAKES_WHAT_IT_LEARNED_V1] %s" % S.BUILD)
    # 1 the end is behind: the frame opened with the secret moved forward three steps
    fresh(OLD, OLD)
    took = S.learned("units", NOW_NUMBER, "chacha20-poly1305", NOW_STEP, b"s" * 48)
    now = S._rams.get("units") or {}
    check(took and now.get("number") == NOW_NUMBER and now.get("step") == NOW_STEP and now.get("protection") == "chacha20-poly1305" and now.get("learned"),
          "1 an end holding step 249 opens a frame only at step 252: it runs number %s, step %s, %s from there (it held %s at step 249)"
          % (now.get("number"), now.get("step"), now.get("protection"), OLD["number"]))
    check(S._secrets.get("units") == (NOW_STEP, b"s" * 48), "1 the secret it seals with is the one at step 252")
    # 2 the old cell on its own node, read again, does not take it back
    every, _stamps = S._rams_from_memories()
    check(every.get("units", {}).get("step") == NOW_STEP and "units" in S._learned,
          "2 the memory on its own node still holds the step-249 setting: read again, the end stays at step %s" % every.get("units", {}).get("step"))
    # 3 and it does not write the older setting, or what it learned, into a memory
    del WROTE[:]
    S._mem["unitsHost.new"] = None; S._mem_holds["unitsHost.new"] = None
    S._stamps["units"] = (1, 1)
    S._keep_local()
    check(not WROTE and S._rams["units"].get("learned"),
          "3 a new memory of the Role on this machine, with no setting in it: this end writes neither the step-249 setting nor "
          "what it learned into it (%d write(s) asked for)" % len(WROTE))
    # 4 a setting at that step or later, when it is read, is the Role's again
    S._mem["unitsHost.here"] = ((2, 2), {"driver": "tcp", "number": 77, "protection": "aes-256-gcm", "step": 253, "check": "d" * 96})
    every, _stamps = S._rams_from_memories()
    check(every.get("units", {}).get("number") == 77 and "units" not in S._learned,
          "4 a setting at step 253 is read from the memory: it is the Role's setting again and what was learned is dropped")
    # 5 an end that is NOT behind learns nothing over its own setting
    fresh(OLD, OLD)
    check(not S.learned("units", 999, "aes-256-gcm", 249, b"t" * 48) and S._rams["units"]["number"] == OLD["number"],
          "5 a frame that opens at this end's own step (249) changes nothing: it keeps its own setting")
    fresh(OLD, OLD)
    check(not S.learned("units", 999, "aes-256-gcm", 240, b"t" * 48) and S._rams["units"]["number"] == OLD["number"],
          "5 nor does one said to be at a lower step (240)")
    # 6 a Role on the network's secret has no steps: nothing is learned over a setting it holds
    plain = {"driver": "tcp", "number": 5, "protection": "aes-256-gcm", "check": "e" * 96}
    fresh(plain, plain)
    check(not S.learned("units", 6, "aes-256-gcm", None, None) and S._rams["units"]["number"] == 5,
          "6 a Role on the network's secret (no steps): the setting it holds stands")
    # 7 an end with no setting still learns, as before
    fresh(None, None)
    check(S.learned("units", NOW_NUMBER, "aes-256-gcm", 3, b"u" * 48) and S._rams["units"]["number"] == NOW_NUMBER,
          "7 an end that holds no setting for the Role is told its number and runs it, as before")
    ok = all(RESULTS)
    print("RESULT %s  %d of %d" % ("PASS" if ok else "FAIL", sum(RESULTS), len(RESULTS)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
