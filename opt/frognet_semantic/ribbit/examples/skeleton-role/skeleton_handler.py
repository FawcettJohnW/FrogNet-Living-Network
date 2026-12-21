# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""skeleton_handler.py -- the skeleton Role's handler. fdf-app places it in /opt/frognet_semantic/core/handlers on every
machine that has the Role (role.json: "handlers", "handler"); the node's proxy and daemon load it at the first
connection to one of the Role's ports.

It changes nothing: the base class already looks up the Role's service host (skeletonHost.frognet) and hands the
connection to the RAM manager there. It is here so a new Role has the three places to write in:
route() (the proxy: where it goes), far_target() (the daemon: what is called), score() (the election)."""
from core.unrest_handler import UnRESTHandler


class SkeletonRole(UnRESTHandler):
    ROLE_NAME = "skeleton"

    def route(self, dialed, peer, definition):
        return super().route(dialed, peer, definition)          # skeletonHost.frognet, from this machine's hosts file

    def far_target(self, ask, definition):
        return super().far_target(ask, definition)              # the RAM manager's port on the service host


HANDLER = SkeletonRole()
