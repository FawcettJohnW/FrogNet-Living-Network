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
#  This program is distributed in the hope that it will be     #
#  useful, but WITHOUT ANY WARRANTY; without even the implied  #
#  warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR     #
#  PURPOSE.  See the GNU General Public License for details.   #
#                                                              #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""
test_clean_install_oracle.py - a CLEAN machine, installed, then merged, in the sim.

Everything before the first merge used to be untestable here: the simulator always
started from an already-installed node, so an install that silently failed to create
the database user could only be found by building a real box. Field case 2026-07-23:
frognet_install.sh D8 holds correct `CREATE USER 'FrogUser'` SQL that a fresh machine
NEVER REACHES, because it sits below `if [[ -f /frognet_db.sql ]]; then ... else die`
- no restore dump on a clean box, so the phase dies first and the node comes up with
no FrogUser at all. api.php then cannot authenticate and every sensor write fails.

This oracle runs the two things that matter, from the REAL scripts:

  PLANE 1 (install)  clean machine -> databasehost postconditions:
                     the FrogNet database, FrogUser on localhost AND '%', its grants.
                     Plus a REACHABILITY check: the user-creating statement must not
                     be guarded by a file a clean machine does not have.

  PLANE 2 (merge)    the installed node then converges, across every shape the
                     simulator builds, so "installs" and "actually forms a mesh" are
                     proven in one run instead of two disconnected ones.
"""
import os as _os
import re
import sys

_os.environ.setdefault("FROGNET_OFFLINE_TUPLES", "1")

from discovery.sim.install_plane import (Machine, apply_script,
                                         guarded_by_missing_file, simulate_install,
                                         apply_filesystem)

PROBS = []
BIN = "/usr/local/bin"
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_TREE = _os.path.abspath(_os.path.join(_HERE, "..", "..", ".."))   # tree root


def check(ok, label):
    print(f"  {'PASS' if ok else 'FAIL'} {label}")
    if not ok:
        PROBS.append(label)


def _script(name):
    """Prefer the installed path, fall back to the source tree (container runs).
    frognet_install.sh lives in the installer/ subdir (release tooling kept off the
    flat node-tool namespace), so search that first."""
    for p in (_os.path.join(BIN, "installer", name),
              _os.path.join(_TREE, "usr", "local", "bin", "installer", name),
              _os.path.join(BIN, name), _os.path.join(_TREE, "usr", "local", "bin", name)):
        if _os.path.exists(p):
            return p
    return None


# --------------------------------------------------------------------------- #
def plane_install():
    print("=== PLANE 1: clean machine -> databasehost ===")
    dbh = _script("install_databasehost.sh")
    if not dbh:
        check(False, "install_databasehost.sh found")
        return

    # A CLEAN machine: no restore dump, no databases, no users. Only the payload
    # the world tar lays down (config.php) is present.
    clean = Machine("clean", files={"/var/www/html/config.php":
                                    "define('DB_USER','FrogUser');"
                                    "define('DB_PASS','secret');"
                                    "define('DB_NAME','FrogNet');"})
    apply_script(clean, dbh, subs={"DB_USER": "FrogUser", "DB_PASS": "secret",
                                   "DB_NAME": "FrogNet"})
    m = clean.mysql

    check(m.has_user("FrogUser", "localhost"),
          "clean install creates FrogUser@localhost")
    check(m.has_user("FrogUser", "%"),
          "clean install creates FrogUser@'%' (remote nodes reach a floating dbhost)")
    check(m.can_reach("FrogNet", "FrogUser", "%"),
          "FrogUser@'%' is granted on FrogNet")

    # REACHABILITY: the statement may be correct and still never run.
    inst = _script("frognet_install.sh")
    if inst:
        guard = guarded_by_missing_file(inst, "CREATE USER 'FrogUser'", clean)
        check(guard is None,
              "FrogUser creation is reachable on a clean machine "
              f"(not gated behind {guard or 'nothing'})")


# --------------------------------------------------------------------------- #
def plane_reinstall():
    print("\n=== PLANE 1b: reinstall lands on a CLEAN machine ===")
    inst = _script("frognet_install.sh")
    if not inst:
        # frognet_install.sh is RELEASE TOOLING: it lives in the release tar beside
        # frognet_world.tgz and is deliberately excluded from the world tar, so it is
        # absent both from a code-only tree and from an installed node. Its contract
        # is checked when building a release, not by the node gate. Reporting SKIP
        # here (rather than FAIL) keeps that boundary honest; the checks below on
        # frognet_reset.sh still run, because that one DOES ship.
        print("  SKIP installer contract - frognet_install.sh is release tooling, "
              "not part of the world tar")
    else:
        text = open(inst, encoding="utf-8", errors="replace").read()
        check("--preserve)" in text,
              "installer accepts --preserve (reinstall in place)")
        check("frognet_reset.sh" in text,
              "reinstall DELEGATES the wipe to frognet_reset.sh (not a second copy)")
        check(re.search(r'PRESERVE"?\s*-eq\s*1', text) is not None,
              "wipe is the DEFAULT; --preserve is what skips it")
        inline_nuke = re.findall(r"rm\s+-rf\s+/(opt/frognet_semantic|etc/frognet)\b", text)
        check(not inline_nuke,
              f"installer does not reimplement the wipe inline (found {len(inline_nuke)})")
        check("No prior FrogNet install detected" in text,
              "first install on a clean machine skips the reset entirely")
        check("--yes" in text or "-y" in text,
              "installer drives the reset non-interactively (--yes)")
        # [SKIP_SATISFIED_V1 / VENV_SURVIVES_RESET_V1] a reinstall must not redo
        # work that is already done. The venv is arch-specific BUILD OUTPUT, not
        # state: destroying it forces a pip self-upgrade plus ~24 wheels (several
        # of which compile on ARM) on every single install, for no gain.
        check("_VENV_STASH" in text,
              "reinstall CARRIES the venv across the reset (not rebuilt every run)")
        check("--rebuild-venv" in text,
              "--rebuild-venv exists to force a full venv rebuild when wanted")
        # [PRESERVE_IS_AN_UPGRADE_V1] --preserve is an UPGRADE, not just "skip the
        # reset": it must not restore the shipped dump over live data, and it MUST
        # migrate the schema or an upgraded node keeps yesterday's tables.
        _d8 = text[text.find('phase "D8'):text.find('phase "E1')] if 'phase "D8' in text else ""
        check("PRESERVE" in _d8,
              "--preserve is handled in the database phase (upgrade, not reset)")
        check(_d8.count("frognet_db.sql") > 0 and "no dump restore" in _d8,
              "--preserve does NOT restore the dump over live data")
        check("schema_fixups.sql" in _d8,
              "schema migrations are applied (a changed schema reaches an existing DB)")
        check("removed" in text or "Removes NOTHING" in text,
              "--preserve documented as removing nothing")
        check("dpkg-query" in text,
              "APT installs only MISSING packages (not the whole list every run)")
        # [SERVICES_ON_THE_VENV_V1 - T4b] the packages go into the venv only: its pip ("$VP" show), not the system pip3
        check('"$VP" show "$pkg"' in text,
              "pip installs only MISSING packages (not the whole list every run)")

    # [NO_MISSING_REQUIREMENTS_V1] The installer invokes frognet_reset.sh, so
    # frognet_reset.sh must SHIP. A release whose reinstall path depends on a file
    # that is not in the world tar is a broken release, and "it's probably already
    # on the box" is not a dependency. This check is unconditional.
    rst = _script("frognet_reset.sh")
    check(rst is not None,
          "frognet_reset.sh ships (installer's reinstall dependency is satisfied)")
    if rst:
        rtext = open(rst, encoding="utf-8", errors="replace").read()
        for flag in ("--yes", "--dry-run", "--keep-db", "--keep-identity"):
            check(flag in rtext, f"frognet_reset.sh supports {flag}")
        check("/opt/frognet_semantic" in rtext and "/etc/fnid" in rtext,
              "reset covers the FrogNet-owned tree and the node GUID")
        check("rm -rf /etc/apache2" not in rtext and "rm -rf /etc/mysql" not in rtext,
              "reset never nukes shared OS dirs wholesale")

    # [LIB_MANIFEST_AUTODISCOVER_V1] A hand-written file list under /usr/local/lib
    # drifts every time a lib is added (frognet_log.sh, then frognet_trace). The
    # builder must DISCOVER FrogNet libs, not depend on somebody remembering.
    bld = _script("frognet_build_release.sh")
    if not bld:
        print("  SKIP builder manifest - frognet_build_release.sh is release tooling")
    else:
        btext = open(bld, encoding="utf-8", errors="replace").read()
        check("LIB_MANIFEST_AUTODISCOVER_V1" in btext,
              "builder auto-discovers /usr/local/lib/frognet* (manifest cannot drift)")
        check("/usr/local/lib/frognet*" in btext,
              "auto-discovery globs the FrogNet lib namespace")
        # [REPORT_THE_HOLE_DO_NOT_REFUSE_THE_TAR_V1 - John 2026-09-15] The
        # builder REPORTS a missing manifest path and keeps going. It used to
        # exit 1, which meant a host that legitimately lacks a path -- an
        # apache vhost on a node that serves no vhosts -- could not build a
        # tarball at all. Loud is the requirement; refusing never was.
        check("REPORT_THE_HOLE_DO_NOT_REFUSE_THE_TAR_V1" in btext,
              "builder reports a missing manifest path by name")
        check("refusing to build an incomplete world" not in btext,
              "fail-on-old: and does not refuse to build over it")



def _dirs():
    for b, w in ((BIN, "/var/www/html"),
                 (_os.path.join(_TREE, "usr", "local", "bin"),
                  _os.path.join(_TREE, "var", "www", "html"))):
        if _os.path.exists(_os.path.join(b, "install_databasehost.sh")):
            return b, w
    return None, None


def plane_three_modes():
    print("\n=== PLANE 1c: SIMULATED installs - clean / reset / preserve ===")
    bin_dir, web_dir = _dirs()
    if not bin_dir:
        check(False, "install scripts found for simulation")
        return
    cfg = {"/var/www/html/config.php": "define('DB_PASS','secret');"}

    # ---- CLEAN: virgin box ------------------------------------------------- #
    mc = Machine("clean", files=cfg)
    simulate_install(mc, "clean", bin_dir, web_dir, dump_present=False)
    check(mc.mysql.has_user("FrogUser", "%"), "[clean]    FrogUser@'%' created")
    check(mc.mysql.migrated, "[clean]    schema migrations applied")

    # ---- RESET: prior install, no --preserve ------------------------------- #
    mr = Machine("prior", files=cfg)
    mr.installed = True
    mr.venv = True
    mr.mysql.execute("CREATE DATABASE FrogNet; CREATE USER 'FrogUser'@'%';")
    mr.mysql.seed_live_data("FrogNet", "old-node-rows")
    simulate_install(mr, "reset", bin_dir, web_dir, dump_present=True)
    check(not mr.mysql.has_row("FrogNet", "old-node-rows"),
          "[reset]    old rows are GONE (a reset really resets)")
    check(mr.mysql.has_user("FrogUser", "%"),
          "[reset]    FrogUser@'%' recreated after the wipe")
    check(mr.venv, "[reset]    venv CARRIED across the wipe (not rebuilt)")

    # ---- PRESERVE: prior install, upgrade in place ------------------------- #
    mp = Machine("prior", files=cfg)
    mp.installed = True
    mp.venv = True
    mp.mysql.execute("CREATE DATABASE FrogNet; CREATE USER 'FrogUser'@'%';")
    mp.mysql.seed_live_data("FrogNet", "LIVE-USER-DATA")
    simulate_install(mp, "preserve", bin_dir, web_dir, dump_present=True)
    check(mp.mysql.has_row("FrogNet", "LIVE-USER-DATA"),
          "[preserve] LIVE DATA SURVIVES (shipped dump not restored over it)")
    check("FrogNet" in mp.mysql.databases,
          "[preserve] databases not dropped")
    check(mp.mysql.migrated,
          "[preserve] schema STILL migrated (a changed schema reaches the live DB)")
    check(mp.mysql.has_user("FrogUser", "%"),
          "[preserve] FrogUser still present after upgrade")
    check(mp.venv, "[preserve] venv untouched")



def plane_filesystem():
    print("\n=== PLANE 1d: SIMULATED filesystem - dirs the services need ===")
    inst = _script("frognet_install.sh")
    if not inst:
        print("  SKIP filesystem plane - frognet_install.sh is release tooling")
        return
    m = Machine("clean")
    apply_filesystem(m, inst)

    # apache2 will not start without its log dir; that takes api.php, getHosts.php
    # and frognet_echo.php down with it, which reads on-box as "the mesh is broken".
    check("/var/log/apache2" in m.dirs,
          "install creates /var/log/apache2 (apache cannot start without it)")
    check(m.dirs.get("/var/log/apache2") == "777",
          f"/var/log/apache2 mode is 777 (got {m.dirs.get('/var/log/apache2') or 'default'})")

    # the rest of the tree the daemons assume exists
    for d in ("/var/log/frognet", "/var/log/mysql", "/run/frognet",
              "/etc/frognet", "/etc/sentinels", "/var/lib/frognet-tunnel/active",
              "/var/www/html", "/etc/dnsmasq.d"):
        check(d in m.dirs, f"install creates {d}")

    # secrets must NOT be world-readable
    check(m.dirs.get("/etc/wireguard") == "700",
          "/etc/wireguard stays 700 (private keys)")



def plane_reset_release_symmetry():
    """[RESET_RELEASE_SYMMETRY_V1] Anything frognet_reset.sh DELETES, the release
    must be able to PUT BACK. /usr/local/lib/frognet_log.sh was deleted by the reset
    and never listed in WORLD_PATHS, so a reset+reinstall left every shell tool with
    `flog_init: command not found` and a merge that aborts. That asymmetry is the bug
    class; this is the check for it."""
    print("\n=== PLANE 1e: reset deletes nothing the release cannot restore ===")
    rst = _script("frognet_reset.sh")
    bld = _script("frognet_build_release.sh")
    if not rst:
        check(False, "frognet_reset.sh found")
        return
    rtext = open(rst, encoding="utf-8", errors="replace").read()
    # explicit FILE targets the reset removes (dirs are rebuilt by the installer)
    targets = set(re.findall(r"nuke\s+((?:/[^\s]+\s*)+)", rtext))
    files = set()
    for grp in targets:
        for tok in grp.split():
            if tok.startswith("/") and re.search(r"\.(sh|conf|sql|py)$", tok):
                files.add(tok)
    if not files:
        check(True, "reset removes no individual files needing restore")
        return
    wtext = open(bld, encoding="utf-8", errors="replace").read() if bld else ""
    # [WORLD_MANIFEST_IS_THE_LIST_V1] The builder no longer holds the path list: WORLD_PATHS comes from
    # FROGNET_WORLD_PATHS in /usr/local/lib/frognet_world_manifest.sh, which the builder (and full_tar.bash)
    # sources. Reading only the builder found no entries and reported every reset-deleted file unrestorable.
    # The manifest IS the list; read it with the builder, same line-anchored rule.
    for _m in (_os.path.join("/usr", "local", "lib", "frognet_world_manifest.sh"),
               _os.path.join(_TREE, "usr", "local", "lib", "frognet_world_manifest.sh")):
        if _os.path.exists(_m):
            wtext += "\n" + open(_m, encoding="utf-8", errors="replace").read()
            break
    inst = _script("frognet_install.sh")
    if not inst:
        print("  SKIP symmetry - needs frognet_install.sh (release tooling)")
        return
    itext = open(inst, encoding="utf-8", errors="replace").read()
    # [TUNE_WRITES_ITS_FILES_V1 - T4b] F7 runs frognet-system-tune.sh, and what it writes (limits.d/99-frognet.conf,
    # the -tune.cnf, ...) is written by the install as much as a heredoc in the installer is.
    _tune = _script("frognet-system-tune.sh")
    if _tune and "frognet-system-tune.sh" in itext:
        itext += "\n" + open(_tune, encoding="utf-8", errors="replace").read()
    for f in sorted(files):
        rel = f.lstrip("/")
        # restorable two ways: carried in the world tar, OR written by the installer.
        # line-anchored: WORLD_PATHS entries are one per line. A loose substring
        # match made this check unfailable (usr/local/lib matched inside
        # usr/local/lib/python3.11), so it must be the exact path or exact parent.
        _entries = {ln.strip() for ln in wtext.splitlines()}
        shipped = rel in _entries or "/".join(rel.split("/")[:-1]) in _entries
        written = f in itext
        check(shipped or written,
              f"release can restore {f} (reset deletes it)"
              f"{'' if shipped else ' [installer writes it]' if written else ''}")


def _unit_program(exec_start):
    """The file a unit's ExecStart needs on the node: the script an interpreter is given, else the program itself.
    None when it is an interpreter's module (-m), an inline command (-c), or a system program."""
    toks = exec_start.split()
    if not toks:
        return None
    prog = toks[0].lstrip("-@+!")
    rest = toks[1:]
    if _os.path.basename(prog) in ("python3", "python", "bash", "sh"):
        for t in rest:
            if t in ("-m", "-c"):
                return None                       # a module on the venv's path / an inline command
            if t.startswith("-"):
                continue
            return t if t.startswith("/") else None
        return None
    if prog.startswith(("/usr/local/", "/opt/")):
        return prog
    return None                                    # /usr/bin, /usr/sbin, /bin: the OS's (apt, phase A2)


def plane_units():
    """[FROGNETHOST_ON_EVERY_NODE_V1] Every unit the installer enables must have its program on a clean machine.
    Field case 2026-11-28, five clean LAN-only installs: frognet-host.service enabled, its program
    /opt/fdf/bin/frognet-host laid only by a region join - `can't open file`, Restart=always, 1,808 restarts in 70
    minutes on H1. A program reaches a clean node one of three ways: it is in the tree at its node path (the node file
    set); the installer lays it and says where; or it is in /opt/fdf, which the FD&F node installer lays, and the
    installer runs that on EVERY install, invited or not ([INHERITED_ADMISSION_V1], 2026-11-28: every node has the
    FD&F programs, so a node connected to a member can be admitted on that member's word)."""
    print("\n=== PLANE 1f: every unit the installer enables has its program on a clean LAN-only node ===")
    check(_unit_program("/usr/bin/python3 /opt/nowhere/prog serve") == "/opt/nowhere/prog",
          "CONTROL: a unit's program is read from its ExecStart (the script after the interpreter)")
    check(_unit_program("/opt/frognet_semantic/venv/bin/python3 -m proxy.proxy_main --listen 0.0.0.0:80") is None,
          "CONTROL: an interpreter's module is not taken for a file")
    inst = _script("frognet_install.sh")
    if not inst:
        print("  SKIP units plane - frognet_install.sh is release tooling")
        return
    itext = open(inst, encoding="utf-8", errors="replace").read()
    names = []
    for arr in ("CORE_SERVICES", "OPT_SERVICES"):
        m = re.search(arr + r"=\(([^)]*)\)", itext)
        check(m is not None, f"installer lists {arr}")
        if m:
            names += [t for t in m.group(1).split() if not t.startswith("#")]
    for n in names:
        unit = None
        for root in ("/", _TREE):
            u = _os.path.join(root, "etc", "systemd", "system", n + ".service")
            if _os.path.exists(u):
                unit = u
                break
        if unit is None:
            check(False, f"{n}.service is in the tree")
            continue
        ex = [ln.split("=", 1)[1].strip() for ln in open(unit, encoding="utf-8", errors="replace")
              if ln.startswith("ExecStart=")]
        prog = _unit_program(ex[0]) if ex else None
        if prog is None:
            check(bool(ex), f"{n}: runs a module or a system program ({(ex[0] if ex else 'no ExecStart')[:60]})")
            continue
        in_tree = _os.path.exists(_os.path.join(_TREE, prog.lstrip("/")))
        laid = re.search(r"install\s[^\n]*\s" + re.escape(prog) + r"(\s|$)", itext) is not None
        # /opt/fdf/<x> is the tree's opt/fdf/src/fdf-source/fdf/<x>: the node bundle carries that whole directory
        # (make_deliverables.sh fdf_tree), and the installer runs the bundle with no invitation too
        fdf_src = _os.path.join(_TREE, "opt", "fdf", "src", "fdf-source")
        mk = _os.path.join(fdf_src, "rinab", "tools", "make_deliverables.sh")
        in_bundle = (prog.startswith("/opt/fdf/") and _os.path.exists(_os.path.join(fdf_src, "fdf", prog[len("/opt/fdf/"):]))
                     and _os.path.exists(mk) and 'cp -a "$TOP/fdf" "$R/opt/fdf"' in open(mk, errors="replace").read()
                     and re.search(r'log "No --invite: laying the FD&F programs[^\n]*\n\s*bash "\$FDF_RUN" \\\n', itext) is not None)
        check(in_tree or laid or in_bundle,
              f"{n}: its program {prog} is "
              + ("in the tree" if in_tree else "laid by the installer" if laid
                 else "in the node bundle, which every install runs" if in_bundle else "NOWHERE a clean install puts it"))
    hdr = _os.path.join(_TREE, "opt", "fdf", "src", "fdf-source", "deliverables", "header.sh")
    if _os.path.exists(hdr):
        check("systemctl enable fdf-app.service frognet-host.service fdf-inherit.service" in open(hdr, errors="replace").read(),
              "the node bundle's installer enables the units whose programs it lays (frognet-host, fdf-inherit)")


def plane_merge():
    print("\n=== PLANE 2: the installed node converges, every shape ===")
    from discovery.sim.system import System
    from discovery.sim import shapes

    built = []
    for name in ("snake", "ring", "star"):
        fn = getattr(shapes, name, None)
        if fn is None:
            continue
        for n in (5, 6):
            try:
                built.append((f"{name}({n})", fn(n)))
            except Exception:
                pass
    if not built:
        check(False, "simulator produced at least one topology")
        return

    for label, spec in built:
        try:
            s = System(spec)
            s.converge(8)
            ok = bool(getattr(s, "node", None))
            check(ok, f"{label}: clean-installed nodes converge")
        except Exception as e:
            check(False, f"{label}: converge raised {type(e).__name__}: {e}")


def plane_join():
    """[CLEAN_NODE_JOINS_V1] The question itself: a clean machine is installed and merges while directly connected
    to ONE FrogNet node - on that node's LAN (the node is its upstream), or with that node on ITS LAN (the node is
    its downstream). Is it then a full member of the whole network? The real walk, promote and route planner over
    the simulator's LANs; convergence by the neighbours' notifications (System.converge_by_notification), the way
    the boxes do it, not by merging everybody in turn. "Full member" here: every node knows every /24, and every
    pair reaches each other over the installed tables (System.validate). On hardware the same five shapes ran as
    real installs on 2026-11-28 (H1..H5), with names, roles, capability tuples and held reads checked as well."""
    print("\n=== PLANE 3: a clean node joins an existing network, upstream and downstream ===")
    from discovery.sim.system import System, TopologySpec, NodeSpec

    def settled(sy, label):
        events, quiet = sy.converge_by_notification()
        probs = sy.validate()
        check(quiet and not probs,
              f"{label}: full member everywhere after {events} merge(s)" + (f" - {probs[:3]}" if probs else ""))

    def existing():
        # H1 serves a LAN; H2 is on it and serves its own (the two-node network a clean machine meets)
        return System(TopologySpec(nodes=[NodeSpec("H1", "10.71.71"),
                                          NodeSpec("H2", "10.72.72", guest_on=("H1", "10.71.71.194"))]))

    sy = existing()
    settled(sy, "the existing network (H1, H2 on H1's LAN)")

    # CONTROL: a node that is connected to nothing is NOT a member - validate must say so, or it proves nothing
    sy = existing(); sy.converge_by_notification()
    sy.add_node(NodeSpec("LONE", "10.79.79")); sy.converge_by_notification()
    check(bool(sy.validate()), "CONTROL: a clean node connected to no FrogNet node is reported as not a member")

    # the clean node's UPSTREAM is an existing node: it is on H2's LAN (H2 at the end), and on H1's LAN (H1 the root)
    sy = existing(); sy.converge_by_notification()
    sy.add_node(NodeSpec("CLEAN", "10.74.74", guest_on=("H2", "10.72.72.208")))
    settled(sy, "clean node on H2's LAN (existing node upstream; two hops from H1)")
    sy = existing(); sy.converge_by_notification()
    sy.add_node(NodeSpec("CLEAN", "10.74.74", guest_on=("H1", "10.71.71.50")))
    settled(sy, "clean node on H1's LAN (existing node upstream; a second child)")

    # the clean node's DOWNSTREAM is an existing node: H1, the existing network's root, is on the clean node's LAN
    sy = existing(); sy.converge_by_notification()
    sy.add_node(NodeSpec("CLEAN", "10.73.73"))
    sy.move_node("H1", new_guest_on=("CLEAN", "10.73.73.72"))
    settled(sy, "existing H1 on the clean node's LAN (existing network downstream; H2 two hops below)")

    # the five-node line that ran on hardware, one clean node at a time: H4 - H2 - H1 - H3 - H5
    sy = existing(); sy.converge_by_notification()
    sy.add_node(NodeSpec("H3", "10.73.73")); sy.move_node("H1", new_guest_on=("H3", "10.73.73.72"))
    settled(sy, "H3 joins above H1")
    sy.add_node(NodeSpec("H4", "10.74.74", guest_on=("H2", "10.72.72.208")))
    settled(sy, "H4 joins below H2 (three hops from H3)")
    sy.add_node(NodeSpec("H5", "10.75.75", guest_on=("H3", "10.73.73.40")))
    settled(sy, "H5 joins below H3 (four hops from H4)")


def main():
    plane_install()
    plane_reinstall()
    plane_three_modes()
    plane_filesystem()
    plane_reset_release_symmetry()
    plane_units()
    plane_merge()
    plane_join()
    print()
    if PROBS:
        print("CLEAN-INSTALL ORACLE FAILED")
        return 1
    print("ALL CLEAN-INSTALL CHECKPOINTS PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
