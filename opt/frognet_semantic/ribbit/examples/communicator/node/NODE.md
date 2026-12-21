# The Communicator on a node, as a Role

From `communicator 1.0 2026-12-07a` the Communicator installs like any Role
(`opt/frognet_semantic/docs/BUILDING-A-ROLE.md`). Its package is made by
`fdf-app pack opt/frognet_semantic/ribbit/examples/communicator aarch64` (then `x86_64`), after `node/make-node.sh`.

On every node, with the package for its machine type in `/tmp`:

    cd / && tar xvzf - < /tmp/communicator-node-<build>-<arch>.tgz
    /opt/fdf/bin/fdf-app install communicator --admin USER:PASSWORD

What it is on the network:

- **Where it runs.** John Fawcett, 27 Nov 2026: "The communicator RAM host should be set to the same machine that the
  databasehost is." The Role's selection needs the machine that is the SystemRam's (`"need": ["systemram"]`), so its
  memory and its media server are there and move when the SystemRam moves. The apps go on finding them at
  `databasehost.frognet:8800` and `:8994`; the hosts file also names the machine `communicatorHost.frognet`.
- **What runs.** The Role's service (`fdf-app@communicator`) starts `communicator-host` on that machine: `comms-ram`
  on port 8800 and `comms-media` on port 8994. The install stops and disables `fdf-comms.service`, which ran them
  before.
- **How it crosses between nodes.** The Role shares the transport: a connection from a node, or from a phone or PC
  on a node's network, to either port on another node is taken by the node and crosses on its one connection to that
  node under the Role's protocol, cipher and key. The Role's Admin sets those from the Role Admin app.
- **The apps' own sealing** (the Security tab; the Role name `mediahost` and its secret on the device) is unchanged
  and works inside this.
- **A region's droplet** still runs the servers from `fdf-comms.sh`; it has no node services.

Tested: `opt/fdf/src/fdf-source/rinab/tools/test_fdf_app.py` check 25 (installed by the one command on three
machines, served on the SystemRam's, a call from a feed to a viewer through it) and
`opt/frognet_semantic/simulation/two_roles_one_wire_tier.py` (between simulated machines, beside WorldShepherd).
