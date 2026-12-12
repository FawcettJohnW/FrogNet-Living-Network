# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""core/subnet_node.py -- [THE_NODE_OF_A_SUBNET_V1] the FrogNet node that serves an address's subnet.

John Fawcett, 12 Dec 2026, of ordinary hosts on a subnet whose egress is a FrogNet node: "We need to look at the
target address for the request. If the target address is within the DNS of the subnet, then we need to do semantic
compression and, on the other side, forward to the actual IP instead of the 8080 port."

A FrogNet node serves a /24 and is its .1: its DHCP gives the subnet's hosts their addresses and it is their
resolver and their way out. So what is sent to a host of that subnet crosses the wire to that subnet's .1, and that
node hands it to the host. Nothing is looked up for a message and no file is read: the address says it.

    node_of("10.101.20.50") -> "10.101.20.1"     a host of 10.101.20.0/24: its node
    node_of("10.101.20.1")  -> "10.101.20.1"     a node: itself
    node_of("8.8.8.8")      -> "8.8.8.8"         not a FrogNet address: itself

10.253/16 (the transit overlay) and 10.254/16 (Chorus's own) are not served subnets: such an address is itself.
A subnet BELOW a device on a node's LAN (core/attached_subnet.py) is not known here: the other nodes are not told
of it yet.
"""
BUILD = "the-node-of-a-subnet-v1-20261212a"


def node_of(ip: str) -> str:
    p = (ip or "").strip().split(".")
    if len(p) != 4 or p[0] != "10" or p[1] in ("253", "254") or not all(x.isdigit() for x in p):
        return (ip or "").strip()
    return "%s.%s.%s.1" % (p[0], p[1], p[2])


def is_a_host_behind(ip: str) -> bool:
    """an address that is not its subnet's node: an ordinary host (or the node's own second address)"""
    return node_of(ip) != (ip or "").strip()
