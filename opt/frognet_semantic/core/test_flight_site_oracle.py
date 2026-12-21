#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""core/test_flight_site_oracle.py -- [EVERY_PYTHON_PROGRAM_IS_RECORDED_V1] a FrogNet Python program is on the flight
record without a line of its own, and nothing else on the machine is touched.

    python3 -m core.test_flight_site_oracle

Real interpreters are started the way a node starts them, with frognet_flight.pth in a site directory of their own.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ok = True


def check(what, good, more=""):
    global ok
    ok = ok and bool(good)
    print("  %s  %s%s" % ("PASS" if good else "FAIL", what, "" if good else "   <-- " + str(more)[-900:]))


def main():
    top = tempfile.mkdtemp(prefix="flightsite.")
    root, other, rec = os.path.join(top, "opt", "frognet_semantic"), os.path.join(top, "elsewhere"), os.path.join(top, "rec")
    site = os.path.join(top, "user", "lib", "python%d.%d" % sys.version_info[:2], "site-packages")
    for d in (root + "/core", root + "/proxy", other, site):
        os.makedirs(d)
    shutil.copy(os.path.join(HERE, "frognet_flight.pth"), site)
    env = dict(os.environ, PYTHONUSERBASE=os.path.join(top, "user"), FROGNET_FLIGHT_SITE=os.path.join(HERE, "flight_site.py"), FROGNET_FLIGHT_ROOTS=root,
               FROGNET_FLIGHT_DIR=rec, FROGNET_FLIGHT_SWITCH=os.path.join(top, "switch"), FROGNET_NODE_NAME="vm")
    env.pop("PYTHONPATH", None)
    env.pop("FROGNET_FLIGHT", None)
    prog = ("import sys, os, subprocess\n"
            "sys.path.insert(0, %r)\n"
            "import flight\n"
            "from core import flight as f2\n"
            "print('SAME', flight is f2, 'STARTED', flight._started)\n"
            "subprocess.run(['/bin/sh', '-c', 'exit 3'])\n"
            "subprocess.run(['/bin/echo', '--admin', 'someone:PASSWORD-IN-THE-CLEAR', 'plain-word'], stdout=subprocess.DEVNULL)\n"
            "pid = os.fork()\n"
            "if pid == 0:\n"
            "    flight.ev('in.the.child', n=1)\n"
            "    os._exit(0)\n"
            "os.waitpid(pid, 0)\n" % os.path.dirname(HERE))
    for path in (root + "/proxy/the_program.py", other + "/not_ours.py"):
        with open(path, "w") as f:
            f.write(prog if "the_program" in path else "import sys\nprint('FLIGHT' if any('flight' in m for m in sys.modules) else 'UNTOUCHED')\n")
    with open(root + "/proxy/__init__.py", "w") as f:
        f.write("")
    with open(root + "/proxy/as_module.py", "w") as f:
        f.write("print('ran as a module')\n")

    def files():
        return sorted(os.path.basename(p) for p in glob.glob(rec + "/*"))

    def text(pat):
        return "".join(open(p).read() for p in glob.glob(os.path.join(rec, pat)))

    r = subprocess.run([sys.executable, root + "/proxy/the_program.py", "--admin", "someone:PASSWORD-ON-THE-COMMAND-LINE"], env=env, capture_output=True, text=True)
    t = text("vm.the_program.*.log")
    check("a program under the roots is recorded under its own name with no line of its own", "process.start" in t and r.returncode == 0, r.stdout + r.stderr + str(files()))
    check("the program's own import of flight, by either name, is the copy that is recording", "SAME True STARTED True" in r.stdout, r.stdout + r.stderr)
    check("a command started as a command says nothing on stderr", "[FLIGHT]" not in r.stderr, r.stderr)
    check("the line carries the clock's offset from UTC", any(len(ln) > 32 and ln[26] in "+-" and ln[27:31].isdigit() for ln in t.splitlines()[:1]), t[:120])
    check("a child process: its command line, its pid, and that it ended with status 3", "child.start" in t and "cmd: /bin/sh -c exit 3" in t and "child.end" in t and "status=3" in t, t)
    check("a secret on a command line is never written: the program's own and a child's", "PASSWORD" not in text("*") and "plain-word" in t and "--admin <str" in t, t)
    forked = [p for p in glob.glob(rec + "/vm.the_program.*.log") if "FORKED from pid" in open(p).read()]
    check("a forked child has a record of its own, naming its parent's", len(forked) == 1 and "in.the.child" in open(forked[0]).read() and len(glob.glob(rec + "/vm.the_program.*.log")) == 2, files())

    r = subprocess.run([sys.executable, "-m", "proxy.as_module"], env=env, cwd=root, capture_output=True, text=True)
    check("a program started with -m from under the roots is recorded under the module's name", "process.start" in text("vm.as_module.*.log") and "ran as a module" in r.stdout, r.stdout + r.stderr + str(files()))

    before = files()
    r = subprocess.run([sys.executable, other + "/not_ours.py"], env=env, cwd=other, capture_output=True, text=True)
    check("a Python program that is not FrogNet's is untouched: nothing imported, nothing written", "UNTOUCHED" in r.stdout and files() == before and r.stderr == "", r.stdout + r.stderr)
    r = subprocess.run([sys.executable, "-c", "print('hello')"], env=env, cwd=other, capture_output=True, text=True)
    check("python -c outside the roots is untouched", r.stdout == "hello\n" and files() == before and r.stderr == "", r.stdout + r.stderr)

    with open(os.path.join(top, "switch"), "w") as f:
        f.write("off\n")
    before = text("*")
    r = subprocess.run([sys.executable, root + "/proxy/as_module.py"], env=env, capture_output=True, text=True)
    new = text("vm.as_module.*.log")
    check("with the switch off a program writes its start (so the record says it was off) and nothing else", r.returncode == 0 and new.count("level=off") >= 1 and "process.is" not in new.split("level=off")[-1], new[-400:])

    env2 = dict(env, FROGNET_FLIGHT_SITE=os.path.join(top, "there-is-no-such-file.py"))
    r = subprocess.run([sys.executable, root + "/proxy/as_module.py"], env=env2, capture_output=True, text=True)
    check("the recorder's own file missing: the program runs as it always did", r.returncode == 0 and "ran as a module" in r.stdout and r.stderr == "", r.stdout + r.stderr)

    shutil.rmtree(top, ignore_errors=True)
    print("ALL FLIGHT SITE ORACLE CHECKPOINTS PASS" if ok else "FLIGHT SITE ORACLE: FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
