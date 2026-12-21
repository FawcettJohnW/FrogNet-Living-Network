# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""Where a lock is held across something that can wait: every `with <lock>:` whose body calls a socket, a subprocess, the
database, a sleep, a wait or a join. Static, by the syntax tree; each finding is then read by hand."""
import ast, os, sys
ROOT = sys.argv[1]; DIRS = sys.argv[2:]
WAITS = {"sendall", "send", "recv", "recv_into", "connect", "accept", "urlopen", "getaddrinfo", "gethostbyname", "create_connection",
         "run", "check_output", "check_call", "Popen", "communicate", "sleep", "wait", "join", "result", "execute", "executemany",
         "commit", "fetchall", "fetchone", "request", "getresponse", "read", "readline", "write", "flush", "select", "get", "put"}
SURE = {"sendall", "recv", "recv_into", "connect", "accept", "urlopen", "getaddrinfo", "gethostbyname", "create_connection", "check_output",
        "check_call", "Popen", "communicate", "sleep", "join", "execute", "executemany", "commit", "fetchall", "fetchone", "getresponse"}
def name_of(e):
    if isinstance(e, ast.Attribute): return name_of(e.value) + "." + e.attr
    if isinstance(e, ast.Name): return e.id
    if isinstance(e, ast.Call): return name_of(e.func) + "()"
    return "?"
out = []
for d in DIRS:
    for top, _dirs, files in os.walk(os.path.join(ROOT, d)):
        if "/tests" in top or "/sim" in top or "__pycache__" in top: continue
        for f in files:
            if not f.endswith(".py") or f.startswith("test_"): continue
            p = os.path.join(top, f)
            try: tree = ast.parse(open(p, encoding="utf-8", errors="replace").read())
            except SyntaxError: continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.With): continue
                held = [name_of(i.context_expr) for i in node.items]
                if not any(("lock" in h.lower() or h.lower().endswith("_cv") or "mutex" in h.lower() or h.lower().endswith(".cv")) for h in held): continue
                calls = []
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) and sub.func.attr in WAITS:
                        full = name_of(sub.func)
                        if sub.func.attr in ("get", "put", "read", "write", "wait", "result", "run", "send", "request", "flush", "select") and not any(
                                k in full.lower() for k in ("sock", "queue", "_q.", "todo", "subprocess", "conn", "http", "future", "event", "ev.", "proc", "cur", "db", "sess", "pipe", "wfile", "rfile", "resp")):
                            continue
                        if sub.func.attr == "wait" and any(h.split("(")[0] in full for h in held): continue      # cv.wait releases its own lock
                        calls.append((sub.lineno, full, sub.func.attr in SURE))
                if calls:
                    out.append((os.path.relpath(p, ROOT), node.lineno, node.end_lineno - node.lineno + 1, held, calls))
out.sort(key=lambda r: (-sum(1 for c in r[4] if c[2]), r[0], r[1]))
sure = [r for r in out if any(c[2] for c in r[4])]
print("with-lock blocks that call something that can wait: %d (%d with a call that certainly can)" % (len(out), len(sure)))
for rel, line, n, held, calls in out:
    print("%s:%d  (%d lines) holds %s" % (rel, line, n, ", ".join(held)))
    for ln, full, s in calls[:6]:
        print("      %s line %d: %s" % ("WAITS" if s else "maybe", ln, full))
