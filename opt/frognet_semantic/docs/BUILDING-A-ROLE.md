# Building a Role

6 Dec 2026. This is the one document to read to build, package, install and run a Role, and to know what a Role does
when its RAM moves. It is written for a reader, a person or an AI, who has seen none of the conversations behind it.
Everything it says is in the code named beside it and is run by the tests named at the end.

The example throughout is the skeleton Role, `opt/frognet_semantic/ribbit/examples/skeleton-role`. It is complete
and does nothing useful. Copy it. Six real systems are packaged the same way and are the examples to read next:

| Role | Where | What it shows |
|---|---|---|
| WorldShepherd | `opt/frognet_semantic/ribbit/examples/worldshepherd` | A RAM manager of its own with its own rules; shares the transport; its own Admin layer. |
| The Communicator | `opt/frognet_semantic/ribbit/examples/communicator` | An existing product made a Role without changing its apps: named ports, a second program beside its RAM, its RAM where the SystemRam is. |
| FrogNet Kart | `opt/fdf/src/fdf-source/rinab/kart` | The platform's RAM manager with a service beside it; stays on its own port. |
| MQTT | `opt/frognet_semantic/ribbit/examples/mqtt` | A stock server made a Role: Mosquitto beside its memory on the elected machine, static node programs, stock clients on any node dial `mqttHost.frognet:1883`. |
| FrogTorch | `opt/frognet_semantic/ribbit/examples/pytorch` | A RAM written in Python with its own transport drivers; the participants (PyTorch's ranks) are the user's programs and nothing is started for them. |
| The skeleton | `opt/frognet_semantic/ribbit/examples/skeleton-role` | The least a Role is. |

## 1. What a Role is

John Fawcett, 29 Nov 2026: "In CroakOS, a role is a service. The role has memory, scheduling, and participants. You
must be a participant in a role to use it. A role only has one active RAM at any given time, but any participant can
be the RAM host. The RAM host is calculated deterministically."

- **A service.** Each Role installed on a machine is its own systemd service there (`fdf-app@<role>.service`).
- **Participants.** Installing the Role on a machine makes the machine a participant. "For a given role, only
  machines in that role know anything about it."
- **Memory.** The Role's RAM: a tuple space served by one RAM manager, on the participant the election names. "The
  ram runs where the ram runs and it listens on whatever port it listens on." Each machine's hosts file names that
  participant as `<role>Host.frognet`.
- **Scheduling.** Held reads. A participant holds a read on a family of tuples and is fired when one is written.
  Nothing polls and nothing runs on a timer.
- **Its own protocol, cipher and key.** The Role's setting is in the Role's own memory and its Admin changes it.

## 2. How a participant reaches the RAM

The flow John Fawcett confirmed on 6 Dec 2026:

1. A program opens a socket to the Role's port with the RAM library. It knows nothing else about the network.
2. If the RAM is on the program's own machine, that socket is the RAM manager.
3. If it is on another machine and the Role's description says `"transport": "shared"`, the node takes the socket.
   The Role's handler looks up `<role>Host.frognet` in the machine's hosts file, whatever address the program dialed.
   The bytes cross on the node's one permanent connection to that machine's daemon, marked with the Role and sealed
   under the Role's key. The daemon there calls the Role's handler, which hands them to the RAM manager.
4. A Role that does not say `"transport": "shared"` is reached on its own port directly, as before. A RAM on a
   machine with no daemon (a region's droplet) is reached this way.
5. Answers and held-read fires come back on the connection they arrived on. A RAM host never dials toward a node.

Code: `core/role_stream.py` (the node's two ends), `core/unrest_handler.py` (the base handler: `route()`,
`far_target()`), `fdf/bin/fdf-app` `roles_ports()` (writes each port's definition under `/etc/frognet/roles.d` and
the firewall rule), `etc/setup_iptables`.

## 3. The files of a Role

| File | Required | What it is |
|---|---|---|
| `role.json` | yes | What the Role says of itself. Section 4. |
| `VERSION` | yes | First line: the Role's build. The Role's programs print it when they start. |
| a participant program | yes | What uses the RAM. `skeleton_client.py`. Section 6. |
| a handler | no | `skeleton_handler.py`. Only when the Role decides where its connections go or what is called on the far machine. Section 7. |
| a RAM manager | no | Only when the Role enforces its own rules on writes. Without one the platform's `fdf-ram` serves the RAM. Section 8. |
| an install step | no | `node/install.sh`. Packages, pip, checks. Run once on each machine for each build. |

## 4. role.json

The skeleton's, whole:

    {
     "role": "skeleton",                      its name in every tuple, service and host name: letters, digits, _ and -
     "name": "Skeleton Role",                 its name as people read it
     "build": "VERSION",
     "rams": {"general": {}},                 its memories. {} is the platform's RAM manager; {"host": "PROGRAM"} is its own
     "transport": "shared",                   its ports ride the node's connection to its service host (section 2)
     "handlers": ["skeleton_handler.py"],     files placed in /opt/frognet_semantic/core/handlers on every participant
     "handler": "skeleton_handler",           which of them is the Role's handler. Absent: the base class
     "install": "node/install.sh",
     "configuration": {"partition": "relocate", "login": false},
     "settings": {"greeting": "hello"},       the Role's own settings and their defaults; its Admin changes them
     "tests": {"client": ["skeleton_client.py", "--once"]},
     "pack": { ... }                          how its node package is made (section 9)
    }

Three more things a description can say, which the Communicator's and the kart's do:

- `"ports": {"general": 8800, "media": 8994}`: the ports the Role's programs are found on. A name that is a RAM is
  that RAM's port (otherwise one is picked at the first install). Any other name is another program of the Role's,
  run beside its first RAM; it shares the transport when the Role does.
- `"configuration": {"select": {"*": {"need": ["systemram"]}}}`: the Role's RAM is on the machine that is the
  SystemRam's, and moves with it. `need` and `rank` name keys of a machine's capability tuple
  (`fdf/lib/python/fdf_select.py`).
- A RAM host that is more than one program is a launcher: `"rams": {"general": {"host": "communicator-host"}}`. The
  Role's service hands it the listening socket and `--listen ADDR:PORT`; it starts the memory on that socket and the
  other program beside it, and ends both when either ends (`communicator/node/communicator-host`,
  `kart/node/kart-host`, `mqtt/node/mqtt-host`). It starts each with `setpriv --pdeathsig TERM`, so they end when
  the launcher ends however it ends: a launcher that was killed had left its second program holding its port.

A Role runs nothing on the machines that are not serving its RAM. A program on any participant reaches the Role's
programs by the Role's name (`<role>Host.frognet`), on the node's connection when the Role shares the transport. A
server that used to run on every machine (a broker, a RAM) runs once, beside the Role's RAM (John Fawcett, 7 Dec
2026, of a broker on every node: "It shouldn't need that").

`partition`: `relocate` means that when the machine serving the RAM is gone the election names another participant;
`fail` means the Role stops until that machine is back. Every field is described at the top of
`fdf/lib/python/fdf_role.py`, which is the code that reads this file.

## 5. Where the RAM is, and when it changes

**How it is placed.** Each participant's service writes its capability tuple for the Role. The election
(`core/app_hosts.py`, selection `fdf/lib/python/fdf_select.py`) is deterministic: every machine computes the same
host from the same tuples and writes `<role>Host.frognet` into its own hosts file. The Role's Admin can place the RAM
on a named participant from the Admin app ("change RAM host"); that is the `placed` field of the Role's one
configuration.

**What changes it.** The serving machine leaving (a network event), a better participant arriving, or the Admin.

**What a participant sees.** A closed socket, and nothing else. "The only way the RAM goes down is a closed socket,
as in a socket error. Just being slow is not an error." There are no time limits on a RAM connection.

**What a participant does.** The new RAM is a new, empty memory. John Fawcett: "Keep track of your own memory outside
the RAM. On failover, reassert your memory, then look for the others." And: "Write, then set holds, then read."

1. Wait for an event, not a clock: `fdf_appram.wait_served(role, ram, seen)`. It returns when `fdf-app` says in the
   SystemRam that the Role's RAM is being served somewhere (a held read on `(fdf-app, serving, <role>.<ram>.*)`), or
   when this machine's hosts file is written.
2. Find the RAM: `fdf_appram.where(role, ram)` gives `host:port` from the hosts file and the Role's configuration.
3. **Write its own.** Only what it owns, from its copy outside the RAM. Reassertion is selective: "If something is
   gone and not needed anymore, or if it cannot be reproduced, then maybe you reassert it, but it is not a blanket
   thing."
4. **Set its holds.**
5. **Read** what the others wrote.

Writing first means the others' holds fire on it. Holding from the point the read reached means a write between the
two is not missed.

## 6. The participant program

`skeleton_client.py`, the part that matters:

    seen, tried = None, None
    while True:
        seen = fdf_appram.wait_served(ROLE, "general", seen)   # at once the first time; then at the next event
        at = fdf_appram.where(ROLE, "general")
        if (at, seen) == tried:
            continue                                           # nothing changed: nothing is tried again
        tried = (at, seen)
        if not at:
            continue
        ram = fdfram.Ram(at)
        try:
            ram.write(ROLE, "member", name, mine)              # write its own
            first = ram.read(ROLE, "member")                   # read every member's cell
            seen_id = max([c["id"] for c in first] + [0])
            while True:                                        # the hold, from the point the read reached
                cells = ram.read(ROLE, "member", after=seen_id, wait_s=fdfram.HOLD_S)
                ...
        except fdfram.RamError:
            pass                                               # a closed socket: back to wait_served

A tuple is `(service, variable, instance)` with a bag of values. Choose the three so that each question the Role
asks is one read of a family and each event it waits for is one hold. `(skeleton, member, <name>)`: one cell for each
member, written only by that member; the family `(skeleton, member)` is all of them.

Rules a participant keeps:

- It writes only its own cells, once. No acknowledgement, no retry, no waiting for a reader.
- It never asks another machine for anything. It reads what the others wrote.
- It prints its build when it starts and says each thing it does, so a log needs no command to explain it.

The C++ and Java clients (`ribbit/cpp`, `opt/fdf/src/frognet-ram-java`) follow the same order.

## 7. The handler

Most Roles write none. Write one when the Role decides something itself. It is a class derived from
`core.unrest_handler.UnRESTHandler`, in a file that ends `HANDLER = <YourClass>()`, named in `role.json`.

| Method | Runs in | What it answers |
|---|---|---|
| `role_on_the_wire(definition)` | proxy and daemon | The Role whose key the connection crosses under. `""` is the system's own channel, port 80's: a Role whose definition says `"channel": "system"` has no key of its own and is mixed into that traffic. |
| `route(dialed, peer, definition)` | the proxy | `(Z, Q)`: who it came from and the machine it goes to. The base looks up the Role's service host in the hosts file. |
| `far_target(ask, definition)` | the daemon | `(address, port)` to call there, or `None`: it is not handed on and the program's socket is closed. The base: the RAM manager's port on that machine. |
| `score(cand)` | the election | How good a host one machine is, from the Role's own capability tuple. |

**More than one Role on the same RAM.** The RAM a Role connects to is part of the Role's definition on each machine
(`/etc/frognet/roles.d/<role>-<port>.json`, `core/role_stream.py`):

| Field | What it says |
|---|---|
| `port` | what this Role's programs dial |
| `service_host` | the name of the machine the RAM is on: another Role's (`hospitalHost.frognet`) puts this Role on that Role's RAM, and follows it when it moves |
| `target_port` | the port called there |
| `target_host` | an address to call there instead of that machine's own |

Two Roles that name the same service host and target port are on the same RAM. This puts the Role `county` on the
Role `hospital`'s RAM, which listens on 38100:

    python3 /opt/frognet_semantic/core/role_stream.py define county 38200 38100 "" "" "" hospitalHost.frognet

**A narrower interface to a RAM is a Role.** John Fawcett, 29 Dec 2026: "If you want a more restrictive interface for a
specific thing, create a Role that uses the same RAM and deploy that."
The narrower Role has its own `<Role>_api.php`, named in its `role.json` (`"api"`) and placed in `/var/www/html` by its
install. That API uses the same RAM and has only the operations the Role offers. Nothing else is written or run: no
program, no second memory, no copy.

The handler never sees a key and never seals anything. A handler that raises closes that one connection, with the
reason in the log of the proxy or daemon it ran in.

## 8. The Role's own RAM manager

`"rams": {"general": {"host": "worldshepherd-ram"}}` names a program in place of the platform's `fdf-ram`. John
Fawcett, 25 Nov 2026: who may write a cell "is an app problem and the ram host for the app should enforce it";
"every ram server is derived from the system, but they are not bound by it." WorldShepherd's
(`worldshepherd_ram.cpp`) is the platform's host with WorldShepherd's rules for a ticket. A machine elected to serve
the RAM that does not have the program serves nothing and says so.

### An object in the RAM manager that holds a read

An object that lives in a Role's RAM manager (a ticket, a job) learns of a change through a held read, as a
participant does. In the RAM manager a held read is an object too: `ramm::HeldRead` in
`ribbit/cpp/include/ram_memory.hpp` (`[A_HELD_READ_IS_AN_OBJECT_V1]`, 11 Dec 2026). A class derives from it, hooks one
object of it to a family with a cursor (`Memory::hold`), and reads what was written since in `fired()`
(`Memory::read` on the cursor). A waiting read is a hook and nothing else. It is not a thread.

- **Hold one read on the generic family.** John Fawcett, 11 Dec 2026: "You can hold a read on a generic family. You
  do not need to hold a specific instance. When something in the family fires, it carries the instance that caused
  the trigger with it, so you don't have to look shit up." Each cell the read is given carries its variable, its
  instance and its value. Put the object's key in the instance and find the object by it. Do not give each object
  its own family, hook or thread.
- **The writer is released.** 22 Nov 2026: "The held read should fire ON A THREAD and immediately release." A write
  calls `fire()`, which hands `fired()` to a thread of the process's pool and returns. However many writes land
  before `fired()` runs, it runs once for them, and it never runs twice at once for one object.
- **A Role may bring its own kind.** Asked whether this belongs to the platform or to a Role, 11 Dec 2026: "both of
  these things must be supported." A Role that also writes `fire()` decides what a write does to its reads: its own
  threads, its own order, or `fired()` run where the write is. The memory calls `fire()` and nothing else.

WorldShepherd's jobs are the worked example: `JobsRead` in `worldshepherd_ram.cpp` is one read on `(provider)` for
every job. `ribbit/cpp/tests/test_held_read_object.cpp` is the oracle for both kinds (9 checks, in `qualify.sh`).

## 9. Packaging

One command for each machine type, aarch64 first:

    python3 opt/fdf/src/fdf-source/fdf/bin/fdf-app pack opt/frognet_semantic/ribbit/examples/skeleton-role aarch64
    python3 opt/fdf/src/fdf-source/fdf/bin/fdf-app pack opt/frognet_semantic/ribbit/examples/skeleton-role x86_64

It writes `dist/<pack.name>-<the Role's build>-<fdf-app's build><pack.rev>-<arch>.tgz`: a new name for every build.
The `pack` section of `role.json` lists what goes in: `files` (under the Role's home on a node), `root` (programs for
`/opt/fdf/bin`, `{arch}` in a path is the machine type), and `base` (the platform files the Role needs at this
build). The Role's `role.json` is placed at `/opt/fdf/roles/<role>/role.json`.

## 10. Installing

On every machine that is to be a participant, with the package for its machine type in `/tmp`:

    cd / && tar xvzf - < /tmp/skeleton-role-node-<build>-<arch>.tgz
    /opt/fdf/bin/fdf-app install skeleton --admin USER:PASSWORD

The same command on every machine. The first writes the Role's one configuration, signed, into the ControlRam; each
other machine adopts it. On a machine that holds no secret for the Role the install then asks for the Role's secret
phrase (section 11); unattended, `--secret-phrase PHRASE`. What the command does, in order: places the Role's handler files and programs, runs the
Role's install step, adopts or writes the configuration, enables and starts the Role's service. The service
announces this machine's capability for the Role, serves the Role's RAM when the hosts file names this machine for
it, and says what it serves in the SystemRam.

John Fawcett, 30 Nov 2026: "each Role needs to install as an independent service, put its API into /var/www/html,
place its override or modules required for the handlers, etc. It can install packages and run pip or other
configuration stuff if it needs to, but when it gets done the role is ready to be customized."

## 11. The Role's secret, configuring and watching

**The secret.** John Fawcett, 6 Dec 2026: "The role's secret needs to be something a human can remember." A Role's
secret is a phrase its people choose. Typed on a machine (`fdf-app install` asks; later
`core/channel_admin.py phrase <role>`), it is stretched into the secret that machine keeps in its secrets directory,
readable by root. The phrase is not kept, and nothing made from the phrase or the secret is in any memory, tuple or
log: a machine knows the phrase was right because the Role opens. A machine can also take the secret from another's
FrogNet secret line or QR code (`channel_admin.py line <role>` there, `take` here). A device on a network whose
gateway serves the Role needs no secret.

**Where the secret is, and how a changed one arrives** (20 Dec 2026). While a Role runs, no key and no secret crosses
a link. Each end works every key out from the secret it holds, a key change is a call in the stream, and at each
change the secret moves forward one way, so the current secret does not open what was recorded before it
(`core/channel_frame.py`). The machines that hold a Role's secret are the nodes that carry its sealed traffic, and
any device whose gateway does not serve the Role. A device on a network whose gateway serves the Role holds none
(`fdf-app`, `door_channel`), so a change of the secret does not touch it.

The Role's owner changes the secret by choosing a new phrase. It reaches each machine the way the first one did. On a
node that holds the old secret the new phrase is typed (`channel_admin.py phrase <role> --replace`). A machine that
holds none, and a phone, take the FrogNet secret line, shown as a QR code on a machine that has the new secret and
scanned or typed on the other (`line <role>` there; `take` on a node, the app's scan on a phone). `take` leaves alone
a secret a node already holds at the same or a later step, so on such a node it is the phrase that replaces it. The
line is shown on that one terminal and nowhere else: it is in no log and no tuple. Nothing in the tree sends a secret
over a network, and neither an invitation nor an inherited admission carries one (`fdf-invite`, `fdf-inherit`).

Said in one line: **no key material crosses the network, while a Role runs or when its secret is changed.**

**Planned upgrades** (John Fawcett, 20 Dec 2026). A changed secret is carried from node to node inside the base
network, so that it is not typed or scanned at each node, and devices stay out of that path. The tunnels carry a
WireGuard preshared key, so that the path is symmetric from end to end. With the first of these in use the one line
becomes: a Role's keys never cross the wire while it runs, and a changed secret travels only inside the base
network, never in the Role's own channel.

**The Admin app** (`opt/fdf/src/role-admin`, Windows and Android) is one app for every Role. Its admin signs in with
the Role's admin user and password. It has four tabs:

| Tab | What is on it |
|---|---|
| General | The Role's one configuration; every participant and its answer to it. |
| Channel and RAM | Where the RAM is served and placing it on a named participant; the protocol, sealing and cipher, a new key; the Role's tuple families and what a write does when nobody holds a read. |
| Metrics | Each machine and whether it is up; the numbers every RAM host reports; an export of the run. |
| the Role's name | What the Role declares: its own settings (`role.json` "settings"), the numbers its own RAM host reports beyond the platform's, and any panels its own layer adds (`admin/role.js`). A Role with none of these has no fourth tab. |

A Role adds nothing to the app to get its tab. To name its numbers or add a panel it ships `admin/role.js`
(`RA.statLabel(key, label)`, `RA.panel(title, why, draw)`); WorldShepherd's is the example. On a node the same channel changes are `core/channel_admin.py set <role> --seal | --unseal | --new-key |
--algorithm NAME | --protocol NAME`.

## 11a. A site's own protocol

For a site that already exists, on the node in front of it (`core/site_protocol.py`,
`[A_SITE_ACCEPTS_ONLY_ITS_OWN_MESSAGES_V1]`). `eth1` stands for that node's LAN device.

    cd /opt/frognet_semantic
    python3 core/role_stream.py divert-lan eth1        # every TCP port of the LAN crosses in the channel
    python3 core/site_protocol.py learn                # let everything through and learn it
    python3 core/site_protocol.py show                 # what has been learned
    python3 core/site_protocol.py make --instances 3   # what was seen three times or more is the protocol
    python3 core/site_protocol.py enforce eth1         # only that from here on
    python3 core/site_protocol.py off eth1             # as it was before

`limit` sets a value's limits, `add` puts in one rare operation from a file, `select` names the bytes of a binary record
that say what kind it is (Modbus/TCP's function code is known), and `remove` takes a message out. Each takes effect at the
next message, with nothing restarted. Refusals are in the daemon's log with the reason; the sender is told only that it
was refused. A protocol that is enforced and whose file is lost accepts nothing until the administrator puts it back.

What is asked is what other sites send to this one, on TCP. Answers to requests this site made are not asked. Enforcing also
stops what is not carried by the node from being forwarded into the LAN: ping, UDP, and TCP sent around it. HTTPS and other
traffic a program has encrypted itself has no shape to learn and is refused, unless `open IP PORT` lets anything through to
that port.

## 12. What is not built yet

- The Role's capability tuples are in the SystemRam, where every machine reads them. The design has them per Role.
- The admin's password is still checked on the Admin's device against a value in the Role's configuration tuple
  (`admin.check`). It no longer has anything to do with the Role's secret.
- "Shares the transport" is set in `role.json`, not from the Admin app.
- The OpenEOC apps have not been rebuilt since the Admin app's and the secret's changes of 6 Dec.

## 13. What proves this document

| Test | What it runs |
|---|---|
| `opt/fdf/src/fdf-source/rinab/tools/test_fdf_app.py`, check 24 | The skeleton Role: installed on three machines by the one command, its handler placed, its RAM served where the election names; two participants write, hold, read; the serving machine is stopped, the election names another, and each writes its own again there, holds and reads. |
| the same, checks 15 to 22 | A Role's install rules, the Admin app's four tabs against WorldShepherd, placing the RAM, the channel, the Role's secret from its phrase (20c), tuple families. |
| `simulation/role_port_tier.py` | Between three simulated machines: a Role's port on the wire, the service-host lookup, a held read fired across machines, sealing, a machine outside the Role, a 20,000-ticket WorldShepherd race, a handler that routes and one that refuses, the port 80 channel, a range of ports, the RAM manager killed. |
| `simulation/two_roles_one_wire_tier.py` | WorldShepherd and the Communicator on one connection, each under its own cipher. |
| `test_fdf_app.py`, check 25 | The Communicator as a Role: installed on three machines, served on the SystemRam's, a call through it. |
| `test_fdf_app.py`, check 26 | The kart as a Role: installed, its memory and service on the elected machine, found by a player's script, moved. |
| `test_fdf_app.py`, check 27 | MQTT as a Role: installed, one broker beside the memory on the elected machine, a message and a retained message with Mosquitto's own clients, moved. |
| `test_fdf_app.py`, check 28 | FrogTorch as a Role: installed, one RAM on the SystemRam's machine on the handed socket, one rank's held read answered by another's write. |

The design and the rulings behind it: `ROLES-ON-THE-WIRE-DESIGN-20261206.md` (its last section governs). What was
tried and removed: `ribbit/examples/worldshepherd/ARCHITECTURAL-HISTORY.md`.
