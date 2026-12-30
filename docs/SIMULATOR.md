# The simulator, and how to use it

30 December 2026. The simulator does not model CroakOS. It runs it: the shipping discovery, planner, proxy, daemon, tunnel
daemon, memory host and Role code, with the machines, wires and links around them made by Linux. A change that passes here
has run the code that ships.

## Set up, once

One Linux machine. Ubuntu 24.04 is what it is run on.

    git clone https://github.com/FawcettJohnW/FrogNet-Living-Network
    cd FrogNet-Living-Network
    bash opt/frognet_semantic/simulation/setup.sh --netns

`setup.sh` looks first, says what is missing, asks once, and does it. It puts nothing in `/usr/local` or `/opt`; the
simulator's Python and its database user are under `~/.frogsim`. `--netns` adds what the tests with real network
namespaces need. `--yes` does not ask.

## See it work

    bash opt/frognet_semantic/simulation/quickstart.sh

This builds the binaries the first time, then takes about a minute. Machines at three sites become one network; then a
link is lost, an Internet exit is lost and comes back, machines move, leave and return. After each of those, every path
between every pair is checked, and the script says in plain words what happened.

## Run one part

From `opt/frognet_semantic`, with the simulator's Python:

    cd opt/frognet_semantic
    export PYTHONPATH=$PWD FROGNET_PROXY_ROOT=$PWD FROGNET_BIN_ROOT=$PWD/../../usr/local/bin
    PY=~/.frogsim/venv/bin/python3; BIN=../fdf/src/fdf-source/rinab/build/static

| To see | Run |
|---|---|
| 200 machines form one network, all 40,000 paths checked | `$PY simulation/s_scale_tier.py --bin $BIN --S 200` |
| twenty networks recorded on real hardware, with failures | `$PY simulation/s_topo_tier.py --bin $BIN` |
| one of them, on slow links, with every path written to a file | `$PY simulation/s_topo_tier.py --bin $BIN --only topo_asym_three_sites --links mixed --out /tmp/st` |
| real nodes talking through every proxy and daemon | `sudo $PY simulation/wire_between_machines_tier.py --topology trial3 --transport chorus` |
| existing sites joined with nothing on their machines changed, and a site that refuses everything not its own | `sudo $PY simulation/brownfield_insertion_tier.py` |
| a Role's port, its seal, its memory's failure, and 20,000 tickets claimed by competing machines | `sudo $PY simulation/role_port_tier.py` |
| one Role through TCP, Chorus and OpenQASM, with ciphers and keys changed while it runs | `sudo $PY simulation/roles_exercise_tier.py --step test --run all` |
| two Roles on one connection, each under its own cipher | `sudo $PY simulation/two_roles_one_wire_tier.py` |
| an administrator's changes when the network splits and rejoins | `sudo $PY simulation/admin_state_tier.py` |
| phones and laptops in a café and on cellular | `sudo KT_MEMBER=<fdf-member-kt> bash ../fdf/src/fdf-source/rinab/tools/netns-public-wifi-test.sh` |
| everything | `$PY simulation/run_all.py` |

`--keep` on the tiers with namespaces leaves the machines up at the end, so you can go into one
(`ip netns exec NAME bash`) and look. `--links` puts a latency, a rate and a loss on the wires. `run_all.py` runs all its
steps and prints a summary; on two cores it takes about an hour and a half. Run `setup.sh --gate` first: it also builds the Communicator's servers, which one
tier runs. With 8 GB of memory, put `MALLOC_ARENA_MAX=2` before
the command: without it the largest topology runs out.

## Read the result

Each check prints one line, `PASS` or `FAIL`, saying what was asked and what was seen. A run ends with `RESULT PASS` or
`RESULT FAIL`. Many checks are of things that must not happen, and most tiers have a control: something set up to fail,
which must. A tier whose control passes is a failed tier.

The topology tiers also write `verify-<topology>-<step>.tsv`: every source, every destination, the path taken, the path
expected, and the verdict.

## Bring your own

- **Your network's shape.** The networks are JSON files in `simulation/baselines/`: machines, what each is connected
  to, and by what. Copy one, change it, and name it with `--only` or `--topology`.
- **What happened on your machines.** Each node records its own calls (`core/flight.py`). `simulation/flight_feed.py`
  reads those files, rebuilds the network from them, replays the fault, and says `REPRODUCED`. A recording that
  contradicts itself is refused, and the machine is named.

      $PY simulation/flight_feed.py extract NAME <the recordings, from every machine>
      $PY simulation/flight_feed.py replay NAME --show
      $PY simulation/flight_feed.py replay NAME --add kill_node:C        what if that machine had died as well

- **Your Role.** How to build one is in `opt/frognet_semantic/docs/BUILDING-A-ROLE.md`; `role_port_tier.py` is the example
  to copy.

## What it does not stand in for

Radios, a phone's own battery and network management, and a person's hands. Those are run on hardware, and the records
are in [DOCUMENTS.md](DOCUMENTS.md). What each tier covered and when it last passed is in
[SIM_STATUS.md](../opt/frognet_semantic/simulation/SIM_STATUS.md). All the tests, by directory, are in [TESTS.md](TESTS.md).
