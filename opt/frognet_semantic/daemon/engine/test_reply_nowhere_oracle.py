#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""daemon/engine/test_reply_nowhere_oracle.py -- [A_REPLY_WITH_NOWHERE_TO_GO_DOES_NOT_END_THE_LOOP_V1]

John's network, 1 Dec 2026, BAMacBook: one answer whose connection had closed raised ConnectionGone in the daemon's
receive loop, and the loop -- the only one the daemon has -- ended for every peer. This holds the loop to it: an answer
that cannot be sent is said and dropped; the next message, from any peer, is taken and answered.

    python3 -m daemon.engine.test_reply_nowhere_oracle
"""
import os
import queue
import sys
import tempfile
import threading
import time

os.environ["FROGNET_LOCAL_GW"] = "10.88.88.1"
os.environ["FROGNET_SEM_TRANSPORT"] = "chorus"
os.environ.setdefault("FROGNET_HELD_DIR", tempfile.mkdtemp(prefix="held-"))

from core import homa_socket                                             # noqa: E402
from core.transport_driver import ConnectionGone                         # noqa: E402
from core.semcache_wire import wrap_hello, try_parse, OP_HELLO           # noqa: E402
from daemon.engine import server_homa as SH                              # noqa: E402
from daemon.engine.resolver import DestinationResolver                  # noqa: E402
from proxy.transport_homa import DRV_MAGIC, REQ_HDR, REP_HDR             # noqa: E402

ok = True


def check(cond, what):
    global ok
    ok = ok and bool(cond)
    print("  %s  %s" % ("PASS" if cond else "FAIL", what), flush=True)


class Carrier:
    """The daemon's carrier, as the loop uses it: recv() and send_reply(). The connection of GONE has ended."""
    GONE = ("10.170.170.1", 43791)

    def __init__(self):
        self.inq, self.sent, self.refused = queue.Queue(), [], 0

    def recv(self):
        m = self.inq.get()
        if m is None:
            raise homa_socket.CarrierClosed("the oracle closed it")
        return m

    def send_reply(self, dest, rid, payload):
        if dest == self.GONE:
            self.refused += 1
            raise ConnectionGone("the reply to request %d from %s:%d has nowhere to go: its connection has ended" % (rid, dest[0], dest[1]))
        self.sent.append((dest, rid, payload))

    def peer_gone(self, addr):
        pass

    def close(self):
        self.inq.put(None)


class Liveness:
    def __init__(self, on_gone):
        self.on_gone = on_gone

    def watch(self, ip):
        pass


def hello(sid, seq):
    return REQ_HDR.pack(DRV_MAGIC, sid, seq) + wrap_hello("10.170.170.1")


def main():
    SH.semcache_db.ensure_table = lambda: None    # (a HELLO and an ended session's answer touch no database)
    c = Carrier()
    srv = SH.MsgDaemonServer("10.88.88.1", 9009, DestinationResolver())
    srv._peer_liveness = lambda: Liveness(srv._peer_gone)
    srv._server_carrier = lambda: c
    srv._writer_gone = lambda ip: None
    t = threading.Thread(target=srv.run, daemon=True, name="daemon-server")
    t.start()
    while srv._carrier is None:
        time.sleep(0.01)
    old, new = b"OLDSESS1", b"NEWSESS1"
    # a session from Seattle7 that this daemon has ended (its peer was judged gone), exactly as on BAMacBook
    srv._ended[("10.170.170.1", old)] = "its machine is no longer in the hosts block (it left the network)"
    # 1. one more request of that ended session arrives on a connection that has since closed: its answer has nowhere to go
    c.inq.put(homa_socket.Msg(356864, 0, Carrier.GONE, hello(old, 7), True))
    end = time.time() + 10
    while time.time() < end and not c.refused:
        time.sleep(0.02)
    check(c.refused == 1, "the answer to the ended session's request was tried once and had nowhere to go (%d)" % c.refused)
    check(t.is_alive(), "the receive loop is still running after it")
    check(srv.n_replies_nowhere == 1, "the daemon counted it (%d)" % srv.n_replies_nowhere)
    # 2. a message whose handling raises something nobody expected (here: a session's engine cannot be made)
    live = ("10.170.170.1", 54117)
    made = SH._MsgSession.__init__

    def broken(self, *a, **k):
        raise FileNotFoundError(2, "No such file or directory")
    SH._MsgSession.__init__ = broken
    c.inq.put(homa_socket.Msg(1, 0, live, hello(new, 0), True))
    end = time.time() + 10
    while time.time() < end and not srv.n_messages_failed:
        time.sleep(0.02)
    SH._MsgSession.__init__ = made
    check(srv.n_messages_failed == 1 and t.is_alive(), "a message whose handling raised is said and counted, and the loop is still running")
    # 3. then a message from another node: it is taken and answered
    other = ("10.123.123.1", 40001)
    c.inq.put(homa_socket.Msg(9, 0, other, b"not this driver's message at all", True))
    end = time.time() + 10
    while time.time() < end and not c.sent:
        time.sleep(0.02)
    got = c.sent[0] if c.sent else None
    check(got is not None and got[0] == other and got[1] == 9, "the next message, from another node, was taken and answered")
    srv.stop()
    t.join(5)
    check(not t.is_alive(), "the loop ends when its carrier is closed, and only then")
    print("ALL REPLY-NOWHERE ORACLE CHECKPOINTS PASS" if ok else "REPLY-NOWHERE ORACLE FAILED", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
