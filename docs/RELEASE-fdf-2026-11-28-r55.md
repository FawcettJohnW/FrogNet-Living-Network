# fdf-2026-11-28-r55: a node connected to a member inherits its admission

r55 contains r54 and one change to how a node comes into a region. The installers in `opt/fdf/dist`
(`fdf-install-aarch64.run`, `fdf-install-x86_64.run`, `fdf-droplet.tgz`, `fdf-droplet-aarch64.tgz`) were built from
this tree with `rinab/tools/make_deliverables.sh`.

## What changed

- **Inherited admission** (`[INHERITED_ADMISSION_V1]`, `/opt/fdf/bin/fdf-inherit`, `fdf-inherit.service`). Only one
  node on a LAN needs an invitation. A node connected to a member (on its LAN, or with the member on its own LAN) is
  admitted to the member's region on the member's word, with its own WireGuard key, edge address and tunnel. It then
  vouches for the next node. `docs/OPERATING.md` section 3 says how to use it; `AI_READ_FIRST.md` 10a.2 has the rules.
- **The setting is the region's RAM's**: `fdf-inherit setting allow|deny` on any member; the region host enforces it
  (`fdf-identity --serve`, r5). With none written, inheriting is allowed.
- **Every install has `/opt/fdf`.** `frognet_install.sh` (r30) runs the node installer on every install. With
  `--invite` it joins; without it the programs are laid and nothing is joined. The node installer with no argument
  does the same on a node already installed, joined or not.
- **`fdf-join` runs to its end.** A second copy of the `fdf-app` unit's text had been left in the script after the
  first; the shell ran it as commands and the script stopped before starting `fdf-facts` and `fdf-client`. Found on
  the first join of this work; the stray text is removed.
- **Tests.** `discovery/test_inherited_admission_oracle.py` (new; the gate is 87 oracles). On real installs:
  `docs/inherited-admission-2026-11-28/INHERITED-ADMISSION-2026-11-28.md`.

## Upgrade

On every node, joined or not, run the `.run` for its machine type with no argument:

    sudo bash /tmp/fdf-install-aarch64-fdf-2026-11-28-r55.run

On the region host, unpack the droplet package and restart the region's units:

    cd / && tar xvzf - < /tmp/fdf-droplet-x86_64-fdf-2026-11-28-r55.tgz && systemctl daemon-reload && systemctl restart 'fdf-ram-*.service' 'fdf-hub@*.service' 'fdf-client-*.service' 'fdf-identity@*.service' 'fdf-org@*.service'

Do the region host first. On r54 its `fdf-identity` does not read the setting, so `deny` is not enforced, and it
refuses a node that asks again with the key it is already admitted with (after a reboot of a node whose join did
not finish). Each package's `/opt/fdf/BUILD` says `build=fdf-2026-11-28-r55`.
