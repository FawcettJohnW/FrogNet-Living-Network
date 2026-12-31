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
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""core/channel_frame.py -- [ONE_FRAME_UNDER_EVERY_PROTOCOL_V1] the frame every protocol's data crosses a connection in.

The design is "CroakOS Protocol Layer Demonstration: Requirements and Detailed Design", version 0.2, and its
walkthrough, version 0.3 (sections 4 to 7 and 10). John, 2026-11-21:

    "Protocols and encryption are different. Changing the protocol is a matter of changing the data inside the frame
    and only works if the encryption did not change. Changing the encryption is using a deterministic algorithm to
    decide which key to use. Then just start."
    "the sender switches and everything after goes. When the sender switches it does that using a call that says
    switch protocol or switch encryption. It does not say what from or to."
    "There is only the current key. There is no history and no old values to check."
    "The new key is one of the 20 or 50 or whatever that were provided offline."  "Key and protocol are independent."
    "Two roles with different keys can share the same connection through the packet ID."

A Link is one end of one permanently open connection to one destination. Everything for that destination crosses it,
whatever Role it is for and whatever protocol that Role's channel is set to.

    on the connection   <length> <packet ID> <the data, sealed under the Role's current key, or not sealed>
    the data, opened    <the protocol's word, 4 bytes> <what that protocol's driver packed>

  * The ENCRYPTION is the outside. This file seals every frame after a driver has packed it and opens it before a
    driver unpacks it. No driver seals; no driver requires or refuses a key.
  * The PROTOCOL is the inside. The receiver opens the frame and reads the word; it is not told the protocol by a
    port, by the sender or by the setting. So a protocol is switched only while the encryption holds still.
  * The PACKET ID says which Role a frame is for. An ID is <counter> <sequence, 8 bits> <reply, 1 bit>. The end that
    opened the connection gives each Role a sequence of its own; a reply has its request's ID with the reply bit.
    The first frame of a sequence, in each direction, names the Role and states the sender's count of encryption
    switches, in the clear, and carries no data (counter 0, reply bit 0). Nothing else is added to a frame.
  * [A_SWITCH_STATES_THE_SENDERS_NUMBER_V1] (v14, 28 Nov 2026.) A sender that switches its encryption for a Role then
    says, in the clear, the number its key is now computed from: the frame that names a sequence (counter 0, no reply
    bit), sent again. Until v14 that number was in the clear on a sequence's first frame only, and at a switch a
    receiver took it from its own copy of the Role's setting. That copy now comes through the Role's own channel
    ([A_ROLES_SETTING_IS_IN_THE_ROLES_OWN_RAM_V1], core/channel_setting.py), sealed with the very key it announces.
  * [THE_SECRET_IS_ADVANCED_UNTIL_ITS_KEY_OPENS_V1] A receiver whose setting is not on the stated number moves the
    secret it holds forward a step at a time, in memory, trying the key for the stated number under each registered
    algorithm, until a frame opens. John: "all we have to do is advance the existing secret until it has a key that
    matches the current one, and we're done. If we go too many generations (100?), it fails and must be reset by
    hand." "Reset means using the qr code again." The secret's step is not on the wire. Nothing is written to a secret's file from a frame.
  * A SWITCH is a frame like any other, sealed like any other, whose data is one word: SWP (switch protocol) or SWE
    (switch encryption). It says nothing of what from or to. It has counter 0 and the reply bit. Everything the
    sender puts on the connection for that Role after it is the new way, and every read after it is the new way.
    Each direction is its own stream: an end switches its sending when its held read on the setting wakes it
    (setting_changed), and its receiving when the call arrives.
  * (The KEY as this bullet says it is v11's to v15's. As it is now: the v22 note below, and connection_key.)
  * The KEY ([THE_KEY_IS_COMPUTED_V1]): one for a Role in one direction of a connection, computed from the Role's
    secret on this machine, the sending node's FNID, the Role's name and the number in the Role's setting. The
    Admin sets that number, at random; a switch is "the number changed". No key is stored and none crosses a link.
    A setting with no number is not sealed.
  * A frame that does NOT OPEN under that one key is not tried under any other. It goes back for a retry: the
    receiver takes nothing more of that sequence, and says NOT OPENED (with the number of the first message it does
    not have) when its own setting changes, when something of the sequence opens again, or at once (one time for
    each number the sender states) when nothing opened at this end's secret or the 100 steps after it; the sender then starts again
    from that message under its current key (AGAIN), from an empty protocol state. A sender keeps a copy of each
    message until the receiver has said RECEIVED for it (every 64 messages). (ALL OF THIS BULLET IS GONE IN v18: see
    the v18 note below. Nothing is acknowledged, kept or sent again.)
  * The length and the packet ID cross as small numbers: the length as a varint, the ID as what the far end does
    not already know of it (_put). The next request of the same Role spends one byte on its ID. (John, 2026-11-21: "All of the control should diff.")

  * (Withdrawn: [THE_KEY_THAT_OPENS_IS_THE_CURRENT_ONE_V1], John's ruling of 13:17 on 21 Nov, under which a frame
    that did not open was tried under every key of a stored set and every algorithm. John, 16:49 the same day: "The
    whole business about using old keys is bogus. There is only one key, and it is the active key, and it either
    works or it does not. No messing with new keys." A receiver still never reads the setting over the connection it
    is reading: _open looks only at the copy this process already holds.)

  * [A_CONNECTIONS_WIRE_HAS_ONE_OWNER_V1] John, 2026-11-21 13:23: "A connection's wire has one owner. One writer
    for each connection takes messages from the request threads and alone packs, sends switch calls, seals and
    writes. No request thread touches the socket." So there is no lock on sending: submit() and setting_changed()
    hand the connection's writer what there is to do, in the order they are called, and the writer does it. Reading
    has one owner as well: the thread in pump() (or the one calling receive()).

A frame that does not open ends the connection with the reason (no fallback): the threads with requests on it retry
with CACHE_MISS on the connection that replaces it, which starts from the setting's count.

v17, 2 Dec 2026, [A_SWITCH_IS_COMPLETED_WHERE_IT_IS_READ_V1]. John: "The key is switched inline and there is no
resend." "Fire and forget." "If there is a switch, you do the switch then and there and do not return from that call
until you do." The switch call still says only "switch". The end that reads it completes the switch on the thread
that reads the connection, before anything more is read: the new key is computed from the secret THAT SIDE OF THE
CONNECTION is using, moved forward a step at a time, under each algorithm (each receiving side keeps its secret in
memory for this). Until v17 it was looked for from the secret the PROCESS is on, which the process's own copy of the
setting moves by another path; when that copy was already a step past the sender's switch nothing opened, HERE was
said, the connection ended and every request on it failed (the simulator's Roles test, 1 Dec 2026, 3 round trips lost
at an algorithm switch). core/test_a_switch_is_completed_where_it_is_read_oracle.py fails on v16 and passes here.

v18, 2 Dec 2026, [NO_ACK_NO_RESEND_V1]. John: "Send does not need an ack and it is not retried. It is a tcp socket and
is guaranteed in order delivery, so knock off shit not needed. The key is switched inline and there is no resend."
"Fire and forget." RECEIVED, REJECTED and AGAIN are not sent, the copies a sender kept of its messages are gone, and
a receiving side counts nothing. A plain message for a Role this end holds sealed is, in John's words, "a hacker
trying to break in": it is not taken and NOTHING is said back to its sender
([A_PLAIN_MESSAGE_FOR_A_SEALED_ROLE_IS_NOT_TAKEN_AND_NOT_ANSWERED_V1]); it is counted and said in this end's own log.
An end still on an earlier build may send the three calls: they are read and nothing is done with them.

v22, 30 Dec 2026, [A_KEY_IS_ONE_CONNECTIONS_V1]. From v16 to v21 a Role's key was computed from its secret and its name
and nothing else, so it was the same on every connection, at every machine and in both directions. Somebody who could
record a sealed connection and open one of his own could play the recording into it and have it taken, or send an end's
own bytes back to it, holding no secret (core/test_a_recording_opens_nothing.py fails on v21 and passes here). A
recording played back had been ruled an administrator's setup problem on 29 Nov; on 30 Dec, shown this, John: "Do that,
and do it now. This is critical."
Each end begins a connection with its OPENING: 32 random bytes of its own, in the clear, once. The key of a Role in one
direction of one connection is computed from four things: the Role's secret at its step, the Role's name, the two
openings, and which end is sending (connection_key). An opening names no machine, no Role and no step, and says nothing
of the key to anybody without the secret. Nothing sealed is written before the far end's opening has been read: one
exchange, when a connection opens. A sealed frame that comes before the opening, or a second opening, ends the connection.
An end on v21 or earlier does not know an opening and ends the connection, and says so: every machine of a network moves to
v22 together. The switch, the step and the walk of up to 100 steps are as they were.
"""
import hashlib
import hmac
import os
import queue
import struct
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

from core import channel_protection as CP
from core.transport_driver import ConnectionGone

BUILD = "channel-frame-v22-20261230a"
SECRETS = os.environ.get("FROGNET_CHANNEL_SECRETS", "/etc/frognet/channel_secrets")
SWITCH_PROTOCOL = b"SWP\x01"
SWITCH_ENCRYPTION = b"SWE\x01"
HERE = b"HRE\x01"                # + the Role's name: "this Role's key is the one that opened this" (said before ending a connection whose frames did not open)
REJECTED = b"REJ\x01"            # + a number: "your messages from this one on were plain, and this Role is sealed: they were not taken; seal, and send them again"
AGAIN = b"AGN\x01"               # + a number: "what follows starts again at this message, from an empty state"
RECEIVED = b"RCV\x01"            # + a number: "this many of your messages are in; keep no copy of them"
CALLS = (SWITCH_PROTOCOL, SWITCH_ENCRYPTION, HERE, REJECTED, AGAIN, RECEIVED)
PLAIN, SEALED, OPENING = b"\x00", b"\x01", b"\x02"  # the first byte of a frame: what follows is plain, or the cipher's nonce and sealed bytes
NO_AAD = bytes(8)                # nothing outside the seal is bound to it: there is nothing outside it
DEFAULT_PROTECTION = "aes-256-gcm"
MAX_FRAME = 64 << 20
STREAMS = 256

#: a protocol: the word a setting names -> (its 4-byte word in a frame, pack, unpack).
#: pack(state, packet_id, message) -> the data after the word; unpack(state, packet_id, data) -> the message.
#: `state` is a dict that is this protocol's own, for one Role in one direction of one connection, empty at the start
#: and empty again after a switch of protocol: what a driver keeps to send differences against.
DRIVERS: Dict[str, Tuple[bytes, Callable, Callable]] = {}
WORDS: Dict[bytes, str] = {}


def register_driver(name: str, word: bytes, pack: Callable, unpack: Callable) -> None:
    if len(word) != 4 or word in CALLS or WORDS.get(word, name) != name:
        raise ValueError("the protocol %r cannot have the word %r" % (name, word))
    DRIVERS[name] = (word, pack, unpack)
    WORDS[word] = name


# TCP as a protocol under the frame (the design's 11.5): the message as it is. Its length and number are the frame's.
register_driver("tcp", b"TCP\x01", lambda state, pid, message: bytes(message), lambda state, pid, data: bytes(data))


class DoesNotOpen(ConnectionGone):
    pass


# ---------------------------------------------------------------------------------------------- the key
# [THE_KEY_IS_COMPUTED_V1] John, 2026-11-21 16:55 to 17:00: "not using pre-staged keys, but instead a pre-staged
# secret"; "a deterministic key that has a different value every time, from seeds I know"; "The count needs to be a
# random number set by the Admin, not a counter. It is not Is it one greater, it is just Did it change"; and 16:49:
# "There is only one key, and it is the active key, and it either works or it does not."
#   key = the first 32 bytes of HMAC-SHA384(the Role's secret on this machine, sender's FNID, the Role's name,
#         the number in its setting)      [KEY_AND_CHECK_USE_SHA_384_V1]
# One file is staged for a Role, offline: <secrets>/<role>. Nothing else is stored and no key crosses a link. The
# FNID is the SENDING node's (/etc/fnid), so each node sends a Role's traffic under its own key; a receiver learns it
# from the first frame of the Role's sequence. A number of 0, or none, means the Role is not sealed.
class NotOpened(Exception):
    """A frame did not open under the one key this end holds for it. It goes back for a retry (Link._lost)."""


NO_ROLE = "default"                           # the file of the secret of traffic that belongs to no Role (the machine default's); no Role falls back to it
STEPPED = b"FROGNET ROLE SECRET AT STEP "   # the first line of a Role's own secret once it has moved forward (until v15)
# [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] (v15) John, 28 Nov 2026: "the item reads the value from sealed memory, but it is its
# own sealed memory, not somebody else. That will only decode with the key it has and no other. It can then use that
# to advance." "nobody but the node needs to know the encoded secret." "It is some random string or a guid or whatever."
#
# A secret is stored on a machine encoded with a random value that machine made for itself, once. No other machine has
# that value or needs it, and nothing about it crosses a wire or goes in a tuple or a log. A secret that arrives plain
# (placed by the admin, taken from the QR code, or left by a build before v15) is encoded where it lies the first time
# it is read, and the plain bytes are overwritten. To advance, the machine decodes its own copy, advances (the same
# computation on every machine, so every machine arrives at the same next secret), and stores the result encoded.
# A stored secret that does not decode here was encoded on another machine: it is not a secret this machine holds.
#
#     <secrets>/<Role>             "FROGNET SECRET ENCODED 1 <step>\n" <12 bytes> <the secret, sealed: aes-256-gcm>
#     <secrets>/../channel_node_value   this machine's random value, 64 hex characters, mode 600
#                                  (FROGNET_NODE_VALUE names another file; it is beside the secrets directory, not in it)
ENCODED = b"FROGNET SECRET ENCODED 1 "
NODE_VALUE = "channel_node_value"


def _node_value(d: str) -> bytes:
    """This machine's own random value, made the first time it is needed."""
    path = os.environ.get("FROGNET_NODE_VALUE") or os.path.join(os.path.dirname(os.path.abspath(d)), NODE_VALUE)
    for _ in range(2):
        try:
            with open(path, "rb") as f:
                v = f.read().strip()
            if len(v) >= 32:
                return v
            raise DoesNotOpen("this machine's own value for its stored secrets, %s, is %d bytes: it is damaged. The secrets "
                              "stored with it cannot be read; place them again" % (path, len(v)))
        except FileNotFoundError:
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)   # another process of this machine may make it first
            except FileExistsError:
                continue
            except OSError as e:
                raise DoesNotOpen("this machine's own value for its stored secrets cannot be made at %s: %s" % (path, e))
            try:
                os.write(fd, os.urandom(32).hex().encode("ascii") + b"\n")
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError as e:
            raise DoesNotOpen("this machine's own value for its stored secrets cannot be read at %s: %s" % (path, e))
    raise DoesNotOpen("this machine's own value for its stored secrets could not be made or read at %s" % path)


def _store_key(d: str, name: str, step: int) -> bytes:
    """The key a machine stores one secret under: from its own value, the secret's name and its step. (The name and the
    step are in the key, so a stored secret moved to another name or relabelled with another step does not decode.)"""
    return hmac.new(_node_value(d), b"frognet secret store\n" + name.encode("utf-8") + b"\n" + str(int(step)).encode("ascii"),
                    hashlib.sha384).digest()[:32]


_STORE_AAD = b"\0" * 8


def _encoded(d: str, name: str, step: int, secret: bytes) -> bytes:
    nonce = os.urandom(12)
    return (ENCODED + str(int(step)).encode("ascii") + b"\n" + nonce
            + CP.PROTECTIONS["aes-256-gcm"][0](_store_key(d, name, step), nonce, _STORE_AAD, secret))


def _decoded(d: str, name: str, raw: bytes, path: str) -> Tuple[bytes, int]:
    head, _nl, rest = raw.partition(b"\n")
    try:
        step = int(head[len(ENCODED):])
    except ValueError:
        raise DoesNotOpen("the stored secret for %r in %s does not say its step (%r)" % (name, path, head[:60]))
    try:
        return CP.PROTECTIONS["aes-256-gcm"][1](_store_key(d, name, step), rest[:12], _STORE_AAD, rest[12:]), step
    except ValueError:
        raise DoesNotOpen("the stored secret for %r in %s does not decode with this machine's own value: it was encoded on "
                          "another machine, or this machine's value has been replaced. It is not a secret this machine "
                          "holds: place the secret here again, or take it again from the FrogNet QR code" % (name, path))


class SecretStepBehind(DoesNotOpen):
    """A setting names a step lower than the one this machine's secret for the Role is at."""


def read_secret(role: str, secrets_dir: Optional[str] = None) -> Tuple[bytes, int, bool]:
    """(the secret, the step it is at, whether it is the Role's own) for a Role on this machine.

    [A_ROLE_READS_ITS_OWN_SECRET_AND_NO_OTHER_V1] (v16, 29 Nov 2026) Every Role has a file of its own in the secrets
    directory and reads no other. (From 22 Nov until v16 a Role with none used a file `default`, the network's.)
    The third value returned is always True; it is kept for those who read it.

    [A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] John, 22 Nov 2026 23:48. A Role's own file as it was placed by hand is the
    secret at step 0: any bytes, at least 32. Once it has moved it is one line, STEPPED and the step in decimal, then
    the 48 bytes of the secret at that step. """
    # [A_SECRET_IS_NOT_READ_WHILE_IT_IS_BEING_REPLACED_V1] keep_secret renames the new file onto the Role's name and
    # then overwrites the bytes of the one it replaced. A process that had opened the old file just before would read
    # those zeros as a secret at step 0, fail a valid setting's check with it, and ignore the setting (seen between a
    # machine's proxy and its daemon in the simulator, 23 Nov 2026: 24 wrong reads of 2,873 when measured alone). So
    # a read holds the directory shared for as long as it has the file open, and keep_secret holds it alone.
    d = secrets_dir or SECRETS
    import fcntl
    try:
        dfd = os.open(d, os.O_RDONLY)
    except OSError as e:
        raise DoesNotOpen("this machine holds no secret for %r (%s): it does not carry that Role's sealed traffic" % (role, e))
    try:
        fcntl.flock(dfd, fcntl.LOCK_SH)
        got = _read_secret(role, d)
        if not got[3]:
            return got[:3]
    finally:
        os.close(dfd)
    _encode_where_it_lies(role, d)                  # [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] it arrived plain
    return got[:3]


def _encode_where_it_lies(role: str, d: str) -> None:
    """A secret that arrived plain is stored encoded from here on, and its plain bytes are overwritten. Every process
    of the machine that reads it plain does this; the first one writes and the rest find it done."""
    import fcntl
    try:
        dfd = os.open(d, os.O_RDONLY)
    except OSError:
        return
    old = None
    try:
        fcntl.flock(dfd, fcntl.LOCK_EX)
        secret, step, own, plain = _read_secret(role, d)
        if not plain:
            return
        name = role
        path = os.path.join(d, name)
        tmp = "%s.encoded.%d" % (path, os.getpid())
        try:
            old = os.open(path, os.O_RDWR)
            size = os.fstat(old).st_size
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                os.write(fd, _encoded(d, name, step, secret))
                os.fsync(fd)
            finally:
                os.close(fd)
            os.rename(tmp, path)
            os.lseek(old, 0, os.SEEK_SET)
            os.write(old, b"\0" * size)
            os.fsync(old)
            os.fsync(dfd)
        except OSError as e:
            # a directory this process may read and not write (a test's, a read-only image): said, and read plain again next time
            print("[CHANNEL-FRAME] %s [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] the secret for %r in %s arrived plain and could not be "
                  "stored encoded: %s" % (BUILD, name, d, e), flush=True)
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return
        print("[CHANNEL-FRAME] %s [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] the secret for %r in %s arrived plain: it is stored encoded "
              "with this machine's own value from here on, and its plain bytes are overwritten" % (BUILD, name, d), flush=True)
    finally:
        if old is not None:
            os.close(old)
        os.close(dfd)


def _read_secret(role: str, d: str) -> Tuple[bytes, int, bool, bool]:
    """(the secret, its step, whether it is the Role's own, whether the file holds it PLAIN). With the directory held."""
    # [A_ROLE_READS_ITS_OWN_SECRET_AND_NO_OTHER_V1] (v16) John, 29 Nov 2026: "There is no such thing as a shared secret.
    # There are secrets that are the same because the admin typed them in the same." Until v16 a Role with no file
    # of its own used the file `default`. A Role with no file holds no secret, and cannot be sealed on this machine.
    own = True
    role = role or NO_ROLE                          # traffic that belongs to no Role has its own file too
    if "/" in role or role.startswith("."):
        raise DoesNotOpen("%r is not a Role's name: this machine holds no secret for it" % (role,))
    path = os.path.join(d, role)
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        raise DoesNotOpen("this machine holds no secret for %r (%s): it does not carry that Role's sealed traffic" % (role, e))
    step = 0
    if raw.startswith(ENCODED):                     # [A_NODE_STORES_ITS_SECRETS_ENCODED_V1]
        raw, step = _decoded(d, role, raw, path)
        if len(raw) < 32:
            raise DoesNotOpen("the secret for %r in %s is %d bytes; a secret is at least 32" % (role, path, len(raw)))
        return raw, step, own, False
    if own and raw.startswith(STEPPED):
        line, _, rest = raw.partition(b"\n")
        try:
            step = int(line[len(STEPPED):])
        except ValueError:
            raise DoesNotOpen("the secret for %r in %s does not say its step (%r)" % (role, path, line[:60]))
        raw = rest
    if len(raw) < 32:
        raise DoesNotOpen("the secret for %r in %s is %d bytes; a secret is at least 32" % (role, path, len(raw)))
    return raw, step, own, True


def secret_of(role: str, secrets_dir: Optional[str] = None) -> bytes:
    """The secret this machine holds for a Role now: the Role's own at the step its file is at, or the default."""
    return read_secret(role, secrets_dir)[0]


def next_secret(secret: bytes, role: str, step: int) -> bytes:
    """[A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] secret(s) = HMAC-SHA384(secret(s-1), "next", the Role's name, s).
    One way: secret(s-1) cannot be worked out from secret(s)."""
    return hmac.new(secret, b"next\n" + role.encode("utf-8") + b"\n" + str(int(step)).encode("ascii"),
                    hashlib.sha384).digest()


def secret_at(role: str, step: Optional[int], secrets_dir: Optional[str] = None) -> Tuple[bytes, int, bool]:
    """(the Role's secret at `step`, the step this machine's file is at, whether the secret is the Role's own),
    worked out IN MEMORY: the file is read and not written. A machine that missed switches repeats next_secret once
    for each step it missed. A step lower than the file's cannot be made (SecretStepBehind): the earlier secret was
    erased, and that is the point."""
    secret, at, own = read_secret(role, secrets_dir)
    if not own or step is None:
        return secret, at, own
    step = int(step)
    if step < at:
        raise SecretStepBehind("step %d is lower than the step this machine's secret for %r is at (%d)" % (step, role, at))
    for s in range(at + 1, step + 1):
        secret = next_secret(secret, role, s)
    return secret, at, own


def keep_secret(role: str, secret: bytes, step: int, secrets_dir: Optional[str] = None) -> bool:
    """[A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] Write the Role's secret at `step` over the Role's file, whole (written
    beside it and renamed onto it), then erase the secret it replaced: the bytes of the file that was there are
    overwritten before its last handle is closed. Every process of a machine that sees the step does this; the first
    one writes, and the rest find it done. Returns whether this call wrote."""
    import fcntl
    d = secrets_dir or SECRETS
    role = role or NO_ROLE                          # [THE_SYSTEMS_OWN_CHANNEL_IS_SEALED_V1] the network's secret moves forward as a Role's own does
    path = os.path.join(d, role)
    tmp = "%s.next.%d" % (path, os.getpid())
    dfd = os.open(d, os.O_RDONLY)
    old = None
    try:
        # The daemon, the proxy and an Admin's command on one machine all see the same step, each in its own process.
        # Reading the file's step and replacing the file is one act among them, so a process that is a step behind
        # never puts an earlier secret back over a later one. (This is a file on one machine, not the wire.)
        fcntl.flock(dfd, fcntl.LOCK_EX)
        if _read_secret(role, d)[1] >= int(step):
            return False                            # another process of this machine has already moved it there
        old = os.open(path, os.O_RDWR)              # the file being replaced: held open so it can be erased after
        size = os.fstat(old).st_size
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, _encoded(d, role, int(step), secret))      # [A_NODE_STORES_ITS_SECRETS_ENCODED_V1]
            os.fsync(fd)
        finally:
            os.close(fd)
        os.rename(tmp, path)
        os.lseek(old, 0, os.SEEK_SET)
        os.write(old, b"\0" * size)
        os.fsync(old)
        os.fsync(dfd)
        return True
    finally:
        if old is not None:
            os.close(old)
        os.close(dfd)                               # (closing it releases the hold on the directory)


_FNID: List[str] = []


def fnid_here() -> str:
    """This node's FNID: the content of /etc/fnid (FROGNET_GUID_FILE names another file, as it does for the node's
    own scripts)."""
    if not _FNID:
        path = os.environ.get("FROGNET_GUID_FILE", "/etc/fnid")
        try:
            with open(path, "r") as f:
                fnid = f.read().strip()
        except OSError as e:
            raise DoesNotOpen("this node has no FNID (%s): it cannot compute the key it sends a sealed Role under" % e)
        if not fnid or len(fnid.encode("utf-8")) > 255:
            raise DoesNotOpen("the FNID in %s is %d bytes; it is 1 to 255" % (path, len(fnid.encode("utf-8"))))
        _FNID.append(fnid)
    return _FNID[0]


def key_for(secret: bytes, role: str) -> bytes:
    """[THE_KEY_IS_THE_ROLES_SECRET_V1] (v16) The Role's own key while its secret is at this step. Nothing is sealed under it:
    a connection's keys are made from it (connection_key, v22). John, 29 Nov 2026: "Computing the new key is deterministic. Changing the key is a point in time on the wire.
    Before = one key, after = newly calculated key." "All you need is the secret key that the user itself holds."
    The first 32 bytes of HMAC-SHA384 over the Role's name, keyed with the Role's secret. Nothing that goes into it is
    on the wire: until v16 the sender's FNID and a number the Admin set went in, and both were stated in the clear.
    A new key is the secret moved forward a step (next_secret)."""
    return hmac.new(secret, b"frognet channel key\n" + role.encode("utf-8"), hashlib.sha384).digest()[:32]


def connection_key(role_key: bytes, opener: bytes, answerer: bytes, from_opener: bool) -> bytes:
    """[A_KEY_IS_ONE_CONNECTIONS_V1] (v22) The key a Role's frames are sealed under in one direction of one connection: the
    first 32 bytes of HMAC-SHA384 over the two ends' openings and which end is sending, keyed with key_for(the Role's
    secret, the Role's name). opener: the 32 bytes the end that opened the connection began with; answerer: the other's."""
    return hmac.new(role_key, b"frognet connection key\n" + opener + answerer + (b"opener" if from_opener else b"answerer"),
                    hashlib.sha384).digest()[:32]


def roles_held(secrets_dir: Optional[str] = None) -> List[str]:
    """The Roles this machine holds a secret for: the names of the files in its secrets directory."""
    try:
        return sorted(("" if n == NO_ROLE else n) for n in os.listdir(secrets_dir or SECRETS) if not n.startswith(".") and ".encoded." not in n and not n.endswith(".tmp"))
    except OSError:
        return []


def secret_fingerprint(secret: bytes) -> str:
    """Eight hex digits that are the same wherever the same secret is: for comparing two nodes by eye (the monitor
    shows them, usr/local/bin/frognet_monitor_py/channel.py, which has this same computation). They say nothing of
    the secret, and this is not the computation any key or check is made by."""
    return hmac.new(secret, b"frognet channel secret fingerprint", hashlib.sha256).hexdigest()[:8]


def wanted(setting: Optional[dict]) -> Tuple[int, str]:
    """(the number, the algorithm) a setting says. The number is 0 when the Role is not sealed."""
    s = setting or {}
    try:
        number = int(s.get("number") or 0)
    except (TypeError, ValueError):
        number = 0
    return number, str(s.get("protection") or DEFAULT_PROTECTION)


# ---------------------------------------------------------------------------------------------- numbers on the wire
def packet_id(counter: int, stream: int, reply: bool) -> int:
    return (counter << 9) | (stream << 1) | (1 if reply else 0)


def id_parts(pid: int) -> Tuple[int, int, bool]:
    """(counter, sequence, reply) of a packet ID"""
    return pid >> 9, (pid >> 1) & 0xff, bool(pid & 1)


def _varint(z: int) -> bytes:
    out = bytearray()
    while z >= 0x80:
        out.append(0x80 | (z & 0x7f)); z >>= 7
    out.append(z)
    return bytes(out)


class _Side:
    """One Role, one direction of one connection: the protocol in use, the key, and what the key was computed at."""
    __slots__ = ("role", "word", "number", "key", "protection", "state", "named", "count", "step", "unsure",
                 "secret", "plain_refused", "plain_before")

    def __init__(self, role: str):
        self.role, self.word, self.number, self.key = role, None, 0, None
        self.protection, self.state, self.named = DEFAULT_PROTECTION, {}, False
        self.count = 0                  # sending: the last counter of this Role's sequence of requests
        self.step = None                # the step of the Role's secret this side's key was computed at
        self.secret = None              # [A_SWITCH_IS_COMPLETED_WHERE_IT_IS_READ_V1] that secret, in memory: a receiving side moves it forward at a switch
        self.unsure = False             # receiving: a switch of encryption was read; the next frame says what to
        self.plain_before = False       # receiving: carried plain while the Role was not sealed here; its sender's switch not yet read
        self.plain_refused = 0          # receiving: plain messages for this sealed Role that were not taken

    def running(self) -> dict:
        return {"driver": WORDS.get(self.word, ""), "number": self.number, "protection": self.protection if self.key else "",
                "sealed": bool(self.key)}


class Link:
    """One end of one permanently open connection (the module's text).

    sock      a connected stream socket
    opener    True at the end that opened the connection: it gives each Role its sequence of packet IDs
    setting   setting(role) -> that Role's one setting as this process has read it: {driver, number, protection, step},
              or None. A number that is not 0 means the Role is sealed.
    deliver   deliver(role, sequence, counter, reply, message), called for each message in the order it is opened,
              by pump(). Without it, receive() returns them one at a time.
    secret    secret(role) -> the Role's own secret on this machine, at the step this process is on
    step      step(role) -> that step
    learned   learned(role, number, protection, step, secret): a frame opened only with the secret moved forward
    roles     roles() -> the Roles this machine holds a secret for
    """

    def __init__(self, sock, far: Tuple[str, int], opener: bool, setting: Callable, deliver: Optional[Callable] = None,
                 secret: Callable = secret_of, say: Callable = None, fnid: Optional[str] = None, step: Optional[Callable] = None,
                 learned: Optional[Callable] = None, roles: Optional[Callable] = None):
        self.sock, self.far, self.opener = sock, far, opener
        self._setting, self._deliver, self._secret = setting, deliver, secret
        self._learned = learned
        self._step = step or (lambda role: 0)
        self._roles = roles or roles_held
        self._ready: List[tuple] = []                # messages opened and not yet returned by receive()
        self._say = say or (lambda text: print("[CHANNEL-FRAME] %.6f %s" % (time.time(), text), flush=True))
        self._todo: "queue.SimpleQueue" = queue.SimpleQueue()      # what the writer is handed, in order
        self._running: Dict[str, dict] = {}          # what this end is sending under, as the writer last left it
        self.broken: Optional[str] = None            # why the writer stopped, once it has
        self.wire_failed = False                     # True when it stopped because a write to the connection failed
        self.on_broken: Optional[Callable] = None    # on_broken(why): the writer could not write
        self.on_sent: Optional[Callable] = None      # on_sent(role, reply, bytes, protocol): a message went on the connection
        self.on_running: Optional[Callable] = None   # on_running(): what running() returns has changed
        self.on_rejected: Optional[Callable] = None  # on_rejected(packet ID, why): a request this end sent was not taken, or its reply was not
        self._out: Dict[int, _Side] = {}
        self._in: Dict[int, _Side] = {}
        self._stream: Dict[str, int] = {}
        self._last_out = self._last_in = -1          # the sequence the last frame each way was on
        self._count_out: Dict[int, int] = {}         # a sequence's last counter, each way
        self._count_in: Dict[int, int] = {}
        self._opened_last: Optional[_Side] = None    # the receiving side whose key opened the last sealed frame: tried first
        self._proved: Dict[str, tuple] = {}          # a Role -> (algorithm, step, secret) that opened a frame of it here
        self._rf = sock.makefile("rb", buffering=1 << 16)
        self.sent = self.received = 0                # bytes this end has put on, and taken off, the connection
        self.calls = {"protocol": [0, 0], "encryption": [0, 0], "here": [0, 0], "rejected": [0, 0], "again": [0, 0], "received": [0, 0]}
        self._retired_said = False
        self.sent_again = 0                          # messages this end sealed and sent a second time because the far end rejected them plain   # [sent, received]
        self.rejected = 0                            # frames this end did not take
        self._nonce_head, self._nonce_n = os.urandom(8), 0
        self._nonce_in: Tuple[bytes, int] = (b"", 0)
        self._ours, self._theirs = os.urandom(32), b""       # [A_KEY_IS_ONE_CONNECTIONS_V1] the two ends' openings
        self._far_open = threading.Event()                   # the far end's has been read, or the connection is over
        self._writer = threading.Thread(target=self._write, daemon=True, name="frame-write-%s" % (far[0],))
        self._writer.start()

    # ---- the wire: a length, then one byte that says plain or sealed, then the frame
    def _id_out(self, pid: int) -> bytes:
        """A packet ID as what is not already known at the far end: whether it is on the sequence the last frame was
        on (else the sequence, one byte), and its counter as the change from one more than that sequence's last
        counter this way. The next request of the same Role is one byte of ID. For a sealed Role it is inside the seal."""
        counter, stream, reply = id_parts(pid)
        same = stream == self._last_out
        if counter:
            d = counter - self._count_out.get(stream, 0) - 1
            x = 1 + ((d << 1) if d >= 0 else ((-d << 1) - 1))
            self._count_out[stream] = counter
        else:
            x = 0
        self._last_out = stream
        return _varint((x << 2) | (2 if reply else 0) | (1 if same else 0)) + (b"" if same else bytes([stream]))

    def _id_in(self, inner: bytes) -> Tuple[int, bytes]:
        """(the packet ID, the data after it) of a frame that has been opened. It moves this end's count of the far
        end's sequences, so it is called once for each frame, in order, and only for a frame that is taken."""
        z, shift, i = 0, 0, 0
        while True:
            if i >= len(inner) or shift > 70:
                raise ConnectionGone("a frame from %s:%d does not say which message it is" % self.far)
            b = inner[i]; i += 1
            z |= (b & 0x7f) << shift
            shift += 7
            if not b & 0x80:
                break
        stream = self._last_in
        if not z & 1:
            if i >= len(inner):
                raise ConnectionGone("a frame from %s:%d does not say which sequence it is on" % self.far)
            stream = inner[i]; i += 1
        self._last_in = stream
        x, counter = z >> 2, 0
        if x:
            x -= 1
            counter = self._count_in.get(stream, 0) + 1 + ((x >> 1) if not x & 1 else -((x + 1) >> 1))
            self._count_in[stream] = counter
        return packet_id(counter, stream, bool(z & 2)), inner[i:]

    def _put(self, side: _Side, pid: int, data: bytes) -> None:
        """One frame of a Role onto the connection. A sealed Role's frame is the cipher's nonce and the sealed bytes:
        which message it is, the protocol's word and the message are all inside the seal
        ([EVERYTHING_IN_THE_DATA_SEGMENT_IS_SEALED_V1]). A Role that is not sealed sends the same bytes plain."""
        inner = self._id_out(pid) + data
        if side.key is None:
            body = PLAIN + inner
        else:
            # 12 bytes never used twice under any key: 8 drawn for this connection when it opens (and again when the
            # count runs out), never stored, and a count. The writer is the only thread here, so nothing guards it.
            self._nonce_n += 1
            if self._nonce_n >= 1 << 32:
                self._nonce_head, self._nonce_n = os.urandom(8), 1
            nonce = self._nonce_head + struct.pack("!I", self._nonce_n)
            body = SEALED + nonce + CP.PROTECTIONS[side.protection][0](side.key, nonce, NO_AAD, inner)
        unit = _varint(len(body)) + body
        try:
            self.sock.sendall(unit)
        except (OSError, AttributeError) as e:
            self.wire_failed = True                  # the connection failed under the writer; the writer did not
            raise ConnectionGone("send to %s:%d: %s" % (self.far[0], self.far[1], e)) from e
        self.sent += len(unit)

    def _take_varint(self) -> int:
        z, shift = 0, 0
        while True:
            b = self._rf.read(1)
            if not b:
                raise ConnectionGone("the far end at %s:%d closed the connection" % self.far)
            self.received += 1
            z |= (b[0] & 0x7f) << shift
            shift += 7
            if not b[0] & 0x80:
                return z
            if shift > 70:
                raise ConnectionGone("a number from %s:%d does not end: the far end does not speak this frame" % self.far)

    def _take(self) -> bytes:
        try:
            n = self._take_varint()
            if n < 1 or n > MAX_FRAME:
                raise ConnectionGone("a frame from %s:%d gives its length as %d: the far end does not speak this frame"
                                     % (self.far[0], self.far[1], n))
            body = self._rf.read(n)
            if body is None or len(body) < n:
                raise ConnectionGone("the far end at %s:%d closed the connection" % self.far)
        except (OSError, ValueError) as e:
            raise ConnectionGone("receive from %s:%d: %s" % (self.far[0], self.far[1], e)) from e
        self.received += n
        return body

    # ---- sending
    def _connection_key(self, role_key: bytes, sending: bool) -> bytes:
        """[A_KEY_IS_ONE_CONNECTIONS_V1] a Role's key made this connection's, for what this end sends or for what it reads"""
        opener, answerer = (self._ours, self._theirs) if self.opener else (self._theirs, self._ours)
        return connection_key(role_key, opener, answerer, self.opener == sending)

    def _await_far_opening(self) -> None:
        """The writer's: nothing sealed is written before the far end's opening is here."""
        self._far_open.wait()
        if not self._theirs:
            raise ConnectionGone("the connection to %s:%d ended before the far end had opened it" % self.far)

    def _key_now(self, side: _Side, s: dict) -> None:
        """This side's key as the Role's setting stands: computed from the Role's own secret at the step this process
        is on, and from nothing else ([THE_KEY_IS_THE_ROLES_SECRET_V1]). No key when the Role is not sealed."""
        number, protection = wanted(s)
        if number and protection not in CP.PROTECTIONS:
            raise DoesNotOpen("the channel of %r names the algorithm %r, which this machine has not registered" % (side.role, protection))
        side.number, side.protection = number, protection
        side.step = self._step(side.role) if number else None
        side.secret = self._secret(side.role) if number else None
        if number:
            self._await_far_opening()
        side.key = self._connection_key(key_for(side.secret, side.role.lower()), True) if number else None

    def _out_side(self, role: str, stream: Optional[int]) -> Tuple[int, _Side]:
        """This end's sending side for a Role, named on the connection before its first frame. The name is a frame of
        the Role like any other: sealed when the Role is."""
        if stream is None:
            stream = self._stream.get(role)
            if stream is None:
                if not self.opener:
                    raise ConnectionGone("this end did not open the connection to %s:%d and has no sequence for %r"
                                         % (self.far[0], self.far[1], role))
                if len(self._stream) >= STREAMS:
                    raise ConnectionGone("the connection to %s:%d already carries %d Roles" % (self.far[0], self.far[1], STREAMS))
                stream = self._stream[role] = len(self._stream)
        side = self._out.get(stream)
        if side is None:
            side = self._out[stream] = _Side(role)
        if not side.named:
            s = self._setting(role) or {}
            self._key_now(side, s)
            side.word = DRIVERS[self._driver_of(s, role)][0]
            self._put(side, packet_id(0, stream, False), role.encode("utf-8"))
            side.named = True
            self._note()
            self._say("to %s:%d, sequence %d is %r: %s" % (self.far[0], self.far[1], stream, role, side.running()))
        return stream, side

    @staticmethod
    def _driver_of(s: dict, role: str) -> str:
        name = str((s or {}).get("driver") or "tcp")
        if name not in DRIVERS:
            raise ConnectionGone("the channel of %r names the protocol %r, which this machine has not registered" % (role, name))
        return name

    def _call(self, stream: int, side: _Side, data: bytes) -> None:
        self._put(side, packet_id(0, stream, True), data)

    def _catch_up(self, stream: int, side: _Side) -> None:
        """Bring this end's sending for a Role to its setting. A change is a point in the stream: the switch call goes
        out the way things were, and everything after it is the new way ([A_CHANGE_IS_A_POINT_IN_THE_STREAM_V1]).
        John, 29 Nov 2026: "Changing the key is a point in time on the wire. Before = one key, after = newly
        calculated key." """
        s = self._setting(side.role) or {}
        word = DRIVERS[self._driver_of(s, side.role)][0]
        if word != side.word:
            self._call(stream, side, SWITCH_PROTOCOL)
            self.calls["protocol"][0] += 1
            was, side.word, side.state = WORDS.get(side.word), word, {}
            self._note()
            self._say("to %s:%d for %r: SWITCH PROTOCOL sent; %s until here, %s from here"
                      % (self.far[0], self.far[1], side.role, was, WORDS[word]))
        number, protection = wanted(s)
        step = self._step(side.role) if number else None
        if bool(number) != (side.key is not None) or (number and (protection != side.protection or step != side.step)):
            self._call(stream, side, SWITCH_ENCRYPTION)
            self.calls["encryption"][0] += 1
            self._key_now(side, s)
            side.state = {}                          # the protocol starts again from nothing at the switch, at both ends
            self._note()
            self._say("to %s:%d for %r: SWITCH ENCRYPTION sent; now %s" % (self.far[0], self.far[1], side.role, side.running()))
        elif number != side.number:
            side.number = number                     # (the owner wrote the setting again and the key did not change)
            self._note()

    def submit(self, role: str, message: bytes, on_id: Optional[Callable] = None) -> None:
        """One request for a Role. The writer gives it the next counter of the Role's sequence and calls on_id(packet
        ID) before the frame is written, so whoever waits for the reply knows what it will come back under."""
        self._hand(("request", role, message, on_id))

    def submit_on(self, stream: int, role: str, message: bytes) -> None:
        """[THE_FIRE_RIDES_THE_HOLDERS_CONNECTION_V1] A message this end sends of its own accord, on a sequence the far
        end has already named (`stream`, for `role`): a role host's daemon putting a held read's fire on the
        connection the holder's node opened. It answers nothing and nothing answers it."""
        self._hand(("request", role, message, None, stream))

    def named_to_this_end(self) -> Dict[int, str]:
        """The sequences the far end has named on this connection: {its number: the Role it is for}."""
        return {stream: side.role for stream, side in list(self._in.items())}

    def submit_reply(self, role: str, stream: int, counter: int, message: bytes) -> None:
        """The reply to the request that arrived on this sequence with this counter."""
        self._hand(("reply", role, stream, counter, message))

    def setting_changed(self, role: Optional[str] = None) -> None:
        """This process read a Role's setting anew: each sending side for that Role (every Role when none is given)
        puts its switch into the stream."""
        self._hand(("changed", role))

    def settle(self, wait_s: float = 30.0) -> None:
        """Returns when the writer has done everything handed to it before this call (a check's aid, and close's)."""
        done = threading.Event()
        self._hand(("mark", done))
        if not done.wait(wait_s) and self.broken is None:
            raise ConnectionGone("the writer of the connection to %s:%d did not come to the mark in %.0f s" % (self.far[0], self.far[1], wait_s))
        if self.broken is not None:
            raise ConnectionGone(self.broken)

    def _hand(self, item: tuple) -> None:
        if self.broken is not None:
            raise ConnectionGone(self.broken)
        self._todo.put(item)

    # ---- the writer: the one owner of this connection's wire
    def _here(self) -> None:
        """[AN_END_THAT_IS_BEHIND_IS_TOLD_WHERE_THE_ROLE_IS_V1] Something arrived that no key this machine holds opens.
        Its sender may hold a Role's secret at an earlier step: a secret moves forward only, so this end cannot go
        back to it. Before the connection is ended this end says, for each sealed Role it holds, one call under that
        Role's key as it is now. A sender that is behind opens it by moving its own secret forward, and is in step
        when it connects again. One that holds no such secret reads nothing in it."""
        said = 0
        for role in self._roles():
            try:
                s = self._setting(role) or {}
                if not wanted(s)[0]:
                    continue
                side = _Side(role)
                self._key_now(side, s)
                self._put(side, packet_id(0, STREAMS - 1, True), HERE + role.encode("utf-8"))
                said += 1
            except DoesNotOpen:
                continue
        self.calls["here"][0] += said
        self._say("to %s:%d: what it sent opens under no key this machine holds; HERE said for %d sealed Role(s), and the "
                  "connection is ended" % (self.far[0], self.far[1], said))

    def _message(self, side: _Side, pid: int, reply: bool, message: bytes) -> None:
        was = self.sent
        self._put(side, pid, side.word + DRIVERS[WORDS[side.word]][1](side.state, pid, message))
        if self.on_sent is not None:
            self.on_sent(side.role, reply, self.sent - was, WORDS[side.word])

    def _write(self) -> None:
        try:
            unit = _varint(1 + len(self._ours)) + OPENING + self._ours       # the first thing on the connection, once
            try:
                self.sock.sendall(unit)
            except (OSError, AttributeError) as e:
                self.wire_failed = True
                raise ConnectionGone("send to %s:%d: %s" % (self.far[0], self.far[1], e)) from e
            self.sent += len(unit)
            while True:
                item = self._todo.get()
                kind = item[0]
                if kind == "stop":
                    return
                if kind == "mark":
                    item[1].set()
                    continue
                if kind == "here":
                    try:
                        self._here()
                    finally:
                        item[1].set()
                    continue
                if kind == "changed":
                    for stream, side in list(self._out.items()):
                        if side.named and (item[1] is None or side.role == item[1]):
                            self._catch_up(stream, side)
                    continue
                if kind == "request":
                    _k, role, message, on_id = item[:4]
                    stream, side = self._out_side(role, item[4] if len(item) > 4 else None)
                    side.count += 1
                    counter, reply = side.count, False
                else:
                    _k, role, stream, counter, message = item
                    stream, side = self._out_side(role, stream)
                    reply, on_id = True, None
                self._catch_up(stream, side)
                pid = packet_id(counter, stream, reply)
                if on_id is not None:
                    on_id(pid)
                self._message(side, pid, reply, message)
        except ConnectionGone as e:
            self.broken = str(e)
        except Exception as e:
            self.broken = "%s: %r" % (type(e).__name__, e)
        while True:                                   # nothing handed to a writer that has stopped waits for ever
            try:
                item = self._todo.get_nowait()
            except queue.Empty:
                break
            if item[0] in ("mark", "here"):
                item[1].set()
        if self.on_broken is not None:
            self.on_broken(self.broken)

    def _note(self) -> None:
        """What this end is sending under changed (a Role named, a call sent): kept for running(), and said."""
        self._running = {side.role: side.running() for side in self._out.values() if side.named}
        if self.on_running is not None:
            self.on_running()

    # ---- receiving
    MAX_STEPS_AHEAD = 100                # John, 28 Nov 2026: "If we go too many generations (100?), it fails and must be reset by hand"

    def _sealed_role(self, role: str) -> bool:
        return bool(wanted(self._setting(role))[0])

    def _try(self, key: bytes, protection: str, nonce: bytes, sealed: bytes) -> Optional[bytes]:
        try:
            return CP.PROTECTIONS[protection][1](key, nonce, NO_AAD, sealed)
        except ValueError:
            return None

    def _search(self, role: str, nonce: bytes, sealed: bytes):
        """[THE_SECRET_IS_ADVANCED_UNTIL_ITS_KEY_OPENS_V1] The secret this machine holds for the Role is moved forward a
        step at a time, in memory, and at each step its key is tried on this frame under each registered algorithm.
        The one that opens is the sender's: (the data, the key, the algorithm, the step, the secret). Nothing is
        written to the secret's file here."""
        try:
            secret, at = self._secret(role), int(self._step(role) or 0)
        except DoesNotOpen:
            return None
        for ahead in range(self.MAX_STEPS_AHEAD + 1):
            if ahead:
                secret = next_secret(secret, role.lower(), at + ahead)
            key = self._connection_key(key_for(secret, role.lower()), False)
            for protection in CP.PROTECTIONS:
                inner = self._try(key, protection, nonce, sealed)
                if inner is not None:
                    return inner, key, protection, at + ahead, secret, ahead
        return None

    def _open_sealed(self, body: bytes) -> Tuple[str, bytes, Optional[tuple]]:
        """(the Role, the opened frame, what a search found or None) for a sealed frame. Nothing outside the seal says
        which Role it is for: the key that opens it does. The sequences already here are tried first, the one that
        opened the last frame before the others; then every Role this machine holds a secret for, with its secret
        moved forward."""
        if len(body) < 1 + 12 + CP.TAG:
            raise ConnectionGone("a sealed frame from %s:%d is %d bytes" % (self.far[0], self.far[1], len(body)))
        nonce, sealed = body[1:13], body[13:]
        sides = [x for x in self._in.values() if x.key is not None]
        if self._opened_last in sides:
            sides.remove(self._opened_last)
            sides.insert(0, self._opened_last)
        for side in sides:
            inner = self._try(side.key, side.protection, nonce, sealed)
            if inner is not None:
                self._opened_last = side
                return side.role, inner, None
        # [A_SWITCH_IS_COMPLETED_WHERE_IT_IS_READ_V1] (v17, 2 Dec 2026) A switch of encryption was read on a sequence, and
        # this is what follows it. The switch is completed here, on the thread that reads the connection, before
        # anything more is read: the new key is computed from the secret THAT SIDE OF THE CONNECTION is using, moved
        # forward, under each algorithm. John: "The key is switched inline and there is no resend." "If there is a
        # switch, you do the switch then and there and do not return from that call until you do." Until v17 the new
        # key was looked for from the secret this PROCESS is on, which its own copy of the Role's setting moves by
        # another path: when that copy was already a step past the sender's switch, nothing this end could still
        # compute opened what followed, HERE was said, the connection was ended and every request on it failed.
        for side in [x for x in self._in.values() if x.unsure and x.key is not None and x.secret is not None]:
            secret, at = side.secret, int(side.step or 0)
            for ahead in range(self.MAX_STEPS_AHEAD + 1):
                if ahead:
                    secret = next_secret(secret, side.role.lower(), at + ahead)
                key = self._connection_key(key_for(secret, side.role.lower()), False)
                for protection in CP.PROTECTIONS:
                    inner = self._try(key, protection, nonce, sealed)
                    if inner is not None:
                        self._opened_last = side
                        return side.role, inner, (inner, key, protection, at + ahead, secret, ahead)
        seen = set()
        for role in [x.role for x in self._in.values()] + list(self._roles()):
            if role in seen:
                continue
            seen.add(role)
            found = self._search(role, nonce, sealed)
            if found is not None:
                return role, found[0], found
        done = threading.Event()
        try:
            self._hand(("here", done))
            done.wait(5.0)
        except ConnectionGone:
            pass
        raise ConnectionGone("a sealed frame from %s:%d opens under no key this machine holds, nor under any of the %d steps "
                             "after the secrets it holds" % (self.far[0], self.far[1], self.MAX_STEPS_AHEAD))

    def _found(self, role: str, side: Optional[_Side], found: tuple) -> None:
        """A search opened a frame: this is the key the sender is on for the Role."""
        _inner, key, protection, step, secret, ahead = found
        self._proved[role] = (protection, step, secret)
        if side is not None:
            side.key, side.protection, side.step, side.unsure, side.secret = key, protection, step, False, secret
            self._opened_last = side
        self._say("from %s:%d for %r: its frame opens with this machine's secret moved forward %d step(s), %s"
                  % (self.far[0], self.far[1], role, ahead, protection))
        if self._learned is not None:
            self._learned(role, wanted(self._setting(role))[0] or 1, protection, step, secret)

    def _one(self, body: bytes) -> None:
        """One frame taken in, on the one thread that reads this connection: a name, a call, or a message, which is
        delivered."""
        found = None
        if body[:1] == OPENING:                              # [A_KEY_IS_ONE_CONNECTIONS_V1]
            if self._theirs or len(body) != 1 + len(self._ours) or body[1:] == self._ours:
                raise ConnectionGone("%s:%d %s: refused" % (self.far[0], self.far[1], "opened this connection a second time" if self._theirs
                                     else "gave this end's own opening back" if body[1:] == self._ours else "gave an opening of %d bytes" % (len(body) - 1)))
            self._theirs = bytes(body[1:])
            self._far_open.set()
            return
        if body[:1] == SEALED:
            if not self._theirs:
                raise ConnectionGone("a sealed frame from %s:%d came before its opening: it is on a build before channel-frame-v22, "
                                     "or it is not an end of this connection: refused" % self.far)
            nonce = body[1:13]
            role, inner, found = self._open_sealed(body)
            head, n = nonce[:8], struct.unpack("!I", nonce[8:])[0]
            if head == self._nonce_in[0] and n <= self._nonce_in[1]:
                raise ConnectionGone("a sealed frame from %s:%d was already taken on this connection: refused" % self.far)
            self._nonce_in = (head, n)
        elif body[:1] == PLAIN:
            role, inner = None, body[1:]
        else:
            raise ConnectionGone("a frame from %s:%d begins %r: the far end does not speak this frame" % (self.far[0], self.far[1], bytes(body[:1])))
        pid, data = self._id_in(inner)
        counter, stream, reply = id_parts(pid)
        if counter == 0 and reply and bytes(data[:4]) == HERE:     # [AN_END_THAT_IS_BEHIND_IS_TOLD_WHERE_THE_ROLE_IS_V1]
            self.calls["here"][1] += 1
            if role is None or data[4:].decode("utf-8", "replace") != role:
                raise ConnectionGone("a HERE call from %s:%d that is not sealed under its Role's key: refused" % self.far)
            if found is not None:
                self._found(role, None, found)
            return
        if counter == 0 and not reply:                       # the first frame of a sequence, this direction: its Role
            name = data.decode("utf-8", "replace")
            if role is None:
                role = name                                  # (a name is only a name: what follows on it is judged frame by frame)
            elif name != role:
                raise ConnectionGone("a sequence from %s:%d named %r in a frame that the key of %r opened: refused"
                                     % (self.far[0], self.far[1], name, role))
            side = self._in[stream] = _Side(role)
            side.named = True
            if not self.opener:
                self._stream.setdefault(role, stream)
            if found is not None:
                self._found(role, side, found)
            elif body[:1] == SEALED:                         # (a sequence of a Role another sequence here is already on)
                was = self._opened_last
                side.key, side.protection, side.step, side.secret = was.key, was.protection, was.step, was.secret
                self._opened_last = side
            self._say("from %s:%d, sequence %d is %r%s" % (self.far[0], self.far[1], stream, role,
                      ", sealed with " + side.protection if side.key else ", not sealed"))
            return
        side = self._in.get(stream)
        if side is None:
            raise ConnectionGone("a frame from %s:%d on sequence %d, which nothing has named" % (self.far[0], self.far[1], stream))
        if role is None:
            # [SEALED_IS_SEALED_V1] John, 29 Nov 2026: "Unsealed can exist. If an unsealed data segment is received on a
            # sealed Role it is rejected. Sealed is sealed." "Either the role is sealed or not. One setting for all."
            # ... A sender that holds the Role's secret and goes plain says so first, under the key: the switch call is
            # the point in the stream ([A_CHANGE_IS_A_POINT_IN_THE_STREAM_V1]), and what follows it on that sequence is
            # taken plain. It is how an end whose copy of the setting is a moment behind hears that the Role was
            # unsealed: the setting itself comes to it in those frames. Nobody without the secret can make that call.
            # [A_SIDE_IS_PLAIN_UNTIL_ITS_SENDERS_SWITCH_IS_READ_V1] (v20, 2 Dec 2026) whether the Role is sealed HERE is
            # this process's copy of the setting; whether THIS SIDE is sealed is a point in its sender's stream, the
            # switch call. A side that carried plain while the Role was not sealed here stays plain until its sender's
            # switch is read on it. A side that never did (a new connection or sequence) is refused as before.
            sealed_here = self._sealed_role(side.role)
            if not sealed_here and counter:
                side.plain_before = True
            if sealed_here and counter and not side.unsure and not side.plain_before:
                # [A_PLAIN_MESSAGE_FOR_A_SEALED_ROLE_IS_NOT_TAKEN_AND_NOT_ANSWERED_V1] (v18, 2 Dec 2026) John: "That is
                # a hacker trying to break in." Not taken, and nothing is said back to whoever sent it. Counted, and
                # said here the first time on a sequence and then each time the count doubles.
                self.rejected += 1
                side.plain_refused += 1
                if side.plain_refused & (side.plain_refused - 1) == 0:
                    self._say("[SEALED_IS_SEALED_V1] from %s:%d for %r, which is sealed: a plain message, NOT TAKEN and not answered (%d on this sequence so far). "
                              "Nothing sealed is affected" % (self.far[0], self.far[1], side.role, side.plain_refused))
                return
            side.key = None
        elif role != side.role:
            raise ConnectionGone("a frame from %s:%d on the sequence of %r that the key of %r opened: refused"
                                 % (self.far[0], self.far[1], side.role, role))
        else:
            if found is not None:
                self._found(role, side, found)
            side.unsure = False                              # (sealed: the switch read before it was to another key or cipher)
            side.plain_before = False
        if counter == 0:                                     # a call
            call = bytes(data[:4])
            if call == SWITCH_PROTOCOL and len(data) == 4:
                self.calls["protocol"][1] += 1
                side.state = {}
                self._say("from %s:%d for %r: SWITCH PROTOCOL read" % (self.far[0], self.far[1], side.role))
            elif call == SWITCH_ENCRYPTION and len(data) == 4:
                side.plain_before = False
                self.calls["encryption"][1] += 1
                side.unsure = body[:1] == SEALED             # only a switch said under the key lets plain frames follow
                side.state = {}
                self._say("from %s:%d for %r: SWITCH ENCRYPTION read: what follows is the new way" % (self.far[0], self.far[1], side.role))
            elif call in (REJECTED, AGAIN, RECEIVED):
                # The acknowledgement and send-again calls of the frame before v18. John, 1 Dec 2026: "Send does not
                # need an ack and it is not retried. It is a tcp socket and is guaranteed in order delivery." This end
                # sends none and does nothing with one from an end still on an earlier build; it says so once.
                if not self._retired_said:
                    self._retired_said = True
                    self._say("from %s:%d: it sent an acknowledgement or send-again call of the frame before v18 (it is on an earlier build); this end does nothing with them" % self.far)
            else:
                raise ConnectionGone("a call from %s:%d for %r that this end does not know: %r" % (self.far[0], self.far[1], side.role, data[:8]))
            return
        word = bytes(data[:4])
        name = WORDS.get(word)
        if name is None:
            raise ConnectionGone("data from %s:%d for %r begins %r, which is no registered protocol's word: refused"
                                 % (self.far[0], self.far[1], side.role, word))
        if word != side.word:
            side.word, side.state = word, {}
        message = DRIVERS[name][2](side.state, pid, data[4:])
        got = (side.role, stream, counter, reply, message)
        if self._deliver is not None:
            self._deliver(*got)
        else:
            self._ready.append(got)

    def _number(data: bytes) -> int:
        z, shift = 0, 0
        for b in data:
            z |= (b & 0x7f) << shift
            shift += 7
            if not b & 0x80:
                return z
        raise ConnectionGone("a call's number does not end")

    def receive(self) -> Tuple[str, int, int, bool, bytes]:
        """The next message: (the Role, its sequence, its counter, whether it is a reply, the message). Names and
        calls are taken on the way and not returned. For an end built without `deliver`."""
        while True:
            if self._ready:
                return self._ready.pop(0)
            self._next()

    def pump(self) -> None:
        """Read the connection for as long as it lasts, delivering each message as it is opened. It ends by raising
        ConnectionGone with the reason."""
        while True:
            self._next()

    def _next(self) -> None:
        try:
            self._one(self._take())
        except BaseException:
            self._far_open.set()                             # (a writer waiting for the far end's opening learns there is none)
            raise

    def running(self) -> Dict[str, dict]:
        """What this end is sending under, for each Role it carries here: the report's content (no key, no secret)."""
        return dict(self._running)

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
