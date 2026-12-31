#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""test_android_frame.py [RIBBIT_CPP JVM_CLASSES] -- the phone's frame (core/ChannelFrame.java) against the C++ library.

RIBBIT_CPP is ribbit/cpp with bin/libchannel_frame.so built (its README says how); JVM_CLASSES holds the compiled
core and FrameProbe. Without them it uses this checkout's library and compiles the frame itself (needs javac). One end is the Java Codec, the other the C++ Codec, in both directions, then Java at both ends.
No socket is between them: each check hands one end's bytes to the other, so the order of everything is the test's.
The C++ library is the oracle; it was proven against core/channel_frame.py's Link (test_channel_frame_oracle.py).
Prints one PASS or FAIL line per check and RESULT PASS|FAIL."""
import os, random, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, *[".."] * 5))
CPP = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(REPO, "opt", "frognet_semantic", "ribbit", "cpp")
BUILT = None
if len(sys.argv) > 2:
    JVM = os.path.abspath(sys.argv[2])
else:
    # The frame needs nothing of Android: it and its probe are compiled here, from this checkout's source
    BUILT = tempfile.TemporaryDirectory(prefix="android_frame.")
    JVM, SRC = BUILT.name, os.path.join(HERE, "..", "app", "src", "main", "java")
    subprocess.run(["javac", "-nowarn", "-d", JVM, "-sourcepath", SRC, os.path.join(SRC, "net", "frognet", "communicator", "core", "ChannelFrame.java"),
                    os.path.join(HERE, "FrameProbe.java")], check=True)
os.environ.setdefault("CHANNEL_FRAME_LIB", os.path.join(CPP, "bin"))
sys.path.insert(0, os.path.join(CPP, "python"))
import channel_codec as C  # noqa: E402

RNG = random.Random(20261125)
FAILS = []


def check(ok, text):
    print(("PASS  " if ok else "FAIL  ") + text, flush=True)
    if not ok:
        FAILS.append(text)


class Gone(Exception):
    pass


class Java:
    """The Java process: every Java end is one of its Codecs."""
    def __init__(self):
        self.p = subprocess.Popen(["java", "-cp", JVM, "FrameProbe"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.build = self.p.stdout.readline().strip()[6:]
        self.n = 0

    def ask(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        a = self.p.stdout.readline().rstrip("\n")
        if a.startswith("gone "):
            raise Gone(a[5:])
        return a

    def lines(self, n):
        return [self.p.stdout.readline().rstrip("\n") for _ in range(n)]


def hx(b):
    return b.hex() if b else "-"


class JEnd:
    kind = "Java"

    def __init__(self, java, opener, far, sender, secrets):
        self.j = java
        java.n += 1
        self.id = "e%d" % java.n
        java.ask("open %s %d %s %s %s" % (self.id, 1 if opener else 0, far, sender or "-", secrets))

    def setting(self, role, v):
        self.j.ask("setting %s %s %s" % (self.id, role, "none" if v is None else "%s %d %s %d" % (
            v.get("driver") or "tcp", v.get("number") or 0, v.get("protection") or "aes-256-gcm", v.get("step") if v.get("step") is not None else -1)))

    def _unit(self, a):
        return None if a == "unit -" else bytes.fromhex(a[5:])

    def pack(self, role, m):
        return self._unit(self.j.ask("pack %s %s %s" % (self.id, role, hx(m))))

    def next(self):
        return self._unit(self.j.ask("next %s" % self.id))

    def undo(self):
        self.j.ask("undo %s" % self.id)

    def feed(self, b):
        n = int(self.j.ask("feed %s %s" % (self.id, hx(b)))[5:])
        return [bytes.fromhex(x.split(" ")[2]) if x.split(" ")[2] != "-" else b"" for x in self.j.lines(n)]

    def said(self):
        return self.j.lines(int(self.j.ask("said %s" % self.id)[5:]))

    def repeats(self):
        return int(self.j.ask("counts %s" % self.id).split()[5])

    def close(self):
        pass


class CEnd:
    kind = "C++"

    def __init__(self, _java, opener, far, sender, secrets):
        self.c = C.Codec(opener, far, sender, secrets)

    def setting(self, role, v):
        self.c.setting(role, v)

    def pack(self, role, m):
        try:
            return self.c.pack(role, m)
        except C.Gone as e:
            raise Gone(str(e))

    def next(self):
        return self.c.next()

    def undo(self):
        self.c.undo()

    def feed(self, b):
        try:
            return [m[4] for m in self.c.feed(b)]
        except C.Gone as e:
            raise Gone(str(e))

    def said(self):
        return self.c.said()

    def repeats(self):
        return self.c.counts()["calls"]["again"][0]

    def close(self):
        self.c.close()


STEP = [0]


def sealed(driver="tcp", protection="aes-256-gcm", step=None):
    """A sealed setting with a new key: the Role's secret one step on (since v16 that is what a new key is)."""
    if step is None:
        STEP[0] += 1
        step = STEP[0]
    return {"driver": driver, "number": RNG.getrandbits(62) | 1, "protection": protection, "step": step}


def body(i, tag=b"m"):
    """Bodies like a call's: a header that mostly repeats, then bytes that mostly do not."""
    n = RNG.choice((0, 1, 7, 23, 24, 25, 160, 900, 4097, 9000))
    head = b"\x01\x05Chapel" + bytes([i & 0xff, (i >> 8) & 0xff]) + tag
    return (head + bytes(RNG.getrandbits(8) if RNG.random() < 0.3 else 65 + (k % 7) for k in range(n)))[:max(n, 0) + len(head)]


class Pair:
    """Two ends and what is in flight between them. settle() carries everything until neither owes anything."""
    def __init__(self, java, make_a, make_b, secrets_a, secrets_b=None, role="units"):
        self.a = make_a(java, True, "b", "node-a", secrets_a)
        self.b = make_b(java, False, "a", "node-b", secrets_b or secrets_a)
        self.role = role
        self.at_a, self.at_b = [], []                      # what each has taken
        self.wire_a, self.wire_b = [], []                  # what somebody on the wire keeps of each end's
        STEP[0] = 0
        self.settle()                                      # [A_KEY_IS_ONE_CONNECTIONS_V1] the two openings cross

    def set(self, v, a=True, b=True):
        if a:
            self.a.setting(self.role, v)
        if b:
            self.b.setting(self.role, v)

    def send(self, m, back=False):
        src, dst, got = (self.b, self.a, self.at_a) if back else (self.a, self.b, self.at_b)
        for _ in range(4000):
            u = src.pack(self.role, m)
            if u is not None:
                (self.wire_b if back else self.wire_a).append(u)
                got += dst.feed(u)
                return
            self.settle()
        raise Gone("pack never came back with a unit")

    def settle(self):
        for _ in range(20000):
            moved = False
            for src, dst, got, kept in ((self.a, self.b, self.at_b, self.wire_a), (self.b, self.a, self.at_a, self.wire_b)):
                u = src.next()
                if u is not None:
                    kept.append(u)
                    got += dst.feed(u)
                    moved = True
            if not moved:
                return
        raise Gone("the two ends never stopped owing each other")

    def close(self):
        self.a.close()
        self.b.close()


def run(java, name, make_a, make_b, T):
    S = os.path.join(T, "secrets")
    said = "%s opens, %s accepts" % (make_a.kind, make_b.kind)

    def roundtrip(p, n, tag):
        sa, sb = [], []
        for i in range(n):
            m = body(i, tag)
            if i % 3 == 2:
                sb.append(m)
                p.send(m, back=True)
            else:
                sa.append(m)
                p.send(m)
        return sa, sb

    # 1 not sealed, then sealed, new keys, both algorithms, the three protocols: every body arrives, in order, intact
    p = Pair(java, make_a, make_b, S)
    p.set(None)
    sent_a, sent_b = [], []
    steps = [None, sealed(), sealed(), sealed(protection="chacha20-poly1305"), sealed("chorus"), sealed("openqasm"), {"driver": "openqasm", "number": 0},
             {"driver": "chorus", "number": 0}, sealed("chorus", "chacha20-poly1305"), sealed("tcp")]
    for k, v in enumerate(steps):
        p.set(v)
        sa, sb = roundtrip(p, 30, b"s%d" % k)
        sent_a += sa
        sent_b += sb
    p.settle()
    check(p.at_b == sent_a and p.at_a == sent_b, "1 %s: not sealed, sealed, 2 new keys, both algorithms, tcp, chorus and openqasm sealed and not: %d of %d and %d of %d bodies, in order"
          % (said, len(p.at_b), len(sent_a), len(p.at_a), len(sent_b)))
    p.close()

    # 2 [A_SWITCH_IS_COMPLETED_WHERE_IT_IS_READ_V1] the sender switches 40 messages before the receiver's setting arrives: the
    # receiver moves the secret it holds forward at the switch, and all 40 are taken as they come.
    p = Pair(java, make_a, make_b, S)
    first = sealed()
    p.set(first)
    p.send(b"hello"); p.send(b"hello back", back=True); p.settle()
    later = sealed("chorus")
    p.set(later, b=False)
    sent = [body(i, b"late") for i in range(40)]
    for m in sent:
        p.at_b += p.b.feed(p.a.pack(p.role, m))
    before = len(p.at_b) - 1
    p.set(later, a=False)
    p.settle()
    check(before == 40 and p.at_b[1:] == sent, "2 %s: the sender switches key and protocol 40 messages before the receiver's setting arrives: %d of 40 taken before it, %d of 40 in all, in order"
          % (said, before, len(p.at_b) - 1))
    p.close()

    # 3 undo: a unit the plane did not send is taken back, and the far end never knows
    p = Pair(java, make_a, make_b, S)
    p.set(sealed("openqasm"))
    want = []
    for i in range(120):
        m = body(i, b"u")
        u = p.a.pack(p.role, m)
        if i % 3 == 1:
            p.a.undo()
            continue
        want.append(m)
        p.at_b += p.b.feed(u)
        if i % 17 == 5:
            p.set(sealed(RNG.choice(("tcp", "chorus", "openqasm"))))
    p.settle()
    check(p.at_b == want, "3 %s: 40 of 120 units taken back with undo, under 7 switches: exactly the other %d arrive, in order (%d did)" % (said, len(want), len(p.at_b)))
    p.close()

    # 4 random: 200 rounds, a switch in about one of four, settings arriving at the two ends in either order or late
    p = Pair(java, make_a, make_b, S)
    p.set(None)
    sent_a, sent_b, switches, pending = [b"hello"], [], 0, None
    p.send(b"hello")                                       # the end that opened the connection names the sequence
    for i in range(200):
        r = RNG.random()
        if pending and r < 0.5:
            p.set(pending[1], a=not pending[0], b=pending[0])
            pending = None
        elif r < 0.25:
            v = RNG.choice((None, sealed(RNG.choice(("tcp", "chorus", "openqasm")), RNG.choice(("aes-256-gcm", "chacha20-poly1305"))),
                            {"driver": RNG.choice(("tcp", "chorus", "openqasm")), "number": 0}))
            switches += 1
            if pending:
                p.set(pending[1], a=not pending[0], b=pending[0])
            first_a = RNG.random() < 0.5
            p.set(v, a=first_a, b=not first_a)
            pending = (first_a, v)
        for _ in range(RNG.randint(1, 4)):
            m = body(i, b"r")
            if RNG.random() < 0.5:
                sent_a.append(m); p.send(m)
            else:
                sent_b.append(m); p.send(m, back=True)
    if pending:
        p.set(pending[1], a=not pending[0], b=pending[0])
    p.settle()
    check(p.at_b == sent_a and p.at_a == sent_b, "4 %s: 200 random rounds, %d switches, the two ends' settings arriving in either order: %d of %d and %d of %d bodies, in order"
          % (said, switches, len(p.at_b), len(sent_a), len(p.at_a), len(sent_b)))
    p.close()

    # 5 another secret: nothing is delivered either way
    p = Pair(java, make_a, make_b, S, os.path.join(T, "other"))
    p.set(sealed())
    try:
        for i in range(20):
            p.at_b += p.b.feed(p.a.pack(p.role, body(i)))
        p.settle()
        for i in range(20):
            u = p.b.pack(p.role, body(i))
            if u is not None:
                p.at_a += p.a.feed(u)
    except Gone:
        pass
    check(not p.at_a and not p.at_b, "5 %s: the two ends hold different secrets: %d and %d bodies delivered" % (said, len(p.at_b), len(p.at_a)))
    p.close()

    # 6 an unsealed sender into an end whose setting is sealed: "a hacker trying to break in" (John, 1 Dec 2026). Nothing of it
    # is taken and nothing is said back; once the sender's own setting says sealed and it switches, what it sends is taken
    p = Pair(java, make_a, make_b, S)
    v = sealed()
    p.set(None, b=False)
    p.set(v, a=False)
    sent = [body(i, b"x") for i in range(5)]
    for m in sent:
        p.at_b += p.b.feed(p.a.pack(p.role, m))
    before, back = len(p.at_b), p.b.next()
    p.set(v, b=False)
    p.settle()
    p.send(b"sealed now")
    check(before == 0 and back is None and p.at_b == [b"sealed now"], "6 %s: 5 unsealed messages into an end whose setting is sealed: %d taken, nothing said back; after the sender's setting arrives what it sends is taken" % (said, before))
    p.close()

    # 7 [A_KEY_IS_ONE_CONNECTIONS_V1] what somebody recorded opens nothing on another connection, nor back at its sender
    p = Pair(java, make_a, make_b, S)
    p.set(sealed())
    p.send(b"OPEN VALVE 4"); p.send(b"VALVE 4 IS OPEN", back=True); p.settle()
    honest = p.at_b == [b"OPEN VALVE 4"] and p.at_a == [b"VALVE 4 IS OPEN"]
    taken = []
    for make, opener, kept in ((make_b, False, p.wire_a), (make_a, True, p.wire_a), (make_a, True, p.wire_b), (make_b, False, p.wire_b)):
        e = make(java, opener, "x", "node-x", S)
        e.setting(p.role, dict(sealed(), step=1))
        e.next()
        try:
            for u in kept:
                taken += e.feed(u)
        except Gone:
            pass
        e.close()
    check(honest and not taken, "7 %s: a recording of both directions, played to new ends of both kinds: %d message(s) taken" % (said, len(taken)))
    p.close()


def knows_only_the_secret(java, name, make_a, make_b, T):
    """[THE_SECRET_IS_ADVANCED_UNTIL_ITS_KEY_OPENS_V1][AN_END_THAT_HAS_JUST_STARTED_LEARNS_THE_NUMBER_V1] The accepting end
    was given no setting and holds the Role's own secret as it was placed; the opener's setting is `ahead` steps on. The
    opener sends nothing but its frames. Up to 100 steps ahead everything is taken, both ways; at 101 nothing is."""
    said = "%s opens, %s accepts" % (make_a.kind, make_b.kind)
    for ahead in (0, 3, 100, 101):
        base = os.path.join(T, "only_%s_%d" % (name, ahead))
        da, db = os.path.join(base, "a", "secrets"), os.path.join(base, "b", "secrets")   # two machines: a value each
        for d in (da, db):
            os.makedirs(d)
            shutil.copy(os.path.join(T, "role_secret"), os.path.join(d, "vault"))
        p = Pair(java, make_a, make_b, da, db, role="vault")
        p.a.setting("vault", {"driver": "chorus", "number": 700 + ahead, "protection": "chacha20-poly1305", "step": ahead})
        sent, back = [body(i, b"k") for i in range(12)], [body(i, b"b") for i in range(12)]
        try:
            for m in sent:
                p.send(m)
            p.settle()
            for m in back:
                p.send(m, back=True)
            p.settle()
        except Gone:
            pass
        if ahead <= 100:
            check(p.at_b == sent and p.at_a == back, "13 %s: the accepting end knows only the secret, the opener is %d step(s) on: %d of 12 taken, %d of 12 back, in order"
                  % (said, ahead, len(p.at_b), len(p.at_a)))
        else:
            check(not p.at_b and not p.at_a, "13 %s: the opener is 101 steps on: nothing opens (%d and %d taken); the secret must be taken again from the QR code"
                  % (said, len(p.at_b), len(p.at_a)))
        p.close()


def settings_and_secrets(java, T):
    S = os.path.join(T, "secrets")
    # the check a setting carries: the Java text and HMAC are the C++ library's
    same = 0
    for k in range(50):
        f = {"driver": RNG.choice(("tcp", "chorus", "openqasm")), "number": str(RNG.getrandbits(62)), "protection": RNG.choice(("aes-256-gcm", "chacha20-poly1305")),
             "step": str(RNG.randint(0, 9))}
        if k % 5 == 0:
            f["host"] = "10.0.0.%d" % k; f["port"] = "8800"
        c = C.check_of("mediahost", f, S)
        j = java.ask("check mediahost %s %s" % (S, " ".join("%s=%s" % kv for kv in f.items())))[6:]
        same += c == j
    check(same == 50, "8 the check of a setting: the Java check equals the C++ library's on %d of 50 settings" % same)

    # a setting is taken only with its check; without the secret's check it is ignored and says why
    f = {"driver": "chorus", "number": "77", "protection": "aes-256-gcm", "step": "0"}
    good = dict(f, check=C.check_of("mediahost", f, S))
    bad = dict(f, check="0" * 96)
    t1 = java.ask("take mediahost %s %s" % (S, " ".join("%s=%s" % kv for kv in good.items()))).split(" ", 8)
    t2 = java.ask("take mediahost %s %s" % (S, " ".join("%s=%s" % kv for kv in bad.items()))).split(" ", 8)
    none = os.path.join(T, "none"); os.makedirs(none, exist_ok=True)
    t3 = java.ask("take mediahost %s %s" % (none, " ".join("%s=%s" % kv for kv in bad.items()))).split(" ", 8)
    c1 = C.take_setting("mediahost", good, S)
    check(t1[1] == "1" and t1[7] == c1["fingerprint"] and t2[1] == "0" and "does not verify" in t2[8] and t3[1] == "1" and t3[7] == "-",
          "9 a setting with its check is taken (the secret's 8 characters %s, the C++ library's %s); with a wrong check it is ignored (\"%s\"); a device with no secret takes it"
          % (t1[7], c1["fingerprint"], t2[8][:60]))

    # a Role's own secret moves forward: Java and C++ each move their own copy of the same file to the same bytes
    import hashlib, hmac
    own_j, own_c = os.path.join(T, "own_j"), os.path.join(T, "own_c")
    for d in (own_j, own_c):
        os.makedirs(d)
        shutil.copy(os.path.join(T, "role_secret"), os.path.join(d, "vault"))
    ok = True
    for step in (0, 1, 2, 5):
        f = {"driver": "tcp", "number": str(1000 + step), "protection": "aes-256-gcm", "step": str(step)}
        sec = open(os.path.join(T, "role_secret"), "rb").read()          # the owner's check, with the secret at that step
        for k in range(1, step + 1):
            sec = hmac.new(sec, ("next\nvault\n%d" % k).encode(), hashlib.sha384).digest()
        f["check"] = hmac.new(sec, ("vault" + "".join("\n%s=%s" % (k, f[k]) for k in sorted(f))).encode(), hashlib.sha384).hexdigest()
        tj = java.ask("take vault %s %s" % (own_j, " ".join("%s=%s" % kv for kv in f.items()))).split(" ", 8)
        tc = C.take_setting("vault", f, own_c)
        # [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] each keeps the file encoded with the device's own value, at the same step
        fj, fc = open(os.path.join(own_j, "vault"), "rb").read(), open(os.path.join(own_c, "vault"), "rb").read()
        head = b"FROGNET SECRET ENCODED 1 %d\n" % step
        same_file = fj.startswith(head) and fc.startswith(head) and len(fj) == len(fc) and sec not in fj and sec not in fc
        ok = ok and tj[1] == "1" and tc["taken"] and same_file and (tj[2] == "1") == tc["moved"] and tj[7] == tc["fingerprint"]
    # the two directories are one device's (one value beside them): each reads the file the other wrote, and moves it on
    fj, fc = open(os.path.join(own_j, "vault"), "rb").read(), open(os.path.join(own_c, "vault"), "rb").read()
    open(os.path.join(own_j, "vault"), "wb").write(fc); open(os.path.join(own_c, "vault"), "wb").write(fj)
    f = {"driver": "tcp", "number": "1006", "protection": "aes-256-gcm", "step": "6"}
    sec = hmac.new(sec, b"next\nvault\n6", hashlib.sha384).digest()
    f["check"] = hmac.new(sec, ("vault" + "".join("\n%s=%s" % (k, f[k]) for k in sorted(f))).encode(), hashlib.sha384).hexdigest()
    tj = java.ask("take vault %s %s" % (own_j, " ".join("%s=%s" % kv for kv in f.items()))).split(" ", 8)
    tc = C.take_setting("vault", f, own_c)
    ok = ok and tj[1] == "1" and tj[2] == "1" and tc["taken"] and tc["moved"] and tj[7] == tc["fingerprint"]
    # another device (its own value): the file does not decode there, so the setting's check cannot be verified with it
    far = os.path.join(T, "another_device", "secrets"); os.makedirs(far)
    shutil.copy(os.path.join(own_j, "vault"), os.path.join(far, "vault"))
    f7 = {"driver": "tcp", "number": "1007", "protection": "aes-256-gcm", "step": "6"}
    f7["check"] = hmac.new(sec, ("vault" + "".join("\n%s=%s" % (k, f7[k]) for k in sorted(f7))).encode(), hashlib.sha384).hexdigest()
    elsewhere = java.ask("take vault %s %s" % (far, " ".join("%s=%s" % kv for kv in f7.items())))
    print("    on another device: %s" % elsewhere[:200])
    ok = ok and elsewhere.split(" ", 8)[7] == "-"
    f = {"driver": "tcp", "number": "5", "protection": "aes-256-gcm", "step": "1"}
    back = java.ask("take vault %s %s" % (own_j, " ".join("%s=%s" % kv for kv in dict(f, check="0" * 96).items()))).split(" ", 8)
    check(ok and back[1] == "0" and "does not take a Role's secret back" in back[8],
          "10 a Role's own secret moves forward at steps 0, 1, 2 and 5: after each, Java and C++ each hold it encoded at that step and say the same 8 characters; each reads the file the other wrote and moves it to step 6; on another device the file does not decode; a setting at a lower step is refused")
    works = java.ask("works chacha20-poly1305")
    check(works == "works 1", "11 this Java has ChaCha20-Poly1305 (on a phone: Android 9 and later)")


def main():
    T = tempfile.mkdtemp(prefix="android-frame-")
    try:
        os.makedirs(os.path.join(T, "secrets")); os.makedirs(os.path.join(T, "other"))
        for d in ("secrets", "other"):                     # (a Role reads its own secret and no other, since v16)
            for role in ("units", "mediahost"):
                open(os.path.join(T, d, role), "wb").write(os.urandom(48))
        open(os.path.join(T, "role_secret"), "wb").write(os.urandom(40))
        java = Java()
        print("Java: %s\nC++:  %s" % (java.build, C.BUILD), flush=True)
        run(java, "jc", JEnd, CEnd, T)
        run(java, "cj", CEnd, JEnd, T)
        run(java, "jj", JEnd, JEnd, T)
        knows_only_the_secret(java, "jc", JEnd, CEnd, T)
        knows_only_the_secret(java, "cj", CEnd, JEnd, T)
        knows_only_the_secret(java, "jj", JEnd, JEnd, T)
        settings_and_secrets(java, T)
        java.p.stdin.close()
    finally:
        shutil.rmtree(T, ignore_errors=True)
    print("RESULT %s the phone's frame against the C++ library: %d fail" % ("FAIL" if FAILS else "PASS", len(FAILS)), flush=True)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
