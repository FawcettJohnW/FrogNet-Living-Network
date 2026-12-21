# FrogTorch on a node, as a Role

From `frogtorch 1.0 2026-12-07a` FrogTorch's RAM installs like any Role
(`opt/frognet_semantic/docs/BUILDING-A-ROLE.md`). Its package is made by
`fdf-app pack opt/frognet_semantic/ribbit/examples/pytorch aarch64` (then `x86_64`; the two differ only in name, the
Role is Python).

On every node, with the package in `/tmp`:

    cd / && tar xvzf - < /tmp/frogtorch-node-<build>-<arch>.tgz
    /opt/fdf/bin/fdf-app install frogtorch --admin USER:PASSWORD

What it is on the network:

- **The Role is the memory.** PyTorch's ranks are the user's own training programs; they are not part of the Role
  and nothing is started for them. The Role is FrogTorch's RAM (`agent_workload/tuplespace/frogtorch_ram.py`), the
  one memory every rank writes its tensors and control cells into and reads the others' from.
- **Where it runs.** On the SystemRam's machine (`"need": ["systemram"]`), port 8804, and on no other; it moves when
  the SystemRam moves. This is where the ranks already looked for it: since 19 Nov 2026 every rank uses the RAM on
  the machine `databasehost.frognet` resolves to (`frogtorch_ram_client.Ram.control`). Before this build
  `frogtorch-ram.service` ran a RAM on every machine so that whichever machine held the SystemRam had one; the
  install step stops and disables that service.
- **How a rank finds it.** Unchanged. The RAM writes its own capability tuple (`frogtorch / can / <ip>:<port>`) in
  the SystemRam and the ranks read that family. Nothing on a rank changes, and the harness in
  `usr/local/frognet-ai` runs as before.
- **Its transport.** Its own, as before: a rank's connection to the RAM is a transport driver's (tcp or chorus, as
  `/etc/frognet/semantic_transport` says). The Role does not share the node's transport, so the tensor bytes go
  the way they went in every measured campaign.
- **The package** carries `agent_workload/tuplespace`, `agent_workload/aiconnect` and the launcher
  (`/opt/fdf/bin/frogtorch-host`). PyTorch itself, which only the ranks need, is installed by
  `usr/local/frognet-ai/install.sh` as before.

Tested: `opt/fdf/src/fdf-source/rinab/tools/test_fdf_app.py` check 28 (installed by the one command on three
machines; one RAM, on the SystemRam's machine, on the socket its Role's service handed it; one rank's held read
answered by another rank's write; no port on the wire).
