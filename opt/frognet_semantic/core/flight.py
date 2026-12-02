#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""core/flight.py -- [EVERYTHING_IS_RECORDED_V1] the flight record of one Python process.

John, 1 Dec 2026: "I am not putting in another change until you stick in enough logging that you can tell what the
fuck is going on at any given point in time from the logs alone. Put them on a fucking switch." And: "Don't just
instrument what you *think* the problem is, because you're wrong. When I say I want you to instrument EVERYTHING, I
mean fucking EVERYTHING."

So nothing here is chosen by a guess at the fault. What is recorded is recorded by mechanism, for every FrogNet
Python process that calls start(), whatever the process does:

  level     what is written                                                                    how
  events    the process starting and ending; every thread starting and ending; every            hooks on the
            exception that ends a thread or the process; every socket opened, connected,        interpreter and on
            accepted and closed, with the kernel's own counters for it (TCP_INFO) at the        the socket class:
            close; every read that found the far end gone (end of stream, reset, timed out);    no call site is
            every time the process did not run when it was due (a stall), with how long;        picked by hand
            once a second: its threads, memory, descriptors and CPU; and whatever a caller
            says with ev()
  io        events, and every send and receive on every socket: bytes, how long it took,        the same hook
            what it raised
  calls     io, and every call and return of every function in FrogNet's own files, with        sys.setprofile on
            its arguments and how long it ran                                                   every thread

THE SWITCH is the first word of /etc/frognet/flight (FROGNET_FLIGHT_SWITCH names another file): off, events, io or
calls. No file: events. It is read again whenever the file changes (looked at no more than once a second), so the
level is changed on a running node with no restart:   echo calls > /etc/frognet/flight

WHERE: /var/lib/frognet/flight/<node>.<what>.<pid>.log (FROGNET_FLIGHT_DIR), one file a process, so that nothing two
processes write is ever interleaved; core/flight_show.py merges the files of a node, and of several nodes, into one
record in time order. A file is closed at FROGNET_FLIGHT_MB (64) megabytes and one earlier one kept (.1): at "calls"
that is the last seconds, at "events" days. A line:
    2026-12-01 16:14:51.123456 Seattle3B proxy[1511] thr=reader-10.28.28.1 sock.eof fd=41 peer=10.28.28.1:9009 ...

SECRETS ARE NOT WRITTEN. A value is written only when it is a number, a truth value, None, or a short text whose
name and content do not look like a secret; every other value (bytes, long text, anything named key, secret, pass,
token, mac, seed, verifier, admin) is written as its type, its length and the first 8 characters of its SHA-256.
What a socket carries is never written: only how many bytes.
"""
from __future__ import annotations

import atexit
import collections
import os
import socket as _socket
import struct
import sys
import threading
import time

BUILD = "flight-v5-20261202a"
LEVELS = {"off": 0, "events": 1, "io": 2, "calls": 3, "pedantic": 3}       # pedantic: another word for calls
SWITCH = os.environ.get("FROGNET_FLIGHT_SWITCH", "/etc/frognet/flight")
DIR = os.environ.get("FROGNET_FLIGHT_DIR", "/var/lib/frognet/flight")
CAP = int(float(os.environ.get("FROGNET_FLIGHT_MB", "64")) * 1024 * 1024)
ROOTS = tuple(x for x in (os.environ.get("FROGNET_FLIGHT_ROOTS") or "/opt/frognet_semantic:/opt/fdf").split(":") if x)
_SECRET = ("key", "secret", "pass", "pw", "token", "mac", "seed", "verifier", "admin", "auth", "cred", "priv")

_level = 0
_what = ""
_node = ""
_fd = -1
_size = 0
_path = ""
_lock = threading.Lock()
# [A_LINE_IS_PUT_ON_THE_DISK_BY_ONE_THREAD_OF_ITS_OWN_V1] (Seattle3B, 2 Dec 2026; John: "Logging should be done through a
# separate output thread that takes a queue.") Before, the thread a thing happened in wrote its line to the file itself,
# under a lock: when the disk was busy, every thread with something to record waited for the disk and for each other.
# Now a line is put on _q and its thread goes on; one thread, flight-write, takes lines off and writes them, many in one
# write. What does not go through the queue: the lines written with force (process.start, process.end, an exception,
# a level change) are on the disk before the call returns; so is every line once the interpreter is exiting. The queue
# holds at most QMAX lines: past that the thread that has a line waits for room -- no line is dropped.
_q = collections.deque()
_q_have, _q_room = threading.Event(), threading.Event()
_q_pid = 0                          # the process whose flight-write thread is running: no other puts lines on _q
QMAX = 20000
_switch_seen = (0.0, None)          # (when looked, its mtime)
_started = False
_real_socket = _socket.socket
_tl = threading.local()


def node_name() -> str:
    """the node's name; in a named network namespace (a machine of the simulator: `ip netns exec NAME`), that name"""
    try:
        me = os.stat("/proc/self/ns/net")
        for n in os.listdir("/run/netns"):
            st = os.stat(os.path.join("/run/netns", n))
            if (st.st_dev, st.st_ino) == (me.st_dev, me.st_ino):
                return "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in n)[:60]
    except OSError:
        pass
    h = _socket.gethostname()
    return h.split(".", 1)[1] if h.startswith("FrogNetHost.") and "." in h else h


def _read_switch() -> int:
    env = os.environ.get("FROGNET_FLIGHT")
    if env:
        return LEVELS.get(env.strip().lower(), 1)
    try:
        with open(SWITCH) as f:
            return LEVELS.get((f.read().split() or ["events"])[0].lower(), 1)
    except OSError:
        return 1


def level() -> int:
    """the level now; the switch file is looked at when it has changed, at most once a second"""
    global _level, _switch_seen
    now = time.monotonic()
    if now - _switch_seen[0] >= 1.0:
        try:
            m = os.stat(SWITCH).st_mtime
        except OSError:
            m = None
        changed = m != _switch_seen[1]
        _switch_seen = (now, m)
        if changed and _started:
            new = _read_switch()
            if new != _level:
                was, _level = _level, new
                _apply_profile()
                _write("flight.level", "was=%s now=%s switch=%s" % (_name(was), _name(new), SWITCH), force=True)
    return _level


def _name(n: int) -> str:
    return next((k for k, v in LEVELS.items() if v == n), str(n))


def _print8(b: bytes) -> str:
    """the first 8 characters of a value's SHA-256. hashlib is loaded when the first one is asked for, not at the
    start: what the record adds to every process's memory is kept small (measured: 2.1 MB with it, see FLIGHT.md)"""
    import hashlib
    return hashlib.sha256(b).hexdigest()[:8]


def val(name: str, v) -> str:
    """a value as it may be written: itself when it cannot be a secret, else its type, length and fingerprint"""
    if v is None or isinstance(v, (bool, int, float)):
        return repr(v)
    low = (name or "").lower()
    if isinstance(v, str) and len(v) <= 120 and not any(s in low for s in _SECRET) and not any(s in v.lower() for s in ("pass", "secret", "token", "-----begin")):
        return repr(v)
    if isinstance(v, (bytes, bytearray, memoryview)):
        b = bytes(v)
        return "<%s %dB %s>" % (type(v).__name__, len(b), _print8(b))
    if isinstance(v, str):
        return "<str %d %s>" % (len(v), _print8(v.encode("utf-8", "replace")))
    if isinstance(v, (list, tuple, set, frozenset, dict)):
        return "<%s %d>" % (type(v).__name__, len(v))
    return "<%s>" % type(v).__name__


def argv(args) -> str:
    """a command line as it may be written: every word itself, except the word after an option whose name is a
    secret's (--admin, --password, --key, ...) and any word that looks like one, which are fingerprints"""
    out, hide = [], False
    for a in list(args)[:40]:
        a = a if isinstance(a, str) else (a.decode("utf-8", "replace") if isinstance(a, (bytes, bytearray)) else str(a))
        low = a.lower()
        named = a.startswith("-") and any(x in low for x in _SECRET)
        if hide or (named and "=" in a) or (not a.startswith("-") and any(x in low for x in ("pass", "secret", "token", "-----begin"))):
            out.append("<str %d %s>" % (len(a), _print8(a.encode("utf-8", "replace"))))
        else:
            out.append(a if len(a) <= 200 else a[:200] + "...(%d)" % len(a))
        hide = named and "=" not in a
    return " ".join(out)


def _open() -> None:
    global _fd, _size, _path
    os.makedirs(DIR, exist_ok=True)
    _path = os.path.join(DIR, "%s.%s.%d.log" % (_node, _what, os.getpid()))
    _fd = os.open(_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    _size = os.fstat(_fd).st_size


def _write(event: str, text: str = "", force: bool = False) -> None:
    global _fd, _size
    if _fd < 0 or (not force and _level < 1):
        return
    t = time.time()
    lt = time.localtime(t)                                # the node's own clock and its offset from UTC: nodes are in different zones
    line = ("%s.%06d%s %s %s[%d] thr=%s %s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", lt), int((t % 1) * 1e6), time.strftime("%z", lt), _node, _what,
                                                   os.getpid(), threading.current_thread().name.replace(" ", "_"), event, text)).encode("utf-8", "replace")
    if _q_pid != os.getpid():                             # no flight-write thread in this process (yet, or any more)
        with _lock:
            _on_the_disk(line)
        return
    _q.append(line)
    _q_have.set()
    if force:
        _drain()
    elif len(_q) > QMAX:                                  # the disk is that far behind: this thread waits for room
        _q_room.clear()
        _q_have.set()
        _q_room.wait(5.0)


def _on_the_disk(data: bytes) -> None:
    """under _lock"""
    global _size
    try:
        if _size + len(data) > CAP:                       # this file is full: it becomes .1 and a new one begins
            os.close(_fd)
            os.replace(_path, _path + ".1")
            _open()
        os.write(_fd, data)
        _size += len(data)
    except OSError:
        pass                                              # the record must never end the process it records


def _drain() -> None:
    """every line on the queue, on the disk, in the order it was put there: the flight-write thread, or a line written
    with force, or the interpreter exiting"""
    with _lock:
        while _q:
            lines = []
            try:
                while len(lines) < 1000:
                    lines.append(_q.popleft())
            except IndexError:
                pass
            if lines:
                _on_the_disk(b"".join(lines))
    _q_room.set()


def _write_lines() -> None:                               # the flight-write thread
    while True:
        _q_have.wait()
        _q_have.clear()
        _drain()


_leaving_hooked = False


def _start_writing() -> None:
    """the flight-write thread of this process. A process that leaves without the interpreter's exit (os._exit, or
    becoming another program: os.execv, os.execve) puts what is on its queue on the disk first, itself."""
    global _q_pid, _leaving_hooked
    if not _leaving_hooked:
        _leaving_hooked = True

        def first_the_queue(real):
            def leave(*a, **k):
                global _q_pid
                try:
                    _q_pid = 0
                    _drain()
                except Exception:
                    pass
                return real(*a, **k)
            return leave
        for name in ("_exit", "execv", "execve"):
            setattr(os, name, first_the_queue(getattr(os, name)))
    threading.Thread(target=_write_lines, name="flight-write", daemon=True).start()
    _q_pid = os.getpid()


def _exiting() -> None:
    global _q_pid
    _write("process.end", "the interpreter is exiting", force=True)
    _q_pid = 0                                            # from here every line is written by its own thread: flight-write ends with the interpreter
    _drain()


def ev(event: str, **kv) -> None:
    """One thing that happened, said by the code it happened in: ev("held.taken", service=..., at=...)."""
    if level() >= 1:
        _write(event, " ".join("%s=%s" % (k, val(k, v)) for k, v in kv.items()))


# ---------------------------------------------------------------------------------------------------- sockets
_TCP_INFO = struct.Struct("B B B B B B B B I I I I I I I I I I I I I I I I I I I I I I I I")
_TCP_NAMES = ("state", "ca_state", "retransmits", "probes", "backoff", "options", "wscale", "flags", "rto_us", "ato_us", "snd_mss", "rcv_mss",
              "unacked", "sacked", "lost", "retrans", "fackets", "last_data_sent_ms", "last_ack_sent_ms", "last_data_recv_ms", "last_ack_recv_ms",
              "pmtu", "rcv_ssthresh", "rtt_us", "rttvar_us", "snd_ssthresh", "snd_cwnd", "advmss", "reordering", "rcv_rtt_us", "rcv_space",
              "total_retrans")
_TCP_KEEP = ("state", "retransmits", "backoff", "rto_us", "unacked", "lost", "retrans", "last_data_sent_ms", "last_data_recv_ms",
             "last_ack_recv_ms", "rtt_us", "rttvar_us", "snd_cwnd", "total_retrans")


def tcp(sock) -> str:
    """the kernel's own counters for a TCP socket, as text ("" when it is not one or is closed already)"""
    try:
        if sock.family not in (_socket.AF_INET, _socket.AF_INET6) or sock.type != _socket.SOCK_STREAM:
            return ""
        raw = _real_socket.getsockopt(sock, _socket.IPPROTO_TCP, _socket.TCP_INFO, _TCP_INFO.size)
        d = dict(zip(_TCP_NAMES, _TCP_INFO.unpack(raw[:_TCP_INFO.size])))
        try:
            import fcntl
            import termios
            outq = struct.unpack("i", fcntl.ioctl(sock.fileno(), termios.TIOCOUTQ, b"\0\0\0\0"))[0]
            inq = struct.unpack("i", fcntl.ioctl(sock.fileno(), termios.FIONREAD, b"\0\0\0\0"))[0]
        except Exception:
            outq = inq = -1
        return "tcp[" + " ".join("%s=%d" % (k, d[k]) for k in _TCP_KEEP) + " unsent_B=%d unread_B=%d]" % (outq, inq)
    except (OSError, ValueError, struct.error):
        return ""


def _where(address) -> str:
    """an address as text: host:port, a unix socket's path, or - """
    if isinstance(address, tuple) and len(address) >= 2:
        return "%s:%s" % (address[0], address[1])
    if isinstance(address, (bytes, bytearray)):
        address = bytes(address).decode("utf-8", "replace")
    return ("unix:" + address.replace("\0", "@")[:120]) if isinstance(address, str) and address else "-"


def _ends(sock) -> str:
    def one(get):
        try:
            a = get()
            return "%s:%s" % (a[0], a[1]) if isinstance(a, tuple) and len(a) >= 2 else (a if isinstance(a, str) and a else "-")
        except (OSError, ValueError):
            return "-"
    return "local=%s peer=%s" % (one(lambda: _real_socket.getsockname(sock)), one(lambda: _real_socket.getpeername(sock)))


class FlightSocket(_real_socket):
    """socket.socket for this process: the same socket, with what happens on it recorded. Nothing it carries is."""

    def _fl(self, event, text="", lvl=1):
        if _level >= lvl:
            try:
                fd = _real_socket.fileno(self)
            except Exception:
                fd = -1
            _write(event, "fd=%d %s%s" % (fd, _ends(self), (" " + text) if text else ""))

    def _timed(self, event, call, lvl, size=None, way=None, to=""):
        """`way` is "tx" or "rx" for a call that moves bytes: the socket's running totals are kept whatever the level,
        and written with the call, so that a send here and the receive of the same bytes at the far end are the same
        range of the same connection's stream ([tx 1000..1420) here is [rx 1000..1420) there), however it was cut up."""
        t0 = time.monotonic() if _level >= 1 else 0.0
        try:
            r = call()
        except BlockingIOError:
            raise
        except (TimeoutError, _socket.timeout) as e:
            if _level >= 1:
                self._fl(event + ".timeout", "%safter_ms=%.1f %r %s %s" % (to, (time.monotonic() - t0) * 1000, e, self._totals(), tcp(self)), 1)
            raise
        except OSError as e:
            if _level >= 1:
                self._fl(event + ".error", "%safter_ms=%.1f errno=%s %r %s %s" % (to, (time.monotonic() - t0) * 1000, e.errno, e, self._totals(), tcp(self)), 1)
            raise
        n = size(r) if size else None
        at = None
        if way and n:
            d = self.__dict__
            at = d.get("_fl_" + way, 0)
            d["_fl_" + way] = at + n
        if _level >= lvl:
            self._fl(event, "%sms=%.2f%s%s" % (to, (time.monotonic() - t0) * 1000, "" if n is None else " B=%d" % n, "" if at is None else " %s=[%d..%d)" % (way, at, at + n)), lvl)
        return r

    def _totals(self) -> str:
        d = self.__dict__
        return "tx_B=%d rx_B=%d" % (d.get("_fl_tx", 0), d.get("_fl_rx", 0))

    def connect(self, address):
        if _level >= 1:
            _write("sock.connecting", "fd=%d to=%s" % (_real_socket.fileno(self), val("address", address if not isinstance(address, tuple) else "%s:%s" % address[:2])))
        return self._timed("sock.connected", lambda: _real_socket.connect(self, address), 1)

    def connect_ex(self, address):
        r = self._timed("sock.connect_ex", lambda: _real_socket.connect_ex(self, address), 1)
        if r and _level >= 1:
            self._fl("sock.connect_ex.error", "errno=%d" % r)
        return r

    def accept(self):
        conn, addr = _real_socket.accept(self)
        if _level >= 1:
            _write("sock.accepted", "listen_fd=%d fd=%d %s" % (_real_socket.fileno(self), conn.fileno(), _ends(conn)))
        return conn, addr

    def _gone(self, r, what):
        if _level >= 1 and self.type == _socket.SOCK_STREAM and (r == b"" or r == 0):
            self._fl("sock.eof", "the far end closed its side (%s returned nothing) %s %s" % (what, self._totals(), tcp(self)))
        return r

    def recv(self, bufsize, *a):
        return self._gone(self._timed("sock.recv", lambda: _real_socket.recv(self, bufsize, *a), 2, len, "rx"), "recv") if bufsize else _real_socket.recv(self, bufsize, *a)

    def recv_into(self, buffer, *a):
        return self._gone(self._timed("sock.recv", lambda: _real_socket.recv_into(self, buffer, *a), 2, int, "rx"), "recv_into") if len(buffer) else _real_socket.recv_into(self, buffer, *a)

    def recvfrom(self, bufsize, *a):
        return self._timed("sock.recvfrom", lambda: _real_socket.recvfrom(self, bufsize, *a), 2, lambda r: len(r[0]), "rx")

    def send(self, data, *a):
        return self._timed("sock.send", lambda: _real_socket.send(self, data, *a), 2, int, "tx")

    def sendall(self, data, *a):
        n = len(data)
        return self._timed("sock.sendall", lambda: _real_socket.sendall(self, data, *a), 2, lambda r: n, "tx")

    def sendto(self, data, *a):
        return self._timed("sock.sendto", lambda: _real_socket.sendto(self, data, *a), 2, int, "tx", "to=%s " % _where(a[-1] if a else None) if _level >= 1 else "")

    def sendmsg(self, buffers, *a):
        return self._timed("sock.sendmsg", lambda: _real_socket.sendmsg(self, buffers, *a), 2, int, "tx")

    def recvmsg(self, bufsize, *a):
        r = self._timed("sock.recvmsg", lambda: _real_socket.recvmsg(self, bufsize, *a), 2, lambda r: len(r[0]), "rx")
        return (self._gone(r[0], "recvmsg"),) + tuple(r[1:]) if bufsize else r

    def recvmsg_into(self, buffers, *a):
        return self._timed("sock.recvmsg", lambda: _real_socket.recvmsg_into(self, buffers, *a), 2, lambda r: r[0], "rx")

    def recvfrom_into(self, buffer, *a):
        return self._timed("sock.recvfrom", lambda: _real_socket.recvfrom_into(self, buffer, *a), 2, lambda r: r[0], "rx")

    def shutdown(self, how):
        self._fl("sock.shutdown", "how=%d %s %s" % (how, self._totals(), tcp(self)))
        return _real_socket.shutdown(self, how)

    def close(self):
        try:
            if _level >= 1 and _real_socket.fileno(self) >= 0:
                self._fl("sock.close", "this end closes it %s %s" % (self._totals(), tcp(self)))
        except Exception:
            pass
        return _real_socket.close(self)

    def detach(self):
        self._fl("sock.detach")
        return _real_socket.detach(self)


# ------------------------------------------------------------------------------------- calls (sys.setprofile)
def _ours(filename: str) -> bool:
    return filename.startswith(ROOTS) and not filename.endswith("core/flight.py")


def _profile(frame, event, arg):
    if _level < 3 or event not in ("call", "return"):
        return
    code = frame.f_code
    if not _ours(code.co_filename):
        return
    if getattr(_tl, "busy", False):
        return
    _tl.busy = True
    try:
        where = "%s:%s:%d" % (code.co_filename[len(os.path.commonprefix([code.co_filename, ROOTS[0]])):].lstrip("/") or code.co_filename, code.co_name, frame.f_lineno)
        stack = getattr(_tl, "t0", None)
        if stack is None:
            stack = _tl.t0 = []
        if event == "call":
            stack.append(time.monotonic())
            args = " ".join("%s=%s" % (n, val(n, frame.f_locals.get(n))) for n in code.co_varnames[:code.co_argcount + code.co_kwonlyargcount][:12] if n != "self")
            _write("call", "%s depth=%d %s" % (where, len(stack), args))
        else:
            t0 = stack.pop() if stack else None
            _write("ret", "%s ms=%s -> %s" % (where, "?" if t0 is None else "%.3f" % ((time.monotonic() - t0) * 1000), val("", arg)))
    except Exception:
        pass
    finally:
        _tl.busy = False


def _apply_profile() -> None:
    on = _level >= 3
    threading.setprofile(_profile if on else None)
    try:
        if hasattr(threading, "setprofile_all_threads"):          # Python 3.12 and later: the threads already running too
            threading.setprofile_all_threads(_profile if on else None)
        else:
            sys.setprofile(_profile if on else None)              # 3.11: this thread now, every thread started from here on
    except Exception:
        pass


# ------------------------------------------------------------------- threads, exceptions, stalls, the process
def _hooks() -> None:
    real_start, real_run = threading.Thread.start, threading.Thread.run

    def start(self):
        ev("thread.start", name=self.name, daemon=self.daemon, target=getattr(getattr(self, "_target", None), "__qualname__", None) or type(self).__name__)
        return real_start(self)

    def run(self):
        level()
        try:
            return real_run(self)
        finally:
            ev("thread.end", name=self.name)
    threading.Thread.start, threading.Thread.run = start, run

    was_thread, was_sys = threading.excepthook, sys.excepthook

    def thread_hook(a):
        import traceback
        _write("thread.EXCEPTION", "thread=%s %s: %s | %s" % (getattr(a.thread, "name", "?"), a.exc_type.__name__, val("", str(a.exc_value)[:300]),
                                                                " <- ".join("%s:%d:%s" % (os.path.basename(f.filename), f.lineno, f.name) for f in reversed(traceback.extract_tb(a.exc_traceback)[-12:]))), force=True)
        was_thread(a)

    def sys_hook(t, v, tb):
        import traceback
        _write("process.EXCEPTION", "%s: %s | %s" % (t.__name__, val("", str(v)[:300]),
                                                      " <- ".join("%s:%d:%s" % (os.path.basename(f.filename), f.lineno, f.name) for f in reversed(traceback.extract_tb(tb)[-12:]))), force=True)
        was_sys(t, v, tb)
    threading.excepthook, sys.excepthook = thread_hook, sys_hook
    atexit.register(_exiting)


def _self_watch() -> None:
    """Once a second: what this process is; and whenever it did not run when it was due, how late it was. A thread of
    its own that sleeps 100 ms at a time: when it wakes later than that by half a second, the process (or the whole
    machine) was not running Python for that long, whatever the reason, and that is said."""
    page = os.sysconf("SC_PAGE_SIZE")
    last, tick = time.monotonic(), 0
    while True:
        time.sleep(0.1)
        now = time.monotonic()
        late = now - last - 0.1
        last = now
        if late > 0.5 and level() >= 1:
            _write("process.STALLED", "ms=%.0f this process ran no Python for that long (its watch thread sleeps 100 ms and woke that late)" % (late * 1000))
        tick += 1
        if tick % 10 == 0 and level() >= 1:
            try:
                with open("/proc/self/statm") as f:
                    rss = int(f.read().split()[1]) * page // (1024 * 1024)
                t = os.times()
                _write("process.is", "threads=%d rss_MB=%d fds=%d cpu_user_s=%.2f cpu_sys_s=%.2f level=%s" % (threading.active_count(), rss, len(os.listdir("/proc/self/fd")), t.user, t.system, _name(_level)))
            except OSError:
                pass


def _children() -> None:
    """Every process this one starts, and how each ended: the command line (secrets hidden), its pid, its exit status
    and how long it ran. On subprocess.Popen, which is what subprocess.run, check_output and os.popen use. subprocess
    is not loaded here for a program that never loads it: its Popen is given the record as the program imports it."""
    if "subprocess" in sys.modules:
        _children_of(sys.modules["subprocess"])
    else:
        class _WhenImported:                               # (no importlib here: loading it costs every process memory)
            def find_spec(self, name, path=None, target=None):
                if name != "subprocess":
                    return None
                sys.meta_path.remove(self)
                spec = None
                for finder in list(sys.meta_path):
                    spec = finder.find_spec(name, path, target)
                    if spec is not None:
                        break
                if spec is None or spec.loader is None:
                    return spec
                real = spec.loader.exec_module

                def exec_module(module):
                    real(module)
                    try:
                        _children_of(module)
                    except Exception:
                        pass
                try:
                    spec.loader.exec_module = exec_module
                except Exception:
                    pass
                return spec
        sys.meta_path.insert(0, _WhenImported())
    real_system = os.system

    def system(cmd):
        t0 = time.monotonic()
        rc = real_system(cmd)
        _write("child.system", "status=%d ms=%.0f cmd: %s" % (rc, (time.monotonic() - t0) * 1000, argv(["sh", "-c", cmd])))
        return rc
    os.system = system


def _children_of(subprocess) -> None:
    real_init, real_wait, real_poll = subprocess.Popen.__init__, subprocess.Popen.wait, subprocess.Popen.poll

    def init(self, args, *a, **kw):
        t0 = time.monotonic()
        words = [args] if isinstance(args, (str, bytes)) else list(args)
        try:
            real_init(self, args, *a, **kw)
        except BaseException as e:
            ev("child.NOT_STARTED", error=type(e).__name__, errno=getattr(e, "errno", None), cmd=None)
            _write("child.cmd", "pid=? " + argv(words if not kw.get("shell") else ["sh", "-c"] + words))
            raise
        self._flight_t0, self._flight_said = t0, False
        _write("child.start", "pid=%d shell=%s cwd=%s cmd: %s" % (self.pid, bool(kw.get("shell")), val("cwd", kw.get("cwd")), argv(words)))

    def _said(self, rc):
        if rc is not None and not getattr(self, "_flight_said", True):
            self._flight_said = True
            _write("child.end", "pid=%d status=%d ms=%.0f%s" % (self.pid, rc, (time.monotonic() - self._flight_t0) * 1000, " (ended by signal %d)" % -rc if rc < 0 else ""))
        return rc

    def wait(self, *a, **kw):
        return _said(self, real_wait(self, *a, **kw))

    def poll(self, *a, **kw):
        return _said(self, real_poll(self, *a, **kw))
    subprocess.Popen.__init__, subprocess.Popen.wait, subprocess.Popen.poll = init, wait, poll


class _Said:
    """sys.stderr (and, for a service, sys.stdout: its journal) with every line the program writes also on the record,
    at the moment and from the thread it was written. The real stream is written first and is otherwise untouched."""

    def __init__(self, real, event):
        object.__setattr__(self, "_fl_real", real)
        object.__setattr__(self, "_fl_event", event)

    def write(self, text):
        n = self._fl_real.write(text)
        if _level >= 1 and isinstance(text, str) and text.strip():
            try:
                _write(self._fl_event, text.rstrip("\n").replace("\n", " | ")[:700])
            except Exception:
                pass
        return n

    def writelines(self, lines):
        for ln in lines:
            self.write(ln)

    def __getattr__(self, name):
        return getattr(self._fl_real, name)

    def __setattr__(self, name, value):
        setattr(self._fl_real, name, value)

    def __iter__(self):
        return iter(self._fl_real)

    def __enter__(self):
        self._fl_real.__enter__()
        return self

    def __exit__(self, *a):
        return self._fl_real.__exit__(*a)


def _said() -> None:
    if sys.stderr is not None and not isinstance(sys.stderr, _Said):
        sys.stderr = _Said(sys.stderr, "said.err")
    if os.environ.get("INVOCATION_ID") and sys.stdout is not None and not isinstance(sys.stdout, _Said):
        sys.stdout = _Said(sys.stdout, "said.out")


def _family() -> None:
    """What this process starts is recorded too: a bash script reads core/flight.sh first (BASH_ENV), and knows it was
    started by a recorded FrogNet process and which one."""
    sh = os.path.join(os.path.dirname(os.path.abspath(__file__)), "flight.sh")
    if os.path.exists(sh):
        os.environ.setdefault("BASH_ENV", sh)
    os.environ["FROGNET_FLIGHT_FAMILY"] = "%s[%d]" % (_what, os.getpid())


def _forked() -> None:
    """In the child of a fork: its own file under its own pid, its own lock (the parent's may have been held by a
    thread that does not exist here) and its own watch thread."""
    global _lock, _fd, _q, _q_have, _q_room, _q_pid
    _lock = threading.Lock()
    _q, _q_have, _q_room, _q_pid = collections.deque(), threading.Event(), threading.Event(), 0   # the lines on the parent's queue are the parent's to write
    was = _path
    try:
        _open()
        _write("process.start", "%s FORKED from pid %d, whose record is %s; level=%s argv: %s" % (BUILD, os.getppid(), was, _name(_level), argv(getattr(sys, "orig_argv", None) or sys.argv)),
               force=True)
        os.environ["FROGNET_FLIGHT_FAMILY"] = "%s[%d]" % (_what, os.getpid())
        _start_writing()
        threading.Thread(target=_self_watch, name="flight-watch", daemon=True).start()
    except Exception:
        pass


def start(what: str, say: bool = True) -> None:
    """This process is recorded from here on, as `what` (daemon, proxy, tunnel-daemon, fdf-app, race, ...). Called
    once, before the program's first line, by core/flight_site.py for every FrogNet Python program. It can never end
    the program: whatever fails here is said on stderr and the program goes on unrecorded."""
    global _started, _what, _node, _level
    if _started:
        return
    try:
        _what, _node = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in what)[:40] or "python", node_name()
        _level = _read_switch()
        _open()
        _started = True
        _socket.socket = FlightSocket
        _hooks()
        _children()
        _said()
        _family()
        os.register_at_fork(after_in_child=_forked)
        _apply_profile()
        try:
            cwd = os.getcwd()
        except OSError:
            cwd = "?"
        _write("process.start", "%s level=%s switch=%s file=%s ppid=%d cwd=%s python=%s unit=%s argv: %s" % (
            BUILD, _name(_level), SWITCH, _path, os.getppid(), cwd, sys.version.split()[0], os.environ.get("INVOCATION_ID", "-")[:8],
            argv(getattr(sys, "orig_argv", None) or sys.argv)), force=True)
        _start_writing()
        threading.Thread(target=_self_watch, name="flight-watch", daemon=True).start()
        if say and os.environ.get("INVOCATION_ID"):       # a service says it once in its journal; a command says nothing
            print("[FLIGHT] %s %s is recorded at level %s in %s; the switch is %s (off | events | io | calls)" % (BUILD, _what, _name(_level), _path, SWITCH),
                  file=sys.stderr, flush=True)
    except Exception as e:
        print("[FLIGHT] %s NOT RECORDED: %s: %r" % (what, type(e).__name__, e), file=sys.stderr, flush=True)
