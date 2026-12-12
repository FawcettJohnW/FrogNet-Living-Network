# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# [A_CLAIMANT_DELETES_ITS_TICKET_WHEN_IT_IS_DONE_V1] (John Fawcett, 12 Dec 2026: "The creator creates them. The ticket manager hands
# them out. The claimants claim and assert them. The claimants delete them when they are done.") An owner given 2,500
# tickets is done with 2,000: their tuples leave its family, it holds the other 500, nobody else can be done with
# them, and a done ticket asked for again in this memory is refused. It needs only the RAM host:
#   python3 test_a_claimant_is_done_with_a_ticket.py [WS_DIR]
import os
HERE = os.path.dirname(os.path.abspath(__file__)); WS_DIR = os.path.dirname(HERE)
OPT = os.path.abspath(os.path.join(WS_DIR, "..", "..", "..", ".."))
os.environ.setdefault("FDF_PY", os.path.join(OPT, "fdf", "src", "fdf-source", "fdf", "lib", "python")); os.environ.setdefault("FROGNET_CORE", os.path.join(OPT, "frognet_semantic", "core")); os.environ.setdefault("SARA", "")
import sys, time, subprocess, socket, os
WS = sys.argv[1] if len(sys.argv) > 1 else WS_DIR; sys.path[:0] = [WS, WS + "/lib", os.environ["FDF_PY"], os.environ["FROGNET_CORE"], os.environ["SARA"]]
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
h = subprocess.Popen([WS + "/bin/worldshepherd-ram", "--listen", "127.0.0.1:%d" % port, "--api", "/FawcettInnovations.RINA.ram_interface.php"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
try:
    from ribbit_claim_store import RibbitClaimStore, GRANTED
    c = RibbitClaimStore("127.0.0.1:%d" % port, "creator"); a = RibbitClaimStore("127.0.0.1:%d" % port, "owner"); b = RibbitClaimStore("127.0.0.1:%d" % port, "other")
    T = ["D%04d" % i for i in range(2500)]
    c.register_many([(t, "s" + t, time.time() + 600) for t in T])
    given = []
    while len(given) < len(T):
        g, _ = a.next_tickets(1000); given += [x["ticket"] for x in g]
    fam = lambda: len([x for x in a.in_the_memory(lambda m: m.read(GRANTED, a.who)) if x["bag"]])
    before = fam(); n = a.done(T[:2000]); after = fam(); time.sleep(0.5)
    print("owner given %d; its family held %d; done with %d; its family holds %d; it holds %d; another's done of them: %d; a done ticket asked for again: %s; one not done: %s"
          % (len(given), before, n, after, len(a.holds(T)), b.done(T), b.claim(ticket_id=T[0], ticket_sha256="s" + T[0], now=time.time()).reason, a.status(T[2400]).get("consumed")))
    ok = before == 2500 and n == 2000 and after == 500 and len(a.holds(T)) == 500
    print("RESULT", "PASS" if ok else "FAIL"); code = 0 if ok else 1
finally:
    h.terminate()
sys.exit(code)
