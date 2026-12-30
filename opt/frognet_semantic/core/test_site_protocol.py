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
"""test_site_protocol.py -- [A_SITE_ACCEPTS_ONLY_ITS_OWN_MESSAGES_V1] the gate alone, with no network.  python3 core/test_site_protocol.py"""
import json, os, random, struct, subprocess, sys, tempfile
T = tempfile.mkdtemp(prefix="site-protocol-")
os.environ["FROGNET_SITE_PROTOCOL"], os.environ["FROGNET_SITE_PROTOCOL_LEARNED"] = T + "/p.json", T + "/learned.json"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import site_protocol as S
S._this_node = lambda ip: ip.startswith("127.")
IP, bad = "10.9.9.20", 0


def ok(cond, what):
    global bad
    bad += not cond
    print("  %s  %s" % ("ok  " if cond else "FAIL", what), flush=True)


def tool(*a):
    r = S.main(list(a))
    assert r == 0, a


def through(port, *pieces, ip=IP):
    """what the machine is given, or the refusal"""
    out = b""
    try:
        g = S.Gate(ip, port, "test")
        for p in pieces:
            out += g.feed(p)
    except S.Refused as e:
        return ("refused", out, str(e))
    return ("passed", out, "")


def js(unit, temp, state="run", **more):
    return json.dumps(dict({"unit": unit, "temp": temp, "state": state}, **more)).encode() + b"\n"


def modbus(tid, fn, addr, value):
    return struct.pack(">HHHBBHH", tid, 0, 6, 1, fn, addr, value)


def http(line, body=b"", ctype="application/json", more=b""):
    return line + b" HTTP/1.1\r\nHost: plant\r\n" + more + (b"Content-Type: %s\r\nContent-Length: %d\r\n" % (ctype.encode(), len(body)) if body else b"") + b"\r\n" + body


XML = b'<set unit="%d"><level>%s</level></set>\n'
ok(through(5020, b"anything")[0:2] == ("passed", b"anything"), "a machine with no protocol passes everything, as before")
tool("learn")
for k in range(5):
    assert through(5020, js(k, 20.5 + k), js(k, 21, "idle"))[0] == "passed"
    assert through(5021, XML % (k, b"%d" % k))[0] == "passed"
    assert through(502, modbus(k, 3, 100 + k, 2))[0] == "passed"
    assert through(8081, http(b"GET /status?unit=%d" % k), http(b"POST /set", b'{"level": %d}' % k))[0] == "passed"
    S.request(IP, 80, "GET", "/status?unit=%d" % k, {"Host": "plant", "Accept": "*/*"}, b"", "test")
through(5020, js(1, 1), b'{"stop": true}\n')            # seen once
tool("make", "--instances", "2")
tool("show")
S.firewall = lambda *a: None
tool("enforce", "lan0")
m = js(9, 88.25, "fault")
ok(through(5020, m, m)[1].count(b"fault") == 2, "json: a new message of a learned shape passes, byte for byte")
ok(through(5020, *[m[i:i + 1] for i in range(len(m))])[1] == m, "json: the same message arriving a byte at a time passes")
ok(through(5020, m[:-1] + m[:-1] + b"\n")[0] == "passed", "json: two messages in one piece pass")
ok(through(5020, m[:20])[:2] == ("passed", b""), "json: part of a message is held, and the machine is given none of it")
for what, x in [("a key it does not have", js(1, 2, x=1)), ("a string where a number goes", js("1", 2)), ("an object where a number goes", js({"a": 1}, 2)),
                ("a key given twice", b'{"unit": 1, "unit": 2, "temp": 3, "state": "run"}\n'), ("a number no JSON has", b'{"unit": 0x10, "temp": 3, "state": "run"}\n'),
                ("text that is not JSON", b"STOP ALL\n"), ("a message seen fewer times than asked", b'{"stop": true}\n')]:
    r = through(5020, x)
    ok(r[0] == "refused" and r[1] == b"", "json: %s is refused, and none of it reaches the machine" % what)
r = through(5020, m + b'{"stop": true}\n')
ok(r[0] == "refused" and r[1] == b"", "json: a good message with a bad one behind it in the same piece: refused")
ok(through(5021, XML % (77, b"12"))[0] == "passed" and through(5021, b'<set unit="1"><level>1</level><open/></set>\n')[0] == "refused", "xml: the shape passes; one with another element is refused")
ok(through(5021, b'<!DOCTYPE a [<!ENTITY b "c">]>' + XML % (1, b"1"))[0] == "refused", "xml: a document that declares its own entities is refused")
ok(through(502, modbus(700, 3, 101, 2))[0] == "passed" and through(502, modbus(1, 3, 9999, 2))[0] == "refused", "modbus: a read passes whatever its transaction number; one of a register the site was never seen to read is refused")
r = through(502, modbus(1, 6, 100, 1))
ok(r[0] == "refused" and r[1] == b"", "modbus: a WRITE, which the site never makes, is refused though it is the same length")
ok(through(502, modbus(1, 3, 100, 1)[:-1] + b"")[:2] == ("passed", b""), "modbus: a cut message is held")
ok(through(8081, http(b"GET /status?unit=44"))[0] == "passed" and through(8081, http(b"POST /set", b'{"level": 9}'))[0] == "passed", "http: both requests pass with other values")
for what, x in [("another path", http(b"GET /admin")), ("another method", http(b"DELETE /status?unit=1")), ("a query name it does not have", http(b"GET /status?unit=1&debug=1")),
                ("another body", http(b"POST /set", b'{"level": 9, "force": true}')), ("a header it does not have", http(b"GET /status?unit=1", more=b"X-HTTP-Method-Override: DELETE\r\n")),
                ("a body in chunks", http(b"GET /status?unit=1", more=b"Transfer-Encoding: chunked\r\n")), ("two lengths", http(b"POST /set", b'{"level": 9}', more=b"Content-Length: 3\r\n")),
                ("a bare line feed", b"GET /status?unit=1 HTTP/1.1\nHost: plant\n\n\r\n\r\n")]:
    r = through(8081, x)
    ok(r[0] == "refused" and r[1] == b"", "http: %s is refused" % what)


def p80(method, path, headers=None, body=b""):
    try:
        S.request(IP, 80, method, path, headers or {"Host": "plant", "Accept": "*/*"}, body, "test")
        return True
    except S.Refused:
        return False


ok(p80("GET", "/status?unit=71") and not p80("GET", "/admin") and not p80("POST", "/status?unit=1", body=b"x") and not p80("GET", "/status?unit=1", {"Host": "a\r\nX: y", "Accept": "*/*"}),
   "port 80: the learned request passes; another path, a body, and a header with a line end in it are refused")
ok(through(22, b"")[0] == "refused" and through(5020, m, ip="10.9.9.21")[0] == "refused", "a port the protocol does not have, and the same message for another machine: not even connected")
doc = json.load(open(S.FILE))
one = {(x["port"], x["shape"]["form"]): x["id"] for x in doc["messages"]}
tool("limit", one[(5020, "json")], "temp", "min=0", "max=100")
tool("limit", one[(5020, "json")], "state", "oneof=run,idle,fault")
tool("limit", one[(502, "binary")], "8:2", "min=100", "max=200")
ok(through(5020, js(1, 99.9))[0] == "passed" and through(5020, js(1, 101))[0] == "refused" and through(5020, js(1, 5, "purge"))[0] == "refused", "a value outside its limits is refused")
ok(through(502, modbus(1, 3, 150, 2))[0] == "passed" and through(502, modbus(1, 3, 201, 2))[0] == "refused", "modbus: an address outside its limits is refused")
open(T + "/stop", "wb").write(b'{"stop": true}\n')
tool("add", IP, "5020", T + "/stop")
ok(through(5020, b'{"stop": true}\n')[0] == "passed", "a rare operation added from a file passes, at once, with nothing restarted")
tool("open", IP, "443")
ok(through(443, b"\x16\x03\x01 anything")[1] == b"\x16\x03\x01 anything" and through(444, b"\x16\x03\x01")[0] == "refused", "a port the administrator opened takes anything; the one beside it does not")
rnd, leaked = random.Random(7), 0
goods = {5020: js(3, 40.5), 502: modbus(4, 3, 120, 2), 8081: http(b"GET /status?unit=3")}
for _ in range(20000):
    port = rnd.choice(list(goods)); x = bytearray(goods[port])
    for _k in range(rnd.randint(1, 3)):
        i = rnd.randrange(len(x)); x[i] = rnd.randrange(256)
    cut = rnd.randrange(len(x)); r = through(port, bytes(x[:cut]), bytes(x[cut:]))
    if r[1]:                                           # what did pass must be a message of the protocol, whole
        again = through(port, r[1])
        leaked += again[1] != r[1] or (port == 5020 and set(json.loads(r[1])) != {"unit", "temp", "state"}) or (port == 502 and r[1][7] != 3)
ok(leaked == 0, "20,000 damaged messages, cut anywhere: whatever passed is whole and is one of the protocol's (%d not)" % leaked)
os.rename(S.FILE, S.FILE + ".gone")
ok(through(5020, m)[0] == "refused", "the protocol's file is taken away while it is enforced: nothing is accepted")
os.rename(S.FILE + ".gone", S.FILE)
ok(through(5020, m)[0] == "passed", "and it is back when the file is")
open(S.FILE, "a").write("x")
ok(through(5020, m)[0] == "refused", "a file that cannot be read: nothing is accepted")
print("ALL PASS (%s)" % S.BUILD if not bad else "%d FAILED" % bad)
sys.exit(1 if bad else 0)
