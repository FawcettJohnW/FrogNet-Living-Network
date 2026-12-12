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
# daemon/engine/resolver.py
#
# The destination of a request that reached this daemon.
#
# [WHAT_ARRIVES_HERE_IS_FOR_THIS_NODE_V1] 29 Nov 2026. Until now this file looked the request's name up in /etc/hosts
# on every request: run here if the name was one of this node's addresses, and otherwise hand the request to this
# node's proxy to be sent on. A name that was not in this node's hosts file at that moment (a Role's memory the
# election had just placed here) was therefore sent on to nowhere and its sender was told 400. John, 29 Nov 2026:
# "The only time the proxy or daemon care about hosts AT ALL is when they are updating it. There is no other
# legitimate reason for that. ALL comms go from the node to the RAM server, so there is no fucking 'this node or
# that node' that has to happen". The sender dialed this node; the request runs here. Nothing is looked up.

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional



BUILD = "the-frame-says-the-remote-v1-20261212a"
print("[DAEMON] %s [WHAT_ARRIVES_HERE_IS_FOR_THIS_NODE_V1] a request that reaches this daemon runs on this node; "
      "/etc/hosts is not read for it" % BUILD, flush=True)


@dataclass
class Destination:
    upstream_port: int     # 8080 if local apache, else 80 to local proxy
    host_header: str       # explicit destination identity
    dest_ip: Optional[str] # resolved IP of host_header (hosts-only)
    is_local: bool


class DestinationResolver:
    def resolve(self, req_tpl, *, peer_ip: str, origin_ip: str, dest_host: str, remote=None) -> Destination:
        """The request runs on this node (its store, port 8080), under the name its sender gave.
        [THE_FRAME_SAYS_THE_REMOTE_V1] (John Fawcett, 12 Dec 2026: "on the other side, forward to the actual IP instead of the
        8080 port"; "a Remote IP and Remote Port pair of parameters that, if set, are where we send".) When the
        message carries a Remote, the request is for an ordinary host on this node's subnet: it is sent there, as it
        was made, and nothing is looked up. A message with no Remote runs here, as before."""
        host = (dest_host or "").strip()
        if not host:
            raise ValueError("semantic packet missing explicit dest_host (fail closed)")
        if remote:
            return Destination(upstream_port=int(remote[1]), host_header=host, dest_ip=str(remote[0]), is_local=False)
        return Destination(upstream_port=8080, host_header=host, dest_ip=None, is_local=True)
