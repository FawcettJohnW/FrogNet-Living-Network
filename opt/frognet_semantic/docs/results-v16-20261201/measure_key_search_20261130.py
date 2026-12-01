# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""Measure the search for the Role of a sealed frame that no key in use opens: one Role after another (v16 of 29 Nov)
against every Role at once on its own thread (v16 of 30 Nov, first build), and against one thread that tries
every Role's current key, then every Role's next step. Run: python3 measure_key_search_20261130.py <core dir's parent>"""
import os, socket, statistics, sys, time
sys.path.insert(0, sys.argv[1])
from core import channel_frame as F, channel_protection as CP

def link(roles, secrets, steps):
    a, b = socket.socketpair()
    return F.Link(a, ("127.0.0.1", 1), False, lambda r: {}, secret=lambda r: secrets[r], say=lambda t: None,
                  step=lambda r: steps[r], learned=None, roles=lambda: list(roles))

def one_after_another(L, roles, nonce, sealed):
    for r in roles:
        f = L._search(r, nonce, sealed)
        if f is not None:
            return r, f
    return None

def step_by_step(L, roles, nonce, sealed):
    """One thread. Every Role's current key first, then every Role's next step, and so on to 100 steps."""
    at = {r: (L._secret(r), int(L._step(r) or 0)) for r in roles}
    for ahead in range(L.MAX_STEPS_AHEAD + 1):
        for r in roles:
            secret, base = at[r]
            if ahead:
                secret = F.next_secret(secret, r.lower(), base + ahead); at[r] = (secret, base)
            key = F.key_for(secret, r.lower())
            for protection in CP.PROTECTIONS:
                inner = L._try(key, protection, nonce, sealed)
                if inner is not None:
                    return r, (inner, key, protection, base + ahead, secret, ahead)
    return None

def run(n_roles, where, ahead, size, reps=30):
    roles = ["role%02d" % i for i in range(n_roles)]
    secrets = {r: os.urandom(48) for r in roles}; steps = {r: 1 for r in roles}
    L = link(roles, secrets, steps)
    target = None if where is None else roles[where]
    s = os.urandom(48) if target is None else secrets[target]
    name = "nobody" if target is None else target
    for k in range(ahead):
        s = F.next_secret(s, name.lower(), 1 + k + 1)
    key = F.key_for(s, name.lower()); nonce = os.urandom(12)
    sealed = CP.PROTECTIONS["aes-256-gcm"][0](key, nonce, F.NO_AAD, os.urandom(size))
    out = []
    for fn in (one_after_another, lambda L, r, n, d: L._search_every_role(r, n, d), step_by_step):
        ts = []
        for _ in range(reps):
            t = time.perf_counter(); got = fn(L, roles, nonce, sealed); ts.append(time.perf_counter() - t)
            assert (got is None) == (target is None) and (got is None or (got[0] == target and got[1][5] == ahead)), got and got[0]
        out.append(statistics.median(ts) * 1000)
    return out

print("build %s, %d cores, aes-256-gcm, median of 30, milliseconds" % (F.BUILD, os.cpu_count()))
print("%-6s %-22s %-11s %-7s %14s %14s %14s" % ("Roles", "the frame's Role is", "steps ahead", "bytes", "Role by Role", "a thread each", "step by step"))
for n in (4, 8, 16):
    for where, label in ((0, "first tried"), (n - 1, "last tried"), (None, "none held here")):
        for ahead in ((0, 5) if where is not None else (0,)):
            for size in (64, 16384):
                a, b, c = run(n, where, ahead, size)
                print("%-6d %-22s %-11d %-7d %14.2f %14.2f %14.2f" % (n, label, ahead, size, a, b, c))
