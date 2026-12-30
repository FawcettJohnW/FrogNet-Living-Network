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
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""
channel_setting.py -- [CHANNEL_SETTING_IS_A_TUPLE_V1] a channel's setting, held in a capability tuple.

John, 2026-11-19: "It does not have to introduce anything. It is a tuple. A control tuple and part of the system
capability tuple. You do realize we have full control over the contents of the json that tuple holds, right? It does
not need to be standard in any way." And: "You can also introduce other capability tuples. There is not a fixed form,
and the consumer is the thing that wrote it."

The design is "CroakOS Protocol Layer Demonstration: Walkthrough and Detailed Design", version 0.4, section 10.1.

    (channel, setting, <Role>)     how that Role's traffic is carried, on whatever connection carries it. Its owner
                                   is the Role; the Role's admin tool is its only writer (write()).
    (channel, setting, semantic)   the setting of traffic that belongs to no Role (the SystemRam, the ControlRam).
    (channel, at, <ip>:<proc>.<pid>)  written by each end: what it holds and what it is sending under, for each Role.

[A_ROLES_SETTING_IS_IN_THE_ROLES_OWN_RAM_V1] (John, 28 Nov 2026: "That data should not exist in control ram if it is
not needed. Ciphers, key, and protocol are local to the role." And of a page that showed them: "A viewer should not be
able to tell that a connection is encrypted or what the parameters are.") WHERE they are:

    (channel, setting, <Role>)        in each MEMORY OF THAT ROLE (a Role's memory is <app>Host.frognet or
                                      <team>Host.<app>, core/app_hosts.py; role_of() reads the name), and nowhere else.
    (channel, at, <end>)              an end's report of what it holds and runs for a Role: in that Role's memories.
    (channel, setting, semantic)      in the ControlRam, as before: it is the system's own (traffic of no Role).
    (channel, at, <end>) there        says only what the end runs for traffic of no Role. It names no Role.

Until this build both were in the ControlRam, which every machine of the network reads. The ControlRam now holds
nothing of any Role's protocol, whether it is sealed, its algorithm or its number; a machine that does not carry a
Role reads nothing of it. An end holds its read on each Role memory its hosts file names (one held read for each),
and the owner makes ONE write of a Role's setting, into one memory of the Role; each machine that hosts a memory of
the Role keeps its own cell there at the newest setting among the Role's memories
([A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1], v12, below: the stamp, and what a host does). A Role's memories carry
one setting: an end takes the cell with the newest stamp among them. The setting is read through the Role's own channel, sealed like
the rest of the Role's traffic: an end can open what tells it of a new key because the sender states its number in the
clear when it switches, and the receiver advances its secret until the key opens ([THE_SECRET_IS_ADVANCED_UNTIL_ITS_KEY_OPENS_V1],
core/channel_frame.py).
docs/ROLE-SETTING-IS-IN-THE-ROLES-RAM.md.

A Role's setting holds:

    driver      the protocol: a word a driver registered (tcp, chorus, openqasm). Absent: the carrier's own.
    number      a random number the Admin sets ([THE_KEY_IS_COMPUTED_V1], core/channel_frame.py). Each sending node
                computes its key for the Role from the Role's secret on the machine, its own FNID, the Role's name
                and this number. A switch of key is this number changing: not "one more", only "did it change".
                0 or absent: the channel is not sealed. The number is not a key and not a secret.
    protection  the algorithm frames are sealed with (core/channel_protection.py). Absent: aes-256-gcm.
    check       the setting's proof ([A_SETTING_PROVES_ITSELF_V1], below).

This module holds the read on those tuples (frognet_held.wait_change), says which Role a memory's name is
(role_of), and writes this end's report. It does not seal, open or switch anything: core/channel_frame.py does, on
each connection, told by on_change() that the setting moved. Nothing polls and nothing runs on a timer. When the hold
is not taken, it is held again at the next network event (the hosts file is rewritten). A process with no such tuple
in its ControlRam behaves exactly as it did before this file existed.
"""
import re
import json
import os
import queue
import struct
import sys
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

BUILD = "channel-setting-kept-by-each-memory-host-v17-20261230a"
SERVICE, VAR, SCOPE = "channel", "setting", "semantic"
CONTROL_RAM = "databasehost_control.frognet"
HOLD_S = 300.0
SECRETS = os.environ.get("FROGNET_CHANNEL_SECRETS", "/etc/frognet/channel_secrets")

_lock = threading.Lock()
_cur: Optional[dict] = None             # the tuple's JSON as last read (without its ts), None when there is none
_started = False
_listeners: List[Callable[[Optional[dict]], None]] = []
_kick = threading.Event()
_woke: "queue.Queue" = queue.Queue()     # what each wake of the held read brought, for the one thread that takes it up
_parked = False
_rams: dict = {}                         # [A_SETTING_PER_RAM_CONNECTION_V1] a RAM's role name -> its tuple's JSON
_at: dict = {}                           # a RAM's role name -> the one address this node's hosts file puts it at now
_me: Optional[str] = None
_reports: "queue.SimpleQueue" = queue.SimpleQueue()
_ignored: dict = {}                      # a Role -> the last setting for it this end ignored (said once)
_mem: dict = {}                          # [A_ROLES_SETTING_IS_IN_THE_ROLES_OWN_RAM_V1] a Role memory's name -> (stamp, setting) as last read from it
_own: dict = {}                          # [A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] a Role memory's name -> this machine's own cell there, (stamp, setting), as last read
_stamps: dict = {}                       # a Role -> the stamp of the setting this end holds for it
_mem_holds: dict = {}                    # a Role memory's name -> the Event that wakes its hold when it waits for an event
_mem_parked: set = set()                 # the Role memories whose hold was not taken and waits for an event
_mem_refused: set = set()                # those of them whose machine ANSWERED, and said no (see connection_opened)


def _tuples():
    from core import frognet_tuples
    d = os.path.dirname(os.path.abspath(frognet_tuples.__file__))       # [CORE_ON_THE_PATH_V1] as homa_liveness does
    if d not in sys.path:
        sys.path.append(d)
    import frognet_held
    return frognet_tuples, frognet_held


# [A_SETTING_PROVES_ITSELF_V1] John, 2026-11-21 13:05. Nothing stops any member of the network writing any tuple, and
# that is not to be prevented. One forged write matters: a setting with no number turns a Role's encryption off.
# So the setting proves itself, to the ends that have something to protect:
#   1. A setting carries "check": HMAC-SHA384 over the Role's name and the setting's other fields, keyed with the
#      Role's secret on the machine (96 hex characters; [KEY_AND_CHECK_USE_SHA_384_V1], 22 Nov 2026). It
#      works for a setting with no number. Only a machine that holds the Role's secret can make it.
#   2. An end that holds the secret for the Role ignores a setting whose check does not verify: it says why and keeps
#      running the setting it has. An end with no secret for that Role has nothing to verify with and nothing to protect.
#   (There was a rule 3, 13:05 to 17:00 on 21 Nov: ignore a setting whose count of switches is lower than the count
#   running. The count is now a random number the Admin sets, and there is no lower. It is gone.)
# No identity, no signature, no access list. What is checked is the text below, which any language can make the same:
# the Role's name, then each other field as "name=value", sorted by name, one to a line.
def check_text(role: str, value: dict) -> bytes:
    lines = [role.lower()]
    for k in sorted(value):
        if k in ("check", "ts", STAMP):
            continue
        v = value[k]
        lines.append("%s=%s" % (k, ("true" if v else "false") if isinstance(v, bool) else v))
    return "\n".join(lines).encode("utf-8")


def check_of(role: str, value: dict) -> Optional[str]:
    """The check a setting for this Role must carry, or None when this machine holds no secret for the Role."""
    import hashlib
    import hmac
    from core import channel_frame
    try:
        # [A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] the check is keyed with the secret AT THE SETTING'S STEP, worked out in
        # memory from the file. (A step the file has passed cannot be made: SecretStepBehind, a DoesNotOpen.)
        secret = channel_frame.secret_at(role.lower(), int(value.get("step") or 0), SECRETS)[0]
    except channel_frame.DoesNotOpen:
        return None
    # [KEY_AND_CHECK_USE_SHA_384_V1] John, 22 Nov 2026 13:58: HMAC-SHA384 over the Role's name and the setting's other
    # fields (check_text), keyed with the Role's secret: 96 hex characters. Until then it was HMAC-SHA256 under a key
    # made from the secret and the Role's name; the Role's name is in the text that is checked.
    return hmac.new(secret, check_text(role, value), hashlib.sha384).hexdigest()


def memories(role: Optional[str] = None) -> Dict[str, str]:
    """[A_ROLES_SETTING_IS_IN_THE_ROLES_OWN_RAM_V1] The Role memories this node's hosts file names, each with the Role
    its name says (role_of): {memory's name, as the file writes it (a Host is looked up as written): Role}. With a Role: that Role's memories only. A name the file
    puts at two addresses is at neither. Read at an event (a change of the file, a write), never per message."""
    _, H = _tuples()
    at: dict = {}
    as_written: dict = {}
    try:
        with open(H.HOSTS) as f:
            for line in f:
                p = line.split("#", 1)[0].split()
                for name in p[1:]:
                    if role_of(name):
                        at.setdefault(name.lower(), set()).add(p[0])
                        as_written.setdefault(name.lower(), name)
    except OSError as e:
        print("[CHANNEL-SETTING] this node's hosts file could not be read (%s): no Role's memory is known" % e, flush=True)
    want = (role or "").lower()
    return {as_written[n]: role_of(n) for n, a in sorted(at.items()) if len(a) == 1 and (not want or role_of(n) == want)}


# [A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] (John's statement of work "Opportunistic Admin State Propagation", 28 Nov
# 2026, and his answers the same day: the family is the Role's channel setting; "The tuple has an envelope and in that
# is the database timestamp"; "Local tuple means you write it to the ram you own"; a machine "writes its own first,
# then checks for more recent versions".)
#
# A Role's Admin makes ONE write: (channel, setting, <Role>) into one memory of the Role. Nothing is sent to any
# machine. Each machine that hosts a memory of the Role keeps ITS OWN cell of that tuple, in the memory it hosts, at
# the newest setting among the Role's memories: its ends hold a read on each of them already, and when a newer one
# appears the host writes it into its own memory. The ends of every machine take the setting as before (the newest
# cell among the Role's memories); nothing else is done where the read returns.
#
# THE STAMP. A cell's stamp is its envelope's database timestamp, then the cell's id in that store, then the name of
# the memory it is in: (UpdatedAtEpoch, SensorID, memory). It is made once, by the store the Admin's write went into.
# A host's copy carries that stamp in its value ("stamp": [epoch, id, memory]): the copy's own envelope says when
# the COPY was made, and a host that had been away and wrote the old setting it held would otherwise be the newest
# cell there is. So the order is the order of the Admin's writes, and a copy never outranks what it is a copy of.
# Equal timestamps (two Admins in one second, in two memories) are settled by the id and then the memory's name:
# every machine reads the same three values and picks the same cell. The stamp is not in the check and is not part
# of the setting an end runs.
STAMP = "stamp"


def _stamp_of(r: dict, mem: str) -> tuple:
    """A cell's stamp: the one its value carries (a host's copy), else its own envelope's and the memory it is in."""
    v = r.get("data") if isinstance(r.get("data"), dict) else r.get("value")
    c = v.get(STAMP) if isinstance(v, dict) else None
    try:
        if isinstance(c, (list, tuple)) and len(c) == 3:
            return (int(c[0]), int(c[1]), str(c[2]).lower())
        return (int(r.get("UpdatedAtEpoch") or r.get("ts_env") or 0), int(r.get("SensorID") or 0), str(mem or "").lower())
    except (TypeError, ValueError):
        return (0, 0, str(mem or "").lower())


def _cells(rows, scope: str, mem: str) -> list:
    """Every cell of (channel, setting, <scope>) among `rows` that says something: [(stamp, the setting, the row)]."""
    T, _ = _tuples()
    name, out = T.var_name(VAR, scope), []
    for r in rows or []:
        if str(r.get("SensorName") or r.get("name") or "") == name or (r.get("var") == VAR and str(r.get("scope") or "").lower() == scope):
            v = r.get("data") if isinstance(r.get("data"), dict) else r.get("value")
            if isinstance(v, dict):
                v = {k: x for k, x in v.items() if k not in ("ts", STAMP)}
                if v:
                    out.append((_stamp_of(r, mem), v, r))
    return out


def _newest(rows, scope: str, mem: str = ""):
    """The cell of (channel, setting, <scope>) with the newest stamp among `rows`: (stamp, the setting) or None."""
    cells = _cells(rows, scope, mem)
    if not cells:
        return None
    stamp, v, _r = max(cells, key=lambda c: c[0])
    return stamp, v


def _own_cell(rows, scope: str, mem: str):
    """This machine's own cell of the setting among `rows` (the one it wrote: a tuple is one cell for each machine that
    wrote it): (stamp, the setting) or None."""
    T, _ = _tuples()
    mine = [c for c in _cells(rows, scope, mem) if str(c[2].get("SensorAddress") or "") == T.my_ip()]
    if not mine:
        return None
    stamp, v, _r = max(mine, key=lambda c: c[0])
    return stamp, v


def _rams_from_memories() -> tuple:
    """Each Role's setting, from what was last read of its memories: the cell stamped newest among them. Returns
    (Role -> setting, Role -> that cell's stamp)."""
    best: dict = {}
    for mem, cell in _mem.items():
        role = role_of(mem)
        if cell is not None and role and (role not in best or cell[0] > best[role][0]):
            best[role] = cell
    out = {role: cell[1] for role, cell in best.items()}
    for role in [r for r in _learned if r in out]:
        if _is_ahead_of(_learned[role], out[role]):
            continue                                     # [AN_END_THAT_IS_BEHIND_TAKES_WHAT_IT_LEARNED_V1] the cell is the older one
        _learned.pop(role)                               # the Role's own setting is here: what was learned is done with
    out.update(_learned)
    return out, {role: cell[0] for role, cell in best.items()}


def _is_ahead_of(learned_now: Optional[dict], held: Optional[dict]) -> bool:
    """[AN_END_THAT_IS_BEHIND_TAKES_WHAT_IT_LEARNED_V1] John, 28 Nov 2026: "all we have to do is advance the existing
    secret until it has a key that matches the current one, and we're done." New-York-1, 29 Nov 2026: its ends held a
    setting of units at step 249 after the network had moved on. It opened every other node's frames by advancing its
    secret, and went on SENDING under step 249, which nobody could open any more (a secret moves forward only): every
    hold it asked for timed out and every request to a memory on it went unanswered. Its own processes had written
    that step-249 setting into each new memory on it, and it read it back as the Role's. A frame that opened only
    with this machine's secret moved forward is the proof that the Role is at that later step: what was learned
    there is what this end runs, over a setting at a lower step, until a setting at that step or later is read."""
    try:
        # (v16) a setting from before the Role was ever sealed names no step: it is at step 0, and a sealing raises the step
        if not learned_now or not held:
            return False
        # [AN_END_HOLDING_THE_ROLE_UNSEALED_THAT_IS_TOLD_ITS_NUMBER_IS_BEHIND_V1] a number learned, over a setting that has none
        if learned_now.get("learned") and learned_now.get("number") and not held.get("number"):
            return True
        return learned_now.get("step") is not None and int(learned_now["step"]) > int(held.get("step") or 0)
    except (TypeError, ValueError):
        return False


def _kept_though_its_cell_is_gone(every: dict) -> None:
    """[A_MISSING_CELL_CHANGES_NOTHING_V1] A Role's setting that this end holds, and that proved itself, is not given up
    because its cell is no longer in the Role's memory. A store removes every tuple a machine wrote when that machine
    leaves ([WRITER_GONE_V1]); the Admin who wrote a Role's setting may work on another node than the one that hosts
    the Role's memory, and when that node's daemon restarted the cell went, every end read "no setting", and a sealed
    Role went back to unsealed (simulator, 28 Nov 2026). A Role is unsealed by its owner writing a setting that says
    so, which proves itself like any other: never by a cell that is missing. Only a memory the hosts file no longer
    names ends a Role's setting here. Adds what is kept to `every`. Called with _lock held. (The node that hosts the
    memory has the setting in a cell of its own there, which does not go when the Admin's machine does: _keep_local.)"""
    for role, held in _rams.items():
        if role in every or held.get("learned"):
            continue
        if any(role_of(m) == role for m in _mem_holds):  # else the hosts file names no memory of the Role any more
            every[role] = held


def _hosted() -> dict:
    """The Role memories THIS machine hosts: {memory: Role}. The hosts file puts the name at this machine's address."""
    T, H = _tuples()
    me, at = T.my_ip(), {}
    try:
        with open(H.HOSTS) as f:
            for line in f:
                p = line.split("#", 1)[0].split()
                for n in p[1:]:
                    at.setdefault(n.lower(), set()).add(p[0])
    except OSError:
        return {}
    return {mem: role for mem, role in memories().items() if at.get(mem.lower()) == {me}}


_TAKEN_NOT_READ = ()                                 # _put_cell: the store took the write; its stamp was not read back


def _put_cell(mem: str, role: str, value: dict, stamp: Optional[tuple]) -> Optional[tuple]:
    """This machine's cell of a Role's setting in one memory of the Role (a tuple is one cell for each machine that
    writes it, so this replaces what this machine wrote there before, and touches no other machine's cell). `stamp`:
    the stamp the cell carries (a host's copy), or None for a cell that takes its store's own (the Admin's write).
    Returns the cell's stamp, or None when the write was not taken.

    No other machine's cell is removed. Until v12 a write removed the cells that other machines had written before
    it, so the setting was one cell ([THE_NEWEST_CELL_IS_THE_SETTING_V1]). The setting is now the cell with the newest
    stamp, whatever else is there, so an older cell is only an older cell. And removing one lost a write: the Admin
    read the memory, its host rewrote its own cell there with the new setting, and the Admin then removed that cell
    by its id, as the older one it had read (between machines, 28 Nov 2026: Seattle5 was left with no cell of its
    own, and a store tells no one of a removal)."""
    T, _ = _tuples()
    v = {k: x for k, x in value.items() if k not in ("ts", STAMP)}
    if stamp is not None:
        v[STAMP] = [stamp[0], stamp[1], stamp[2]]
    if not T.put(SERVICE, VAR, role, v, dbhost=mem, own=False):
        return None
    rows = T._values_raw(SERVICE, mem, name_like=T.var_name(VAR, role))
    mine = [c for c in _cells(rows, role, mem) if str(c[2].get("SensorAddress") or "") == T.my_ip()]
    if mine:
        return max(c[0] for c in mine)
    # [A_WRITE_THE_STORE_TOOK_IS_TAKEN_V1] 29 Nov 2026. The store answered the write and the read made straight after it
    # does not show this machine's cell. Until now that was reported as "NOT taken": on John's network six of the
    # test's writes said so while all 23 ends held each one and every key moved. The write is taken (the store said
    # so); what the read returned is said here in full, since it is the thing that is not understood.
    print("[CHANNEL-SETTING] %s [A_WRITE_THE_STORE_TOOK_IS_TAKEN_V1] %s: the store of %s answered the write of this machine's "
          "cell (address %s) and the read made after it returned %d row(s) with no such cell: %s"
          % (BUILD, role, mem, T.my_ip(), len(rows or []),
             [(r.get("SensorID"), r.get("SensorName"), r.get("SensorType"), r.get("SensorAddress"), r.get("UpdatedAtEpoch"),
               sorted((r.get("data") or {}).keys()) if isinstance(r.get("data"), dict) else type(r.get("data")).__name__)
              for r in (rows or [])][:12]), flush=True)
    return _TAKEN_NOT_READ


def _keep_local() -> None:
    """[A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] All that is done when a held read on a Role's memory returns, beyond
    the end taking the setting as it always did: for each memory of a Role that THIS machine hosts, its own cell
    there is made the setting this end holds, with that setting's stamp. Nothing is sent to any machine and nothing
    is reported or waited for. The same setting with the same stamp is not written again.

    The order John gave: a machine "writes its own first, then checks for more recent versions". A machine that comes
    to host a memory (the memory moved to it, its store was emptied, it was away) reads its own memory first, finds
    its own cell missing or older than what it holds, and writes what it holds, with the stamp it had. Its reads on
    the Role's other memories then return, and a newer stamp there replaces it. What it wrote never outranks a
    newer setting, because the stamp is the Admin's write's and not the copy's."""
    with _lock:
        owed = []
        for mem, role in _hosted().items():
            held, stamp = _rams.get(role), _stamps.get(role)
            if held is None or held.get("learned") or stamp is None or mem not in _mem:
                continue                                 # nothing held for the Role, or this memory has not been read yet
            if _own.get(mem) != (stamp, held):
                owed.append((mem, role, held, stamp, _own.get(mem)))
    for mem, role, held, stamp, was in owed:
        try:
            at = _put_cell(mem, role, held, stamp)
        except Exception as e:
            print("[CHANNEL-SETTING] %s [A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] %s: this machine's own cell in %s, which it "
                  "hosts, was not written: %r; it is written when a read on a memory of the Role next returns" % (BUILD, role, mem, e), flush=True)
            continue
        if at is None or at is _TAKEN_NOT_READ:
            print("[CHANNEL-SETTING] %s [A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] %s: the write of this machine's own cell in %s "
                  "was not %s; it is written when a read on a memory of the Role next returns"
                  % (BUILD, role, mem, "taken" if at is None else "read back"), flush=True)
            continue
        with _lock:
            _own[mem] = (stamp, held)
        print("[CHANNEL-SETTING] %.6f %s [A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] %s: this machine's own cell in %s, which it hosts, "
              "now holds %s stamped %s (it held %s)"
              % (time.time(), BUILD, role, mem, json.dumps({k: x for k, x in held.items() if k != "check"}, sort_keys=True), list(stamp),
                 "none" if was is None else "the setting stamped %s" % (list(was[0]),)), flush=True)


# [AN_END_THAT_HAS_JUST_STARTED_LEARNS_THE_NUMBER_V1] role -> {"number", "protection", "learned": True}. An end holding no
# setting for a sealed Role cannot read the setting: it is in the Role's memory, behind the Role's key. It is told
# the number in the clear (a refusal's [SEALED_AT_NUMBER n], or the far end's own statement on the connection), seals
# from the secret this machine holds, advanced until a frame opens (core/channel_frame.py), and then reads the
# setting like any end. What is learned is never written anywhere, is not reported as held, and is dropped when the
# Role's own setting, which proves itself, arrives.
_learned: dict = {}


def _default_driver() -> str:
    from core import channel_carrier
    return channel_carrier.DEFAULT_DRIVER


def learned(role: str, number: int, protection: Optional[str] = None, step: Optional[int] = None, secret: Optional[bytes] = None) -> bool:
    """The far end stated `number` for a Role this process holds no proved setting for; with `secret`, a frame has
    opened under the key that secret (at `step`) gives and `protection`. True when this changed what this end runs."""
    role = (role or "").lower()
    if not role or not number:
        return False
    with _lock:
        held = _rams.get(role)
        # [AN_END_HOLDING_THE_ROLE_UNSEALED_THAT_IS_TOLD_ITS_NUMBER_IS_BEHIND_V1] (2 Dec 2026) An end that holds the Role's
        # own setting with no number (not sealed) and is told a number is behind: the Role has been sealed since. Until
        # frame v18 such an end was told REJECTED by the frame and sent again, sealed; John ruled that out ("no ack, no
        # resend"; a plain message for a sealed Role is "a hacker trying to break in": not taken, not answered). A machine
        # back from being away then kept the setting it left with, sent plain, and was never taken (simulator,
        # admin_state_tier step 3). The daemon's refusal of a request outside the frame already states the number
        # ([A_REFUSAL_STATES_THE_NUMBER_V1]); this end now takes it, seals, and reads the Role's own setting like any end.
        unsealed_and_told = held is not None and not held.get("learned") and not held.get("number") and step is None
        if held is not None and not held.get("learned") and not unsealed_and_told and not _is_ahead_of({"step": step}, held):
            return False                                 # this end holds the Role's own setting, and it is not behind
        behind = held if held is not None and not held.get("learned") and step is not None else None
        stale = held is not None and not held.get("learned") and step is None
        new = {"number": int(number), "protection": protection or (held or {}).get("protection") or "aes-256-gcm",
               # the protocol: any the frame carries is read by the far end (each message says its protocol's word);
               # the carrier's default is used until the Role's own setting names one
               "driver": (held or {}).get("driver") or _default_driver(), "learned": True}
        if step is not None:
            new["step"] = int(step)
        new = {k: x for k, x in new.items() if x is not None}
        if new == held and (secret is None or _secrets.get(role) == (step, secret)):
            return False
        _learned[role] = new
        if secret is not None and step is not None:
            _secrets[role] = (int(step), secret)
    if behind is not None:
        print("[CHANNEL-SETTING] %.6f %s [AN_END_THAT_IS_BEHIND_TAKES_WHAT_IT_LEARNED_V1] %s: this end held the setting of step %s "
              "(number %s) and a frame from the far end opened only with this machine's secret moved forward to step %d: the Role "
              "is at number %d, step %d, %s. This end runs that from here, until it reads a setting at that step or later"
              % (time.time(), BUILD, role, behind.get("step"), behind.get("number"), int(step), int(number), int(step), new["protection"]), flush=True)
    else:
        print("[CHANNEL-SETTING] %.6f %s [AN_END_THAT_HAS_JUST_STARTED_LEARNS_THE_NUMBER_V1] %s: this end %s and was "
              "told its number, %d: it seals with %s%s until the Role's own setting is read"
              % (time.time(), BUILD, role, "holds it not sealed, which is behind," if stale else "holds no setting for it", int(number), new["protection"],
                 " and this machine's secret advanced in memory to step %d" % step if secret is not None and step is not None else ""), flush=True)
    with _lock:
        every, _stamps_now = _rams_from_memories()
        _kept_though_its_cell_is_gone(every)
    _take(_cur, "the far end stated %s's number" % role, every)
    return True


def read_setting(role: str) -> Optional[dict]:
    """One read, now, of a Role's setting from the Role's own memories (the owner's tool and the tests use it): the
    cell stamped newest among them, None when no memory of the Role holds one."""
    T, _ = _tuples()
    best = None
    for mem in memories(role):
        try:
            cell = _newest(T._values_raw(SERVICE, mem, name_like=T.var_name(VAR, role.lower())), role.lower(), mem)
        except Exception as e:
            print("[CHANNEL-SETTING] %s the setting of %s was not read from its memory %s: %r" % (BUILD, role, mem, e), flush=True)
            continue
        if cell is not None and (best is None or cell[0] > best[0]):
            best = cell
    return best[1] if best else None


def reports(role: Optional[str] = None) -> Dict[str, dict]:
    """What each end says it runs: {<ip>:<process>.<pid>: its report}. For a Role: read from the Role's memories (an
    end writes its report into each); with none: the reports in the ControlRam, which are for traffic of no Role."""
    T, _ = _tuples()
    out: Dict[str, dict] = {}
    for where in (list(memories(role)) if role else [CONTROL_RAM]):
        try:
            for r in T.get(SERVICE, "at", dbhost=where):
                scope = str(r.get("scope") or "")
                of, tilde, end = scope.partition("~")           # [A_REPORT_NAMES_ITS_ROLE_V1] "<Role>~<end>" in a Role's memory
                if isinstance(r.get("value"), dict) and ((of == role and tilde) if role else not tilde):
                    out.setdefault(end if role else scope, r["value"])
        except Exception as e:
            print("[CHANNEL-SETTING] %s the ends' reports were not read from %s: %r" % (BUILD, where, e), flush=True)
    return out


def _put_setting(dbhost: str, scope: str, value: dict) -> bool:
    T, _ = _tuples()
    ok = bool(T.put(SERVICE, VAR, scope, value, dbhost=dbhost, own=False))
    if ok:
        # [THE_NEWEST_CELL_IS_THE_SETTING_V1] the cells of this setting that other machines wrote before this one are
        # superseded: removed, so the setting is one cell again. Only cells the store puts BEFORE this machine's are
        # removed, so of two machines writing at once exactly one cell is left, the one every end takes.
        try:
            name = T.var_name(VAR, scope)
            cells = oldest_first([r for r in T._values_raw(SERVICE, dbhost, name_like=name) if str(r.get("SensorName") or "") == name])
            mine = max((i for i, r in enumerate(cells) if str(r.get("SensorAddress") or "") == T.my_ip()), default=None)
            for r in (cells[:mine] if mine is not None else []):
                if str(r.get("SensorAddress") or "") != T.my_ip() and T._delete_by_id(dbhost, r.get("SensorID")):
                    print("[CHANNEL-SETTING] %s [THE_NEWEST_CELL_IS_THE_SETTING_V1] the setting of %s in %s written earlier from %s "
                          "is superseded by this write and removed" % (BUILD, scope, dbhost, r.get("SensorAddress")), flush=True)
        except Exception as e:                       # not removed now: every end takes the newest cell all the same
            print("[CHANNEL-SETTING] %s an earlier writer's setting of %s in %s was not removed (%s: %s); the ends take the "
                  "newest one, and the next write removes it" % (BUILD, scope, dbhost, type(e).__name__, e), flush=True)
    return ok


def _nothing_of_a_role_is_left_in_the_controlram(role: str) -> None:
    """[A_ROLES_SETTING_IS_IN_THE_ROLES_OWN_RAM_V1] A network that ran a build before v11 has (channel, setting, <Role>)
    cells in its ControlRam. No build from v11 on reads them; the owner's next write of the Role removes them."""
    T, H = _tuples()
    try:
        # [THE_CONTROLRAM_AND_A_MEMORY_ON_ONE_NODE_ARE_ONE_STORE_V1] On the node that is the ControlRam, a Role's memory
        # is the same store: the cell "in the ControlRam" there IS the Role's setting in its own memory. Removing it
        # removed the setting just written (simulator, 28 Nov 2026: Seattle3B is the ControlRam and hosts assessment
        # and compute; every end took the setting, held again, was handed no rows, and went back to unsealed).
        at: dict = {}
        with open(H.HOSTS) as f:
            for line in f:
                p = line.split("#", 1)[0].split()
                for n in p[1:]:
                    at.setdefault(n.lower(), set()).add(p[0])
        if at.get(CONTROL_RAM.lower(), set()) & set().union(*[at.get(m.lower(), set()) for m in memories(role)] or [set()]):
            return
        name = T.var_name(VAR, role)
        for r in T._values_raw(SERVICE, CONTROL_RAM, name_like=name):
            if str(r.get("SensorName") or "") == name and r.get("SensorID") is not None and T._delete_by_id(CONTROL_RAM, r["SensorID"]):
                print("[CHANNEL-SETTING] %s the setting of %s that an earlier build kept in the ControlRam is removed: it is "
                      "in the Role's own memories now" % (BUILD, role), flush=True)
    except Exception as e:
        print("[CHANNEL-SETTING] %s an earlier build's setting of %s was not looked for in the ControlRam (%r); the next "
              "write of the Role looks again" % (BUILD, role, e), flush=True)


def write(value: dict, dbhost: str = CONTROL_RAM, ram: Optional[str] = None) -> bool:
    """The owner's act: set a Role's channel (`ram`: the Role), or with none the setting of traffic that belongs to no
    Role. A Role's setting is written with its check, which only a machine holding that Role's secret can make: the
    owner's tool runs on one. own=False: the tuple outlives the process that wrote it."""
    T, _ = _tuples()
    value = {k: v for k, v in dict(value).items() if k != "check"}
    if ram:
        c = check_of(ram, value)
        if c is None:
            print("[CHANNEL-SETTING] this machine holds no secret for %r: a setting written from here carries no check, "
                  "and the ends that hold the secret will ignore it" % ram, flush=True)
        else:
            value["check"] = c
    if not ram:
        # [THE_SYSTEMS_OWN_CHANNEL_IS_SEALED_V1] (John, 5 Dec 2026: the SystemRam and the ControlRam sealed.) The system's
        # own setting carries a check too, made with the network's secret (channel_secrets/default) at the setting's
        # step, as a Role's is made with the Role's. An end that holds the network's secret takes no sealing, key or
        # cipher for the system's traffic that does not carry it.
        c = check_of("", value)
        if c is not None:
            value["check"] = c
        return _put_setting(dbhost, SCOPE, value)        # traffic of no Role: the system's own setting, in the ControlRam
    # [A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] ONE write, into one memory of the Role: the one this machine hosts
    # when it hosts one ("the ram you own"), else the first by name that its hosts file names. Nothing is written to
    # the other memories from here: the machine that hosts each one takes it into its own (_keep_local), and every end
    # takes the newest cell among the Role's memories. `dbhost` is not consulted for a Role. (Until v12 the owner
    # wrote the setting into every memory of the Role, one write to each machine.)
    role = ram.lower()
    mems = sorted(memories(role), key=str.lower)
    if not mems:
        print("[CHANNEL-SETTING] %s NOT written: this node's hosts file names no memory of the Role %r (a Role's setting "
              "is kept in the Role's own memories: <app>Host.frognet, <team>Host.<app>)" % (BUILD, ram), flush=True)
        return False
    mem = ([m for m in mems if m in _hosted()] or mems)[0]
    # the newest stamp this machine can read among the Role's memories now; a memory that does not answer is said
    # [THE_MEMORIES_ARE_READ_AT_ONCE_V1] 29 Nov 2026: one after another, across John's network (8 memories on 7 nodes),
    # these reads were most of the 5 to 8 s a change took from the command to the last end.
    seen, got = None, {}

    def _read(m):
        try:
            got[m] = _newest(T._values_raw(SERVICE, m, name_like=T.var_name(VAR, role)), role, m)
        except Exception as e:
            got[m] = e
    readers = [threading.Thread(target=_read, args=(m,), daemon=True) for m in mems]
    for t in readers:
        t.start()
    for t in readers:
        t.join()
    for m in mems:
        cell = got.get(m)
        if isinstance(cell, Exception):
            print("[CHANNEL-SETTING] %s %s's memory %s did not answer the read made before the write (%s: %s)" % (BUILD, role, m, type(cell).__name__, cell), flush=True)
            continue
        if cell is not None and (seen is None or cell[0] > seen):
            seen = cell[0]
    at = _put_cell(mem, role, value, None)
    if at is None:
        print("[CHANNEL-SETTING] %s the setting of %s was NOT taken by its memory %s" % (BUILD, role, mem), flush=True)
        return False
    if at is _TAKEN_NOT_READ:
        print("[CHANNEL-SETTING] %.6f %s [A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] %s: one write, into %s, taken; the stamp its "
              "store gave it was not read back, so it is not compared with the stamps of the Role's other memories"
              % (time.time(), BUILD, role, mem), flush=True)
        _nothing_of_a_role_is_left_in_the_controlram(role)
        return True
    if seen is not None and at <= seen:
        # [AN_ADMINS_WRITE_IS_THE_NEWEST_V1] The store this write went into stamped it no later than a setting already
        # in the Role's memories: that one was stamped by another store, whose clock is ahead of this one's (a node
        # that started with no network has whatever time it woke with). By the stores' timestamps alone the Admin's
        # write would lose to the setting it replaces, on every machine. So this cell carries its stamp, one second
        # past the newest stamp the Admin's machine read: the order of an Admin's writes is the order they were made
        # in, whatever the stores' clocks say.
        later = (seen[0] + 1, at[1], mem.lower())
        print("[CHANNEL-SETTING] %s [AN_ADMINS_WRITE_IS_THE_NEWEST_V1] %s: %s stamped this write %s, and the Role's memories "
              "already hold a setting stamped %s (another store's clock is ahead of this one's by %d s or more): this "
              "write carries the stamp %s" % (BUILD, role, mem, list(at), list(seen), seen[0] - at[0], list(later)), flush=True)
        at = _put_cell(mem, role, value, later)
        if at is None:
            print("[CHANNEL-SETTING] %s the setting of %s was NOT taken by its memory %s" % (BUILD, role, mem), flush=True)
            return False
        if at is _TAKEN_NOT_READ:
            at = later
    print("[CHANNEL-SETTING] %.6f %s [A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] %s: one write, into %s, stamped %s; each machine "
          "that hosts a memory of the Role takes it into its own" % (time.time(), BUILD, role, mem, list(at)), flush=True)
    _nothing_of_a_role_is_left_in_the_controlram(role)
    return True


# [A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] role -> (step, the Role's own secret at that step): the secret that goes with the
# setting THIS PROCESS holds. Keys are computed from it (secret_in_use), not from whatever step the file has reached:
# another process of this machine can move the file a step before this one has taken that setting.
_secrets: Dict[str, tuple] = {}


def secret_in_use(role: str) -> bytes:
    """The secret this process computes a Role's keys from: the Role's own at the step of the setting it holds, or,
    for a Role on the network's secret or one this process holds no stepped setting for, the file as it is."""
    from core import channel_frame
    held = _secrets.get((role or "").lower())
    return held[1] if held else channel_frame.secret_of((role or "").lower(), SECRETS)


def step_in_use(role: str) -> Optional[int]:
    """The step of a Role's own secret that this process is on, or None (a Role on the network's secret has none)."""
    held = _secrets.get((role or "").lower())
    return held[0] if held else None


def _proved(role: str, new: dict, held: Optional[dict]) -> Optional[str]:
    """Why this end ignores a setting for a Role, or None when it takes it.

    [A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] John, 22 Nov 2026 23:48. Only for a Role with its own secret file; the
    default secret never moves. The setting has "step", a count. On seeing step s this machine works out, in memory,
    secret(s) from the secret its file holds, one HMAC for each step it missed. Then, in this order:
      1. the setting's check is verified under secret(s). If it fails the setting is ignored, logged, and NOTHING is
         written;
      2. secret(s) is written with its step over the Role's file, whole, and secret(s-1) is erased;
      3. keys in use stay in memory until each direction passes its switch call, as at any switch (core/channel_frame).
    A setting whose step is lower than the file's is ignored and logged."""
    import hashlib
    import hmac
    from core import channel_frame
    role = role.lower()
    step = int(new.get("step") or 0)
    try:
        secret, at, own = channel_frame.secret_at(role, step, SECRETS)
    except channel_frame.SecretStepBehind as e:
        return "%s: a setting does not take a Role's secret back" % e
    except channel_frame.DoesNotOpen:
        return None                                  # no secret here: nothing to verify with, nothing to protect
    want = hmac.new(secret, check_text(role, new), hashlib.sha384).hexdigest()
    if not hmac.compare_digest(str(new.get("check") or ""), want):
        return ("its check does not verify against this machine's secret for %s%s; nothing is written"
                % (role, " at step %d" % step if own else ""))
    if own:
        if step > at:
            wrote = channel_frame.keep_secret(role, secret, step, SECRETS)
            print("[CHANNEL-SETTING] %s [A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] %s: the setting is at step %d and this "
                  "machine's secret was at step %d: %s (hash %s)"
                  % (BUILD, role, step, at,
                     "moved forward %d step(s), written over the Role's file, and the earlier secret erased" % (step - at)
                     if wrote else "another process of this machine had already written it",
                     channel_frame.secret_fingerprint(secret)), flush=True)
        _secrets[role] = (step, secret)
    return None


def oldest_first(rows) -> list:
    """[THE_NEWEST_CELL_IS_THE_SETTING_V1] A tuple is one cell for each machine that wrote it. A Role's setting written
    from two nodes (an Admin at each, or John at two terminals, 22 Nov 2026) is therefore two cells with one name, and
    the store hands them back in no order it promises: every end took whichever came last, which was the cell made
    last, not the one written last. Found by the full test between machines, 23 Nov 2026. The setting is the cell the
    STORE stamped newest (its own clock, the same for every end; then the cell made later): put last here, so each
    reader below, which lets the last one stand, takes it. The writer removes the cells its write supersedes
    (write, below), so two cells are only ever there for a moment."""
    def when(r):
        try:
            return (int(r.get("UpdatedAtEpoch") or r.get("ts_env") or 0), int(r.get("SensorID") or 0))
        except (TypeError, ValueError):
            return (0, 0)
    return sorted(rows or [], key=when)                 # (a stable sort: rows it cannot tell apart keep their order)


def _value_of(rows) -> Optional[dict]:
    T, _ = _tuples()
    name = T.var_name(VAR, SCOPE)
    for r in reversed(oldest_first(rows)):
        if str(r.get("SensorName") or r.get("name") or "") == name or (r.get("var") == VAR and r.get("scope") == SCOPE):
            v = r.get("data") if isinstance(r.get("data"), dict) else r.get("value")
            if isinstance(v, dict):
                v = dict(v); v.pop("ts", None)
                return v
    return None


def _rams_of(rows) -> dict:
    """[A_SETTING_PER_RAM_CONNECTION_V1] every (channel, setting, <role name>) tuple that says something."""
    T, _ = _tuples()
    pre, out = T.var_name(VAR, ""), {}
    for r in oldest_first(rows):
        n = str(r.get("SensorName") or r.get("name") or "")
        scope = n[len(pre):] if n.startswith(pre) else (str(r.get("scope") or "") if r.get("var") == VAR else "")
        v = r.get("data") if isinstance(r.get("data"), dict) else r.get("value")
        if scope and scope != SCOPE and isinstance(v, dict):
            v = dict(v); v.pop("ts", None)
            if v:
                out[scope.lower()] = v
    return out


def _where() -> None:
    """Where this node's hosts file puts each RAM that has a tuple of its own. Read at a change of the tuples and at
    each hosts event, never per message."""
    global _at
    if not _rams:
        _at = {}
        return
    _, H = _tuples()
    at: dict = {}
    try:
        with open(H.HOSTS) as f:
            for line in f:
                p = line.split("#", 1)[0].split()
                for name in p[1:]:
                    if name.lower() in _rams:
                        at.setdefault(name.lower(), set()).add(p[0])
    except OSError as e:
        print("[CHANNEL-SETTING] this node's hosts file could not be read (%s): no RAM's own setting is used" % e, flush=True)
    _at = {n: next(iter(a)) for n, a in at.items() if len(a) == 1}       # a role with two addresses is at neither


def role_of(name: Optional[str]) -> str:
    """[THE_SETTING_IS_THE_ROLES_V1] The Role a memory's name says (the design's 11.1, version 0.2: "the tuple is keyed
    by the Role"). A Role's memory is an application memory (core/app_hosts.py): a Team's is <team>Host.<app> and the
    application's own is <app>Host.frognet, so the Role is the name before "Host.". "" for anything else: an address,
    the SystemRam, the ControlRam."""
    n = str(name or "").strip().lower()
    if n.startswith("["):
        return ""
    n = n.split(":", 1)[0]
    head, dot, _rest = n.partition("host.")
    if not dot or not head or "." in head or head in ("database", "frognet") or n.startswith("databasehost"):
        return ""
    return head


def ram_of(name: Optional[str]) -> str:
    """The Role a request is for, when that Role has a setting tuple of its own, (channel, setting, <Role>): read from
    the name the request itself gives (its Host). "" for anything else: that request is traffic of no Role, under
    (channel, setting, semantic)."""
    current()
    r = role_of(name)
    return r if r in _rams else ""


def setting_of(role: Optional[str]) -> Optional[dict]:
    """A Role's channel setting as this process holds it: {driver, seed, protection, switches}. With no Role, the
    setting of traffic that belongs to none, (channel, setting, semantic)."""
    s = current()
    return _rams.get(role.lower()) if role else s


RUNNING: Optional[Callable[[], dict]] = None     # the carrier's: {Role: what this process is sending under} (core/channel_carrier.py)


def report() -> None:
    """This end says what it is running now (its own tuple, (channel, at, ...)). The tuple has one writer in this
    process, the reporter's thread: whoever calls this hands it the word that something changed, and it writes the
    report as things stand when it gets there. Reports therefore leave in order and the last one is the latest."""
    start()
    _reports.put(1)


def _remove_reports_of_processes_that_ended() -> None:
    """[A_REPORT_ENDS_WITH_ITS_PROCESS_V1] Found on John's network, 22 Nov 2026: `channel_admin set units --seal` said
    "NOT every end is on it ... Behind: 10.251.251.1:proxy_main.py.103110, 10.251.251.1:proxy_main.py.91684". Those
    were reports of proxies that had been restarted. A process removes its own report when it exits; a process that
    is stopped while its ControlRam cannot be reached (on the ControlRam's own node, both are restarted together)
    leaves it, and the Admin's command then waits for an end that is not there.

    Once, when this process first reports: every report written from THIS node whose process is no longer running is
    removed. Only this node's reports are touched, and only for a pid this node says is gone (/proc/<pid>), so it is
    not racy across nodes. FrogNet has no reaper; this is the next process on the node tidying after the last."""
    try:
        T, _ = _tuples()
        mine = "%s:" % T.my_ip()
        pre = T.var_name("at", "")
        gone = []
        for where in [CONTROL_RAM] + list(memories()):       # (a Role's reports are in the Role's memories)
            for row in T._values_raw(SERVICE, where):
                name = str(row.get("SensorName") or "")
                pid = name.rsplit(".", 1)[-1]
                end = name[len(pre):].rpartition("~")[2] if name.startswith(pre) else ""    # "<end>", or "<Role>~<end>"
                if end.startswith(mine) and pid.isdigit() and int(pid) != os.getpid() and not os.path.exists("/proc/%s" % pid) \
                        and row.get("SensorID") is not None and T._delete_by_id(where, row["SensorID"]) \
                        and end not in gone:
                    gone.append(end)
        if gone:
            print("[CHANNEL-SETTING] %s [A_REPORT_ENDS_WITH_ITS_PROCESS_V1] removed the report(s) of %d process(es) of "
                  "this node that are no longer running: %s" % (BUILD, len(gone), ", ".join(sorted(gone))), flush=True)
    except Exception as e:
        print("[CHANNEL-SETTING] the reports of this node's ended processes were not looked for: %r; they are looked "
              "for when a process of this node next starts" % (e,), flush=True)


def _reporter() -> None:
    first = True
    while True:
        _reports.get()
        if first:
            first = False
            _remove_reports_of_processes_that_ended()
        while True:                                  # several changes at once are one report
            try:
                _reports.get_nowait()
            except queue.Empty:
                break
        _say_where_i_am(None)


def setting_for(host: Optional[str], ram: Optional[str] = None) -> Optional[dict]:
    """The setting of this node's connection for the memory `ram` (John, 2026-11-21: "The setting in a tuple": it is
    the tuple (channel, setting, <the memory's name>), so it is read by that name). With no memory named, or one that
    has no tuple of its own, the channel's. Until 21 Nov this looked for a RAM at the address `host` and used the first
    by name: two memories on one machine then had one setting, and a request for a memory with no tuple of its own
    went under another memory's because it was on the same machine. `host` is not consulted any more."""
    s = current()
    if ram:
        r = _rams.get(ram.lower())
        if r is not None:
            return r
    return s


def here(ram: Optional[str] = None) -> Optional[dict]:
    """The setting of what ARRIVES at this machine for the memory `ram` (the connection says which, when it is for
    one): that memory's tuple. With no memory named: the channel's."""
    return setting_for(None, ram)


def read_here(ram: Optional[str] = None) -> Optional[dict]:
    read_now()
    return here(ram)


def _take(v: Optional[dict], how: str, rams: Optional[dict] = None) -> None:
    global _cur, _rams
    if rams is not None:
        kept = {}
        for role, new in rams.items():
            held = _rams.get(role)
            if new.get("learned"):                   # not the Role's setting: what this end runs until it has read it
                kept[role] = new
                continue
            why = None if new == held else _proved(role, new, held)
            if why is None:
                kept[role] = new
                _ignored.pop(role, None)
                continue
            if _ignored.get(role) != new:            # said once for each setting ignored, not at every read
                _ignored[role] = new
                print("[CHANNEL-SETTING] %.6f %s [A_SETTING_PROVES_ITSELF_V1] a setting for %s is IGNORED: %s. This end keeps "
                      "running %s" % (time.time(), BUILD, role, why, json.dumps({k: x for k, x in (held or {}).items() if k != "check"}, sort_keys=True)
                                      if held else "with no setting for it"), flush=True)
                report()                             # [AN_END_SAYS_WHAT_IT_IGNORED_V1] (see _say_where_i_am)
            if held is not None:
                kept[role] = held
        rams = kept
    # [THE_SYSTEMS_OWN_CHANNEL_IS_SEALED_V1] the system's own setting proves itself as a Role's does, with the network's
    # secret. It is asked to when it seals, or when what this end holds is sealed: a setting that neither is nor
    # replaces a sealed one (a protocol named for an unsealed network, as before 5 Dec) is taken as it always was.
    if v is not None and v != _cur and not v.get("learned") and (v.get("number") or v.get("check") or (_cur or {}).get("number")):
        why = _proved("", v, _cur)
        if why is not None:
            if _ignored.get("") != v:
                _ignored[""] = v
                print("[CHANNEL-SETTING] %.6f %s [A_SETTING_PROVES_ITSELF_V1] a setting for the system's own traffic (the SystemRam's and the "
                      "ControlRam's) is IGNORED: %s. This end keeps running %s" % (time.time(), BUILD, why.replace("for  ", "for the network ").replace("secret for ;", "network secret;"),
                      json.dumps({k: x for k, x in (_cur or {}).items() if k != "check"}, sort_keys=True) if _cur else "with no setting for it"), flush=True)
            v = _cur
        else:
            _ignored.pop("", None)
    with _lock:
        new_rams = rams is not None and rams != _rams
        if v == _cur and not new_rams:
            return
        if new_rams:
            _rams = rams
            _where()
            print("[CHANNEL-SETTING] %.6f %s %s: [A_SETTING_PER_RAM_CONNECTION_V1] RAMs with a setting of their own: %s; at %s"
                  % (time.time(), BUILD, how, json.dumps(_rams, sort_keys=True) if _rams else "none", json.dumps(_at, sort_keys=True)), flush=True)
        changed = v != _cur
        _cur = v
        hear = list(_listeners)
    if changed:
        print("[CHANNEL-SETTING] %.6f %s %s: the channel is now %s" % (time.time(), BUILD, how, json.dumps(v, sort_keys=True)), flush=True)
    for fn in hear:                                  # the carrier puts its calls into its streams here, before the report
        try:
            fn(v)
        except Exception as e:
            print("[CHANNEL-SETTING] a listener raised %s: %r" % (type(e).__name__, e), flush=True)
    report()


def _proxy_started() -> None:
    """[THE_NODES_PROXY_STARTING_IS_AN_EVENT_V1] This node's proxy has started. Every hold of this process is asked for
    through it, so a hold that was refused while it was not there is taken now. Found 30 Dec 2026 (simulator,
    roles_exercise_tier --step admin-restart, every run): the daemon and the proxy of a node were restarted together,
    the daemon asked for its holds before the proxy listened, and each hold on a Role's memory then waited for the hosts
    file to be rewritten or for a connection to that memory's machine. The daemon did not report for the Role, and the
    Admin's command counted it behind."""
    _kick.set()
    for ev in list(_mem_holds.values()):
        ev.set()


def _hosts_watch() -> None:
    """The network event: the hosts file was rewritten. It wakes the hold when the hold is waiting for an event."""
    _, H = _tuples()
    ino = H._Inotify(os.path.dirname(H.HOSTS) or "/")
    while True:
        if os.path.basename(H.HOSTS) in ino.names():     # names() blocks in read()
            with _lock:
                _where()                                 # [A_SETTING_PER_RAM_CONNECTION_V1] a role may have moved
            _kick.set()
            _hold_the_memories()                         # a Role's memory may have come, gone or moved


# [A_REPORT_NOT_WRITTEN_IS_WRITTEN_AT_THE_NEXT_EVENT_V1] this end's report has not reached the ControlRam. True from
# the start: an end says it is there, running nothing yet, when its held read first returns, and not only once a
# setting has changed (found between machines, 22 Nov: the Admin's first write counted the ends that happened to
# have used the channel).
_report_owed = True


def builds() -> str:
    """[AN_END_SAYS_ITS_BUILD_V1] The builds of the protocol layer's parts in this process, as one line. Each end puts
    it in its report; the hardware test (core/channel_test.py) fails an end whose line is not the controller's."""
    from core import channel_frame, held_fire
    return " ".join((BUILD, channel_frame.BUILD, held_fire.BUILD))


def _say_where_i_am(v: Optional[dict]) -> None:
    """[AN_END_SAYS_WHAT_IT_RUNS_V1] this end's own capability tuple, (channel, at, <its address>:<its process>): the
    setting it is running. The owner reads these (a held read) before it takes away something an end may still be
    using, so no end is ever sent what it does not accept. The process that wrote it removes it when it stops."""
    global _report_owed
    try:
        T, _ = _tuples()
        if True:                                     # (on the reporter's thread: the one writer of this tuple)
            # what this end HOLDS for each Role: the protocol, the algorithm, the count, whether it is sealed. Never
            # the seed, and never a key: "A report never contains a key or a seed" (the design's 3, step 4).
            v = _cur
            holds = {role: {"driver": x.get("driver"), "protection": x.get("protection") or ("aes-256-gcm" if x.get("number") else ""),
                            "number": int(x.get("number") or 0), "sealed": bool(x.get("number")),
                            # [A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] "Each end's report carries its step": the step of
                            # the Role's own secret this process is on (none for a Role on the network's secret)
                            **({"step": step_in_use(role)} if step_in_use(role) is not None else {})}
                     for role, x in _rams.items() if not x.get("learned")}       # what was learned is not a setting held
            # [AN_END_SAYS_WHAT_IT_IGNORED_V1] 23 Nov 2026. A machine that does not hold a Role's own secret cannot
            # verify that Role's setting and ignores it; that is right, it does not carry the Role. It says so here,
            # naming the setting it ignored by its number, protocol and step, so the owner's page can tell an end that
            # will never take the setting from one that has not taken it yet. (No reason and no secret is written.)
            for role, x in list(_ignored.items()):
                holds.setdefault(role, {})["ignored"] = {"number": int(x.get("number") or 0), "driver": x.get("driver"),
                                                         "step": int(x.get("step") or 0)}
            me = "%s:%s.%d" % (T.my_ip(), os.path.basename(sys.argv[0]) or "py", os.getpid())
            running = RUNNING() if RUNNING is not None else None
            # [A_ROLES_SETTING_IS_IN_THE_ROLES_OWN_RAM_V1] in the ControlRam this end says only what it runs for traffic
            # of no Role, and its build; it names no Role there. What it holds and runs for a Role it says in that
            # Role's own memories, each of them, and nowhere else.
            what = {"is": {k: x for k, x in (v or {}).items() if k != "check"} if v is not None else None, "build": builds()}
            ok = bool(T.put(SERVICE, "at", me, what, dbhost=CONTROL_RAM, own=True))
            if not ok:
                print("[CHANNEL-SETTING] this end's own tuple (what it runs) was not taken by the ControlRam; it is written "
                      "again when this end's held read next returns", flush=True)
            for mem, role in memories().items():
                if mem in _mem_parked:
                    continue                             # its machine does not answer: the report is written there when its hold is next taken (_run_memory)
                mine = {"build": builds()}
                if role in holds:
                    mine["rams"] = {role: holds[role]}
                if running is not None:
                    # [AN_END_REPORTS_WHAT_IT_RUNS_V1] the design's 10.6: the protocol, the count of switches and the
                    # algorithm this end is sending under now for the Role. No key and no seed.
                    mine["running"] = {role: running[role]} if role in running else {}
                # [A_REPORT_NAMES_ITS_ROLE_V1] several memories of one node are one store (seen in the simulator, 28 Nov
                # 2026: Seattle3B hosts assessment, compute and instructor; an end's three reports were one cell and
                # the last written was the only one read). So a Role's report is named for the Role and the end.
                taken = False
                for again in range(4):
                    taken = bool(T.put(SERVICE, "at", "%s~%s" % (role, me), mine, dbhost=mem, own=True))
                    # [A_REPORT_REFUSED_FOR_THE_SEAL_IS_WRITTEN_AGAIN_V1] between machines, 28 Nov 2026 (the Roles
                    # exercise, about one run in ten): a Role had just been sealed; this end held the setting, and
                    # its node's proxy held it too but was 57 ms from sealing with it. The report went out
                    # unsealed and the memory's daemon refused it, 403 [SEALED_AT_NUMBER n]. It was owed to "a held
                    # read of this end next returning", and none did: the Admin's command waited 60 s for the end's
                    # report and counted it behind. As for the hold (_run_memory): that refusal is the event. It
                    # came back through this node's proxy, which seals for the Role from there on: the report is
                    # written again at once, three times at most, and after that it is owed as before.
                    told = None if taken else re.search(r"\[SEALED_AT_NUMBER (\d+)\]", getattr(T, "last_put_failure", lambda: "")())
                    if taken or not told or again == 3:
                        break
                    learned(role, int(told.group(1)))
                    print("[CHANNEL-SETTING] %s [A_REPORT_REFUSED_FOR_THE_SEAL_IS_WRITTEN_AGAIN_V1] this end's report for the "
                          "Role %s was refused by its memory %s because the Role is sealed (number %s); written again now "
                          "(%d of 3)" % (BUILD, role, mem, told.group(1), again + 1), flush=True)
                if not taken:
                    ok = False
                    print("[CHANNEL-SETTING] %s this end's report for the Role %s was not taken by its memory %s; it is "
                          "written again when a held read of this end next returns" % (BUILD, role, mem), flush=True)
        _report_owed = not ok
    except Exception as e:
        _report_owed = True
        print("[CHANNEL-SETTING] this end's own tuple (what it runs) was not written: %r; it is written again when this "
              "end's held read next returns" % (e,), flush=True)


def _run() -> None:
    global _parked
    T, H = _tuples()
    seen = None
    threading.Thread(target=_hosts_watch, daemon=True, name="channel-setting-hosts").start()
    try:
        H.holder().when_proxy_starts.append(_proxy_started)
    except H.HoldError:
        pass                                             # no held reads on this machine: there is nothing to take again
    while True:
        # [AN_EVENT_DURING_THE_ATTEMPT_IS_NOT_LOST_V1] cleared BEFORE the hold is tried, not after it fails: found
        # between machines, 22 Nov 2026, once the read was held from the process's start. The hosts file was rewritten
        # while the hold was failing, the event was then cleared, and the end waited for an event that had come.
        _kick.clear()
        try:
            rows = H.wait_change(SERVICE, CONTROL_RAM, seen, name_like=T.var_name(VAR, "%"), wait_s=HOLD_S)
            seen = H.signature(rows)
        except Exception as e:
            # The hold was not taken. It is not chased on a timer: it is held again at the next event, which is the
            # hosts file being rewritten or this process next using the channel (a send or an arrival).
            print("[CHANNEL-SETTING] the hold on (%s, %s) was not taken: %r; holding again at the next event"
                  % (SERVICE, VAR, e), flush=True)
            _parked = True
            _kick.wait()
            _parked = False
            continue
        # [A_WAKE_IS_HANDED_ON_AND_THE_READ_IS_HELD_AGAIN_V1] John, 22 Nov 2026: "The held read should fire ON A THREAD
        # and immediately release." What the wake brought is handed to the one thread that takes settings up (in the
        # order the wakes came), and this thread holds again at once. It used to take the setting up itself, listeners
        # and all, and only then hold again.
        _woke.put((_value_of(rows), None))            # (a Role's setting is not read from the ControlRam: [A_ROLES_SETTING_IS_IN_THE_ROLES_OWN_RAM_V1])
        if _report_owed:
            # [A_REPORT_NOT_WRITTEN_IS_WRITTEN_AT_THE_NEXT_EVENT_V1] found between machines, 22 Nov 2026: an end that
            # started before the ControlRam could be reached failed its one report and never wrote another until a
            # setting changed; the Admin's command then counted five ends where there were six. The held read
            # returning is the event: the ControlRam has just answered.
            report()


def _hold_the_memories() -> None:
    """[A_ROLES_SETTING_IS_IN_THE_ROLES_OWN_RAM_V1] One held read on each Role memory this node's hosts file names. Called
    when the process starts watching and at each hosts event: a memory that is new gets its hold; one that is gone is
    forgotten (its hold ends itself the next time it returns or fails); one whose hold is waiting for an event is woken."""
    now = memories()
    with _lock:
        for mem in [m for m in _mem_holds if m not in now]:
            _mem_holds.pop(mem).set()
            _own.pop(mem, None)
            if _mem.pop(mem, None) is not None:
                _woke.put(("memories", None, None))
        new = [m for m in now if m not in _mem_holds]
        for mem in new:
            _mem_holds[mem] = threading.Event()
        for ev in _mem_holds.values():
            ev.set()
    for mem in new:
        threading.Thread(target=_run_memory, args=(mem,), daemon=True, name="channel-setting-" + mem[:24]).start()


_NO_ANSWER = re.compile(r"Errno 11[0-3]\b|errno=11[0-3]\b|ConnectionRefused|No route to host|Network is unreachable|timed out|TimeoutError|"
                        r"cached non-FrogNet|no connection to |name resolution", re.I)


def _did_not_answer(e: Exception) -> bool:
    """A hold was not taken because its memory's machine did not answer at all: there is no route to it, it refused
    the connection, nothing came back in time, this node has marked it not FrogNet, or the hosts file does not name
    it. (What the node's own proxy says of the attempt is the text looked at; the errors are the kernel's.)"""
    return bool(_NO_ANSWER.search(str(e)))


def _run_memory(mem: str) -> None:
    T, H = _tuples()
    role, seen, refused, waited, used = role_of(mem), None, 0, False, False
    while True:
        ev = _mem_holds.get(mem)
        if ev is None:
            return                                       # the hosts file names this memory no longer
        ev.clear()                                       # [AN_EVENT_DURING_THE_ATTEMPT_IS_NOT_LOST_V1] before the hold is tried
        try:
            # [A_HOLD_NAMES_ITS_ROLE_V1] the hold is on this Role's one tuple by name. Several memories of one node
            # are one store, and a store keeps one hold for one holder and one pattern: with "setting.%" this
            # process's holds for units and for command, both on New-York-1, were ONE hold, the fire for units'
            # setting woke the read made for command, and units' read never returned (simulator, 28 Nov 2026).
            rows = H.wait_change(SERVICE, mem, seen, name=T.var_name(VAR, role), wait_s=HOLD_S)
            seen = H.signature(rows)
            refused, used = 0, False
        except Exception as e:
            print("[CHANNEL-SETTING] %s the hold on (%s, %s) in the Role %s's memory %s was not taken: %r; holding again at the "
                  "next event" % (BUILD, SERVICE, VAR, role, mem, e), flush=True)
            told = re.search(r"\[SEALED_AT_NUMBER (\d+)\]", str(e))
            if told:
                # The refusal is the event. It came back through this node's proxy, which took the number as it
                # passed (proxy/transport_semantic.py) and seals for the Role from here on: this end holds again at
                # once. Three refusals in a row and it waits for the next event like any other failure.
                learned(role, int(told.group(1)))
                refused += 1
                if refused <= 3:
                    continue
            refused = 0
            # the next event: the hosts file rewritten; a connection with this memory's machine opening; and this
            # process next using the channel, unless the memory's machine DID NOT ANSWER (no route, refused, no
            # reply in time, marked not FrogNet). For that, the channel's use is the event ONCE (at a start the far
            # daemon is not listening yet and is a moment later); a second time running, its machine is away, and
            # the channel's use is no event for it. Anything else that went wrong was said by something that
            # answered (a request not understood yet, a reply that did not decode), and the next use finds it
            # well, as before. See connection_opened.
            if not _did_not_answer(e):
                _mem_refused.add(mem)
            elif not used:
                used = True
                _mem_refused.add(mem)
            _mem_parked.add(mem)
            ev.wait()
            _mem_parked.discard(mem)
            _mem_refused.discard(mem)
            waited = True
            continue
        if _mem_holds.get(mem) is not ev:
            return
        newest = _newest(rows, role, mem)
        cell = None if newest is None else (newest, _own_cell(rows, role, mem))
        if cell is None:
            print("[CHANNEL-SETTING] %.6f %s the held read on %s for %r returned no cell of the Role's setting: %d row(s): %s"
                  % (time.time(), BUILD, mem, role, len(rows or []),
                     [(r.get("SensorName"), r.get("SensorAddress"), r.get("UpdatedAtEpoch"), sorted((r.get("data") or {}).keys()) if isinstance(r.get("data"), dict) else type(r.get("data")).__name__)
                      for r in (rows or [])][:8]), flush=True)
        _woke.put(("memory", mem, cell))
        if _report_owed or waited:
            report()                                     # [A_REPORT_NOT_WRITTEN_IS_WRITTEN_AT_THE_NEXT_EVENT_V1] this memory has just answered
            waited = False                               # (waited: no report was written here while its machine did not answer)


def _stamp_what_is_held(every: dict, stamps: dict) -> None:
    """The stamp of each Role's setting this end holds: the newest cell's, once the end has taken that cell (a setting
    that did not prove itself is not held, and its stamp is not kept)."""
    with _lock:
        for role, stamp in stamps.items():
            if _rams.get(role) is not None and _rams.get(role) == every.get(role):
                _stamps[role] = stamp
        for role in [r for r in _stamps if r not in _rams]:
            _stamps.pop(role)


def _memory_returned(mem: Optional[str], cell) -> None:
    """A held read on a Role's memory returned (`cell`: (the newest cell, this machine's own cell there), None when
    the memory holds no cell of the setting), or with no `mem` a memory is gone from the hosts file. The end takes the
    newest setting among the Role's memories, as before; then, on a machine that hosts a memory of the Role, its own
    cell there is kept at it (_keep_local). That is all that happens here."""
    with _lock:
        if mem is not None and mem in _mem_holds:
            _mem[mem], _own[mem] = (None, None) if cell is None else cell
        every, stamps = _rams_from_memories()
        _kept_though_its_cell_is_gone(every)
    _take(_cur, "the held read on %s returned" % (mem or "a Role's memory"), every)
    _stamp_what_is_held(every, stamps)
    _keep_local()


def _taker() -> None:
    while True:
        v, rams, cell = (_woke.get() + (None,))[:3]
        try:
            if v in ("memory", "memories"):              # what a Role memory's hold brought (or a memory that is gone)
                _memory_returned(rams if v == "memory" else None, cell)
                continue
            _take(v, "the held read returned", rams)
        except Exception as e:
            print("[CHANNEL-SETTING] %s what a wake brought was not taken up: %s: %r" % (BUILD, type(e).__name__, e), flush=True)


def start() -> None:
    """This process watches the tuple from here on. Called by whatever first asks what the channel is."""
    global _started
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_taker, daemon=True, name="channel-setting-take").start()
    threading.Thread(target=_run, daemon=True, name="channel-setting").start()
    threading.Thread(target=_reporter, daemon=True, name="channel-setting-at").start()
    _hold_the_memories()


def current() -> Optional[dict]:
    start()
    if _parked:
        _kick.set()                      # this use of the channel is the event the hold was waiting for
    if _mem_refused:
        for mem in list(_mem_refused):   # and the event a Role memory's hold was waiting for, when it was answered no
            ev = _mem_holds.get(mem)
            if ev is not None:
                ev.set()
    return _cur


def connection_opened(ip: str) -> None:
    """[A_HOLD_NOT_TAKEN_IS_HELD_WHEN_ITS_MACHINE_ANSWERS_V1] A connection of the channel to or from the machine at
    `ip` has opened: that machine is reached again. That is the event a hold on a Role memory THERE was waiting for,
    when it was not taken.

    Until v12 the event was "this process next using the channel", any use, to anywhere, whatever the reason the hold
    was not taken. That event is kept for a hold that was ANSWERED and told no (HTTP 4xx: at a start, a request
    arrives before what serves it is ready, and the next use of the channel finds it ready). It is no longer the
    event, after the first time, for a hold whose machine did not answer. In a node's proxy the hold's own request is a use of the channel:
    a hold that could not be taken because its memory's machine was away was tried again by its own attempt, 40
    times a second for as long as the machine was away, with as many reads and reports beside it (between machines, 28 Nov 2026, topo_chain_3: 1,513 failed dials of A from C in the 15 s B was gone).
    The dials did not stop when the network was whole again until one succeeded, and core/not_frognet, counting
    them, marked A not FrogNet just after the merge had flushed its marks: C never dialled A again. Now a hold that
    was not taken waits for the hosts file to be rewritten (the merge) or for its memory's machine to answer."""
    _, H = _tuples()
    at: dict = {}
    try:
        with open(H.HOSTS) as f:
            for line in f:
                p = line.split("#", 1)[0].split()
                if p and p[0] == ip:
                    for n in p[1:]:
                        at[n.lower()] = True
    except OSError:
        return
    # (whether or not its hold is waiting now: one that is being tried and fails finds the event there, and tries once
    # more; [AN_EVENT_DURING_THE_ATTEMPT_IS_NOT_LOST_V1])
    for mem, ev in list(_mem_holds.items()):
        if mem.lower() in at:
            ev.set()


def _read_memories_now() -> tuple:
    """One read of each Role memory's setting, made at an event (see read_now)."""
    T, _ = _tuples()
    for mem, role in memories().items():
        if mem in _mem_parked:
            # its hold was not taken: its machine did not answer. It is not asked again here (the asking would be one
            # more connection that ends, which is what this read is made at); its hold is taken when that machine
            # answers or the hosts file is rewritten, and what the hold returns is what this read would have read.
            continue
        try:
            rows = T._values_raw(SERVICE, mem, name_like=T.var_name(VAR, role))
            cell, own = _newest(rows, role, mem), _own_cell(rows, role, mem)
        except Exception as e:
            print("[CHANNEL-SETTING] %s the read of %s made at an arrival failed: %r" % (BUILD, mem, e), flush=True)
            continue
        with _lock:
            _mem[mem], _own[mem] = cell, own
    with _lock:
        every, stamps = _rams_from_memories()
        _kept_though_its_cell_is_gone(every)
    return every, stamps


def connection_ended() -> None:
    """A connection of the channel ended. That is an event: the tuple is read once, off the caller's thread, so an end
    whose fire did not reach it learns what the channel is now."""
    threading.Thread(target=read_now, daemon=True, name="channel-setting-read").start()


def on_change(fn: Callable[[Optional[dict]], None]) -> None:
    with _lock:
        _listeners.append(fn)


def read_now() -> Optional[dict]:
    """One read of the tuple, made because something arrived that the setting as last read does not explain. It is
    made at that event, not on a timer."""
    T, _ = _tuples()
    try:
        rows = T.get(SERVICE, VAR, dbhost=CONTROL_RAM)
    except Exception as e:
        print("[CHANNEL-SETTING] the read made at an arrival failed: %r" % (e,), flush=True)
        return _cur
    v = None
    for r in oldest_first(rows):
        if str(r.get("scope") or "") == SCOPE or str(r.get("name") or "").endswith(SCOPE):
            v = r.get("value")
            if isinstance(v, dict):
                v = dict(v); v.pop("ts", None)
    every, stamps = _read_memories_now()
    _take(v if v is not None else _cur, "a read made at an arrival", every)
    _stamp_what_is_held(every, stamps)
    _keep_local()
    return _cur


def driver(host: Optional[str] = None, ram: Optional[str] = None) -> Optional[str]:
    """The driver the tuple names for a session to `host`, when it is a word a driver has registered
    ([A_DRIVER_REGISTERS_ITS_WORD_V1], core/homa_transport.DRIVERS). A word nobody registered is said, and is no word."""
    from core import homa_transport
    d = (setting_for(host, ram) or {}).get("driver")
    if d is None:
        return None
    if d in homa_transport.DRIVERS and d not in ("auto", "homasim"):
        return d
    global _said_bad
    if d != _said_bad:
        _said_bad = d
        print("[CHANNEL-SETTING] the channel's tuple names the driver %r and no driver has registered that word (this build "
              "has %s): the node's own word decides" % (d, ", ".join(sorted(homa_transport.DRIVERS))), flush=True)
    return None


_said_bad = None
