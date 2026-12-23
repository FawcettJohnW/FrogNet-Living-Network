#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
################################################################
"""test_fdf_app.py -- [APP_SERVICES_V1] fdf-app as the design has it (the doc "FrogNet SystemRam, FrogNetHost Admin and
App Services -- Design", 2026-11-04, sections 5, 7 and 9) and the roles on api.php ([ROLES_ON_API_V1], 2026-11-07),
with four machines a, b, c, d, each with its own fdf-app serve and its own .1 (127.0.N.1). Two role hosts, 127.0.0.2
and 127.0.0.3: this tree's api.php on port 80, each on its own MariaDB database; the node's own .1 serves held_fire.php
where they fire the held reads. The hosts file (as every node's election writes it) names databasehost-control and the
SystemRam; the AppRams are services (fdf-ram, served by fdf-app on their ports); the AppHost lines are
the real election's (core/app_hosts.py), run here as the tunnel daemon runs it: on a held read on each fdf-app family
and on a membership change. One app, openeoc, RAMs general and hospitals; c has the most memory, b the next, a the
least, d the most and no app.

  1  the first install (a, the Admin's line): ONE configuration tuple, (fdf-app, config, openeoc), in
     databasehost-control, signed, with a port in 20000..65535 for every RAM; nothing else of the app there
  2  b and c install it from that tuple (the admin password checked against its check value); d never offers it.
     databasehost-control still holds exactly the one tuple: no machine writes a copy of its own
  3  each machine's capability tuple per AppRam in the SystemRam; the password nowhere in a tuple
  4  the election: openeocHost.frognet and hospitalsHost.openeoc name c; c serves each on its configured port
  5  c's service stopped (its machine still there): it withdrew its capability tuples; both on b
  6  c back: both on c again
  7  the Admin's configuration (a new Team RAM alpha with its own port, a new user): adopted by a, b and c (their
     answers in the SystemRam); alpha served on its port
  8  a configuration under the wrong admin password: refused by every machine; nothing changes
  9  the port of general changed in the configuration: its AppHost restarts it on the new port; the old one closed
 10  the app's selection (-mem_total_kb): every AppRam on a
 11  hospitals' lead places it here on b (its own configuration tuple): hospitalsHost.openeoc names b; a place by a
     user who is not its lead is no place; placed on databasehost: the selection again
 12  databasehost-control and the SystemRam move (the hosts file names the other role host): the merge writes the
     configuration tuples into the new databasehost-control as signed; each machine announces its capability tuples
     there; the AppHosts the same
 13  install with no databasehost-control named: nothing installed
Needs: root (port 80, /run/frognet/held), MariaDB with root access by socket, php with mysqli and curl, and fdf-ram
and ram in BUILD_STATIC_DIR (tools/build.sh, tools/build_static_clients.sh).
usage: tools/test_fdf_app.py [BUILD_STATIC_DIR]
"""
import re
import hashlib, hmac, json, os, shutil, socket, subprocess, sys, tempfile, threading, time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, "build", "static")
F = os.path.join(H, "..", "fdf")
FN = os.path.join(H, "..", "..", "..", "..", "frognet_semantic")
sys.path.insert(0, os.path.join(F, "lib", "python"))
sys.path.insert(0, FN)
os.environ["FROGNET_CORE"] = os.path.normpath(os.path.join(FN, "core"))
sys.path.insert(0, os.environ["FROGNET_CORE"])
os.environ["FDF_CAPABILITY_S"] = "2"
import tempfile as _tf
os.environ["FROGNET_CHANNEL_SECRETS"] = _tf.mkdtemp(prefix="fdf-app-secrets-")
os.environ.setdefault("FROGNET_PYTHON", sys.executable)
os.environ.setdefault("FROGNET_CORE", os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "..", "frognet_semantic", "core")))      # [A_MACHINE_REASSERTS_ITS_CAPABILITY_EVERY_MINUTE_V1] a minute, in this test
import fdfram  # noqa: E402
import admin_signature  # noqa: E402  [ONLY_THE_ADMINISTRATOR_SIGNS_V1]

FAILS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)

def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

T = tempfile.mkdtemp(prefix="fdf-app-")
# [THE_RAM_HOST_IS_GIVEN_THE_SETTING_THE_ADMIN_WROTE_V1] On a node the hosts file IS /etc/hosts: the core's programs (the
# Admin's channel command fdf-app runs) look a memory's name up through it. This rig's hosts file is its own, so the
# command is run by an interpreter that looks a name up in FDF_HOSTS first, as the node's resolver does in /etc/hosts.
_py = T + "/python-with-the-rigs-hosts"
open(_py, "w").write("""#!%s
import os, runpy, socket, sys
_real = socket.getaddrinfo
def _in_the_hosts_file(host, *a, **k):
    try:
        for line in open(os.environ["FDF_HOSTS"]):
            p = line.split("#", 1)[0].split()
            if len(p) > 1 and str(host).lower() in [x.lower() for x in p[1:]]:
                host = p[0]; break
    except (OSError, KeyError):
        pass
    return _real(host, *a, **k)
socket.getaddrinfo = _in_the_hosts_file
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
""" % sys.executable)
os.chmod(_py, 0o755)
os.environ["FROGNET_PYTHON"] = _py
open(T + "/fnid", "w").write("fnid-rig-0001\n")                  # a node has /etc/fnid: the secret file is kept under it
os.environ["FROGNET_GUID_FILE"] = T + "/fnid"
os.environ["FROGNET_ROLES_DIR"] = T + "/roles.d"                   # [A_ROLES_PORT_RIDES_THE_WIRE_V1] this rig's own, not the machine's
os.makedirs(T + "/bin")
for b in ("fdf-ram", "ram"): shutil.copy(os.path.join(B, b), T + "/bin/")
procs = []
os.environ["FDF_PY"] = os.path.join(F, "lib", "python")
from core import app_hosts  # noqa: E402
WWW = os.path.normpath(os.path.join(FN, "..", "..", "var", "www", "html"))
PW = "fatest" + str(os.getpid())
def serve_www(ip, files, db=None):
    """php -S on ip:80 serving `files` from this tree's var/www/html; api.php on its own database `db`"""
    d = os.path.join(T, "www-" + ip)
    os.makedirs(d)
    for f in files:
        shutil.copy(os.path.join(WWW, f), d)
    if db:
        cfg = (open(os.path.join(WWW, "config.php")).read().replace("__FROGNET_DB_PASS__", PW)
               .replace("define('DB_NAME', 'FrogNet');", "define('DB_NAME', '%s');" % db)
               .replace("define('DB_USER', 'FrogUser');", "define('DB_USER', 'FaTestUser');"))
        open(os.path.join(d, "config.php"), "w").write(cfg)
        sql = ("DROP DATABASE IF EXISTS %s; CREATE DATABASE %s;" % (db, db) +
               "".join("CREATE USER IF NOT EXISTS 'FaTestUser'@'%s' IDENTIFIED BY '%s'; ALTER USER 'FaTestUser'@'%s' IDENTIFIED BY '%s'; "
                       "GRANT ALL ON %s.* TO 'FaTestUser'@'%s';" % (h, PW, h, PW, db, h) for h in ("localhost", "127.0.0.1")))
        subprocess.run(["mysql", "-e", sql], check=True)
        for f in ("Create_Database.sql", "schema_fixups.sql"):
            subprocess.run("sed 's/`FrogNet`/`%s`/g; s/^USE FrogNet;/USE %s;/' %s | mysql" % (db, db, os.path.join(WWW, f)), shell=True,
                           check=True, stdout=subprocess.DEVNULL)
    procs.append(subprocess.Popen(["php", "-S", "%s:80" % ip, "-t", d], env=dict(os.environ, PHP_CLI_SERVER_WORKERS="8"),
                                  stdout=subprocess.DEVNULL, stderr=open(T + "/php-%s.log" % ip, "w")))
    for _ in range(100):
        try: socket.create_connection((ip, 80), 0.2).close(); return
        except OSError: time.sleep(0.05)
for ip in ("127.0.0.2", "127.0.0.3"):
    subprocess.run(["ip", "addr", "add", ip + "/8", "dev", "lo"], capture_output=True)
# this node's own .1 on its LAN (a veth pair: its FrogNet address, as frognet_tuples.my_ip finds it -- not lo)
if subprocess.run(["ip", "-o", "addr", "show", "fnt0"], capture_output=True, text=True).stdout.find("10.99.99.1/") < 0:
    subprocess.run(["ip", "link", "add", "fnt0", "type", "veth", "peer", "name", "fnt0p"], capture_output=True)
    subprocess.run(["ip", "addr", "add", "10.99.99.1/24", "dev", "fnt0"], capture_output=True)
    for d in ("fnt0p", "fnt0"): subprocess.run(["ip", "link", "set", d, "up"], capture_output=True)
serve_www("127.0.0.2", ["api.php", "config.php"], db="fatest_a")       # the role hosts
serve_www("127.0.0.3", ["api.php", "config.php"], db="fatest_b")
# [THE_RAM_HOST_IS_GIVEN_THE_SETTING_THE_ADMIN_WROTE_V1] (6 Dec 2026) every node serves api.php on its own .1, and a Role's
# memory is the api.php of the machine its host name points at: the Role's setting is written and read there. Until
# this the rig's four machines served none, so the Admin's write of a setting had nowhere to go and 20d was fed a
# tuple written by hand.
for _n, _i in sorted({"a": 1, "b": 2, "c": 3, "d": 4}.items()):
    subprocess.run(["ip", "addr", "add", "127.0.%d.1/8" % _i, "dev", "lo"], capture_output=True)
    serve_www("127.0.%d.1" % _i, ["api.php", "config.php"], db="fatest_m" + _n)
import frognet_tuples  # noqa: E402
# [THE_FIRE_RIDES_THE_HOLDERS_CONNECTION_V1] (22 Nov 2026) a role host's api.php hands each fire to its node's daemon, which
# puts it on the holder's connection. Every holder here is on this one machine, so this process is that daemon's
# intake: a fire is handed straight to the holder's socket (held_fire.deliver_here). Before the merge of 1 Dec 2026
# this scaffolding served held_fire.php, which api.php no longer calls.
import held_fire
held_fire.start_intake(lambda: {frognet_tuples.my_ip()})
R = {ip: fdfram.RoleRam(ip) for ip in ("127.0.0.2", "127.0.0.3")}

# ---- the hosts file every node's election writes, and the election (the tunnel daemon's two app-tuple reads)
HOSTS = T + "/etc/hosts"; os.makedirs(T + "/etc")
MEM = {"a": 1_000_000, "b": 4_000_000, "c": 8_000_000, "d": 16_000_000}
IDX = {"a": 1, "b": 2, "c": 3, "d": 4}
world = {"control": "127.0.0.2", "system": "127.0.0.2", "nodes": set("abcd"), "apps": {}}
lock = threading.Lock()
def elect(why=""):
    with lock:
        base = ["127.0.0.1 localhost"] + ["127.0.%d.1 FrogNetHost.node-%s" % (IDX[n], n) for n in sorted(world["nodes"])] + \
               ["%s databasehost_control.frognet" % world["control"], "%s databasehost.frognet" % world["system"]]
        try:
            was = [l.rstrip("\n") for l in open(HOSTS)]
        except OSError:
            was = []
        if app_hosts.ip_of(was, "databasehost_control.frognet") not in ("", world["control"]):
            for n, d in world["apps"].items():          # [CONFIG_WRITTEN_AGAIN_BY_THE_MERGE_V1] each node's merge, from its copies
                app_hosts.APPS = d; app_hosts.write_configs_again(world["control"], logger=lambda m: open(T + "/elect.log", "a").write(m + "\n"))
        etc = app_hosts.commit(base, hosts_path=HOSTS, logger=lambda m: open(T + "/elect.log", "a").write("%s: %s\n" % (why, m)))
        text = "\n".join(etc) + "\n"
        if text != "\n".join(was) + "\n":
            open(HOSTS + ".tmp", "w").write(text); os.replace(HOSTS + ".tmp", HOSTS)
def watch(name):
    """the tunnel daemon's two app-tuple reads: held at the role's api.php; the election on every change"""
    at, had = None, None
    while True:
        ip = world["control"] if name == "control" else world["system"]
        rm = R[ip]
        try:
            cs = rm.read("fdf-app", "", "", after=-1 if ip != at else 0, wait_s=0 if ip != at else 5)
            now = sorted((c["id"], c["writer"], json.dumps(c["bag"], sort_keys=True)) for c in cs)
            if ip != at or now != had:
                elect("app tuples (%s)" % name)
            at, had = ip, now
        except fdfram.RamError:
            time.sleep(0.2)
elect("start")
for n in ("control", "system"): threading.Thread(target=watch, args=(n,), daemon=True).start()

members = {}
def env_of(n):
    return dict(os.environ, FDF_HOSTS=HOSTS, FDF_FACTS=T + "/%s/facts.json" % n, FDF_VAR=T + "/" + n, FDF_APPS=T + "/%s/apps" % n,
                FDF_BIN=T + "/bin", FDF_APP_RESTART="true")
for n in "abcd":
    d = T + "/" + n; os.makedirs(d + "/apps")
    json.dump({"name": "node-" + n, "guid": "guid-" + n, "role": "node", "addrs": [{"ip": "127.0.%d.1" % IDX[n], "kind": "own"}],
               "capability": dict({"mem_total_kb": MEM[n], "cores": 4}, **({"gpu": 1} if n == "b" else {}))}, open(d + "/facts.json", "w"))
    world["apps"][n] = d + "/apps"
fa = os.path.join(F, "bin", "fdf-app")
def run(n, *a):
    p = subprocess.run([sys.executable, fa] + list(a), env=env_of(n), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    return p.returncode, (p.stdout + p.stderr).strip()
def serve(n, app="openeoc", key=None):
    members[key or n] = subprocess.Popen([sys.executable, fa, "serve", app], env=env_of(n), stdout=open(T + "/%s/app.log" % n, "a"), stderr=subprocess.STDOUT)   # [EACH_APP_ITS_OWN_SERVICE_V1] the service of one app
def stop(n):
    p = members.pop(n); p.terminate(); p.wait()
def live(rm, v, pre=""):
    return [c for c in rm.read("fdf-app", v) if not c.get("gone") and c.get("bag") and c["instance"].startswith(pre)]
def hosts():
    try: return {l.split()[1]: l.split()[0] for l in open(HOSTS) if len(l.split()) >= 2}
    except OSError: return {}
def answers(hp):
    # [EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] an app's RAM host is under its Role's channel and answers nothing
    # plain: it is asked on a session under the Role whose secret this rig's machines hold, whichever Role's RAM it is
    for role in sorted(os.listdir(os.environ["FROGNET_CHANNEL_SECRETS"])) if os.path.isdir(os.environ["FROGNET_CHANNEL_SECRETS"]) else []:
        try:
            if fdfram.Ram(hp, role=role).version(timeout=2): return True
        except Exception: pass
    try: return bool(fdfram.Ram(hp).version(timeout=2))
    except Exception: return False
def wait_for(pred, limit=15.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        v = pred()
        if v: return v, time.monotonic() - t0
        time.sleep(0.02)
    return None, limit
def ctl(): return R[world["control"]]
def sysr(): return R[world["system"]]
def cfg_now():
    b = [c["bag"] for c in live(ctl(), "config") if c["instance"] == "openeoc"]
    return (json.loads(b[0]["config"]), b[0]) if b else (None, None)
def on(want):
    """every AppRam named on the node it should be, answering on its configured port"""
    def f():
        c, _ = cfg_now(); h = hosts()
        if not c: return None
        got = {r: "%s:%s" % (h.get(app_hosts.host_name("openeoc", r), ""), c["ports"][r]) for r in want}
        return got if all(got[r].startswith("127.0.%d.1:" % IDX[want[r]]) and answers(got[r]) for r in want) else None
    return f
def admin_send(pw, cfg, seq):
    salt = hashlib.sha256(b"fdf-app-admin:openeoc:boss").digest()[:16]
    k = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200000)
    text = json.dumps(cfg, sort_keys=True)
    _, bag = cfg_now()
    ctl().write("fdf-app", "config", "openeoc", {"config": text, "seq": seq, "user": "boss", "admin": bag["admin"], "at": int(time.time()),
                                                    "sig": admin_signature.sign(k, "config", "openeoc", seq, text)})
    return k
def applied(seq, ok=True):
    a = [c["bag"] for c in live(sysr(), "applied", "openeoc.")]
    return a if len(a) == 3 and all(x["seq"] == seq and bool(x["ok"]) == ok for x in a) else None

try:
    rc, out = run("a", "config", "openeoc", "general,hospitals", "--login", "--role", "hospitals", "--role", "command:default",
                  "--user", "pat:beds-2026=hospitals", "--user", "kim:kim-2026=command", "--admin", "boss:adm-2026")
    cf = live(ctl(), "config")
    c0, b0 = cfg_now()
    check(rc == 0 and [x["instance"] for x in cf] == ["openeoc"] and c0 and all(20000 <= c0["ports"][r] <= 65535 for r in ("general", "hospitals"))
          and admin_signature.verified(b0["admin"]["public"], "config", "openeoc", b0["seq"], b0["config"], b0["sig"]) and set(b0["admin"]) == {"user", "salt", "n", "public"} and "mac" not in b0 and not live(ctl(), "can") and not live(ctl(), "applied"),
          "1 the first install: one configuration tuple in databasehost-control %s, signed, ports %s; nothing else of the app there: %s"
          % ([x["instance"] for x in cf], c0 and c0["ports"], out.splitlines()[-1:]))
    rcs = [run(n, "install", "openeoc", "--admin", "boss:adm-2026") for n in "bc"]
    bad = run("d", "install", "openeoc", "--admin", "boss:wrong")
    check(all(r[0] == 0 for r in rcs) and bad[0] != 0 and not os.listdir(T + "/d/apps") and [x["instance"] for x in live(ctl(), "config")] == ["openeoc"]
          and all(json.load(open(T + "/%s/apps/openeoc.json" % n))["ports"] == c0["ports"] for n in "bc"),
          "2 b and c installed from the tuple; a wrong admin password on d installs nothing (%s); databasehost-control still holds one tuple"
          % bad[1].splitlines()[-1:])
    for n in "abcd": serve(n)
    cans, _ = wait_for(lambda: (lambda x: x if len(x) == 6 else None)(sorted(c["instance"] for c in live(sysr(), "can", "openeoc."))))
    alltext = json.dumps([c["bag"] for c in live(ctl(), "config") + live(sysr(), "can")])
    check(bool(cans) and "beds-2026" not in alltext and "adm-2026" not in alltext,
          "3 the capability tuples in the SystemRam, one per machine per AppRam: %s; no password in any tuple" % cans)
    m, dt = wait_for(on({"general": "c", "hospitals": "c"}))
    check(m is not None and not [l for l in open(T + "/d/app.log") if "serving" in l],
          "4 the election: openeocHost.frognet and hospitalsHost.openeoc on c, served on their ports (%.0f ms): %s" % (dt * 1000, m))

    stop("c"); t0 = time.monotonic()
    m, dt = wait_for(on({"general": "b", "hospitals": "b"}))
    gone = not [c for c in live(sysr(), "can") if c["instance"].endswith(".guid-c")]
    check(m is not None and gone, "5 c's service stopped: it withdrew its capability tuples (%s); both on b %.0f ms after: %s" % (gone, dt * 1000, m))
    serve("c")
    m, dt = wait_for(on({"general": "c", "hospitals": "c"}))
    check(m is not None, "6 c back: both on c %.0f ms after: %s" % (dt * 1000, m))

    c1, _ = cfg_now()
    vs = os.urandom(16)
    new = dict(c1, rams=["general", "hospitals", "alpha"], ports=dict(c1["ports"], alpha=c1["ports"]["general"] + 1 if c1["ports"]["general"] < 65535 else 20001),
               roles=dict(c1["roles"], alpha={"default": True, "category": "Teams"}),
               users=dict(c1["users"], ann={"role": "alpha", "verifier": {"kdf": "pbkdf2-sha256", "n": 200000, "salt": vs.hex(),
                                                                          "hash": hashlib.pbkdf2_hmac("sha256", b"ann-2026", vs, 200000).hex()}, "lead": False}))
    seq = int(time.time() * 1000) + 1000
    k = admin_send("adm-2026", new, seq)
    ap, dt = wait_for(lambda: applied(seq), 15)
    m, _ = wait_for(on({"general": "c", "hospitals": "c", "alpha": "c"}))
    check(ap is not None and m is not None and all("ann" in json.load(open(T + "/%s/apps/openeoc.json" % n))["users"] for n in "abc")
          and k.hex() not in json.dumps([c["bag"] for c in live(ctl(), "config")]),
          "7 the Admin's configuration adopted by a, b and c in %.0f ms (%s); alpha served on its port %s" % (dt * 1000, [(x["member"], x["ok"]) for x in ap or []], m and m.get("alpha")))
    admin_send("not-the-password", dict(new, users={}), seq + 1)
    bad, _ = wait_for(lambda: applied(seq + 1, ok=False), 15)
    check(bad is not None and all("signature" in x["why"] for x in bad) and all(json.load(open(T + "/%s/apps/openeoc.json" % n))["seq"] == seq for n in "abc"),
          "8 a configuration under the wrong admin password refused by every machine (%s); nothing changed" % ([x["why"][:40] for x in bad or []][:1]))

    oldp = new["ports"]["general"]; newp = 20000 + (oldp - 20000 + 77) % 45000
    new2 = dict(new, ports=dict(new["ports"], general=newp))
    admin_send("adm-2026", new2, seq + 2)
    m, dt = wait_for(lambda: (lambda w: w if w and w.get("general", "").endswith(":%d" % newp) else None)(on({"general": "c", "hospitals": "c", "alpha": "c"})()), 15)
    check(m is not None and not answers("127.0.3.1:%d" % oldp), "9 general's port changed %d -> %d: c serves it on the new one %.0f ms after, the old one closed" % (oldp, newp, dt * 1000))

    new3 = dict(new2, select={"*": {"need": [], "rank": ["-mem_total_kb"]}})
    admin_send("adm-2026", new3, seq + 3)
    m, dt = wait_for(on({"general": "a", "hospitals": "a", "alpha": "a"}), 20)
    check(m is not None, "10 the app's selection -mem_total_kb: every AppRam on a %.0f ms after: %s" % (dt * 1000, m))

    lead = dict(new3, users=dict(new3["users"], pat=dict(new3["users"]["pat"], lead=True)))
    admin_send("adm-2026", lead, seq + 4); wait_for(lambda: applied(seq + 4), 15)
    def place(user, at, guid=""):
        ctl().write("fdf-app", "config", "openeoc.hospitals", {"at": at, "guid": guid, "user": user, "role": "hospitals", "seq": int(time.time() * 1000), "from": "test"})
    place("pat", "here", "guid-b")
    m, dt = wait_for(on({"general": "a", "hospitals": "b"}), 15)
    place("kim", "here", "guid-c")
    m1, _ = wait_for(on({"general": "a", "hospitals": "a"}), 15)
    place("pat", "here", "guid-b"); wait_for(on({"general": "a", "hospitals": "b"}), 15)
    place("pat", "databasehost")
    m2, dt2 = wait_for(on({"general": "a", "hospitals": "a"}), 15)
    check(m is not None and m1 is not None and m2 is not None,
          "11 pat placed hospitals here on b: hospitalsHost.openeoc on b %.0f ms after; a place by kim (not its lead) is no place: the selection (a), not c: %s; "
          "pat placed it on databasehost: the selection again (a) %.0f ms after" % (dt * 1000, bool(m1), dt2 * 1000))

    _, before = cfg_now()
    world["control"] = world["system"] = "127.0.0.3"; t0 = time.monotonic(); elect("split")
    got, dt = wait_for(lambda: (lambda b: b if b and b[0]["bag"]["seq"] == before["seq"] and b[0]["bag"]["sig"] == before["sig"] else None)
                       ([c for c in live(R["127.0.0.3"], "config") if c["instance"] == "openeoc"]), 15)
    cn, _ = wait_for(lambda: (lambda x: x if len(x) == 9 else None)(sorted(c["instance"] for c in live(R["127.0.0.3"], "can", "openeoc."))), 15)
    m, _ = wait_for(on({"general": "a", "hospitals": "a", "alpha": "a"}), 15)
    check(bool(got) and bool(cn) and m is not None,
          "12 databasehost-control and the SystemRam moved: the configuration tuple written into the new one by the merge, as signed (%.0f ms); "
          "%d capability tuples announced there; the AppHosts the same: %s" % (dt * 1000, len(cn or []), m))

    os.makedirs(T + "/e/apps")
    json.dump({"name": "node-e", "guid": "guid-e", "addrs": [{"ip": "127.0.5.1", "kind": "own"}]}, open(T + "/e/facts.json", "w"))
    open(T + "/nohosts", "w").write("127.0.0.1 localhost\n")
    p = subprocess.run([sys.executable, fa, "install", "openeoc", "--admin", "boss:adm-2026"], env=dict(env_of("e"), FDF_HOSTS=T + "/nohosts"),
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    check(p.returncode != 0 and not os.listdir(T + "/e/apps") and "databasehost-control" in p.stdout,
          "13 install with no databasehost-control named: nothing installed (%s)" % p.stdout.strip().splitlines()[-1:])

    # [A_MACHINE_REASSERTS_ITS_CAPABILITY_EVERY_MINUTE_V1] each machine's fdf-app writes its capability tuples again every
    # fdfram.CAPABILITY_S (60; 2 in this test), as they are. A machine whose program has stopped (SIGSTOP: its sockets
    # stay up, as a locked-up machine's do) stops writing, and fdfram.machines_now says it is not up; continued, it is.
    def of(app, v): return {c["instance"]: c["bag"] for c in live(sysr(), v, app + ".")}
    import signal as _sig
    P = fdfram.CAPABILITY_S
    victim = sorted(k for k in members if "/" not in k and [i for i in of("openeoc", "can") if i.endswith(".guid-" + k)])[-1]; vg = "guid-" + victim   # an installed machine
    st0, _ = wait_for(lambda: (lambda m: m if len(m) >= 2 and vg in m and all(v["up"] for v in m.values()) else None)(fdfram.machines_now(sysr())), 20)
    w0 = (st0 or {}).get(vg, {}).get("written", 0); bag0 = of("openeoc", "can")
    st1, _ = wait_for(lambda: (lambda m: m if m.get(vg, {}).get("written", 0) > w0 else None)(fdfram.machines_now(sysr())), 3 * P + 2)
    members[victim].send_signal(_sig.SIGSTOP)
    down, down_s = wait_for(lambda: (lambda m: m if vg in m and not m[vg]["up"] and any(v["up"] for v in m.values()) else None)(fdfram.machines_now(sysr())), 6 * P + 4)
    members[victim].send_signal(_sig.SIGCONT)
    back, _ = wait_for(lambda: (lambda m: m if m.get(vg, {}).get("up") else None)(fdfram.machines_now(sysr())), 4 * P + 4)
    check(bool(st0) and bool(st1) and bool(down) and bool(back) and of("openeoc", "can") == bag0,
          "14b a machine writes its capability again every %g s (60 on a node), as it is: %d machines up; %s's written time renewed with what it holds "
          "unchanged; its program stopped with its sockets left up, it is not up %.0f s later (%s s behind the newest), the others still up; "
          "continued, it is up again (%s)" % (P, len(st0 or {}), victim, down_s, (down or {}).get(vg, {}).get("age_s"), bool(back)))

    # [EACH_APP_ITS_OWN_SERVICE_V1] a second app on machine a, under its own service: it starts, stops and starts again,
    # and nothing of openeoc's on that machine changes -- not its RAMs' processes, not its tuples
    serving0, can0 = of("openeoc", "serving"), of("openeoc", "can")
    rc, out = run("a", "config", "second", "general", "--admin", "boss:adm-2026")
    serve("a", "second", key="a/second")
    up, _ = wait_for(lambda: of("second", "serving") or None, 15)
    mine = {k: v for k, v in of("second", "can").items() if k.endswith(".guid-a")}
    stop("a/second")
    gone, _ = wait_for(lambda: (not of("second", "serving") and not [k for k in of("second", "can") if k.endswith(".guid-a")]) or None, 15)
    serve("a", "second", key="a/second")
    again, _ = wait_for(lambda: of("second", "serving") or None, 15)
    serving1, can1 = of("openeoc", "serving"), of("openeoc", "can")
    check(rc == 0 and bool(up) and bool(mine) and bool(gone) and bool(again) and serving0 and serving1 == serving0 and can1 == can0,
          "14 each app its own service: a second app on a started (%s), stopped (its own tuples withdrawn: %s) and started again; openeoc's %d "
          "RAM(s) on that machine kept their processes (%s) and its %d capability tuples were not touched"
          % (sorted((up or {}).values(), key=str)[:1], bool(gone), len(serving0), sorted(b.get("pid") for b in serving1.values()) == sorted(b.get("pid") for b in serving0.values()), len(can0)))

    # [A_ROLE_SAYS_WHAT_IT_IS_V1][INSTALL_CUSTOMIZE_RUN_V1] a Role that says what it is (role.json): the same one command on
    # every machine. Its first install is given the admin and nothing else; its API, a handler module and a program are
    # placed; its own install step runs once for each build; its own settings are in the signed configuration.
    RH = T + "/role-home"; os.makedirs(RH + "/www"); os.makedirs(RH + "/mod")
    open(RH + "/VERSION", "w").write("thirdrole 1.0\n")
    open(RH + "/www/third_api.php", "w").write("<?php echo 'third';\n")
    open(RH + "/mod/third_handler.py", "w").write("NAME = 'third'\n")
    open(RH + "/third-tool", "w").write("#!/bin/sh\necho third-tool\n")
    open(RH + "/step.sh", "w").write("#!/bin/sh\necho \"step for $ROLE in $ROLE_HOME\" >> \"$ROLE_HOME/steps.$(basename \"$FDF_VAR\")\"\nexit ${THIRD_STEP_RC:-0}\n")
    os.chmod(RH + "/step.sh", 0o755)
    os.makedirs(T + "/roles/third")
    json.dump({"role": "third", "name": "Third Role", "home": RH, "rams": {"general": {}}, "api": ["www/third_api.php"],
               "handlers": ["mod/third_handler.py"], "bin": ["third-tool"], "install": "step.sh",
               "configuration": {"partition": "fail"}, "settings": {"colour": "green", "limit": 5},
               "questions": [{"key": "limit", "ask": "Limit", "default": 7}]}, open(T + "/roles/third/role.json", "w"))
    def renv(n, **more):
        return dict(env_of(n), FDF_ROLES=T + "/roles", FDF_WWW=T + "/%s/www" % n, FDF_HANDLERS=T + "/%s/handlers" % n, FDF_BIN=T + "/%s/bin" % n, **more)
    def rrun(n, *a_, **more):
        p = subprocess.run([sys.executable, fa] + list(a_), env=renv(n, **more), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        return p.returncode, (p.stdout + p.stderr).strip()
    rc0, out0 = rrun("a", "install", "third")                                  # no admin, no terminal: nothing
    none_yet = not live(ctl(), "config", "third") and not os.path.exists(T + "/a/apps/third.json")
    rcf, outf = rrun("d", "install", "third", "--admin", "boss:adm-2026", THIRD_STEP_RC="3")   # its install step fails: nothing
    failed = rcf == 3 and not live(ctl(), "config", "third") and not os.path.exists(T + "/d/apps/third.json")
    rc1, out1 = rrun("a", "install", "third", "--admin", "boss:adm-2026")     # the first install: the admin and nothing else
    tup = [c for c in live(ctl(), "config", "third")]
    text = json.loads(tup[0]["bag"]["config"]) if tup else {}
    placed_a = all(os.path.isfile(T + "/a/" + x) for x in ("www/third_api.php", "handlers/third_handler.py", "bin/third-tool")) and os.access(T + "/a/bin/third-tool", os.X_OK)
    rc2, out2 = rrun("b", "install", "third", "--admin", "boss:adm-2026")     # the same command on another machine: it adopts
    rc3, out3 = rrun("b", "install", "third", "--admin", "boss:adm-2026")     # and again: its install step is not run twice
    steps_b = open(RH + "/steps.b").read().count("step for third")
    rcw, outw = rrun("c", "install", "third", "--admin", "boss:wrong")
    check(rc0 != 0 and none_yet and "--admin" in out0 and failed and "status 3" in outf
          and rc1 == 0 and len(tup) == 1 and tup[0]["bag"].get("sig") and text.get("rams") == ["general"] and text.get("partition") == "fail"
          and text.get("role") == {"colour": "green", "limit": 7} and "adm-2026" not in json.dumps(tup) and placed_a
          and rc2 == 0 and os.path.isfile(T + "/b/www/third_api.php") and json.load(open(T + "/b/apps/third.json")).get("role") == {"colour": "green", "limit": 7}
          and steps_b == 1 and rcw != 0 and not os.path.exists(T + "/c/apps/third.json") and len(live(ctl(), "config", "third")) == 1,
          "15 a Role that says what it is: with no admin given nothing is installed (%s); its install step failing installs nothing (rc %d); the first "
          "install, given the admin and nothing else, wrote its one signed configuration (RAMs %s, partition %s, its own settings %s) and placed its "
          "API, handler module and program (%s); the same command on b adopted it and ran the step once in two installs (%d); a wrong admin "
          "password on c installed nothing" % (out0.splitlines()[-1:], rcf, text.get("rams"), text.get("partition"), text.get("role"), placed_a, steps_b))

    # [A_MACHINE_SAYS_WHAT_IT_HOLDS_NOW_V1] c is installed under another admin password (its own copy made by hand, as a
    # node installed before the password was changed): its service says it refused. Given the admin's password with
    # `fdf-app install`, its service starts again and its answer in the SystemRam is the adoption, not the old refusal.
    cmine = json.load(open(T + "/b/apps/third.json")); cmine["seq"] = 0
    cmine["admin"] = dict(cmine["admin"], public=admin_signature.public_key(hashlib.pbkdf2_hmac("sha256", b"another", hashlib.sha256(b"fdf-app-admin:third:boss").digest()[:16], 200000)))
    cmine.pop("signed", None); json.dump(cmine, open(T + "/c/apps/third.json", "w"))
    def c_answer():
        return next((x["bag"] for x in live(sysr(), "applied", "third.") if x["bag"].get("guid") == "guid-c"), None)
    members["c/third"] = subprocess.Popen([sys.executable, fa, "serve", "third"], env=dict(renv("c"), FDF_BIN=T + "/bin"), stdout=open(T + "/c/third.log", "a"), stderr=subprocess.STDOUT)
    refused_c, _ = wait_for(lambda: (lambda b: b if b and not b["ok"] else None)(c_answer()), 15)
    stop("c/third")
    rcc, outc = rrun("c", "install", "third", "--admin", "boss:adm-2026")
    members["c/third"] = subprocess.Popen([sys.executable, fa, "serve", "third"], env=dict(renv("c"), FDF_BIN=T + "/bin"), stdout=open(T + "/c/third.log", "a"), stderr=subprocess.STDOUT)
    adopted_c, _ = wait_for(lambda: (lambda b: b if b and b["ok"] else None)(c_answer()), 15)
    stop("c/third"); os.remove(T + "/c/apps/third.json")
    check(bool(refused_c) and "not that of the administrator" in refused_c["why"] and rcc == 0 and bool(adopted_c) and adopted_c["seq"] == refused_c["seq"],
          "15b a machine that refused a configuration (%s...) and is then given the admin's password says it adopted that same configuration: its "
          "refusal is not what the Admin app is shown any more" % (refused_c or {}).get("why", "")[:60])

    # the Role served, and what `fdf-app status` says of it
    for n in "ab":
        members[n + "/third"] = subprocess.Popen([sys.executable, fa, "serve", "third"], env=dict(renv(n), FDF_BIN=T + "/bin"), stdout=open(T + "/%s/third.log" % n, "a"), stderr=subprocess.STDOUT)
    upt, _ = wait_for(lambda: of("third", "serving") or None, 15)
    rcs, outs = rrun("a", "status", "third")
    check(bool(upt) and rcs == 0 and "Third Role 1.0;" in outs and "general is served at: 127.0." in outs and re.search(r'BUILD_TAG = "([^"]+)"', open(fa).read()).group(1) in outs,
          "16 the Role is served (%s) and fdf-app status says this machine's builds, its configuration and where its RAM is: %s"
          % (sorted((upt or {}).values(), key=str)[:1], outs.splitlines()[:3]))

    # [THE_ADMIN_CHANGES_THE_RAM_HOST_V1] the Admin names the machine that serves the Role's RAM, then gives it back
    def third_now():
        b = [c["bag"] for c in live(ctl(), "config") if c["instance"] == "third"]
        return json.loads(b[0]["config"]), b[0]
    def third_send(change):
        cfg, bag = third_now(); cfg.update(change); cfg = {k: v for k, v in cfg.items() if v not in ({}, None)}
        k = hashlib.pbkdf2_hmac("sha256", b"adm-2026", hashlib.sha256(b"fdf-app-admin:third:boss").digest()[:16], 200000)
        text = json.dumps(cfg, sort_keys=True); seq = int(time.time() * 1000)
        ctl().write("fdf-app", "config", "third", {"config": text, "seq": seq, "user": "boss", "admin": bag["admin"], "at": int(time.time()),
                                                  "sig": admin_signature.sign(k, "config", "third", seq, text)})
    def third_at(n):
        def f():
            c, _ = third_now(); at = "%s:%s" % (hosts().get(app_hosts.host_name("third", "general"), ""), c["ports"]["general"])
            return at if at.startswith("127.0.%d.1:" % IDX[n]) and answers(at) else None
        return f
    before, _ = wait_for(third_at("b"), 15)
    t0 = time.time(); third_send({"placed": {"general": "guid-a"}, "select": {"general": {"need": [], "rank": ["placed_here", "mem_total_kb", "cores"]}}})
    moved, _ = wait_for(third_at("a"), 20); took = (time.time() - t0) * 1000
    kept = third_now()[0]
    third_send({"placed": {}, "select": {}})
    back, _ = wait_for(third_at("b"), 20)
    check(bool(before) and bool(moved) and bool(back) and kept.get("role") == {"colour": "green", "limit": 7} and "placed" not in third_now()[0],
          "17 the Admin changed the RAM host: the Role's RAM was on b by the calculation (%s); the Admin named a and it is served on a %d ms after (%s), "
          "the Role's own settings kept; given back to the calculation it is on b again (%s)" % (before, took, moved, back))

    # [A_COMMAND_NAMES_THE_RAM_HOST_V1] the same from a console: fdf-app place (John, 1 Dec 2026: "What is the command?")
    rcp0, outp0 = rrun("c", "place", "third", "general", "127.0.%d.1" % IDX["a"], "--admin", "boss:wrong")
    rcp1, outp1 = rrun("c", "place", "third", "general", "nobody", "--admin", "boss:adm-2026")
    t0 = time.time(); rcp2, outp2 = rrun("c", "place", "third", "general", "127.0.%d.1" % IDX["a"], "--admin", "boss:adm-2026")
    moved2, _ = wait_for(third_at("a"), 20); took2 = (time.time() - t0) * 1000
    kept2 = third_now()[0]
    rcp3, outp3 = rrun("c", "place", "third", "general", "127.0.%d.1" % IDX["a"], "--admin", "boss:adm-2026")
    rcp4, outp4 = rrun("b", "place", "third", "general", "-", "--admin", "boss:adm-2026")
    back2, _ = wait_for(third_at("b"), 20)
    check(rcp0 == 2 and rcp1 == 2 and "The machines that offer it:" in outp1 and rcp2 == 0 and bool(moved2) and kept2.get("placed") == {"general": "guid-a"}
          and kept2.get("role") == {"colour": "green", "limit": 7} and kept2["select"]["general"]["rank"][0] == "placed_here"
          and rcp3 == 0 and "already named" in outp3 and rcp4 == 0 and bool(back2) and "placed" not in third_now()[0]
          and "placed_here" not in third_now()[0]["select"]["general"]["rank"],
          "17b the same from a console (fdf-app place): a wrong password and a machine that does not offer the RAM change nothing (the ones that do are "
          "listed); a named by its address from c, and the RAM is served on a %d ms after (%s), the Role's own settings kept; named again, nothing "
          "changed; given back to the calculation from b, it is on b again (%s) | %s" % (took2, moved2, back2, (outp2.splitlines() or [""])[-1][:160]))

    # [ROLE_ADMIN_BASE_V1] the Admin app's real core (RoleAdminCore, through RoleDriver) at the real door (/dc/ram.php),
    # with WorldShepherd as the Role: its own role.json, its own RAM host (worldshepherd-ram, platform 0.75)
    SRC2 = os.path.normpath(os.path.join(H, "..", ".."))                     # opt/fdf/src
    WS = os.path.normpath(os.path.join(SRC2, "..", "..", "frognet_semantic", "ribbit", "examples", "worldshepherd"))
    CP = os.pathsep.join([os.path.join(SRC2, "frognet-ram-java", "build", "frognet-ram.jar"), os.path.join(SRC2, "role-admin", "build", "core"), os.path.join(SRC2, "role-admin", "build", "test")])
    if not (os.path.isfile(os.path.join(WS, "bin", "worldshepherd-ram")) and os.path.isdir(os.path.join(SRC2, "role-admin", "build", "test"))):
        check(False, "18 the Admin app's core: worldshepherd-ram or role-admin/build is not built (role-admin/build.sh; make in examples/worldshepherd)")
    else:
        rj = json.load(open(os.path.join(WS, "role.json"))); rj.pop("pack")
        if os.environ.get("WS_AS_UNPACKED"):
            # WS_AS_UNPACKED=1: the node tarball unpacked at / on this machine (cd / && tar xzf ...): its fdf-app, its
            # role.json, its RAM host and its own install step, as a node has them. Each "machine" keeps its own FDF_VAR.
            wfa, wbin, wroles = "/opt/fdf/bin/fdf-app", "/opt/fdf/bin", "/opt/fdf/roles"
            wpy = {"FDF_PY": "/opt/fdf/lib/python"}
            from_what = "the node tarball unpacked at /, its own install step run on each machine"
        else:
            shutil.copy(os.path.join(WS, "bin", "worldshepherd-ram"), T + "/bin/")
            rj.pop("install"); rj["home"] = WS
            os.makedirs(T + "/roles/worldshepherd"); json.dump(rj, open(T + "/roles/worldshepherd/role.json", "w"))
            wfa, wbin, wroles, wpy = fa, T + "/bin", T + "/roles", {}
            from_what = "this tree"
        def wenv(n): return dict(env_of(n), FDF_ROLES=wroles, FDF_BIN=wbin, FDF_WWW=T + "/%s/www" % n, FDF_HANDLERS=T + "/%s/handlers" % n, **wpy)
        outs = []; stepped = 0
        for n in "abc":
            q = subprocess.run([sys.executable, wfa, "install", "worldshepherd", "--admin", "brandon:ws-2026", "--secret-phrase", "four frogs on one lily pad"], env=wenv(n), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
            outs.append(q.returncode); stepped += "SARA and the session library load" in q.stdout
            members[n + "/ws"] = subprocess.Popen([sys.executable, wfa, "serve", "worldshepherd"], env=wenv(n), stdout=open(T + "/%s/ws.log" % n, "a"), stderr=subprocess.STDOUT)
        if os.environ.get("WS_AS_UNPACKED"): outs.append("install step run on %d of 3" % stepped)
        def ws_at(n):
            def f():
                b = [c["bag"] for c in live(ctl(), "config") if c["instance"] == "worldshepherd"]
                if not b: return None
                at = "%s:%s" % (hosts().get(app_hosts.host_name("worldshepherd", "general"), ""), json.loads(b[0]["config"])["ports"]["general"])
                if not at.startswith("127.0.%d.1:" % IDX[n]): return None
                try: socket.create_connection((at.split(":")[0], int(at.split(":")[1])), 1).close(); return at
                except OSError: return None
            return f
        first, _ = wait_for(ws_at("c"), 20)
        os.makedirs(T + "/door/www/dc"); shutil.copy(os.path.join(F, "www", "dc", "ram.php"), T + "/door/www/dc/ram.php")
        json.dump({"apps": []}, open(T + "/door/www/dc/apps.json", "w"))
        open(T + "/door/fdf.env", "w").write("export RINA_RAM=127.0.0.1:1 FDF_BIN=%s FDF_VAR=%s FDF_HOSTS=%s FDF_FACTS=%s FROGNET_CORE=%s FDF_PY=%s\n"
                                             % (T + "/bin", T + "/a", HOSTS, T + "/door/facts.json", os.environ.get("FROGNET_CORE", ""), os.environ["FDF_PY"]))
        # the door's node, as fdf-facts says it: its own FrogNet address is this machine's (where its writes come from)
        json.dump({"name": "node-a", "guid": "guid-a", "role": "node", "addrs": [{"ip": frognet_tuples.my_ip(), "kind": "own"}]}, open(T + "/door/facts.json", "w"))
        DOOR = "127.0.0.1:%d" % free()
        procs.append(subprocess.Popen(["php", "-S", DOOR, "-t", T + "/door/www"], stdout=open(T + "/door.log", "w"), stderr=subprocess.STDOUT, env=dict(os.environ, PHP_CLI_SERVER_WORKERS="8")))
        time.sleep(0.7)
        drv = subprocess.Popen(["java", "-cp", CP, "RoleDriver"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(T + "/driver.log", "w"), text=True)
        procs.append(drv); evs = []
        def pump():
            for l in drv.stdout:
                try: evs.append(json.loads(l))
                except ValueError: pass
        threading.Thread(target=pump, daemon=True).start()
        def tell(**m): drv.stdin.write(json.dumps(m) + "\n"); drv.stdin.flush()
        def ev(kind, pred=lambda e: True, since=0): return next((e for e in evs[since:] if e.get("ev") == kind and pred(e)), None)
        tell(op="connect", door=DOOR, role="worldshepherd", user="brandon", password="wrong")
        refused, _ = wait_for(lambda: ev("error", lambda e: "not worldshepherd's admin" in e["text"]), 15)
        tell(op="connect", door=DOOR, role="worldshepherd", user="brandon", password="ws-2026")
        st, _ = wait_for(lambda: ev("state"), 20)
        said = json.dumps(evs)
        check(outs[:3] == [0, 0, 0] and (len(outs) == 3 or outs[3].startswith("install step run on 3")) and bool(first) and bool(refused) and bool(st) and ev("connected") and len(st["machines"]) == 3
              and st["current"].get("hosts") == {"general": "worldshepherd-ram"} and st["current"]["admin"] == {"user": "brandon"}
              and "ws-2026" not in said and '"key"' not in said and '"salt"' not in said and '"check"' not in said,
              "18 the Admin app's core at the door, WorldShepherd (" + from_what + ") installed on a, b, c by the one command (%s), served on c (%s): a wrong password is refused on this "
              "device; the admin is connected and shown the configuration (RAM host %s) and %d machines; no password, key, salt or check value in any line it says"
              % (outs, first, (st or {}).get("current", {}).get("hosts"), len((st or {}).get("machines", []))))

        # the stats: the RAM host's own cell, held, with WorldShepherd's own numbers; then tickets issued
        s0, _ = wait_for(lambda: ev("stats", lambda e: e.get("cells")), 20)
        cell0 = list((s0 or {}).get("cells", {}).values())[:1]
        # WorldShepherd's own calls, made by a SARA's store on its own session (SARA=DIR: Brandon Ray Davis's Sara_pro
        # checkout, which the store's results are; it is not in this tree)
        SARA = os.environ.get("SARA", "")
        q = subprocess.run([os.environ.get("SARA_PYTHON") or sys.executable, "-c", "import sys, time\nfrom ribbit_claim_store import RibbitClaimStore\ns = RibbitClaimStore(sys.argv[1], 'sara')\n"
                            "won = 0\nfor i in range(5):\n    s.register(ticket_id='A%d' % i, ticket_sha256='s%d' % i, expires_at=time.time() + 600)\n"
                            "    won += s.claim(ticket_id='A%d' % i, ticket_sha256='s%d' % i, now=time.time()).ok\nprint('WON', won)", first],
                           env=dict(os.environ, PYTHONPATH=os.pathsep.join([SARA, WS, os.path.join(WS, "lib"), os.path.join(WS, "harness"), os.environ["FDF_PY"]]),
                                    WORLDSHEPHERD_LIB=os.path.join(WS, "lib")), capture_output=True, text=True, timeout=60)
        won = 5 if "WON 5" in q.stdout else (q.stdout + q.stderr).strip().splitlines()[-1:]
        s1, _ = wait_for(lambda: ev("stats", lambda e: any(c.get("tickets_consumed") == 5 for c in e.get("cells", {}).values())), 20)
        check(won == 5 and bool(cell0) and str(cell0[0].get("platform")).startswith("ribbit-platform ") and cell0[0].get("tickets_issued") == 0 and bool(s1) and s1["at"] == first,
              "19 the stats the Admin is shown are the RAM host's own cell, held: at connect %s; after 5 tickets issued and claimed, with nothing asked of the host: %s"
              % ({k: cell0[0].get(k) for k in ("platform", "sessions", "tickets_issued")} if cell0 else None,
                 {k: v for c in (s1 or {}).get("cells", {}).values() for k, v in c.items() if k in ("operations", "tickets_issued", "tickets_consumed", "sessions")}))

        # Change RAM host from the Admin app: c serves it by the calculation; the Admin names a; then gives it back
        n0 = len(evs); t0 = time.time(); tell(op="changeRamHost", ram="general", guid="guid-a")
        on_a, _ = wait_for(ws_at("a"), 25); took = (time.time() - t0) * 1000
        s2, _ = wait_for(lambda: ev("stats", lambda e: e.get("at") == on_a and e.get("cells"), n0), 25)
        cfg_a = json.loads([c["bag"] for c in live(ctl(), "config") if c["instance"] == "worldshepherd"][0]["config"])
        ok3, _ = wait_for(lambda: len([x for x in live(sysr(), "applied", "worldshepherd.") if x["bag"].get("ok")]) == 3 or None, 15)
        tell(op="changeRamHost", ram="general", guid="")
        on_c, _ = wait_for(ws_at("c"), 25)
        cfg_c = json.loads([c["bag"] for c in live(ctl(), "config") if c["instance"] == "worldshepherd"][0]["config"])
        tell(op="set", partition="fail", settings={"note": "set by the Admin"})
        setd, _ = wait_for(lambda: (lambda c: c if c.get("partition") == "fail" and c.get("role") == {"note": "set by the Admin"} else None)(
            json.loads([c["bag"] for c in live(ctl(), "config") if c["instance"] == "worldshepherd"][0]["config"])), 15)
        check(bool(on_a) and bool(s2) and cfg_a.get("placed") == {"general": "guid-a"} and cfg_a.get("hosts") == {"general": "worldshepherd-ram"} and bool(ok3)
              and bool(on_c) and "placed" not in cfg_c and not cfg_c.get("select") and bool(setd) and setd.get("hosts") == {"general": "worldshepherd-ram"},
              "20 Change RAM host in the Admin app: named a, served on a %d ms after (%s), every machine adopted it, the stats followed to the new host and the RAM "
              "host program kept in the configuration; given back, on c again (%s); a setting of the master configuration and one of the Role's own changed (%s, %s)"
              % (took, on_a, on_c, (setd or {}).get("partition"), (setd or {}).get("role"))
              + "".join("; the core said: " + e["text"][:300] for e in evs[n0:] if e.get("ev") == "error")
              + ("" if s2 and ok3 else "; NOT SEEN: %s%s; stats events since: %s" % ("" if s2 else "the stats at the new host ", "" if ok3 else "three machines' answers ",
                 [(e.get("at"), len(e.get("cells") or {})) for e in evs[n0:] if e.get("ev") == "stats"])))

        # [THE_ADMIN_APP_SETS_THE_CHANNEL_V1] the channel from the Admin app: the protocol, then sealed with a cipher, then a new
        # key. Each is one configuration every machine adopts; the serving machine runs the core's own command and
        # says in its answer whether it was done. What the app refuses itself: both kinds at once, a key unsealed.
        def cfg_now(): return json.loads([c["bag"] for c in live(ctl(), "config") if c["instance"] == "worldshepherd"][0]["config"])
        def channel_answer(seq): return next((x["bag"]["channel"] for x in live(sysr(), "applied", "worldshepherd.") if x["bag"].get("channel") and x["bag"].get("seq") == seq), None)
        def seq_now(): return int([c["bag"] for c in live(ctl(), "config") if c["instance"] == "worldshepherd"][0]["seq"])
        n1 = len(evs)
        tell(op="channel", protocol="chorus", sealed=True)
        both, _ = wait_for(lambda: ev("error", lambda e: "not changed together" in e["text"], n1), 10)
        tell(op="channel", newKey=True)
        unsealed, _ = wait_for(lambda: ev("error", lambda e: "is not sealed" in e["text"], n1), 10)
        tell(op="channel", protocol="chorus")
        c1, _ = wait_for(lambda: (lambda c: c if (c.get("channel") or {}).get("protocol") == "chorus" else None)(cfg_now()), 15)
        a1, _ = wait_for(lambda: channel_answer(seq_now()), 150)
        tell(op="channel", sealed=True, cipher="chacha20-poly1305")
        c2, _ = wait_for(lambda: (lambda c: c if (c.get("channel") or {}).get("sealed") else None)(cfg_now()), 15)
        a2, _ = wait_for(lambda: channel_answer(seq_now()), 150)
        # [THE_RAM_HOST_IS_GIVEN_THE_SETTING_THE_ADMIN_WROTE_V1] (for 20d) Until 6 Dec 2026 a setting was written here by hand at
        # (channel, setting.worldshepherd) in the ControlRam, the name fdf-app read, "because in this rig nothing carries
        # core/channel_admin.py's write there". Nothing carries it there on a node either: that was the fault. The
        # setting 20d looks for is now the one the Admin app's own changes above left in the Role's memory.
        tell(op="channel", newKey=True)
        c3, _ = wait_for(lambda: (lambda c: c if (c.get("channel") or {}).get("new_key") else None)(cfg_now()), 15)
        a3, _ = wait_for(lambda: channel_answer(seq_now()), 150)
        answers = json.dumps([a1, a2, a3])
        # [A_ROLES_SECRET_IS_A_PHRASE_V1] the Role's secret on the machine is the one made from the phrase given at install
        # (fdf-app install ... --secret-phrase): nothing made it from the admin key, the phrase is in no file of the
        # rig and in no tuple, and neither is anything made from it but the secret itself.
        sp = os.path.join(os.environ["FROGNET_CHANNEL_SECRETS"], "worldshepherd")
        right = os.path.exists(sp) and (os.stat(sp).st_mode & 0o777) == 0o600
        r_ph = subprocess.run([os.environ["FROGNET_PYTHON"], os.path.join(os.environ["FROGNET_CORE"], "channel_admin.py"), "phrase", "worldshepherd"],
                              input="four frogs on one lily pad\n", capture_output=True, text=True, timeout=120)
        r_other = subprocess.run([os.environ["FROGNET_PYTHON"], os.path.join(os.environ["FROGNET_CORE"], "channel_admin.py"), "phrase", "worldshepherd"],
                                 input="some other phrase\n", capture_output=True, text=True, timeout=120)
        everything = json.dumps([c for c in live(ctl(), "") + live(sysr(), "")], default=str) + "".join(
            open(os.path.join(dp, f), errors="replace").read() for dp, _d, fs in os.walk(T) for f in fs if f.endswith((".log", ".json")))
        check(right and "Nothing was changed" in r_ph.stdout and ("already holds" in r_ph.stdout or "moved forward" in r_ph.stdout) and r_other.returncode == 2
              and "four frogs" not in everything and "fdf-channel-secret" not in everything,
              "20c the Role's secret is on the machine, mode 600, made from the phrase given at its install; the same phrase typed again changes nothing (%s), another phrase is refused; "
              "the phrase is in no log, file or tuple of this rig" % r_ph.stdout.strip().splitlines()[-1][:90])
        # [A_ROLES_PORT_RIDES_THE_WIRE_V1] (6 Dec 2026) The channel the Admin app set is the Role's setting in the Role's own
        # memory, where the wire's ends read it (core/channel_setting.py); the Role's RAM manager is not given it and
        # seals nothing itself: it takes plain connections on its own machine, and another machine reaches it over the
        # wire (simulation/role_port_tier.py runs that between machines). Until 6 Dec this check looked for the setting
        # in the RAM manager's own log.
        def setting_now():
            r = subprocess.run([os.environ["FROGNET_PYTHON"], os.path.join(os.environ["FROGNET_CORE"], "channel_admin.py"), "setting", "worldshepherd"],
                               env=env_of("c"), capture_output=True, text=True, timeout=120)
            for l in r.stdout.splitlines():
                if l.startswith('{"setting"'):
                    v = json.loads(l).get("setting") or {}
                    return v if v.get("driver") == "chorus" and v.get("protection") == "chacha20-poly1305" and v.get("number") else None
            return None
        took, _ = wait_for(setting_now, 30)
        logs = "".join(open(os.path.join(T, n, "app-worldshepherd-general.log"), errors="replace").read() for n in "abcd" if os.path.exists(os.path.join(T, n, "app-worldshepherd-general.log")))
        check(bool(took) and "[role-channel]" not in logs,
              "20d the channel set in the Admin app is the Role's setting in the Role's own memory (%s, sealed with %s, step %s); the Role's RAM manager names no Role and seals nothing itself"
              % ((took or {}).get("driver"), (took or {}).get("protection"), (took or {}).get("step")))
        check(bool(both) and bool(unsealed) and bool(c1) and bool(c2) and (c2 or {}).get("channel", {}).get("cipher") == "chacha20-poly1305" and bool(c3) and bool(a1) and bool(a2) and bool(a3)
              and '"number"' not in answers and '"check"' not in answers,
              "20b the channel from the Admin app: a protocol and an encryption together, and a new key for an unsealed Role, are refused by the app; then the protocol (%s), sealed with a cipher (%s), a new key "
              "(asked with a number that is not the key): each a configuration every machine adopts, and the serving machine's answer to each: %s | %s | %s. No number or check value is in an answer"
              % ((c1 or {}).get("channel"), {k: v for k, v in (c2 or {}).get("channel", {}).items() if k != "new_key"}, (a1 or {}).get("why"), (a2 or {}).get("why"), (a3 or {}).get("why")))

        # [ROLE_ADMIN_BASE_V1] the Admin app's real page in a browser, with WorldShepherd's own splash and layer, on the
        # same core (RoleDevHost): what the admin sees and clicks
        from playwright.sync_api import sync_playwright
        UI = T + "/ui"; shutil.copytree(os.path.join(SRC2, "role-admin", "ui"), UI)
        for f_ in ("role.js", "splash.svg"): shutil.copy(os.path.join(WS, "admin", f_), UI)
        HP = free(); SHOTS = os.environ.get("SHOTS", "")
        init = {"door": DOOR, "role": "worldshepherd", "name": "WorldShepherd", "lockRole": True, "build": "role-admin", "user": "brandon",
                "splash": dict(rj["installer"]["splash"], picture="splash.svg")}
        procs.append(subprocess.Popen(["java", "-cp", CP, "RoleDevHost", UI, str(HP), json.dumps(init)], stdout=open(T + "/devhost.log", "w"), stderr=subprocess.STDOUT))
        time.sleep(1.5)
        with sync_playwright() as pw:
            br = pw.chromium.launch(); pg = br.new_context(viewport={"width": 1280, "height": 1000}).new_page()
            pg.goto("http://127.0.0.1:%d/" % HP)
            splash = pg.evaluate("document.querySelector('#splash img') && document.querySelector('#splash img').getAttribute('src')")
            if SHOTS: pg.evaluate("document.querySelector('#splash').classList.remove('gone')"); pg.screenshot(path=os.path.join(SHOTS, "worldshepherd-admin-1-splash.png")); pg.evaluate("document.querySelector('#splash').classList.add('gone')")
            pg.wait_for_selector("#connect:not([hidden])", timeout=8000)
            title0 = pg.title(); role_asked = pg.is_visible("#roleRow")
            pg.fill("[name=password]", "nope"); pg.click("#connect button")
            pg.wait_for_function("/not worldshepherd's admin/.test(document.querySelector('#cstatus').textContent)", timeout=15000)
            pg.fill("[name=password]", "ws-2026"); pg.click("#connect button")
            pg.wait_for_selector("#app:not([hidden])", timeout=15000)
            pg.wait_for_function("document.querySelectorAll('#machines tr').length === 4 && document.querySelector('[data-stat=tickets_issued]')", timeout=20000)
            # [FOUR_TABS_V1] General is shown first; the others' panels are there, hidden, until their tab is chosen. The
            # fourth tab carries the Role's name and holds what the Role declares: its settings, its numbers, its panels.
            tabs = pg.evaluate("[...document.querySelectorAll('#tabs button')].map(b => b.textContent)")
            shown = lambda: pg.evaluate("[...document.querySelectorAll('section:not([hidden]) h2')].map(h => h.textContent)")
            in_tab = {"General": shown()}
            for t_ in ("Channel and RAM", "Metrics", "Role"):
                pg.click("#tabs button[data-tab='%s']" % t_); in_tab[t_] = shown()
            if SHOTS: pg.screenshot(path=os.path.join(SHOTS, "worldshepherd-admin-7-the-roles-own-tab.png"), full_page=True)
            own_shown = pg.evaluate("[...document.querySelectorAll('#own [data-own]')].map(i => i.dataset.own)")
            platform_on_metrics = pg.evaluate("(() => { const m = [...document.querySelectorAll('section')].find(s => s.querySelector('h2').textContent === 'Stats'); return [...m.querySelectorAll('[data-stat]')].map(e => e.dataset.stat) })()")
            issued = pg.inner_text("[data-stat=tickets_issued]"); heads = pg.evaluate("[...document.querySelectorAll('section h2')].map(h => h.textContent)")
            tickets = pg.inner_text("#tickets")
            # [A_TEST_SAYS_WHAT_IT_IS_DOING_V1] a SARA says what it is doing in its own cell; the Metrics tab shows it, asking nothing
            os.environ.pop("RIBBIT_CHANNEL_ROLE", None); sys.path[:0] = [os.path.join(WS, "lib")]; import ribbit   # [A_ROLES_PORT_RIDES_THE_WIRE_V1] a plain session to the manager, as every client's is
            at_now, _ = wait_for(lambda: next((w for w in (ws_at(n)() for n in "abc") if w), None), 15)
            ms_ = ribbit.Memory(at_now.split(":")[0], int(at_now.split(":")[1]), fdfram.API)
            ms_.write_landed("worldshepherd", "sara", "tester-0123456789ab", {"doing": "registering: 5 of 10 tickets", "own": 0, "at": time.time()})
            # [A_PANEL_IS_REDRAWN_ONLY_WHEN_IT_CHANGED_V1] the RAM host panel's dropdown is the same element after other panels were drawn again
            pg.evaluate("document.querySelector('[id^=host-]').__same = 1")
            pg.wait_for_function("document.querySelector('#participants') && /registering: 5 of 10 tickets/.test(document.querySelector('#participants').textContent)", timeout=20000)
            ms_.write_landed("worldshepherd", "sara", "tester-0123456789ab", {"doing": "registering: 9 of 10 tickets", "own": 0, "at": time.time()})
            pg.wait_for_function("/registering: 9 of 10 tickets/.test(document.querySelector('#participants').textContent)", timeout=20000)
            dropdown_kept = pg.evaluate("document.querySelector('[id^=host-]').__same === 1")
            doing_shown = pg.inner_text("#participants"); pg.click("#tabs button[data-tab='Metrics']"); nodes_shown = pg.evaluate("[...document.querySelectorAll('section')].find(s => s.querySelector('h2').textContent === 'Nodes').innerText")
            pg.click("[data-act=export]"); exported = json.loads(pg.input_value("#exported"))
            if SHOTS: pg.screenshot(path=os.path.join(SHOTS, "worldshepherd-admin-6-metrics-tab.png"), full_page=True)
            pg.click("#tabs button[data-tab='General']")
            if SHOTS: pg.screenshot(path=os.path.join(SHOTS, "worldshepherd-admin-2-connected.png"), full_page=True)
            pg.click("#tabs button[data-tab='Channel and RAM']")
            pg.select_option("#host-general", "guid-b"); pg.click("[data-act=host]")
            pg.wait_for_function("/the admin: node-b/.test(document.querySelector('#ramhost').textContent) && /node-b 127\\.0\\.2\\.1/.test(document.querySelector('#ramhost').textContent)", timeout=25000)
            pg.wait_for_function("document.querySelector('[data-stat=tickets_issued]') && document.querySelector('[data-stat=tickets_issued]').textContent === '0'", timeout=20000)
            moved_txt = pg.inner_text("#ramhost")
            if SHOTS: pg.screenshot(path=os.path.join(SHOTS, "worldshepherd-admin-3-ram-host-changed.png"), full_page=True)
            pg.select_option("#host-general", ""); pg.click("[data-act=host]")
            pg.wait_for_function("/the calculation/.test(document.querySelector('#ramhost td:nth-child(3)').textContent) && /node-c/.test(document.querySelector('#ramhost').textContent)", timeout=25000)
            # [WHEN_NO_READER_V1] the Tuple families panel: the family WorldShepherd's definition names, as its RAM host
            # says it was given it; the admin chooses 'Error if none available' and applies it
            pg.click("#tabs button[data-tab='Channel and RAM']")
            FAM = '[data-family="worldshepherd.available"]'
            in_force = "(() => { const r = [...document.querySelectorAll('#families tr')].find(r => /worldshepherd\\.available/.test(r.textContent)); const e = r && r.querySelector('select'); return e && /%s/.test(r.cells[3].textContent) && !r.cells[3].querySelector('.wait') && { value: e.value, options: [...e.options].map(o => o.textContent), text: r.textContent } })()"
            fam = pg.wait_for_function(in_force % "Hold for first available", timeout=25000).json_value()
            fam0, fam_options, fam_text = fam["value"], fam["options"], fam["text"]
            if SHOTS: pg.screenshot(path=os.path.join(SHOTS, "worldshepherd-admin-4-tuple-families.png"), full_page=True)
            pg.select_option(FAM, "error"); pg.click("[data-act=families]")
            t_f = time.time(); pg.wait_for_function(in_force % "Error if none available", timeout=25000); fam_ms = int(1000 * (time.time() - t_f))
            if SHOTS: pg.screenshot(path=os.path.join(SHOTS, "worldshepherd-admin-5-family-set-to-error.png"), full_page=True)
            br.close()
        check(splash == "splash.svg" and title0 == "WorldShepherd -- Admin" and not role_asked and heads == ["Role", "Machines", "RAM host", "Administrator", "Channel", "Tuple families", "Nodes", "Stats", "Settings", "Numbers", "Export", "Participants", "Tickets"]
              and tabs == ["General", "Channel and RAM", "Metrics", "WorldShepherd"] and in_tab["General"] == ["Role", "Machines", "Administrator"] and in_tab["Channel and RAM"] == ["RAM host", "Channel", "Tuple families"]
              and in_tab["Metrics"] == ["Nodes", "Stats", "Export"] and in_tab["Role"][-3:] == ["Numbers", "Participants", "Tickets"]
              and set(platform_on_metrics) == {"sessions", "sessions_ever", "operations", "writes", "writes_refused"}
              and "tester" in doing_shown and "node-a" in nodes_shown and dropdown_kept and "tester-0123456789ab" in exported.get("said", {}).get("sara", {})
              and exported.get("role") == "worldshepherd" and exported.get("configuration") and "general" in exported.get("stats", {}) and "password" not in json.dumps(exported).lower()
              and "Authorized (consumed), once each" in tickets and "node-b" in moved_txt,
              "21 the Admin app's page: WorldShepherd's own splash, the window named %s, opened on its Role with no Role asked; a wrong password refused; connected: "
              "four tabs, the fourth named for the Role, each with its panels (%s); a SARA's own cell saying what it is doing is shown as it is written, and the RAM host dropdown is not replaced when it is; the Nodes panel names each machine; "
              " the export names the Role, its configuration and the stats and no credential; "
              "the panels %s, tickets issued shown as %s from the held stats; Change RAM host to node-b on the screen, the memory there is a new one (tickets "
              "issued 0), then back to the calculation (node-c)" % (title0, in_tab, heads, issued))
        # what the admin chose is what the memory does: with no claimant holding a read on the tickets, creating one fails
        os.environ.pop("RIBBIT_CHANNEL_ROLE", None); sys.path[:0] = [os.path.join(WS, "lib")]; import ribbit   # [A_ROLES_PORT_RIDES_THE_WIRE_V1] a plain session to the manager, as every client's is
        at_c, _ = wait_for(ws_at("c"), 15)
        cfg_f = json.loads([c["bag"] for c in live(ctl(), "config") if c["instance"] == "worldshepherd"][0]["config"])
        def create(t, m):
            try: return json.dumps(m.call("POST", fdfram.API + "?op=issue", json.dumps({"who": "the-test", "ticket": t, "sha": "sha-" + t, "exp": time.time() + 600, "n": 1})))
            except ribbit.RibbitError as e: return str(e)
        mw = ribbit.Memory(at_c.split(":")[0], int(at_c.split(":")[1]), fdfram.API)
        none_reads = create("fam-1", mw)
        mr = ribbit.Memory(at_c.split(":")[0], int(at_c.split(":")[1]), fdfram.API); st_r = mr.standing("worldshepherd", "available"); time.sleep(0.3)
        one_reads = create("fam-2", mw); given = [c["instance"] for c in st_r.cells(5)]
        st_r.suspend(); suspended = create("fam-3", mw)
        check(fam0 == "hold" and fam_options == ["No action", "Hold for first available", "Drop if none available", "Error if none available"] and "Tickets are available" in fam_text
              and (cfg_f.get("role") or {}).get("families") == {"worldshepherd.available": "error", "worldshepherd.job": "hold"} and (cfg_f.get("role") or {}).get("note") == "set by the Admin"
              and "ENOREADER" in none_reads and '"ok": true' in one_reads and given == ["tickets"] and "ENOREADER" in suspended,
              "22 Tuple families in the Admin app: worldshepherd.available shown as its definition names it (%s), the four choices %s; 'Error if none available' "
              "chosen and applied: in force at the RAM host %d ms after, the Role's other settings kept (%s); with no read on the tickets a ticket is not created (%s); "
              "with a standing read it is, and the read is given it (%s); with that read suspended it is not (%s)"
              % (fam0, fam_options, fam_ms, cfg_f.get("role"), none_reads[-90:], given, suspended[-40:]))
    # [THE_COMMUNICATOR_IS_A_ROLE_V1] 25: the Communicator installed as a Role by the one command on three machines; its
    # memory and media server are started by its Role's service on the machine that is the SystemRam's (John, 27 Nov
    # 2026: "The communicator RAM host should be set to the same machine that the databasehost is"), on the ports its
    # apps use; a feed publishes a call there and a viewer joins it and receives picture and sound.
    CM = os.path.normpath(os.path.join(SRC2, "..", "..", "frognet_semantic", "ribbit", "examples", "communicator"))
    if not all(os.path.exists(os.path.join(CM, "build", x)) for x in ("comms-ram", "comms-media", "comms-feed", "libcomms_tuples.so")):
        print("NOT RUN  25 the Communicator as a Role: its programs are not built here (%s/build)" % CM)
    else:
        cmj = json.load(open(os.path.join(CM, "role.json"))); cmj.pop("pack"); cmj["home"] = CM
        os.makedirs(T + "/roles/communicator"); json.dump(cmj, open(T + "/roles/communicator/role.json", "w"))
        for x in ("comms-ram", "comms-media"): shutil.copy(os.path.join(CM, "build", x), T + "/bin/" + x)
        shutil.copy(os.path.join(CM, "node", "communicator-host"), T + "/bin/communicator-host")
        sys_here = "127.0.%d.1" % IDX["b"]        # this rig's SystemRam is on an address of its own: b stands for its machine
        def cmenv(n): return dict(env_of(n), FDF_ROLES=T + "/roles", FDF_WWW=T + "/%s/www" % n, FDF_HANDLERS=T + "/%s/handlers" % n, FDF_BIN=T + "/bin", FDF_SYSTEMRAM_ADDR=sys_here)
        cm_rc = []
        for n in "abc":
            q = subprocess.run([sys.executable, fa, "install", "communicator", "--admin", "boss:cm-2026"], env=cmenv(n), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
            cm_rc.append(q.returncode)
            if q.returncode: print("   communicator install on %s: %s" % (n, " | ".join((q.stdout + q.stderr).strip().splitlines()[-4:])[:900]))
            members[n + "/cm"] = subprocess.Popen([sys.executable, fa, "serve", "communicator"], env=cmenv(n), stdout=open(T + "/%s/cm.log" % n, "a"), stderr=subprocess.STDOUT)
        sysram_at = sys_here
        def up(port):
            h = hosts().get(app_hosts.host_name("communicator", "general"), "")
            if not h: return None
            try: socket.create_connection((h, port), 1).close(); return h
            except OSError: return None
        h_ram, _ = wait_for(lambda: up(8800), 40); h_media, _ = wait_for(lambda: up(8994), 20)
        cm_cfg = [json.loads(c["bag"]["config"]) for c in live(ctl(), "config") if c["instance"] == "communicator"]
        got = {}
        if h_ram and h_media:
            feed = subprocess.Popen([os.path.join(CM, "build", "comms-feed"), "--ram", "%s:8800" % h_ram, "--media", "%s:8994" % h_media, "--name", "Chapel camera",
                                     "--synthetic", "320x180", "--tone", "440", "--channel", ""], stdout=open(T + "/cm-feed.log", "w"), stderr=subprocess.STDOUT)
            procs.append(feed)
            code = ("import sys, os, time, json\nsys.path.insert(0, %r)\nos.environ['FROGCOMMS_LIB'] = %r\n"
                    "from frogcomms.room import Room\nfrom frogcomms.call import Call\n"
                    "r = Room(%r, 8800, 'Donna'); o = None; end = time.time() + 25\n"
                    "while o is None and time.time() < end:\n    offs = r.offers(); o = offs[0] if offs else None; time.sleep(0.25)\n"
                    "out = {'offer': bool(o)}\n"
                    "if o:\n    c = Call(o.media_host, o.media_port, 'Donna', o.session); c.start(); time.sleep(6)\n"
                    "    out.update(media='%%s:%%d' %% (o.media_host, o.media_port), frames=c.stats.v_recv, blocks=c.stats.a_recv, decode_errors=c.stats.decode_errors)\n"
                    "print('@@' + json.dumps(out), flush=True); os._exit(0)" % (os.path.join(CM, "python"), os.path.join(CM, "build"), h_ram))
            q = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=90, env=dict(os.environ))
            got = next((json.loads(l[2:]) for l in q.stdout.splitlines() if l.startswith("@@")), {"error": (q.stdout + q.stderr)[-300:]})
            feed.terminate()
        check(cm_rc == [0, 0, 0] and bool(h_ram) and h_ram == h_media == sysram_at and cm_cfg and cm_cfg[0].get("ports", {}).get("general") == 8800
              and got.get("frames", 0) > 20 and got.get("blocks", 0) > 50 and got.get("decode_errors") == 0,
              "25 the Communicator, installed as a Role on a, b, c by the one command (%s): its memory (port 8800) and media server (port 8994) are served on %s, the SystemRam's machine (%s); "
              "a viewer joined the feed's call through them and received %s video frames and %s audio blocks in 6 s (%s)"
              % (cm_rc, h_ram, sysram_at, got.get("frames"), got.get("blocks"), got.get("media") or got))
        for n in "abc": stop(n + "/cm")
    # [THE_KART_IS_A_ROLE_V1] 26: the kart installed as a Role by the one command on three machines; its memory (the
    # platform's fdf-ram, port 8799) and the kart service beside it are started by its Role's service on the machine
    # the election names; a player's script finds the memory from the hosts file; the serving machine stopped, both
    # are on another machine and the player's script finds them there. It does not share the transport (John, 6 Dec
    # 2026: "Stays on its own port"): no port of it is defined for the wire.
    KT = os.path.join(SRC2, "fdf-source", "rinab", "kart")
    if not os.path.exists(os.path.join(KT, "libkartram.so")):
        print("NOT RUN  26 the kart as a Role: its memory library is not built here (%s/libkartram.so: kart/build_kartram.sh)" % KT)
    else:
        ktj = json.load(open(os.path.join(KT, "role.json"))); ktj.pop("pack"); ktj["home"] = KT
        os.makedirs(T + "/roles/kart"); json.dump(ktj, open(T + "/roles/kart/role.json", "w"))
        shutil.copy(os.path.join(KT, "node", "kart-host"), T + "/bin/kart-host")
        def ktenv(n): return dict(env_of(n), FDF_ROLES=T + "/roles", FDF_WWW=T + "/%s/www" % n, FDF_HANDLERS=T + "/%s/handlers" % n, FDF_BIN=T + "/bin",
                                  KART_HOME=KT, KART_VAR=T + "/%s" % n, FROGNET_ROLES_DIR=T + "/%s/roles.d" % n)
        kt_rc = []
        for n in "abc":
            q = subprocess.run([sys.executable, fa, "install", "kart", "--admin", "boss:kt-2026"], env=ktenv(n), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
            kt_rc.append(q.returncode)
            if q.returncode: print("   kart install on %s: %s" % (n, " | ".join((q.stdout + q.stderr).strip().splitlines()[-3:])[:600]))
            members[n + "/kt"] = subprocess.Popen([sys.executable, fa, "serve", "kart"], env=ktenv(n), stdout=open(T + "/%s/kt.log" % n, "a"), stderr=subprocess.STDOUT)
        def kt_at():
            h = hosts().get(app_hosts.host_name("kart", "general"), "")
            if not h: return None
            try: socket.create_connection((h, 8799), 1).close(); return h
            except OSError: return None
        def kt_service(h): return subprocess.run(["pgrep", "-f", "kart_service.py --memory %s:8799" % h], capture_output=True).returncode == 0
        def kt_play(n):
            q = subprocess.run(["bash", os.path.join(KT, "node", "kart-play")], env=dict(ktenv(n), KART_PLAY_DRY="1"), capture_output=True, text=True, timeout=30)
            return (q.stdout + q.stderr).strip().splitlines()[-1:] or [""]
        wait_for(lambda: len(live(sysr(), "can", "kart.general.")) == 3 or None, 30)
        k1, _ = wait_for(kt_at, 40); time.sleep(3.0); k1 = kt_at() or k1
        svc1, _ = wait_for(lambda: k1 and kt_service(k1) or None, 20)
        play1 = kt_play("a")[0]
        on = next((n for n in "abc" if k1 == "127.0.%d.1" % IDX[n]), None)
        if on: stop(on + "/kt")
        k2, _ = wait_for(lambda: (lambda x: x if x and x != k1 else None)(kt_at()), 60)
        svc2, _ = wait_for(lambda: k2 and kt_service(k2) or None, 20)
        play2 = kt_play("a" if on != "a" else "b")[0]
        on_wire = [f for n in "abc" for f in (os.listdir(T + "/%s/roles.d" % n) if os.path.isdir(T + "/%s/roles.d" % n) else []) if f.startswith("kart-")]
        tb = [n for n in "abc" if "Traceback" in open(T + "/%s/app-kart-general.log" % n, errors="replace").read()] if all(os.path.exists(T + "/%s/app-kart-general.log" % n) for n in "abc") else []
        check(kt_rc == [0, 0, 0] and bool(k1) and bool(svc1) and ("%s:8799" % k1) in play1 and bool(on) and bool(k2) and bool(svc2) and ("%s:8799" % k2) in play2 and not on_wire and not tb,
              "26 the kart, installed as a Role on a, b, c by the one command (%s): the kart memory on %s:8799 with the kart service beside it (%s); a player's script found it (%s); "
              "%s stopped: both on %s (%s) and the player's script found them there (%s); none of its ports is defined for the wire (%s)"
              % (kt_rc, k1, bool(svc1), play1[-60:], on, k2, bool(svc2), play2[-60:], on_wire or "none"))
        for n in "abc":
            if n != on: stop(n + "/kt")
    # [MQTT_IS_A_ROLE_V1] 27: MQTT (Mosquitto 2.1.2 over the memory, ribbit/examples/mqtt) installed as a Role by the
    # one command on three machines. Its Role's service starts the memory (mqtt-ram, port 8802) and the broker beside
    # it (port 1883) on the machine the election names and on no other (John, 7 Dec 2026, of a broker on every node:
    # "It shouldn't need that"). Mosquitto's own clients find the broker by the Role's name in the hosts file; a
    # message and a retained message pass. The serving machine stopped, both are on another machine and messages
    # pass there. Both ports are defined for the wire (the Role shares the transport).
    MQ = os.path.normpath(os.path.join(SRC2, "..", "..", "frognet_semantic", "ribbit", "examples", "mqtt"))
    MQB = os.path.join(MQ, "node", "x86_64")
    if not os.path.exists(os.path.join(MQB, "mosquitto")):
        print("NOT RUN  27 MQTT as a Role: its node programs are not built here (%s: tools/build_node.sh x86_64)" % MQB)
    else:
        mqj = json.load(open(os.path.join(MQ, "role.json"))); mqj.pop("pack"); mqj["home"] = MQ
        os.makedirs(T + "/roles/mqtt"); json.dump(mqj, open(T + "/roles/mqtt/role.json", "w"))
        shutil.copy(os.path.join(MQ, "node", "mqtt-host"), T + "/bin/mqtt-host"); shutil.copy(os.path.join(MQB, "mqtt-ram"), T + "/bin/mqtt-ram")
        def mqenv(n): return dict(env_of(n), FDF_ROLES=T + "/roles", FDF_WWW=T + "/%s/www" % n, FDF_HANDLERS=T + "/%s/handlers" % n, FDF_BIN=T + "/bin",
                                  MQTT_HOME=MQB, MQTT_CONF=T + "/%s/mosquitto.conf" % n, FROGNET_ROLES_DIR=T + "/%s/roles.d" % n)
        mq_rc = []
        for n in "abc":
            q = subprocess.run([sys.executable, fa, "install", "mqtt", "--admin", "boss:mq-2026"], env=mqenv(n), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
            mq_rc.append(q.returncode)
            if q.returncode: print("   mqtt install on %s: %s" % (n, " | ".join((q.stdout + q.stderr).strip().splitlines()[-3:])[:600]))
            c = T + "/%s/mosquitto.conf" % n     # three machines on one box here: each broker listens on its own machine's address
            if os.path.exists(c):
                conf = open(c).read().replace("listener 1883", "listener 1883 127.0.%d.1" % IDX[n])
                open(c, "w").write(conf)
            members[n + "/mq"] = subprocess.Popen([sys.executable, fa, "serve", "mqtt"], env=mqenv(n), stdout=open(T + "/%s/mq.log" % n, "a"), stderr=subprocess.STDOUT)
        def mq_at():
            h = hosts().get(app_hosts.host_name("mqtt", "general"), "")
            if not h: return None
            try: socket.create_connection((h, 1883), 1).close(); socket.create_connection((h, 8802), 1).close(); return h
            except OSError: return None
        def mq_pass(h, tag):
            sub = subprocess.Popen([os.path.join(MQB, "mosquitto_sub"), "-h", h, "-p", "1883", "-t", "frognet/#", "-C", "2", "-v", "-W", "15"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            time.sleep(1.5)
            for a in (["-t", "frognet/now", "-m", "now-" + tag, "-q", "1"], ["-t", "frognet/kept", "-m", "kept-" + tag, "-q", "1", "-r"]):
                subprocess.run([os.path.join(MQB, "mosquitto_pub"), "-h", h, "-p", "1883"] + a, capture_output=True, timeout=15)
            try: out = sub.communicate(timeout=20)[0]
            except subprocess.TimeoutExpired: sub.kill(); out = sub.communicate()[0]
            late = subprocess.run([os.path.join(MQB, "mosquitto_sub"), "-h", h, "-p", "1883", "-t", "frognet/kept", "-C", "1", "-W", "10"], capture_output=True, text=True, timeout=20).stdout.strip()
            return ("frognet/now now-" + tag) in out and ("frognet/kept kept-" + tag) in out and late == "kept-" + tag, (out.strip().replace("\n", " | ") + " ; late subscriber: " + late)[:160]
        wait_for(lambda: len(live(sysr(), "can", "mqtt.general.")) == 3 or None, 30)
        q1, _ = wait_for(mq_at, 40); time.sleep(3.0); q1 = mq_at() or q1
        ok1, said1 = mq_pass(q1, "one") if q1 else (False, "no broker")
        brokers1 = subprocess.run(["pgrep", "-fc", MQB + "/mosquitto -c"], capture_output=True, text=True).stdout.strip()
        mq_on = next((n for n in "abc" if q1 == "127.0.%d.1" % IDX[n]), None)
        wire = sorted(set(f for n in "abc" for f in (os.listdir(T + "/%s/roles.d" % n) if os.path.isdir(T + "/%s/roles.d" % n) else []) if f.startswith("mqtt-")))
        if mq_on: stop(mq_on + "/mq")
        q2, _ = wait_for(lambda: (lambda x: x if x and x != q1 else None)(mq_at()), 60)
        ok2, said2 = mq_pass(q2, "two") if q2 else (False, "no broker")
        check(mq_rc == [0, 0, 0] and bool(q1) and ok1 and brokers1 == "1" and bool(mq_on) and bool(q2) and ok2 and wire == ["mqtt-1883.json", "mqtt-8802.json"],
              "27 MQTT, installed as a Role on a, b, c by the one command (%s): the memory on %s:8802 and one broker (%s running) beside it on port 1883; Mosquitto's clients found it by the Role's name "
              "and a message and a retained message passed (%s); %s stopped: both on %s and they passed there (%s); on the wire: %s"
              % (mq_rc, q1, brokers1, said1, mq_on, q2, said2, wire))
        for n in "abc":
            if n != mq_on: stop(n + "/mq")
    # [FROGTORCH_IS_A_ROLE_V1] 28: FrogTorch (PyTorch on FrogNet memory) installed as a Role by the one command on three
    # machines. Its Role's service runs FrogTorch's RAM (agent_workload/tuplespace/frogtorch_ram.py, port 8804) on the
    # SystemRam's machine and on no other; the RAM takes the listening socket the service hands it. One rank's
    # process holds a read there and another's write answers it. It keeps its own port and transport drivers: no
    # port of it is defined for the wire. (The RAM's own announcement in the SystemRam is not made in this rig,
    # whose SystemRam is not at databasehost.frognet; the ranks are given the RAM's place.)
    SEM = os.path.normpath(os.path.join(SRC2, "..", "..", "frognet_semantic"))
    FT = os.path.join(SEM, "ribbit", "examples", "pytorch")
    ftj = json.load(open(os.path.join(FT, "role.json"))); ftj.pop("pack"); ftj["home"] = FT
    os.makedirs(T + "/roles/frogtorch"); json.dump(ftj, open(T + "/roles/frogtorch/role.json", "w"))
    shutil.copy(os.path.join(FT, "node", "frogtorch-host"), T + "/bin/frogtorch-host")
    ft_sys = "127.0.%d.1" % IDX["b"]
    def ftenv(n): return dict(env_of(n), FDF_ROLES=T + "/roles", FDF_WWW=T + "/%s/www" % n, FDF_HANDLERS=T + "/%s/handlers" % n, FDF_BIN=T + "/bin", FDF_SYSTEMRAM_ADDR=ft_sys,
                              FROGNET_SEMANTIC=SEM, FROGTORCH_PYTHON=sys.executable, FROGTORCH_RAM_ARGS="--no-announce", FROGNET_ROLES_DIR=T + "/%s/roles.d" % n)
    # [A_NAME_ALREADY_ON_THE_NETWORK_V1] the network already has a configuration named frogtorch that is not the
    # Role's (two RAMs, none of the Role's programs, another admin): the Role's install says so and installs nothing;
    # --replace with a wrong password replaces nothing; --replace with that configuration's admin replaces it.
    old_rc, old_out = run("a", "config", "frogtorch", "general,alpha", "--admin", "old:old-2026")
    def ft_try(*a):
        q = subprocess.run([sys.executable, fa, "install", "frogtorch"] + list(a), env=ftenv("a"), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        return q.returncode, q.stdout + q.stderr
    r1 = ft_try("--admin", "boss:ft-2026"); r2 = ft_try("--replace", "--admin", "old:wrong")
    still = [json.loads(c["bag"]["config"]).get("rams") for c in live(ctl(), "config") if c["instance"] == "frogtorch"]
    name_ok = (old_rc == 0 and r1[0] == 2 and "is not FrogTorch" in r1[1] and "--replace" in r1[1] and r2[0] == 2 and "nothing replaced" in r2[1]
               and still and all(set(x) == {"general", "alpha"} for x in still))
    if not name_ok: print("   28 a name already on the network: config %s; plain install %s %s; wrong password %s %s; still %s" % (old_rc, r1[0], r1[1][-300:], r2[0], r2[1][-200:], still))
    ft_rc = []
    for n in "abc":
        q = subprocess.run([sys.executable, fa, "install", "frogtorch", "--admin", "old:old-2026"] + (["--replace"] if n == "a" else []), env=ftenv(n), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        ft_rc.append(q.returncode)
        if q.returncode: print("   frogtorch install on %s: %s" % (n, " | ".join((q.stdout + q.stderr).strip().splitlines()[-3:])[:600]))
        members[n + "/ft"] = subprocess.Popen([sys.executable, fa, "serve", "frogtorch"], env=ftenv(n), stdout=open(T + "/%s/ft.log" % n, "a"), stderr=subprocess.STDOUT)
    def ft_at():
        h = hosts().get(app_hosts.host_name("frogtorch", "general"), "")
        if not h: return None
        try: socket.create_connection((h, 8804), 1).close(); return h
        except OSError: return None
    f1, _ = wait_for(ft_at, 40); time.sleep(2.0); f1 = ft_at() or f1
    ft_rams = subprocess.run(["pgrep", "-fc", "agent_workload.tuplespace.frogtorch_ram --port 8804"], capture_output=True, text=True).stdout.strip()
    ft_got = {}
    if f1:
        rank = ("import sys, os, json, time\nsys.path.insert(0, %r)\nos.environ['FROGTORCH_RAMS'] = %r\n"
                "from agent_workload.tuplespace import frogtorch_ram_client as C\n" % (SEM, "%s:8804" % f1))
        reader = subprocess.Popen([sys.executable, "-c", rank + "t = time.time(); rows = C.get_all('check28.cells', wait_s=30, min_rows=1)\n"
                                   "print('@@' + json.dumps({'rows': [[r['var'], r['value']] for r in rows], 'held_s': round(time.time() - t, 1)}), flush=True); os._exit(0)"],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        time.sleep(4.0)
        subprocess.run([sys.executable, "-c", rank + "C.put('check28.cells', 'r1', 'r1', {'step': 7}); time.sleep(1.0); os._exit(0)"], capture_output=True, text=True, timeout=60)
        try: out = reader.communicate(timeout=45)[0]
        except subprocess.TimeoutExpired: reader.kill(); out = reader.communicate()[0]
        ft_got = next((json.loads(l[2:]) for l in out.splitlines() if l.startswith("@@")), {"error": out[-300:]})
    ft_wire = [f for n in "abc" for f in (os.listdir(T + "/%s/roles.d" % n) if os.path.isdir(T + "/%s/roles.d" % n) else []) if f.startswith("frogtorch-")]
    check(name_ok and ft_rc == [0, 0, 0] and f1 == ft_sys and ft_rams == "1" and ft_got.get("rows") == [["r1", {"step": 7}]] and ft_got.get("held_s", 0) >= 3.0 and not ft_wire,
          "28 a configuration named frogtorch that was not the Role's was already on the network: the install said so and installed nothing, a wrong password replaced nothing, --replace with its admin replaced it; "
          "FrogTorch, installed as a Role on a, b, c by the one command (%s): its RAM (port 8804) is served on %s, the SystemRam's machine (%s), and on no other (%s running); "
          "one rank's read was held %s s and answered by another rank's write (%s); none of its ports is defined for the wire (%s)"
          % (ft_rc, f1, ft_sys, ft_rams, ft_got.get("held_s"), ft_got.get("rows") or ft_got, ft_wire or "none"))
    for n in "abc": stop(n + "/ft")
    # [A_ROLE_TO_COPY_V1] 24: the skeleton Role (opt/frognet_semantic/ribbit/examples/skeleton-role), the one a new Role is
    # copied from, taken through what docs/BUILDING-A-ROLE.md says: installed on three machines by the one command, its
    # handler placed, its RAM served on the machine the election names; two participants each write their own, set
    # their hold and read; the machine serving the RAM is stopped, the election names another, and each participant
    # writes its own again there, holds and reads (John, 6 Dec 2026: "Write, then set holds, then read").
    SK = os.path.normpath(os.path.join(SRC2, "..", "..", "frognet_semantic", "ribbit", "examples", "skeleton-role"))
    skj = json.load(open(os.path.join(SK, "role.json"))); skj.pop("pack"); skj["home"] = SK
    os.makedirs(T + "/roles/skeleton"); json.dump(skj, open(T + "/roles/skeleton/role.json", "w"))
    def skenv(n): return dict(env_of(n), FDF_ROLES=T + "/roles", FDF_WWW=T + "/%s/www" % n, FDF_HANDLERS=T + "/%s/handlers" % n)
    sk_rc = []
    for n in "abc":
        q = subprocess.run([sys.executable, fa, "install", "skeleton", "--admin", "boss:sk-2026"], env=skenv(n), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        sk_rc.append(q.returncode)
        members[n + "/sk"] = subprocess.Popen([sys.executable, fa, "serve", "skeleton"], env=skenv(n), stdout=open(T + "/%s/sk.log" % n, "a"), stderr=subprocess.STDOUT)
    def sk_at():
        b = [c["bag"] for c in live(ctl(), "config") if c["instance"] == "skeleton"]
        h = hosts().get(app_hosts.host_name("skeleton", "general"), "")
        if not b or not h: return None
        at = "%s:%s" % (h, json.loads(b[0]["config"])["ports"]["general"])
        try: socket.create_connection((at.split(":")[0], int(at.split(":")[1])), 1).close(); return at
        except OSError: return None
    # (every machine has adopted the configuration and offered itself before the RAM's place is taken as settled: the
    # election names the best of the machines that have offered so far, so it can move while they are still starting)
    wait_for(lambda: len([x for x in live(sysr(), "applied", "skeleton.") if x["bag"].get("ok")]) == 3 or None, 30)
    wait_for(lambda: len(live(sysr(), "can", "skeleton.general.")) == 3 or None, 30)
    at1, _ = wait_for(sk_at, 30)
    time.sleep(3.0); at1 = sk_at() or at1
    sk_evs = {"alpha": [], "bravo": []}
    def sk_client(name, n):
        p = subprocess.Popen([sys.executable, os.path.join(SK, "skeleton_client.py"), "--name", name], env=skenv(n), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        procs.append(p)
        def pump():
            for l in p.stdout:
                try: sk_evs[name].append(json.loads(l))
                except ValueError: sk_evs[name].append({"ev": "said", "text": l.strip()[:200]})
        threading.Thread(target=pump, daemon=True).start()
    def sk_ev(name, kind, pred=lambda e: True, since=0): return next((e for e in sk_evs[name][since:] if e.get("ev") == kind and pred(e)), None)
    sk_client("alpha", "a")
    r1, _ = wait_for(lambda: sk_ev("alpha", "read"), 20)
    sk_client("bravo", "b")
    f1, _ = wait_for(lambda: sk_ev("alpha", "fired", lambda e: "bravo" in e["members"]), 20)
    order1 = [e["ev"] for e in sk_evs["alpha"] if e["ev"] in ("at", "wrote", "read")][:3]
    marks = {k: len(v) for k, v in sk_evs.items()}
    served_by = next((n for n in "abc" if at1 and at1.startswith("127.0.%d.1:" % IDX[n])), None)
    if served_by: stop(served_by + "/sk")
    at2, _ = wait_for(lambda: (lambda x: x if x and x != at1 else None)(sk_at()), 60)
    again = {}
    for name in ("alpha", "bravo"):
        again[name], _ = wait_for(lambda name=name: sk_ev(name, "wrote", lambda e: e["own"]["said"] >= 2, marks[name]), 30)
    both, _ = wait_for(lambda: next((e for e in sk_evs["alpha"][marks["alpha"]:] if e.get("ev") in ("read", "fired") and {"alpha", "bravo"} <= set(e.get("members", []))), None)
                       or next((e for e in sk_evs["bravo"][marks["bravo"]:] if e.get("ev") in ("read", "fired") and {"alpha", "bravo"} <= set(e.get("members", []))), None), 30)
    order2 = [e["ev"] for e in sk_evs["alpha"][marks["alpha"]:] if e["ev"] in ("at", "wrote", "read")][-3:]
    check(sk_rc == [0, 0, 0] and all(os.path.isfile(T + "/%s/handlers/skeleton_handler.py" % n) for n in "abc") and bool(at1) and bool(r1) and bool(f1) and order1 == ["at", "wrote", "read"]
          and bool(served_by) and bool(at2) and all(again.values()) and bool(both) and order2 == ["at", "wrote", "read"],
          "24 the skeleton Role, installed on a, b, c by the one command (%s) with its handler placed; its RAM served at %s; alpha wrote its own, read, and its hold was fired by bravo's "
          "write (%s then fired: %s); %s, which served the RAM, was stopped and the election named %s; each wrote its own again there (%s) in the order %s, and one read both members (%s)"
          % (sk_rc, at1, order1, bool(f1), served_by, at2, {k: bool(v) for k, v in again.items()}, order2, (both or {}).get("members")))
    if FAILS and FAILS[-1].startswith("24 "):
        for k, v in sk_evs.items(): print("   skeleton client %s said: %s" % (k, json.dumps(v)[-1500:]))
    # [ONLY_THE_ADMINISTRATOR_SIGNS_V1] a network installed by the release before r81 (its own fdf-app, OLD_FDF_APP), upgraded.
    # b was compromised before the upgrade: what it held then is kept (loot) and used against the network afterwards.
    old = os.environ.get("OLD_FDF_APP")
    if not old:
        q = subprocess.run(["git", "-C", H, "show", "e8c9434:opt/fdf/src/fdf-source/fdf/bin/fdf-app"], capture_output=True)
        if q.returncode == 0:
            old = T + "/fdf-app-r80"; open(old, "wb").write(q.stdout)
    if not old or not os.path.isdir(os.path.join(SRC2, "role-admin", "build", "test")):
        check(False, "25 the upgrade from the shared key: the release before r81 is not here (OLD_FDF_APP, or this tree's git history) or role-admin/build is not built")
    else:
        def orun(n, *a): return subprocess.run([sys.executable, old] + list(a), env=env_of(n), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120).returncode
        rcs = [orun("a", "config", "vault", "general", "--login", "--admin", "boss:vault-2026")] + [orun(n, "install", "vault", "--admin", "boss:vault-2026") for n in "bc"]
        copy = lambda n: json.load(open(T + "/%s/apps/vault.json" % n))
        def vault(): return next((c["bag"] for c in live(ctl(), "config") if c["instance"] == "vault"), {})
        def said(seq, ok, who): return lambda: (lambda x: x if len(x) == len(who) else None)([c["bag"] for c in live(sysr(), "applied", "vault.") if c["bag"]["seq"] == seq and bool(c["bag"]["ok"]) == ok and c["bag"]["guid"][-1] in who])
        def forge(change, how):
            """what a member writes with only what it holds: the shared key's code (how "mac") or its pair (how "sig")"""
            b = vault(); text = json.dumps(dict(json.loads(b["config"]), **change), sort_keys=True); seq = max(int(time.time() * 1000), b["seq"] + 1); k = bytes.fromhex(loot["key"])
            proof = ({"mac": hmac.new(k, ("%s\n%d" % (text, seq)).encode(), hashlib.sha256).hexdigest()} if how == "mac"
                     else {"sig": admin_signature.sign(k, "config", "vault", seq, text)})
            ctl().write("fdf-app", "config", "vault", dict({"config": text, "seq": seq, "user": "boss", "admin": b["admin"], "at": int(time.time())}, **proof))
            return seq
        loot, was = copy("b")["admin"], vault()
        before = rcs == [0, 0, 0] and bool(loot.get("key")) and len(was.get("mac", "")) == 64
        for n in "ab": serve(n, "vault", n + "/vault")
        up, _ = wait_for(lambda: vault().get("sig") and all("key" not in copy(n)["admin"] for n in "ab") and said(was["seq"], True, "ab")(), 20)
        now = vault(); pub1 = now.get("admin", {}).get("public")
        check(before and bool(up) and now["seq"] == was["seq"] and now["config"] == was["config"] and "mac" not in now and now["admin"].get("shared") is True
              and admin_signature.verified(pub1, "config", "vault", now["seq"], now["config"], now["sig"]) and loot["key"] not in open(T + "/a/apps/vault.json").read()
              and all(copy(n)["admin"]["public"] == pub1 and copy(n)["signed"].get("sig") and "mac" not in copy(n)["signed"] for n in "ab"),
              "25a a network installed by the release before (its members held the shared key: %s), started with this one: the key is erased from a and b, the "
              "configuration is the same one and is signed, and nobody typed anything" % before)
        s1 = forge({"login": False}, "mac"); no1, _ = wait_for(said(s1, False, "ab"), 15)
        s2 = forge({"login": False}, "sig"); yes2, _ = wait_for(said(s2, True, "ab"), 15)
        check(bool(no1) and bool(yes2), "25b the bad member's old code is refused by every machine (%s); with the pair it can compute it can still sign (%s): that is what the password change is for"
              % ([x["why"][:60] for x in no1 or []][:1], bool(yes2)))
        d2 = subprocess.Popen(["java", "-cp", CP, "RoleDriver"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(T + "/driver2.log", "w"), text=True); procs.append(d2); e2 = []
        def pump2():
            for l in d2.stdout:
                try: e2.append(json.loads(l))
                except ValueError: pass
        threading.Thread(target=pump2, daemon=True).start()
        def tell2(**m): d2.stdin.write(json.dumps(m) + "\n"); d2.stdin.flush()
        def ev2(kind, pred=lambda e: True, since=0): return next((e for e in e2[since:] if e.get("ev") == kind and pred(e)), None)
        tell2(op="connect", door=DOOR, role="vault", user="boss", password="vault-2026")
        told, _ = wait_for(lambda: ev2("state", lambda e: e["current"]["admin"].get("shared")), 20)
        tell2(op="set", login=True); fixed, _ = wait_for(lambda: vault()["seq"] > s2 and said(vault()["seq"], True, "ab")(), 15)
        tell2(op="password", password="short"); short, _ = wait_for(lambda: ev2("error", lambda e: "8 characters" in e["text"]), 15)
        n0, s3 = len(e2), vault()["seq"]
        tell2(op="password", password="a new one, never on a node")
        ch, _ = wait_for(lambda: vault()["seq"] > s3 and said(vault()["seq"], True, "ab")(), 20)
        v = vault(); pub2 = v["admin"]["public"]
        gone, _ = wait_for(lambda: ev2("state", lambda e: e["current"].get("seq") == v["seq"] and not e["current"]["admin"].get("shared"), n0), 15)
        check(bool(told) and bool(fixed) and bool(short) and bool(ch) and bool(gone) and pub2 != pub1 and all(copy(n)["admin"]["public"] == pub2 and "shared" not in copy(n)["admin"] for n in "ab")
              and "never on a node" not in json.dumps([c["bag"] for c in live(ctl(), "config")]) and "never on a node" not in json.dumps(e2),
              "25c the Admin app says the password must be changed; changed there once, a and b keep the new public key; a short one is refused; the password is in no tuple and no line")
        s4 = forge({"login": False}, "sig"); no4, _ = wait_for(said(s4, False, "ab"), 15)
        k = bytes.fromhex(loot["key"]); evil = admin_signature.public_key(b"e" * 32); b4 = vault(); s5 = b4["seq"] + 1
        ctl().write("fdf-app", "config", "vault", {"config": b4["config"], "seq": s5, "user": "boss", "at": int(time.time()), "sig": admin_signature.sign(b"e" * 32, "config", "vault", s5, b4["config"]),
                    "admin": dict(b4["admin"], public=evil, handed=[{"public": evil, "seq": s5, "sig": admin_signature.sign(k, "administrator", "vault", s5, evil)}] + b4["admin"]["handed"])})
        no5, _ = wait_for(said(s5, False, "ab"), 15)
        said_it, _ = wait_for(lambda: ev2("error", lambda e: "was not signed by its administrator" in e["text"]), 15)
        check(bool(no4) and bool(no5) and bool(said_it) and all(copy(n)["login"] is True and copy(n)["admin"]["public"] == pub2 for n in "ab"),
              "25d after it, the bad member signs a change with what it kept: every machine refuses it; it hands the Role to a key of its own: refused; the Admin app says a machine wrote it")
        tell2(op="set", partition="fail"); good, _ = wait_for(lambda: vault()["seq"] > s5 and said(vault()["seq"], True, "ab")(), 15)
        v = vault(); check(bool(good) and json.loads(v["config"])["login"] is True and json.loads(v["config"])["partition"] == "fail" and v["admin"]["public"] == pub2,
              "25e the Admin's next change is built on what the Admin signed (login %s), not on what the bad member wrote, and puts the Admin's own public key back" % json.loads(v["config"])["login"])
        serve("c", "vault", "c/vault")
        late, _ = wait_for(said(v["seq"], True, "c"), 20)
        rcd, outd = run("d", "install", "vault")
        check(bool(late) and "key" not in copy("c")["admin"] and copy("c")["admin"]["public"] == pub2 and rcd == 0 and copy("d")["admin"]["public"] == pub2 and "key" not in json.dumps(copy("d")["admin"]),
              "25f c was off through all of it: started, it erases its shared key and follows to the new public key; d joins with no password asked (%s)" % outd.splitlines()[-1:])
        n1 = len(e2); tell2(op="connect", door=DOOR, role="vault", user="boss", password="vault-2026"); oldpw, _ = wait_for(lambda: ev2("error", lambda e: "not vault's admin" in e["text"], n1), 20)
        n1 = len(e2); tell2(op="connect", door=DOOR, role="vault", user="boss", password="a new one, never on a node"); newpw, _ = wait_for(lambda: ev2("connected", since=n1), 20)
        check(bool(oldpw) and bool(newpw), "25g the old password no longer signs in; the new one does")
        for n in "abc": stop(n + "/vault")
    # (check 23, 5 Dec 2026, is gone with what it tested: the file of machines that are up, by which a RAM host ended the
    # sessions of a machine that left. A program's connection to a RAM manager on another machine is on the wire now
    # and ends when the wire's connection does: simulation/role_port_tier.py, check 5.)
finally:
    for p in list(members.values()) + procs:
        if p.poll() is None: p.terminate()
    print("logs in", T)
print("RESULT", "PASS" if not FAILS else "FAIL: %d" % len(FAILS))
sys.exit(1 if FAILS else 0)
