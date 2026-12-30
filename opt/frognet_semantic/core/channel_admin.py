#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
################################################################
"""core/channel_admin.py -- the Admin's acts on a Role's channel, from a shell on a node that carries the Role.

It does what each <Role>Admin page's Channel panel will do, and nothing else: it writes the Role's own setting,
(channel, setting, <Role>) in the ControlRam, with one write, and holds a read on the ends' reports until every end
is running it. It never sends anything to an end and it never touches a connection.

    /opt/frognet_semantic/venv/bin/python3 /opt/frognet_semantic/core/channel_admin.py secret <role>
        Make the Role's secret on THIS node, 32 random bytes, in /etc/frognet/channel_secrets/<role> (mode 600), if
        there is none. The same file must be placed, offline, on every node that carries the Role's traffic: copy
        it there by whatever means you move files between your nodes. It is never sent by this software.

    /opt/frognet_semantic/venv/bin/python3 /opt/frognet_semantic/core/channel_admin.py show [<role>]
        Each Role's setting, and what every daemon and proxy says it holds and is sending under: the setting an end
        holds when it is not the ControlRam's, the step of the Role's own secret each end is on, and the setting an
        end IGNORED. Then the step each node is at, which node is at the highest, and whether this node is behind.

    /opt/frognet_semantic/venv/bin/python3 /opt/frognet_semantic/core/channel_admin.py state <role>
        One line of JSON: the Role's protocol, whether it is sealed, its cipher, how many times its key has been
        changed, and whether this node holds its secret. fdf-app reads it to apply what the Role's Admin app set.

    /opt/frognet_semantic/venv/bin/python3 /opt/frognet_semantic/core/channel_admin.py set <role> --protocol tcp|chorus|openqasm
    /opt/frognet_semantic/venv/bin/python3 /opt/frognet_semantic/core/channel_admin.py set <role> --seal [--algorithm aes-256-gcm|chacha20-poly1305]
    /opt/frognet_semantic/venv/bin/python3 /opt/frognet_semantic/core/channel_admin.py set <role> --new-key
    /opt/frognet_semantic/venv/bin/python3 /opt/frognet_semantic/core/channel_admin.py set <role> --algorithm chacha20-poly1305
    /opt/frognet_semantic/venv/bin/python3 /opt/frognet_semantic/core/channel_admin.py set <role> --unseal
        One write. --seal, --new-key and --algorithm each put a new random number in the setting: every sending
        node computes its key for the Role from the Role's secret, its own FNID, the Role's name and that number
        ([THE_KEY_IS_COMPUTED_V1], core/channel_frame.py). A protocol and an encryption are not changed in one write.
        The command returns when every end that carries the Role reports it is sending the new way, or says which
        have not after --wait seconds (60).
        [A_SETTING_IS_NOT_WRITTEN_FROM_BEHIND_V1] Nothing is written from a node whose own secret for the Role is at
        a lower step than an end reports: those ends would refuse it. The command says which nodes are ahead.

A Role is the name before "Host" in its memory's name: unitsHost.exercise is the Role "units".
"""
import argparse
import hashlib
import json
import os
import secrets
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BUILD = "channel-admin-v14-20261206b"   # [A_ROLES_SECRET_IS_A_PHRASE_V1] phrase; [THE_ADMIN_APP_SETS_THE_CHANNEL_V1] state
PROTOCOLS = ("tcp", "chorus", "openqasm")


def _fits(run: dict, value: dict) -> bool:
    return (run.get("driver") == value.get("driver") and int(run.get("number") or 0) == int(value.get("number") or 0)
            and bool(run.get("sealed")) == bool(value.get("number"))
            and (not value.get("number") or run.get("protection") == (value.get("protection") or "aes-256-gcm"))
            # an end that holds the Role's own secret reports the step it is on; one that does not reports none
            and (run.get("step") is None or not value.get("step") or int(run["step"]) == int(value["step"])))


def _hosts() -> list:
    try:
        return [l.rstrip("\n") for l in open(os.environ.get("FROGNET_HOSTS") or os.environ.get("FDF_HOSTS") or "/etc/hosts")]
    except OSError:
        return []


def node_name(end: str, hosts: list = None) -> str:
    """A node's name, "Seattle7", from an end's name or an address; "" when this node's hosts file does not name it.
    Every node's hostname is FrogNetHost; its name is the hosts file's FrogNetHost.<name> on the line of its address."""
    ip = str(end).split(":", 1)[0]
    for l in (_hosts() if hosts is None else hosts):
        w = l.split()
        if w and w[0] == ip:
            for name in w[1:]:
                if name.startswith("FrogNetHost.") and len(name) > 12:
                    return name[12:]
    return ""


def node_of(end: str, hosts: list = None) -> str:
    """A node by its name and address, "Seattle7 (10.170.170.1)"; its address alone when it has no name here."""
    ip, name = str(end).split(":", 1)[0], node_name(end, hosts)
    return "%s (%s)" % (name, ip) if name else ip


def steps_reported(role: str, ends: dict = None) -> dict:
    """{a node's address: the highest step of the Role's own secret that any end on it reports}. An end that does not
    hold the Role's own secret reports no step and is not here."""
    out = {}
    for end, d in (reports() if ends is None else ends).items():
        step = ((d.get("rams") or {}).get(role.lower()) or {}).get("step")
        if step is not None:
            ip = str(end).split(":", 1)[0]
            out[ip] = max(out.get(ip, 0), int(step))
    return out


def ahead_of_here(role: str, ends: dict = None):
    """[A_SETTING_IS_NOT_WRITTEN_FROM_BEHIND_V1] (the step this node's own secret file for the Role is at, {address:
    step} of the nodes whose ends report a higher one). (None, {}) for a Role with no secret of its own here: such a
    Role has no steps.

    Found on John's network, 25 Nov 2026. Seattle7's secret for units was at step 110. A setting written from a node
    whose file was at step 106 carried step 107, and Seattle7 refused it: "a setting does not take a Role's secret
    back". Every end kept the last setting it could verify, the ends no longer agreed, and a sealed request between
    two of them was refused (HTTP 403). A node whose file is behind cannot write a setting the nodes ahead will take,
    so it does not write one. Nothing is tried in its place: the owner places the current secret file on this node."""
    from core import channel_frame as F
    try:
        _secret, at, own = F.read_secret(role.lower())
    except F.DoesNotOpen:
        return None, {}
    if not own:
        return None, {}
    return at, {ip: step for ip, step in steps_reported(role, ends).items() if step > at}


def with_step(role: str, value: dict, now: dict) -> dict:
    """[A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] John, 22 Nov 2026 23:48: "Setting gains 'step', a count. At a key switch
    the owner's page draws a new number as always and raises step by one, in one write." Only for a Role with its own
    secret file on this machine; a Role on the network's default secret has no step, and the default never moves.

    `value`: the setting about to be written. `now`: the setting the ControlRam holds. A key switch is the number
    changing to another number. Any other write (a protocol, or sealing turned off) carries the step unchanged, so
    its check is still made with the secret every machine is on."""
    from core import channel_frame as F
    value = dict(value)
    value.pop("step", None)
    try:
        _secret, at, own = F.read_secret(role)
    except F.DoesNotOpen:
        return value                                   # no secret here: the setting carries no check either
    if not own:
        return value
    step = max(int(now.get("step") or 0), at)
    if value.get("number") and int(value["number"]) != int(now.get("number") or 0):
        step += 1
    if step:
        value["step"] = step
    return value


def write_and_wait(role: str, value: dict, ends: int = 1, wait_s: float = 60.0) -> dict:
    """The owner's one write of a Role's setting, then a held read on the ends' reports, (channel, at, *), until at
    least `ends` ends report, every one holds the setting, and every one that carries the Role is sending that way.
    Returns {ok, done, took, ends, hold, carry, run, behind}."""
    from core import channel_setting as C
    T, H = C._tuples()
    role = role.lower()
    at, ahead = ahead_of_here(role)
    if ahead:
        from core import channel_frame as F
        top = max(ahead.values())
        why = ("this node's secret for %s is at step %d and %s. A setting written here would be refused there (a "
               "setting does not take a Role's secret back), so it is NOT WRITTEN. Place %s from a node at step %d on "
               "this node, then write again."
               % (role, at, "; ".join("%s is at step %d" % (node_of(ip), step) for ip, step in sorted(ahead.items(), key=lambda x: (-x[1], x[0]))),
                  os.path.join(F.SECRETS, role), top))
        print("[CHANNEL-ADMIN] %s [A_SETTING_IS_NOT_WRITTEN_FROM_BEHIND_V1] %s" % (BUILD, why), flush=True)
        return {"ok": False, "done": False, "took": 0.0, "refused": why, "ahead": ahead, "at": at}
    value = with_step(role, value, settings().get(role) or {})
    t0 = time.time()
    ok = C.write(value, ram=role)
    pre, last = T.var_name("at", role + "~"), {}      # [A_REPORT_NAMES_ITS_ROLE_V1] this Role's reports, in its memory
    # [EVERY_END_OF_THE_NETWORK_IS_WAITED_FOR_V1] The ends of the network are the ones that say so in the ControlRam
    # (each writes there what it runs for traffic of no Role, naming no Role). The command is not done until each of
    # them has reported in this Role's memory. Without this the first command after a start returned when the three
    # ends that had reported so far held the setting, and said "every end holds it (3)" of six (simulator, 28 Nov 2026).
    known = set(C.reports())

    def done(rows):
        # [AN_END_THAT_IS_NOT_IN_THE_CONTROLRAM_IS_NOT_THERE_V1] 29 Nov 2026. The ends of the network are
        # the ones that say so in the ControlRam ([EVERY_END_OF_THE_NETWORK_IS_WAITED_FOR_V1]). A report in a Role's memory
        # from an end the ControlRam does not list was left by a process that has ended: its node restarted it, or a
        # chat ended after its memory was given back. On John's network the test counted 62 ends holding units's secret
        # where 22 processes were running, and failed every step on daemons and chats that were not there.
        at = [(str(r.get("SensorName") or "")[len(pre):], r.get("data") or {}) for r in rows
              if str(r.get("SensorName") or "").startswith(pre) and (not known or str(r.get("SensorName") or "")[len(pre):] in known)]
        # (not known: the ControlRam did not answer, as on one side of a network that is apart; the ends are then the
        # ones that report in the Role's memory, as before)
        last["ends"] = len(at)
        last["missing"] = sorted(known - {n for n, _d in at})

        def ignored(d):
            # [AN_END_SAYS_WHAT_IT_IGNORED_V1] this end could not verify THIS setting (it does not hold the Role's own
            # secret, or holds another) and said so: it will not take it, and is not waited for
            i = ((d.get("rams") or {}).get(role) or {}).get("ignored") or {}
            return (bool(i) and int(i.get("number") or 0) == int(value.get("number") or 0) and i.get("driver") == value.get("driver")
                    and int(i.get("step") or 0) == int(value.get("step") or 0))
        last["ignored"] = sorted(n for n, d in at if ignored(d))
        at = [(n, d) for n, d in at if not ignored(d)]
        last["hold"] = sum(1 for _n, d in at if _fits((d.get("rams") or {}).get(role) or {}, value))
        last["carry"] = sum(1 for _n, d in at if role in (d.get("running") or {}))
        last["run"] = sum(1 for _n, d in at if role in (d.get("running") or {}) and _fits(d["running"][role], value))
        last["behind"] = sorted(n + " (has not reported for this Role)" for n in last["missing"]) + sorted(n for n, d in at if not _fits((d.get("rams") or {}).get(role) or {}, value)
                                or (role in (d.get("running") or {}) and not _fits(d["running"][role], value)))
        return last["ends"] >= ends and not last["missing"] and last["hold"] == len(at) and last["run"] == last["carry"]
    try:
        # [A_HOSTS_EVENT_IS_NOT_THE_ANSWER_V1] a held read also returns when the hosts file is rewritten (the role may
        # be elsewhere now): that is a reason to hold again, not the ends' answer. Held again until done or the bound.
        until = time.monotonic() + wait_s
        while True:
            # [A_ROLES_SETTING_IS_IN_THE_ROLES_OWN_RAM_V1] the ends' reports for a Role are in the Role's memories (each
            # end writes its report into every one of them): the read is held on one
            try:
                rows = H.holder().wait_until(C.SERVICE, (list(C.memories(role)) or [C.CONTROL_RAM])[0], done, name_like=pre + "%",
                                             wait_s=max(0.0, until - time.monotonic()))
            except Exception as e:
                # [REFUSED_WHILE_THE_SWITCH_IS_MADE_V1] 30 Dec 2026 (simulator, two of five runs): the memory's machine took the
                # new seal first and refused this read, which this node's proxy still sent unsealed; the command said
                # "NOT every end is on it after 0 s" of a change that every end made a moment later. This node's proxy
                # is one of the ends waited for: the read is held again until it is on the setting too, or the bound.
                if "SEALED_AT_NUMBER" not in str(e) or time.monotonic() >= until:
                    raise
                time.sleep(0.2)
                continue
            finished = done(rows)
            if finished or time.monotonic() >= until:
                break
    except Exception as e:                     # the held read ended without it (its own timeout says so)
        finished = False
        last["error"] = "%s: %s" % (type(e).__name__, e)
    return dict(last, ok=bool(ok), done=bool(finished), took=time.time() - t0, wrote=value)


def write_and_wait_system(value: dict, wait_s: float = 60.0) -> dict:
    """[THE_SYSTEMS_OWN_CHANNEL_IS_SEALED_V1] The one write of the system's own setting, (channel, setting, semantic) in the
    ControlRam: the setting of traffic that belongs to no Role, which is the SystemRam's and the ControlRam's between
    machines. Then a held read on the ends' reports there, (channel, at, <end>), until every end says it runs it.
    Its check is made with the network's secret (channel_secrets/default); a new key moves that secret one step, on
    every node, as a Role's own moves."""
    from core import channel_setting as C
    from core import channel_frame as F
    T, H = C._tuples()
    now = dict(settings().get(C.SCOPE) or {})
    try:
        _secret, at, _own = F.read_secret("")
    except F.DoesNotOpen as e:
        why = "this node holds no network secret (%s): the system's setting is written from a node that holds it" % e
        print("[CHANNEL-ADMIN] %s %s" % (BUILD, why), flush=True)
        return {"ok": False, "done": False, "took": 0.0, "refused": why}
    if int(now.get("step") or 0) > at:
        why = ("this node's network secret is at step %d and the setting the ControlRam holds is at step %d: a setting written here "
               "would be refused by the nodes that are ahead, so it is NOT WRITTEN. Take the network's secret again on this node "
               "(channel_admin.py take), from a node at step %d" % (at, int(now.get("step") or 0), int(now.get("step") or 0)))
        print("[CHANNEL-ADMIN] %s [A_SETTING_IS_NOT_WRITTEN_FROM_BEHIND_V1] %s" % (BUILD, why), flush=True)
        return {"ok": False, "done": False, "took": 0.0, "refused": why}
    value = with_step("", value, now)
    t0 = time.time()
    ok = C.write(value)
    pre, last = T.var_name("at", ""), {}
    want = {k: x for k, x in value.items() if k != "check"}

    def done(rows):
        at_ = [(str(r.get("SensorName") or "")[len(pre):], r.get("data") or {}) for r in rows
               if str(r.get("SensorName") or "").startswith(pre) and "~" not in str(r.get("SensorName") or "")[len(pre):]]
        last["ends"] = len(at_)
        last["hold"] = sum(1 for _n, d in at_ if {k: x for k, x in (d.get("is") or {}).items() if k not in ("check", "ts", "learned")} == want)
        last["behind"] = sorted(n for n, d in at_ if {k: x for k, x in (d.get("is") or {}).items() if k not in ("check", "ts", "learned")} != want)
        return last["ends"] >= 1 and last["hold"] == last["ends"]
    try:
        until = time.monotonic() + wait_s
        while True:
            rows = H.holder().wait_until(C.SERVICE, C.CONTROL_RAM, done, name_like=pre + "%", wait_s=max(0.0, until - time.monotonic()))
            finished = done(rows)
            if finished or time.monotonic() >= until:
                break
    except Exception as e:
        finished = False
        last["error"] = "%s: %s" % (type(e).__name__, e)
    return dict(last, ok=bool(ok), done=bool(finished), took=time.time() - t0, wrote=value, run=last.get("hold", 0), carry=last.get("ends", 0))


def settings() -> dict:
    """{Role: its setting} as the Roles' own memories hold them now, and "semantic" (traffic of no Role) as the
    ControlRam holds it. [A_ROLES_SETTING_IS_IN_THE_ROLES_OWN_RAM_V1]"""
    from core import channel_setting as C
    T, _H = C._tuples()
    out = {}
    for r in C.oldest_first(T.get(C.SERVICE, C.VAR, dbhost=C.CONTROL_RAM)):     # [THE_NEWEST_CELL_IS_THE_SETTING_V1]
        if str(r.get("scope") or "") == C.SCOPE:
            out[C.SCOPE] = r.get("value") or {}
    for role in sorted(set(C.memories().values())):
        v = C.read_setting(role)
        if v is not None:
            out[role] = v
    return out


def reports() -> dict:
    """{end: its report}: what each end says of traffic of no Role (the ControlRam) together with what it says, in each
    Role's own memories, of that Role. One report for each end, its "rams" and "running" holding every Role it told."""
    from core import channel_setting as C
    out = {n: dict(d) for n, d in C.reports().items()}
    known = set(out)                                 # (none: the ControlRam did not answer; see set, below)
    for role in sorted(set(C.memories().values())):
        for n, d in C.reports(role).items():
            if known and n not in known:
                continue                             # [AN_END_THAT_IS_NOT_IN_THE_CONTROLRAM_IS_NOT_THERE_V1] (set, below)
            e = out.setdefault(n, {})
            for part in ("rams", "running"):
                if isinstance(d.get(part), dict):
                    e.setdefault(part, {}).update(d[part])
            e.setdefault("build", d.get("build"))
    return out


def cmd_secret(a) -> int:
    from core import channel_frame as F
    role = a.role.lower()
    path = os.path.join(F.SECRETS, role)
    if os.path.exists(path):
        secret, step, _own = F.read_secret(role)
        print("%s is already there (%s, hash %s). Nothing was changed."
              % (path, "as it was placed, step 0" if not step else "moved forward to step %d" % step, F.secret_fingerprint(secret)))
        return 0
    os.makedirs(F.SECRETS, mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(secrets.token_bytes(32))
    if role == F.NO_ROLE:
        print("made %s: the secret of traffic that belongs to no Role, 32 bytes, hash %s. No Role uses it: every Role "
              "has its own." % (path, F.secret_fingerprint(open(path, "rb").read())))
        print("Place the same file at the same path on every node of the network.")
    else:
        print("made %s: the secret of the Role %r, 32 bytes, hash %s." % (path, role, F.secret_fingerprint(open(path, "rb").read())))
        print("Place the same file at the same path on every other node that carries this Role's traffic, BEFORE the "
              "Role's first key switch: from then on each node moves its own copy forward and the files as placed no "
              "longer match.")
    print("frognet_monitor shows the same hash on every node that has the same file.")
    return 0


def _setting_text(v: dict) -> str:
    """A setting, or what an end holds, in words: the protocol, sealed or not, the number, the step."""
    return "protocol %s, %s%s" % (v.get("driver") or "(the node's own)",
                                  "sealed with %s, number %s" % (v.get("protection") or "aes-256-gcm", v.get("number")) if v.get("number") else "not sealed",
                                  ", step %s" % v.get("step") if v.get("step") is not None else "")


def cmd_show(a) -> int:
    from core import channel_frame as F
    from core import channel_setting as C
    held, ends = settings(), reports()
    hosts = _hosts()
    try:
        me = C._tuples()[0].my_ip()
    except Exception:
        me = ""
    if (a.role or "").lower() in ("semantic", "default", "network", "system"):
        # [THE_SYSTEMS_OWN_CHANNEL_IS_SEALED_V1] the system's own traffic (the SystemRam's and the ControlRam's between machines)
        v = dict(held.get("semantic") or {})
        want = {k: x for k, x in v.items() if k not in ("check", "ts")}
        print("the system's own traffic: %s" % (_setting_text(v) if v else "no setting (as each node is told; not sealed)"))
        try:
            secret, at, _own = F.read_secret("")
            print("    this node, %s: the network's secret is at step %d, hash %s" % (node_of(me, hosts) if me else "(no FrogNet address)", at, F.secret_fingerprint(secret)))
        except F.DoesNotOpen:
            print("    this node, %s: it holds no network secret (channel_admin.py take)" % (node_of(me, hosts) if me else "(no FrogNet address)"))
        for end in sorted(C.reports()):
            is_ = {k: x for k, x in ((C.reports().get(end) or {}).get("is") or {}).items() if k not in ("check", "ts", "learned")}
            print("    %-46s %s" % (("%s %s" % (node_name(end, hosts), end)).strip(), "holds it" if is_ == want else "holds another: %s" % _setting_text(is_)))
        return 0
    roles = sorted(r for r in held if r != "semantic" and (not a.role or r == a.role.lower()))
    if not roles:
        print("no Role has a channel setting%s" % (" named %r" % a.role if a.role else ""))
    for role in roles:
        s = held[role]
        print("%s: %s" % (role, _setting_text(s)))
        # this node's own secret file for the Role: read, never made here (`secret <role>` makes one)
        try:
            secret, at, own = F.read_secret(role)
            print("    this node, %s: %s" % (node_of(me, hosts) if me else "(no FrogNet address)",
                  "its secret for %s is at step %d, hash %s" % (role, at, F.secret_fingerprint(secret)) if own
                  else "it has no secret for %s" % role))
        except F.DoesNotOpen:
            at, own = None, False
            print("    this node, %s: it holds no secret for %s" % (node_of(me, hosts) if me else "(no FrogNet address)", role))
        ignored_it = 0
        for end in sorted(ends):
            d = ends[end]
            h, r = dict((d.get("rams") or {}).get(role) or {}), (d.get("running") or {}).get(role)
            ig = h.pop("ignored", None)
            holds = ("it%s" % (" (step %s)" % h["step"] if h.get("step") is not None else "") if h and _fits(h, s)
                     else ("another: %s" % _setting_text(h) if h else "nothing"))
            print("    %-46s holds %s; sending %s" % (("%s %s" % (node_name(end, hosts), end)).strip(), holds, ("this way" if _fits(r, s) else "ANOTHER WAY: %s" % json.dumps(r, sort_keys=True)) if r else "nothing for this Role"))
            if ig:
                # [AN_END_SAYS_WHAT_IT_IGNORED_V1] the end names the setting it ignored; its journal has the reason
                this = (int(ig.get("number") or 0) == int(s.get("number") or 0) and ig.get("driver") == s.get("driver")
                        and int(ig.get("step") or 0) == int(s.get("step") or 0))
                ignored_it += this
                # (an end reports the number, protocol and step of what it ignored, and nothing else of it)
                print("        IGNORED %s: protocol %s, number %s, step %s. Its journal says why, on a line with [A_SETTING_PROVES_ITSELF_V1]."
                      % ("THIS setting" if this else "a setting", ig.get("driver") or "(the node's own)", ig.get("number") or "none", ig.get("step") or 0))
        steps = steps_reported(role, ends)
        if steps:
            by = {}
            for ip, step in steps.items():
                by.setdefault(step, []).append(ip)
            print("    steps of the secret of %s, by node: %s" % (role, "; ".join("%d at %s" % (step, ", ".join(node_of(ip, hosts) for ip in sorted(by[step])))
                                                                        for step in sorted(by, reverse=True))))
            top = max(by)
            if len(by) > 1:
                print("    THE NODES ARE NOT AT ONE STEP. The highest is %d, at %s. A setting written from a node below "
                      "the highest is refused by the nodes above it." % (top, ", ".join(node_of(ip, hosts) for ip in sorted(by[top]))))
            if own and at is not None and top > at:
                print("    THIS NODE IS BEHIND: its file is at step %d and the highest reported is %d. `set` does not write "
                      "from here ([A_SETTING_IS_NOT_WRITTEN_FROM_BEHIND_V1])." % (at, top))
        else:
            print("    no end reports a step for %s: none holds a secret of %s's own" % (role, role))
        if ignored_it:
            print("    %d end(s) IGNORED the setting the ControlRam holds." % ignored_it)
    return 0


def cmd_set(a) -> int:
    from core import channel_frame as F
    from core import channel_protection as P
    role = a.role.lower()
    if role in ("system", "network", "default"):       # the system's own traffic: its setting's name in the ControlRam is "semantic"
        role = "semantic"
    now = dict(settings().get(role) or {})
    now.pop("check", None)
    now.pop("ts", None)                                # the store's own stamp on the tuple: not part of the setting
    new = dict(now)
    encryption = a.seal or a.unseal or a.new_key or bool(a.algorithm)
    if a.protocol and encryption:
        print("a protocol and an encryption are not changed in one write: give one, then the other")
        return 2
    if not a.protocol and not encryption:
        print("nothing to set: give --protocol, --seal, --new-key, --algorithm or --unseal")
        return 2
    if a.protocol:
        new["driver"] = a.protocol
    else:
        if a.algorithm and a.algorithm not in P.PROTECTIONS:
            print("no algorithm %r is registered here (there are: %s)" % (a.algorithm, ", ".join(sorted(P.PROTECTIONS))))
            return 2
        if a.unseal:
            new.pop("number", None); new.pop("protection", None)
        else:
            if a.new_key and not now.get("number"):
                print("%s is not sealed: --seal turns its encryption on" % role)
                return 2
            F.secret_of("" if role == "semantic" else role)   # this node must hold a secret: it makes the setting's check
            number = secrets.randbits(62) + 1              # (the step is raised with it, in write_and_wait: with_step)
            while number == now.get("number"):
                number = secrets.randbits(62) + 1
            new["number"] = number                         # the Admin's random number: the key is computed from it
            new["protection"] = a.algorithm or now.get("protection") or "aes-256-gcm"
    if role != "semantic":
        new.setdefault("driver", "tcp")
    saw = write_and_wait_system(new, wait_s=a.wait) if role == "semantic" else write_and_wait(role, new, ends=1, wait_s=a.wait)
    if role == "semantic":
        role = "the system's own traffic (the SystemRam's and the ControlRam's)"
    if saw.get("refused"):
        return 1                                        # said by write_and_wait, with the nodes that are ahead
    print("%s: %s" % (role, json.dumps(saw.get("wrote") or new, sort_keys=True)))
    if saw.get("ignored"):
        print("%d end(s) IGNORED it: its check did not verify there. They do not hold %s's secret at this step (or hold "
              "another), and do not carry its sealed traffic: %s" % (len(saw["ignored"]), role, ", ".join(saw["ignored"])))
    if saw.get("done"):
        print("every end holds it (%d) and every end that carries %s is sending that way (%d), %.0f ms after the write"
              % (saw["hold"], role, saw["run"], saw["took"] * 1000))
        return 0
    print("NOT every end is on it after %.0f s: %d of %d hold it, %d of %d that carry %s are sending that way. Behind: %s%s"
          % (saw["took"], saw.get("hold", 0), saw.get("ends", 0), saw.get("run", 0), saw.get("carry", 0), role,
             ", ".join(saw.get("behind") or []) or "(none reported)", "  (%s)" % saw["error"] if saw.get("error") else ""))
    return 1


def cmd_line(a) -> int:
    """[A_SECRET_IS_SHOWN_TO_BE_SCANNED_V1] [A_SECRET_REACHES_A_MACHINE_BY_QR_OR_BY_HAND_V1] (John, 5 Dec 2026: "there is a secret,
    and that the secret is deployed by QR code, or entered manually.") Shows the secret this node holds for a Role, or
    the network's (NAME default), as the FrogNet secret line a phone scans and another node takes:
        fdfsec1 NAME STEP SECRET
    (what the Communicator's "Show the secret as a QR code" shows and its Android app scans: SecretQr.java). It is
    printed on this terminal, as a QR code when qrencode is installed and as the line itself, and nowhere else: not
    logged, not written to a tuple. A copy of the secret FILE does not decode on another machine; this line does."""
    import base64
    import subprocess
    from core import channel_frame as F
    name = "default" if a.role.lower() in ("default", "semantic", "network", "system") else a.role.lower()
    try:
        secret, step, _own = F.read_secret("" if name == "default" else name)
    except F.DoesNotOpen as e:
        print("this node holds no secret for %s (%s). Make one (channel_admin.py secret %s) or take one (channel_admin.py take)." % (name, e, name))
        return 1
    line = "fdfsec1 %s %d %s" % (name, step, base64.urlsafe_b64encode(secret).rstrip(b"=").decode())
    what = "the network's secret" if name == "default" else "the secret of the Role %r" % name
    print("%s, hash %s%s. On another node:  channel_admin.py take   (then scan or type this line)" % (what, F.secret_fingerprint(secret), ", at step %d" % step if step else ""))
    if subprocess.run(["sh", "-c", "command -v qrencode"], capture_output=True).returncode == 0:
        subprocess.run(["qrencode", "-t", "ANSIUTF8", line])
    print(line)
    return 0


def cmd_take(a) -> int:
    """The other half: this node takes a secret from a FrogNet secret line, typed or pasted at the prompt (it is not
    echoed and is not an argument, so it is in no shell history and no process list), and keeps it at its step, encoded
    with this machine's own value. A secret this node already holds at the same or a later step is left alone."""
    import base64
    import getpass
    from core import channel_frame as F
    line = (getpass.getpass("the FrogNet secret line (fdfsec1 ...): ") if sys.stdin.isatty() else sys.stdin.readline()).strip()
    p = line.split(" ")
    if len(p) != 4 or p[0] != "fdfsec1" or not p[2].isdigit():
        print("that is not a whole FrogNet secret line (fdfsec1 NAME STEP SECRET): nothing was changed")
        return 2
    name, step = p[1].lower(), int(p[2])
    try:
        secret = base64.urlsafe_b64decode(p[3] + "=" * (-len(p[3]) % 4))
    except Exception:
        secret = b""
    if len(secret) < 32 or "/" in name or name.startswith("."):
        print("that line's secret does not decode: nothing was changed")
        return 2
    what = "the network's secret" if name == "default" else "the secret of the Role %r" % name
    try:
        _have, at, _own = F.read_secret("" if name == "default" else name)
    except F.DoesNotOpen:
        at = None
    if at is not None and at >= step:
        print("this node already holds %s at step %d; the line is at step %d. Nothing was changed." % (what, at, step))
        return 0
    os.makedirs(F.SECRETS, mode=0o700, exist_ok=True)
    if at is None:
        fd = os.open(os.path.join(F.SECRETS, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(secret if not step else F.STEPPED + str(step).encode() + b"\n" + secret)
        F.read_secret("" if name == "default" else name)          # (its first read stores it encoded with this machine's own value)
    else:
        F.keep_secret(name, secret, step)
    print("this node now holds %s, hash %s%s." % (what, F.secret_fingerprint(secret), ", at step %d" % step if step else ""))
    return 0


PHRASE_ROUNDS = 600000


def secret_of_phrase(role: str, phrase: str) -> bytes:
    """[A_ROLES_SECRET_IS_A_PHRASE_V1] the Role's secret, from the phrase its people know: PBKDF2-HMAC-SHA256 over the
    phrase as typed, salted with the Role's name, 600,000 rounds, 32 bytes. The same phrase typed on another machine
    gives the same secret; nothing else is needed to make it and nothing made from it is kept anywhere but here."""
    return hashlib.pbkdf2_hmac("sha256", phrase.encode("utf-8"), b"frognet role secret\n" + role.lower().encode("utf-8"), PHRASE_ROUNDS, 32)


def cmd_phrase(a) -> int:
    """[A_ROLES_SECRET_IS_A_PHRASE_V1] (John Fawcett, 6 Dec 2026: "The role's secret needs to be something a human can
    remember"; 5 Dec: "there is a secret, and that the secret is deployed by QR code, or entered manually.")
    This node takes the Role's secret from its phrase, typed at the prompt (not echoed, not an argument: it is in no
    shell history and no process list) or given as one line on the standard input. Only the secret made from it is
    kept, in this node's secrets directory, readable by root, encoded with this machine's own value. The phrase is
    not kept. Nothing made from the phrase or the secret is written into any memory, tuple or log: a machine knows it
    typed the right phrase because the Role opens. A node that already holds a secret for the Role keeps it unless
    --replace is given."""
    import getpass
    from core import channel_frame as F
    role = a.role.lower()
    name = "default" if role in ("default", "semantic", "network", "system") else role
    if "/" in name or name.startswith("."):
        print("%r is not a Role's name: nothing was changed" % a.role); return 2
    what = "the network's secret" if name == "default" else "the secret of the Role %r" % name
    if sys.stdin.isatty():
        phrase = getpass.getpass("the phrase of %s: " % what)
        if phrase != getpass.getpass("the same phrase again: "):
            print("the two were not the same: nothing was changed"); return 2
    else:
        phrase = sys.stdin.readline().rstrip("\r\n")
    if len(phrase) < 8:
        print("a phrase is at least 8 characters: nothing was changed"); return 2
    secret = secret_of_phrase(name, phrase)
    try:
        have, at, _own = F.read_secret("" if name == "default" else name)
    except F.DoesNotOpen:
        have, at = None, None
    path = os.path.join(F.SECRETS, name)
    if have is not None:
        if at == 0 and have == secret:
            print("this node already holds %s from that phrase, hash %s. Nothing was changed." % (what, F.secret_fingerprint(secret)))
            return 0
        if not a.replace:
            print("this node holds another secret for it (hash %s%s). Nothing was changed. To put the phrase's in its place: phrase %s --replace"
                  % (F.secret_fingerprint(have), ", moved forward to step %d by key changes" % at if at else "", a.role))
            return 2
        os.remove(path)
    os.makedirs(F.SECRETS, mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(secret)
    F.read_secret("" if name == "default" else name)              # (its first read stores it encoded with this machine's own value)
    print("this node now holds %s, made from the phrase, hash %s. Type the same phrase on every other machine that has the Role, "
          "or give it this node's FrogNet secret line (line %s)." % (what, F.secret_fingerprint(secret), a.role))
    return 0


def cmd_state(a) -> int:
    """[THE_ADMIN_APP_SETS_THE_CHANNEL_V1] one line of JSON: the Role's setting as its own memory holds it now, without its
    number or its check, and whether this node holds a secret for the Role. What fdf-app compares the Admin's
    configuration with."""
    from core import channel_frame as F
    from core import channel_protection as P
    role = a.role.lower()
    v = settings().get(role) or {}
    try:
        F.secret_of(role); secret = True
    except Exception:
        secret = False
    print(json.dumps({"state": {"role": role, "protocol": v.get("driver") or "tcp", "sealed": bool(v.get("number")), "cipher": v.get("protection") or "",
                                "key_changes": int(v.get("step") or 0), "secret_here": secret, "ciphers": sorted(P.PROTECTIONS), "protocols": list(PROTOCOLS)}}, sort_keys=True))
    return 0


def cmd_setting(a) -> int:
    """[THE_RAM_HOST_IS_GIVEN_THE_SETTING_THE_ADMIN_WROTE_V1] (6 Dec 2026) one line of JSON: the Role's setting as the Role's
    own memories hold it now, whole (its tuple as its Admin wrote it: the protocol, the cipher, the number, the step and
    the check; no key and no secret is in a setting). fdf-app runs this on the machine that serves a RAM of the Role
    and keeps what it prints in the file that RAM's host reads; it logs none of it.
    Until this, fdf-app read (channel, setting.<role>) in the ControlRam. `set` writes the setting in the Role's own
    memory under the core's own name for it; nothing was ever at the name fdf-app read, so on John's nodes no RAM host
    was given a setting, no program on a Role's RAM was told one, and a protocol or cipher its Admin set never reached
    the Role's RAM sessions (his five races of 6 Dec: "driver=tcp protection=aes-256-gcm" in every line while he
    changed both). The test that covered it wrote the tuple by hand at the name fdf-app read."""
    role = a.role.lower()
    v = settings().get(role)
    print(json.dumps({"setting": ({k: x for k, x in v.items() if k not in ("ts", "stamp")} if v else None)}, sort_keys=True))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The Admin's acts on a Role's channel (%s)." % BUILD)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("secret"); p.add_argument("role"); p.set_defaults(fn=cmd_secret)
    p = sub.add_parser("show"); p.add_argument("role", nargs="?", default=""); p.set_defaults(fn=cmd_show)
    p = sub.add_parser("state"); p.add_argument("role"); p.set_defaults(fn=cmd_state)
    p = sub.add_parser("setting"); p.add_argument("role"); p.set_defaults(fn=cmd_setting)
    p = sub.add_parser("line"); p.add_argument("role"); p.set_defaults(fn=cmd_line)
    p = sub.add_parser("take"); p.set_defaults(fn=cmd_take)
    p = sub.add_parser("phrase"); p.add_argument("role"); p.add_argument("--replace", action="store_true"); p.set_defaults(fn=cmd_phrase)
    p = sub.add_parser("set"); p.add_argument("role")
    p.add_argument("--protocol", choices=PROTOCOLS)
    p.add_argument("--seal", action="store_true"); p.add_argument("--unseal", action="store_true")
    p.add_argument("--new-key", action="store_true"); p.add_argument("--algorithm", default="")
    p.add_argument("--wait", type=float, default=60.0)
    p.set_defaults(fn=cmd_set)
    a = ap.parse_args(argv)
    print("[CHANNEL-ADMIN] %s" % BUILD, flush=True)
    try:
        return a.fn(a)
    except Exception as e:
        print("[CHANNEL-ADMIN] %s: %s" % (type(e).__name__, e), flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
