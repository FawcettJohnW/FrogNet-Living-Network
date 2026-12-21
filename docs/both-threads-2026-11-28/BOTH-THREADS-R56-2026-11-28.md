# r56: the protocol layer, the Communicator and inherited admission in one branch and one node file

28 November 2026. Branch `communicator-keys-20261124`. Build `fdf-2026-11-28-r56`.

John, 28 Nov 2026 14:00 PT: "Do the Android change and hand me a set of changes for both this and the invitation
inheritence threads. You should have both been checking into the same branch."

## What is in the branch

| From | What |
|---|---|
| the protocol-layer thread | a Role's setting and reports in the Role's own RAM; frame v14 (a switch states the sender's number; the secret is advanced up to 100 steps; an end with no setting learns it) and v15 (a machine stores its secrets encoded with its own value); Roles in the dashboard's machine box; Homa out of the gate |
| the Communicator thread | C++ frame v8b, the sealed byte stream, comms-app r12, comms-media r8, and the phone's frame v2 (`comms-android-2026-11-28-r14`) |
| the inherited-admission thread | `origin/inherited-admission-20261128` at 3697208 (clean-install discovery fixes, `fdf-inherit`, `fdf-identity` r5), merged with no file changed by both |

## What is handed over

| File | For | How it is used |
|---|---|---|
| `fdf-install-aarch64-fdf-2026-11-28-r56.run` | a Pi node | `sudo bash /tmp/fdf-install-aarch64-fdf-2026-11-28-r56.run` |
| `fdf-install-x86_64-fdf-2026-11-28-r56.run` | an x86-64 node | `sudo bash /tmp/fdf-install-x86_64-fdf-2026-11-28-r56.run` |
| `frognet-android-communicator-r14-full-20261128.zip` | Android Studio | the whole project |
| `communicator-r12-full-20261128.zip` | Windows | `WINDOWS.md` in it |

The node file is the installer the inherited-admission thread built, from this branch. With no argument on a node
that is already installed it backs up what it replaces, lays the files, and restarts what it laid. Two things were
added to it here: the Communicator's servers are in it (`/opt/fdf/comms`), and it restarts `frognet-daemon` and
`frognet-proxy` when they are running, because it carries their files.

## What was run

| What | Result |
|---|---|
| the phone's tests, `communicator-test/run_tests.sh`, seven steps | all pass |
| the C++ frame against the Python frame, 35 checks; the sealed stream, 9 checks | all pass |
| the desktop Communicator: the call under the frame, the memory moving, the memory going and coming back | all pass |
| the simulator's gate on the merged branch before r56 (`logs/run_all-merged-88e2a6b-20261128.txt`) | 3 failed: Ribbit-LISP (it needs `setup.sh --lisp`); the licence oracle (three files of the Communicator's, fixed); `roles_exercise_tier --step test`, once |
| `roles_exercise_tier --step test` alone, seven times | seven passes; the gate had kept nothing of the failure, so `run_all.py` now keeps what every step says |
| the gate on the r56 tree (`logs/run_all-merged-r56-20261128.txt`) | 3 failed: Ribbit-LISP; and both `--run all` runs on R27, "discovery and routing are as the starting commit has them", because the r56 tag in `internet_tunnels_v3/region.py` was not committed yet |
| both `--run all` runs and the discovery suite after the commit | pass; pass; 87 pass, 0 regression |
| two real installs of r56 (x86-64 containers, Ubuntu 24.04, systemd): G1 with its own uplink, G2 with one cable into G1's LAN; both powered off and on | G2 took its address from G1's DHCP and installed through it; after power-on both are full members (`logs/check-two-real-installs-r56.txt`, 26 checks) |

Not run: the aarch64 installer on a Pi; an update of a node that is in a region; the Windows build (the frame's
Windows code was only syntax-checked with MinGW).

## Found on the two real installs, not fixed

1. **`fdf-app` restarts without end on a node that is in no region.** Since r55 every install lays the FD&F programs
   and enables `fdf-app`; with no region there is no `/opt/fdf/var/facts.json`, and `fdf-app serve` exits on opening
   it (`logs/g2-fdf-app-no-region.txt`). 209 restarts in about five minutes on G1. The application election that
   places a Role's memories needs it, so `core/channel_test.py` on these two nodes placed no memory and did not reach
   its traffic (`logs/channel-test-real-installs-r56-g1-run2.txt`). A node in a region has the file.
2. **An end whose hold on the setting fails stays without one until an event that may not come.** G1's daemon
   started while G2 (the ControlRam) was not answering; its hold timed out and it printed "holding again at the next
   event" (`logs/g1-daemon-holds.txt`). The events are the hosts file being rewritten or the process using the
   channel. Neither came in the next five minutes, so the daemon wrote no report and the test counted 3 ends of 4.
   The same will happen to any end that restarts while the ControlRam's node is restarting in place.

On G1 the Role's secret, placed plain, was encoded at its first read (`FROGNET SECRET ENCODED 1 0`) with
`/etc/frognet/channel_node_value` (mode 600) beside the secrets directory.
