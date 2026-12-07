# Roles on the wire: the design (6 Dec 2026)

> **Read first.** The last section of this document, "The flow as John Fawcett confirmed it", governs: where an
> earlier section says a connection goes to the address the program dialed, or that every Role's port is diverted,
> it describes the first build of 6 Dec, which was changed the same day. To build a Role, read `BUILDING-A-ROLE.md`.

John W. Fawcett's design, as he stated and corrected it on 6 December 2026, with what is in the code and the order
it is being built in. Written for a reader with no knowledge of the conversation it came from. His words are in
quotation marks.

## Why this document exists

From 4 to 6 December a Role's own RAM (WorldShepherd's ticket manager on port 38035) was reached by programs
dialing that port on another machine themselves. That put a second set of sockets beside the wire, and everything
built on it was a second mechanism: a second frame and setting path on those sockets
(`ribbit/cpp/src/role_channel.cpp`, `sealed_stream.cpp`, `fdf-app`'s setting file), 5-second socket limits and a
machines-up file to end them, and an admin check value handed out before a session. John, 6 Dec: "All you were
supposed to do is take the Homa shit and the worldshepherd shit and turn it into a generic template for roles. That
obviously means doing the security and encryption work." And of the Role's RAM on its own port: "No it is not a
separate socket."

## The system

**1. There is memory, and there is the wire.** A program reads and writes a RAM and holds reads on it. Between
machines there is one permanent connection, proxy to daemon, and everything rides it. "FrogNet Hosts are the gateway
machines for their networks and they will trap ALL traffic from the entire network. This is by design."

**2. A Role is a handler.** One base class: `core/unrest_handler.py`, `UnRESTHandler` (a codec slot, an election
slot `score`/`evaluate`, a lifecycle slot `advertise`/`hostReset`). "The port is not the role. The handler is
identified and it handles the role." The SystemRam and ControlRam are the first handlers.

**3. The Role's key is the Role's edge.** "For a given role, only machines in that role know anything about it." A
machine outside a Role routes its traffic and cannot open it.

**4. Reach is the gateway's; authority is the Role's.** "Devices attached to the network serving a role do not need
special credentials to access the role." A device whose gateway does not serve the Role holds the Role's secret:
"The phone can work. You give it the secret through the QR code." "The role's secret needs to be something a human
can remember."

**5. Each Role has its own RAM, on one of its own participants.** "The RAM manager for a role is elected by the
participants in the role and only messages to that Role go through those managers." "I don't want to run separate
RAM managers for all these Roles that don't need them. Most Roles can be served from the standard system RAM.
However, because of security or topology or whatever, the admin needs to be able to say where." A standard Role's
memory is the standard RAM (`api.php`) on its elected participant. It is open: "If A needs to be private it can be
made so." A Role that needs more brings its own RAM manager.

**6. The Role decides where a message goes.** "Not every host runs every role, and that's why the Role is the one to
decide where a message has to go. The Role says This message came from Z and needs to go through the RAM manager at
Q." "When a message for a Role is received, it is the responsibility of the Role to decide what to do -- usually set
something in its own RAM. For the other participants to see and fire off that held read, they must have registered
it, which only happens for the machines that have the role manager running."

**7. Capability is per Role.** "The capability tuples are also per-role and may contain whatever role-specific
information is required to make the hosting decision."

**8. The far side.** "On the daemon side, it is not necessarily Apache that is invoked." Each Role's definition
names what its handler invokes there: Apache on 8080 (the base, admin can change it), the standard RAM's API, the
Role's own RAM manager, any other local server or command, or nothing.

## One request (John's words, 6 Dec)

"Each RAM is its own memory, period, and each has its own RAM controller controlling that memory. That memory is
listening on some port on the machine, waiting for connections. Each RAM client is a library on the client machines.
Its job is to make the connection to the RAM manager it is using. That happens on both sides of the wire, but the
wire itself is set up between the proxy and daemon. The admin sets up the ControlRam and SystemRAM configurations.
These specify the port to use for the primary IPTables connection. It is nominally port 80, but they can change
that. ... The proxy and daemon may specify additional Roles to be served off of this connection. When it does, it
specifies the intercept port and the thing to be called on the remote side. The proxy captures a request coming
across port X, vectors it to the handler for that port, builds the bits for the wire, and puts them on. On the other
side, the bits are pulled off the wire and sent to the handler, where they, if the handler says to, run the local
command. The proxy and daemon are a single connection between machines, but they are by Role, and there can be
multiples of those."

## Flows, three Roles on four machines

Role 1 on A, B, C; Role 2 on B, C, D; Role 3 on A, C, D. Each Role is a star centred on its elected RAM host.
Suppose Role 1's is A, Role 2's is B, Role 3's is C. Then B and C send Role 1 to A; C and D send Role 2 to B; A and D
send Role 3 to C. The wire A-C carries Role 1 and Role 3, each its own stream under its own protocol, cipher and
key. D holds no Role 1 secret and hears nothing of it. If D reaches C only through B, B carries Role 3 and cannot
open it. If Role 1's RAM moves to B, Role 1's participants reassert there; Roles 2 and 3 see nothing.

## Security, as John ruled on each point (6 Dec)

- A Role's handler runs with the proxy's and daemon's privileges: "True, but not required." A Role may run its
  handler in its own service.
- The standard RAM can be read, written and deleted by any machine: "This is why the Role has its own RAM."
- Forged or erased election input for an unsealed Role, a replayed recorded connection, one secret per Role: by
  design.
- Nothing computed from a Role's secret is kept outside the Role. `fdf-app` made the Role's secret from the admin
  key and kept an admin check value in the ControlRam; a guess at the admin password could be tested unseen and gave
  the Role's secret. That is removed: the secret is its own phrase, a machine knows it is right because the Role
  opens, and the admin password is checked inside the Role.

## What is in the code (read 6 Dec)

| | Where | Today |
|---|---|---|
| The base class | `core/unrest_handler.py` | `UnRESTHandler`; `core/role_registry.py` registers one Role, `databasehost` |
| A second Role system | `fdf/bin/fdf-app`, `fdf_role.py`, `role.json`, `fdf_select`, `(fdf-app, can, ...)` tuples | built 4 Nov to 5 Dec beside the base; WorldShepherd is its only `role.json` |
| Handler lookup | `core/format_registry.py` | by content (JSON, XML, HTML, text); none by Role |
| Diversion | `etc/setup_iptables` lines 79-80 | port 80 only; `proxy/proxy_main.py` reads the dialed port and drops it |
| The far side | `daemon/upstream/client.py` | one upstream, 8080 |
| The frame | `core/channel_carrier.py`, `core/channel_frame.py` | one connection to each destination, each Role its own sequence, protocol, cipher and key; a message the accepting end sends unasked (`submit_on`) |
| Pacing | `core/pace.py` | per far machine in the proxy, per upstream port in the daemon; per Role only in WorldShepherd's store |
| A RAM session | `ribbit/cpp/src/frogram.cpp` | the client end of FNWP on three connections; `ram_host.cpp` is the far end |

## Build order

1. **A Role's port on the wire** (`core/role_stream.py`): a connection a program makes to a Role's port is diverted
   to the proxy; the Role's handler names where it goes; its bytes cross as that Role's stream on the frame carrier;
   the daemon's end hands them to what the Role's definition names on that machine. Test between simulated machines.
2. **The Role's definition names its port, its handler and its far side**, and the base class carries them.
3. **WorldShepherd and the Communicator** on their own managers through (1); the direct sockets, the second frame
   and setting path, the socket limits and the machines-up file removed.
4. **The kart game and OpenEOC** as standard Roles on the port 80 channel.
5. **Per-Role capability and election by the Role's participants only.**
6. **The Role's secret is its own phrase; no check value outside the Role.**
7. **The fourteen scenarios** as simulator tests; the full simulator; documents, site and Croakus.

## The flow as John Fawcett confirmed it (6 Dec 2026, 13:39). Where this differs from anything above, this governs.

1. The Role is a service. Installing it on a machine makes that machine a participant. Only participants know
   anything about the Role.
2. Its RAM host is elected from the Role's participants, from the Role's own capability tuples. The result is the
   name `<role>Host.frognet` (a Team's: `<team>Host.<app>`) in each participant's hosts file.
3. "The ram runs where the ram runs and it listens on whatever port it listens on." A droplet can host any RAM.
4. A program opens a raw socket to the Role's port with the session library. It knows nothing else about the network.
5. The node takes that socket only if the Role's definition says it shares the transport (`role.json`:
   `"transport": "shared"`). "The only change was that the definition of a role can include that it shares a ram host
   transport with another service." A Role that does not say so gets no firewall rule and is reached on its own port.
6. "The role looks up the service host." The Role's handler resolves `<role>Host.frognet` from the machine's hosts
   file, whatever address the program dialed. A machine whose hosts file does not name it is not in the Role, and the
   socket is closed with the reason in the proxy's log.
7. It goes on the node's one permanent socket to that host's daemon, the one port 80 uses, marked with its Role and
   sealed under the Role's key. "It should go via the dedicated socket to the daemon. Not separate channels."
8. The daemon unpacks it and calls the Role's handler, which hands it to the RAM manager on that machine. When the
   service host is the program's own machine, it is handed to the manager there and nothing crosses the wire.
9. Answers and held-read fires come back on the connection they arrived on. The RAM host never dials toward a node.
10. A participant's order, on start and after any change of RAM host: write its own, set its holds, then read.

In the code: 4, 5, 6, 7, 8, 9 (`core/role_stream.py` v5, `core/unrest_handler.py` `route()`, `fdf-app` r76;
`simulation/role_port_tier.py` checks 1, 1b, 1c, 2). Not built: the per-Role capability tuples of 2 (they are in the
SystemRam, read by every machine). Not tested as a sequence over the wire: 10.

Two things were built earlier on 6 Dec and changed the same day, and must not be built again: the node diverting
every Role's port whether or not the Role said it shares the transport (it would have taken a connection meant for a
RAM on a droplet, which has no daemon, and closed it); and the connection going to whatever address the program
dialed instead of the Role's service host.

