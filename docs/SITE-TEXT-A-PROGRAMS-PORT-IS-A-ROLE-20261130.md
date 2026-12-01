# Site and Magnum Croakus text: a program's own port is a Role (30 November 2026)

For the thread that holds the site tree and the Magnum Croakus build. This file is the text only. It changes no
site file. The facts are in `opt/frognet_semantic/docs/A-PROGRAMS-PORT-IS-A-ROLE-RULINGS-20261130.md` and in
revision o of the architecture document (section 4, section 5, Appendix A).

Where it goes: with the security material on the site, and in the Magnum Croakus beside the Role's channel
(chapter 39.1). Not the main page's lead.

## The text

### Any program, on its own port

A program does not have to be rewritten to run on CroakOS. A special-purpose program that talks on a port of its
own is brought in as a Role by taking over that port.

The Role names the port, a handler for it, and what the far end delivers to. When the program connects to its port, the connection is diverted on
the machine the program runs on and handed to the handler. The handler knows the program's format and prepares the
packet. The packet is reduced to a reference or a change, sealed with the Role's own cipher and key, and sent on
the one permanent connection to the other machine. There the Role's handler unpacks it and hands it to whatever
deals with its content. The program at each end still sees its own port and its own protocol.

The web traffic CroakOS has always carried is the first such Role: port 80, a handler that reads HTTP, and a web
server at the far end. It runs today. Another program is the same mechanism with its own port, handler, and target.

### You cannot tell traffic apart by port

A program's port exists only between the program and its own machine. Between machines there is one connection,
and every frame on it is sealed, with the Role it belongs to inside the seal. Someone watching the link cannot
separate a control system's traffic from web traffic by port number, because there are no port numbers to see.
They see the length of each sealed frame.

### The best use of the wire

One connection is set up once and stays up. It is not set up again for each program or each request. Each Role's
handler knows its program's format, so what crosses is a reference or a change where the program alone would have
sent the whole message again. On a slow or metered link, every program's traffic gets that.

## One line for a list of capabilities

Any program that talks on its own port can be carried as a Role, sealed, on the one connection, where its traffic
cannot be told from any other program's.
