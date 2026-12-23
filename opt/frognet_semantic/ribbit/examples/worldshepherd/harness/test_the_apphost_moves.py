#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#                                                              #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#                                                              #
#  This program is free software; you can redistribute it      #
#  and/or modify it under the terms of the GNU General Public  #
#  License as published by the Free Software Foundation;       #
#  version 2 of the License, and no other version.             #
#                                                              #
#  This program is distributed in the hope that it will be     #
#  useful, but WITHOUT ANY WARRANTY; without even the implied  #
#  warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR     #
#  PURPOSE.  See the GNU General Public License for details.   #
#                                                              #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""test_the_apphost_moves.py -- [THE_RAM_IS_A_SERVICE_V1] WorldShepherd's memory as a FrogNet app service, and what its
SARAs do when the service moves.

The app "worldshepherd" is configured with its one RAM (fdf-app config worldshepherd general), installed on three
machines and served by fdf-app on each; the election names the AppHost in the hosts file and fdf-app serves the RAM
there with the app's own RAM host, worldshepherd-ram (fdf-app config --host). Three SARAs (an issuer, a winner, a loser) are RibbitClaimStore() with no address: they find the
RAM as any program on a node does. Then the machine serving it stops, the election names another machine, and that
machine's memory is empty.

 1  the service: one configuration tuple, the AppHost elected, worldshepherd-ram answering on the configured port
 2  before: two tickets issued, one claimed once, the second claim of it refused
 3  the AppHost moves to another machine; every SARA is on the new memory, having written its own cells into it
 4  after: the consumed ticket is refused as consumed, by every SARA; the ticket issued before and not won is granted
    to nobody ([A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1]: its outcome is unknown); a ticket issued after is won once
 5  claims made while the AppHost moves: each returns an answer, none raises, no ticket has two winners, and a ticket
    with no winner was refused as unknown, not registered or consumed, never left unanswered
 12 the election names another machine while this one goes on running: the tickets nobody was assigned are to be had there
 6  the serving machine's worldshepherd-ram is killed: fdf-app starts it again on the socket it holds; the same holds

The scaffolding (role hosts on api.php, the hosts file, the election, the machines) is rinab/tools/test_fdf_app.py's.
Needs: root, MariaDB, php with mysqli and curl, fdf-ram and ram in BUILD_STATIC_DIR, Brandon's tree in --sara.
usage: harness/test_the_apphost_moves.py --sara DIR [BUILD_STATIC_DIR]
"""
import argparse, hashlib, hmac, json, os, shutil, signal, socket, subprocess, sys, tempfile, threading, time

ap = argparse.ArgumentParser(); ap.add_argument("--sara", required=True); ap.add_argument("static", nargs="?")
A = ap.parse_args()
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "fdf", "src", "fdf-source", "rinab"))
B = A.static or os.path.join(H, "build", "static")
F = os.path.join(H, "..", "fdf")
FN = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(F, "lib", "python"))
sys.path.insert(0, FN)
os.environ["FROGNET_CORE"] = os.path.normpath(os.path.join(FN, "core"))
sys.path.insert(0, os.environ["FROGNET_CORE"])
import fdfram  # noqa: E402

FAILS = []
def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)
    if not ok: FAILS.append(what)

def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

T = tempfile.mkdtemp(prefix="ws-app-")
os.makedirs(T + "/bin")
for b in ("fdf-ram", "ram"): shutil.copy(os.path.join(B, b), T + "/bin/")
shutil.copy(os.path.join(HERE, "bin", "worldshepherd-ram"), T + "/bin/")   # [THE_APPS_OWN_RAM_HOST_V1] the app's own RAM host, on every machine
procs = []
os.environ["FDF_PY"] = os.path.join(F, "lib", "python")
from core import app_hosts  # noqa: E402
WWW = os.path.normpath(os.path.join(FN, "..", "..", "var", "www", "html"))
PW = "wstest" + str(os.getpid())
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
serve_www("127.0.0.2", ["api.php", "config.php"], db="wstest_a")       # the role hosts
serve_www("127.0.0.3", ["api.php", "config.php"], db="wstest_b")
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
    return dict(os.environ, FDF_HOSTS=HOSTS, FDF_FACTS=T + "/%s/facts.json" % n, FDF_VAR=T + "/" + n, FDF_APPS=T + "/%s/apps" % n, FROGNET_CHANNEL_SECRETS=T + "/%s/channel_secrets" % n,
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
def serve(n):
    members[n] = subprocess.Popen([sys.executable, fa, "serve", "worldshepherd"], env=env_of(n), stdout=open(T + "/%s/app.log" % n, "a"), stderr=subprocess.STDOUT)
def stop(n):
    p = members.pop(n); p.terminate(); p.wait()
def live(rm, v, pre=""):
    return [c for c in rm.read("fdf-app", v) if not c.get("gone") and c.get("bag") and c["instance"].startswith(pre)]
def hosts():
    try: return {l.split()[1]: l.split()[0] for l in open(HOSTS) if len(l.split()) >= 2}
    except OSError: return {}
def answers(hp):
    # [EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] the RAM host takes no plain connection: the read is on a session
    # under the Role's frame, as machine a (which holds the Role's secret, made from the admin key it was given)
    code = ("import sys; sys.path[:0]=%r; import ribbit; m=ribbit.Memory(%r,%d,%r); m.read('worldshepherd','sara'); print('ANSWERED')"
            % ([os.path.join(HERE, "lib")], hp.split(":")[0], int(hp.split(":")[1]), fdfram.API))
    try: return "ANSWERED" in subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30, env=dict(env_of("a"), RIBBIT_CHANNEL_ROLE="worldshepherd")).stdout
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

APP = "worldshepherd"
def cfg():
    b = [c["bag"] for c in live(ctl(), "config") if c["instance"] == APP]
    return json.loads(b[0]["config"]) if b else None
def served_on(n):
    def f():
        c, h = cfg(), hosts().get(app_hosts.host_name(APP, "general"), "")
        w = "%s:%s" % (h, c["ports"]["general"]) if c else ""
        return w if h == "127.0.%d.1" % IDX[n] and answers(w) else None
    return f

try:
    rc, out = run("a", "config", APP, "general", "--host", "general=worldshepherd-ram", "--admin", "boss:adm-2026")
    for n in "bc": run(n, "install", APP, "--admin", "boss:adm-2026")
    for n in "abc": serve(n)
    w0, dt = wait_for(served_on("c"))
    check(rc == 0 and w0 is not None and [x["instance"] for x in live(ctl(), "config")] == [APP],
          "1 the service: one configuration tuple (%s); %sHost.frognet elected on c and worldshepherd-ram answering at %s (%.0f ms)" % (APP, APP, w0, dt * 1000))

    # ---- three SARAs on node a: they find the RAM as fdf_appram does (this hosts file, a's copy of the configuration)
    os.environ.update(FDF_HOSTS=HOSTS, FDF_APPS=T + "/a/apps", FDF_VAR=T + "/a", FROGNET_CHANNEL_SECRETS=T + "/a/channel_secrets")
    sys.path[:0] = [HERE, os.path.join(HERE, "lib"), A.sara]
    import ribbit_claim_store as S  # noqa: E402
    issuer, winner, loser = (S.RibbitClaimStore(name=n) for n in ("issuer", "winner", "loser")); not_available = []
    saras = (issuer, winner, loser)
    sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
    far = time.time() + 250
    def issue(t): issuer.register(ticket_id=t, ticket_sha256=sha(t), expires_at=far)
    def claim(s, t): return s.claim(ticket_id=t, ticket_sha256=sha(t), now=time.time())
    issue("T1"); issue("T2")
    c1, c2 = claim(winner, "T1"), claim(loser, "T1")
    check(c1.ok and not c2.ok and c2.reason == "ticket already consumed",
          "2 before: T1 and T2 issued; T1 claimed by the winner (%s); the loser's claim of it refused: %s" % (c1.reason, c2.reason))

    def all_on(where):
        return lambda: all(s.memory.where.startswith(where) for s in saras) or None

    # ---- claims in flight while the AppHost moves
    K = 40
    for i in range(K): issue("M%d" % i)
    got, raised = {}, []
    def claimer(s, tag):
        for i in range(K):
            while (tag, i) not in got:                     # [A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1]: the claim fails; this program holds a

                try: got[(tag, i)] = claim(s, "M%d" % i)        # read on its SARA's presence tuple and makes the claim when it is there

                except S.RamNotAvailable: not_available.append((tag, i)); s.held_until_on_a_memory()

                except Exception as e: raised.append("%s M%d: %r" % (tag, i, e)); break
    th = [threading.Thread(target=claimer, args=(s, t)) for s, t in ((winner, "w"), (loser, "l"))]
    for t in th: t.start()
    stop("c"); t0 = time.monotonic()
    w1, dt = wait_for(served_on("b"))
    ok, dt2 = wait_for(all_on(w1 or "-"), 20)
    for t in th: t.join(60)
    wrote = {s.who.split("-")[0]: len(s._mine) for s in saras}
    check(w1 is not None and bool(ok) and w1 != w0,
          "3 c stopped serving: %sHost.frognet on b, worldshepherd-ram at %s %.0f ms after; all three SARAs on that memory %.0f ms after the stop, "
          "each having written its own cells into it (%s)" % (APP, w1, dt * 1000, (time.monotonic() - t0) * 1000, wrote))
    UNKNOWN = "ticket outcome unknown after recovery"
    NOT_GRANTED = (UNKNOWN, "ticket not registered in this ledger", "ticket already consumed")
    r1 = [claim(s, "T1") for s in saras]
    r2 = [claim(s, "T2") for s in (loser, winner)]
    st = issuer.status("T1")
    issue("T3"); r3 = [claim(s, "T3") for s in (loser, winner)]
    check(all(not r.ok and r.reason == "ticket already consumed" for r in r1) and st.get("known") and st.get("consumed")
          and all(not r.ok and r.reason == UNKNOWN for r in r2) and r3[0].ok and not r3[1].ok,
          "4 after: T1, consumed before, is refused as consumed by every SARA (%s); T2, issued before and not won, is granted to nobody (%s / %s); "
          "T3, issued after, is claimed once (%s / %s)" % (sorted({r.reason for r in r1}), r2[0].reason, r2[1].reason, r3[0].reason, r3[1].reason))
    wins = [sum(1 for tag in "wl" if (tag, i) in got and got[(tag, i)].ok) for i in range(K)]
    none = sorted({got[(tag, i)].reason for i in range(K) if wins[i] == 0 for tag in "wl" if (tag, i) in got})
    check(not raised and len(got) == 2 * K and all(w <= 1 for w in wins) and all(x in NOT_GRANTED for x in none),
          "5 %d claims made while the AppHost moved: %d answered, %d raised; tickets with one winner %d, two %d, none %d (those were refused: %s) %s"
          % (2 * K, len(got), len(raised), wins.count(1), wins.count(2), wins.count(0), none, raised[:2]))

    # ---- the serving machine's worldshepherd-ram is killed: fdf-app starts it again on the socket it holds
    port = w1.rsplit(":", 1)[1]
    pids = subprocess.run(["pgrep", "-f", "worldshepherd-ram.*%s" % port], capture_output=True, text=True).stdout.split()
    for i in range(K): issue("N%d" % i)
    got2, raised2 = {}, []
    def claimer2(s, tag):
        for i in range(K):
            while (tag, i) not in got2:                    # as above: a claim that fails is made again when its SARA is on a memory
                try: got2[(tag, i)] = claim(s, "N%d" % i)
                except S.RamNotAvailable: not_available.append((tag, i)); s.held_until_on_a_memory()
                except Exception as e: raised2.append("%s N%d: %r" % (tag, i, e)); break
    th = [threading.Thread(target=claimer2, args=(s, t)) for s, t in ((winner, "w"), (loser, "l"))]
    was = [s.memory for s in saras]
    for t in th: t.start()
    for p in pids: os.kill(int(p), signal.SIGKILL)
    t0 = time.monotonic()
    ok, dt = wait_for(lambda: all(s.memory is not m for s, m in zip(saras, was)) or None, 20)
    for t in th: t.join(60)
    wins = [sum(1 for tag in "wl" if (tag, i) in got2 and got2[(tag, i)].ok) for i in range(K)]
    r1 = [claim(s, "T1") for s in saras] + [claim(s, "T3") for s in saras]; r2 = [claim(s, "T2") for s in saras]
    none = sorted({got2[(tag, i)].reason for i in range(K) if wins[i] == 0 for tag in "wl" if (tag, i) in got2})
    check(bool(pids) and bool(ok) and not raised2 and len(got2) == 2 * K and all(w <= 1 for w in wins) and all(x in NOT_GRANTED for x in none)
          and all(not r.ok and r.reason == "ticket already consumed" for r in r1) and all(not r.ok and r.reason == UNKNOWN for r in r2),
          "6 worldshepherd-ram on b killed (pid %s): all three SARAs on the memory fdf-app started %.0f ms after; %d claims across it: %d answered, "
          "%d raised, one winner %d, two %d, none %d (those were refused: %s); T1 and T3 still consumed (%s), T2 still granted to nobody (%s) %s"
          % (",".join(pids), dt * 1000, 2 * K, len(got2), len(raised2), wins.count(1), wins.count(2), wins.count(0), none,
             sorted({r.reason for r in r1}), sorted({r.reason for r in r2}), raised2[:2]))

    # [A_PARTICIPANT_KEEPS_ITS_OWN_OUTSIDE_THE_RAM_V1] (John, 2026-11-30, of a 400,000-ticket race on his nodes that lost its
    # verdict when he changed the RAM host: "Keep track of your own memory outside the RAM. On failover, reassert your
    # memory, then look for the others. Assume a network event has happened. What was it?") The race itself, as a node
    # runs it (no address: the RAM found and followed), with the memory replaced while the claims are in flight.
    race = os.path.join(HERE, "harness", "race.py")
    renv = dict(os.environ, PYTHONPATH=os.pathsep.join([HERE, os.path.join(HERE, "lib"), os.path.join(HERE, "harness"), A.sara, os.environ.get("PYTHONPATH", "")]),
                WORLDSHEPHERD_LIB=os.path.join(HERE, "lib"))
    def a_race(tag, tickets, break_it):
        cl = [subprocess.Popen([sys.executable, race, "claimant", "--name", "%s%d" % (tag, i)], env=renv, stdout=subprocess.DEVNULL, stderr=open(T + "/race-%s-claimant-%d.log" % (tag, i), "w"))
              for i in range(3)]
        procs.extend(cl)
        co = subprocess.Popen([sys.executable, race, "controller", "--claimants", "3", "--tickets", str(tickets), "--threads", "8"], env=renv,
                              stdout=subprocess.PIPE, stderr=open(T + "/race-%s-controller.log" % tag, "w"), text=True)
        procs.append(co); out, broke = None, None
        for line in co.stdout:
            if "go written" in line and broke is None:
                time.sleep(0.15); broke = break_it()            # the claims are in flight
            if line.startswith("{"): out = json.loads(line)
        co.wait(180)
        for c in cl: c.terminate()
        events = sorted({l.split("THE NETWORK EVENT: ", 1)[1].split(";")[0].split(". This")[0][:150] for f in ["controller"] + ["claimant-%d" % i for i in range(3)]
                         for l in open(T + "/race-%s-%s.log" % (tag, f)) if "THE NETWORK EVENT" in l})
        return co.returncode, out or {}, broke, events
    def kill_the_ram_host():
        at = hosts().get("worldshepherdHost.frognet", "") + ":" + str(cfg()["ports"]["general"])
        ps = subprocess.run(["pgrep", "-f", "worldshepherd-ram.*%s" % at.rsplit(":", 1)[1]], capture_output=True, text=True).stdout.split()
        for q in ps: os.kill(int(q), signal.SIGKILL)
        return "worldshepherd-ram at %s killed (pid %s)" % (at, ",".join(ps))
    rc7, o7, b7, e7 = a_race("k", 6000, kill_the_ram_host)
    check(rc7 == 0 and o7.get("won_twice") == 0 and str(o7.get("verdict", "")).startswith("PASS") and o7.get("memory_replaced_during_the_race", 0) >= 1
          and o7.get("won_once", 0) + o7.get("never_won", 0) == 6000 and "ticket not registered in this ledger" not in o7.get("claims_lost_because", {}) and any("restarted" in e for e in e7),
          "7 the race across a RAM host that is killed while the claims are in flight (%s): it finishes with a verdict: %s; %d claims, won once %s, twice %s, "
          "granted to nobody %s (claims answered unknown: %s). Claims lost because: %s. Each program said the event: %s"
          % (b7, str(o7.get("verdict"))[:60], o7.get("claims", 0), o7.get("won_once"), o7.get("won_twice"), o7.get("never_won"), o7.get("claims_answered_outcome_unknown"),
             o7.get("claims_lost_because"), e7[:1]))
    def move_the_ram():
        now_on = next(n for n in "abc" if hosts().get("worldshepherdHost.frognet") == "127.0.%d.1" % IDX[n])
        stop(now_on); return "fdf-app on %s stopped: the RAM is served from another machine" % now_on
    rc8, o8, b8, e8 = a_race("m", 6000, move_the_ram)
    check(rc8 == 0 and o8.get("won_twice") == 0 and str(o8.get("verdict", "")).startswith("PASS") and o8.get("memory_replaced_during_the_race", 0) >= 1
          and o8.get("won_once", 0) + o8.get("never_won", 0) == 6000 and "ticket not registered in this ledger" not in o8.get("claims_lost_because", {}) and any("is served at" in e for e in e8),
          "8 the race across the RAM moving to another machine while the claims are in flight (%s): it finishes with a verdict: %s; won once %s, twice %s, "
          "granted to nobody %s. Claims lost because: %s. Each program said the event: %s"
          % (b8, str(o8.get("verdict"))[:60], o8.get("won_once"), o8.get("won_twice"), o8.get("never_won"), o8.get("claims_lost_because"), e8[:1]))
    # [A_CLAIMANT_THAT_HOLDS_AN_EARLIER_RUNS_TICKETS_V1] (John's nodes, 11 Dec 2026: a 1,000,000-ticket race PASSed; the RAM
    # host was changed; in the next race, with the same claimants left running, Seattle5 -- which held 784,683 tickets of
    # the race before -- took 71 s to be on the new memory and never said what it won; the controller waited for it.)
    # Two races with the same claimants, the RAM moved between them as the second controller starts.
    def two_races(tag, first, second):
        cl = [subprocess.Popen([sys.executable, race, "claimant", "--name", "%s%d" % (tag, i)], env=renv, stdout=open(T + "/race-%s-claimant-%d.out" % (tag, i), "w"), stderr=open(T + "/race-%s-claimant-%d.log" % (tag, i), "w"))
              for i in range(3)]
        procs.extend(cl); outs = []
        for k, tickets in enumerate((first, second)):
            co = subprocess.Popen([sys.executable, race, "controller", "--claimants", "3", "--tickets", str(tickets)], env=renv,
                                  stdout=subprocess.PIPE, stderr=open(T + "/race-%s-controller-%d.log" % (tag, k), "w"), text=True)
            procs.append(co); out, moved = None, None
            import threading as _t
            killer = _t.Timer(float(os.environ.get("TWO_RACES_LIMIT", "240")), co.kill); killer.start()
            for line in co.stdout:
                open(T + "/race-%s-controller-%d.out" % (tag, k), "a").write(time.strftime("%H:%M:%S ") + line)
                if k == 1 and "claimant(s) present" in line and moved is None:
                    moved = move_the_ram()                      # as on his nodes: after the controller saw who is there, before its go
                if line.startswith("{"): out = json.loads(line)
            co.wait(); killer.cancel(); outs.append((co.returncode, out or {}, moved))
        for c in cl: c.terminate()
        return outs
    for n in "abc":
        if n not in members: serve(n)                         # the machines stopped by the steps before serve again
    wait_for(lambda: answers(hosts().get("worldshepherdHost.frognet", "") + ":" + str(cfg()["ports"]["general"])), 30)
    N1, N2 = int(os.environ.get("TWO_RACES_FIRST", "40000")), int(os.environ.get("TWO_RACES_SECOND", "20000"))
    (rcA, oA, _), (rcB, oB, mB) = two_races("t", N1, N2)
    check(rcA == 0 and oA.get("verdict") == "PASS" and rcB == 0 and str(oB.get("verdict", "")).startswith("PASS") and oB.get("won_twice") == 0 and oB.get("won_once") == N2,
          "11 two races with the same three claimants, the RAM moved between them (%s) after the second controller saw who was there: the first %s (%s won once); "
          "the second ends with a verdict: %s; %s of %s won once, twice %s (its controller's exit %s)"
          % (mB, oA.get("verdict"), oA.get("won_once"), str(oB.get("verdict"))[:80], oB.get("won_once"), N2, oB.get("won_twice"), rcB))

    # [THE_TICKET_MANAGER_ASSERTS_ITS_UNASSIGNED_TICKETS_V1] (John, 23 Dec 2026) The election names another machine and the one
    # that served goes on running, as after a merge or its admin's Change RAM host: its fdf-app tells its RAM host so,
    # and the tickets nobody was assigned are to be had where the RAM is served now.
    for n in "abc":
        if n not in members: serve(n)
    wait_for(lambda: answers(hosts().get("worldshepherdHost.frognet", "") + ":" + str(cfg()["ports"]["general"])), 30)
    maker, taker = S.RibbitClaimStore(name="maker"), S.RibbitClaimStore(name="taker")
    U = ["U%d" % i for i in range(5000)]
    while True:                                              # the machines that serve again may move it once more under this
        try: maker.register_many([(t, sha(t), far + 200) for t in U]); break
        except S.RamNotAvailable: maker.held_until_on_a_memory()
    first = [t["ticket"] for t in taker.next_tickets(200)[0]]
    was_on = next(n for n in "abc" if hosts().get("worldshepherdHost.frognet") == "127.0.%d.1" % IDX[n]); before = taker.memory
    world["nodes"].discard(was_on); elect("the election names another machine")
    wait_for(lambda: taker.memory is not before or None, 30); taker.held_until_on_a_memory()
    then, quiet = [], time.monotonic()
    while time.monotonic() - quiet < 3:
        g = [t["ticket"] for t in taker.next_tickets(1000)[0]]; then += g
        if g: quiet = time.monotonic()
        else: time.sleep(0.02)
    now_on = hosts().get("worldshepherdHost.frognet"); mine = [t for t in first + then if t[0] == "U"]
    left = [l.strip()[-120:] for l in open(T + "/%s/app-worldshepherd-general.log" % was_on, errors="replace") if "ticket manager" in l and ("leaves with" in l or "is done" in l)]
    world["nodes"].add(was_on)
    check(now_on != "127.0.%d.1" % IDX[was_on] and len(first) > 0 and sorted(mine) == sorted(U) and members[was_on].poll() is None,
          "12 the RAM moves from %s, which goes on running, to %s: of 5,000 tickets, %d assigned before and %d after, each once (%d different); what the manager that left said: %s"
          % (was_on, now_on, len(first), len(mine) - len(first), len(set(mine)), left[-2:]))

    # [A_JOB_RUN_ACROSS_MACHINES_V1] (11 Dec 2026) The job run as a node runs it: no address, the RAM found where fdf-app
    # serves it and followed. Then the same run with the RAM host killed while the jobs are being asked.
    jr = os.path.join(HERE, "harness", "job_run.py")
    def a_job_run(tag, jobs, break_it):
        ps = [subprocess.Popen([sys.executable, jr, role, "--name", "%s-%s" % (tag, name)], env=renv, stdout=open(T + "/jobs-%s-%s.log" % (tag, name), "w"), stderr=subprocess.STDOUT)
              for role, name in (("holder", "h1"), ("holder", "h2"), ("adapter", "a1"))]
        procs.extend(ps)
        wait_for(lambda: all("holding a read" in open(T + "/jobs-%s-%s.log" % (tag, n)).read() for n in ("h1", "h2", "a1")), 30)
        co = subprocess.Popen([sys.executable, jr, "controller", "--jobs", str(jobs)], env=renv, stdout=subprocess.PIPE, stderr=open(T + "/jobs-%s-controller.log" % tag, "w"), text=True)
        procs.append(co); out, broke = None, None
        for line in co.stdout:
            if "go written" in line and broke is None and break_it:
                time.sleep(0.3); broke = break_it()               # the jobs are being asked
            if line.startswith("{"): out = json.loads(line)
        co.wait(180)
        for q in ps: q.terminate()
        events = sorted({l.split("THE NETWORK EVENT: ", 1)[1][:90] for n in ("h1", "h2", "a1") for l in open(T + "/jobs-%s-%s.log" % (tag, n)) if "THE NETWORK EVENT" in l})
        return co.returncode, out or {}, broke, events
    rc9, o9, _, _ = a_job_run("p", 400, None)
    check(rc9 == 0 and o9.get("verdict") == "PASS" and o9.get("valued_by_every_holder") == 2 and o9.get("values_in_the_memory") == 400 and o9.get("tags_a_provider_ran_twice") == 0
          and list(o9.get("runs_accepted_by_each_provider", {}).values()) == [400],
          "9 a job run as a node runs it (no address; the RAM found where fdf-app serves it): 400 jobs, each asked by 2 holders: %s; both holders read the same values: %s; "
          "values in the memory %s; the provider accepted %s run(s) and ran no tag twice; %s jobs a second"
          % (o9.get("verdict"), o9.get("holders_read_the_same_values"), o9.get("values_in_the_memory"), list(o9.get("runs_accepted_by_each_provider", {}).values()), o9.get("jobs_per_s")))
    rc10, o10, b10, e10 = a_job_run("q", 3000, kill_the_ram_host)
    check(rc10 == 0 and o10.get("verdict") == "PASS" and o10.get("valued_by_every_holder") == 2 and o10.get("holders_read_the_same_values") is True
          and o10.get("tags_a_provider_ran_twice") == 0 and o10.get("memory_replaced_during_the_run", 0) >= 1 and list(o10.get("runs_accepted_by_each_provider", {}).values()) == [3000],
          "10 the job run across a RAM host that is killed while the jobs are being asked (%s): %s; both holders have all 3000 values and read the same ones: %s; the memory was "
          "replaced %s time(s); the provider accepted %s run(s) for 3000 jobs and ran no tag twice (%s). Each program said the event: %s"
          % (b10, o10.get("verdict"), o10.get("holders_read_the_same_values"), o10.get("memory_replaced_during_the_run"), list(o10.get("runs_accepted_by_each_provider", {}).values()),
             o10.get("tags_a_provider_ran_twice"), e10[:1]))
finally:
    for p in list(members.values()) + procs:
        if p.poll() is None: p.terminate()
    print("logs in", T)
print("RESULT", "PASS" if not FAILS else "FAIL: %d" % len(FAILS))
sys.stdout.flush()
os._exit(1 if FAILS else 0)
