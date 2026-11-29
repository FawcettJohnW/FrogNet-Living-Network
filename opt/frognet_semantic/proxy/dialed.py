# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""proxy/dialed.py -- the address a redirected connection was dialed to. Standard library only; reads no file."""
import socket
from typing import Optional, Tuple

# [THE_ADDRESS_DIALED_IS_THE_DESTINATION_V1] John, 29 Nov 2026: "Having hosts as the authority does not mean you have to
# verify every goddamned message. If you got the message, there is a relationship no matter what you say"; "it does
# not need to verify shit on the way in. There is no fucking reason to do any of that."
#
# A program on this node (or a device on its LAN) resolves a memory's name ITSELF and connects to that address, port
# 80. The firewall redirects the connection into this proxy (etc/setup_iptables: nat OUTPUT and PREROUTING, -d
# 10.0.0.0/8 --dport 80 -j REDIRECT). Until now the proxy threw the dialed address away, took the NAME from the
# request and looked it up in /etc/hosts again, reading the file for every request; when the file did not have the
# name at that instant it answered 400 "Missing/invalid Host header" and the request never left the node. On John's
# network, 29 Nov 2026 09:00:19, on Seattle3B: three reads channel_admin had addressed to Seattle5 were refused that
# way inside one second while a fourth, the same name, went through; the admin then wrote the Role's setting without
# having read it and the store refused the write. The Role was not sealed.
#
# The connection already says where the message is going: the kernel keeps the address the client dialed on the
# redirected socket (SO_ORIGINAL_DST). The proxy sends there. The name rides along as the memory's name and is not
# looked up. No file is read and nothing is checked, for any message.
BUILD = "no-hosts-lookup-for-a-message-v1-20261129a"
_SO_ORIGINAL_DST = 80
print("[PROXY] %s [THE_ADDRESS_DIALED_IS_THE_DESTINATION_V1] a request goes to the address its sender dialed; "
      "/etc/hosts is not read for it" % BUILD, flush=True)


def dialed_destination(conn) -> Optional[Tuple[str, int]]:
    """(address, port) the client dialed, for a connection the firewall redirected into this proxy; None for a
    connection made to this proxy itself (nothing was redirected: the kernel has no other destination for it)."""
    import struct
    try:
        raw = conn.getsockopt(socket.SOL_IP, _SO_ORIGINAL_DST, 16)
        here = conn.getsockname()
    except OSError:
        return None                                  # the kernel's answer: this connection was not redirected
    if len(raw) < 8:
        return None
    ip, port = socket.inet_ntoa(raw[4:8]), struct.unpack("!H", raw[2:4])[0]
    if (ip, port) == (here[0], here[1]):
        return None
    return ip, port
