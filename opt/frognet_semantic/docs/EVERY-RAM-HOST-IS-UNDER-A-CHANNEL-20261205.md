# Every RAM host is under a channel (5 Dec 2026)

This document says how the connections to every RAM host in FrogNet are sealed as of 5 December 2026: which key each
uses, where its secret comes from, how each kind of program is given that secret, and which commands an
administrator uses. It is written for a reader with no knowledge of the conversations that led to it.

## The rule

John Fawcett, 4 Dec 2026: "ALL client-server communications are from a client to a RAM host of one sort or another.
As such, there is a dedicated socket and all the rules apply. The only thing about overtaking some other port is that
THEN we mix that into the port 80 traffic." And: "If there is a RAM host we are using and we fail over to another RAM
host, that only impacts that RAM, not the general system RAM, unless the former is shared on the wire of the latter."

There are two kinds of RAM host, and each kind has its own channel.

| RAM host | Where it listens | Its channel | Its secret on a machine |
|---|---|---|---|
| A Role's RAM (an app's AppRam: OpenEOC's `general`, WorldShepherd's) | its own port, started by `fdf-app` | the Role's channel | `/etc/frognet/channel_secrets/<role>` |
| The SystemRam and the ControlRam | `api.php` on port 80; between machines, on the proxies' and daemons' framed connection | the system's channel ("traffic of no Role") | `/etc/frognet/channel_secrets/default` |

A secret or a key is never sent over a connection, never written to a tuple and never logged. Where a program says
which secret it holds it shows an 8-character hash.

## A Role's RAM

### The frame

A RAM host or a client program started with `RIBBIT_CHANNEL_ROLE=<role>` has every connection under that Role's frame
from its first byte (`ribbit/cpp/src/role_channel.cpp`, `sealed_stream.cpp`, `channel_frame.cpp`; merged into
`frogram.o`, so every program built on the platform's client library carries it). A program that reaches RAMs of
several Roles names each: `RIBBIT_CHANNEL_ROLES="host:port=role,host:port=role"`. The connection has no unsealed
state. The Role's setting (which encryption, which step of the secret) is the tuple `(channel, setting, <role>)` in
that RAM, held by a held read; the host also takes it from the file `fdf-app` keeps for it
(`/opt/fdf/var/app-<app>-<ram>.channel-setting`, watched with inotify).

The frame has three implementations of one wire format and each is tested against the C++ host:

| Language | File | Used by |
|---|---|---|
| C++ | `ribbit/cpp/src/role_channel.cpp` | `fdf-ram`, `ram`, every client tool, WorldShepherd's host |
| Python | `fdf/lib/python/roleframe.py` (through `fnw1.Session(role=)` and `fdfram.Ram(role=)`) | `fdf-app`, OpenEOC's Python programs, WorldShepherd's claim store |
| Java | `frognet-ram-java/.../RoleFrame.java` (inside `RamSession`) | the Admin apps and OpenEOC's device apps |

### The secret

A machine makes the Role's secret when it is given the Role's admin key (the admin's password typed at
`fdf-app install <app> --admin USER:PASSWORD`, run through PBKDF2): the first 32 bytes of
HMAC-SHA384(admin key, "fdf-channel-secret\n" + role) (`fdf-app`, `channel_secret_here`). Nothing is sent: the
machines hold the same secret because the same password was typed on each. `fdf-app` starts an app's RAM host under
the Role's channel when the host binary carries it and the machine holds the secret. A machine with no admin key
holds no secret, and its app's RAM names no Role.

### How each program is given the secret

| Program | How |
|---|---|
| A program run by root on a node (`fdf-app`, `openeoc-sim`, `openeoc-post309`, WorldShepherd) | reads the file; `fdfram.role_of_ram(app)` names the Role when the machine holds it |
| The web door (`/dc/ram.php`, user `www-data`) | never reads it. It asks root's helper, `fdf-app door-helper` (unit `fdf-door-ram.service`, socket `/run/fdf/door-ram.sock`, `root:www-data 0660`), which runs the `ram` tool under the Role's channel and returns the answer |
| An Admin app (the Role's admin, or OpenEOC's) | makes it from the admin key, which it made from the password just typed (`RoleFrame.secretFromAdminKey`) |
| A device's app (OpenEOC on a phone or PC) | is given it at the door, sealed to a key the device made (next section) |

### A device is given the Role's secret at the door

John Fawcett, 5 Dec 2026: "there is a secret, and ... the secret is deployed by QR code, or entered manually", and
"Look at the OpenEOC credential propogation to understand how that should work."

OpenEOC's device apps open their own sessions to OpenEOC's RAMs, so each needs the Role's secret. It is given where
the device is given its role:

1. At connect the app makes a P-256 key pair for this one connect and POSTs `{user, password, key}` to the door,
   `/dc/ram.php?op=channel&app=<app>` (`AppCore.channel`).
2. The door passes the request to root's helper (`fdf-app`, `door_channel`). The helper makes the same check the
   door's login makes, from the app's configuration in the ControlRam: a configured user by its password, a lead the
   Command Center added by its own password, a joined team's lead by the teams password; or no user at all, unless
   the app's configuration requires login.
3. The helper seals `{role, secret, step}` to the device's key (`fdf/lib/python/enrollseal.py`: the enrolment's seal,
   the same bytes as `Enroll.Seal` in Java: ECDH with a key made for this answer, HKDF-SHA256, AES-256-GCM). The door
   passes the seal on. It cannot open it, and no answer of the door holds a byte of the secret (tested).
4. The app opens the seal with its private key and names the Role (`RoleFrame.role(role, secret, step)`). The secret
   is kept in memory only: never written on the device, never shown.
5. The app names which RAMs are the Role's, `RoleFrame.rams(...)`, from the door's `op=rams` answer each time it is
   told where they are. A session to any other RAM names no Role (next section).

A door whose machine holds no secret for the Role answers `{"ok": true, "channel": null}` and the device's sessions
name no Role, the same test `fdf-app` uses when it starts the RAM host.

An app whose configuration does not require login gives the secret to any device that reaches its door. That is the
administrator's setting: such an app already gives those devices its RAM. Set `login` in the app's configuration to
require a user and password of every device.

### RAM hosts that are not under a Role's channel

- A team's RAM on its lead's phone (`libteamram.so`, started by the Android app's `TeamHostService`). It is not started
  by `fdf-app`, the phone holds no secret file, and a member's app reads the lead's card from it over plain HTTP before
  it knows the door. OpenEOC's app therefore names no Role for a session to it.
- RAM hosts started by other programs than `fdf-app`: the area and region RAM managers, mapping, spaces (`fdf-org`),
  the kart example. `fdf-ram` carries the Role channel; nothing names a Role for these yet.

## The SystemRam and the ControlRam

Their traffic between machines is the system's own channel: the setting `(channel, setting, semantic)` in the
ControlRam, the secret `/etc/frognet/channel_secrets/default`. The setting is proved with the network's secret
(`core/channel_setting.py`: `write` adds the check, `_take` requires it when the setting seals or replaces a sealed
one). A Role may share this wire or have its own; John Fawcett, 4 Dec 2026: "A Role is not required to share the
System RAM wire, but it can if it wants to be obscured. It's all about how the system is set up."

Sealing it means every node holds the network's secret. John Fawcett, 5 Dec 2026: "the secret is deployed by QR code,
or entered manually". The secret reaches another machine as one line, `fdfsec1 NAME STEP SECRET` (the line
Communicator's `SecretQr.java` reads), shown as a QR code or typed. The file is never copied between machines.

Commands (`python3 /opt/frognet_semantic/core/channel_admin.py ...`, as root):

| Command | What it does |
|---|---|
| `secret default` | makes the network's secret on this node, if it has none |
| `line default` | shows the secret's 8-character hash, its QR code (when `qrencode` is installed) and the `fdfsec1` line |
| `take` | reads an `fdfsec1` line typed or pasted (not echoed) and keeps it as this node's secret |
| `set system --seal` | seals the system's traffic (`system`, `semantic`, `network` and `default` name the same channel) |
| `set system --new-key` | moves the secret one step forward on every node and seals under the new key |
| `set system --algorithm chacha20-poly1305` | changes the encryption; never in the same write as a key |
| `set system --unseal` | stops sealing |
| `show system` | what this node holds: sealed or not, the algorithm, the secret's hash |

Order on a new network: `secret default` on one node, `line default` there, `take` on every other node, then
`set system --seal` on any node.

## Tests

| Test | What it proves |
|---|---|
| `rinab/tools/test_fdf_app.py` | `fdf-app` starts each app's RAM under its Role, keeps its setting, answers under each Role |
| `frognet-ram-java/test/test_role_frame.py` | the Java frame against the C++ host: admin-key secret, a new key, another cipher, a wrong key, no Role, the Role's RAMs named |
| `fdf/www/openeoc/test_openeoc_pages.py` | OpenEOC's pages through the door's helper on sealed RAMs; `0c` the secret sealed to a device's key, refused for a wrong password, never in a door answer; `0d` OpenEOC's app core connects through the door and writes in the sealed RAM |
| `simulation/roles_exercise_tier.py --step system` | the system's channel: secret, line, take, seal, new key, algorithm, unseal, with traffic to both RAMs crossing after each |
| `simulation/run_all.py` | all of the above with the rest of the simulator |
