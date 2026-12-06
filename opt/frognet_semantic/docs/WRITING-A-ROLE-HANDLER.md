# Writing a Role's handler

6 Dec 2026. The design is `ROLES-ON-THE-WIRE-DESIGN-20261206.md`. This says what a Role's author writes.
The code is `core/unrest_handler.py` (the base class), `core/role_stream.py` (what calls it) and
`core/handlers/skeleton_role.py` (a handler to copy).

## What a Role is on the wire

John Fawcett, 6 Dec 2026: "The proxy captures a request coming across port X, vectors it to the handler for that
port, builds the bits for the wire, and puts them on. On the other side, the bits are pulled off the wire and sent to
the handler, where they, if the handler says to, run the local command. The proxy and daemon are a single connection
between machines, but they are by Role, and there can be multiples of those." And: "The port is not the role. The
handler is identified and it handles the role."

Between two machines there is one permanent connection, proxy to daemon. Every Role's traffic crosses on it, each
Role as its own sequence under its own protocol, cipher and key. A Role's programs never open a socket to another
machine. They connect to an address and a port; the node diverts the connection to its proxy; the proxy finds the
port's handler and asks it where the connection goes; the daemon on the far machine asks the same handler what to
call there.

## A Role that writes no handler

Most Roles keep their memory in the standard RAM and are reached on the node's primary port (nominally 80). They
write nothing.

A Role with a RAM manager of its own names it in `role.json` (`"rams": {"general": {"host": "<program>"}}`). The
Role's service gives the manager a port, writes the port's definition on every machine that has the Role
(`/etc/frognet/roles.d/<role>-<port>.json`) and adds the firewall rule that diverts it. A Role's ports are put on the wire only when its `role.json`
says `"transport": "shared"`; without it the RAM is reached on its own port. With no handler named, the base class
handles the port: it looks up the Role's service host in the hosts file, the connection goes there, and the daemon
there connects to the same port on its own machine. WorldShepherd is this kind of Role.

## A Role that writes a handler

Write one when the Role decides something itself. Copy `core/handlers/skeleton_role.py` into the Role's directory as
`<role>_handler.py` and name it in `role.json`:

    "handlers": ["<role>_handler.py"],
    "handler": "<role>_handler"

The Role's install places the file in `/opt/frognet_semantic/core/handlers` on every machine that has the Role. The
proxy and the daemon load it at the first connection to one of the Role's ports and say so in their logs. The file
ends with `HANDLER = <YourClass>()`, and the class is derived from `UnRESTHandler`.

| Method | Runs in | What it answers |
|---|---|---|
| `role_on_the_wire(definition)` | proxy and daemon | The Role whose sequence, protocol, cipher and key the connection crosses under. The base returns `ROLE_NAME`. |
| `route(dialed, peer, definition)` | the proxy | `(Z, Q)`: who it came from and the machine of the RAM manager it goes through. The base looks up the Role's service host (`<role>Host.frognet`) in the machine's hosts file, whatever address the program dialed. |
| `far_target(ask, definition)` | the daemon | `(address, port)` to call on the far machine, or `None`: it is not handed on, and the program's connection is closed. The base returns the definition's target port on the far machine itself. |
| `score(cand)` | the election | How good a host one machine is for the Role's RAM, from the Role's own capability tuple. |

`dialed` is `(address, port)` as the program dialed it. `peer` is the program's own `(address, port)`. `ask` is what
the proxy sent: `{"port", "from", "to"}`. `definition` is the port's definition:
`{"role", "port", "target_port", "target_host", "handler"}`.

The handler never sees a key and never seals anything. A handler that raises closes that one connection, and the
reason is in the log of the proxy or daemon it ran in.

## What is tested

`simulation/role_port_tier.py`, between three simulated machines: a Role with no handler (checks 1 to 4b and 5), a
handler that sends a connection to the Role's RAM manager whatever address the program dialed (4c), and a handler
that refuses one (4d). `simulation/two_roles_one_wire_tier.py`: WorldShepherd and the Communicator on the same
connection at once, each under its own cipher.
