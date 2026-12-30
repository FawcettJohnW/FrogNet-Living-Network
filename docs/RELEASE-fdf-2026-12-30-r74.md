# fdf-2026-12-30-r74

r74 is everything on `main` and the working branch on 30 December 2026. It replaces r73 (7 December). Programs and
binaries both changed, so a machine is brought to it with its whole package. Built with `rinab/tools/make_deliverables.sh`.

## What changed since r73

- **A memory host does not end while it is being read during a write.** A reader that came from behind while a write was
  landing could be given a value that had been let go. It ended a RAM host twice in ordinary races
  (`[A_READER_IS_GIVEN_NO_VALUE_LET_GO_V1]`, `ribbit/cpp/include/ram_memory.hpp`).
- **A RAM host that leaves says what it ran.** A caller is told whether its request was run, and the host writes what it
  alone owns into the memory that is served now (`[A_RAM_HOST_LEAVES_V1]`, `[A_RAM_HOST_SAYS_WHAT_IT_RAN_V1]`).
- **Only the administrator signs a Role's configuration**, and a machine that comes back is let in or waits for the
  administrator, as the Role says (`core/admin_signature.py`, `fdf-app` r83).
- **A site accepts only its own messages** (`core/site_protocol.py`). Installing it enforces nothing; `docs/OPERATING.md`
  and `docs/CroakOS-End-to-End-Architecture-2026-12-30s.md` say how it is turned on.
- **A tuple that is removed wakes the reads held on it.** Until now only one that was written did. A memory given back was
  noticed when a read's own 30 seconds passed; it is noticed at once (`[A_REMOVED_TUPLE_FIRES_ITS_HOLDS_V1]`, `api.php`).
- **A daemon restarted together with its proxy reports for every Role.** It asked for its reads before the proxy
  listened, was refused, and did not ask again when the proxy came up
  (`[THE_NODES_PROXY_STARTING_IS_AN_EVENT_V1]`, `core/frognet_held.py`, `core/channel_setting.py`).
- **Sealing a Role does not say it failed while the seal is still being taken up** (`[REFUSED_WHILE_THE_SWITCH_IS_MADE_V1]`,
  `core/channel_admin.py`).
- **Devices that log in at the same moment all get in** (the Android and Windows member, `fdf-kt-2026-12-30-a28`). It is in
  the device apps, not in these packages.

## Upgrade

The region host first, then the nodes. On a region host:

    cd / && tar xvzf - < /tmp/fdf-droplet-x86_64-fdf-2026-12-30-r74.tgz
    systemctl daemon-reload && systemctl restart 'fdf-ram-*.service' 'fdf-hub@*.service' 'fdf-client-*.service' 'fdf-identity@*.service' 'fdf-org@*.service'

On a node, joined or not:

    sudo bash /tmp/fdf-install-aarch64-fdf-2026-12-30-r74.run

It saves every file it replaces, installs, restarts the node's services and the installed Roles, and prints the command
that puts everything back.
