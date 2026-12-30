# A Role, installed, configured and controlled: the base, worked out from WorldShepherd

> 6 Dec 2026: how a Role is built, packaged, installed and what it does when its RAM moves is now in one place,
> `opt/frognet_semantic/docs/BUILDING-A-ROLE.md`, with a complete Role to copy
> (`opt/frognet_semantic/ribbit/examples/skeleton-role`). This document is the design of 30 Nov and its rulings; it
> does not have the handler, the shared transport or the service-host lookup.
>
> 20 Dec 2026: the rows below that say the Role's secret is made at the first install and carried by admission were
> superseded on 5 and 6 Dec. A Role's secret is a phrase; it reaches a machine by the phrase typed there or by the
> FrogNet secret line (QR code); an invitation and an inherited admission carry no secret; a device whose gateway
> serves the Role holds none. See section 11 of `opt/frognet_semantic/docs/BUILDING-A-ROLE.md`.

John W. Fawcett · 30 November 2026 · design, revision i; the first part is built

John, 30 November 2026: "We need to treat this as an opportunity to work out [what] the generic, base class, role
installation and configuration processes are, including an Android and a Windows configuration and control app, that
includes whatever stats you got."

This is a design. It says what every Role needs in order to be installed, configured, controlled and watched; what of
that the system already does for every Role; what each Role still does for itself; and what the base is once that is
moved down into it. WorldShepherd is the worked example because it is the first Role that was brought in from outside,
by somebody else's contract, and so it shows what a Role's author actually had to write.

## What is built, 30 November 2026

John, 30 November 2026: "Create this for Brandon's app." Built on `worldshepherd-ribbit-20261124`, for WorldShepherd:

| Part of this design | Built | Where |
|---|---|---|
| A Role says what it is | yes | `fdf/lib/python/fdf_role.py`; WorldShepherd's `role.json` |
| Install: one command on every node; the first asks only for the admin; the Role's API, handler modules and programs placed; its own install step | yes | `fdf-app` r57 `install` |
| `fdf-app status`, `fdf-app pack` | yes | `fdf-app` r57. WorldShepherd's `package.sh` is gone and its node command keeps only its own commands |
| The Role's own settings in the signed configuration | yes | the configuration's `role` |
| Every RAM host says how it is doing | yes | platform 0.75, `RamHost::stats()`; WorldShepherd 0.13 adds its ticket counts |
| Change RAM host | yes | the configuration's `placed`; the machine named says `placed_here` in its own capability tuple; the election's code is untouched |
| The Admin app's core, page and the Role's own layer | yes | `opt/fdf/src/role-admin` (`RoleAdminCore`, `ui/`); WorldShepherd's `admin/role.js`, `admin/splash.svg` |
| The Admin app for Windows | packed; not run on Windows here | `role-admin/package_windows.sh ROLE_DIR OUT` |
| The Admin app for Android | an Android Studio project whose sources type-check against Android 14; no APK is built here (this machine has no Android SDK) | `role-admin/android/studio_project.sh ROLE_DIR OUT` |
| The Role's own splash | yes, in the Admin app | `role.json` `installer.splash` |
| The graphical installer (the Admin app running the install on a node) | no | |
| New key now, sealing, ciphers, a new key by itself (the Security screen) | no: the channel is on `communicator-keys-20261124`, not on this branch | |
| The Port screen | no | |
| A Role's tests on real nodes through the SystemRam (`fdf-app test`) | no | |
| Admission by QR code or inherited; a node installing itself | no | |
| OpenEOC's admin app derived from the base | no: it is as it was, untouched | |

The proof is `rinab/tools/test_fdf_app.py`, 21 steps: the 14 it had, and 7 new (a Role's install and its failures;
status; Change RAM host; the Admin app's core at the real door with WorldShepherd and its real RAM host; the stats
held; the Admin app's page in a browser). 21 of 21 from the tree and from the node tarball unpacked at `/`.
Two faults it found in the Admin app were fixed: a redraw replaced what the admin had chosen before it was sent, and a
stats follower that failed once never opened its session again (3 of 14 runs before, 0 of 9 after). WorldShepherd's
own tests pass on 0.13: his 31 on both stores, the race 400 of 400 on both, the AppHost move test 6 of 6, and the
nine boundary cases on the LAN and the 100 ms link.
`ribbit/examples/worldshepherd/results/role-base-0.13-20261130/` holds the logs and three pictures of the Admin app.

## Words

- **Role.** John, 29 November 2026: "a role is a service. The role has memory, scheduling, and participants. You must
  be a participant in a role to use it. A role only has one active RAM at any given time, but any participant can be
  the RAM host. The RAM host is calculated deterministically."
- **RAM host.** The program that serves a Role's memory on the one machine the calculation names. Every RAM host is
  derived from one base class (`ribbit::RamHost`); a Role's own rules are its derivation.
- **`fdf-app`.** The program on every node that installs a Role, keeps its configuration, announces what the node can
  serve and starts the Role's RAM host when this node is the one named. In its commands a Role is called an app.
- **The door.** What a Windows or Android device talks to on the node it attached to (`ram.php`). It finds the
  Role's RAM by name and reads and writes there for the device.
- **Admin.** The person who installs a Role and changes its configuration, and the app they do it with.

## Installing a Role: install, customize, run

John, 30 November 2026: "each Role needs to install as an independent service, put its API into /var/www/html, place
its override or modules required for the handlers, etc. It can install packages and run pip or other configuration
stuff if it needs to, but when it gets done the role is ready to be customized", and then it runs.

So a Role has three states, and installing is only the first.

1. **Installed.** On a node, installing a Role does four things and nothing else:
   - it makes the Role its own service, `fdf-app@ROLE.service`, separate from every other Role's;
   - it puts the Role's API into `/var/www/html`, beside `api.php`. That is what the Role's participants call on the
     node they are attached to;
   - it places the Role's overrides and the modules its handlers need: its RAM host program where it derives one, and
     its handler and protocol modules where the wire calls them;
   - it runs the Role's own install step, which may install packages, run pip, or do whatever else the Role needs.
   A Role meant for nodes with no Internet carries what it needs in its tarball, as WorldShepherd does; that is the
   Role's choice, not a rule of the base.
   When this is done the Role is on the node and serves nothing. It is ready to be customized.
2. **Customized.** The Admin sets the Role's configuration, in the Admin app or with `fdf-app config`: its RAMs, its
   admin, its access, its protocol, cipher and key, its port, handler and delivery target. That is written once, signed,
   and every installed node adopts it.
3. **Running.** Each installed node announces what it can serve; the calculation names one; that one serves the Role's
   memory. Nothing more is asked of anyone.

The code does this order today (`fdf-app` r56, read 30 November 2026). The first `fdf-app install ROLE` on a network
writes the Role's one configuration tuple, and that needs only the Role's RAM names and its admin. Every other node's
`fdf-app install ROLE` adopts that tuple. Each node's service holds a read on it (`watch_config`), and when the Admin
changes it every installed node adopts the newer one (`adopt`) with no command run on any node. So a Role is put on
every node first and customized after. What the base adds is that the RAM names come from `role.json`, so the first
install asks only for the admin, and that install also places the API and the handler modules and runs the Role's own
install step.

## The master configuration of a Role

John, 30 November 2026: "Make sure those are the only questions that matter. What else in this process could be
generalized and customized or automated? For example, specifying the behavior of sealing and unsealing, plus options
for ciphers and automatic key regeneration. Think of this as the master config for the service. Even the name and
port, etc."

### The questions

The first install of a Role asks eight things today (`_questions` and `install` in `fdf-app` r56): its Teams, its other
roles, each role's category, whether each role is taken with no login, its users, whether login is required, what to
do when the primary is unreachable, and the admin's name and password. The first seven are OpenEOC's shape, asked of
every Role. WorldShepherd answers none of them; its wrapper passes arguments so that they are not asked.

Under the base the first install asks two: **the admin's name and the admin's password.** Every other setting has a
default, from the base or from the Role's `role.json`, and is changed afterward in the Admin app. A Role that cannot
start without an answer of its own names that question in `role.json`, and it is asked then.

### The settings

Every setting below has a default, so that a Role nobody has customized runs. "Today" is what the code does now.

| Setting | Today | In the master configuration |
|---|---|---|
| **Name** | the install's argument; `fdf-app rename OLD NEW --admin` changes it | the same, and a name to show people |
| **RAMs, and each one's program** | `config`'s arguments and `--host` | from `role.json`; the Admin adds and removes Teams |
| **API** | fixed in each RAM host (`api_path`) | named in `role.json`, placed in `/var/www/html` |
| **Port of each RAM** | picked at random in 20000 to 65535 at the first install and kept (`pick_port`); not settable | picked the same way unless the Admin names one |
| **Which machines may serve it** | `--serve` on a machine | a setting for each machine, changed in the Machines screen |
| **How the serving machine is chosen** | `--need` and `--select`: what a machine must have and what ranks it (the default needs MySQL running and ranks by CPU, disk and memory) | the same, in the Admin app |
| **When the serving machine is unreachable** | `--partition relocate` or `fail` | the same |
| **Its service** | restarts always, after 2 seconds, fixed in the unit | the same; not a setting |
| **Login, roles, categories, users, the join password** | the configuration, changed by the Admin | the same; a Role with none shows none |
| **Admission** | the admin's password given on each node | by FrogNet QR code, or inherited from a machine on the same LAN, by the Role's setting; a node that has the Role's files and is admitted installs itself |
| **Protocol** | `tcp`, `chorus` or `openqasm`, changed by the Admin while it runs | the same; the list is whatever drivers are registered |
| **Sealed or not** | not sealed until the Admin seals it | **the Role's choice at install:** sealed from the first frame, or not sealed until the Admin says |
| **Unsealing** | the Admin may unseal at any time | **allowed or never.** A Role set to never has no unseal act |
| **Traffic that is not sealed, to a sealed Role** | (not read for this revision) | **refused or carried**, by the Role's setting |
| **Cipher** | `aes-256-gcm` or `chacha20-poly1305`; more by `register_protection`; changed by the Admin | **the ciphers this Role allows**, and the one it starts with |
| **A new key** | only when the Admin asks for one | **by itself, on the events the Role names** (below), and when the Admin asks |
| **The Role's secret** | a file made on a machine by the Admin's tool; carried to other machines by hand | made at the first install; carried by the QR code or the inherited admission |
| **Port taken, handler, delivery target** | fixed in code for the web path | the three settings of the 30 November ruling |
| **The graphical installer** | none: a Role is installed from a node's console, and the Windows app is a zip with a launcher | **on or off**, the Role's setting (below) |
| **The splash screen** | OpenEOC's app has one, shown by the base, with OpenEOC's logo fixed in the page (`ui/index.html`, `ui/base.js`) | **the Role's own:** its picture, its name, a line of text, its colours; shown by the installer and by the Role's apps |
| **Stats** | none common | which of the Role's own are shown; never more than one write a second |
| **Tests** | each Role's own | the Role's named tests |

### A new key by itself

A switch of key is already one write: the Admin's random number changes, and every end computes its new key from it
(`[THE_KEY_IS_COMPUTED_V1]`). A new key by itself is that same write, made when an event the Role named happens:

- **after a count of frames or of bytes sealed under one key.** Each connection already counts its frames under a key
  (`channel_frame.py`, the count in its nonce);
- **when a participant is removed from the Role,** so that what it held opens nothing sent after;
- **when the Role's memory is served from another machine.**

All three are events. **Age** ("a new key every day") is the fourth that people will ask for, and it is the only one
that needs a timer, in a system whose rule is events and not timers. It is left out of this design unless it is
wanted.

The write is made by the machine serving the Role's memory, which holds the Role's secret. Today the setting's only
writer is the Admin's tool. This adds one writer, and only for this one field.

### The graphical installer and its splash screen

John, 30 November 2026: "it should probably offer a customizable splash screen if the GUI installer is enabled."

There is no graphical installer in the tree today. With the setting on, the Role's Admin app is the installer: opened
the first time on Windows or Android, it shows the Role's splash screen, asks the two questions, runs the install on
the node the device is attached to, and shows each step as it is done. With the setting off, the install is the
console command and nothing else changes.

The splash screen is the base's, and what it shows is the Role's. The base already puts a splash up and takes it down
when the app is connected; the picture is fixed in the page. The Role names its own in `role.json`:

    "installer": { "gui": true,
                   "splash": { "picture": "admin/splash.svg", "name": "WorldShepherd",
                               "line": "Execution authorization on FrogNet", "background": "#ffffff" } }

The Admin changes it afterward like any other setting. A Role that names none gets the base's, with the Role's name.

### The Admin's two acts

John, 30 November 2026: "The admin should have a 'new key now' and 'change ram host' too."

- **New key now.** The Admin's own write of a new number, at any time, whatever the Role's events are. It is the
  act the channel admin has today (`set ROLE --new-key`), as a button on the Security screen.
- **Change RAM host.** The Admin names the machine that serves the Role's memory, or gives it back to the calculation.
  A Team's lead already does this for a Team's memory: the lead's signed place, "here" on a named machine, is adopted
  by every node (`[GROUP_PLACE_V1]`, in `adopt`). The base gives the same act to the Admin for every RAM of the Role.
  The machine named must be one that may serve it. Each participant then writes its own again in the new memory, as
  after any move.

### Where it is kept

To the Admin it is one configuration, on one set of screens. It is kept in two places, and that is a ruling, not a
choice made here. John, 28 November 2026: "That data should not exist in control ram if it is not needed. Ciphers, key,
and protocol are local to the role."

- Its name, RAMs, ports, machines, access and admin are in the one signed configuration tuple in the ControlRam, as now.
- Its protocol, whether it is sealed, its ciphers, its key's number, and the rules above for sealing, unsealing and new
  keys are in the Role's own RAM, as the channel setting is now.

`role.json` holds the defaults for both. No key and no secret is in either, in `role.json`, or in a log.

### What becomes automatic

| Step | Today | Under the base |
|---|---|---|
| Picking a port | automatic | automatic |
| Choosing the serving machine | automatic | automatic |
| Adopting a changed configuration | automatic, by held read | automatic |
| Separating a node's shared service | `worldshepherd setup`, by hand | asked once, then done by the install |
| Making the tarballs | each Role's script | `fdf-app pack` |
| Installing with no console | not possible | the graphical installer, if the Role turns it on |
| Placing the API and handler modules | by hand | the install |
| Making the Role's secret | the Admin's tool, by hand | the first install |
| Carrying the secret to a machine | by hand | admission |
| Installing on the next node | a command and the admin's password on each node | the node installs itself when admitted |
| Sealing | the Admin's act | from install, if the Role says so |
| A new key | the Admin's act | on the Role's events, and the Admin's New key now |
| Moving the RAM host | the calculation; a Team's lead for a Team | the calculation; the Admin's Change RAM host |

## The sweep: everything fixed in the code today

The idea of the master configuration is that a Role's author writes only what is the Role's own, and everything else
is the base's with a setting and a default. So the code was read for every value that is fixed in it today: `fdf-app`
r56 and its libraries, the RAM host base class (platform 0.74), the node's door (`ram.php`), OpenEOC's apps, and on
`communicator-keys-20261124` the channel code. Each is in one of three lists.

### 1. Fixed today, a setting under the base

| What | Where it is fixed | Under the base |
|---|---|---|
| The first RAM is named `general`, and no role may be | `fdf-app` `_questions`, `config` | the Role names its RAMs; `general` is the default |
| The category a Team falls in is `Teams` | `fdf-app` `DEFAULT_CATEGORY` | the Role's; a Role with no categories has none |
| The keys the signed configuration may hold are a fixed list of nine | `fdf-app` `TEXT_KEYS`; again in the admin app, `AdminCore.java` `KEPT` | one more key, the Role's own settings, signed with the rest and read only by the Role |
| The port range, 20000 to 65535 | `fdf-app` `PORT_LO`, `PORT_HI`; again in `AdminCore.java` | one place; the Admin may name a port |
| The API's path | `fdfram.py` `API`; again in `AdminCore.java`; each RAM host's `api_path` | `role.json`, one place |
| A RAM host's own default address, `0.0.0.0:8800` | `RamHost::default_listen` | none: it is given its socket, as `fdf-app serve` does now |
| A RAM host's name and version | each one's `vendor_id`, `vendor_version` | `role.json`, said in its log line |
| Diagnostics: four environment names | `FROGRAM_TRACE`, `FROGRAM_DIAG`, `RINA_DIAG`, `MQTT_DIAG` in `ram_host.cpp` | one setting, off, on, or every write, changed by the Admin while it runs |
| The protocols the Admin may pick | `channel_admin.py` `PROTOCOLS`, a list of three beside the registry of drivers | the registry |
| The cipher a Role starts with | `channel_frame.py` `DEFAULT_PROTECTION` | the Role's |
| Whether a Role has a secret of its own | the network's, named `default`, until the Admin makes one | the Role's choice at install |
| The largest message, 64 MB | `channel_frame.py` `MAX_FRAME` | the Role's |
| The app's title, `OpenEOC -- ` and the role | `base.js`, `index.html`, `package_windows.sh` | the Role's name, by the same convention |
| The picture, the icon, the colours | `ui-admin/index.html`, `brand/` | the Role's (the splash screen's, above) |
| How long the splash stays, 1.2 seconds | `admin.js` | until the app is connected, as the client app does |
| The app's own settings folder, `.openeoc` | the desktop launcher | named for the Role |
| The name of a saved picture, `OpenEOC-...` | `admin.js` | named for the Role |
| The app the admin app opens on, `openeoc` | `admin.js`, the connect form's default | the Role it was packed for |

### 2. Set when the Role is packed, and fixed after

These are made by `fdf-app pack` from `role.json`. The Admin cannot change them in a running Role, because the
device's own system holds them.

- the Android app's identity (`net.frognet.openeoc.admin` today), its label, its icon and its version;
- the Windows launcher's name (`OpenEOC-CommandCenterAdmin.cmd` today), its icon and its read-me;
- the Java package the app's core is in.

### 3. Fixed, and it stays fixed

| What | Value | Why |
|---|---|---|
| Where `fdf-app` keeps things on a node | `/opt/fdf/apps`, `var`, `bin` | one place on every node |
| The service's unit: restart always, after 2 seconds | `UNIT_TEXT` | a Role's service is never left down |
| The name the tuples are under | `fdf-app` | every node must agree |
| The administrator's password: its work factor | 200,000 rounds, kept in the tuple beside the public key | raised in the base for every Role at once |
| How long a held read is held | 30 s (`fdfram`), 300 s (the channel) | the base's |
| The door's path and its wait for a name | `/dc/ram.php`, 40 s | the base's |
| Where a machine keeps its secrets | `/etc/frognet/channel_secrets` | never in a tuple, never in a setting |
| The frame's own numbers | 256 streams, a count said every 64 messages, 2^32 frames to a nonce | the wire's |
| A protocol and an encryption are not changed in one write | `channel_admin.py` | each is proved before the next |
| The thread pool's wait and idle time | 1 ms and 60 s, with an environment name for each | tuning, not a Role's business |

### 4. What the sweep found that changes this design

**OpenEOC's app base is OpenEOC's.** `ui/base.js` (1,059 lines) and `AppCore.java` (1,022) hold the map, the chat, the
mission, the radio log, the Teams' colours and the list of OpenEOC's layers. That is the base of OpenEOC's client
apps. It is not a base for any Role.

**The admin app is nearly general already.** `ui-admin/admin.js` (331 lines), `AdminCore.java` (345) and `AdminMain.java`
(98) take the app's name on the connect form, log in by the verifier at the door, read and write the one signed
configuration, show every machine's answer, and take a layer's own panel by `RTA.panel(title, fn)`. What is OpenEOC's
in it is the name, the picture, the colours, and the Teams, roles and users panels.

So the Admin app for any Role is grown from the admin app, not from the client base: its three files become the
base's, OpenEOC's Teams, roles and users become OpenEOC's panels in it, and the screens listed under "One Admin app for any Role" are the
base's panels. An earlier revision of this document said the client base; that was wrong.

**Three values are written twice,** once in `fdf-app` and once in `AdminCore.java`: the port range, the API's path and
the list of configuration keys. Under the base each is in one place.

## What a Role needs, and who does it today

Checked against the tree on `worldshepherd-ribbit-20261124` (fdf-app r56, platform 0.74) on 30 November 2026, except
where a line says it is from a README or from the other branch.

| A Role needs | Done for every Role today | What WorldShepherd wrote for itself |
|---|---|---|
| To be put on a node | nothing | `node/package.sh`: its own tarball, one for each machine type, with its RAM host, its client library and the Python its client needs |
| Its first setup, once | `fdf-app config ROLE RAM --host RAM=PROGRAM --admin USER:PASSWORD`: one configuration tuple, signed by the administrator, in the ControlRam | `worldshepherd config`: one line that calls it |
| To be on every other node that may serve it | `fdf-app install ROLE`: reads that tuple and adopts it | `worldshepherd install`: one line that calls it |
| Its own service | `fdf-app@ROLE.service`, one a Role (r56) | `worldshepherd setup`: moves a node from the one shared service |
| A RAM host on exactly one machine | the election writes `<role>Host.frognet`; `fdf-app serve` starts the Role's program there, on a socket that outlives it | its program, `worldshepherd-ram`, a derivation of `RamHost` |
| Participants that find it | `fdf-app where ROLE RAM`; the name in `/etc/hosts` | nothing |
| Its own rules for who writes what | `RamHost::refuse_write`, `refuse_cell`, `operation` to override | its overrides |
| To come back after its memory moves | each participant writes its own again (the operating rule) | its client library's reattachment |
| To be told its configuration changed | each instance holds a read on the Role's configuration (`[ROLE_ADMIN_V1]`, in OpenEOC, from its README) | nothing: it has no configuration to change |
| Its protocol, cipher and key | a setting in the Role's own RAM, changed by the Admin while it runs (on `communicator-keys-20261124`; not on this branch) | nothing yet |
| The port its program talks to, its handler and its delivery target | ruled 30 November 2026; the first Role's three values are fixed in code | nothing: its clients call its library |
| To say how it is doing | nothing common | `worldshepherd status`: a shell command that prints builds, the service, and the last lines of a log. Its RAM host prints one count line a second |
| An Admin app on Windows and Android | OpenEOC's, for OpenEOC's Roles (`openeoc-app`: a base and layers; `OpenEOC -- <Role>Admin`) | none: it is set up from a node's console |
| To be tested across real nodes | the rule (instructions in a tuple, participants advertise, results by held read) | its own controller for the race; its failure cases only in the simulator |

Read down the right-hand column: everything in it except the Role's own program and its own rules is the same work
every Role's author would do again. That column is what moves into the base.

## The base

### 1. A Role says what it is, once

One file in the Role's own directory, `role.json`, and nothing else for `fdf-app` to be told:

    { "role": "worldshepherd",
      "rams": { "general": { "host": "worldshepherd-ram", "api": "/FawcettInnovations.RINA.ram_interface.php" } },
      "builds": { "aarch64": "node/aarch64", "x86_64": "node/x86_64" },
      "api": ["www/worldshepherd_api.php"],
      "handlers": [],
      "install": "node/install.sh",
      "port": null, "handler": null, "delivers_to": null,
      "tests": { "contract": "harness/run_his_tests.py", "race": "harness/race.py" },
      "admin_layer": "admin/worldshepherd.js" }

`api` is what is put into `/var/www/html`. `handlers` are the handler and protocol modules to place. `install` is
the Role's own install step (packages, pip, anything else), run once on each node. `port`, `handler` and
`delivers_to` are the three settings of the 30 November ruling. The web path's are 80, the HTTP
handler and the web server on 8080. A Role whose clients call its library, as WorldShepherd's do, names none.

### 2. `fdf-app` does the rest, the same for every Role

| Command | What it does | Replaces |
|---|---|---|
| `fdf-app pack ROLE` | one tarball for each machine type, aarch64 first, named by the Role's build | each Role's `package.sh` |
| `fdf-app config ROLE --admin USER:PASSWORD` | customizes an installed Role from the console (the Admin app does the same): reads the RAMs and their programs from `role.json` | the `--host` arguments and the wrapper |
| `fdf-app install ROLE` | the four things above: its own service, its API into `/var/www/html`, its overrides and handler modules, its own install step. A node that still has one shared service is asked, then separated. The Role is then ready to be customized | `worldshepherd setup`, and the placing each Role does by hand |
| `fdf-app status ROLE` | this node's builds, its service, where the RAM is served, and the Role's stats cell | `worldshepherd status` |
| `fdf-app test ROLE NAME` | starts the Role's named test through the shared RAM (section 5) | each Role's own controller |

A Role's own command is left with only what is the Role's own. For WorldShepherd that is `claimant` and `python`.

### 3. Every RAM host says how it is doing: `RamHost::stats()`

`RamHost` has no stats today; a Role that wants any prints them. The base class gains them, and a derivation adds its
own by overriding one method.

- **The base's:** its build and the platform's, when it started, sessions up, calls, cells held, reads parked and
  reads fired, writes refused.
- **The Role's own** (`virtual std::string stats() const`): WorldShepherd adds tickets issued, tickets brought from an
  earlier memory, consumed, and claims not granted because the outcome is unknown. Those are the counters its count
  line prints now.
- **Where they are:** one cell in the Role's own RAM, `(<role>, stats, <the host's guid>)`, written by the RAM host
  when a number in it changed and at most once a second. It is the host's own truth in its own space. Whoever shows
  it holds a read on it. Nothing asks the host and nothing polls.
- **With the channel** (after the two branches are one): the Role's protocol, cipher, the 8-character fingerprint of
  its key and never the key, its step, and each end's count of frames opened and frames rejected.

### 4. One Admin app for any Role, on Windows and on Android

It is built from what is there: OpenEOC's admin app (`ui-admin`, `AdminCore.java`, `AdminMain.java`), which runs on
Windows and Android as its own FrogNet member with nothing else to install, and which already takes a layer's panel.
Its three files become the base's. The screens below are the base's panels, and a Role adds its own beside them. The app is named by the convention: `WorldShepherd -- Admin`, and its window says so.

| Screen | Shows | Changes | From |
|---|---|---|---|
| Role | its name, its build, its configuration and who changed it last | the configuration, signed by the administrator | the one configuration tuple |
| Machines | every machine that has the Role, its build, whether it has adopted the current configuration, and a mark on the one serving the RAM | adds a machine by FrogNet QR code; a machine on a LAN with one already admitted inherits | the `can` and `applied` tuples; `/etc/hosts` |
| RAM host | where the memory is served now and since when | **Change RAM host**: the Admin names the machine, or leaves it to the calculation; restart it | `fdf-app`; the Role's service |
| Security | protocol, cipher, the key's fingerprint, sealed or not, and each end's report | **New key now**; seal, unseal, change cipher, change protocol; the rules for a new key by itself | the Role's setting in its own RAM |
| Port | the port taken, the handler, the delivery target | the three, once that setting is read from the Role | `role.json`; the Role's setting |
| Stats | the base's and the Role's own, live | nothing | the stats cell, by held read |
| Tests | the Role's named tests and their last results | starts one | section 5 |
| the Role's own | whatever its layer adds. WorldShepherd: tickets as they stand | whatever its layer adds | the Role's own cells |

The Admin logs in with the Role's admin user. Login is a read of the verifier in the configuration, at the door of the
node the device is attached to, as it is in OpenEOC. Windows is built first and Android second, the order John set
for OpenEOC.

### 5. A Role's tests run across real nodes, through the shared RAM

John's rule for a distributed test: "everything goes through the shared RAM": each participant advertises itself and
the controller picks it up on its held read; the instructions are a tuple the controller owns; results come back the
same way. The base gives every Role that:

- The instructions and the results are in the SystemRam, not in the Role's own memory, because a test that replaces
  the Role's memory would lose them.
- A participant on a node holds a read on its Role's test family and does what the tuple says.
- **The failures a test injects are the base's own controls:** restart the Role's RAM host, have it served elsewhere,
  take a participant's node off the Role. They are the same actions the RAM host screen has.

Brandon Davis's nine cases are then a test of WorldShepherd run on the real network: the cases are WorldShepherd's,
and everything that carries them is the base's.

## What WorldShepherd is, under the base

| | Today | Under the base |
|---|---|---|
| Packaging | `package.sh`, 44 lines of its own | `role.json` |
| Node command | `node/worldshepherd`, 10 commands | 2 commands of its own (`claimant`, `python`) |
| Setup on a node | `setup`, `config`, `install` in its own words | `fdf-app config`, `fdf-app install` |
| Status | a shell command on each node | the Stats and Machines screens, and `fdf-app status` |
| Admin app | none | `WorldShepherd -- Admin`, Windows and Android |
| Failure cases on real nodes | not run; simulator only | `fdf-app test worldshepherd boundary` |

## Order of building

Each step is proven in the simulator before the next, and WorldShepherd is carried through each.

1. `role.json`, and `fdf-app pack`, `status` and `install` as above: the service, the API in `/var/www/html`, the
   overrides and handler modules, the Role's install step, and a Role that is installed first and customized after.
   WorldShepherd's wrapper and `package.sh` go.
2. `RamHost::stats()` and the stats cell. WorldShepherd's count line becomes its override.
3. The base Admin layer on Windows: Role, Machines, RAM host, Stats. `WorldShepherd -- Admin`.
4. The same on Android.
5. `fdf-app test` and a Role's test participant; WorldShepherd's nine cases on the real nodes.
6. The Security screen. This needs the channel, which is on `communicator-keys-20261124` and not on this branch: the
   two branches become one first.
7. The Port screen, with the three settings read from the Role.

## Choices made here

- The command stays `fdf-app`. It already is the base's installer, and no new name is introduced for it.
- The Admin app is grown from OpenEOC's admin app, not from its client base and not from the Communicator's app:
  it is the one that already reads and writes a Role's configuration, on Windows and Android, and takes panels.
- Stats are a cell the RAM host writes in its own RAM. They are not a call the app makes to the host.
- The Communicator's own Security tab stays where it is until step 6; after it, the Communicator's is the base's
  screen.

## What this was not checked against

The channel's code (`channel_setting.py`, `channel_admin.py`, `channel_protection.py`, `channel_frame.py`) was read on
`communicator-keys-20261124` on 30 November 2026 for the master configuration; it is not on this branch. What a sealed
Role does with traffic that is not sealed was not read. WorldShepherd has no API file in `/var/www/html` today: its participants call its RAM host through its client
library, and devices would reach it through the door. The `api` line in the example is what it would install, not
something in the tree. OpenEOC's apps were read for the sweep by their fixed values and their structure (`base.js`, `admin.js`,
`AdminCore.java`, the packaging and the Android admin module), not line by line. The Communicator's Security tab and the
channel's counts are from the other branch and from the record of that work, not read again for this document.
