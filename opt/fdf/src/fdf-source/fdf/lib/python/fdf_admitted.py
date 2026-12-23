################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
################################################################
"""fdf_admitted.py -- [A_MACHINE_THAT_COMES_BACK_WAITS_FOR_ITS_ADMIN_V1] which machines take part in a Role now.

John Fawcett, 23 Dec 2026: a machine that comes back to a Role is let in, or, when the Role says so, isolated until the
Role's own admin tool approves it, one at a time or in bulk; "PER ROLE setting".

A Role's one configuration, which only its administrator can sign, says two things:
    "reconnect"  "admit" (absent: the same) or "quarantine"
    "admitted"   {"n": a number that goes up with every approval, "machines": {guid: its FrogNetHost address}}
Approving is a new configuration with a new list, so every member checks it, keeps it, and says it again after a merge
as it does any configuration. Nothing else lets a machine in, and no machine can write it.

What the administrator has not said is who left since: each member keeps that for itself, in VAR/<role>.left:
    {"n": the list this is about, "left": [guids]}
A machine takes part when the list names it and it has not left since that list was signed. A list with a higher n
starts again with nobody left. So after a split each half counts the other's machines as gone, and after the merge one
approval gives every machine the same list.
"""
import json
import os

VAR = os.environ.get("FDF_VAR", "/opt/fdf/var")
APPS = os.environ.get("FDF_APPS", "/opt/fdf/apps")


def check(n):
    """{"reconnect": .., "admitted": ..} from a configuration, checked: the parts that are there; ValueError says what is wrong"""
    how, a = n.get("reconnect") or "admit", n.get("admitted")
    if how not in ("admit", "quarantine"):
        raise ValueError("reconnect is admit or quarantine")
    out = {} if how == "admit" else {"reconnect": how}
    if a:
        m = a.get("machines") if isinstance(a, dict) else None
        if not isinstance(a.get("n"), int) or not isinstance(m, dict) or not all(isinstance(g, str) and g and isinstance(x, str) and x.count(".") == 3 for g, x in m.items()):
            raise ValueError("admitted is n and machines {guid: address}")
        out["admitted"] = {"n": a["n"], "machines": dict(m)}
    elif out:
        raise ValueError("reconnect is quarantine and no machine is admitted")
    return out


def _path(role, var=None):
    return os.path.join(var or VAR, "%s.left" % role)


def left(role, cfg, var=None):
    """the guids that left since the list in cfg was signed, as this machine saw it"""
    try:
        with open(_path(role, var)) as f:
            d = json.load(f)
        return set(d["left"]) if int(d["n"]) >= int((cfg.get("admitted") or {}).get("n") or 0) else set()
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def leave(role, cfg, guids, var=None):
    """these machines have left; True when that is new"""
    was = left(role, cfg, var); now = was | set(guids)
    if now == was:
        return False
    p = _path(role, var)
    with open(p + ".new", "w") as f:
        json.dump({"n": int((cfg.get("admitted") or {}).get("n") or 0), "left": sorted(now)}, f)
        f.flush(); os.fsync(f.fileno())
    os.replace(p + ".new", p)
    return True


def now(role, cfg, var=None):
    """{guid: address} of the machines that take part now, or None: every machine does (reconnect is admit)"""
    if (cfg or {}).get("reconnect") != "quarantine":
        return None
    gone = left(role, cfg, var)
    return {g: a for g, a in ((cfg.get("admitted") or {}).get("machines") or {}).items() if g not in gone}


def own_copy(role, apps=None):
    """this machine's own copy of the Role's configuration (checked when it was adopted), or None"""
    try:
        with open(os.path.join(apps or APPS, role + ".json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def pool(role, cfg, cands, var=None, apps=None):
    """the election's candidates [(guid, bag)] without the machines that wait for approval. A machine that has the Role goes by
    its own checked copy; one that does not has only the configuration it read. One that says it left itself is believed."""
    mine = own_copy(role, apps)
    ok = now(role, mine or cfg, var)
    return cands if ok is None else [(g, b) for g, b in cands if ok.get(g) == b.get("addr") and g not in (b.get("out") or [])]


def allowed(role, addr, var=None, apps=None):
    """may a connection from this address come into the Role on this machine? The address is a FrogNetHost or on its LAN."""
    try:                                                      # the channel says a Role's name in lower case
        role = next((n[:-5] for n in os.listdir(apps or APPS) if n.endswith(".json") and n[:-5].lower() == role.lower()), role)
    except OSError:
        pass
    mine = own_copy(role, apps)
    ok = now(role, mine, var) if mine else None
    return ok is None or any(a.rsplit(".", 1)[0] == str(addr).rsplit(".", 1)[0] for a in ok.values())


def waiting(cfg, cans, serving):
    """what the administrator is shown: ({guid: bag} that take part, {guid: bag} that wait). cans: {guid: capability bag} of the
    machines that are here; serving: the guids that serve the Role's memory now. Two halves that have just merged each
    serve one, and each counts the other's machines out: the half with more machines in is the Role, and the rest wait."""
    listed = (cfg.get("admitted") or {}).get("machines") or {}
    def inside(judge):
        out = set(cans[judge].get("out") or [])
        return {g for g, b in cans.items() if listed.get(g) == b.get("addr") and g not in out and g not in (b.get("out") or [])}
    views = sorted(((len(inside(g)), g) for g in serving if g in cans and g in inside(g)), reverse=True)
    if not views:                                             # nobody serves it at this moment: a machine that counts itself in
        views = sorted(((len(inside(g)), g) for g in cans if g in inside(g)), reverse=True)
    take = inside(views[0][1]) if views else set()
    return {g: cans[g] for g in take}, {g: b for g, b in cans.items() if g not in take}
