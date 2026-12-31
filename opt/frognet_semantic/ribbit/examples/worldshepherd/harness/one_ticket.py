#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
"""[ONE_TICKET_START_TO_FINISH_V1] One ticket through its whole life: made, assigned, a split, each side's own memory, the two
sides together again, and done with. Every line is what the memory answered. It ends with an error if any answer is wrong.

    python3 harness/one_ticket.py          (make, first)

Alice makes tickets. Bob and Carol do the work. The RAM hosts are WorldShepherd's own (bin/worldshepherd-ram).
"""
import hashlib, json, os, socket, subprocess, sys, threading, time
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [W + "/lib", W + "/node"]
import ribbit
API, SHA, EXP = "/FawcettInnovations.RINA.ram_interface.php", hashlib.sha256(b"open valve 4").hexdigest(), time.time() + 300
wrong = 0

def ram_host():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close()
    h = subprocess.Popen([W + "/bin/worldshepherd-ram", "--listen", "127.0.0.1:%d" % p, "--api", API], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); h.port = p
    for _ in range(100):
        try: socket.create_connection(("127.0.0.1", p), 1).close(); return h
        except OSError: time.sleep(0.05)
    raise SystemExit("the RAM host did not start")

class Participant:
    """what a program does: calls on the memory it is on, and its own copy of the tickets it owns, outside the memory"""
    def __init__(self, name): self.name, self.mine, self.n = name, {}, 0
    def on(self, host): self.m = ribbit.Memory("127.0.0.1", host.port, API); return self
    def op(self, op, body, *lines): return self.m.call("POST", API + "?op=" + op, "\n".join(json.dumps(x) for x in (dict(body, who=self.name),) + lines))
    def makes(self, t, **more): self.n += 1; return self.op("issue", dict(ticket=t, sha=SHA, exp=EXP, n=self.n, **more))
    def next(self):
        self.n += 1; t = self.op("next", {"n": self.n})["ticket"]
        if t: self.mine[t["ticket"]] = t
        return t and t["ticket"]
    def claims(self, t): self.n += 1; return self.op("claim", {"ticket": t, "sha": SHA, "at": time.time(), "n": self.n})["outcome"]
    def asserts(self): return self.op("again", {}, *[{"ticket": t["ticket"], "sha": t["sha"], "exp": t["exp"], "by": t["by"], "bn": t["bn"], "n": t["claim"], "at": t["at"]} for t in self.mine.values()])["held"]
    def done(self, t): self.mine.pop(t); return self.op("done", {}, {"ticket": t})["done"]
    def sees(self, service, variable): return sorted(c["instance"] for c in self.m.read(service, variable) if c["bag"])

def say(what, got, want):
    global wrong; ok = got == want; wrong += not ok
    print("  %-62s %s%s" % (what, json.dumps(got), "" if ok else "   WRONG: expected " + json.dumps(want)))

one = ram_host(); alice, bob, carol = Participant("alice").on(one), Participant("bob").on(one), Participant("carol").on(one)
print("One memory")
woke = []; waiting = ribbit.Memory("127.0.0.1", one.port, API); last = waiting.newest("worldshepherd", "available")
t = threading.Thread(target=lambda: woke.extend(c["instance"] for c in waiting.read("worldshepherd", "available", "", after=last, wait_s=20))); t.start(); time.sleep(0.3)
alice.makes("valve-4"); t.join()
say("a held read on (worldshepherd, available) fires, carrying", woke, ["tickets"])
say("nobody owns it yet: (worldshepherd, unassigned)", bob.sees("worldshepherd", "unassigned"), ["valve-4"])
say("Bob asks for the next ticket", bob.next(), "valve-4")
say("Carol asks for the next ticket", carol.next(), None)
say("it has left (worldshepherd, unassigned)", carol.sees("worldshepherd", "unassigned"), [])
say("it wrote itself into its owner's family (ticketmanager, bob)", carol.sees("ticketmanager", "bob"), ["valve-4"])
say("Carol claims it by name", carol.claims("valve-4"), "consumed")

print("The network splits. Bob is on one side, Alice and Carol on the other. Each side has a new, empty memory")
one.kill(); one.wait(); left, right = ram_host(), ram_host(); bob.on(left); alice.on(right); carol.on(right)
say("Bob's side, before he says anything: (ticketmanager, bob)", bob.sees("ticketmanager", "bob"), [])
say("Bob asserts what he owns: tickets that are his here", bob.asserts(), 1)
say("(ticketmanager, bob)", bob.sees("ticketmanager", "bob"), ["valve-4"])
say("the other side: (ticketmanager, bob)", carol.sees("ticketmanager", "bob"), [])
say("Carol claims it by name there", carol.claims("valve-4"), "absent")
alice.makes("valve-9"); say("work goes on there: Carol asks for the next ticket", carol.next(), "valve-9")

print("The two sides are one network again, on another new memory")
left.kill(); right.kill(); left.wait(); right.wait(); both = ram_host()
for p in (alice, bob, carol): p.on(both)
say("Bob asserts what he owns", bob.asserts(), 1); say("Carol asserts what she owns", carol.asserts(), 1)
say("(ticketmanager, bob) and (ticketmanager, carol)", [bob.sees("ticketmanager", "bob"), bob.sees("ticketmanager", "carol")], [["valve-4"], ["valve-9"]])
say("Carol claims Bob's by name", carol.claims("valve-4"), "consumed")
say("Bob is done with it", bob.done("valve-4"), 1)
say("(ticketmanager, bob)", carol.sees("ticketmanager", "bob"), [])
both.kill()
print("%s" % ("every answer as it should be" if not wrong else "%d WRONG" % wrong)); sys.stdout.flush(); os._exit(1 if wrong else 0)
