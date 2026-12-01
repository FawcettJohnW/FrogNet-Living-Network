################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#                                                              #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#                                                              #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""
test_inherited_admission_oracle.py - a node connected to a member is admitted on that member's word.

[INHERITED_ADMISSION_V1] John, 2026-11-28: "the invitation can be inherited ... only one machine on a LAN is required
to have an original invitation ... if you connect to another machine that has a network RAM, then you inherit that
invitation"; "This is probably a per ram setting"; and "If a machine joins the net and gets a route, then splits, it
has no wg tunnel of its own. This is probably wrong." So every node holds its own admission (its own key, its own
edge), taken through the member it is connected to.

This oracle is the rules, on the programs' own code with nothing running. The exchange itself, between real installs
and a real region, is docs/inherited-admission-2026-11-28.

PLANE 1  every node has the programs: the unit, the bundle, the node installer with no invitation, the FrogNet installer
PLANE 2  who a node asks (fdf-inherit neighbours): the .1 of each /24 it holds an address on; each lease it gave
PLANE 3  whom a member vouches for (fdf-inherit Member.place): only a node on a link with it; where the route goes
PLANE 4  the region (fdf-identity admit): the RAM's setting; the same key asked twice is admitted once; another key is not
"""
import base64
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FDF = os.path.join(REPO, "opt", "fdf", "src", "fdf-source", "fdf")
SRC = os.path.join(REPO, "opt", "fdf", "src", "fdf-source")
PROBS = []


def check(ok, label):
    print(f"  {'PASS' if ok else 'FAIL'} {label}")
    if not ok:
        PROBS.append(label)


def load(name):
    os.environ["FDF_PY"] = os.path.join(FDF, "lib", "python")
    path = os.path.join(FDF, "bin", name)
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_") + "_under_test", path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


def text(*parts):
    return open(os.path.join(REPO, *parts), errors="replace").read()


def main():
    print("=== PLANE 1: every node has the programs ===")
    check(os.access(os.path.join(FDF, "bin", "fdf-inherit"), os.X_OK), "opt/fdf/.../bin/fdf-inherit is there and runs")
    unit = text("etc", "systemd", "system", "fdf-inherit.service")
    check("ExecStart=/usr/bin/python3 /opt/fdf/bin/fdf-inherit serve" in unit and "WantedBy=multi-user.target" in unit,
          "fdf-inherit.service runs `fdf-inherit serve`")
    check("etc/systemd/system/fdf-inherit.service" in text("opt", "fdf", "src", "fdf-source", "rinab", "tools", "make_deliverables.sh"),
          "the node bundle carries the unit (make_deliverables.sh)")
    hdr = text("opt", "fdf", "src", "fdf-source", "deliverables", "header.sh")
    check('elif [ $# -eq 0 ]; then echo "== laying the FD&F programs' in hdr and "systemctl enable frognet-host.service fdf-inherit.service" in hdr   # 1 Dec 2026: each app is its own service (fdf-app r56), enabled by fdf-app
          and "systemctl restart fdf-inherit.service" in hdr,
          "the node installer with no invitation, on a node in no region, lays the programs, joins nothing, starts fdf-inherit")
    inst = text("usr", "local", "bin", "installer", "frognet_install.sh")
    lay = inst.find('log "No --invite: laying the FD&F programs')
    check(lay > 0 and 'bash "$FDF_RUN" \\' in inst[lay:lay + 400] and 'if [[ -n "$REGION_RAM" ]]; then\n    FDF_RUN=' not in inst,
          "the FrogNet installer runs the node installer on every install: without --invite, with no argument")

    print("=== PLANE 2: who a node asks ===")
    inh = load("fdf-inherit")
    tmp = tempfile.mkdtemp(prefix="inherit-oracle-")
    leases = os.path.join(tmp, "leases")
    with open(leases, "w") as f:
        f.write("1 aa:bb 10.74.74.40 H9 *\n1 aa:cc 10.74.74.41 phone *\n1 aa:dd 10.99.99.7 stale *\n")
    os.makedirs(os.path.join(tmp, "sentinels"))
    with open(os.path.join(tmp, "sentinels", "not_frognet.tsv"), "w") as f:
        f.write("10.74.74.41\t1\n")
    inh.LEASES, inh.SENTINELS = leases, os.path.join(tmp, "sentinels")
    inh.addrs = lambda: [("10.74.74.1", 24, "eth2"), ("10.74.74.2", 24, "eth2"), ("10.72.72.21", 24, "eth1")]
    nb = inh.neighbours("10.74.74.1")
    check(("10.72.72.1", "10.72.72.21") in nb, "it holds 10.72.72.21 on another node's /24: it asks that /24's .1 (%s)" % nb)
    check(("10.74.74.40", "10.74.74.1") in nb, "it gave the lease 10.74.74.40: it asks there")
    check(not any(h == "10.74.74.41" for h, _s in nb), "a lease it has found not to be FrogNet is not asked")
    check(not any(h in ("10.74.74.1", "10.74.74.2", "10.99.99.7") for h, _s in nb), "its own addresses, and a lease that is not on the /24 it serves, are not asked")

    print("=== PLANE 3: whom a member vouches for ===")
    m = object.__new__(inh.Member)
    m.gw, m.name = "10.72.72.1", "H2"
    inh.addrs = lambda: [("10.72.72.1", 24, "eth2"), ("10.72.72.2", 24, "eth2"), ("10.71.71.21", 24, "eth1")]
    where, why = m.place({"name": "H4", "subnet": "10.74.74.0/24", "link": "10.72.72.21"})
    check(where == ("down", "eth2"), "a node holding a lease on the /24 the member serves: vouched for; its /24 is routed to its lease, on the LAN (%s)" % (where,))
    where, why = m.place({"name": "H1", "subnet": "10.71.71.0/24", "link": "10.71.71.1"})
    check(where == ("up", ""), "a node whose /24 the member holds an address on: vouched for; no route is needed (%s)" % (where,))
    for bag, what in (({"name": "X", "subnet": "10.80.80.0/24", "link": "10.80.80.1"}, "a node on no link with the member"),
                      ({"name": "X", "subnet": "10.80.80.0/24", "link": "10.90.90.5"}, "a link address that is on neither /24"),
                      ({"name": "X", "subnet": "10.72.72.0/24", "link": "10.72.72.30"}, "a want for the member's own /24"),
                      ({"name": "X", "subnet": "10.253.1.0/24", "link": "10.72.72.30"}, "a want for an overlay's range"),
                      ({"name": "X", "subnet": "10.80.0.0/16", "link": "10.72.72.30"}, "a want for more than a /24"),
                      ({"name": "X", "subnet": "nonsense", "link": "10.72.72.30"}, "a want that says no subnet")):
        where, why = m.place(bag)
        check(where is None and bool(why), "CONTROL %s: not vouched for, and said (%s)" % (what, (why or "")[:70]))

    print("=== PLANE 4: the region ===")
    adm_dir = os.path.join(tmp, "admitted")
    os.makedirs(adm_dir)
    hubenv = os.path.join(tmp, "hub.env")
    with open(hubenv, "w") as f:
        f.write("RINA_RAM=10.253.253.254:51888\nFDF_AREA=rig\n")
    os.environ["FDF_HUB_ENV"], os.environ["FDF_ADMITTED"] = hubenv, adm_dir
    ident = load("fdf-identity")
    ident.log = lambda *a: None

    class Ram:
        def __init__(self, rows): self.rows = rows
        def read(self, service, variable="", instance="", **k):
            return [r for r in self.rows if service == "inherit" and variable == "setting"]

    row = lambda i, area, allow: {"id": i, "instance": area, "bag": {"allow": allow, "by": "H1"}}
    check(ident.inherit_allowed(Ram([]), "rig")[0] is True, "no setting written: a member's word admits (the default)")
    check(ident.inherit_allowed(Ram([row(5, "rig", False)]), "rig")[0] is False, "(inherit, setting, rig) {allow: false}: it does not")
    check(ident.inherit_allowed(Ram([row(5, "rig", False), row(9, "rig", True)]), "rig")[0] is True, "the newest row is the setting")
    check(ident.inherit_allowed(Ram([row(5, "other", False)]), "rig")[0] is True, "another RAM's setting is not this RAM's")

    calls = []

    def fake_invite(argv, **k):                             # fdf-invite NAME --pubkey PUB: what it prints for an admission
        calls.append(argv)
        name, pub = argv[2], argv[4]
        json.dump({"name": name, "edge": "10.253.1.7", "pubkey": pub}, open(os.path.join(adm_dir, name + ".json"), "w"))
        adm = {"inv": {"area": "rig", "member": {"name": name, "edge": "10.253.1.7"}}, "site_key_sealed": "sealed-to-" + pub[:6]}
        out = "fdfadm1." + base64.urlsafe_b64encode(json.dumps(adm).encode()).decode().rstrip("=") + "\n"
        return types.SimpleNamespace(returncode=0, stdout=out, stderr="")

    ident.subprocess = types.SimpleNamespace(run=fake_invite)
    k1 = base64.b64encode(b"\x01" * 32).decode()
    k2 = base64.b64encode(b"\x02" * 32).decode()
    want = {"name": "H4", "kind": "node", "again": False, "pubkey": k1, "vouched_by": "H2"}
    r = ident.admit(dict(want), Ram([row(5, "rig", False)]))
    check(r.get("ok") is False and "member's word" in r.get("why", "") and not calls,
          "setting deny: a vouched want is refused, says why and what to do, and nothing is admitted (%s)" % r.get("why", "")[:80])
    r = ident.admit({"name": "H7", "kind": "node", "again": False, "pubkey": k2}, Ram([row(5, "rig", False)]))
    check(r.get("ok") is True, "setting deny: a want that is not vouched (the door's, an operator's) is not the setting's business")
    r1 = ident.admit(dict(want), Ram([]))
    check(r1.get("ok") is True and r1.get("edge") == "10.253.1.7" and r1.get("site_key_sealed") == "sealed-to-" + k1[:6],
          "setting allow: the node's own key is admitted, its edge and the site key sealed to that key come back")
    r2 = ident.admit(dict(want), Ram([]))
    check(r2.get("ok") is True and r2.get("edge") == r1.get("edge"), "the same node with the same key asks again (after a split, a reboot): the same edge")
    r3 = ident.admit(dict(want, pubkey=k2), Ram([]))
    check(r3.get("ok") is False and "another key" in r3.get("why", ""), "CONTROL the same name with another key: refused (%s)" % r3.get("why", "")[:60])

    print()
    if PROBS:
        print("RESULT: FAIL (%d)" % len(PROBS))
        for p in PROBS:
            print("  - " + p)
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
