# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""core/role_stream.py -- [A_ROLES_PORT_RIDES_THE_WIRE_V1] a connection to a Role's port, carried on the wire.

John W. Fawcett, 6 Dec 2026: "Each RAM client is a library on the client machines. Its job is to make the connection to
the RAM manager it is using. That happens on both sides of the wire, but the wire itself is set up between the proxy
and daemon." "The proxy captures a request coming across port X, vectors it to the handler for that port, builds the
bits for the wire, and puts them on. On the other side, the bits are pulled off the wire and sent to the handler,
where they, if the handler says to, run the local command. The proxy and daemon are a single connection between
machines, but they are by Role, and there can be multiples of those." And 30 Nov 2026: "We divert the previous port
specific traffic to use the permanent socket."

Until this, a program reached a Role's own RAM manager (WorldShepherd's, port 38035) by dialing that port on the other
machine itself: sockets beside the wire, and a second frame, a second way of giving them the Role's setting and
socket time limits were built for them (docs/ROLES-ON-THE-WIRE-DESIGN-20261206.md says what and why it is removed).

What this is:

  the definition   A Role that has a port of its own says so in <ROLES_DIR>/<role>-<port>.json on every machine that
                   has the Role: {"role", "port", "target_port", "target_host", "handler"}. `port` is what programs
                   dial; `target_port` (and `target_host`, when it is not the machine itself) is what is called on the
                   machine that hosts the Role's RAM: the Role's own RAM manager, or whatever else the Role names.
                   A machine with no such file knows nothing of the Role. "port_to" makes it a range of ports,
                   port..port_to (a Role that starts memories as it needs them takes their ports from its range).
                   "channel": "system" [A_ROLE_MAY_USE_THE_PORT_80_CHANNEL_V1]: the Role has no sequence or key of its
                   own on the wire; its connections cross in the system's own channel, the one port 80's traffic
                   crosses in, under the system's protocol, cipher and key.
  the handler      [THE_HANDLER_HANDLES_THE_ROLE_V1] John: "The port is not the role. The handler is identified and it
                   handles the role." The definition names the port's handler: <name>.py in core/handlers (placed
                   there by the Role's install) whose HANDLER is an object of a class derived from
                   core.unrest_handler.UnRESTHandler. The proxy and the daemon call its wire slot: role_on_the_wire(),
                   route(), far_target(). A definition that names none is handled by the base class itself.
  the diversion    On a machine that has the Role, a TCP connection to that port at another machine's address is
                   diverted to the proxy's Role listener (divert(), the firewall's nat table; a connection to this
                   machine's own address is not diverted: the RAM manager is here).
  the near end     (the proxy) The listener takes the diverted connection and reads the address and port the program
                   dialed. The port's definition names the handler. The handler says the Role, where it goes (route():
                   the RAM manager's machine; the address dialed unless the handler says otherwise) and who it came
                   from. Its bytes go on
                   the one framed connection to that machine as that Role's own sequence, under that Role's
                   protocol, cipher and key (core/channel_carrier.py, core/channel_frame.py): the frame, not this
                   file, seals them.
  the far end      (the daemon) What arrives for the Role is handed to the Role's target on that machine: a
                   connection to what the handler's far_target() says, when it says to. What the target sends back rides the same framed connection the
                   other way, on the sequence the near end named, as a held read's fire does
                   ([THE_FIRE_RIDES_THE_HOLDERS_CONNECTION_V1]): the far end never opens a connection toward a node.

A machine between the two that does not have the Role carries the framed connection's packets and cannot open them.
When the framed connection to the far machine ends, every program connection it carried is closed at both ends: that
closed socket is how a program learns its RAM is gone, and nothing here waits on a clock.

How much one Role has handed to the wire for one far machine and not yet seen written is bounded here (IN_FLIGHT
pieces), for each Role and each far machine apart: a busy Role does not hold up another on the same connection.

On the wire, inside the frame: MARK, one byte of kind, eight bytes naming the program connection, then
  OPEN   {"port": the port dialed, "from": "ip:port" of the program's end, "to": the address dialed}
  DATA   the bytes
  CLOSE  why, in words
  LEARN  [WHAT_COMES_IN_OVER_A_SOCKET_IS_CRACKED_V1] a piece of a shape the far end has not been sent: the template's
         number, its form (json, xml, binary), its parts, and this piece's values. The far end keeps the template
         under the number and rebuilds the piece (core/crack.py).
  VALS   a piece of a shape the far end has: the template's number and this piece's values (json, xml), or the runs
         where it differs from the template (binary). The far end rebuilds the piece.
  A piece that fills the read is a slice of something longer, not a message: it goes as DATA. Templates are kept
  for the framed connection, by each end for what it sends, and are used by every program connection it carries:
  messages on one framed connection for one Role arrive in the order they were handed to it, so a template is
  there before the first values that name it.
"""
import glob
import itertools
import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
from typing import Dict, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) if os.path.dirname(os.path.dirname(os.path.abspath(__file__))) not in sys.path else None
from core import crack as _crack
from core import site_protocol as _site

BUILD = "role-stream-v9-20261230a"
MARK = b"ROLESTRM\x01"
OPEN, DATA, CLOSE, LEARN, VALS = 1, 2, 3, 4, 5
TEMPLATE_BYTES = 8 * 1024 * 1024                   # of templates one end has sent on one framed connection; past it a new shape goes whole
PIECE = 32 * 1024
IN_FLIGHT = 64
ROLES_DIR = os.environ.get("FROGNET_ROLES_DIR") or "/etc/frognet/roles.d"
HANDLERS_DIR = os.environ.get("FDF_HANDLERS") or "/opt/frognet_semantic/core/handlers"   # where a Role's install places them (fdf_role.py)
LISTEN_PORT = int(os.environ.get("FROGNET_ROLE_STREAM_PORT", "18434"))
_HEAD = len(MARK) + 1 + 8


def in_the_role(role: str, far: str) -> bool:
    """[A_MACHINE_THAT_COMES_BACK_WAITS_FOR_ITS_ADMIN_V1] does the machine at the other end of this framed connection take part in
    the Role now? The RAM host behind sees only this machine's address, so it is decided here (fdf_admitted.py)."""
    p = os.environ.get("FDF_PY") or "/opt/fdf/lib/python"
    if p not in sys.path:
        sys.path.append(p)
    try:
        import fdf_admitted
    except ImportError:
        return True                                   # no Role is installed on a machine without fdf's library
    return fdf_admitted.allowed(role, far)


def say(text: str) -> None:
    print("[ROLE-STREAM] %s %s" % (BUILD, text), flush=True)


# ---------------------------------------------------------------- the definitions on this machine
def definitions() -> list:
    """the definitions on this machine: one for each port a Role has of its own (a Role with several RAM managers has
    several). Read when asked: a Role installed after this process started is there at the next connection."""
    out = []
    for path in sorted(glob.glob(os.path.join(ROLES_DIR, "*.json"))):
        try:
            with open(path) as f:
                d = json.load(f)
            role, port = str(d["role"]).lower(), int(d["port"])
        except (OSError, ValueError, KeyError, TypeError) as e:
            say("%s is not a Role's definition (%s: %s): not used" % (path, type(e).__name__, e))
            continue
        to = int(d.get("port_to") or port)
        if to < port:
            say("%s names ports %d to %d: not used" % (path, port, to))
            continue
        out.append({"role": role, "port": port, "port_to": to, "target_port": int(d.get("target_port") or 0), "target_host": str(d.get("target_host") or ""),
                    "handler": str(d.get("handler") or ""), "channel": str(d.get("channel") or ""),
                    "service_host": str(d.get("service_host") or "%sHost.frognet" % role)})
    return out


_handlers: Dict[str, object] = {}


def handler_of(d: dict):
    """[THE_HANDLER_HANDLES_THE_ROLE_V1] the handler a port's definition names: HANDLER in <HANDLERS_DIR>/<name>.py, an object
    of a class derived from core.unrest_handler.UnRESTHandler. A definition that names none is handled by the base
    class. A named handler that cannot be loaded is an error, said by the caller: nothing else handles the port."""
    from core.unrest_handler import UnRESTHandler
    name = d.get("handler") or ""
    if name not in _handlers:
        if not name:
            _handlers[name] = UnRESTHandler()
        else:
            import importlib.util
            path = os.path.join(HANDLERS_DIR, name + ".py")
            if not name.replace("_", "").isalnum() or not os.path.isfile(path):
                raise FileNotFoundError("the handler %r is not on this machine (%s)" % (name, path))
            spec = importlib.util.spec_from_file_location("frognet_role_handler_" + name, path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            h = getattr(mod, "HANDLER", None)
            if not isinstance(h, UnRESTHandler):
                raise TypeError("HANDLER in %s is not an object of a class derived from core.unrest_handler.UnRESTHandler" % path)
            _handlers[name] = h
            say("the handler %s (%s) is loaded; it handles the Role %s" % (name, type(h).__name__, h.role_on_the_wire(d)))
    return _handlers[name]


def role_of_port(port: int, role: str = "") -> Optional[dict]:
    """the definition that names this port (and, when given, this Role)"""
    hits = [dict(d, dialed_port=int(port)) for d in definitions() if d["port"] <= int(port) <= d["port_to"] and (not role or d["role"] == role.lower())]
    if len(hits) > 1:
        # (the ruling of 30 Nov: two Roles that name one port on a machine are a configuration error; no rule picks)
        say("the Roles %s all name port %d on this machine: that is a configuration error and none of them is served on it"
            % (", ".join(sorted(h["role"] for h in hits)), port))
        return None
    return hits[0] if hits else None


def define(role: str, port: int, target_port: Optional[int] = None, handler: str = "", target_host: str = "", channel: str = "", port_to: int = 0, service_host: str = "") -> str:
    """write this machine's definition of one port of a Role (the Role's install does this); returns the file"""
    os.makedirs(ROLES_DIR, exist_ok=True)
    path = os.path.join(ROLES_DIR, "%s-%d.json" % (role.lower(), int(port)))
    text = json.dumps({"role": role.lower(), "port": int(port), "port_to": int(port_to or port), "target_port": int(target_port or 0), "target_host": target_host,
                       "handler": handler, "channel": channel, "service_host": service_host or "%sHost.frognet" % role.lower()}, sort_keys=True)
    try:
        if open(path).read() == text:
            return path
    except OSError:
        pass
    tmp = path + ".new"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)
    return path


def undefine(role: str, keep_ports=()) -> list:
    """remove this machine's definitions of a Role's ports that are not in keep_ports (the Role no longer has them)"""
    gone = []
    for path in glob.glob(os.path.join(ROLES_DIR, "%s-*.json" % role.lower())):
        try:
            port = int(os.path.basename(path)[len(role) + 1:-5])
        except ValueError:
            continue
        if port not in keep_ports:
            os.remove(path); gone.append(port)
    return gone


# ---------------------------------------------------------------- the diversion
def _rule(chain: str, port, lan: str = "") -> list:
    r = ["-t", "nat", chain, "-p", "tcp", "-d", "10.0.0.0/8", "--dport", str(port), "-m", "addrtype", "!", "--dst-type", "LOCAL",
         "-j", "REDIRECT", "--to-ports", str(LISTEN_PORT)]
    return r[:3] + (["-i", lan] if lan else []) + r[3:]


def divert(lan_ifaces=()) -> list:
    """[A_ROLES_PORT_RIDES_THE_WIRE_V1] the firewall rules that divert every defined Role's port to the proxy's Role
    listener: what this machine's own programs dial (OUTPUT) and what arrives from each network it is the gateway of
    (PREROUTING; John: "FrogNet Hosts are the gateway machines for their networks and they will trap ALL traffic from
    the entire network"; with no device named, every device). A connection to one of this machine's own addresses is
    left alone. Each rule is added if it
    is not there. Returns what was done, in words."""
    done = []
    for d in definitions():
        for chain, lan in [("OUTPUT", ""), ("PREROUTING", "")] + [("PREROUTING", i) for i in lan_ifaces if i]:
            ports = str(d["port"]) if d["port_to"] == d["port"] else "%d:%d" % (d["port"], d["port_to"])
            rule = _rule(chain, ports, lan)
            there = subprocess.run(["iptables", "-w"] + rule[:2] + ["-C"] + rule[2:], capture_output=True).returncode == 0
            if not there:
                r = subprocess.run(["iptables", "-w"] + rule[:2] + ["-A"] + rule[2:], capture_output=True, text=True)
                done.append("%s port %s (%s%s): %s" % (d["role"], ports, chain, " from " + lan if lan else "",
                                                      "diverted to the proxy's Role listener" if r.returncode == 0 else "NOT diverted: " + (r.stderr or "").strip()[:160]))
    for line in done:
        say(line)
    return done


# ---------------------------------------------------------------- one program connection, at either end
class _Conn:
    def __init__(self, cid: bytes, role: str, sock: socket.socket, send, what: str, link=None, port: int = 0):
        self.cid, self.role, self.sock, self.send, self.what, self.link, self.port = cid, role, sock, send, what, link, port
        self.n_wire, self.forms = 0, {}               # what this end put on the wire for it, and as what
        self.out = queue.Queue()                      # what the far end sent, for this end's socket, in order
        self.closed = threading.Event()
        self.flight = threading.Semaphore(IN_FLIGHT)
        self.n_in = self.n_out = 0
        threading.Thread(target=self._write, daemon=True, name="role-stream-write").start()

    def _write(self) -> None:
        while True:
            piece = self.out.get()
            if piece is None:
                break
            try:
                self.sock.sendall(piece)
            except OSError as e:
                self.end("this end's socket could not be written (%s)" % e, tell=True)
                return
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()

    def read(self) -> None:
        """this end's socket, read until it ends; each piece handed to the wire"""
        why = "the program's end closed"
        try:
            while not self.closed.is_set():
                piece = self.sock.recv(PIECE)
                if not piece:
                    break
                self.n_in += len(piece)
                self.flight.acquire()                 # this Role's own bound for this far machine's connection
                kind, body, form, then = _shaped(self.link, self.port, piece)
                self.send(kind, self.cid, body, self.flight.release)
                if then:
                    then()                            # the template is the far end's from here: after it was handed to the wire
                self.n_wire += len(body)
                self.forms[form] = self.forms.get(form, 0) + 1
                _count(self.port, form, len(piece), len(body))
        except OSError as e:
            why = "this end's socket ended (%s)" % e
        except ConnectionError as e:
            why = "the framed connection ended (%s)" % e
        self.end(why, tell=True)

    def end(self, why: str, tell: bool) -> None:
        if self.closed.is_set():
            return
        self.closed.set()
        _forget(self)
        if tell:
            try:
                self.send(CLOSE, self.cid, why.encode("utf-8", "replace")[:400], None)
            except ConnectionError:
                pass
        self.out.put(None)
        say("%s: %s: ended (%s); %d bytes this way, %d that way; this way went on the wire as %d bytes (%s)"
            % (self.role, self.what, why, self.n_in, self.n_out, self.n_wire, ", ".join("%d %s" % (n, f) for f, n in sorted(self.forms.items())) or "nothing"))


_lock = threading.Lock()
_conns: Dict[Tuple[int, bytes], _Conn] = {}           # (the framed connection, the program connection's name) -> it
_of_link: Dict[int, set] = {}


def _keep(link, c: _Conn) -> None:
    with _lock:
        _conns[(id(link), c.cid)] = c
        _of_link.setdefault(id(link), set()).add(c.cid)
        c.link_id = id(link)


def _forget(c: _Conn) -> None:
    with _lock:
        _conns.pop((getattr(c, "link_id", 0), c.cid), None)
        _of_link.get(getattr(c, "link_id", 0), set()).discard(c.cid)


def link_ended(link, why: str) -> None:
    """the framed connection ended: every program connection it carried is closed here (core/channel_carrier.py calls)"""
    with _lock:
        mine = [_conns.get((id(link), cid)) for cid in list(_of_link.pop(id(link), ()))]
    for c in mine:
        if c is not None:
            c.end("the framed connection to the other machine ended: %s" % why, tell=False)


# ---------------------------------------------------------------- [WHAT_COMES_IN_OVER_A_SOCKET_IS_CRACKED_V1]
_ports: Dict[int, dict] = {}                          # this process: port -> what it has carried, for the site's Admin


def _count(port: int, form: str, read: int, wire: int) -> None:
    p = _ports.setdefault(port, {"pieces": 0, "read": 0, "wire": 0, "forms": {}})
    p["pieces"] += 1
    p["read"] += read
    p["wire"] += wire
    p["forms"][form] = p["forms"].get(form, 0) + 1


def ports_seen() -> dict:
    """{port: {"pieces", "read", "wire", "forms"}}: what this process has put on the wire, by the port it was for"""
    return {k: dict(v, forms=dict(v["forms"])) for k, v in list(_ports.items())}


def _shaped(link, port: int, piece: bytes):
    """A piece as it goes on the wire: (the kind, the body, what it went as, what to do once it is handed over)."""
    if link is None or len(piece) >= PIECE:
        return DATA, piece, "whole (part of something longer)" if link is not None else "whole", None
    sent = link.__dict__.setdefault("_rs_sent", {})
    form, parts, values = _crack.crack(piece)
    fill = _crack.MODE[form] == _crack.FILL
    key = (port, form, tuple(parts)) if fill else (port, form, len(piece))
    have = sent.get(key)
    if have is not None:
        if fill:
            return VALS, _crack.put_n(have[0]) + _crack.put_list(values), _crack.NAME[form] + " values", None
        the_runs = _crack.runs(have[1], piece)
        if the_runs is None:
            return DATA, piece, "whole (binary, unlike its template)", None
        return VALS, _crack.put_n(have[0]) + the_runs, "binary runs", None
    size = sum(len(x) for x in parts)
    if link.__dict__.get("_rs_sent_bytes", 0) + size > TEMPLATE_BYTES:
        if not link.__dict__.get("_rs_said_full"):
            link._rs_said_full = True
            say("the templates sent on the framed connection to %s have reached %d bytes: a shape it has not been sent goes whole from here" % (link.far[0], TEMPLATE_BYTES))
        return DATA, piece, "whole (no room for its template)", None
    number = next(link.__dict__.setdefault("_rs_numbers", itertools.count(1)))

    def then():
        link._rs_sent_bytes = link.__dict__.get("_rs_sent_bytes", 0) + size
        sent[key] = (number, piece if not fill else None)
    return LEARN, _crack.put_n(number) + bytes([form]) + _crack.put_list(parts) + _crack.put_list(values), _crack.NAME[form] + " template", then


def _rebuilt(link, kind: int, body: bytes) -> bytes:
    """The piece a LEARN or a VALS stands for."""
    got = link.__dict__.setdefault("_rs_got", {})
    number, at = _crack.get_n(body, 0)
    if kind == LEARN:
        form = body[at]
        parts, at = _crack.get_list(body, at + 1)
        values, at = _crack.get_list(body, at)
        got[number] = (form, parts)
        return _crack.fill(parts, values) if _crack.MODE[form] == _crack.FILL else parts[0]
    have = got.get(number)
    if have is None:
        raise ValueError("values for template %d, which this end was not sent" % number)
    if _crack.MODE[have[0]] == _crack.FILL:
        return _crack.fill(have[1], _crack.get_list(body, at)[0])
    return _crack.over(have[1][0], body[at:])


def _unit(kind: int, cid: bytes, payload: bytes) -> bytes:
    return MARK + bytes([kind]) + cid + payload


def arrived(link, role: str, stream: int, payload: bytes, server: bool) -> None:
    """a Role-stream message opened on a framed connection (core/channel_carrier.py calls, on the connection's reader)"""
    kind, cid, body = payload[len(MARK)], payload[len(MARK) + 1:_HEAD], payload[_HEAD:]
    if kind == OPEN:
        if server:
            _open_far(link, role, stream, cid, body)
        return
    with _lock:
        c = _conns.get((id(link), cid))
    if c is None:
        return                                        # ended here already: what was still on the wire for it is dropped
    if kind in (LEARN, VALS):
        try:
            body, kind = _rebuilt(link, kind, body), DATA
        except Exception as e:
            say("%s: %s: what arrived could not be rebuilt (%s: %s)" % (c.role, c.what, type(e).__name__, e))
            c.end("what arrived from the other end could not be rebuilt (%s)" % e, tell=True)
            return
    if server and getattr(c, "of", "") and time.monotonic() - c.asked > 1:      # still in the Role? asked at most once a second
        c.asked = time.monotonic()
        if not in_the_role(c.of, link.far[0]):
            c.end("%s is not in the Role %r now" % (link.far[0], c.of), tell=True)
            return
    if kind == DATA and getattr(c, "gate", None) is not None:
        # [A_SITE_ACCEPTS_ONLY_ITS_OWN_MESSAGES_V1] what goes to a machine of this node's site is one of the site's messages, or
        # nothing of it goes (core/site_protocol.py)
        try:
            body = c.gate.feed(body)
        except _site.Refused:                          # why is in this node's log; the sender is not told what would pass
            c.end("refused by the site's protocol", tell=True)
            return
        if not body:
            return                                    # part of a message: held until it is whole
    if kind == DATA:
        c.n_out += len(body)                          # counted as it arrives: the ending line is said before the writer is done
        c.out.put(body)
    elif kind == CLOSE:
        c.end("the other end: " + body.decode("utf-8", "replace"), tell=False)


# ---------------------------------------------------------------- the far end (the daemon)
def _open_far(link, role: str, stream: int, cid: bytes, body: bytes) -> None:
    wire = role                                       # the Role it crossed under ("" is the system's own channel)

    def back(kind, cid_, piece, sent):                # on the sequence the near end named for this Role
        link.submit_on(stream, wire, _unit(kind, cid_, piece))
        if sent:
            sent()
    try:
        ask = json.loads(body.decode("utf-8"))
        d = role_of_port(int(ask.get("port") or 0))
        if d is None and not role and ask.get("remote_ip"):
            # [A_PORT_NO_ROLE_NAMES_CROSSES_AS_PORT_80_DOES_V1] no Role on this machine names the port, it crossed in the
            # system's channel, and the frame said where it is for: the Remote IP and Remote Port the host dialed
            to, port = str(ask["remote_ip"]), int(ask["remote_port"])
            if to.startswith("127.") or to in ("0.0.0.0", "localhost"):
                raise ValueError("the Remote IP %s is this machine's own loopback: not handed on" % to)
            role = "no Role names port %d (port 80's channel)" % port
            gate = None if _site._this_node(to) else _site.Gate(to, port, "%s (%s)" % (ask.get("from"), link.far[0]))
            s = _marked_connection((to, port))
        else:
            if d and not in_the_role(d["role"], link.far[0]):
                raise ValueError("%s is not in the Role %r now: it waits for its administrator's approval" % (link.far[0], d["role"]))
            h = handler_of(d) if d else None
            if h is None or h.role_on_the_wire(d) != role:    # it crossed under this Role's key: only this Role's port is its
                raise ValueError("this machine does not have %s on port %s" % ("the Role %r" % role if role else "a Role that uses the system's channel", ask.get("port")))
            role = d["role"] + ("" if role else " (in the system's channel)")      # from here on, the name it is said by
            target = h.far_target(ask, d)
            if target is None:
                raise ValueError("the Role's handler says it is not handed on")
            to, port = target
            gate = None if _site._this_node(to) else _site.Gate(to, port, "%s (%s)" % (ask.get("from"), link.far[0]))
            s = socket.create_connection((to, port), timeout=10)
            s.settimeout(None)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except _site.Refused:
        back(CLOSE, cid, b"refused by the site's protocol", None)
        return
    except Exception as e:                            # the handler is the Role's own code: whatever it raises is said
        say("%s: a connection from %s for %s was NOT handed on: %s" % (role, link.far[0], body[:120].decode("utf-8", "replace"), e))
        back(CLOSE, cid, ("the far machine did not hand it on: %s" % e).encode("utf-8", "replace")[:400], None)
        return
    c = _Conn(cid, role, s, back, "from %s (%s) to %s:%d" % (link.far[0], ask.get("from"), to, port), link, int(ask.get("port") or port))
    c.of, c.asked, c.gate = (d["role"] if d else ""), time.monotonic(), gate
    _keep(link, c)
    say("%s: a connection from %s (the program at %s) is handed to %s:%d%s" % (role, link.far[0], ask.get("from"), to, port, " on this machine" if to == ask.get("to") else ""))
    threading.Thread(target=c.read, daemon=True, name="role-stream-far-read").start()


# ---------------------------------------------------------------- the near end (the proxy)
def _is_this_machine(addr: str) -> bool:
    try:
        t = socket.socket(); t.bind((addr, 0)); t.close()
        return True
    except OSError:
        return False


def _splice(a: socket.socket, b: socket.socket) -> None:
    """two sockets on this machine, each one's bytes written to the other until either ends"""
    def copy(src, dst):
        try:
            while True:
                piece = src.recv(PIECE)
                if not piece:
                    break
                dst.sendall(piece)
        except OSError:
            pass
        for x in (src, dst):
            try: x.shutdown(socket.SHUT_RDWR)
            except OSError: pass
    t = threading.Thread(target=copy, args=(b, a), daemon=True, name="role-stream-local")
    t.start(); copy(a, b); t.join()
    a.close(); b.close()


class NearEnd:
    """the proxy's Role listener: every diverted Role connection arrives here"""

    def __init__(self, carrier_for_role, daemon_port: int, bind: str = "0.0.0.0", port: int = LISTEN_PORT):
        self.carrier_for_role, self.daemon_port = carrier_for_role, int(daemon_port)
        self.ls = socket.socket()
        self.ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.ls.bind((bind, port))
        self.ls.listen(256)
        threading.Thread(target=self._accept, daemon=True, name="role-stream-listen").start()
        say("[A_ROLES_PORT_RIDES_THE_WIRE_V1] the proxy's Role listener is on %s:%d; the Roles with a port of their own on "
            "this machine: %s" % (bind, port, ", ".join("%s (port %d)" % (d["role"], d["port"]) for d in definitions()) or "none"))

    def _accept(self) -> None:
        while True:
            try:
                s, peer = self.ls.accept()
            except OSError:
                return
            threading.Thread(target=self._taken, args=(s, peer), daemon=True, name="role-stream-near").start()

    def _taken(self, s: socket.socket, peer) -> None:
        from proxy.dialed import dialed_destination
        dialed = dialed_destination(s)
        d = role_of_port(dialed[1]) if dialed else None
        if dialed is None:
            say("a connection from %s:%d was made to this listener itself and not diverted to it: closed" % (peer[0], peer[1]))
            s.close()
            return
        if d is None:
            return self._no_role(s, peer, dialed)
        role = d["role"]
        try:
            h = handler_of(d)
            wire = h.role_on_the_wire(d)              # "" is the system's own channel [A_ROLE_MAY_USE_THE_PORT_80_CHANNEL_V1]
            role = (wire or d["role"]) + ("" if wire else " (in the system's channel)")
            came_from, q = h.route(dialed, peer, d)
            if _is_this_machine(q):                   # the Role's RAM host is this machine: nothing crosses the wire
                target = h.far_target({"port": dialed[1], "from": came_from, "to": q}, d)
                if target is None:
                    raise ValueError("the Role's handler says it is not handed on")
                far = socket.create_connection(target, timeout=10)
                far.settimeout(None)
                say("%s: the connection from %s is for this machine, the Role's service host (%s): handed to %s:%d here" % (role, came_from, d["service_host"], target[0], target[1]))
                _splice(s, far)
                return
            carrier = self.carrier_for_role(wire)
            link = carrier._link_to((q, self.daemon_port))
        except Exception as e:
            say("%s: the connection %s:%d made to %s:%d could not be put on the wire (%s: %s): closed" % (role, peer[0], peer[1], dialed[0], dialed[1], type(e).__name__, e))
            s.close()
            return
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        cid = os.urandom(8)

        def send(kind, cid_, piece, sent):
            link.submit(wire, _unit(kind, cid_, piece), (lambda _pid: sent()) if sent else None)
        c = _Conn(cid, role, s, send, "%s to the RAM manager at %s (dialed %s:%d)" % (came_from, q, dialed[0], dialed[1]), link, dialed[1])
        _keep(link, c)
        try:
            send(OPEN, cid, json.dumps({"port": dialed[1], "from": came_from, "to": q}).encode(), None)
        except ConnectionError as e:
            c.end("the framed connection to %s ended before it was used (%s)" % (q, e), tell=False)
            return
        say("%s: the connection from %s goes through the RAM manager at %s, on the framed connection to that machine" % (role, came_from, q))
        c.read()


    def _no_role(self, s: socket.socket, peer, dialed) -> None:
        """[A_PORT_NO_ROLE_NAMES_CROSSES_AS_PORT_80_DOES_V1] (John Fawcett, 12 Dec 2026: "Trap all ports ... forward to the
        right place on the other side. Over the wire, they're using the proxy and daemon to send, and encrypting on
        the fly like everything else." "To the message going on the wire, we need to add a Remote IP and Remote Port
        pair of parameters that, if set, are where we send ... That is set on the fly from the incoming request."
        "Those go within the sealed frame." "If there is a Role for a specific port, then we use the data in the
        role ... Without such a specification, we take the same protocols as port 80.")
        A connection to a port no Role on this machine names, trapped from this node's LAN. It crosses in the
        system's own channel, the one port 80's traffic crosses in, to the node that serves the dialed address's
        subnet (core/subnet_node.py). Its OPEN, inside the sealed frame, carries the Remote IP and Remote Port: the
        address and port the host dialed. The far node connects there."""
        from core import subnet_node
        came_from, q, what = "%s:%d" % (peer[0], peer[1]), subnet_node.node_of(dialed[0]), "no Role names port %d (port 80's channel)" % dialed[1]
        try:
            if _is_this_machine(q):                   # the dialed address is on this node's own subnet: nothing crosses the wire
                far = _marked_connection((dialed[0], dialed[1]))
                say("%s: the connection from %s to %s:%d is on this node's own subnet: handed to it here" % (what, came_from, dialed[0], dialed[1]))
                _splice(s, far)
                return
            carrier = self.carrier_for_role("")
            link = carrier._link_to((q, self.daemon_port))
        except Exception as e:
            say("%s: the connection %s made to %s:%d could not be put on the wire (%s: %s): closed" % (what, came_from, dialed[0], dialed[1], type(e).__name__, e))
            s.close()
            return
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        cid = os.urandom(8)

        def send(kind, cid_, piece, sent):
            link.submit("", _unit(kind, cid_, piece), (lambda _pid: sent()) if sent else None)
        c = _Conn(cid, what, s, send, "%s to %s:%d through the node at %s" % (came_from, dialed[0], dialed[1], q), link, dialed[1])
        _keep(link, c)
        try:
            send(OPEN, cid, json.dumps({"port": dialed[1], "from": came_from, "to": q, "remote_ip": dialed[0], "remote_port": dialed[1]}).encode(), None)
        except ConnectionError as e:
            c.end("the framed connection to %s ended before it was used (%s)" % (q, e), tell=False)
            return
        say("%s: the connection from %s to %s:%d goes on the framed connection to the node at %s, which is told the Remote IP and Remote Port"
            % (what, came_from, dialed[0], dialed[1], q))
        c.read()


_SO_MARK, _MARK_VALUE = 36, 1


def _marked_connection(to) -> socket.socket:
    """a connection this node itself makes to a host for a trapped connection. It carries the node's own mark, as the
    daemon's requests do (daemon/upstream/client.py), so the node's firewall does not divert it back to the proxy."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(10)
    s.setsockopt(socket.SOL_SOCKET, _SO_MARK, _MARK_VALUE)
    s.connect(to)
    s.settimeout(None)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return s


WIRE_PORTS = (9009,)                                   # the daemon's own port: the wire itself is never trapped


def divert_lan(lan_ifaces) -> list:
    """[A_PORT_NO_ROLE_NAMES_CROSSES_AS_PORT_80_DOES_V1] every TCP port from each LAN this node is the gateway of, to any
    FrogNet address that is not this node's own, is diverted to the proxy's Role listener. Port 80 is not: it has
    its own rule, to the proxy's HTTP listener (etc/setup_iptables), and stays there. The daemon's own port is not:
    the wire is never trapped. A port a Role names is taken by the same listener, which finds the Role. Each rule is
    added if it is not there. Returns what was done, in words."""
    done = []
    for lan in [i for i in lan_ifaces if i]:
        rule = ["-t", "nat", "PREROUTING", "-i", lan, "-p", "tcp", "-d", "10.0.0.0/8", "-m", "multiport", "!", "--dports",
                ",".join(str(p) for p in (80,) + WIRE_PORTS), "-m", "addrtype", "!", "--dst-type", "LOCAL", "-j", "REDIRECT", "--to-ports", str(LISTEN_PORT)]
        there = subprocess.run(["iptables", "-w"] + rule[:2] + ["-C"] + rule[2:], capture_output=True).returncode == 0
        if not there:
            r = subprocess.run(["iptables", "-w"] + rule[:2] + ["-A"] + rule[2:], capture_output=True, text=True)
            done.append("every TCP port from %s but 80 and %s: %s" % (lan, ", ".join(str(p) for p in WIRE_PORTS),
                        "diverted to the proxy's Role listener" if r.returncode == 0 else "NOT diverted: " + (r.stderr or "").strip()[:160]))
    for line in done:
        say(line)
    return done


if __name__ == "__main__":
    # the Role's install and the node's firewall script: python3 role_stream.py divert [LAN_IFACE ...]
    #                                                    python3 role_stream.py divert-lan LAN_IFACE [...]   (every port of a LAN)
    #                                                    python3 role_stream.py define ROLE PORT [TARGET_PORT [HANDLER [TARGET_HOST [CHANNEL [SERVICE_HOST]]]]]
    #                                                    python3 role_stream.py ports ROLE [PORT[=SERVICE_HOST] | FROM-TO ...] [--handler NAME] [--system-channel]
    if sys.argv[1:2] == ["divert"]:
        divert(sys.argv[2:])
    elif sys.argv[1:2] == ["divert-lan"] and len(sys.argv) >= 3:
        divert_lan(sys.argv[2:])
    elif sys.argv[1:2] == ["define"] and len(sys.argv) >= 4:
        print(define(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) > 4 else None, *sys.argv[5:8], service_host=(sys.argv[8] if len(sys.argv) > 8 else "")))
    elif sys.argv[1:2] == ["ports"] and len(sys.argv) >= 3:       # ROLE PORT...: exactly these are the Role's ports here
        args, hname, chan = sys.argv[3:], "", ""
        if "--handler" in args:
            i = args.index("--handler"); hname = args[i + 1]; del args[i:i + 2]
        if "--system-channel" in args:                # [A_ROLE_MAY_USE_THE_PORT_80_CHANNEL_V1]
            args.remove("--system-channel"); chan = "system"
        names = {p.split("=")[0]: p.split("=", 1)[1] for p in args if "=" in p}      # PORT=SERVICE_HOST
        args = [p.split("=")[0] for p in args]
        spans = [(int(p.split("-")[0]), int(p.split("-")[-1])) for p in args]       # PORT or FROM-TO
        for (lo, hi), p in zip(spans, args):
            define(sys.argv[2], lo, handler=hname, channel=chan, port_to=hi, service_host=names.get(p, ""))
        gone = undefine(sys.argv[2], [lo for lo, _hi in spans])
        divert()
        print("%s: port(s) %s on this machine%s%s%s" % (sys.argv[2], ", ".join(args) or "none", ", handled by %s" % hname if hname else "",
                                                       ", in the system's channel (port 80's)" if chan else "", "; no longer %s" % gone if gone else ""))
    else:
        sys.exit("usage: role_stream.py divert [LAN_IFACE ...] | define ROLE PORT [TARGET_PORT [HANDLER [TARGET_HOST [CHANNEL [SERVICE_HOST]]]]] | ports ROLE [PORT[=SERVICE_HOST] | FROM-TO ...] [--handler NAME] [--system-channel]")
