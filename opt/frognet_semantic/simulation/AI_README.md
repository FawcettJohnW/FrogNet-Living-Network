# AI_README — the harness

> **Working model: fast, tireless, and not to be trusted.** An assistant reads
> this directory faster than you can and is wrong in ways that look right. Use it
> to find things, draft things, and check things. Do not use it as a source.
> Everything below is here because something in it has already been got wrong.

**Read `AI_READ_FIRST.md` at the repository root first.** It owns the model (the holistic invariant, the checksum,
and what to do before reporting a defect); this file lists only the hazards in this directory.

## What is here

The simulator. It runs the **real** planner, committer, proxy and daemon over
modelled or namespaced environments — it does not model FrogNet, it executes it.

| | |
|---|---|
| `run_all.py` | the tiers, in order |
| `live_engine.py` | topology convergence over the real engine |
| `netns_backend.py` | real kernel, network namespaces (Linux, root) |
| `transport_sim_tier.py` | the bearer model: latency, jitter, bandwidth, outage, MTU |
| `baselines/` | 20 topologies, all recorded `source: hardware` |
| `failure_scenarios/` | captured real faults, replayed offline |

Read `SIM_STATUS.md` before claiming anything about coverage.

**A transport driver's tests pass here only one way** (John, 2026-11-17, of the Homa driver): "The Homa tests in the
simulator need to activate the driver between machines on the topology and use that as the transport for a full
battery of tests. That is passing." One proxy and one daemon in one process (`homa_door_tier.py`) and a driver's own
oracles are steps toward that and are not it. The record of bringing a transport up, and what the simulator needed
for it, is `ribbit/examples/homa/EXPLORATION-LOG.md` (section 9).
`wire_between_machines_tier.py` is the tier for it: each machine is a network namespace built as a node (its own
address, hosts file, database, `api.php` on 8080, the real `proxy_main` on 80 and `daemon_main` on 9009, the node's
nat rules and tools), the network is brought up as a network comes up, and the battery runs from every machine to
every other on the transport given. Run it with `--transport tcp` first: that is the control.

## Traps

- **The simulator runs from a checkout, not from a node.** `sim_env.py` is imported first ([SIM_OWNS_ITS_ENV_V1]):
  the checkout's `usr/local/bin`, a scratch blob store, and `~/.frogsim/DB_CONFIG.json`. A tier that opens a path
  under /opt/frognet_semantic or /usr/local/bin passes on a machine with a node installed and fails on a clean one;
  that is how the clean-machine run of 2026-11-15 failed. `setup.sh` makes the machine ready; test there.
- **Read a result as the whole machine's.** Tier 3 (`s_scale_tier.py`, `s_topo_tier.py`) runs real fdf-ram and
  fdf-client processes: members write their facts, every member derives the graph, and every path is walked in the
  route tables the planner wrote. A pass there is formation, discovery, routing, selection and recovery together.
- **Expectations are not adjusted to make a tier pass.** When a hardware baseline fails, compare expected and actual
  against the intended CroakOS behaviour, then fix the implementation or convert the baseline faithfully. The hardware
  topologies that span sites run through the region hub (`SITES`, `[WAN_IS_THE_HUB_V1]`); the case that exposed the
  stranded member stays as a regression (`AS_LEASES`, `[NO_STRANDED_MEMBER_V1]`).
- **Agreement is not prediction.** All 20 topologies have hardware-recorded
  baselines and the offline engine reproduces them byte for byte. No run has yet
  predicted something a real box then confirmed. State the first, never the
  second.
- **A topology edge cannot carry bearer parameters.** Loss, jitter, bandwidth and
  outage exist in the transport tier over a single link. You cannot attach
  600 kbps to the New York leg of a five-site pond. That join is the missing
  piece.
- **No concurrency.** Merges run one at a time in a single process, so every race
  is unreachable by construction. A green run is not evidence about races.
- **`[SIM_TMP_MUST_NOT_MATCH_THE_MERGE_GLOB_V1]`** — the harness temp prefix must
  not sit under `runMerge.bash`'s `rm -rf /tmp/frognet*`. It did once, and a
  merge firing mid-run deleted the harness's own isolation directory.


## `wire_between_machines_tier.py`: what it models, and what it must not (17 Nov 2026)

- Roles are placed by the node's own rules, not by hand: the ControlRam is the highest .1
  (`usr/local/bin/frognet_dbhost_elector.py`).
- A machine leaving is a merge: it is out of every remaining hosts block and its role goes to a machine that is
  there. Do not model "a machine restarts and every hosts file still names it"; John called that not realistic.
- `--transport` takes a whole setting, lines joined by commas (`'chorus,databasehost_control.frognet tcp'`). Run
  `tcp` first as the control, and run every word the setting accepts.
- One read answered 503 "REQ_MISS from daemon; exhausted retries" is the semantic engine's, on either driver. The
  tier counts it and says so; it does not judge it. Anything else fails the pair.
- Batteries so far: (a) concurrent reads and writes from every machine to every other; (b) the SystemRam's machine
  leaves, the role moves, the machine returns. Still to do for John's definition of passing: the door scenarios,
  large frames, the 20 hardware topologies, shaped links.

- `--topology` takes `trial3`, any topology with a hardware baseline (`simulation/baselines/topo_*.json`), or `all`.
  A simulator topology is built from the simulator's own description: `frognet_sim.py`'s builder for the devices
  and segments, the baseline's `committed_routes` for the routes (with `onlink`, the node's identity as `src`, and
  the peer answering for addresses it routes onward, which is what a tunnel does). Do not draw a topology by hand.
- The simulator's one database server stands for every machine: the tier raises its `max_connections`.
- Known and not excused: the TCP driver refuses requests for about 0.4 s while a new session's return connection
  is being set up ("reader dead"). It fails `auto` and sometimes `tcp`. See the Homa record, section 7, item 0c.

- Every network event in `wire_between_machines_tier.py` runs the merge (`the_merge`): the flush of
  `core/not_frognet` marks that `runMerge.bash` begins with, then `frognet_sim.discover_routes` over the topology as
  it is now. Routes, hosts blocks and roles come from it. Do not write a hosts file or install a route by hand.
  Each machine has its own sentinel directory.

- `--links <profile|mixed>` shapes every machine's uplink with `simulation/shaped_link.py` (slowlink.py on each TCP
  connection to another machine). A machine is "up" or "back" when its daemon says it is listening, not when its
  proxy answers.
- Batteries now: (a) fan-out, (c) large frames each way and a short frame during a long one, (d) the door tier's
  four scenarios with `simulation/door_origin.py` as the origin's door at /dc/ram.php, (b) the SystemRam's machine
  leaving and returning with the merge run at each event.
- A large frame is many fields: one string field over 65,535 bytes is refused by the codec. JSON is compared by
  value (canonical form), because the wire carries values.
- OPEN, the engine's: (c) fails in its second direction at 60 fields because the two machines' template stores hold
  different field orders for one opcode and the reply is decoded by position. See the Homa record, section 7 0d.

## `roles_exercise_tier.py` and `roles_exercise/`: the protocol layer demonstration (21 Nov 2026)

Seven Roles on three machines of `wire_between_machines_tier`, each Role with a memory of its own and a channel
setting of its own. The memories are application memories (`exerciseHost.frognet`, `<role>Host.exercise`): the tier
writes each machine's capability tuples and the application's configuration tuple and runs the existing election,
`core/app_hosts.commit`, on each machine (`elect_memories`). Each Role's setting is written from that Role's own site
(`owner_sets`: one write, then a held read on the ends' reports). `--told <words>` is what every machine's transport file says (default `auto` with chorus for the ControlRam; `--told auto` is what John's nodes say, and `run_all.py` runs the full test and the four runs both ways since a sealed Role went out unsealed on his network on 2026-11-23 with every tier passing). `--step test` runs `core/channel_test.py` (the full test John runs on a real network) between the machines: each machine gets the application election on a held read (the loop the tunnel daemon runs on a node), the keys of part L come from `--keys`, and a program on another machine makes one change when the test's own tuple says it is waiting; then once more with one machine holding another secret, where it must say FAIL and name that machine. It is a tier of `run_all.py`. `--step memories | pages` test the parts;
`--run 1|2|3|4|all` runs the exercise on TCP, Chorus, OpenQASM and mixed with seven changes, and compares the
exercise records byte for byte. The mechanism is `core/channel_frame.py` and `core/channel_carrier.py`
(AI_READ_FIRST section 10c). The design is named in the tier's
docstring; the record is `ribbit/examples/homa/EXPLORATION-LOG.md`, 21 Nov.

Traps, each found by a run that failed:

- **Read a tuple by its name, or hold a read.** Every proxy caches broad reads of its own machine's api.php for up to
  10 s (`proxy/local_read_cache.py`); a write of a NEW name does not empty one. A raw read of a whole service just
  after a write can answer without it. A hold's rows are not cached.
- **A tuple is its writer's.** Two programs writing one name are two rows (the address each wrote from is part of
  what the tuple is). `role_service.index` takes the row for the later step. Nothing writes into another Role's
  memory: the Instructor's injection is its own tuple, (instructor, injection, n), which `Role.look_mine` reads and
  `Role.injected` applies.
- **A service's waits are `Role.wait`; its looks are `Role.look`.** Nothing in `roles_exercise/` sleeps, polls, names
  a protocol or names a key, and the tier fails the build if it does (R25). The only pauses are the tier's own.
- **A Role's facts for a step are that step's tuples**, because the record is read back from memory at the end.
  Anything that must be in the record for every step is written per step.
- **Nothing that enters the record is floating point** (the circuit simulator rounds its one probability to parts in
  a million). `ts` and `step`-less timings are left out of the exercise record by `record.clean`.
- **The record is collected at each site for the memories that site holds** (a whole memory across a 4,800-baud link
  takes minutes).
- `--steps N` runs N of the 60 steps, with run 4's changes at the same fractions: for the slow link.
- `FROGNET_ROLES_SAY=1` makes each service say what each wait is for; a stalled run then names the tuple.
- **Do not edit `core/` or `proxy/` or `daemon/` while a run is going.** Every run starts new daemons, proxies and
  services, which import whatever is on disk at that moment: a four-run job edited under way is four runs of
  different code. (21 Nov: run 4 of a job was started on a setting module changed after run 3.)
- **MariaDB is not left running between commands in this sandbox.** Start it before each tier (`mysqladmin ping`, then
  `service mariadb start`), and clear the namespaces left by a run that was stopped.
- **A check that greps logs for a word must name whose line it is.** "refused" also appears in the proxy's own error
  lines for an unrelated 410; the frame's and the setting's lines begin `[CHANNEL-FRAME]` and `[CHANNEL-SETTING]`.

## `worldshepherd_acceptance.py`: WorldShepherd's acceptance study (25 Nov 2026)

The study Brandon Davis asked for: the memory replaced (the RAM host killed and an empty one started on the socket
the study holds), links split, two memories at once, the access-control negative controls through the real RAM API,
storage, and a 310 s case for the contract's whole `MAX_TTL_SECONDS`. Every SARA is its own process
(`ribbit/examples/worldshepherd/harness/acceptance_sara.py`) on its own `slowlink` relay, arriving from its own
address; what they are asked and answer are cells in a second memory the study never stops, by held reads. It
measures duplicate wins, lost tickets, how long calls were held and recovery percentiles, one JSONL row a case.
`ribbit/examples/worldshepherd/ACCEPTANCE.md` has the cases, the measured tables and what it found. Not in
`run_all.py`, for the same reason as the tier below. For it `slowlink.Relay` gained three things, all off unless
asked for: `source=` (the address the member arrives from), an assignable `target`, and `cut(waiting=True)` (a
split: a connection made while the link is down is held and goes through at `restore()`, where `cut()` closes it).

## `worldshepherd_slow_tier.py`: WorldShepherd SARA's ticket ledger, every SARA on its own link (24 Nov 2026)

`lisp_slow_tier.py`'s shape for another conversion: every store unmodified, the network between the parts simulated
with `slowlink.py`. Each SARA is a process with a relay of its own to the app's RAM host (`worldshepherd-ram`)
(`ribbit/examples/worldshepherd`); the driver is that example's `harness/race.py`. It runs `RibbitClaimStore` and
Brandon's `PostgresClaimStore` on the memory (`ticket_sql.py`), and needs no PostgreSQL. With `WS_PG_DSN` set it also
runs his store on that PostgreSQL, each SARA's connections through a relay of its own: the control. It is not in
`run_all.py`: it needs a checkout of Sara_pro's connector branch and `fastapi`, which this tree does not carry, and
it names each thing that is missing before it runs.

- **The race's own instruction and results are on a second, unshaped session.** What a SARA's link carried is the
  store's traffic and nothing else.
- **The mixed deployment's claims a second are the slowest SARA's.** Every SARA claims every ticket; the run ends
  when the last one has.
- **PostgreSQL's `max_connections` (100 by default) bounds SARAs x claims at once** for the control, which opens
  a connection per call. 8 x 8 fits. More is a stock failure, and would be reported as one.
- **PostgreSQL is not left running between commands in this sandbox** (as MariaDB is not): `service postgresql start`.

## `brownfield_insertion_tier.py`: two ordinary subnets behind two nodes (12 Dec 2026)

John, 12 Dec 2026: "a pair of standard TCP subnets whose egresses feed into FrogNet nodes that are bridged to each
other, and I want to be sure that the hosts on one subnet can route to the hosts on the other subnet through the
FrogNet." "For now, we will just trap the port 80 traffic, but I will want to extend that to all ports."

- The nodes are `wire_between_machines_tier`'s machines, unchanged (`W.bring_up`, `W.the_merge`, `start_wire`). The
  sites are the served /24 of two of them. An ordinary host is a namespace with one address, a default route to the
  node's .1, and no FrogNet code: this file's `--origin` (a plain HTTP server on 80 and 8081) and `--client`.
- The trap is the node's own rule for its LAN (`etc/setup_iptables`: nat PREROUTING, `-i <LAN> -d 10.0.0.0/8
  --dport 80 -j REDIRECT`). `wire_between_machines_tier` adds only the OUTPUT rules; this tier adds the LAN one.
- "Through the FrogNet" is judged from three things, not from the answer alone: the node's trap counter rose, a
  counting rule in its FORWARD chain saw no port-80 packet, and the origin saw the request come from its own node.
- FIRST RUN, 12 Dec 2026, topo_pair, tcp: every port-80 request across was answered 503 (the ingress proxy dialed
  the destination host's own port 9009). Since then the proxy sends to the node of the destination's subnet with the
  Remote IP and Remote Port in the sealed message, and every other LAN port is trapped too (`AI_READ_FIRST.md`,
  "Brownfield"). Do not make the tier pass by running a daemon on a host.
- CURRENT RUN, 12 Dec 2026, topo_pair, tcp: 38 PASS, 0 FAIL. Port 80 across, both ways, every pair, with the origin
  seeing its own node and no port-80 packet forwarded raw; a 4,096-byte POST and a 300,000-byte answer by SHA-256;
  the shape of a request learned at both ends (five requests of one shape: the first whole, four as the template's
  values, none refused); port 8081 (no Role names it) and its 300,000-byte answer; a device's own protocols on
  5020/5021/5022 (this file's `--device` and `--talk`), 2 connections of 100 messages each, every answer compared
  byte for byte, with the bytes written and the bytes handed to the framed connection read from each node's own
  "ended" line: JSON messages 19,499 -> 6,581 (34%), XML 27,289 -> 5,814 (21%), binary record 16,000 -> 3,629 (23%);
  answers 52%, 48%, 48%. Those sizes are before the frame's own compression and sealing.
- The tier is not in `run_all.py` yet.

- **`--router yes` (the default): a device on the first site's LAN with a subnet below it** ([AN_ATTACHED_SUBNET_V1]; John,
  12 Dec 2026: "ip r r 192.143.133.0/24 dev eth0 via 10.101.101.35 is the right thing. Is there some way to tell what,
  if any, DNS or subnet is on an attached device?" and "The device attached to the FrogNet must be the egress
  device, which means that it must be a resolver. If it was depending on the upstream for that, then the whole thing
  goes FrogNet."). The node runs real dnsmasq with a node's options; the device takes .35 from it by DHCP (udhcpc),
  runs its own dnsmasq for 192.143.133.0/24, and its two hosts take leases from IT. Three ways: routed with its own
  resolver, routed with a resolver that forwards to the node, and NAT. The node's tool, `core/attached_subnet.py`,
  is run on the node. Run of 12 Dec 2026: 8 of 8 of these checks pass. Routed: the tool finds the resolver, says
  whose names it serves, learns 192.143.133.0/24 from packets arriving from the device's hardware address, runs the
  route, and the node and the LAN's hosts then reach the hosts below. NAT: the device answers no DNS from above and
  shows no subnet; the tool calls it an ordinary host and makes no route.
- Measured in that run and not judged: a host on the OTHER node's subnet does not reach the subnet below the device.
  The other nodes are told of a node's own /24 only. Carrying an attached subnet to them is discovery's work and is
  not done here. `core/attached_subnet.py` is not called by the node's merge or by its DHCP hook yet: the tier calls it.

## `day_fragment_tier.py`: fragmentation and retransmission at a border, for John Day (16 Dec 2026)

An experiment, not a gate: `run_all.py` does not run it. A sender and a receiving handler
(`day_fragment_handler.py`) are the two ends of one `core.channel_frame.Link` and exchange one Role's messages on
it. A `configure` message in the stream changes the policy, the numbering and the sizes and starts a new flow.
Fragments carry real bytes; the handler draws loss per fragment from a seed, files what survives from the wire's
sequence number alone, trims overlaps, and checks each message against the sender's SHA-256.

- Read `DAY-FRAGMENT-RESULTS.md` for what was asked and what was measured, and `DAY-FRAGMENT-DRIVING-GUIDE.md` for
  the settings, the plan-file format (named runs and sweeps) and the CSV columns.
- One plan, one CSV: `day_fragment_runs.json` (the seven first runs), `day_fragment_loss_sweep.json`,
  `day_fragment_sequence.json`, each with its recorded CSV in `results/`.
- The loss draw is keyed by seed, message, fragment and attempt. A change to the sender must leave the seven first
  runs' counts as recorded; rerun them and compare the CSV (every column but `carrier_seconds`).
- The sender's window slides from the oldest message not yet through. A window that only counts messages in flight
  lets more flow be outstanding than it says, and the sequence runs then fail for the wrong reason.
- Loss is the handler's, applied to experimental fragments. The TCP under the channel frame is carriage. The
  acknowledgement is per fragment, exact and never lost.

