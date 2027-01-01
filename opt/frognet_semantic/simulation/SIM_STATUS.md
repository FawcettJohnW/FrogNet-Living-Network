# Simulator status (last full run 2026-12-30, on r75)

## 30 December 2026: the whole gate on r75

`run_all.py`, 2 cores and 8 GB, `MALLOC_ARENA_MAX=2`, about an hour and a half: `GATE: PASS`, all 49 steps, none run a second
time. r75 is a sealed channel's key made for one connection and one direction (`docs/KEY-SCHEDULE.md`); its own test is in the
gate (`core/test_a_recording_opens_nothing.py`, 21 of 21). Also on r75, each passing: `brownfield_insertion_tier.py`,
`quickstart.sh`, `netns-public-wifi-test.sh` (9 of 9), `netns-admit-kt-test.sh`, `netns-join-kt-test.sh`.

The phone's own frame, in Java, was added to the gate after that run began (`communicator-test/test_android_frame.py`) and
passes by itself. It had stood at an older version of the frame because nothing in the gate asked.

## 31 December 2026: a Role's service that started before its machine had its address

`python3 simulation/role_address_tier.py`, by itself, not by `run_all.py`. On John's nodes the Admin could put WorldShepherd's RAM on
every machine but BAMacBook: its service had read its address once, at its start, when `facts.json` had none yet. Fixed in
fdf-app r84 (`[A_MACHINES_ADDRESS_IS_READ_WHEN_IT_IS_WRITTEN_V1]`). The tier fails on r83 and found a second fault: where
two nodes had written a Role's configuration, a service adopted the older one (`[THE_NEWEST_CONFIGURATION_STANDS_V1]`).
Three runs of three pass. `test_reconnect.py` passes; `test_fdf_app.py` fails at 19 and 21 on r83 and on r84 alike.

## 30 December 2026: the WorldShepherd reproduction trial over the wire

`PACKAGE=<Brandon Davis's WS-RVP-001 ZIP> python3 simulation/reproduction_trial_tier.py`. It is run by itself, not by `run_all.py`,
because it needs his ZIP. Three machines, each with the real proxy, daemon and Role; the Role sealed by its Admin
(AES-256-GCM); the firewall drops the RAM's port from other machines, so a session gets there by the proxy and daemon
or not at all. The RAM moves from New-York-1 to Seattle3B while every machine is running his package. 0.5 of
`reproduction_trial.py`: four runs of four pass. In them each machine wrote its own facts again in the new RAM 0.3 to 0.7 s after the
old one went. The first run, with 0.4 and unsealed, failed 2 checks (WorldShepherd's `ARCHITECTURAL-HISTORY.md`).

## 30 December 2026: the whole gate on r74

`run_all.py`, 2 cores and 8 GB. Four steps failed in the full run and each was then found and run again by itself:

- `roles_exercise_tier.py --step chat-again`: a tuple that was removed woke no held read, so a memory given back was noticed
  30 s late. Fixed (`[A_REMOVED_TUPLE_FIRES_ITS_HOLDS_V1]`, `api.php`). 25 of 25.
- `roles_exercise_tier.py --step admin-restart --told auto`: a daemon restarted with its proxy asked for its holds before the
  proxy listened, and did not ask again when it came up. Fixed (`[THE_NODES_PROXY_STARTING_IS_AN_EVENT_V1]`). Before it,
  the Admin's command gave up when its first read was refused during the switch
  (`[REFUSED_WHILE_THE_SWITCH_IS_MADE_V1]`). The step itself now waits for the proxy as well as the daemon. 9 of 9, five runs of five.
- `two_roles_one_wire_tier.py`: the Communicator's servers were not built here. `setup.sh --gate` builds them. 15 of 15.
- `wire_between_machines_tier.py --transport chorus --topology all`: 19 of 20 in the full run. On `topo_multilan_shared_wg_transit` this
  machine ran out of memory and the kernel ended the one MariaDB that every machine there shares. Run by itself with
  `MALLOC_ARENA_MAX=2`, which makes each Python process take less, it passes: 240 of 240, so all 20 pass.

With the fixes in, these were run again, each passing: `--step admin`, `system`, `holds`, `fires`, `test --told auto`, `--run all`,
`admin_state_tier.py --run all`, `brownfield_insertion_tier.py` (47 of 47), `role_port_tier.py --tickets 4000`.

(`--step test` prints lines beginning `|   [FAIL]`: they are what its negative case must say, a machine with the wrong secret.
The step's own checks are the lines that begin with two spaces and a bracket.)

## 30 December 2026: phones and laptops from a café

`opt/fdf/src/fdf-source/rinab/tools/netns-public-wifi-test.sh` is new: 9 checks, 9 of 9 in each of nine runs. It found a
fault in the device's login (`[A_KNOCK_BEGINS_WITH_ITS_OWN_HANDSHAKE_V1]`), fixed the same day; `netns-admit-kt-test.sh`
and `netns-join-kt-test.sh` pass with the fix. What it shows is in `docs/ANY-NETWORK.md`. `quickstart.sh` passes. How to
use the simulator is in `docs/SIMULATOR.md`.

## 30 December 2026: a site's own protocol

`brownfield_insertion_tier.py` has nine more checks, for the second site under a protocol of its own
(`core/site_protocol.py`): 47 of 47. It and `core/test_site_protocol.py` are steps of `run_all.py` from here on. With the
proxy and the daemon changed, these were run, each passing: `role_port_tier.py --tickets 4000`,
`roles_exercise_tier.py --step test`, `door_semantic_tier.py`, `homa_door_tier.py`, and 19 of the 20 hardware topologies
of `wire_between_machines_tier.py --transport chorus`. On the twentieth, `topo_multilan_shared_wg_transit`, the machine
(8 GB) ran out of memory and the kernel ended the database; three of its 240 checks failed for that, and the same three
fail there on the code before this change. `run_all.py` as a whole was not finished on that machine.

`door_semantic_tier.py` had failed since 12 December: its stand-in web server did not take the `dest_ip` the daemon
passes. `core/test_crack.py` compared a rebuilt message with the wrong one in its last three rows. Both are fixed.

## 12 to 14 December 2026: the brownfield tier, run by itself

`brownfield_insertion_tier.py` is new: two ordinary TCP subnets, each behind a node, with hosts that run no FrogNet
code, and a router with its own subnet on one LAN. 38 of 38 checks pass: each site by itself; no reach before the
nodes merge; ping, port 80, a port no Role names, and a device protocol in JSON, XML and binary, every pair and both
directions; a 4,096-byte upload and a 300,000-byte download compared by SHA-256; one request shape learned at both
ends from one exchange; and the router's subnet found and routed in three set-ups. The tier is not a step of
`run_all.py`.

Rerun after those changes, each passing: `wire_between_machines_tier.py --transport tcp --topology topo_pair`, the
same with `--topology trial3`, and `role_port_tier.py --tickets 4000`. `run_all.py` as a whole was last run on
5 December (47 of 47, with the pacing in the core); it has not been run since these changes.

## 30 November 2026: two steps changed so the gate runs on any checkout

John, 30 Nov 2026: "Either take the fucking test out or fix it. I don't care which."

- `lisp_slow_tier.py` (Ribbit-LISP against lispers.net) is out of `run_all.py`: lispers.net is not in this tree. The
  file stays and is run by hand where lispers.net is unpacked (`[RIBBIT_LISP_IS_OUT_OF_THE_GATE_V1]`).
- `door_semantic_tier.py` runs this tree, which must pass. It no longer exports the tree before eebacd6 from git
  history, which a shallow clone does not have (`[THE_DOOR_TIER_RUNS_THIS_TREE_V1]`).

`run_all.py` with both changes, on a two-core workspace and a shallow clone: 37 steps pass, 1 does not. The door tier
passes. The one: `wire_between_machines_tier --transport chorus --topology all`, 19 of 20, on
`topo_multilan_shared_wg_transit` (188 pairs). Five checks failed there. Three were MariaDB refusing connections at
its default limit of 151 (`Max_used_connections` 152); `setup.sh` now sets 2000
(`[THE_GATE_NEEDS_MORE_THAN_151_CONNECTIONS_V1]`) and those three pass. Two remain in the whole-tier run: one request
of 22 in two door scenarios answered `500 dispatch failed: InterfaceError: 2013: Lost connection to MySQL server
during query` by the proxy (`proxy/proxy_main.py`, `proxy_dispatch`). Run alone the topology passes, 240 checks, as it
did on 28 November. The tier removes its machines' logs at the end, so the proxy's traceback for that request was not
kept; the cause is not found.

## The run of 2026-11-28 (evening), r56 with the admin-state work: 37 steps pass, 2 do not

`run_all.py` on branch `communicator-keys-20261124` after the merge of the admin-state work (one write by a Role's
Admin, kept by each machine that hosts the Role's memory: `core/channel_setting.py` v12e). The two: Ribbit-LISP, which
names what is missing (lispers.net is not in the tree), and `door_semantic_tier`, which could not read its starting
commit in a shallow clone and passes alone once the commit is fetched. New steps:
`test_memory_host_keeps_newest_setting_oracle` (25 checks) and `admin_state_tier --run all` (28 checks). The harness
writes a machine's hosts file over and then cuts it, so no reader sees it empty (`[A_HOSTS_FILE_IS_NEVER_SEEN_EMPTY_V1]`).
Outputs and the record: `docs/admin-state-2026-11-28/`.

## The run of 2026-11-28, r55, on a two-core workspace: 34 tiers pass, 4 do not

`run_all.py` on branch `inherited-admission-20261128` (r55: inherited admission; no file of the proxy, the daemon, the
core or discovery's engine changed; the tunnel daemon's `region.py` only in its build tag). It ran to its end, in
about an hour. The four, none in code r55 touches:

- Ribbit-LISP: this workspace was set up without `--lisp`; the tier stops before it starts.
- `door_semantic_tier`: fails the same on the commit r55 started from (42830a6), in this workspace.
- `proxy/test_homa_ordering_oracle.py`: made no progress for 15 minutes and was ended by hand (rc -15). It failed on
  42830a6 here too. `run_all.py` gives a tier no time limit, so the gate waits on it for ever.
- `wire_between_machines_tier --transport chorus --topology all`: 19 of 20 topologies pass. On
  `topo_multilan_shared_wg_transit` one request of 3,000,000 characters was answered `500 ... Lost connection to MySQL
  server during query` (this workspace's MariaDB, under the gate's load); 145 of its 146 checks passed. Run alone
  afterwards the topology passes, 240 checks.

Outputs: `docs/inherited-admission-2026-11-28/logs/run_all-r55.out`, `wire_between_machines_tier.chorus.all.last.txt`,
`wire-multilan-alone.txt`. The last run on a machine that carries the gate is the one of 2026-11-15, below.

## WorldShepherd acceptance study, 2026-11-26 (`worldshepherd_acceptance.py`, not in the gate)
**On worldshepherd-ribbit 0.11 2026-11-26j with ribbit-platform 0.73 (a ticket is one record in `worldshepherd-ram`
and writes each of its two facts in its own cell; the issuer says who won; a stored bag is ASCII; study build
2026-11-26e):** PASS on lan and wan-100ms, 3 repetitions, and the 310 s case on lan: 51 rows PASS, 2 OPEN, none
FAIL; no ticket won twice, none lost. The restored-winner control is two: PASS when the issuer saw the win, OPEN
when its link was down while the ticket was won. Also PASS on lan, 3 repetitions, against the aarch64 RAM host under
emulation (24 PASS, the same one OPEN). Rows: `ribbit/examples/worldshepherd/results/acceptance-0.11j-20261126.jsonl`. The study needs SARA's
Python packages on the caller's `PYTHONPATH`, and sets `FROGNET_BLOB_ROOT` to its own output directory.
What follows is the 0.9 run of the same day:

PASS on lan and wan-100ms, 5 repetitions of each injection, with the 310 s case: no ticket won twice, none lost, no
call raised. One case is reported OPEN (the provenance of a restored winner) and one FINDING (storage is not bounded
within a memory's life). The tables and what the study found are in `ribbit/examples/worldshepherd/ACCEPTANCE.md`;
the rows are `ribbit/examples/worldshepherd/results/acceptance-0.9-20261125.jsonl`. The slow tier below was run again
on the app's own RAM host: wan-100ms claim medians 107.4 ms and 213.6 ms, as before.

## WorldShepherd slow tier, 2026-11-24 (`worldshepherd_slow_tier.py`, not in the gate)

24 runs, all PASS (every ticket won exactly once): lan, wan-100ms, 4g and mixed links, 8 SARAs, 1 and 8 claims at
once; `RibbitClaimStore` and Brandon's `PostgresClaimStore` on `fdf-ram` (0.8; the matrix below was measured on 0.7's own RAM manager), and his store on PostgreSQL as
the control. The table is in `ribbit/examples/worldshepherd/RESULTS.md`. The tier runs without PostgreSQL (16 of the
24). Latency, jitter and rate were simulated; loss, outages and a link cut during a claim were not run.

## From a clean machine, 2026-11-15: `setup.sh`, then the gate

A fresh Ubuntu 24.04 (debootstrap minbase; nothing of FrogNet's in `/opt` or `/usr/local`), the tree at d0a298ad with
the clean-machine fixes. `setup.sh --yes --lisp --netns` installed and built everything; `quickstart.sh` passed both
scenes. `run_all.py`: every tier passes except Ribbit-LISP, which stops before it starts and names what is missing
there (lispers.net 0.643 is not in the tree; that kernel has IPv6 disabled). The netns tests: region-loop, NOKEY=a
region-loop and lan-only `RESULT PASS`, exit 0. ponds-daemon fails: it predates invitations ([ADMITTED_BY_INVITE_V1]),
and the daemon's forward-pond switch takes its hub channel from the one invitation (`hub.json`), so a second pond has
no hub channel of its own. It now ends at `TEST_LIMIT` instead of hanging.

What made the clean machine work ([SIM_OWNS_ITS_ENV_V1], [SIM_SETUP_V1]):
- `sim_env.py`, imported first by `run_all.py` and the standalone tiers: the checkout's `usr/local/bin`
  (`FROGNET_BIN_ROOT`, which `proxy/netutil.py` now reads `mapInterfaces` from: [MAPINTERFACES_IN_BIN_ROOT_V1]), a
  scratch blob store (`FROGNET_BLOB_ROOT`), and the simulator's own database credential (`FROGNET_DB_CONFIG`,
  `~/.frogsim/DB_CONFIG.json`; `core/store.py` and `core/sizing.py` now read that path as `core/db_credentials.py` does).
- `setup.sh`: apt packages, the simulator's venv from `/usr/bin/python3`, MariaDB with FrogUser, FrogNet and FrogNet7,
  the CroakOS binaries; `--lisp` a Python 3.12 venv for lispers.net and the Ribbit-LISP package; `--netns` wireguard-go.
- The Ribbit-LISP tier checks its prerequisites first ([LISP_TIER_SAYS_WHAT_IS_MISSING_V1]); its Python is
  `LISP_PYTHON_BIN` (default `~/.frogsim/lisp-py312/bin`), no longer a fixed directory under /opt.
- The netns tests source `tools/netns-preflight.sh` ([NETNS_PREFLIGHT_V1]): what they need, a PATH without
  `/usr/local/bin`, a watchdog, and an exit status that matches RESULT.

## The run of 2026-11-15: `GATE: PASS`

Every in-container tier passes (`run_all.py`, integration branch merge-20261115; tier 4's execute and tier 5's
transport legs are box-tier). Environment for a full run: the CroakOS binaries built (`rinab/tools/build.sh`,
`build_static_host.sh`, `build_static_clients.sh`), the Ribbit-LISP package built and lispers.net unpacked
(`LISP_PKG`, `LISPERS_DIR`), and MariaDB running for the door tier.

What changed to get there:

- **[NO_STRANDED_MEMBER_V1], `fdf_graph` r54.** The forest no longer cuts a member off. A tree with no exit and no hub
  link is joined to a neighbouring tree over one of its own links; trees with a way out are left as chosen. Graph
  oracle case 12, and `topo_asym_three_sites@as-leases` in the topology tier (the scenario as it failed before:
  64/64 with r54, 50/64 with r53 -- B_end1 NO ROUTE).
- **[WAN_IS_THE_HUB_V1], `s_topo_tier.py`.** The hardware topologies that span sites (`SITES`, from each builder's
  docstring) are converted the CroakOS way: a link between two sites is not a lease, its gateways get the uplink and
  the region hub link, and its /30 is gone. The expectation is unchanged (every pair reached, as on the hardware);
  in addition every pair between sites must cross the hub, none inside a site may, and each path must be the one
  the forest calls for. Nine topologies; 238 of 238 pairs between sites through the hub.
- The three baselines that failed on 2026-11-14 (`topo_asym_three_sites`, `topo_dual_wg_transit_bridge`,
  `topo_multilan_shared_wg_transit`) pass with their expectations unchanged.

## Earlier record (2026-10-13 to 2026-11-14)


The simulator runs the real planner, committer, proxy and daemon over modelled or namespaced environments. Run it from
the checkout's root:

    bash opt/frognet_semantic/simulation/setup.sh          # once
    ~/.frogsim/venv/bin/python3 opt/frognet_semantic/simulation/run_all.py

Its last run ([`docs/cleanup-2026-10/t6a-logs/runall.txt`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/t6a-logs/runall.txt) in the repository; the same result at T4b, T4c and T5):

| tier | what | result |
|---|---|---|
| 1 | model suite (`frognet_sim.py`: algorithm, topologies, lifecycle, churn, invariants) | PASS |
| 2 | the real planner and committer on 23 topologies | PASS |
| 2b | failure modes through the real planner and committer (reroute, black hole, partition) | PASS |
| R | regression against the learned baselines, and the failure-scenario replay | PASS |
| 4 | the real kernel in network namespaces | the provisioning plan only (dry run) |
| 5 | the proxy's semantic data plane | PASS, except collectives + DDP hooks: FAIL (`agent_workload` is not in this tree) |
| C | codex language compliance (JSON, XML, HTML, text) | PASS |
| T | physical transport and socket sets | PASS, except the aiconnect ramp oracle: FAIL |
| D | the discovery oracle suite | PASS |

The gate prints `GATE: FAIL (2 tier(s) failed)`: the two FAIL rows, the same two since T4b.

Since that run, `run_all.py` has changed in two ways. Neither has a recorded full run yet.

- **Both FAIL rows were removed from the gate on 2026-10-16** (`[PYTORCH_TIERS_PULLED_V1]`). They tested
  `agent_workload/`, which was not in this tree. `simulation/collective_tier.py` and
  `simulation/test_aiconnect_ramp_oracle.py` are kept, and run where `agent_workload/` is. The PyTorch work comes into
  the tree with `agent_workload/` (PR #15). The collectives tier still reads the agent_workload copy of ddpbench.py, the duplicate
  dropped on 2026-09-15; the copy the campaigns run is `usr/local/frognet-ai/ddpbench.py`. The tier has to read that
  copy before both tiers go back into the gate.
- **TIER 3 is back, as FD&F discovery from memory** (`[S_SCALE_TIER_V1]`). It runs a real fdf-ram, an fdf-client per
  node and fdf_graph's plans at S=20, E=1, 2 and 5, and outputs the complete verification plan. It needs the fdf-ram,
  fdf-client and fdf-events binaries (`FDF_SIM_BIN`, or the day-claims package's, or rinab's `build/static`). The old
  internet rendezvous tier it replaces is described below.

What it covers and does not:

- `baselines/` holds 20 route-table baselines, every one stamped `"source": "hardware"`; tier R reproduces them. That
  is agreement with what hardware did, not prediction.
- Loss, jitter, bandwidth and outage are modelled in the transport tier over a single link; a topology edge cannot
  carry them.
- Merges run one at a time in a single process, so races are unreachable by construction.
- The internet rendezvous tier (TIER 3) and the old Python Communicator's media tier were removed with the code they
  tested (October 2026, [`docs/cleanup-2026-10/T2.md`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/T2.md), [`T3b.md`](https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58/docs/cleanup-2026-10/T3b.md)). FD&F regions are tested by the network-namespace
  tests in `opt/fdf/src/fdf-source/rinab/tools/` (README.md, "Running the gates").

The simulator's dated build notes from June 2026 are `opt/frognet_semantic/docs/history/SIM_STATUS-2026-06.md`.

## Tier 3, all of it (2026-11-14)

`s_scale_tier.py` (the star: S nodes, E egresses) now runs in the gate at S=200, E=1 5 20. `s_topo_tier.py` is the
rest of tier 3, every member a real fdf-client on a real fdf-ram, routes followed only in the verification plan:

- the 20 hardware topologies, converted to the facts fdf-facts writes (a segment's .1 holder gives the lease, every
  other member holds one); the oracle is the hardware's (every pair reached). 17 pass. Three do not, and the reason is
  in the model, not the harness: `topo_asym_three_sites` (a .1 holder whose only link is to a node that chose another
  parent is left with no link: [FOREST_V1] keeps one upward link per host), `topo_dual_wg_transit_bridge` and
  `topo_multilan_shared_wg_transit` (transit segments with no .1 holder: no lease, so no FD&F link).
- generated topologies with every path stated by the generator, hop for hop (trees, a mesh where the exit is chosen by
  speed not hops, a mixed forest), and their events: link down, egress lost, egress back, a child moving, churn
  (three rounds), a member's RAM link cut past its keepalive. All pass.
- slow links (`slowlink.py`: a user-space shaper, since this kernel has no qdiscs): every member's session over wan,
  wifi, 4g, geo, halow, with and without loss. The bearer test holds one member per profile for 120 s: every bearer
  down to geo (256 kb/s) and lossy HaLow holds its session; the jammed bearer (2 kb/s, 2 s outages) does not -- a
  member's participants read is 31 KB at 52 members.

`lisp_slow_tier.py` runs Ribbit-LISP against lispers.net (both unmodified) over simulated links: central, edge,
slow-edge. It needs the Ribbit-LISP package built and lispers.net unpacked (LISP_PKG, LISPERS_DIR).
