# CLAIMS.md — what is shown, and by what

Written for a sceptical reader, human or machine. Each claim names the test or
log in this tree that shows it, or says that nothing here shows it. Paths are
repository paths. The October 2026 cleanup's gate records and logs are cited at the commit that still holds them, under
[`docs/cleanup-2026-10`](https://github.com/FawcettJohnW/FrogNet-Living-Network/tree/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10): each link opens the file as it was.

If a claim you care about is not in this file, treat it as **argued** until you
find the test that shows it.

Revision 2026-12-30.

---

## Shown by a test or a log in this tree

| Claim | Shown by |
|---|---|
| Two LAN-only nodes find each other, name each other, route to each other's /24 and elect the same database host, with no WireGuard and nothing outside the LAN | `opt/fdf/src/fdf-source/rinab/tools/netns-lan-only-test.sh`, 19/19 ([`docs/cleanup-2026-10/t5-logs/lanonly.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5-logs/lanonly.txt)); two installed Ubuntu 24.04 machines (containers), [`docs/cleanup-2026-10/t4b-logs/final2-h1-state.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4b-logs/final2-h1-state.txt), [`final2-h2-state.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4b-logs/final2-h2-state.txt), [`final2-g2-cross.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4b-logs/final2-g2-cross.txt) |
| A clean install on Ubuntu 24.04 x86-64 passes its own checks and comes up LAN-only after the reboot | [`docs/cleanup-2026-10/t5b-logs/g1-install.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5b-logs/g1-install.txt), [`t5-logs/g1-after-reboot.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5-logs/g1-after-reboot.txt), [`t6a-logs/walk-lan-only.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t6a-logs/walk-lan-only.txt) |
| Nodes at two sites reach each other through a region's hub (3/3 pings each way) | [`docs/cleanup-2026-10/t4b-logs/g3-n1-after-reboot.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4b-logs/g3-n1-after-reboot.txt), [`g3-n2-after-reboot.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4a-logs/g3-n2-after-reboot.txt); `netns-region-loop-test.sh` ([`t5-logs/region.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5-logs/region.txt)) |
| The region recovers from a loss of the region host's network (55 s between disconnect and reconnect in the log) with no manual step; pings both ways again 20 s after | [`docs/cleanup-2026-10/t4b-logs/g3-outage.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4b-logs/g3-outage.txt) |
| A region needs no internet: the region host can be any address the members reach | `fdf-region-create` takes that address (`opt/fdf/bin/fdf-region-create`); the gates used a private 172.30.0.10 ([`t4b-logs/g3-region-create.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4b-logs/g3-region-create.txt)). Not shown on a network with no internet uplink at all |
| A node with no WireGuard key makes its own, announces it, and brings its hub link up | `netns-region-loop-test.sh` with `NOKEY=a` ([`docs/cleanup-2026-10/t5-logs/nokey.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5-logs/nokey.txt)) |
| One node in two ponds, its forward pond switched without a restart | `netns-ponds-daemon-test.sh` ([`docs/cleanup-2026-10/t5-logs/ponds.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5-logs/ponds.txt)) |
| A member reaches into another pond as that pond's configuration allows (the Kotlin bridge and fdf-tun) | `netns-reach-test.sh`, 70 checks ([`docs/cleanup-2026-10/t5-logs/reach.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5-logs/reach.txt)) |
| An upgrade (`--preserve`) keeps the node's identity and key and removes what the tree retired | [`docs/cleanup-2026-10/t4c-logs/g4-before-upgrade.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4c-logs/g4-before-upgrade.txt), [`g4-after-upgrade.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4a-logs/g4-after-upgrade.txt), [`g4-usr-local-bin-*.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/tree/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10) |
| An uninstall leaves no FrogNet file and puts the machine's name resolution back | [`docs/cleanup-2026-10/t4b-logs/g5-m2-uninstall.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4b-logs/g5-m2-uninstall.txt), [`g5-m2-leftovers.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4b-logs/g5-m2-leftovers.txt) |
| The shipped runtime has no rendezvous-service code and no second mechanism behind a failed one | [`docs/cleanup-2026-10/static-no-broker.sh`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/static-no-broker.sh) and [`static-no-fallback.sh`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/static-no-fallback.sh), 0 violations ([`t5b-logs/static-*.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/tree/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5b-logs)) |
| The simulator's offline engine reproduces 20 route-table baselines recorded on hardware | the 20 files in `opt/frognet_semantic/simulation/baselines/` are stamped `"source": "hardware"`; `simulation/run_all.py` TIER R passes ([`docs/cleanup-2026-10/t5-logs/runall.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5-logs/runall.txt)) |
| The real planner and committer converge on the simulator's topologies | `simulation/run_all.py` TIER 2, "real-engine 23 topologies" PASS ([`t5-logs/runall.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5-logs/runall.txt)) |
| Each transport driver (tcp, chorus) carries the semantic wire between machines on all 20 hardware topologies | `opt/frognet_semantic/simulation/wire_between_machines_tier.py --topology all` (`simulation/SIM_STATUS.md`) |
| A Role's protocol, key and cipher are switched under a running exercise between machines; the channel's full test passes, and fails naming the machine that holds another secret | `opt/frognet_semantic/simulation/roles_exercise_tier.py --run all` and `--step test`, in `simulation/run_all.py` |
| One invitation admits six clean installs, each with its own key, edge address and tunnel (246 of 246 checks) | `docs/inherited-admission-2026-11-28/INHERITED-ADMISSION-2026-11-28.md` and its logs; oracle `opt/frognet_semantic/discovery/test_inherited_admission_oracle.py` |
| Two ordinary TCP subnets, each with a node at its egress, reach each other through the nodes with no change to any host: every pair, both directions, on port 80, on a port no Role names, and on a device protocol in JSON, XML and an 80-byte binary record. No such packet is forwarded as a plain packet, and the destination sees the connection arrive from its own node | `opt/frognet_semantic/simulation/brownfield_insertion_tier.py`, 38 of 38 checks on 12 December 2026, and part of the 47 on 30 December; a step of `simulation/run_all.py` |
| A site's own protocol: a request that is not one of the site's messages reaches nothing. Between two nodes with the real proxy and daemon, the site's traffic is answered as before, and other paths, queries, bodies, messages, record kinds and ports are refused with no byte of them given to the machine behind; 20,000 damaged messages alone at the gate, none passed that was not one of the protocol's | `opt/frognet_semantic/core/site_protocol.py`; `core/test_site_protocol.py`; `simulation/brownfield_insertion_tier.py`, 47 of 47 checks, both in `simulation/run_all.py` |
| A phone or laptop on a café's Wi-Fi joins its own network through one outward UDP port; another customer who records it reads no word of what it did and reaches nothing; from Wi-Fi to cellular it goes on in 16 to 21 ms at the same address; a revoked device is cut off in about 1.1 s; eight devices that log in at the same moment all get in. In network namespaces, with the real region host, member and packet engine; the hardware record is in the document | `docs/ANY-NETWORK.md`; `opt/fdf/src/fdf-source/rinab/tools/netns-public-wifi-test.sh`, 9 of 9 checks in each of nine runs, 30 December 2026 |
| A recording of a sealed connection opens nothing anywhere else: played into a new connection, or sent back at the end it came from, nothing of it is taken. Each connection has keys of its own, one for each direction | `opt/frognet_semantic/core/test_a_recording_opens_nothing.py`, 21 checks: the Python frame, the library the daemon and proxy load, and fdf's client; for the phone, `opt/fdf/src/frognet-android/communicator-test/test_android_frame.py` |
| One message sent by three Roles on one connection is three unrelated sets of bytes; nothing outside the seal says which Role is speaking; a machine with one Role's secret cannot open another's | `opt/frognet_semantic/core/test_what_a_listener_sees.py` |
| The node learns the shape of socket traffic and sends a template once, then the values: over 200 messages a form, the bytes handed to the channel were 34% (JSON), 21% (XML) and 23% (binary record) of the bytes the programs wrote, and all 200 answers in each form were byte for byte the device's | the same tier, with `--device`; the rebuild is exact by construction, `opt/frognet_semantic/core/crack.py`, checked by `core/test_crack.py` |
| A Role with a RAM manager of its own is reached over the node's wire, between machines, on the Role's own port | `opt/frognet_semantic/simulation/role_port_tier.py` (`--tickets 4000` passes) |
| Two Roles on one connection between machines, each under its own cipher | `opt/frognet_semantic/simulation/two_roles_one_wire_tier.py`, in `simulation/run_all.py` |
| A Role's administrator alone can sign its configuration: a member holds the public half, which checks a signature and cannot make one | `opt/frognet_semantic/core/admin_signature.py`; `opt/frognet_semantic/core/test_admin_signature.py` |
| A machine that comes back to a Role after a restart or a split is let in, or waits for the Role's administrator, as the Role says; after a merge every machine sees the same list of who is in | `opt/fdf/src/fdf-source/rinab/tools/test_reconnect.py`, 19 checks on four machines, each with its own election; `opt/frognet_semantic/docs/RECONNECT-PER-ROLE-DESIGN-20261223.md` |
| A value produced outside the memory (a job at a provider, a custody signature) has one owner and is taken from its owner alone; an identity of a kind the Role has a template for follows it or is refused | `opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_a_job_is_its_value.py`, `test_a_qcrypto_decision_is_an_object.py`, `test_a_signature_is_a_jobs_value.py`. If the RAM moves during a signing and a second signer with the same key claims the request before its owner has attached, it is signed twice (`DESIGN.md`) |
| Fragmentation at a border, measured under eight policies at seven loss rates, 1,000 messages a run: with retransmission every message arrives; repairing only the missing fragment costs 34% less wire than resending the datagram at 20% loss; a size the layer guarantees costs least at every loss rate | `opt/frognet_semantic/simulation/DAY-FRAGMENT-RESULTS.md`; how to run it again is `DAY-FRAGMENT-DRIVING-GUIDE.md` |
| Kafka 4.4.0's brokers with producer ids taken from the memory pass librdkafka's suite as stock does: 179 passed, 13 skipped, 0 failed (the first conversation replaced; the conversion is in phase 1) | `opt/frognet_semantic/ribbit/examples/kafka/PHASE1.md`, `BASELINE.md` |
| The discovery and election logic meets its oracles | `python3 -m discovery selfcheck` 14/14 and `discovery/run_discovery_oracles.py` 84/84 ([`docs/cleanup-2026-10/t5b-logs/selfcheck.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t5b-logs/selfcheck.txt), [`oracles.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t4a-logs/oracles.txt)) |

## Recorded in this tree from runs on John's hardware

The run's own output is in the tree; the run itself needs the machines named.

| Claim | Recorded in |
|---|---|
| The channel's full test on a seven-node network, 29 November 2026: 23 reporting ends, each refusing a forged, an altered and a passed setting; a memory's host moved in 1.7 s with no request failed; 2,423 round trips, none failed; 65 of 69 checks | `docs/CroakOS-End-to-End-Architecture-2026-12-30s.md`, section 8; the test is `opt/frognet_semantic/core/channel_test.py` |
| A ticket factory on shared memory (the conversion of WorldShepherd's SARA), seven claimant machines in Seattle and New York, 4 December 2026: 1,000,000 and then 2,000,000 tickets, each won exactly once, none twice, none never; 2,000,000 registered at 4,211 a second and 4,545,264 claims made at 9,572 a second. The sender's own pacing halved its window once, when 1,000 calls took 2.1 s, and no call was made again | `opt/frognet_semantic/ribbit/examples/worldshepherd/RESULTS.md`, the first two sections; how the design got there, with what failed, is `ARCHITECTURAL-HISTORY.md` beside it |
| The same factory with its memory moved while it runs, five claimant machines in Seattle and New York, 12 December 2026: 1,000,000 tickets, the RAM moved five times, the protocol, cipher and key changed five times; 996,518 claimed once, none twice, and 3,482 that nobody had been given when a memory was replaced. Five runs that day: 2,610,000 tickets, 14 moves, none claimed twice. Since 0.45 the ticket manager asserts the unassigned ones in the new memory | `opt/frognet_semantic/ribbit/examples/worldshepherd/RESULTS.md`, the first section |
| Ribbit-LISP v0.75 against lispers.net 0.643 over the Internet (New York load, Seattle map-servers, San Francisco RAM host): 78 behaviour tests, 0 failures against lispers.net's 14; peak lookups 1,468 against 87 a second (17X), peak registrations 1,474 against 186 (7.9X); lispers.net answered nothing from 256 clients up; about 140X less CPU per lookup | `opt/frognet_semantic/ribbit/examples/lispers.net/evidence/2026-11-14/RESULTS.md` and the run's whole output beside it |
| The same job takes 68% fewer lines and 41% less total cyclomatic complexity in Ribbit-LISP v0.75 than in lispers.net 0.643 (application against application; with the whole FrogNet platform charged, Ribbit-LISP is larger) | `evidence/2026-11-14/MATCHED-AUDIT.md`, reproducible with `tools/matched_audit.py` |
| PyTorch training on a five-node Seattle–New York mesh, same model and same held-out loss: meshfeed 329× faster than stock DDP (gloo) at batch 64 over 40 steps, 5.5× at batch 4096 over 10 steps; every single-machine run matches a one-thread oracle | `opt/frognet_semantic/agent_workload/PSYCHEDELIC-MESH-RESULTS-20261113.md`, sections 1 and 9 |
| The Psychedelic backend (DDP's arrangement kept) ran 1.03× to 1.95× gloo in four September campaigns, and tied gloo within 2–3% on the November mesh once an access point's queue was changed to fq_codel | `opt/frognet_semantic/ribbit/examples/pytorch/README.md`; `PSYCHEDELIC-MESH-RESULTS-20261113.md`, section 3 |

## Recorded elsewhere; not shown by anything in this tree

These are recordings and figures published on the website. Nothing in this tree
reproduces them, and the cleanup did not re-run them.

| Claim | Where it is recorded |
|---|---|
| Bidirectional 160×120 video at 24 fps with prioritized audio at about 121 kbit/s, over TCP through an earlier broker and a 900 MHz segment. This is not HD. | `/evidence.html`, video bitrate |
| An HD-scale call, Windows to Android: 1280×720 at 20 fps, roughly 1.2–1.5 Mb/s receive-side. That figure is the receiver's display, not a bandwidth requirement. | `/demonstrations.html`, "Windows and Android, October 12" |
| A call continues across a deliberate network partition | `/demonstrations.html` |
| A value written in one city is read in another with no application messaging | `/index.html`, `/demonstrations.html` |
| The media ladder steps down and recovers under contested RF | `/simulator.html` |
| Compression against ordinary traffic: 2.3× worst case, 9.6× on churning telemetry, 8,741× on a static blob | the tool that produced them ships, `usr/local/bin/pipe_workload.py`; no recorded run is in this tree |
| An unchanged exchange is a 21-byte FNWP-1 frame, 25 on the wire | spec §11.10; no test in this tree asserts the size |
| Did-vs-would bandwidth on a live node, about 89% reduction | `/demonstrations.html` |
| Kart race and a Communicator call on John's hardware, a phone among them | the Croakus Part 0.6; `opt/fdf/src/frognet-android/docs/ANDROID-HANDOFF.md` (John's report). The Communicator stage of the region-loop test is skipped in the gates |

## Argued from the architecture, not measured

These follow from the design and are stated as reasoning. They are not
experimental results.

- That the programming model removes categories of application code: coordination,
  discovery, retry, session management (spec §10.4).
- That contention cannot arise where each writer owns its key. This is a property
  of the model, and **nothing in the fabric enforces it**: the store accepts a
  second writer to any key (spec §10.4).
- That the write ceiling moves with the machine holding the role (spec §17.3).
  The mechanism is specified; the ceiling has not been measured.
- That a node runs correctly in a hypervisor guest. Not tested. Privileged systemd
  containers on one host are what the October 2026 gates used.

## Not shown, and stated as such

| | |
|---|---|
| **Raspberry Pi** | John's nodes in Seattle and New York are Raspberry Pis and run the current build. The install records in this tree (`docs/clean-join-2026-11-28`, `docs/inherited-admission-2026-11-28`) are Ubuntu 24.04 containers on x86-64 |
| **Brownfield insertion and the site's protocol on hardware** | Shown in the simulator, which runs the node's real proxy, daemon, web service and database in network namespaces on a real kernel. No record of a run at a physical site is in this tree |
| **Size** | On hardware, the largest region in the gates had three members and the largest LAN-only pond two nodes. The simulator's S tier discovers 200 members from memory (`simulation/s_scale_tier.py`); that is a simulation, not a measurement on 200 machines |
| **Prediction** | The simulator reproduces what hardware did. No run has yet predicted something a real machine then confirmed |
| **Concurrency** | The simulator runs merges one at a time in a single process, so a green suite is not evidence about races |
| **Loss and jitter on a topology** | Modelled in the transport tier over a single link only |
| **Independent verification** | Every claim here was produced and checked by one author. Nobody outside has reproduced any of it |
| **A second implementation by someone else** | None exists |
| **The phone app after the cleanup** | No APK was built. The cleanup did not change the app's sources (`git diff --stat 42465dd -- opt/fdf/src/frognet-android/app` is empty) |
| **The Communicator servers on a node** (`fdf-comms.sh`) | Not run on a node in the gates |

## Known limits

- **One serialization point** is both the coherence guarantee and the write
  ceiling.
- **No notification service.** A program learns of a change by holding a read,
  which the next write to what it reads answers. Which changes matter, and what to
  do about them, is the application's job.
- **No cross-value atomicity.** `get_all` is not a snapshot.
- **In a region, a /24 has one owner**; a second claimant is refused
  (`opt/fdf/bin/fdf-hub`). `docs/OPERATING.md` section 6 lists the rest.
- **Four `PENDING SOURCE` values** the specification could not locate in source
  and declines to invent: discovery cadence (§6), the reassignment-callback
  registration API (§10), the template disuse interval (§11), association retry
  policy (§13).
- **Two of three falsification challenges carry no oracle** (§18.5).

## How to disprove any of it

Install it (`docs/OPERATING.md`) on machines you control, run the gates
(`README.md`, "Running the gates"), and post what failed.
