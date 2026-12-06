#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""[EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] (4 Dec 2026)

John, 4 Dec 2026: "ALL client-server communications are from a client to a RAM host of one sort or another. As such,
there is a dedicated socket and all the rules apply." He had sealed WorldShepherd from its Admin app, and its
tickets went on plain sessions.

What this runs: WorldShepherd's RAM host (bin/worldshepherd-ram) started as fdf-app starts it for the Role, with
RIBBIT_CHANNEL_ROLE=worldshepherd, and a client of it through the session library every claimant uses
(lib/libworldshepherd.so). Between them is a relay that keeps every byte the client sends. The Role's setting is written
into that RAM as (channel, setting, worldshepherd), the way the Role's Admin sets it: sealed, a new key, another
cipher, not sealed. A RAM connection has no unsealed state: it is sealed from its first byte. After each, a ticket-sized write with a marker in it goes through, is read back, and the bytes
on the wire are searched for the marker.

    python3 harness/test_the_tickets_are_under_the_roles_channel.py
"""
import os, secrets as _secrets, socket, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEM = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ROLE = "worldshepherd"
T = tempfile.mkdtemp(prefix="ws-channel-")
os.makedirs(T + "/secrets")
with open(T + "/secrets/" + ROLE, "wb") as f:
    f.write(_secrets.token_bytes(32))
os.chmod(T + "/secrets/" + ROLE, 0o600)
with open(T + "/fnid", "w") as f:
    f.write("fnid-test-0001\n")
os.environ.update(FROGNET_CHANNEL_SECRETS=T + "/secrets", RIBBIT_CHANNEL_ROLE=ROLE, FROGNET_GUID_FILE=T + "/fnid")
sys.path[:0] = [os.path.join(HERE, "lib"), SEM]
import ribbit
from core import channel_setting as C
from core import channel_admin as A

API = "/FawcettInnovations.RINA.ram_interface.php"
fails = []


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok:
        fails.append(what)


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class Relay:
    """127.0.0.1:port -> the RAM host, keeping every byte the client sent"""
    def __init__(self, to):
        self.to = to; self.sent = bytearray(); self.lock = threading.Lock()
        self.ls = socket.socket(); self.ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.ls.bind(("127.0.0.1", 0)); self.ls.listen(64); self.port = self.ls.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            c, _ = self.ls.accept()
            h = socket.create_connection(("127.0.0.1", self.to))
            threading.Thread(target=self.pump, args=(c, h, True), daemon=True).start()
            threading.Thread(target=self.pump, args=(h, c, False), daemon=True).start()

    def pump(self, a, b, keep):
        try:
            while True:
                d = a.recv(65536)
                if not d:
                    break
                if keep:
                    with self.lock:
                        self.sent += d
                b.sendall(d)
        except OSError:
            pass
        for s in (a, b):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass

    def has(self, marker):
        with self.lock:
            return marker.encode() in bytes(self.sent)


port = free_port()
hostlog = open(T + "/host.log", "w")
host = subprocess.Popen([os.path.join(HERE, "bin", "worldshepherd-ram"), "--listen", "127.0.0.1:%d" % port, "--api", API],
                        stdout=hostlog, stderr=hostlog, env=dict(os.environ))
relay = Relay(port)


def host_said(text, wait_s=10.0):
    end = time.time() + wait_s
    while time.time() < end:
        if text in open(T + "/host.log").read():
            return True
        time.sleep(0.05)
    return False


try:
    check(host_said("every connection it accepts is under the Role's frame"), "the RAM host, started with the Role named, says every connection it accepts is under the Role's frame")
    m = None
    for _ in range(100):
        try:
            m = ribbit.Memory("127.0.0.1", relay.port, API); break
        except ribbit.RibbitError:
            time.sleep(0.1)
    check(m is not None, "a client that names the Role opens its session to that RAM host")

    def through(marker):
        m.write("probe", "ticket", marker, {"ticket": marker})
        return marker in repr(m.read("probe", "ticket", marker))

    def set_to(value, now, said):
        v = A.with_step(ROLE, value, now)
        v["check"] = C.check_of(ROLE, v)
        before = open(T + "/host.log").read().count("the setting of '%s' is now" % ROLE)
        m.write("channel", "setting", ROLE, v)
        end = time.time() + 10
        while time.time() < end and open(T + "/host.log").read().count("the setting of '%s' is now" % ROLE) <= before:
            time.sleep(0.05)
        took = open(T + "/host.log").read().count("the setting of '%s' is now" % ROLE) > before
        check(took and said in open(T + "/host.log").read().split("the setting of '%s' is now" % ROLE)[-1].split("\n")[0],
              "the RAM host took the setting from its own memory: %s" % said)
        time.sleep(0.3)                                   # the client's own read of the setting, on its own session
        return v

    # [THE_RAM_CONNECTION_HAS_NO_UNSEALED_STATE_V1] (John, 29 Nov 2026: "We have a key.") before any setting, and under a
    # setting that says not sealed, a RAM connection is sealed with the key each end makes from the Role's secret.
    check(through("MARKER-FIRST-ONE") and not relay.has("MARKER-FIRST-ONE"), "before any setting is written: a write goes through, is read back, and its text is NOT on the wire (a RAM connection has no unsealed state)")
    s1 = set_to({"driver": "tcp", "number": 3141592653589793238, "protection": "aes-256-gcm"}, {}, "sealed with aes-256-gcm")
    check(through("MARKER-SEALED-TWO") and not relay.has("MARKER-SEALED-TWO"), "sealed with aes-256-gcm: a write goes through, is read back, and its text is NOT on the wire")
    s2 = set_to({"driver": "tcp", "number": 2718281828459045235, "protection": "aes-256-gcm"}, s1, "sealed with aes-256-gcm (a new key)")
    check(through("MARKER-NEWKEY-THREE") and not relay.has("MARKER-NEWKEY-THREE"), "a new key: a write goes through on the same session, is read back, and its text is NOT on the wire")
    s3 = set_to({"driver": "tcp", "number": 1618033988749894848, "protection": "chacha20-poly1305"}, s2, "sealed with chacha20-poly1305")
    check(through("MARKER-CIPHER-FOUR") and not relay.has("MARKER-CIPHER-FOUR"), "another cipher (chacha20-poly1305): a write goes through, is read back, and its text is NOT on the wire")

    # a second client that starts now knows only the Role's secret: the sealed host tells it, under its key
    p = subprocess.run([sys.executable, "-c", "import sys; sys.path[:0]=%r; import ribbit; m=ribbit.Memory('127.0.0.1',%d,%r); m.write('probe','ticket','LATE',{'ticket':'MARKER-LATE-FIVE'}); print('READ', m.read('probe','ticket','LATE'))"
                        % ([os.path.join(HERE, "lib")], relay.port, API)], capture_output=True, text=True, timeout=60, env=dict(os.environ))
    check("MARKER-LATE-FIVE" in p.stdout and not relay.has("MARKER-LATE-FIVE"), "a client that starts while the Role is sealed (it knows only the secret) opens its session, writes and reads back; its text is NOT on the wire")

    # a client that does not name the Role, and one that names it and holds another secret
    env = dict(os.environ); env.pop("RIBBIT_CHANNEL_ROLE")
    p = subprocess.run([sys.executable, "-c", "import sys; sys.path[:0]=%r; import ribbit\ntry:\n    ribbit.Memory('127.0.0.1',%d,%r); print('OPENED')\nexcept ribbit.RibbitError as e: print('REFUSED')"
                        % ([os.path.join(HERE, "lib")], port, API)], capture_output=True, text=True, timeout=60, env=env)
    check("REFUSED" in p.stdout and "OPENED" not in p.stdout, "a client that does not name the Role (a plain session) is not taken by the RAM host")
    os.makedirs(T + "/other")
    with open(T + "/other/" + ROLE, "wb") as f:
        f.write(_secrets.token_bytes(32))
    env = dict(os.environ, FROGNET_CHANNEL_SECRETS=T + "/other")
    p = subprocess.run([sys.executable, "-c", "import sys; sys.path[:0]=%r; import ribbit\ntry:\n    m=ribbit.Memory('127.0.0.1',%d,%r); m.write(%r,'probe','X',{'a':1}); print('OPENED', m.read(%r,'probe','X'))\nexcept ribbit.RibbitError as e: print('REFUSED')"
                        % ([os.path.join(HERE, "lib")], port, API, ROLE, ROLE)], capture_output=True, text=True, timeout=60, env=env)
    check("OPENED" not in p.stdout, "a client that names the Role and holds another secret does not get a session while the Role is sealed")

    s4 = dict(s3); s4.pop("number"); s4.pop("protection"); s4.pop("check")
    set_to(s4, s3, "not sealed")
    check(through("MARKER-UNSEALED-SIX") and not relay.has("MARKER-UNSEALED-SIX"), "the setting says not sealed (that is for the Role's traffic on the SystemRam's wire): a write on the RAM's own socket goes through, is read back, and its text is still NOT on the wire")
    said = open(T + "/host.log").read()
    check(not any(str(n) in said for n in (3141592653589793238, 2718281828459045235, 1618033988749894848)), "the RAM host's log names no key number")
finally:
    host.terminate()
    try: host.wait(5)
    except subprocess.TimeoutExpired: host.kill()

if os.environ.get("WIRE"):
    b = bytes(relay.sent); i = b.find(b"probe")
    print("WIRE", len(b), b[:160], "...", b[max(0, i - 80):i + 200] if i >= 0 else "no 'probe' on the wire")
print("RESULT %s (%d failed)   the RAM host's log: %s" % ("PASS" if not fails else "FAIL", len(fails), T + "/host.log"))
sys.exit(1 if fails else 0)
