# WorldShepherd on FrogNet nodes

One tarball a machine type: `worldshepherd-node-<build>-aarch64.tgz` for the Pi nodes, `-x86_64.tgz` for the others.
A node needs no compiler and no git. Everything below is run on the node, as root.

## What the tarball puts on a node

| path | |
|---|---|
| `/opt/fdf/bin/fdf-app` | fdf-app r57: a Role says what it is (`role.json`), and installing, status and packing are the base's. **This replaces the node's fdf-app** |
| `/opt/fdf/lib/python/fdf_role.py` | what fdf-app r57 reads a Role's own file with |
| `/opt/fdf/roles/worldshepherd/role.json` | what WorldShepherd says of itself: its RAM, its RAM host, its install step, its splash |
| `/opt/fdf/bin/worldshepherd-ram` | its RAM host, static, for this machine type |
| `/opt/frognet_semantic/ribbit/examples/worldshepherd/` | the store, the harness, the session library for this machine type, the documents, `Sara_pro/` (Brandon Ray Davis's `worldshepherd_sara` package and tests) and `pydeps/` (what his code imports) |

Nothing is installed with apt or pip, and a node needs no Internet. `node/BUILD` says what the tarball is.

## Install: one command, the same on every node

On every node, with the tarball for its machine type in `/tmp`:

    cd / && tar xvzf - < /tmp/worldshepherd-node-<build>-<arch>.tgz
    /opt/fdf/bin/fdf-app install worldshepherd --admin USER:PASSWORD

- **WorldShepherd's secret** is a phrase its people choose. On a node that holds no secret for WorldShepherd the
  install asks for it at the terminal (Enter: not now); type the same phrase on every node. Later:
  `/opt/frognet_semantic/venv/bin/python3 /opt/frognet_semantic/core/channel_admin.py phrase worldshepherd`. The phrase
  is not kept; only the secret made from it is, on that node. A node that already holds a secret for WorldShepherd
  (made before 6 Dec from the admin's password, or moved forward by key changes) keeps it and is not asked.
- **The first node of a network** writes WorldShepherd's one configuration. The admin's name and password are all it
  is given; with no `--admin` it asks for them. Its RAM, its RAM host and its port are the Role's own and the base's.
- **Every other node** adopts that configuration with the same name and password.
- **A node that already has WorldShepherd** (an earlier build): the same command, and `--admin` is not needed. Its
  service is restarted on this build. The RAM that node was serving is replaced with an empty one, and each SARA
  writes its own into it again. Stop a running claimant first (Ctrl-C) and start it again after.

Each time, the install runs WorldShepherd's own step once for this build (`node/install.sh`: it proves this node's
python3 loads what the tarball carries and that the RAM host runs) and says what it found. A node whose apps still
share the one service from before r56 is asked, then separated.

    /opt/fdf/bin/fdf-app status worldshepherd

prints this node's builds, its service, where the RAM is served, and what the RAM host says of itself: its sessions,
operations and writes, and WorldShepherd's ticket counts.

## The Admin app

`WorldShepherd -- Admin` for Windows (a zip: unzip, double-click `WorldShepherd-Admin.cmd`) and for Android (an
Android Studio project). It connects to any node that has WorldShepherd and the door (`/dc/ram.php`), with the admin's
name and password, which are checked on the device. It shows the configuration, every machine and its answer, where
the RAM is served, and the RAM host's stats as they change; **Change RAM host** names the machine that serves the
RAM, or gives it back to the calculation.

Since `role-admin-2026-12-06-r9` it has four tabs.

- **General**: the configuration, and every machine and its answer.
- **Channel and RAM**: where the RAM is served and Change RAM host; the protocol, sealing, cipher and a new key; and the tuple families WorldShepherd sets -- `worldshepherd.available`, the ticket manager saying it has tickets (what waiting claimants hold their read on), and `worldshepherd.job`, a job asked for whose value is not there -- and
  for each what a write does when nobody holds a read on it at that moment: *No action* (a write like any other;
  the default for a family), *Hold for first available* (written and counted as waiting; what tickets are set to),
  *Drop if none available* (not created, and its creator is told so), *Error if none available* (creating it fails).
  Apply sends the choice to every machine; "In force at the RAM host" shows when the RAM host has it. The memory is kept.
- **Metrics**: each machine's own values (memory, disk, load, as of when it wrote them); the RAM host's numbers with
  their per-second rates; what each SARA says it is doing (a race's controller says its phase there); Export.

`W` below is `/opt/frognet_semantic/ribbit/examples/worldshepherd/node/worldshepherd`.

## Run

SARA's own 31 tests and the 8-process race, on one node alone (no network; about 15 s, longer on a Pi):

    W his-tests

The race across nodes. On every node that takes part (leave it running; `--name Seattle7` puts the node in each line):

    W claimant --name NODE

Then on one node:

    W race --tickets 400

It runs with the claimants that are there. `--claimants N` is for a controller started before its claimants.

It prints one JSON line: `verdict`, tickets won once, twice and never, claims a second, the claim's median and worst
p99. `--store sql` runs Brandon's own `PostgresClaimStore` on the same memory. `W end` stops the claimants.

A SARA of your own on a node: `W python your_program.py`, in which `RibbitClaimStore()` with no address finds the RAM
and follows it when it moves.

## A job run (0.37)

On each node that is to ask jobs for their values, and leave it running:

    /opt/frognet_semantic/ribbit/examples/worldshepherd/node/worldshepherd job-holder

On each node that is to stand for a provider (one is enough), and leave it running:

    /opt/frognet_semantic/ribbit/examples/worldshepherd/node/worldshepherd job-adapter

On one node, the run. It prints who is there, each holder's result as it comes, and one JSON line with the verdict:

    /opt/frognet_semantic/ribbit/examples/worldshepherd/node/worldshepherd jobs --jobs 10000

Every holder asks every job of the run, so `--jobs 10000` with five holders is 50,000 asks for 10,000 values. The
verdict is PASS when every holder has every value, all holders read the same values, the memory holds one value a job,
and no provider ran a tag twice. `worldshepherd jobs-end` tells the holders and adapters to stop.
`worldshepherd job-test` runs the job's own checks on this node alone.

## What a program says when the RAM is not available (0.40)

A call made when the RAM is not available fails at once; nothing waits inside a call. A claimant, controller, job
holder or adapter then prints one line that names the call that failed, holds one read for the RAM to be served
again, and makes the call. For example:

    [race] Seattle5-...: its call claim_many failed: the RAM is not available: the memory at ... went under this call (...). It holds a read on its own presence tuple where the RAM is served, and makes the call when it is there

If what answers at the RAM's address is not WorldShepherd's RAM manager the program ends with `NoRamManager`.
A RAM host that does not answer in time is slow, not gone: the call is made again after a pause (`[WS-SLOW]`).

## What a claimant says when it is waiting (0.37)

A claimant in a run that makes no progress for 60 s prints every one of its threads' stacks on its terminal by
itself (a line `Timeout (0:01:00)!` and the stacks under it), and again each 60 s until it moves. Each wait that
passes 30 s with nothing prints a `[WS-WAITING]` line that says which wait it is and what it waits for. Both are in
its record file as `phase` and `waiting`. These were added after Seattle5's claimant, on 11 Dec 2026, held 784,683
tickets of the race before, reached a new memory 71 s after the RAM host was changed, took part in the next race and
never said what it won, with nothing on its terminal saying where it was.

## Which claimants a run is run with (0.27)

A claimant is a candidate when its machine is up. Each node's fdf-app (r66 or later, from the platform installer)
writes its capability tuple to the SystemRam again every minute; a machine three minutes behind the newest one is
not up. The
controller prints one line for each claimant it leaves out, and why:

    [race] controller: NOT A CANDIDATE: <claimant>: its machine <name> last wrote its capability tuple ... the machine is not up
    [race] controller: NO LONGER WAITED FOR: <claimant>: its machine ... the machine is not up
    [race] controller: NOT HEARD FROM: <claimant>: its machine is no longer up ...

The first is a machine that was not up when the run began. The other two are a machine that stopped being up during
it. A claimant is waited for as long as its machine is up. Every claimant must be on the controller's build: one that
is not stops the run, named. A node whose fdf-app is older than r66 does not write its tuple again and reads as not up. The Admin
app's Nodes tab shows the same, with an Up column.

## What is not in this tarball

The acceptance study's failure injections (the memory replaced, a link split, two memories) run in the simulator
(`ACCEPTANCE.md`). On nodes they are not automated yet: the race above keeps its own instructions in the app's RAM,
so it does not survive that RAM being moved or killed. A node study needs its instructions in the SystemRam.

## Build 0.12 (2026-11-30b): a ticket brought into a new memory is not granted again

Every node takes the same build: the RAM host answers a claim `unknown` for a ticket its issuer brought from an
earlier memory, and only this build's store knows that answer. `W his-tests` and `W race` are as before: no memory
moves in them. What changes on a node is what a SARA of your own sees after the RAM moves or its host is restarted
(`W setup` on the serving node does that): a ticket issued before and not won is refused as "ticket outcome unknown
after recovery" until it expires, and the issuer issues another (`DESIGN.md`).

## On hardware

Build 0.12 has not run on nodes; its failure injections, Brandon's eight cases among them, ran in the simulator
(`ACCEPTANCE.md`, "The study on 0.12"). Build 2026-11-26j ran on John's seven nodes on 2026-11-26 (`RESULTS.md`, "On real nodes"): `W his-tests` on two Pis,
and five 4,000-ticket races across all seven, four of them in a row on the same claimants. What has not run on
nodes is the acceptance study's failure injections.

## Why a session ended

A RAM host writes one line for every session that ends, in `/opt/fdf/var/app-worldshepherd-general.log` on the node
that serves the RAM (`fdf-app status worldshepherd` says which):

    session down <address> <session>: <what ended it>; after N requests and M cell writes ... [DIAG-SOCK] ...

## Running a run again from its logs (0.27)

Every participant keeps a record of what it was told and did, one JSON line each, in its own file:
`/var/log/frognet/records/<program>.<pid>.log` on the node it ran on. Its terminal shows only what a person reads.
`FROGNET_RECORDS=-` before a command puts the record on the terminal too.

    worldshepherd what-happened                 every record on this node, in order
    worldshepherd what-happened LOG [LOG ...]   the records named, from any nodes, in order
    worldshepherd what-happened --scenario LOG [LOG ...]    the run as JSON

In a source tree, `SARA=/path/to/Sara_distclaim python3 harness/replay_scenario.py s.json` runs that scenario on one
machine.

## Sessions to the RAM are sealed (0.28)

Every session to WorldShepherd's RAM (the RAM host's, each claimant's, the controller's, the Admin app's) is under
the Role's channel: sealed from its first byte. Nothing is set up by hand. `fdf-app` makes the Role's secret on a
machine when the machine is given the admin (`fdf-app install worldshepherd --admin USER:PASSWORD`); it is in
`/etc/frognet/channel_secrets/worldshepherd`, mode 600, and is never sent.

The journal of `fdf-app@worldshepherd` says which it is when it starts the RAM host:

    worldshepherd's AppRam general: its connections are under the Role's channel; ...

A machine that was installed with no admin holds no secret. Its programs open plain sessions, and a RAM host under
the channel does not take them. Install the Role on it with the admin.

All machines must be on 0.28: a 0.27 claimant opens a plain session, which a 0.28 RAM host does not take.

In the Admin app's Channel panel, the cipher and New key apply to these sessions. Sealed applies to the Role's
traffic that is carried on the network's shared wire; a session to the RAM is sealed either way.
