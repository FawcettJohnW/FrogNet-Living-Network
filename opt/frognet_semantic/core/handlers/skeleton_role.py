# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""core/handlers/skeleton_role.py -- [THE_HANDLER_HANDLES_THE_ROLE_V1] a Role's handler, to copy.

Copy this file to your Role's directory as <role>_handler.py, name it in the Role's role.json ("handlers":
["<role>_handler.py"], "handler": "<role>_handler"), and change what is marked. The Role's install places it in
/opt/frognet_semantic/core/handlers on every machine that has the Role; the node's proxy and daemon load it the
first time a connection to one of the Role's ports arrives.

A Role whose port is its own RAM manager, reached at the address its programs dial, needs no handler: the base class
(core/unrest_handler.py, UnRESTHandler) is its handler. Write one when the Role decides something itself:

  route()        where a connection goes. "The Role says This message came from Z and needs to go through the RAM
                 manager at Q." Runs in the proxy of the machine the program is on (or that machine's gateway).
  far_target()   what is called on the far machine, or None when it is not to be handed on. Runs in the daemon there.
                 "On the daemon side, it is not necessarily Apache that is invoked."
  score()        how good a host this machine is for the Role's RAM, from the Role's own capability tuple.
                 "The capability tuples are also per-role and may contain whatever role-specific information is
                 required to make the hosting decision."

The handler never sees a key and never seals anything. What crosses between machines crosses on the one framed
connection, as the Role's own sequence under the Role's protocol, cipher and key; the wire's two ends do that.
docs/ROLES-ON-THE-WIRE-DESIGN-20261206.md is the design; docs/WRITING-A-ROLE-HANDLER.md walks through this file.
"""
from typing import Any, Dict, Optional, Tuple

from core.unrest_handler import UnRESTHandler


class SkeletonRole(UnRESTHandler):
    ROLE_NAME = "skeleton"                            # CHANGE: your Role's name, lower case, as in role.json

    def route(self, dialed: Tuple[str, int], peer: Tuple[str, int], definition: Dict[str, Any]) -> Tuple[str, str]:
        # The base: it goes to the Role's service host, <role>Host.frognet in this machine's hosts file, whatever
        # address the program dialed. Change this when the Role decides by something else it holds.
        return super().route(dialed, peer, definition)

    def far_target(self, ask: Dict[str, Any], definition: Dict[str, Any]) -> Optional[Tuple[str, int]]:
        # The base: the definition's target port on this machine. Return another (address, port) to call something
        # else, or None to refuse (the program's connection is then closed and the reason is in the daemon's log).
        return super().far_target(ask, definition)

    def score(self, cand: Dict[str, Any]) -> float:
        # `cand` is one machine's capability tuple for this Role. Higher is better; below zero cannot host.
        return float(cand.get("score") or 0.0)


HANDLER = SkeletonRole()
