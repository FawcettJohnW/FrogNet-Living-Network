# A Role, installed, configured and controlled: the base, worked out from WorldShepherd

John W. Fawcett · 30 November 2026 · design, revision d

John, 30 November 2026: "We need to treat this as an opportunity to work out [what] the generic, base class, role
installation and configuration processes are, including an Android and a Windows configuration and control app, that
includes whatever stats you got."

This is a design. It says what every Role needs in order to be installed, configured, controlled and watched; what of
that the system already does for every Role; what each Role still does for itself; and what the base is once that is
moved down into it. WorldShepherd is the worked example because it is the first Role that was brought in from outside,
by somebody else's contract, and so it shows what a Role's author actually had to write.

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

## What a Role needs, and who does it today

Checked against the tree on `worldshepherd-ribbit-20261124` (fdf-app r56, platform 0.74) on 30 November 2026, except
where a line says it is from a README or from the other branch.

| A Role needs | Done for every Role today | What WorldShepherd wrote for itself |
|---|---|---|
| To be put on a node | nothing | `node/package.sh`: its own tarball, one for each machine type, with its RAM host, its client library and the Python its client needs |
| Its first setup, once | `fdf-app config ROLE RAM --host RAM=PROGRAM --admin USER:PASSWORD`: one configuration tuple, signed with the admin key, in the ControlRam | `worldshepherd config`: one line that calls it |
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

It is built from what is there. OpenEOC's app is already a base and layers, each app carrying only its layers, each
app its own FrogNet member with nothing else to install, on Windows and Android (`[RT_LAYERS_V1]`,
`[APP_IS_SELF_CONTAINED_V1]`). The Role Admins there have one screen, RAM host, and "Reserved for future
customization". The base Admin layer is that screen grown to what every Role has, and a Role adds its own layer
beside it. The app is named by the convention: `WorldShepherd -- Admin`, and its window says so.

| Screen | Shows | Changes | From |
|---|---|---|---|
| Role | its name, its build, its configuration and who changed it last | the configuration, signed with the admin key | the one configuration tuple |
| Machines | every machine that has the Role, its build, whether it has adopted the current configuration, and a mark on the one serving the RAM | adds a machine by FrogNet QR code; a machine on a LAN with one already admitted inherits | the `can` and `applied` tuples; `/etc/hosts` |
| RAM host | where the memory is served now and since when | restart it; have the calculation run again without this machine | `fdf-app`; the Role's service |
| Security | protocol, cipher, the key's fingerprint, sealed or not, and each end's report | seal, unseal, change cipher, change protocol, new key | the Role's setting in its own RAM |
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
- The Admin app is grown from OpenEOC's base and layers, not from the Communicator's app, because that base is
  already one code base for Windows and Android with each app carrying only its layers.
- Stats are a cell the RAM host writes in its own RAM. They are not a call the app makes to the host.
- The Communicator's own Security tab stays where it is until step 6; after it, the Communicator's is the base's
  screen.

## What this was not checked against

WorldShepherd has no API file in `/var/www/html` today: its participants call its RAM host through its client
library, and devices would reach it through the door. The `api` line in the example is what it would install, not
something in the tree. OpenEOC's app code was read only through its README today, not its source. The Communicator's Security tab and the
channel's counts are from the other branch and from the record of that work, not read again for this document.
