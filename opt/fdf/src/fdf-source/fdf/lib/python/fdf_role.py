#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#                                                              #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#                                                              #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""fdf_role.py -- [A_ROLE_SAYS_WHAT_IT_IS_V1] what a Role says of itself, once, and what the base does with it.

John, 30 November 2026: "each Role needs to install as an independent service, put its API into /var/www/html, place
its override or modules required for the handlers, etc. It can install packages and run pip or other configuration
stuff if it needs to, but when it gets done the role is ready to be customized." And: "Think of this as the master
config for the service. Even the name and port, etc."

The design is opt/fdf/docs/ROLE-INSTALL-CONFIGURE-AND-CONTROL-DESIGN-20261130.md.

A Role's own file is FDF_ROLES/<role>/role.json (/opt/fdf/roles/<role>/role.json on a node; the Role's tarball puts
it there). Everything fdf-app is told about the Role is in it, so the Role's author writes no install command:

    role        its name in every tuple and service: letters, digits, _ and -
    name        its name as people read it (absent: role)
    home        where the Role's own files are on a node; every path below is under it
    build       a file under home whose first line is the Role's build (absent: VERSION)
    rams        {RAM: {"host": PROGRAM}}: its memories, and the Role's own RAM host for each (a program in FDF_BIN;
                absent: the platform's, fdf-ram). Absent: one RAM, general.
    api         [file]: placed in FDF_WWW (/var/www/html), beside api.php
    handlers    [file]: placed in FDF_HANDLERS (/opt/frognet_semantic/core/handlers): the modules its handler needs
    handler     the name of the Role's handler: one of "handlers", without .py, whose HANDLER is an object of a class
                derived from core.unrest_handler.UnRESTHandler (ribbit/examples/skeleton-role/skeleton_handler.py is one to copy). The
                node's proxy and daemon call it for every connection to one of the Role's ports: where it goes, and
                what is called on the far machine. Absent: the base class handles the Role.
    ports       {NAME: PORT}: ports the Role's programs are found on. NAME a RAM: that RAM's port (absent: one is picked
                at the first install). Any other NAME: another program of the Role's, run beside its first RAM on that
                RAM's machine (the Communicator's media server); it shares the transport when the Role does.
    transport   "shared": the Role's RAMs share the node's one connection to their service host with the node's other
                traffic: a program's socket to one of the Role's ports is taken by the node, the Role's handler looks
                up the RAM's service host (<role>Host.frognet) and it crosses under the Role's key. Absent: the Role's
                RAM is reached on its own port, wherever it runs.
    bin         [file]: placed in FDF_BIN, executable: its RAM host, where the tarball did not put it there
    install     a program under home, run once on each node for each build of the Role: packages, pip, whatever the
                Role needs. Its exit status is the install's: not zero, and nothing of the Role is installed here.
    configuration   the defaults of the Role's one configuration (partition, login, roles, categories, select)
    settings    the Role's own settings and their defaults: signed with the rest of the configuration, read only by
                the Role, changed by its Admin
    families    [{"service", "variable", "sets", "when_no_reader"}]: [WHEN_NO_READER_V1] the tuple families the Role sets,
                what each is, and what a write into it does when no read is on the family at that moment: "none" (no
                action: a write like any other; the default), "hold" (written and counted as waiting for the first
                reader back), "drop" (not written, its writer told nothing) or "error" (not written, the write fails). variable "*": every family of the service. Its Admin chooses among the
                four for each family (settings "families": {"SERVICE.VARIABLE": "none|hold|drop|error"}); the Role's RAM
                host is given them by the service that starts it and says them in its stats cell.
    questions   [{"key", "ask", "default"}]: what this Role cannot start without. Asked at its first install, after
                the admin's name and password, which are all the base asks. The answers go into settings.
    installer   {"gui": true|false, "splash": {"picture", "name", "line", "background"}}
    tests       {NAME: [program, argument...]}: the Role's named tests
    pack        what `fdf-app pack` puts in the Role's tarball (see Pack)

Nothing here holds a key, a secret or a password.
"""
import json
import os
import shutil
import subprocess

ROLES = os.environ.get("FDF_ROLES", "/opt/fdf/roles")
WWW = os.environ.get("FDF_WWW", "/var/www/html")
HANDLERS = os.environ.get("FDF_HANDLERS", "/opt/frognet_semantic/core/handlers")
BUILD_TAG = "fdf-role-2026-11-30-r1"   # [A_ROLE_SAYS_WHAT_IT_IS_V1]


class RoleError(Exception):
    pass


def _name_ok(x):
    return isinstance(x, str) and bool(x) and all(ch.isalnum() or ch in "_-" for ch in x)


class Role:
    """A Role as its own role.json says it. fdf-app asks this object; it does not read the file's keys itself."""

    def __init__(self, d, path):
        if not isinstance(d, dict) or not _name_ok(d.get("role")):
            raise RoleError("%s: \"role\" is its name: letters, digits, _ and -" % path)
        self.d, self.path = d, path
        self.role = d["role"]
        self.home = d.get("home") or os.path.dirname(os.path.abspath(path))
        rams = d.get("rams") or {"general": {}}
        if not isinstance(rams, dict) or not all(_name_ok(r) and isinstance(v, dict) for r, v in rams.items()):
            raise RoleError("%s: \"rams\" is {RAM: {\"host\": PROGRAM}}" % path)
        if "general" not in rams:
            raise RoleError("%s: the RAMs must include general" % path)
        self._rams = rams
        for k in ("api", "handlers", "bin"):
            if not isinstance(d.get(k) or [], list):
                raise RoleError("%s: \"%s\" is a list of files under the Role's home" % (path, k))

    # ---- found
    @classmethod
    def found(cls, role):
        """the Role named ROLE on this machine, or None: it says nothing of itself, and fdf-app treats it as it did"""
        p = os.path.join(ROLES, role, "role.json")
        try:
            with open(p) as f:
                d = json.load(f)
        except FileNotFoundError:
            return None
        except ValueError as e:
            raise RoleError("%s is not JSON (%s)" % (p, e))
        r = cls(d, p)
        if r.role != role:
            raise RoleError("%s says it is the Role %s" % (p, r.role))
        return r

    @classmethod
    def at(cls, path):
        with open(path) as f:
            return cls(json.load(f), path)

    # ---- what it is
    @property
    def name(self):
        return self.d.get("name") or self.role

    @property
    def rams(self):
        return ["general"] + sorted(r for r in self._rams if r != "general")

    @property
    def hosts(self):
        return {r: v["host"] for r, v in self._rams.items() if v.get("host")}

    @property
    def build(self):
        try:
            with open(os.path.join(self.home, self.d.get("build") or "VERSION")) as f:
                return f.readline().strip()
        except OSError:
            return ""

    @property
    def version(self):
        """the build as people read it: its version word ("0.14" of "worldshepherd-ribbit 0.14 [...]"), or all of it"""
        w = self.build.split()
        return w[1] if len(w) > 1 else self.build

    @property
    def settings(self):
        return dict(self.d.get("settings") or {})

    @property
    def families(self):
        """[WHEN_NO_READER_V1] the tuple families the Role sets: [{"service", "variable", "sets", "when_no_reader"}]"""
        out = []
        for f in self.d.get("families") or []:
            if isinstance(f, dict) and f.get("service") and f.get("variable"):
                w = f.get("when_no_reader", "none")
                if w not in ("none", "hold", "drop", "error"):
                    raise RoleError("%s: the family (%s, %s) says when_no_reader %r, which is not none, hold, drop or error" % (self.role, f["service"], f["variable"], w))
                out.append({"service": str(f["service"]), "variable": str(f["variable"]), "sets": " ".join(str(f.get("sets") or "").split()), "when_no_reader": w})
        return out

    @property
    def questions(self):
        return [q for q in self.d.get("questions") or [] if isinstance(q, dict) and q.get("key") and q.get("ask")]

    @property
    def installer(self):
        i = dict(self.d.get("installer") or {})
        s = dict(i.get("splash") or {})
        s.setdefault("name", self.name)
        return {"gui": bool(i.get("gui")), "splash": s}

    @property
    def tests(self):
        return {k: v for k, v in (self.d.get("tests") or {}).items() if isinstance(v, list) and v}

    def first_configuration(self, answers=None):
        """the Role's one configuration as its first install writes it: the Role's defaults, its RAMs and their RAM
        hosts, its own settings with the answers to its own questions. No admin: the install adds it."""
        c = dict(self.d.get("configuration") or {})
        s = self.settings
        s.update(answers or {})
        out = {"app": self.role, "rams": self.rams, "partition": c.get("partition", "relocate"), "login": bool(c.get("login")),
               "roles": c.get("roles") or {}, "categories": c.get("categories") or [], "users": {}, "select": c.get("select") or {}}
        if self.hosts:
            out["hosts"] = self.hosts
        if s:
            out["role"] = s
        return out

    # ---- on this machine
    def _stamp(self, var):
        return os.path.join(var, "role-%s.installed" % self.role)

    def is_on_this_machine(self, var):
        """this build of the Role has been put on this machine (its files placed, its install step run)"""
        try:
            with open(self._stamp(var)) as f:
                return f.read().strip() == self.build and bool(self.build)
        except OSError:
            return False

    def _place(self, files, where, mode, say):
        for rel in files or []:
            src = os.path.join(self.home, rel)
            if not os.path.isfile(src):
                raise RoleError("%s names %s, which is not in the Role's home (%s)" % (self.path, rel, self.home))
            os.makedirs(where, exist_ok=True)
            dst = os.path.join(where, os.path.basename(rel))
            tmp = dst + ".tmp-%d" % os.getpid()
            shutil.copyfile(src, tmp)
            os.chmod(tmp, mode)
            os.replace(tmp, dst)
            say("%s placed at %s" % (rel, dst))

    def put_on_this_machine(self, var, bindir, say):
        """[INSTALL_CUSTOMIZE_RUN_V1] the Role's API into FDF_WWW, its handler modules into FDF_HANDLERS, its programs
        into FDF_BIN, then its own install step. Returns 0, or the install step's status: then the Role is not
        installed here, and what was placed stays placed (it serves nothing with no service)."""
        if self.is_on_this_machine(var):
            say("%s %s is on this machine already" % (self.name, self.version))
            return 0
        self._place(self.d.get("api"), WWW, 0o644, say)
        self._place(self.d.get("handlers"), HANDLERS, 0o644, say)
        self._place(self.d.get("bin"), bindir, 0o755, say)
        step = self.d.get("install")
        if step:
            prog = os.path.join(self.home, step)
            if not os.access(prog, os.X_OK):
                raise RoleError("%s names its install step %s, which is not a program in the Role's home" % (self.path, step))
            say("%s's own install step (%s):" % (self.name, step))
            rc = subprocess.run([prog], cwd=self.home, env=dict(os.environ, ROLE=self.role, ROLE_HOME=self.home, FDF_BIN=bindir)).returncode
            if rc:
                say("%s's install step ended with status %d: the Role is not installed on this machine" % (self.name, rc))
                return rc
        os.makedirs(var, exist_ok=True)
        with open(self._stamp(var) + ".tmp", "w") as f:
            f.write(self.build + "\n")
        os.replace(self._stamp(var) + ".tmp", self._stamp(var))
        return 0


class Pack:
    """[ONE_TARBALL_FOR_EACH_MACHINE_TYPE_V1] `fdf-app pack DIR ARCH`: the Role's tarball for one machine type, as
    paths from / (cd / && tar xvzf - < /tmp/<file>). role.json's "pack":

        home        where the Role's files go on a node (it becomes "home" in the role.json the tarball carries)
        name        the tarball's name before -<build>-<arch>.tgz (absent: <role>-node)
        files       [[from, to]]: from under DIR, to under home. A {arch} in from is the machine type.
        root        [[from, to, mode]]: from under DIR, to as a path from / (a RAM host into opt/fdf/bin)
        base        [[from, to, mode]]: from under the tree's opt/fdf/src/fdf-source, to as a path from /: the
                    fdf-app this Role was built with, and what it imports
        more        a program under DIR run with the staging directory and ARCH: what only this Role can gather
    """

    def __init__(self, role, tree_dir, fdf_source):
        self.role, self.dir, self.src = role, os.path.abspath(tree_dir), fdf_source
        self.p = role.d.get("pack") or {}
        if not self.p.get("home"):
            raise RoleError("%s: \"pack\" needs \"home\", where the Role's files go on a node" % role.path)

    def _copy(self, src, dst, mode):
        if not os.path.isfile(src):
            raise RoleError("pack: %s is not there" % src)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        os.chmod(dst, mode)

    def make(self, arch, out_dir, stage, build_word):
        home = self.p["home"].strip("/")
        for item in self.p.get("files") or []:
            a, b = item[0], item[1]
            self._copy(os.path.join(self.dir, a.replace("{arch}", arch)), os.path.join(stage, home, b), int(item[2], 8) if len(item) > 2 else 0o644)
        for a, b, m in self.p.get("root") or []:
            self._copy(os.path.join(self.dir, a.replace("{arch}", arch)), os.path.join(stage, b.strip("/")), int(m, 8))
        for a, b, m in self.p.get("base") or []:
            self._copy(os.path.join(self.src, a), os.path.join(stage, b.strip("/")), int(m, 8))
        d = dict(self.role.d, home="/" + home)
        d.pop("pack", None)
        rj = os.path.join(stage, ROLES_ON_A_NODE, self.role.role, "role.json")
        os.makedirs(os.path.dirname(rj), exist_ok=True)
        with open(rj, "w") as f:
            json.dump(d, f, indent=1, sort_keys=True)
            f.write("\n")
        more = self.p.get("more")
        if more:
            rc = subprocess.run([os.path.join(self.dir, more), stage, arch], cwd=self.dir).returncode
            if rc:
                raise RoleError("pack: %s ended with status %d" % (more, rc))
        os.makedirs(out_dir, exist_ok=True)
        out = os.path.join(out_dir, "%s-%s-%s.tgz" % (self.p.get("name") or self.role.role + "-node", build_word, arch))
        rc = subprocess.run(["tar", "-C", stage, "--owner=0", "--group=0", "-czf", out, "opt"]).returncode
        if rc:
            raise RoleError("pack: tar ended with status %d" % rc)
        return out


ROLES_ON_A_NODE = "opt/fdf/roles"
