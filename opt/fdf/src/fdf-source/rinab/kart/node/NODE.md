# FrogNet Kart on a node, as a Role

From `kart 1.0 2026-12-07a` the kart installs like any Role (`opt/frognet_semantic/docs/BUILDING-A-ROLE.md`). Its
package: `node/make-node.sh`, then `fdf-app pack opt/fdf/src/fdf-source/rinab/kart aarch64` (then `x86_64`).

On every node that is to have the kart, with the package for its machine type in `/tmp`:

    cd / && tar xvzf - < /tmp/kart-node-<build>-<arch>.tgz
    /opt/fdf/bin/fdf-app install kart --admin USER:PASSWORD

- **What runs.** The Role's service (`fdf-app@kart`) starts `kart-host` on the machine the election names: the kart
  memory (the platform's `fdf-ram`) on port 8799 and the kart service (the lobby) beside it. The hosts file names
  that machine `kartHost.frognet`. The install stops and disables `fdf-kart-ram.service`, which ran them before.
- **Its own port.** John Fawcett, 6 Dec 2026: "Stays on its own port." The kart does not share the node's transport:
  players and race hosts reach the kart memory on port 8799 directly, on whatever machine it runs.
- **Playing.** On a machine that has the Role: `/opt/fdf/kart/kart-play`. It finds the kart memory from the hosts
  file. Elsewhere: `python3 kartdemo.py --kart ADDRESS:8799`, as before.
- **Race hosts** (`kart_host.py`, `fdf-kart-host.service`) and a region's droplet are as they were.

Tested: `opt/fdf/src/fdf-source/rinab/tools/test_fdf_app.py` check 26.
