# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""core/channel_frame_lib.py -- [THE_DAEMON_CALLS_THE_FRAME_LIBRARY_V1] one end of one permanently open connection, with
the frame done by the C++ library (ribbit/cpp, libchannel_frame, through ribbit/cpp/python/channel_codec.py).

John, 1 Dec 2026: "It would be faster and more stable if the daemon python code called the C++ library." "Having one
library gets rid of that kind of drift." "One code base insofar as it is possible."

The frame itself (what is on the connection, the seal, the keys, the calls, the search for a Role's key) is the
library's, and its header says what it is: ribbit/cpp/include/channel_frame.hpp. This file is what stays in Python:

  * the connection (a socket, or a wire session's pipe) and the one thread that writes to it
    ([A_CONNECTIONS_WIRE_HAS_ONE_OWNER_V1]); pump() is the one thread that reads it;
  * giving the library each Role's setting as this process holds it, whenever it is read anew;
  * giving this process what a frame proved for a Role (`learned`), so its other connections run it.

Link here has the members core/channel_carrier.py uses of core/channel_frame.Link, with the same meaning:
submit, submit_on, submit_reply, named_to_this_end, setting_changed, settle, running, receive, pump, close, and
far, sock, sent, received, broken, wire_failed, on_broken, on_sent, on_running, _deliver, _in.
"""
import os
import queue
import sys
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

from core import channel_frame as F          # packet_id and secret_at: the library computes the same; these callers move next
from core.transport_driver import ConnectionGone

_HERE = os.path.dirname(os.path.abspath(__file__))
_BINDING = os.path.join(_HERE, "..", "ribbit", "cpp", "python")
if _BINDING not in sys.path:
    sys.path.insert(0, _BINDING)
import channel_codec as CC                   # noqa: E402  (raises, with where it looked, when the library is not built)

BUILD = "channel-frame-lib-v4-20261230a"
LIBRARY = CC.BUILD
_NONE = object()


def _running_of(text: str) -> dict:
    """The library's "driver=tcp number=8 protection=aes-256-gcm sealed=true" as core/channel_frame's running() gives it."""
    f = dict(part.split("=", 1) for part in text.split(" ") if "=" in part)
    sealed = f.get("sealed") == "true"
    return {"driver": f.get("driver", ""), "number": int(f.get("number") or 0), "protection": f.get("protection", "") if sealed else "", "sealed": sealed}


class Link:
    def __init__(self, sock, far: Tuple[str, int], opener: bool, setting: Callable, deliver: Optional[Callable] = None,
                 secret: Optional[Callable] = None, say: Callable = None, fnid: Optional[str] = None, step: Optional[Callable] = None,
                 learned: Optional[Callable] = None, roles: Optional[Callable] = None, secrets: Optional[str] = None):
        from core import channel_setting
        self.sock, self.far, self.opener = sock, far, opener
        self._setting, self._deliver, self._learned = setting, deliver, learned
        self._step = step                            # step(role) -> the step of the Role's secret this process is on
        self._secrets = secrets or channel_setting.SECRETS
        self._roles = roles or (lambda: F.roles_held(self._secrets))
        self._say = say or (lambda text: print("[CHANNEL-FRAME] %.6f %s" % (time.time(), text), flush=True))
        self._c = CC.Codec(opener, "%s:%d" % (far[0], far[1]), fnid or "", self._secrets)
        self._given: Dict[str, object] = {}          # a Role -> the setting the library was last given for it
        self._give = threading.Lock()                # (the writer and the constructor give settings)
        self._todo: "queue.SimpleQueue" = queue.SimpleQueue()      # what the writer is handed, in order
        self._ready: List[tuple] = []                # messages opened and not yet returned by receive()
        self._running: Dict[str, dict] = {}          # what this end is sending under, as the writer last left it
        self._in: Dict[int, str] = {}                # the sequences the far end has named: {its number: the Role}
        self.broken: Optional[str] = None            # why the writer stopped, once it has
        self.wire_failed = False                     # True when it stopped because a write to the connection failed
        self.on_broken: Optional[Callable] = None    # on_broken(why): the writer could not write
        self.on_sent: Optional[Callable] = None      # on_sent(role, reply, bytes, protocol): a message went on the connection
        self.on_running: Optional[Callable] = None   # on_running(): what running() returns has changed
        self.sent = self.received = 0                # bytes this end has put on, and taken off, the connection
        self._far_open = threading.Event()           # [A_KEY_IS_ONE_CONNECTIONS_V1] the far end's opening has been read, or the connection is over
        self._ending: Optional[str] = None           # why the library says the connection cannot go on, once it has
        for role in self._roles():                   # every Role this machine holds a secret for, before a frame arrives
            self._give_setting(role)
        self._writer = threading.Thread(target=self._write, daemon=True, name="frame-write-%s" % (far[0],))
        self._writer.start()

    # ---- what the library is told
    def _give_setting(self, role: str) -> None:
        value = self._setting(role)
        if value is not None and self._step is not None and F.wanted(value)[0]:
            # [A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] The key is computed at the step this process is on, which can be
            # past the step its copy of the setting names and past the node's secret file: a frame proved the Role is
            # further on (learned), and the file moves only when the setting itself is read and proved. Simulator,
            # 1 Dec 2026: Seattle3B, told HERE, knew exercise was at step 1 and went on sealing at its file's step 0.
            at, named = self._step(role), value.get("step")
            if at is not None and (named is None or int(at) > int(named)):
                value = dict(value, step=int(at))
        key = None if value is None else tuple(sorted((k, value.get(k)) for k in ("driver", "number", "protection", "step")))
        with self._give:
            if self._given.get(role, _NONE) == key:
                return
            self._given[role] = key
            self._c.setting(role, value)

    def _said(self) -> None:
        for line in self._c.said():
            self._say(line)

    # ---- sending: any thread hands the writer its work
    def _hand(self, item: tuple) -> None:
        if self.broken is not None:
            raise ConnectionGone(self.broken)
        self._todo.put(item)

    def submit(self, role: str, message: bytes, on_id: Optional[Callable] = None) -> None:
        """One request for a Role. The writer calls on_id(packet ID) before the frame is written, so whoever waits for
        the reply knows what it will come back under."""
        self._hand(("request", role, message, on_id))

    def submit_on(self, stream: int, role: str, message: bytes) -> None:
        """[THE_FIRE_RIDES_THE_HOLDERS_CONNECTION_V1] A message this end sends of its own accord, on a sequence the far
        end has already named."""
        self._hand(("request", role, message, None, stream))

    def submit_reply(self, role: str, stream: int, counter: int, message: bytes) -> None:
        """The reply to the request that arrived on this sequence with this counter."""
        self._hand(("reply", role, stream, counter, message))

    def named_to_this_end(self) -> Dict[int, str]:
        """The sequences the far end has named on this connection: {its number: the Role it is for}."""
        return self._c.named()

    def setting_changed(self, role: Optional[str] = None) -> None:
        """This process read a Role's setting anew: each sending side for that Role (every Role when none is given)
        puts its switch into the stream."""
        self._hand(("changed", role))

    def settle(self, wait_s: float = 30.0) -> None:
        """Returns when the writer has done everything handed to it before this call."""
        done = threading.Event()
        self._hand(("mark", done))
        if not done.wait(wait_s) and self.broken is None:
            raise ConnectionGone("the writer of the connection to %s:%d did not come to the mark in %.0f s" % (self.far[0], self.far[1], wait_s))
        if self.broken is not None:
            raise ConnectionGone(self.broken)

    def _send(self, unit: bytes) -> None:
        try:
            self.sock.sendall(unit)
        except (OSError, AttributeError) as e:
            self.wire_failed = True                  # the connection failed under the writer; the writer did not
            raise ConnectionGone("send to %s:%d: %s" % (self.far[0], self.far[1], e)) from e
        self.sent += len(unit)

    def _packed(self, pack) -> bytes:
        """The unit pack() gives. [A_KEY_IS_ONE_CONNECTIONS_V1] A sealed Role is sent once the far end's opening is here: the
        writer waits for it, once, when a connection opens. A connection that ends first ends the wait."""
        while True:
            unit = pack()
            if unit is not None:
                return unit
            self._owed()
            self._far_open.wait()
            if not self._c.opened():
                raise ConnectionGone("the connection to %s:%d ended before the far end had opened it" % self.far)

    def _owed(self) -> None:
        while True:                                      # what this end owes without being asked: its opening, a switch, HERE
            unit = self._c.next()
            if unit is None:
                return
            self._send(unit)

    def _write(self) -> None:
        c = self._c
        try:
            self._owed()
            while True:
                item = self._todo.get()
                kind = item[0]
                if kind == "stop":
                    return
                if kind == "mark":
                    item[1].set()
                    continue
                if kind == "changed":
                    with self._give:
                        known = list(self._given)
                    for role in ([item[1]] if item[1] else sorted(set(known) | set(self._roles()))):
                        self._give_setting(role)
                elif kind == "request":
                    role, message, on_id = item[1], item[2], item[3]
                    self._give_setting(role)
                    unit = self._packed((lambda: c.pack(role, message)) if len(item) < 5 else (lambda: c.pack_on(role, item[4], message)))
                    if on_id is not None:
                        stream, counter = c.last()
                        on_id(F.packet_id(counter, stream, False))
                    self._message(unit, role, False)
                elif kind == "reply":
                    _k, role, stream, counter, message = item
                    self._give_setting(role)
                    self._message(self._packed(lambda: c.pack_reply(role, stream, counter, message)), role, True)
                self._owed()
                self._said()
                self._note()
        except (ConnectionGone, CC.Gone) as e:
            self.broken = str(e)
        except Exception as e:
            self.broken = "%s: %r" % (type(e).__name__, e)
        try:
            self._said()
        except Exception:
            pass
        while True:                                   # nothing handed to a writer that has stopped waits for ever
            try:
                item = self._todo.get_nowait()
            except queue.Empty:
                break
            if item[0] == "mark":
                item[1].set()
        if self.on_broken is not None:
            self.on_broken(self.broken)

    def _message(self, unit: bytes, role: str, reply: bool) -> None:
        self._send(unit)
        if self.on_sent is not None:
            how = self._running.get(role)
            if how is None:
                self._note()
                how = self._running.get(role) or {}
            self.on_sent(role, reply, len(unit), how.get("driver", ""))

    def _note(self) -> None:
        """What this end is sending under, kept for running(), and said when it changed. The writer's."""
        now = {role: _running_of(text) for role, text in self._c.running().items()}
        if now != self._running:
            self._running = now
            if self.on_running is not None:
                self.on_running()

    def running(self) -> Dict[str, dict]:
        """What this end is sending under, for each Role it carries here: the report's content (no key, no secret)."""
        return dict(self._running)

    # ---- receiving: one thread
    def _taken(self) -> List[tuple]:
        """The messages in the next bytes off the connection (there may be none: a name, a call, part of a frame)."""
        try:
            return self._read_once()
        except BaseException:
            self._far_open.set()                      # (a writer waiting for the far end's opening learns there is none)
            raise

    def _read_once(self) -> List[tuple]:
        if self._ending is not None:
            self._last_words()
            raise ConnectionGone(self._ending)
        s = self.sock
        try:
            data = s.recv(1 << 16) if s is not None else b""
        except (OSError, ValueError) as e:
            raise ConnectionGone("receive from %s:%d: %s" % (self.far[0], self.far[1], e)) from e
        if not data:
            raise ConnectionGone("the far end at %s:%d closed the connection" % self.far)
        self.received += len(data)
        try:
            got = self._c.feed(data)
        except CC.Gone as e:
            self._said()
            self._take_learned()                      # (what its last frames proved is taken before the connection goes: HERE)
            raise ConnectionGone(str(e)) from e
        self._said()
        self._take_learned()
        if self._c.opened():
            self._far_open.set()
        self._ending = self._c.ended() or None        # (the messages opened before it are delivered first)
        if any(m[1] not in self._in for m in got):
            self._in = self._c.named()
            for role in set(self._in.values()):
                if role not in self._given:           # a Role the far end named that this machine holds no secret for
                    self._todo.put(("changed", role))
        self._todo.put(("wake",))                     # the writer sends whatever those bytes made this end owe
        return got

    def _last_words(self) -> None:
        """[AN_END_THAT_IS_BEHIND_IS_TOLD_WHERE_THE_ROLE_IS_V1] Something arrived that no key this machine holds opens,
        and the library owes its sender HERE. The writer writes it before this end ends the connection: the thread that
        reads waits here for the writer to come to a mark. (Simulator, 1 Dec 2026: the bytes behind the frame that did
        not open made the reader end the connection first, HERE went into a closed pipe, and the sender never knew.)"""
        done = threading.Event()
        self._todo.put(("wake",))
        self._todo.put(("mark", done))
        done.wait(5.0)

    def _take_learned(self) -> None:
        """[AN_END_THAT_IS_BEHIND_TAKES_WHAT_IT_LEARNED_V1] What a frame proved for a Role, given to this process so its
        other connections, and the next one to this far end, run it."""
        if self._learned is None:
            return
        for role, number, protection, step, _driver in self._c.learned():
            self._learned(role, number or 1, protection, step, F.secret_at(role, step, self._secrets)[0])

    def receive(self) -> Tuple[str, int, int, bool, bytes]:
        """The next message: (the Role, its sequence, its counter, whether it is a reply, the message). For an end
        built without `deliver`."""
        while not self._ready:
            self._ready.extend(self._taken())
        return self._ready.pop(0)

    def pump(self) -> None:
        """Read the connection for as long as it lasts, delivering each message as it is opened. It ends by raising
        ConnectionGone with the reason."""
        while True:
            for got in self._taken():
                if self._deliver is not None:
                    self._deliver(*got)
                else:
                    self._ready.append(got)

    # ---- what the checks read
    @property
    def rejected(self) -> int:
        return self._c.counts()["not_opened"]

    @property
    def sent_again(self) -> int:
        return self._c.counts()["sent_again"]

    @property
    def calls(self) -> dict:
        k = self._c.counts()["calls"]
        return {"protocol": k["protocol"], "encryption": k["encryption"], "rejected": k["not opened"], "again": k["again"], "received": k["received"]}

    def close(self) -> None:
        self._todo.put(("stop",))
        self._far_open.set()
        s, self.sock = self.sock, None
        if s is not None:
            try:
                s.shutdown(2)
            except OSError:
                pass
            s.close()
