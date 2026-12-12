#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""test_a_session_ended_by_the_far_end.py -- [A_PARTICIPANT_KEEPS_ITS_OWN_OUTSIDE_THE_RAM_V1] (Seattle7, 2026-11-30 and
2026-12-01: its session alone was closed by the far end in two 400,000-ticket races the other six claimants finished
on the same RAM host.) A SARA reaches WorldShepherd's RAM host through a relay that stands for the path between them.
The path stops carrying while the SARA is claiming; the RAM host is never stopped.

  1  the SARA is not ended: it opens its session again, to the same RAM host, and every claim is answered
  2  it says what the network event was: its session was ended, the RAM host is the same one, its memory with it
     (and not that the RAM host was restarted)
  3  the tickets it had won stand won by it, once, and no ticket is won twice
"""
import io, os, re, socket, subprocess, sys, threading, time, contextlib
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [H, os.path.join(H, "lib"), os.path.join(H, "harness")]
os.environ.setdefault("WORLDSHEPHERD_LIB", os.path.join(H, "lib"))
FAILS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)
def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
HP, RP = free(), free()
host = subprocess.Popen([os.environ.get("WS_RAM_HOST") or os.path.join(H, "bin", "worldshepherd-ram"), "--listen", "127.0.0.1:%d" % HP,
                         "--api", "/FawcettInnovations.RINA.ram_interface.php"], stdout=open("/tmp/ws-far-end-host.log", "w"), stderr=subprocess.STDOUT)
time.sleep(0.6)
pairs, lock = [], threading.Lock()
def pump(a, b):
    try:
        while True:
            d = a.recv(65536)
            if not d: break
            b.sendall(d)
    except OSError:
        pass
    for x in (a, b):
        try: x.shutdown(socket.SHUT_RDWR)
        except OSError: pass
def relay():
    ls = socket.socket(); ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); ls.bind(("127.0.0.1", RP)); ls.listen(64)
    while True:
        c, _ = ls.accept(); u = socket.create_connection(("127.0.0.1", HP))
        with lock: pairs.append((c, u))
        threading.Thread(target=pump, args=(c, u), daemon=True).start(); threading.Thread(target=pump, args=(u, c), daemon=True).start()
threading.Thread(target=relay, daemon=True).start(); time.sleep(0.2)
def the_path_stops():
    with lock: mine, pairs[:] = pairs[:], []
    for c, u in mine:
        for x in (c, u):
            try: x.shutdown(socket.SHUT_RDWR)
            except OSError: pass
try:
    from ribbit_claim_store import RibbitClaimStore, RamNotAvailable
    said = io.StringIO()
    with contextlib.redirect_stderr(said):
        direct = RibbitClaimStore("127.0.0.1:%d" % HP, "issuer")
        sara = RibbitClaimStore("127.0.0.1:%d" % RP, "seattle7")
        for i in range(3): direct.keep("ws.test", "go", "old%d" % i, {"i": i})        # cells from before
        assert len(direct.in_the_memory(lambda m: m.read("ws.test", "go"))) == 3   # on the writer's own session, after its writes: they are in the memory
        marks = {sara.memory.number: max([c["id"] for c in sara.in_the_memory(lambda m: m.read("ws.test", "go"))] + [0])}
        T = ["F%04d" % i for i in range(600)]
        for t in T: direct.register(ticket_id=t, ticket_sha256="s" + t, expires_at=time.time() + 600)
        out, failed = {}, []
        def claim(ts):
            # [A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1] a claim made when the session has ended fails; this program holds a
            # read on its SARA's presence tuple and makes the claim when the SARA is on its memory again
            for t in ts:
                while t not in out:
                    try: out[t] = sara.claim(ticket_id=t, ticket_sha256="s" + t, now=time.time())
                    except RamNotAvailable: failed.append(t); sara.held_until_on_a_memory()
        ws = [threading.Thread(target=claim, args=(T[k::8],)) for k in range(8)]
        for w in ws: w.start()
        time.sleep(0.05); the_path_stops()
        for w in ws: w.join(60)
        direct.keep("ws.test", "go", "new", {"i": 9})
        direct.in_the_memory(lambda m: m.read("ws.test", "go"))
        sara.held_until_on_a_memory()
        after = [c["instance"] for c in sara.cells_after("ws.test", "go", marks, wait_s=5)]
        again = {t: direct.claim(ticket_id=t, ticket_sha256="s" + t, now=time.time()) for t in T}   # another SARA claims every ticket after
        stands = {t: direct.status(t) for t in T}
        # [A_TICKET_IT_CREATES_IS_ITS_OWN_FROM_THE_FIRST_V1] (John's nodes, 12 Dec 2026.) The path stops while this SARA is
        # registering 6,000 tickets: the call fails, the program holds its read and makes the same call again. No
        # "duplicate ticket_id"; every ticket is there, created by it; registering one again after that is the duplicate.
        R = [("R%05d" % i, "s%05d" % i, time.time() + 600) for i in range(6000)]
        stopper = threading.Timer(0.15, the_path_stops); stopper.start()
        reg_failed, reg_error = 0, ""
        while True:
            try: sara.register_many(R); break
            except RamNotAvailable: reg_failed += 1; sara.held_until_on_a_memory()
            except Exception as e: reg_error = "%s: %s" % (type(e).__name__, e); break
        stopper.cancel()
        there = sum(1 for t, _, _ in R if (direct.status(t) or {}).get("known"))
        try: sara.register(ticket_id=R[0][0], ticket_sha256=R[0][1], expires_at=R[0][2]); dup = "accepted"
        except ValueError as e: dup = str(e)
    text = said.getvalue(); ev = re.findall(r"THE NETWORK EVENT: ([^;]*)", text)
    won = [t for t in T if out.get(t) is not None and out[t].ok]; reasons = sorted({out[t].reason for t in T if out.get(t) is not None and not out[t].ok})
    check(len(out) == len(T) and sara.memories >= 2 and sara.replaced == 0 and host.poll() is None,
          "1 the path stopped while 600 claims were being made: the SARA was not ended, opened its session again (%d memories' worth of sessions) and all %d claims were answered; "
          "the RAM host was never stopped" % (sara.memories, len(out)))
    check(bool(ev) and all("the RAM host is the same one" in e and "restarted" not in e for e in ev),
          "2 it said what the event was: %s" % (ev[0][:230] if ev else text[-300:]))
    check(not any(a.ok for t, a in again.items() if t in won) and all(stands[t].get("consumed") for t in won) and len(won) + sum(1 for a in again.values() if a.ok) <= len(T),
          "3 %d tickets it won stand won by it and are refused to another SARA after; %d it did not win were answered %s; no ticket has two winners"
          % (len(won), len(T) - len(won), reasons))
    check(reg_failed >= 1 and not reg_error and there == len(R) and dup == "duplicate ticket_id",
          "5 the path stopped while 6,000 tickets were being registered: the call failed %d time(s) and was made again%s; %d of %d tickets are there; registering one of them again after: %s"
          % (reg_failed, (" and ended with " + reg_error) if reg_error else " with no error", there, len(R), dup))
    check(after == ["new"], "4 a family it was reading is read on from where it was: of 3 cells from before its session ended and 1 written after, it was given %s" % after)
finally:
    host.terminate()
print("RESULT", "PASS" if not FAILS else "FAIL: %d" % len(FAILS))
sys.exit(1 if FAILS else 0)
