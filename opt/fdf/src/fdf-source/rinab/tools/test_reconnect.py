#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""test_reconnect.py -- [A_MACHINE_THAT_COMES_BACK_WAITS_FOR_ITS_ADMIN_V1] what happens to a machine that comes back to a Role.

Four machines (a, b, c, d), each with its own hosts file, its own election and its own fdf-app, on two role hosts
(api.php). The scaffolding is the AppHost test's (ribbit/examples/worldshepherd/harness/test_the_apphost_moves.py, up to its
first check); each machine electing for itself is this test's, because after a split two machines may see two things.
A machine's leaving is what the SystemRam does then: its tuples are removed.
Needs root, MariaDB running, php, and worldshepherd-ram built.    usage: test_reconnect.py [BUILD_STATIC_DIR]
"""
import os, socket, sys
os.environ["FDF_CAPABILITY_S"] = "2"
W = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "..", "frognet_semantic", "ribbit", "examples", "worldshepherd"))
SRC = os.path.join(W, "harness", "test_the_apphost_moves.py")
sys.argv = [SRC, "--sara", "-"] + sys.argv[1:]
__file__ = SRC
exec(compile(open(SRC).read().split('\ntry:\n    rc, out = run("a", "config"')[0].replace('elect("start")\nfor n in ("control", "system")', 'for n in ()'), SRC, "exec"))

APP, side = "gauge", {n: "127.0.0.2" for n in "abcd"}                       # side: the role host each machine is on now
def hosts_file(n): return T + "/%s/etc/hosts" % n
def hosts(n):
    try: return {l.split()[1]: l.split()[0] for l in open(hosts_file(n)) if len(l.split()) >= 2}
    except OSError: return {}
def elect_on(n, why=""):
    """machine n's own election, from what it sees"""
    with lock:
        s = side[n]
        base = ["127.0.0.1 localhost"] + ["127.0.%d.1 FrogNetHost.node-%s" % (IDX[m], m) for m in "abcd" if side[m] == s] + ["%s databasehost_control.frognet" % s, "%s databasehost.frognet" % s]
        app_hosts.APPS = T + "/%s/apps" % n; os.environ["FDF_VAR"] = T + "/" + n
        os.makedirs(T + "/%s/etc" % n, exist_ok=True)
        try: was = open(hosts_file(n)).read()
        except OSError: was = ""
        if ("%s databasehost_control.frognet" % s) not in was: app_hosts.write_configs_again(s, logger=lambda m: None)
        text = "\n".join(app_hosts.commit(base, hosts_path=hosts_file(n), logger=lambda m: open(T + "/elect-%s.log" % n, "a").write("%s: %s\n" % (why, m)))) + "\n"
        if text != was: open(hosts_file(n) + ".tmp", "w").write(text); os.replace(hosts_file(n) + ".tmp", hosts_file(n))
def elections():
    had = {}
    while True:                                                             # stands for the tunnel daemon's two reads, on every machine
        for n in "abcd":
            try: now = (side[n], sorted((c["instance"], json.dumps(c["bag"], sort_keys=True)) for c in R[side[n]].read("fdf-app", "") if c["variable"] in ("can", "config")))
            except fdfram.RamError: continue
            if now != had.get(n): had[n] = now; elect_on(n, "tuples")
        time.sleep(0.1)
for n in "abcd": elect_on(n, "start")
threading.Thread(target=elections, daemon=True).start()
def env_of(n): return dict(os.environ, FDF_HOSTS=hosts_file(n), FDF_FACTS=T + "/%s/facts.json" % n, FDF_VAR=T + "/" + n, FDF_APPS=T + "/%s/apps" % n,
                           FROGNET_CHANNEL_SECRETS=T + "/%s/channel_secrets" % n, FDF_BIN=T + "/bin", FDF_APP_RESTART="true")
def serve(n): members[n] = subprocess.Popen([sys.executable, fa, "serve", APP], env=env_of(n), stdout=open(T + "/%s/app.log" % n, "a"), stderr=subprocess.STDOUT)
def gone(n, at):
    """machine n left the network of role host `at`: its tuples go"""
    for c in R[at].read("fdf-app", ""):
        if c["instance"].endswith("guid-" + n) and c["variable"] in ("can", "serving", "applied"): R[at].remove(c)
def dies(n):
    p = members.pop(n); p.kill(); p.wait()
    subprocess.run(["pkill", "-9", "-f", "worldshepherd-ram --listen 127.0.%d.1:" % IDX[n]]); gone(n, side[n])
def host_seen(n): return {v: k for k, v in (("a", "127.0.1.1"), ("b", "127.0.2.1"), ("c", "127.0.3.1"), ("d", "127.0.4.1"))}.get("", "") or next((m for m in "abcd" if hosts(n).get("%sHost.frognet" % APP) == "127.0.%d.1" % IDX[m]), None)
ADM = ["--admin", "boss:adm-2026"]
def waits(n="a"):
    rc, out = run(n, "waiting", APP); return "".join(sorted(l.split()[1][-1] for l in out.splitlines() if l.split()[:1] == ["WAITS"]))
def enters(host, frm):
    """does the RAM host on machine `host` take a session from machine `frm`?"""
    port = json.load(open(T + "/%s/apps/%s.json" % (host, APP)))["ports"]["general"]
    s = socket.socket(); s.settimeout(3)
    try:
        s.bind(("127.0.%d.1" % IDX[frm], 0)); s.connect(("127.0.%d.1" % IDX[host], port))
        tok = os.urandom(8).hex().encode(); f = b"FNW1" + bytes([0x50, len(tok)]) + tok
        s.sendall(len(f).to_bytes(4, "big") + f); s.settimeout(1)
        try: return s.recv(4) != b""
        except socket.timeout: return True                                    # it waits for the session's other sockets: it was let in
    except OSError: return False
    finally: s.close()
def all_see(who, m): return wait_for(lambda: all(host_seen(n) == m for n in who) or None, 25)[0]

try:
    rc, out = run("a", "config", APP, "general", "--host", "general=worldshepherd-ram", *ADM)
    for n in "bcd": run(n, "install", APP, *ADM)
    for n in "abcd": serve(n)
    check(rc == 0 and all_see("abcd", "d") and waits() == "", "1 as installed (admit): four machines, d serves, nobody waits")
    dies("b"); time.sleep(1); serve("b")
    check(wait_for(lambda: len(live(R["127.0.0.2"], "can")) == 4 or None)[0] and waits() == "" and enters("d", "b"), "2 admit: a machine restarts and is back in with no administrator action")

    rc, out = run("a", "reconnect", APP, "quarantine", *ADM); print("   ", out)
    ok = wait_for(lambda: all(json.load(open(T + "/%s/apps/%s.json" % (n, APP))).get("reconnect") == "quarantine" for n in "abcd") or None)[0]; time.sleep(1)
    check(rc == 0 and ok and waits() == "" and host_seen("a") == "d" and enters("d", "b"), "3 quarantine is set while the four are in: they stay in (waiting: %r)" % waits())
    rc, out = run("a", "reconnect", APP, "admit", "--admin", "boss:wrong")
    check(rc != 0, "4 somebody who is not its administrator changes nothing: %s" % out[-90:])

    dies("b"); time.sleep(1); serve("b")
    w = wait_for(lambda: waits() == "b" or None)[0]; time.sleep(1)
    check(w and not enters("d", "b") and enters("d", "a") and host_seen("a") == "d", "5 quarantine: b restarts, is listed as waiting, and d's RAM host takes no session from it (a's: taken)")
    dies("d"); time.sleep(1); serve("d")
    check(wait_for(lambda: waits() == "bd" or None)[0] and all_see("ac", "c") and not enters("c", "d"), "6 d, which served and ranks highest, restarts: it waits, it is not elected, and c serves (waiting: %r)" % waits())

    f = T + "/b/apps/%s.json" % APP; mine = json.load(open(f)); forged = dict(mine["signed"]); t = json.loads(forged["config"])
    t["admitted"]["n"] += 1; forged.update(config=json.dumps(t, sort_keys=True), seq=forged["seq"] + 1); R["127.0.0.2"].write("fdf-app", "config", APP, forged)
    open(T + "/b/%s.left" % APP, "w").write("{}"); time.sleep(3)
    check(not enters("c", "b") and "signature" in open(T + "/c/app.log").read(), "7 b writes itself an approval and forgets that it left: no machine takes the configuration, and c takes no session from it")
    R["127.0.0.2"].write("fdf-app", "config", APP, mine["signed"]); time.sleep(1)

    rc, out = run("a", "approve", APP, "node-b", *ADM); print("   ", out)
    check(rc == 0 and wait_for(lambda: enters("c", "b") or None)[0] and waits() == "d" and not enters("c", "d"), "8 b is approved by name: it is in, and d still waits")
    rc, out = run("a", "approve", APP, "all", *ADM)
    check(rc == 0 and all_see("abcd", "d") and waits() == "", "9 all are approved: nobody waits, and d is elected again")

    side["c"] = side["d"] = "127.0.0.3"
    for n in "cd": elect_on(n, "split")
    for _ in range(3): time.sleep(0.4); gone("c", "127.0.0.2"); gone("d", "127.0.0.2")     # (here they can still reach it; a call on its way when they left)
    check(all_see("ab", "b") and all_see("cd", "d"), "10 a split, a and b | c and d: each half runs the Role on its own machines (b serves one, d the other)")
    time.sleep(7)
    for n in "cd": side[n] = "127.0.0.2"
    for n in "abcd": elect_on(n, "merge")
    w = wait_for(lambda: waits() in ("ab", "cd") or None)[0]; time.sleep(2)
    check(w and host_seen("a") == "b" and host_seen("c") == "d" and not enters("b", "c") and not enters("d", "a"), "11 the merge: neither half enters the other's RAM or wins its election; one half waits for approval (%s)" % waits())
    rc, out = run("a", "approve", APP, "all", *ADM)
    check(rc == 0 and all_see("abcd", "d") and waits() == "" and wait_for(lambda: enters("d", "a") or None)[0], "12 one approval: all four are one Role again, on d")

    for n in "abcd": side[n] = "127.0.0.3"
    for n in "abcd": elect_on(n, "the SystemRam moves")
    time.sleep(8)
    check(waits() == "" and all_see("abcd", "d") and enters("d", "a"), "13 the SystemRam moves and nobody left: everyone stays in (waiting: %r)" % waits())

    for n in "abcd": dies(n)
    time.sleep(1)
    for n in "abcd": serve(n)
    w = wait_for(lambda: waits() == "abcd" or None)[0]
    check(w and wait_for(lambda: host_seen("a") is None or None)[0], "14 every machine restarts: all wait, and the Role has no RAM")
    rc, out = run("a", "approve", APP, "node-a", *ADM)
    check(rc == 0 and all_see("abcd", "a") and waits() == "bcd", "15 the first machine approved serves the RAM (a), the others wait")
    rc, out = run("a", "reconnect", APP, "admit", *ADM)
    check(rc == 0 and all_see("abcd", "d") and waits() == "" and wait_for(lambda: enters("d", "b") or None)[0], "16 back to admit: everyone is in")

    # the Role Admin app's real core at the real door
    J = os.path.join(H, "..", "..")
    CP = os.pathsep.join([os.path.join(J, "role-admin", "build", x) for x in ("frognet-ram.jar", "core", "test")])
    os.makedirs(T + "/door/www/dc"); shutil.copy(os.path.join(F, "www", "dc", "ram.php"), T + "/door/www/dc/"); json.dump({"apps": []}, open(T + "/door/www/dc/apps.json", "w"))
    open(T + "/door/fdf.env", "w").write("export RINA_RAM=127.0.0.1:1 FDF_BIN=%s FDF_VAR=%s FDF_HOSTS=%s FDF_FACTS=%s FROGNET_CORE=%s FDF_PY=%s\n" % (T + "/bin", T + "/a", hosts_file("a"), T + "/door/facts.json", os.environ["FROGNET_CORE"], os.environ["FDF_PY"]))
    json.dump({"name": "node-a", "guid": "guid-a", "role": "node", "addrs": [{"ip": frognet_tuples.my_ip(), "kind": "own"}]}, open(T + "/door/facts.json", "w"))
    DOOR = "127.0.0.1:%d" % free()
    procs.append(subprocess.Popen(["php", "-S", DOOR, "-t", T + "/door/www"], stdout=open(T + "/door.log", "w"), stderr=subprocess.STDOUT, env=dict(os.environ, PHP_CLI_SERVER_WORKERS="8")))
    time.sleep(0.7)
    drv = subprocess.Popen(["java", "-cp", CP, "RoleDriver"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(T + "/driver.log", "w"), text=True); procs.append(drv)
    evs = []
    def pump():
        for l in drv.stdout:
            try: evs.append(json.loads(l))
            except ValueError: pass
    threading.Thread(target=pump, daemon=True).start()
    def tell(**m): drv.stdin.write(json.dumps(m) + "\n"); drv.stdin.flush()
    def shown():
        s = [e for e in evs if e.get("ev") == "state"]
        return "".join(sorted(m["member"][-1] for m in s[-1]["machines"] if m["waits"])) if s and len(s[-1]["machines"]) == 4 else None
    tell(op="connect", door=DOOR, role=APP, user="boss", password="adm-2026")
    ok = wait_for(lambda: shown() == "" or None, 20)[0]
    tell(op="reconnect", how="quarantine")
    q = wait_for(lambda: all(json.load(open(T + "/%s/apps/%s.json" % (n, APP))).get("reconnect") == "quarantine" for n in "abcd") or None)[0]; time.sleep(2)
    check(ok and q and shown() == "" and waits() == "", "17 the Admin app sets quarantine: the four stay in (shown waiting: %r)" % shown())
    dies("b"); dies("d"); time.sleep(1); serve("b"); serve("d")
    w = wait_for(lambda: shown() == "bd" or None, 25)[0]
    check(w and waits() == "bd" and all_see("ac", "c"), "18 b and d restart: the Admin app shows both waiting (%r), as the console does" % shown())
    tell(op="approve", guids=["guid-d"])
    w = wait_for(lambda: shown() == "b" or None, 25)[0]
    check(w and all_see("acd", "d") and waits() == "b" and not enters("d", "b"), "19 d is approved there: it is in and serves again; b waits (%r)" % shown())
finally:
    for p in list(members.values()) + procs:
        if p.poll() is None: p.terminate()
    print("logs in", T)
print("RESULT", "PASS" if not FAILS else "FAIL: %d" % len(FAILS)); sys.stdout.flush(); os._exit(1 if FAILS else 0)
