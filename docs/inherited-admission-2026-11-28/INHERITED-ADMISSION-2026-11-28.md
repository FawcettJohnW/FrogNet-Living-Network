# Inherited admission: one invitation brings every connected node into the region

28 November 2026. Branch `inherited-admission-20261128`, build `fdf-2026-11-28-r55`.

## The ruling

John Fawcett, 28 November 2026:

- "The invitation can be inherited. If a node on a LAN successfully joins another node on a LAN and the second node
  has a connection to the system ram, that invitation can be inherited. This is probably a per ram setting."
- "Only one machine on a LAN is required to have an original invitation. More generically, if you connect to another
  machine that has a network RAM, then you inherit that invitation."
- "If a machine joins the net and gets a route, then splits, it has no wg tunnel of its own. This is probably wrong."

So a node is never in a region by a route through its neighbour. Every node holds its own admission. What it
inherits is the asking.

## The words used here

- **Region**: a set of machines that share one RAM manager, reached only inside a WireGuard tunnel to the region
  host's hub. **Member**: a machine in a region. Its **admission** is its WireGuard key at the hub, its edge address
  (10.253.X.Y) and the region's site key.
- **Invitation**: one line (`fdfinv1.…`) that `fdf-invite NAME` prints on the region host. Until this change it was
  the only way a FrogNet node got an admission.
- **Connected**: on one link. A node holds a DHCP lease on the /24 another node serves, or the other way round.
- **Held read**: a program waiting at a node's `api.php` for a tuple to be written; the write makes it run.

## What was built

| | |
|---|---|
| `/opt/fdf/bin/fdf-inherit`, `fdf-inherit.service` | new, on every node. In a region it offers; in none it asks the nodes it is connected to |
| `/opt/fdf/bin/fdf-identity` (r5) | a member asks for another machine's own public key (`--pubkey KEY --vouched-by MEMBER --row`); the region reads its RAM's setting; the same name and key asked again gets the same edge |
| `deliverables/header.sh` (the node installer, `fdf-install-<arch>.run`) | with no argument on a node in no region it lays `/opt/fdf` and joins nothing |
| `frognet_install.sh` (r30) | runs the node installer on every install, invited or not |
| `/opt/fdf/bin/fdf-join` | a stray second copy of a unit's text stopped the script before it started `fdf-facts` and `fdf-client`; removed |

The exchange, each step a tuple in the member's own `api.php`, each written only by its owner:

1. The member writes `(inherit, offer, <its name>)`.
2. The node, holding a read on that offer, makes its key (the private half stays on the node) and writes
   `(inherit, want, <its guid>)`: its name, the /24 it serves, its address on the link, its public key.
3. The member checks that the node is on a link with it, installs a route to the node's /24 (metric 23, removed in
   step 6), and asks the region for that key through the existing `fdf-identity` tuples in the region's RAM.
4. The region host checks its RAM's setting `(inherit, setting, <area>)`, admits the key, and answers with the edge
   address and the site key sealed to the node's public key.
5. The member writes that as `(inherit, admitted, <guid>)`. The node, holding a read on it, opens the site key with
   its private key and runs `fdf-region-join`, as an invited node does. Its own tunnel comes up through the member.
6. The node takes its want back and starts offering. The node behind it does the same with it.

Nothing polls. A step that cannot be done says what it waits for and is done on that event: a neighbour's offer
being written, the member reaching its RAM manager, the setting being written, the node's proxy starting, a merge
ending.

## Where it ran

Docker containers on one x86-64 machine, each a debootstrapped Ubuntu 24.04 with systemd and a real install:
`frognet_install.sh --from-repo`, then a reboot. A machine joined to another node's LAN has only that cable; it
takes its address from that node's DHCP and reaches the Internet through it. The region host is an eighth container
(`fdf-droplet-x86_64-…-r55.tgz`, `fdf-region-create rig 172.30.0.60`). There is no kernel WireGuard in this
workspace; every machine uses `wireguard-go`, which the installer chose.

    region host rg (172.30.0.60)
           |  the "Internet" (172.30.0.0/24)
     H3 ---+--- H1            H3 and H1 each have an uplink of their own
     |  \       | \
     H5  (H1 is also on H3's LAN)
     |          H2   H6       H2 and H6 are on H1's LAN
     H7         |
                H4            H4 is on H2's LAN; H7 is on H5's LAN

Not covered here: Raspberry Pi OS on aarch64 (the aarch64 installer was built and not run), a Wi-Fi link, kernel
WireGuard, a region of more than seven nodes.

## What was run, and what happened

"Full member" is `tools/check.sh`: for every node against every other node, it names it in `/etc/hosts`, has the same
SystemRam and ControlRam, has a route to its /24, pings its `.1` and `.2`, reads its echo through the proxy, sees it
alive among the region's members, writes its own tuple into the SystemRam, and a read it holds in the SystemRam ends
with every node's tuple.

| # | the run | result | check |
|---|---|---|---|
| 1 | Six nodes in no region. H4 alone invited (the farthest from the Internet, three hops) | all six in the region, each with its own key, edge and tunnel | 246 of 246 (`logs/check-region-1.txt`) |
| 2 | The cable between H1 and H3 pulled: H1 H2 H4 H6 on one side, H3 H5 on the other | every node stayed in the region on its own tunnel; H4 reached H5 in two hops through the hub. The graph was rebuilt within a second | reachability, names, routes, memory: all pass (`logs/check-region-2-split.txt`; the 6 lines that fail are the LAN-only capability check, replaced for regions in run 3) |
| 3 | Every machine powered off at once and on again; then H7, a fresh install of this branch with no invitation, on H5's LAN | the six rejoined with the admissions they held, nothing asked. H7 was refused while the setting said deny, and joined when it said allow | 336 of 336 on seven (`logs/check-region-3-seven.txt`) |
| 4 | **Acceptance, the final r55 files.** All seven left the region and forgot their keys; the region forgot its members. Every node ran `fdf-install-x86_64-fdf-2026-11-28-r55.run` with no argument. H7 alone was invited | all seven in the region 196 s after H7's join began | 336 of 336 (`logs/check-region-4-acceptance.txt`) |

Run 4 went H7 → H5 → H3 → H1 → H2 and H6 → H4, five hops, in both directions (H5 and H3 are *upstream* of the
member that vouched for them; H2, H6 and H4 are downstream). Each node's own log of it is
`logs/acceptance-h<N>-fdf-inherit.txt`; the region's is `logs/acceptance-rg-fdf-identity.txt`. H3's:

    15:35:24 10.73.73.29 offers now
    15:35:24 made this node's key for its admission: /opt/fdf/var/inherit.key (public +gTFDgDacozN)
    15:35:24 H5 (10.73.73.29) has a network RAM, region rig: asking it for this node's admission
    15:35:24 admitted on H5's word: region rig, edge 10.253.1.3; joining as an invited node does
    15:35:56 this node is in region rig
    15:35:56 H3 (10.73.73.1) is in region rig: it offers

The admission took under a second from the member's offer. The 32 s after it is `fdf-region-join` itself (the tunnel
daemon restarted into region mode, then its 15 s report), the same as for an invited node. So a hop costs 30 to 45 s.

The setting (run 3), H7's log and then the clock:

    NOT admitted by H5: rig's RAM does not admit a machine on a member's word (set deny by H4); it needs its own
    invitation (fdf-invite H7 on the region's machine), or `fdf-inherit setting allow`

`fdf-inherit setting allow` was run on H1, another member. H5, holding a read on the setting, asked again and H7 was
admitted. The setting is a permanent tuple: it was still `allow (set by H1)` after the region's RAM manager was
restarted for run 4.

## What the runs found, in this work

1. **`fdf-join` stopped before starting the member's services.** The first real join on r55 ended with
   `/opt/fdf/bin/fdf-join: line 83: [Unit]: command not found`, `join.env` written, and `fdf-client` and `fdf-facts`
   not started. Fixed (above).
2. **A member that had just joined could not vouch yet**, because its own tunnel was not up: the first attempt wrote
   the asker a refusal, `No route to host`. That is not the region's answer. Now the member writes nothing and asks
   again when its own session says the RAM manager is reached.
3. **A member whose proxy was not up when the service started never offered.** After the power-off in run 3 the
   service's first write to its own `api.php` was refused, and it waited for a merge, which a region node rarely
   runs. Now it also acts on the node's own word that its proxy has started.
4. **Wants left on a node from an earlier time it was a member** were answered when it became a member again. Now a
   node that starts to offer removes them; whoever wants admission asks the new offer.

## Found beside this work, not changed

- **Six LAN-only nodes powered on at once did not all converge.** Before any node was in a region, H4 knew three of
  the six nodes a quarter of an hour after the start. Its last merge found H3, H5 and H6 by the walk and dropped them: its
  probe of H3's `.2` failed because H3 had no route back to H4 yet (`logs/h4-coldstart-probe-fail.txt`,
  `PROBE_FAIL plane=.2 … reflect_verdict=None`). H3 learned of H4 seconds later, and nothing ran a merge on H4 again:
  H2, between them, changed nothing and so notified no one. This is the LAN-only walk, which a region node does not
  run; once the nodes were in the region all of them knew all of them.
- **`frognet-proxy` gave up at boot on two of seven nodes after the power-off.** MariaDB was still recovering; the
  proxy exited five times in five seconds and systemd stopped starting it (`StartLimitBurst=5`, `RestartSec=1`, no
  `After=mariadb.service` in `frognet-proxy.service`). Started by hand here.
- **After the split, H5's capability tuple was gone from the ControlRam** (`[WRITER_GONE_V1] 10.75.75.1's permanent
  socket closed: removed 28`) and was not written again. In a region the election reads capability from the region's
  facts, where all seven were present, so nothing depended on it here.

## The gates

- `python3 -m discovery.run_discovery_oracles`: 87 pass, 0 regression. `test_inherited_admission_oracle.py` is new:
  who a node asks, whom a member vouches for and where the route goes, the setting, the same key twice, another key.
- `simulation/run_all.py`, the whole simulator, on this two-core workspace: 34 tiers pass and 4 do not, none in code
  this change touches (no file of the proxy, the daemon, the core or discovery's engine changed; the tunnel daemon's `region.py` only in its
  build tag). The four are in
  `opt/frognet_semantic/simulation/SIM_STATUS.md` with their outputs in `logs/`.
- The node installer's 626 files were compared with the files on H3 after run 4: 624 identical; `opt/fdf/BUILD` (its
  build time) and `fdf-app.service` (rewritten by `fdf-join`) differ.

## Tools

`tools/`: `mknode.sh` (a clean machine with its own uplink), `mkclient.sh` (a clean machine whose only cable is into
a node's LAN), `cable.sh`, `reboot-cabled.sh`, `check.sh` and `member.py` (the full-member check), `relay.py` and
`dnsrelay.py` (this workspace's way out; a real network needs neither).
