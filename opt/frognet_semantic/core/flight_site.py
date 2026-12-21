################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""core/flight_site.py -- [EVERY_PYTHON_PROGRAM_IS_RECORDED_V1] every FrogNet Python process is on the flight record
(core/flight.py) from its first line, with no list of programs kept by hand.

The interpreter runs this once at startup, before the program, from one line in frognet_flight.pth in each
interpreter's site directory (/usr/bin/python3 and /opt/frognet_semantic/venv). It decides from the command line
alone whether the process is FrogNet's, and if it is, starts the record. There are 237 programs in the tree and a
new one is recorded the day it is written: nobody has to remember to add a line to it.

A process is FrogNet's when any of these is under the roots (FROGNET_FLIGHT_ROOTS, /opt/frognet_semantic:/opt/fdf):
    the program file it was started on (links followed);
    for -m and -c, the directory it was started in, or a directory on PYTHONPATH;
or when the program file is in /usr/local/bin and says "frognet" or "/opt/fdf" in its first 4096 bytes (the node
scripts the installer puts there). Every other Python process on the machine is left exactly as it was: this file
returns before importing anything.

It can never end or change the program: whatever fails here is said once on stderr and the program runs unrecorded.
"""
import os
import sys

ROOTS = tuple(os.path.realpath(x) for x in (os.environ.get("FROGNET_FLIGHT_ROOTS") or "/opt/frognet_semantic:/opt/fdf").split(":") if x)


def _under(path: str) -> bool:
    if not path:
        return False
    p = os.path.realpath(path)
    return any(p == r or p.startswith(r + "/") for r in ROOTS)


def whose() -> str:
    """The name this process is recorded under, or "" when it is not FrogNet's."""
    argv = list(getattr(sys, "orig_argv", None) or sys.argv)
    i, n = 1, len(argv)
    while i < n:
        a = argv[i]
        if a == "-m" and i + 1 < n:
            mod = argv[i + 1]
            if _under(os.getcwd()) or any(_under(d) for d in (os.environ.get("PYTHONPATH") or "").split(":") if d):
                return mod.replace(".__main__", "").split(".")[-1] if not mod.endswith("_main") else mod.split(".")[-1]
            return ""
        if a == "-c":
            if _under(os.getcwd()) or any(_under(d) for d in (os.environ.get("PYTHONPATH") or "").split(":") if d):
                return "python-c"
            return ""
        if a in ("-W", "-X", "--check-hash-based-pycs"):
            i += 2
            continue
        if a.startswith("-") and a != "-":
            i += 1
            continue
        name = os.path.basename(a)
        if name.endswith(".py"):
            name = name[:-3]
        if _under(a):
            if name == "__main__":
                name = os.path.basename(os.path.dirname(os.path.realpath(a)))
            return name
        if os.path.dirname(os.path.realpath(a)) == "/usr/local/bin":
            try:
                with open(a, "rb") as f:
                    head = f.read(4096)
            except OSError:
                return ""
            return name if (b"frognet" in head or b"/opt/fdf" in head) else ""
        return ""
    return ""


def _code(path):
    """flight.py compiled. Compiling it takes 15 ms, at the start of every FrogNet Python program; so the compiled
    code is kept beside it (__pycache__/flight.<python>.frognet), stamped with the source's size and time, and read
    back while they still match. A cache that cannot be read or written is simply not used."""
    import marshal
    st = os.stat(path)
    stamp = ("%d.%d.%s" % (st.st_size, st.st_mtime_ns, sys.version)).encode()
    cache = os.path.join(os.path.dirname(path), "__pycache__", "flight.%s-%d%d.frognet" % (sys.implementation.cache_tag, sys.version_info[0], sys.version_info[1]))
    try:
        with open(cache, "rb") as f:
            head = f.readline().rstrip(b"\n")
            if head == stamp:
                return marshal.loads(f.read())
    except (OSError, ValueError, EOFError, TypeError):
        pass
    with open(path) as f:
        code = compile(f.read(), path, "exec")
    try:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        tmp = "%s.%d" % (cache, os.getpid())
        with open(tmp, "wb") as f:
            f.write(stamp + b"\n" + marshal.dumps(code))
        os.replace(tmp, cache)
    except OSError:
        pass
    return code


def begin() -> None:
    try:
        what = whose()
        if not what:
            return
        here = os.path.dirname(os.path.abspath(__file__))
        flight = sys.modules.get("flight") or sys.modules.get("core.flight")
        if flight is None:
            path = os.path.join(here, "flight.py")           # (compiled and run here, not through importlib.util: loading
            flight = type(sys)("flight")                     #  that costs every process a megabyte)
            flight.__file__ = path
            sys.modules["flight"] = flight                 # one copy, whichever name the program imports it by
            sys.modules["core.flight"] = flight
            exec(_code(path), flight.__dict__)
        flight.start(what)
    except Exception as e:                                 # never the program's problem
        try:
            sys.stderr.write("[FLIGHT] NOT RECORDED: %s: %r\n" % (type(e).__name__, e))
        except Exception:
            pass


begin()
