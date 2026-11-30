# A program's own port is a Role: rulings of 30 November 2026

John W. Fawcett's rulings, in his words, and what they mean in the code. John, 30 November 2026: "this is simple
polymorphism and configuration, mostly complete, but it needs a good test network." The mechanism is in the code and
the first Role runs on it; "Where the code stands" says which values are still fixed where a setting will be read.

## The rulings

- "Right now, frognet only works with port 80. I don't see why it can't deal with all traffic."
- Not every port diverted, and not raw bytes on the wire: "A special purpose program that uses its own ports can be
  turned this way."
- "It's a role, and the role has its own handler and protocol that go to the other side. They would still call
  something to deal with their message format and content. Intercept is by hijacking the port the program talks to."
- "We divert the previous port specific traffic to use the permanent socket."
- The order: "the hijacked socket calls the handler, which prepares the packet, and so on."
- Which handler a hijacked socket calls: "That has to be a role specific setting. The existing is the first role."
- What it gives: "Can't tell traffic apart by port anymore", and "Optimal use of the wire."
- Earlier, 23 November 2026: "FrogNet was designed for use as a replacement for Apache as the user-space transport.
  That's why it works without kernel modules. It can work across any port, but the internal mechanism will call
  Apache at the end, unless the handler on the other end does something different. That was the method for getting
  other non-Apache systems into the fold."

## The design

1. A program that talks on a port of its own is brought in as a Role. The program is not changed.
2. The Role's setting names three things: the port the program talks to, the handler for it, and what the far end
   delivers to. Two Roles that name the same port on one machine are a configuration error; no rule picks one.
   The three are kept where the Role's
   protocol, cipher and key are kept: in the Role's own RAM (ruling of 28 November 2026,
   `ROLE-SETTING-IS-IN-THE-ROLES-RAM.md`).
3. On the machine the program runs on, a connection to that port is diverted. The diverted socket calls the Role's
   handler with what the program sent, and with the address and port the program dialed.
4. The handler prepares the packet in the Role's protocol. It understands the program's format; the proxy does not
   have to.
5. The packet goes through SAME/DIFF, is sealed under the Role's cipher and key, and goes on the permanent socket
   to the other machine. Nothing new is opened for it.
6. At the other machine the Role's handler unpacks the packet and hands it to the Role's delivery target, which is
   whatever deals with its format and content.
   The answer comes back the same way.
7. The existing path is the first Role: port 80, the handler that reads HTTP, delivery to the web server on 8080. It is not
   a special case. A second program is a second Role's setting and its handler.

## What follows

- **Traffic cannot be told apart by port.** A program's port exists only between the program and its own machine.
  Between machines there is one connection, each frame sealed, the Role's place in its sequence inside the seal
  (channel frame v16; its rulings are `CHANNEL-FRAME-V16-RULINGS-20261129.md` on the branch `communicator-ram-sealed-wip-20261129`. In frame v15, which this branch has, the place in the sequence is outside the seal).
- **The wire is used once for everything.** One connection set up once; each Role's traffic reduced to a reference
  or a change by a handler that knows its format.

## Where the code stands (checked on `communicator-keys-20261124` and `communicator-ram-sealed-wip-20261129`, 30 November 2026)

| | File | Today |
|---|---|---|
| Diversion | `etc/setup_iptables`, the two `--dport 80 -j REDIRECT` rules | TCP to `10.0.0.0/8` port 80 only, fixed in the script |
| The dialed address and port | `opt/frognet_semantic/proxy/dialed.py`, `proxy/proxy_main.py` (`dialed_destination`) | Both are read from the diverted socket. The address is used; the port is dropped |
| What the diverted socket calls | `proxy/proxy_main.py`, `FrogNetProxyHandler` | An HTTP request reader (GET and POST). Anything that is not HTTP is refused before any Role sees it |
| Delivery at the far end | `daemon/engine/` (`execution.py`, `session.py`) | The web server on port 8080 |
| Handlers for content | `core/json_handler.py`, `xml_handler.py`, `html_handler.py`, `text_handler.py`, `unrest_handler.py`, `openqasm_handler.py` | Chosen by the content of an HTTP body |
| A Role's protocol, cipher and key | `core/channel_setting.py`, `core/channel_frame.py`, `core/transport_driver.py` | Per Role, in the Role's RAM; the setting has no port, no handler and no delivery target in it |

## What is left

Configuration and one derivation, on a mechanism that is already there.

1. The Role's setting carries its port, its handler and its delivery target.
2. The diversion rules are written from the settings of the Roles a machine holds, not fixed at 80. FrogNet's own
   ports (ping-pong 9009, the wire, the reflect port) are never diverted.
3. The proxy finds the Role by the port that was dialed and calls that Role's handler with the socket. The HTTP
   reader becomes the first Role's handler.
4. The dialed port crosses with the request, and the far end calls the Role's handler, which delivers to the Role's
   program. The web server on 8080 becomes the first Role's delivery.
5. A test network: a second program with its own port and a format that is not HTTP, carried between nodes with
   the first Role's traffic on the same connection, sealed, with the channel test's changes made under it. In the
   simulator first, then on real nodes.
