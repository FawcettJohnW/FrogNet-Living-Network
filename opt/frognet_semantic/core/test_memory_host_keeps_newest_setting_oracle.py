#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
################################################################
"""[A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] oracle: a Role's Admin makes one write, and each machine that hosts a
memory of the Role keeps its own cell there at the newest setting among the Role's memories.

John's statement of work "Opportunistic Admin State Propagation", 28 Nov 2026, and his answers that day: the family is
the Role's channel setting; the stamp is the envelope's database timestamp; "Local tuple means you write it to the
ram you own"; a machine "writes its own first, then checks for more recent versions".

What is run is core/channel_setting.py's own code for what happens when a held read on a Role's memory returns
(_memory_returned), and the owner's write (write). What stands in: the stores (three, each with a clock of its own that
this oracle sets), and the machines (channel_setting keeps one machine's state in a process; here each machine's state
is put in place before that machine's turn). The held reads themselves, between machines, are
simulation/admin_state_tier.py.

Three machines, each hosting one memory of the Role units: Seattle5 unitsHost.alpha, Seattle3B unitsHost.bravo,
New-York-1 unitsHost.charlie. The Admin writes from Seattle7, which hosts none.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIR = tempfile.mkdtemp(prefix="memory-host-oracle-")
os.environ["FROGNET_CHANNEL_SECRETS"] = os.path.join(DIR, "no-secrets")     # no machine here holds a secret: a setting needs no check
HOSTS = os.path.join(DIR, "hosts")
os.environ["FROGNET_HOSTS"] = HOSTS
from core import channel_setting as C  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print("  %s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  " + str(detail)[:500]))


ROLE = "units"
SITE = {"Seattle5": ("10.250.250.1", "unitsHost.alpha"), "Seattle3B": ("10.251.251.1", "unitsHost.bravo"),
        "New-York-1": ("10.123.123.1", "unitsHost.charlie")}
ADMIN = "10.170.170.1"                                    # Seattle7
MEMS = sorted(m for _ip, m in SITE.values())


class Store:
    """One machine's store: rows as api.php hands them, an id for each cell made, and the database's own clock."""
    def __init__(self, clock):
        self.clock, self.rows, self.next_id, self.up = clock, [], 1, True


STORES = {}
ME = {"ip": ADMIN}
WRITES = []                                               # (who, memory, value) for every write made
REMOVED = []                                              # (who, memory, cell id) for every cell removed


class T:
    @staticmethod
    def my_ip():
        return ME["ip"]

    @staticmethod
    def var_name(var, scope):
        return "SD:%s.%s" % (var, scope)

    @staticmethod
    def put(service, var, scope, value, dbhost=None, own=True, **k):
        st = STORES[dbhost]
        if not st.up:
            raise OSError("%s does not answer" % dbhost)
        name = T.var_name(var, scope)
        WRITES.append((ME["ip"], dbhost, dict(value)))
        for r in st.rows:
            if r["SensorName"] == name and r["SensorAddress"] == ME["ip"]:
                r["data"], r["UpdatedAtEpoch"] = dict(value), st.clock
                return True
        st.rows.append({"SensorID": st.next_id, "SensorName": name, "SensorAddress": ME["ip"], "UpdatedAtEpoch": st.clock, "data": dict(value)})
        st.next_id += 1
        return True

    @staticmethod
    def _values_raw(service, dbhost=None, name_like=None, **k):
        st = STORES[dbhost]
        if not st.up:
            raise OSError("%s does not answer" % dbhost)
        return [dict(r, data=dict(r["data"])) for r in st.rows if name_like is None or r["SensorName"] == name_like]

    @staticmethod
    def _delete_by_id(dbhost, sensor_id, **k):
        st = STORES[dbhost]
        n = len(st.rows)
        REMOVED.append((ME["ip"], dbhost, sensor_id))
        st.rows = [r for r in st.rows if r["SensorID"] != sensor_id]
        return len(st.rows) != n


class H:
    HOSTS = HOSTS


C._tuples = lambda: (T, H)
C.report = lambda: None                                   # an end's report is not what is tested here
C._nothing_of_a_role_is_left_in_the_controlram = lambda role: None
STATE = {}                                                # a machine's name -> what channel_setting holds for it


def machine(name):
    """Put machine `name` in place: its address and what its process holds."""
    ME["ip"] = SITE[name][0] if name in SITE else ADMIN
    st = STATE.setdefault(name, {"_mem": {}, "_own": {}, "_rams": {}, "_stamps": {}, "_ignored": {}})
    C._mem, C._own, C._rams, C._stamps, C._ignored = st["_mem"], st["_own"], st["_rams"], st["_stamps"], st["_ignored"]
    C._mem_holds = {m: object() for m in MEMS}
    C._learned.clear()
    return st


def keep(name):
    STATE[name]["_rams"], STATE[name]["_stamps"] = C._rams, C._stamps      # _take replaces the dict it holds


def turn(name, mems=None):
    """Machine `name`'s held reads return: its own memory first, then the Role's others (a memory whose store does
    not answer returns nothing: its hold was not taken). Returns the writes it made."""
    machine(name)
    n = len(WRITES)
    own = SITE[name][1]
    for mem in [own] + [m for m in (mems or MEMS) if m != own]:
        if not STORES[mem].up:
            continue
        rows = T._values_raw("channel", mem, name_like=T.var_name("setting", ROLE))
        newest = C._newest(rows, ROLE, mem)
        C._memory_returned(mem, None if newest is None else (newest, C._own_cell(rows, ROLE, mem)))
        keep(name)
    return WRITES[n:]


def rounds(names=("Seattle5", "Seattle3B", "New-York-1")):
    """Every machine's reads return, again and again, until one whole round writes nothing. Returns the rounds that wrote."""
    n = 0
    while any([turn(x) for x in names]):
        n += 1
        if n > 10:
            raise RuntimeError("the machines did not stop writing in 10 rounds")
    return n


def local(name):
    """Machine `name`'s own cell in the memory it hosts: (stamp, setting) or None."""
    ME["ip"] = SITE[name][0]
    mem = SITE[name][1]
    return C._own_cell([dict(r, data=dict(r["data"])) for r in STORES[mem].rows], ROLE, mem)      # the oracle looks into the store itself


def admin_writes(value, into_hosts=MEMS):
    """The Admin's one write, from Seattle7, whose hosts file names the memories `into_hosts`."""
    machine("Seattle7")
    with open(HOSTS, "w") as f:
        f.write("10.170.170.1 FrogNetHost.Seattle7\n" + "".join("%s %s\n" % (ip, m) for ip, m in SITE.values() if m in into_hosts))
    n = len(WRITES)
    ok = C.write(dict(value), ram=ROLE)
    with open(HOSTS, "w") as f:
        f.write("".join("%s FrogNetHost.%s\n%s %s\n" % (ip, name, ip, m) for name, (ip, m) in SITE.items()))
    return ok, WRITES[n:]


def main():
    for i, m in enumerate(MEMS):
        STORES[m] = Store(1000)
    with open(HOSTS, "w") as f:
        f.write("".join("%s FrogNetHost.%s\n%s %s\n" % (ip, name, ip, m) for name, (ip, m) in SITE.items()))
    everyone = ("Seattle5", "Seattle3B", "New-York-1")
    says = lambda: {n: (None if local(n) is None else (local(n)[1].get("driver"), list(local(n)[0]))) for n in everyone}

    print("1. one write by the Admin reaches every machine's own memory")
    ok, w = admin_writes({"driver": "tcp"})
    check("the Admin's act is ONE write, into one memory of the Role", ok and len(w) == 1 and w[0][1] == "unitsHost.alpha", w)
    rounds()
    cells = says()
    check("every machine's own cell, in the memory it hosts, holds the setting", all(c and c[0] == "tcp" for c in cells.values()), cells)
    check("with the SAME stamp on every machine: the Admin's write's (the envelope's database timestamp, the cell's id, the memory)",
          len({tuple(c[1]) for c in cells.values()}) == 1 and cells["Seattle5"][1] == [1000, 1, "unitshost.alpha"], cells)
    check("no machine wrote into a memory it does not host", all(m == dict(SITE.values())[ip] if ip != ADMIN else True
                                                                 for ip, m, _v in WRITES), [(a, b) for a, b, _ in WRITES])

    print("2. the same setting read again changes nothing")
    before = len(WRITES)
    turn("Seattle5"); turn("Seattle3B"); turn("New-York-1"); turn("Seattle3B")
    check("every machine's reads returned again and nothing was written", len(WRITES) == before, WRITES[before:])

    print("3. a machine that was away takes the newest setting when it is back")
    for st in STORES.values():
        st.clock = 2000
    STORES["unitsHost.charlie"].up = False                # New-York-1 is away: its store answers no one
    admin_writes({"driver": "chorus"}); rounds(("Seattle5", "Seattle3B"))
    for st in STORES.values():
        st.clock = 2100
    admin_writes({"driver": "openqasm"}); rounds(("Seattle5", "Seattle3B"))
    for st in STORES.values():
        st.clock = 2200
    admin_writes({"driver": "chorus", "number": 7}); rounds(("Seattle5", "Seattle3B"))
    STORES["unitsHost.charlie"].up = True
    was = says()["New-York-1"]
    check("while it was away its own cell kept the setting it had", was[0] == "tcp" and was[1][0] == 1000, was)
    for st in STORES.values():
        st.clock = 2300
    before = len(WRITES)
    turn("New-York-1")
    now = local("New-York-1")
    check("back, it took the newest of the three written meanwhile, with that write's stamp",
          now[1] == {"driver": "chorus", "number": 7} and now[0][0] == 2200, now)
    check("it wrote its own memory once, and nothing in between was replayed", len(WRITES) - before == 1, WRITES[before:])
    rounds()
    cells = says()
    check("and the machines that stayed did not go back to the setting it came back with",
          all(c[0] == "chorus" and c[1][0] == 2200 for c in cells.values()), cells)

    print("4. a machine that comes to host a memory writes its own first, then takes what is newer")
    STORES["unitsHost.charlie"].rows = []                 # the memory is new on New-York-1 (it moved there; its store is empty)
    st = machine("New-York-1")
    st["_rams"], st["_stamps"] = {ROLE: {"driver": "tcp"}}, {ROLE: (1000, 1, "unitshost.alpha")}     # what its process held from before
    st["_mem"].clear(); st["_own"].clear()
    machine("New-York-1")
    before = len(WRITES)
    mem = "unitsHost.charlie"
    C._memory_returned(mem, None); keep("New-York-1")     # its own memory's read returns first: no cell
    first = local("New-York-1")
    check("its own first: the setting it held, with the stamp that setting had (not the time of this write, 2300)",
          first is not None and first[1] == {"driver": "tcp"} and first[0] == (1000, 1, "unitshost.alpha") and len(WRITES) - before == 1, first)
    turn("Seattle5"); turn("Seattle3B")
    cells = says()
    check("the others read its cell and keep the newer setting they hold: an old setting written late is not the newest",
          cells["Seattle5"][0] == "chorus" and cells["Seattle3B"][0] == "chorus", cells)
    turn("New-York-1")
    check("then it reads the Role's other memories and takes the newer one", local("New-York-1")[1] == {"driver": "chorus", "number": 7}, local("New-York-1"))

    print("5. an older or a duplicate cell does not replace a newer one")
    ME["ip"] = "10.28.28.1"                               # another machine writes an old setting into bravo, late
    T.put("channel", "setting", ROLE, {"driver": "tcp", "stamp": [900, 4, "unitshost.alpha"]}, dbhost="unitsHost.bravo")
    T.put("channel", "setting", ROLE, {"driver": "chorus", "number": 7, "stamp": list(local("Seattle5")[0])}, dbhost="unitsHost.alpha")
    before = len(WRITES)
    rounds()
    cells = says()
    check("every machine still holds the newest, and wrote nothing", all(c[0] == "chorus" for c in cells.values()) and len(WRITES) == before,
          (cells, WRITES[before:]))

    print("6. equal timestamps: every machine picks the same cell")
    for name, drv in (("unitsHost.alpha", "tcp"), ("unitsHost.bravo", "openqasm")):
        STORES[name].clock = 5000
        STORES[name].next_id = 50                         # the same database second and the same cell id in two stores
        ME["ip"] = "10.28.28.1" if drv == "tcp" else "10.29.29.1"
        T.put("channel", "setting", ROLE, {"driver": drv}, dbhost=name)
    rounds()
    cells = says()
    check("two Admins' writes with the same timestamp and id, in two memories: all three machines hold the one in the memory "
          "whose name sorts last (unitsHost.bravo)", {c[0] for c in cells.values()} == {"openqasm"} and
          {tuple(c[1]) for c in cells.values()} == {(5000, 50, "unitshost.bravo")}, cells)
    picks = []
    for order in (["unitsHost.alpha", "unitsHost.bravo"], ["unitsHost.bravo", "unitsHost.alpha"]):
        best = None
        for mem in order:
            cell = C._newest(T._values_raw("channel", mem), ROLE, mem)
            best = cell if best is None or cell[0] > best[0] else best
        picks.append(best[1]["driver"])
    check("whichever memory is read first", picks == ["openqasm", "openqasm"], picks)

    print("7. a store whose clock is behind: the Admin's write is still the newest")
    STORES["unitsHost.alpha"].clock = 100                 # Seattle5 started with no network and has the time it woke with
    ok, w = admin_writes({"driver": "tcp", "number": 9})
    newest = C._newest(T._values_raw("channel", "unitsHost.alpha"), ROLE, "unitsHost.alpha")
    check("its store stamped the write 100, older than the setting it replaces (5000): the write carries the stamp one second "
          "past the newest the Admin's machine read", ok and newest[1] == {"driver": "tcp", "number": 9} and newest[0][0] == 5001, (newest, w))
    rounds()
    cells = says()
    check("and every machine takes it", all(c[0] == "tcp" and c[1][0] == 5001 for c in cells.values()), cells)

    print("8. a split: an Admin on each side; the merge")
    for st in STORES.values():
        st.clock = 6000
    STORES["unitsHost.charlie"].up = False                # New-York-1 on one side, Seattle5 and Seattle3B on the other
    admin_writes({"driver": "chorus", "number": 11}, into_hosts=["unitsHost.alpha", "unitsHost.bravo"])
    rounds(("Seattle5", "Seattle3B"))
    STORES["unitsHost.charlie"].up, STORES["unitsHost.alpha"].up, STORES["unitsHost.bravo"].up = True, False, False
    STORES["unitsHost.charlie"].clock = 6050
    admin_writes({"driver": "openqasm", "number": 12}, into_hosts=["unitsHost.charlie"])
    turn("New-York-1")
    check("apart, each side holds its own Admin's setting", says()["Seattle5"][0] == "chorus" and says()["New-York-1"][0] == "openqasm", says())
    for st in STORES.values():
        st.up = True
    rounds()
    cells = says()
    check("merged, every machine holds the one written later (New-York-1's side, 6050)",
          all(c[0] == "openqasm" and c[1][0] == 6050 for c in cells.values()), cells)

    print("9. an end told a sealed Role's number before it has read the setting")
    st = machine("Seattle7")
    st["_rams"].clear(); st["_stamps"].clear(); st["_mem"].clear(); st["_own"].clear()
    machine("Seattle7")
    try:
        told = C.learned(ROLE, 77)
        keep("Seattle7")
        check("it takes the number up as before ([AN_END_THAT_HAS_JUST_STARTED_LEARNS_THE_NUMBER_V1]) and writes no cell from it",
              told is True and C._rams.get(ROLE, {}).get("learned") and C._rams[ROLE].get("number") == 77, C._rams)
    except Exception as e:
        check("it takes the number up as before ([AN_END_THAT_HAS_JUST_STARTED_LEARNS_THE_NUMBER_V1])", False, "%s: %r" % (type(e).__name__, e))

    print("10. no machine removes another machine's cell")
    check("through all of the above no cell was removed by anyone: a machine rewrites its own cell and touches no other "
          "(removing 'the older cell' by its id lost a write between machines, 28 Nov 2026)", not REMOVED, REMOVED)

    print("11. a report refused because the Role is sealed is written again at once ([A_REPORT_REFUSED_FOR_THE_SEAL_IS_WRITTEN_AGAIN_V1])")
    # (between machines, 28 Nov 2026: the report went out 57 ms before this node's proxy sealed for the Role, the
    # memory's daemon refused it, and it was owed to a held read that did not return: the Admin waited 60 s.)
    def reports(refusals, why):
        """The report writer run once on Seattle5, with the memory's store refusing the first `refusals` reports for
        the reason `why`. Returns (the reports sent to the Role's memories, whether a report is still owed)."""
        machine("Seattle5")
        sent, said = [], {"why": ""}

        class R(T):
            @staticmethod
            def put(service, var, scope, value, dbhost=None, own=True, **k):
                if dbhost == C.CONTROL_RAM:
                    return True
                sent.append((dbhost, scope))
                said["why"] = why if len(sent) <= refusals else ""
                return len(sent) > refusals

            @staticmethod
            def last_put_failure():
                return said["why"]
        was = C._tuples, C.memories, C.builds
        C._tuples, C.memories, C.builds = (lambda: (R, H)), (lambda role=None: {MEMS[0]: ROLE}), (lambda: "the oracle")
        try:
            C._say_where_i_am(None)
        finally:
            C._tuples, C.memories, C.builds = was
        return sent, C._report_owed
    seal = "HTTPError:HTTP Error 403: Forbidden body=Daemon: the Role 'units' is sealed: its traffic is taken only inside the frame [SEALED_AT_NUMBER 77]"
    sent, owed = reports(0, "")
    check("a report that is taken is written once", len(sent) == 1 and not owed, (sent, owed))
    sent, owed = reports(2, seal)
    check("refused twice for the seal, it is written a third time at once and nothing is owed", len(sent) == 3 and not owed, (sent, owed))
    sent, owed = reports(9, seal)
    check("refused every time for the seal, it is written four times in all (three again) and is then owed to the next held read",
          len(sent) == 4 and owed, (sent, owed))
    sent, owed = reports(9, "URLError:<urlopen error [Errno 111] Connection refused>")
    check("refused for any other reason it is written once and owed to the next held read, as before", len(sent) == 1 and owed, (sent, owed))

    print("\n%d passed, %d failed" % (passed, failed))
    print("ORACLE: %s" % ("PASS" if not failed else "FAIL"))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
