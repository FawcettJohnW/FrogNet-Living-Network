#!/usr/bin/env python3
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
core/unrest_handler.py - the ONE UnREST handler interface. No special-casing.

Every semantic handler - JSON, XML, HTML, text, the role handlers - is the
SAME shape: a class exposing the complete method surface below. Dispatch is uniform:
get JSON, call the JSON handler; get XML, call the XML handler. The proxy/daemon never
branch on type - they look the handler up and call the interface.

A handler implements only the methods that mean something for it; everything else is the
empty-return default this base provides. So:
  * a FORMAT handler (JSON/XML/HTML/text) overrides only the codec slot
    (learn_*/extract_*/rebuild_reply/decode_payload) - compress and decompress - and
    inherits `return`-style no-ops for election and lifecycle.
  * a pure ROLE handler (databasehost) overrides election (score/evaluate) and
    inherits the real lifecycle (advertise/hostReset) below; its codec slot is `return`.

THE LIFECYCLE IS REAL ON ANY HANDLER THAT NAMES A ROLE. `advertise()` dual-writes this
handler's <role>/capability tuple (perf inside, from frognet_capability_probe.sh) to BOTH
databasehost_control.frognet (authoritative election input) and databasehost.frognet
(mirror for normal consumers). `hostReset()` re-advertises. A handler with ROLE_NAME=None
(a pure format handler) returns from both - empty, by design.
"""
from __future__ import annotations

import json
import subprocess
from typing import Any, Dict, List, Optional, Tuple

CONTROL_DBHOST = "databasehost_control.frognet"   # deterministic, authoritative election input
DATA_DBHOST = "databasehost.frognet"              # elected/floating mirror for normal consumers
CAPABILITY_PROBE = "/usr/local/bin/frognet_capability_probe.sh"


def _tuples():
    """The tuple client (put/get/role_scope/prune): core.frognet_tuples, on
    PYTHONPATH=/opt/frognet_semantic. Returns the module or None - advertise then
    degrades to a no-op rather than raising into a reconcile."""
    try:
        from core import frognet_tuples as T  # type: ignore
        return T
    except Exception:
        return None



def _same_store(a: str, b: str) -> bool:
    """True when two dbhost names land on the same machine.

    [HOSTS_ONLY_V1] /etc/hosts, never the resolver: this has to agree with the
    file the rest of the node routes by. A name that cannot be resolved is
    treated as DISTINCT -- an unresolvable mirror target is a reason to attempt
    the write and log the failure, not to silently skip it.
    """
    if a == b:
        return True
    try:
        from core.hosts_only import try_resolve
    except Exception:
        return False
    ra, rb = try_resolve(a), try_resolve(b)
    return bool(ra and rb and ra == rb)


class UnRESTHandler:
    """The single interface every semantic handler conforms to. Subclasses override only
    what they implement; the rest are the empty-return defaults here."""

    # ---- identity -----------------------------------------------------------
    ROLE_NAME: Optional[str] = None        # a content-only handler names no role
    CANDIDATE_TYPE: Optional[str] = None
    DEFAULT_PORT: Optional[int] = None

    @property
    def mode(self) -> str:
        return self.ROLE_NAME or ""

    # ---- codec slot (compress & decompress) ---------------------------------
    # Defaults are typed empties so a non-codec handler is inert on this path, never
    # an AttributeError and never a wrong-typed return that breaks a caller.
    def learn_request_template(self, body_text: Any) -> Dict[str, Any]:
        return {}

    def learn_reply_template(self, body_text: Any) -> Dict[str, Any]:
        return {}

    def extract_request_dynamic(self, body_text: Any,
                                fragment: Dict[str, Any]) -> List[Tuple[str, Any]]:
        return []

    def extract_reply_dynamic(self, body_text: Any,
                              fragment: Dict[str, Any]) -> List[Tuple[str, Any]]:
        return []

    def rebuild_reply(self, fragment: Dict[str, Any], values: List[Any]) -> str:
        return ""

    def decode_payload(self, rebuilt_body: Any) -> bytes:
        return b""

    # ---- election slot ------------------------------------------------------
    def score(self, cand: Dict[str, Any]) -> float:
        return -1.0        # ineligible by default - a content handler never wins a role

    def evaluate(self, hosts_list):
        return None

    # ---- lifecycle slot (REAL for any role-naming handler) ------------------
    def advertise(self, blob: Optional[Dict[str, Any]] = None,
                  control: str = CONTROL_DBHOST, data: str = DATA_DBHOST,
                  probe: str = CAPABILITY_PROBE,
                  logger=lambda s: None) -> Dict[str, Any]:
        """Dual-write THIS handler's <role>/capability (perf inside the blob) to BOTH the
        control DB (election input) and the data DB (mirror). No-op for a handler with no
        ROLE_NAME. own=False: a refresh that must outlive this call and age out by ts.
        `blob` may be passed in so a driver probes once and fans it across roles."""
        rep: Dict[str, Any] = {"handler": type(self).__name__, "role": self.ROLE_NAME,
                               "written": [], "consistency": "ok"}
        if not self.ROLE_NAME:
            return rep                                  # content-only handler: return()
        T = _tuples()
        if T is None:
            rep["consistency"] = "tuples_unavailable"
            return rep
        if blob is None:
            blob = self._probe_capability(probe, logger)
        if blob is None:
            rep["consistency"] = "probe_unavailable"
            return rep
        try:
            scope = T.role_scope(self.ROLE_NAME)
        except Exception as e:
            rep["consistency"] = f"scope_error:{e}"
            return rep
        # [MIRROR_ONLY_WHEN_IT_IS_A_DIFFERENT_MACHINE_V1] control and data are two
        # NAMES, not necessarily two hosts. Until databasehost floats away from
        # databasehost_control they are the same box, and this loop wrote the same
        # record to it twice -- three times when the caller also passes the freshly
        # resolved control IP, since the merge does:
        #
        #   PUT dbhost=databasehost_control.frognet -> 10.250.250.1
        #   PUT dbhost=10.250.250.1                 -> 10.250.250.1
        #   PUT dbhost=databasehost.frognet         -> 10.250.250.1
        #
        # all carrying the identical SD:capability.host:<ip>:<role> row, each with
        # its own prune_self_stale_capability sweep behind it. On a node where the
        # store is slow that is three timeouts per role per merge for one write's
        # worth of information.
        #
        # Resolve both through /etc/hosts ([HOSTS_ONLY_V1], same file the rest of
        # the node routes by) and drop the mirror when it lands on the same address.
        # When the data host HAS floated, both writes happen exactly as before.
        _targets = [control]
        if _same_store(control, data):
            logger(f"ADVERTISE mirror_skipped role={self.ROLE_NAME} "
                   f"reason=data_is_the_same_host_as_control data={data}")
        else:
            _targets.append(data)
        for dbhost in _targets:                         # control authoritative, data mirror
            try:
                ok = T.put(self.ROLE_NAME, "capability", scope, blob, dbhost=dbhost, own=False)
            except Exception as e:
                logger(f"ADVERTISE put_exc role={self.ROLE_NAME} dbhost={dbhost} err={e}")
                continue
            if ok:
                rep["written"].append(f"{self.ROLE_NAME}@{dbhost}")
                try:
                    T.prune_self_stale_capability(self.ROLE_NAME, "capability", dbhost=dbhost)
                except Exception:
                    pass
        return rep

    def hostReset(self) -> Dict[str, Any]:
        """Trigger-agnostic reconcile (boot / merge / float): re-advertise to both DBs so a
        floated host carries this node's current capability for the next election round."""
        return self.advertise()

    # ---- wire slot [THE_HANDLER_HANDLES_THE_ROLE_V1] --------------------------
    # John W. Fawcett, 6 Dec 2026: "The proxy captures a request coming across port X, vectors it to the handler for
    # that port, builds the bits for the wire, and puts them on. On the other side, the bits are pulled off the wire
    # and sent to the handler, where they, if the handler says to, run the local command." And: "The port is not the
    # role. The handler is identified and it handles the role." And: "On the daemon side, it is not necessarily Apache
    # that is invoked."
    #
    # A port's definition on a machine (core/role_stream.py) names its handler. These three are what the proxy and the
    # daemon call on it. The defaults serve a Role whose port is its own RAM manager and that needs nothing else: such
    # a Role writes no handler at all.
    def role_on_the_wire(self, definition: Dict[str, Any]) -> str:
        """the Role this handler handles: whose sequence, protocol, cipher and key the connection crosses under.
        [A_ROLE_MAY_USE_THE_PORT_80_CHANNEL_V1] "" is the system's own channel, the one the SystemRam's and the
        ControlRam's port 80 traffic crosses in: a Role whose definition says "channel": "system" has no sequence or
        key of its own and is mixed into that traffic (John, 4 Dec 2026: "A Role is not required to share the System
        RAM wire, but it can if it wants to be obscured"; 6 Dec: "The Kart game and OpenEOC should use the port 80
        channel")."""
        if str(definition.get("channel") or "") == "system":
            return ""
        return (self.ROLE_NAME or str(definition.get("role") or "")).lower()

    def route(self, dialed: Tuple[str, int], peer: Tuple[str, int],
              definition: Dict[str, Any]) -> Tuple[str, str]:
        """(the proxy) "The Role says This message came from Z and needs to go through the RAM manager at Q."
        Returns (Z, Q). [THE_ROLE_LOOKS_UP_ITS_SERVICE_HOST_V1] (John, 6 Dec 2026: "The role looks up the service host";
        "It goes to <role>-host.frognet, right?") The default: Q is where this machine's hosts file puts the Role's
        service host -- the definition's "service_host", <role>Host.frognet when it names none -- whatever address the
        program dialed. A machine whose hosts file does not name it is not in the Role: LookupError, and the
        program's socket is closed."""
        from core import hosts_only
        name = str(definition.get("service_host") or "%sHost.frognet" % definition.get("role"))
        # the file itself, read now: a connection is opened seldom, and hosts_only's timed copy can be older than the
        # election that has just named the host (seen in the simulator: a machine told it was not in the Role)
        q = hosts_only._read_hosts_map().get(name)
        if not q:
            raise LookupError("this machine's hosts file does not name %s: it is not in the Role" % name)
        return "%s:%d" % (peer[0], peer[1]), q

    def far_target(self, ask: Dict[str, Any], definition: Dict[str, Any]) -> Optional[Tuple[str, int]]:
        """(the daemon) what is called on this machine for a connection that came off the wire: (address, port), or
        None when the handler says it is not to be handed on. `ask` is what the proxy sent: {"port": the port dialed,
        "from": Z, "to": Q, the service host's address}. The default: the definition's target port (the port dialed, when it names none) at the address dialed, which
        is this machine's (the Role's own RAM manager); a definition with "target_host" names another address."""
        return (str(definition.get("target_host") or ask.get("to") or ""), int(definition.get("target_port") or ask.get("port") or definition["port"]))

    # ---- shared helper ------------------------------------------------------
    @staticmethod
    def _probe_capability(probe: str, logger) -> Optional[Dict[str, Any]]:
        try:
            out = subprocess.run([probe], capture_output=True, text=True, timeout=10)
            if out.returncode != 0 or not out.stdout.strip():
                logger(f"ADVERTISE probe_fail rc={out.returncode}")
                return None
            return json.loads(out.stdout)
        except Exception as e:
            logger(f"ADVERTISE probe_exc={e}")
            return None
