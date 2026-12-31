# fdf-2026-12-30-r75

r75 is r74 with one change to a Role's sealed channel. A machine is brought to it with its whole package.

**Every node of a network goes to r75 together.** A node on r74 or earlier ends the framed connection of one on r75, and says
why in its log. Until both are on r75 the traffic of Roles does not cross between them.

## What changed since r74

- **A key is one connection's, in one direction** (`[A_KEY_IS_ONE_CONNECTIONS_V1]`; frame v22, library v18, the phone's frame
  v3). Each end begins a connection with 32 random bytes, once. The key a frame is sealed under is computed from the Role's
  secret, the Role's name, the two values and which end is sending. Until r75 it was computed from the secret and the name
  alone, and somebody who could record a sealed connection, and open a connection to a node, could play the recording into it
  and have it taken. The whole schedule is `docs/KEY-SCHEDULE.md`. The test is `core/test_a_recording_opens_nothing.py`: 12 of
  its checks fail on r74, and all 21 pass here.
- **The phone's Communicator speaks the library's frame again.** Its own frame was that of v15, and could not speak to a
  library of v16 or later. It matters only where a machine is given the Communicator's own secret (`mediahost`); a phone on a
  node's network needs none.
- Nothing about a Role's secret, phrase, setting, cipher or protocol changes. No secret is taken again.

## Upgrade

The region host first, then the nodes. On a region host:

    cd / && tar xvzf - < /tmp/fdf-droplet-x86_64-fdf-2026-12-30-r75.tgz
    systemctl daemon-reload && systemctl restart 'fdf-ram-*.service' 'fdf-hub@*.service' 'fdf-client-*.service' 'fdf-identity@*.service' 'fdf-org@*.service'

On each node, joined or not. A Pi:

    sudo bash /tmp/fdf-install-aarch64-fdf-2026-12-30-r75.run

An x86 machine:

    sudo bash /tmp/fdf-install-x86_64-fdf-2026-12-30-r75.run

It saves every file it replaces, installs, restarts the node's services and the installed Roles, and prints the command
that puts everything back.
