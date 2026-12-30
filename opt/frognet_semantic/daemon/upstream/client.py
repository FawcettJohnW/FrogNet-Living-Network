#!/opt/frognet_semantic/venv/bin/python3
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
"""
daemon/upstream/client.py

Per-thread persistent HTTP client for daemon->Apache calls.

Each worker thread in the ThreadPoolExecutor gets its own persistent
HTTPConnection via threading.local().  This gives:
  - 8 threads = 8 concurrent Apache connections, zero lock contention
  - Connection reuse (keep-alive) eliminates TCP+Apache setup per call
  - Transparent reconnect on any error
  - SO_MARK for iptables bypass on port 80
"""

from __future__ import annotations

import os
import socket
import http.client
import threading
from typing import Dict, Optional, Tuple

from core import site_protocol as _site
from core import pace as _pace          # [THE_SENDER_PACES_ITSELF_V1]

HDR_ORIGIN_LOCAL = "X-FrogNet-Origin-Local"
HDR_CONTROL_PLANE = "X-FrogNet-Control-Plane"

_SO_MARK = getattr(socket, "SO_MARK", 36)
_MARK_VALUE = 1
_TIMEOUT_SEC = float(os.environ.get("FROGNET_DAEMON_UPSTREAM_TIMEOUT", "5"))
_DIAG = os.environ.get("FROGNET_DAEMON_HTTP_DIAG", "0") == "1"


def _log(msg: str):
    if _DIAG:
        print(f"[DAEMON HTTP DIAG] {msg}", flush=True)


class UpstreamSocketUnmarked(OSError):
    """SO_MARK could not be set, so this socket would be REDIRECTed."""


def _create_marked_tcp_socket(host: str, port: int, timeout: float) -> socket.socket:
    """[NO_FALLBACK_V1] SO_MARK is not decoration - it is the whole reason this
    class exists.

    The mark is what makes our own iptables REDIRECT rule skip this connection.
    With `except Exception: pass`, a refused setsockopt produced an unmarked
    socket that connected to 127.0.0.1:80 and got REDIRECTed straight back into
    the proxy. The proxy sees a destination that is not one of its local
    interface IPs and forwards it to the daemon again: an infinite
    proxy<->daemon loop that never replies and hangs every caller at the 60s
    safety cap. That failure mode is documented in proxy/decision.py and it is
    indistinguishable in the log from a slow peer.

    Fail here, named, before the connect.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.setsockopt(socket.SOL_SOCKET, _SO_MARK, _MARK_VALUE)
    except OSError as e:
        try:
            s.close()
        except OSError as ce:
            print(f"[DAEMON-HTTP] close failed while discarding unmarked "
                  f"socket to {host}:{port}: {ce!r} - fd leaked", flush=True)
        raise UpstreamSocketUnmarked(
            e.errno,
            f"SO_MARK={_MARK_VALUE} refused on socket to {host}:{port} "
            f"({type(e).__name__}: {e.strerror}) - an unmarked socket is "
            f"REDIRECTed back into the proxy and loops") from e
    s.connect((host, port))
    return s


class MarkedHTTPConnection(http.client.HTTPConnection):
    def connect(self) -> None:
        self.sock = _create_marked_tcp_socket(self.host, self.port, float(self.timeout or 10.0))


# -- Per-thread connection storage ----------------------------------
_thread_local = threading.local()


def _get_thread_conn(port, dest_ip: Optional[str] = None) -> http.client.HTTPConnection:
    """Get or create a persistent HTTP connection for THIS thread. [THE_FRAME_SAYS_THE_REMOTE_V1] with dest_ip, to that
    address and port (an ordinary host on this node's subnet), marked so the node's firewall leaves it alone."""
    store = getattr(_thread_local, "conns", None)
    if store is None:
        store = {}
        _thread_local.conns = store
    if dest_ip:
        key = (dest_ip, int(port))
        conn = store.get(key)
        if conn is None or conn.sock is None:
            conn = store[key] = MarkedHTTPConnection(dest_ip, int(port), timeout=_TIMEOUT_SEC)
            _log(f"[thread {threading.current_thread().name}] new connection to {dest_ip}:{port} (the Remote)")
        return conn

    conn = store.get(port)
    if conn is not None:
        # [NO_FALLBACK_V1] `except Exception: pass` here silently discarded a
        # usable connection on any error and fell through to building a new
        # one, so a bug in this probe presented as connection churn rather than
        # as a bug. AttributeError is the only thing http.client can raise for
        # a missing .sock, and it means the object is not a connection at all.
        try:
            if conn.sock is not None:
                return conn
        except AttributeError as e:
            print(f"[DAEMON-HTTP] cached object for port {port} is not an "
                  f"HTTPConnection ({e!r}) - discarding", flush=True)
            store.pop(port, None)

    # Create new connection
    if port == 80:
        conn = MarkedHTTPConnection("127.0.0.1", port, timeout=_TIMEOUT_SEC)
    else:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=_TIMEOUT_SEC)
    store[port] = conn
    _log(f"[thread {threading.current_thread().name}] new connection to 127.0.0.1:{port}")
    return conn


def _drop_thread_conn(port, dest_ip: Optional[str] = None) -> None:
    """Close and discard this thread's connection for the given port."""
    store = getattr(_thread_local, "conns", None)
    if store is None:
        return
    conn = store.pop((dest_ip, int(port)) if dest_ip else port, None)
    if conn is not None:
        # [NO_FALLBACK_V1] A connection that will not close is a leaked fd on a
        # per-thread pool, and a leaked fd is what makes every later request
        # from this thread fail for an unrelated-looking reason.
        try:
            conn.close()
        except OSError as e:
            print(f"[DAEMON-HTTP] close failed for 127.0.0.1:{port} on thread "
                  f"{threading.current_thread().name}: {e!r} - fd leaked",
                  flush=True)


# [THE_SENDER_PACES_ITSELF_V1] (John, 4 Dec 2026: the proxy and the daemon do the adaptive rate limiting.) How many
# requests this daemon has in flight to its upstream (the web server on this machine) at once. There was no number:
# every request a peer sent was put to the upstream as it arrived. It is core/pace.py's Window: it begins at 64,
# halves when the upstream takes longer than the slow mark to answer one, and doubles when a window's worth in a row
# are answered within the fast mark while more were waiting. A request the window has no room for waits for room. It
# is not refused and not failed: slow is not gone.
_windows: Dict[int, "_pace.Window"] = {}
_windows_lock = threading.Lock()


def _window(port, dest_ip: Optional[str] = None) -> "_pace.Window":
    key = (dest_ip, int(port)) if dest_ip else port
    with _windows_lock:
        w = _windows.get(key)
        if w is None:
            w = _windows[key] = _pace.Window("daemon", "%s:%d" % (dest_ip or "127.0.0.1", int(port)), begins=int(os.environ.get("FROGNET_UPSTREAM_BEGINS", "64")), most=1000, least=4)
        return w


print(f"[PACE] {_pace.BUILD} [THE_SENDER_PACES_ITSELF_V1] the daemon's window to its upstream begins at "
      f"{os.environ.get('FROGNET_UPSTREAM_BEGINS', '64')}, at most 1000, at least 4; halves on a request over {_pace.SLOW_S} s, "
      f"doubles on a full window's worth under {_pace.FAST_S} s; a request with no room waits", flush=True)


def upstream_windows() -> Dict[str, Dict]:
    """how each upstream's window stands, for the daemon's own metrics"""
    with _windows_lock:
        return {w.far: w.stands() for w in _windows.values()}


class HttpClient:
    """
    Per-thread persistent HTTP client.

    No locks needed -- each thread has its own connection via
    threading.local().  8 worker threads = 8 concurrent Apache
    connections with full keep-alive reuse.
    """

    def request(
        self,
        *,
        peer_ip: str,
        upstream_port: int,
        method: str,
        path: str,
        body_text: str,
        headers: Dict[str, str],
        host_header: str,
        dest_ip: Optional[str] = None,
    ) -> Tuple[int, Dict[str, str], bytes, str]:
        w = _window(int(upstream_port), dest_ip)
        entered = w.enter()
        try:
            answer = self._request(peer_ip=peer_ip, upstream_port=upstream_port, method=method, path=path, body_text=body_text, headers=headers, host_header=host_header, dest_ip=dest_ip)
        except BaseException:
            w.failed(entered)
            raise
        w.leave(entered)
        return answer

    def _request(
        self,
        *,
        peer_ip: str,
        upstream_port: int,
        method: str,
        path: str,
        body_text: str,
        headers: Dict[str, str],
        host_header: str,
        dest_ip: Optional[str] = None,
    ) -> Tuple[int, Dict[str, str], bytes, str]:

        port = int(upstream_port)

        fwd = {}
        for k, v in (headers or {}).items():
            if k.lower() != "host":
                fwd[k] = v

        fwd["Host"] = host_header.strip()
        fwd["Accept-Encoding"] = "identity"
        fwd["Connection"] = "keep-alive"
        if not dest_ip:                                  # a request for an ordinary host goes as the host's own client made it
            fwd[HDR_ORIGIN_LOCAL] = "1"

        # if path.startswith(("/api.php", "/getHosts.php", "/frognet_echo.php")):
            # fwd[HDR_CONTROL_PLANE] = "1"

        body_bytes = (body_text or "").encode("utf-8", "replace")

        # [A_SITE_ACCEPTS_ONLY_ITS_OWN_MESSAGES_V1] a request for a machine of this node's site is one of the site's
        # messages, or it is not sent and the machine is not connected to (core/site_protocol.py)
        if dest_ip:
            try:
                _site.request(dest_ip, port, method, path, fwd, body_bytes, peer_ip)
            except _site.Refused:                        # why is in this node's log; the sender is not told what would pass
                said = "refused by the site's protocol\n"
                return 403, {"Content-Type": "text/plain", "Content-Length": str(len(said.encode()))}, said.encode(), said

        # Try with existing connection, retry once with fresh connection
        for attempt in range(2):
            conn = _get_thread_conn(port, dest_ip)
            try:
                _log(f"REQ {method} {path} -> {dest_ip or '127.0.0.1'}:{port} Host={fwd['Host']} attempt={attempt}")
                conn.request(method, path, body_bytes, fwd)
                resp = conn.getresponse()

                status = int(resp.status)
                hdrs = dict(resp.headers)

                # BOUNDED READ
                cl = hdrs.get("Content-Length")
                if cl is not None:
                    data = resp.read(int(cl))
                    _log(f"RESP {status} read Content-Length={cl}")
                else:
                    data = resp.read()
                    _log(f"RESP {status} read until EOF")

                # If server wants to close, respect it
                conn_hdr = hdrs.get("Connection", "").lower()
                if conn_hdr == "close":
                    _log(f"server sent Connection: close, dropping")
                    _drop_thread_conn(port, dest_ip)

                try:
                    text = data.decode("utf-8", "replace")
                except Exception:
                    text = ""

                return status, hdrs, data, text

            except Exception as e:
                _log(f"attempt {attempt} failed: {e!r}")
                _drop_thread_conn(port, dest_ip)
                if attempt == 1:
                    raise

        # Should never reach here
        raise RuntimeError("HttpClient: exhausted retries")
