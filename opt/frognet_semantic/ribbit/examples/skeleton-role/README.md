# The skeleton Role

A complete Role that does nothing useful, to copy. `opt/frognet_semantic/docs/BUILDING-A-ROLE.md` walks through it.

| File | What it is |
|---|---|
| `role.json` | What the Role says of itself: its name, its RAM, that it shares the node's transport, its handler, its install step, its settings, and how its node package is made. |
| `skeleton_client.py` | A participant: finds the Role's RAM, writes its own, sets its hold, reads, and does it again when the RAM moves. |
| `skeleton_handler.py` | The Role's handler, placed on every machine that has the Role. It changes nothing; it shows where to. |
| `node/install.sh` | The Role's own install step. |
| `VERSION` | The Role's build, first line. |

Make its node packages: `python3 opt/fdf/src/fdf-source/fdf/bin/fdf-app pack opt/frognet_semantic/ribbit/examples/skeleton-role aarch64` (then `x86_64`).
On a node: `cd / && tar xvzf - < /tmp/skeleton-role-node-<build>-<arch>.tgz`, then `/opt/fdf/bin/fdf-app install skeleton --admin USER:PASSWORD`, the same command on every machine: the first writes the Role's configuration, the others adopt it.
Tested by `opt/fdf/src/fdf-source/rinab/tools/test_fdf_app.py`, check 24.
