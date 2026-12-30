# Every test

Generated on 30 December 2026 (`python3 docs/features/mkfeatures.py`): 468 tests written for this system. "refuses" marks a test that
also checks something that must not happen: a refusal, a control that must fail, or damaged input (289 of them). The suites
of the systems converted, which are other people's, are run as well and are listed with each conversion in
[the record](../opt/frognet_semantic/ribbit/examples/README.md). How to run the simulator is [SIMULATOR.md](SIMULATOR.md).

## `opt/fdf/src/fdf-source/fdf/hub`

| test | what it checks | |
|---|---|---|
| [hub_oracle.py](../opt/fdf/src/fdf-source/fdf/hub/hub_oracle.py) | oracle for fdf-hub's decisions against a fake kernel. | refuses |
| [netns-graph-test.sh](../opt/fdf/src/fdf-source/fdf/hub/netns-graph-test.sh) | PLAN-RAM-DISCOVERY §6 for REAL on one box: the RAM manager + fdf-hub in `hub` (the "Internet" is a veth bridge 10.77.0.0/24); two sites z (10.3.3.0/24) and a (10.7.7.0/24) with real uplinks (default route toward the hub's address, pinged by fdf-facts); a child | refuses |
| [netns-hub-test.sh](../opt/fdf/src/fdf-source/fdf/hub/netns-hub-test.sh) | PLAN-FROGNET-ON-FDF Stage 1 test (1.4) and the Stage 2 wg_config, for REAL, on one Linux box: three network namespaces on a veth "Internet" (10.77.0.0/24), the RAM manager + fdf-hub in `hub`, two members n1 (10.1.1.0/24) and n2 (10.2.2.0/24) each with its fdf- | refuses |

## `opt/fdf/src/fdf-source/fdf/lib/python`

| test | what it checks | |
|---|---|---|
| [fdf_graph_oracle.py](../opt/fdf/src/fdf-source/fdf/lib/python/fdf_graph_oracle.py) | PLAN-RAM-DISCOVERY §6: the graph's answers for the agreed topologies, exact. | refuses |

## `opt/fdf/src/fdf-source/fdf/www/openeoc`

| test | what it checks | |
|---|---|---|
| [test_openeoc_pages.py](../opt/fdf/src/fdf-source/fdf/www/openeoc/test_openeoc_pages.py) | the app's RAM, as a member of the Role reads it: on a session under the Role's channel (post A's secret) | refuses |
| [test_rules.mjs](../opt/fdf/src/fdf-source/fdf/www/openeoc/test_rules.mjs) | OpenEOC's own cases (b6745f49: domain/mission-summary.spec.ts and shared/export/ics213-pdf.spec.ts's field mapping) against rules.js, translated only where this app's cells differ: an entry is a log row {id, bag}, statuses are the app's own (urgent is flagged) | refuses |

## `opt/fdf/src/fdf-source/rinab/kart`

| test | what it checks | |
|---|---|---|
| [test_owned_cells.py](../opt/fdf/src/fdf-source/rinab/kart/test_owned_cells.py) | reader holds on (t, k, *) after the newest id; writer closes; what does the hold return, and how fast? | refuses |

## `opt/fdf/src/fdf-source/rinab/kart/android/test`

| test | what it checks | |
|---|---|---|
| [phone-test.sh](../opt/fdf/src/fdf-source/rinab/kart/android/test/phone-test.sh) | [SHOTS_DIR] -- the Android game, tested with no phone: a kart memory (fdf-ram), the kart service, a dedicated game-serving machine (kart_host.py) and Python players (red, 1 robot; blue) on this machine, then  1. | refuses |

## `opt/fdf/src/fdf-source/rinab/kart/android/test/robo`

| test | what it checks | |
|---|---|---|
| [androidx-test.sh](../opt/fdf/src/fdf-source/rinab/kart/android/test/robo/androidx-test.sh) | OUT.jar ANDROID_ALL.jar ERROR_PRONE_ANNOTATIONS.jar  Robolectric 4.11.1 runs on androidx.test's monitor 1.6.1 and Espresso's idling resource 3.5.1, which are on Google's Maven only, and this build cannot reach Google's Maven. |  |

## `opt/fdf/src/fdf-source/rinab/kart/android/test/robo/src/test/java/net/frognet/kart`

| test | what it checks | |
|---|---|---|
| [PhoneTest.java](../opt/fdf/src/fdf-source/rinab/kart/android/test/robo/src/test/java/net/frognet/kart/PhoneTest.java) |  | refuses |

## `opt/fdf/src/fdf-source/rinab/tests`

| test | what it checks | |
|---|---|---|
| [bench_codec.cpp](../opt/fdf/src/fdf-source/rinab/tests/bench_codec.cpp) | where a read's time goes in the semantic message cache, with no network and no region: a client engine and a server engine wired in one process, the server's answer a DAF `resolve` of N members (the shape bench_discovery reads), one member's facts changed betw |  |
| [bench_discovery.cpp](../opt/fdf/src/fdf-source/rinab/tests/bench_discovery.cpp) | who exists", measured side by side on ONE fdf-ram: FDF the existing FD&F discovery: a machine says `node` (its liveness) and `announce`s its facts (op=rina); readers list `participants`; a watcher registers `watch_participants` and holds `wait` on its input sp | refuses |
| [body_plan_exact.cpp](../opt/fdf/src/fdf-source/rinab/tests/body_plan_exact.cpp) | proof: a request body rendered from the per-template skeleton is byte-identical to rebuild_json + dumps_ascii, for field orders with nesting, the rows list, a field given twice, and conflicting paths. |  |
| [client_coalesce.cpp](../opt/fdf/src/fdf-source/rinab/tests/client_coalesce.cpp) | proof: K threads of ONE session make the same held read at once (so all are in flight together), then a second session writes. |  |
| [coalesce_held.cpp](../opt/fdf/src/fdf-source/rinab/tests/coalesce_held.cpp) | proof with requests that overlap for certain: K sessions each issue the SAME held read (op=read ... |  |
| [daf_information.cpp](../opt/fdf/src/fdf-source/rinab/tests/daf_information.cpp) | milestone 4 of the plan: sections E (the RIB Daemon: subscriptions, working sets, distribution, START) and F (name-space management). | refuses |
| [daf_membership.cpp](../opt/fdf/src/fdf-source/rinab/tests/daf_membership.cpp) | milestone 3 of the plan: sections C (enrollment, partitions) and D (Application-Entities, connections, flows), and B's flow to a whatevercast name. | refuses |
| [daf_names.cpp](../opt/fdf/src/fdf-source/rinab/tests/daf_names.cpp) | milestone 2 of the plan: sections A (application naming), B (whatevercast names) and H (the check point). | refuses |
| [daf_reach.cpp](../opt/fdf/src/fdf-source/rinab/tests/daf_reach.cpp) | milestone 5 of the plan: sections G (the DIF Allocator, across two RAM hosts) and I (requests without enrollment). | refuses |
| [eexist_oracle.sh](../opt/fdf/src/fdf-source/rinab/tests/eexist_oracle.sh) | two members announce the same served /24: the second is REFUSED (EEXIST, the holder named), says so once and WAITS on the region (alive, no retry loop, no exit); when the first leaves, the second joins on that event. | refuses |
| [elect_test.cpp](../opt/fdf/src/fdf-source/rinab/tests/elect_test.cpp) | the election's rule on synthetic records (the sandbox's namespaces all share one kernel, so they cannot differ in capability). |  |
| [heldtest.cpp](../opt/fdf/src/fdf-source/rinab/tests/heldtest.cpp) | include <cstdio> include "fdf_region_client.hpp |  |
| [hub_oracle.py](../opt/fdf/src/fdf-source/rinab/tests/hub_oracle.py) | oracle for fdf-hub's decisions against a fake kernel. | refuses |
| [identical_writes.cpp](../opt/fdf/src/fdf-source/rinab/tests/identical_writes.cpp) | identical writes from different sessions, in flight together: every caller is answered ok, and the memory holds exactly the value written, once. |  |
| [inl.cpp](../opt/fdf/src/fdf-source/rinab/tests/inl.cpp) | include <cstdio> include "fdf_region_client.hpp |  |
| [long_leaf_exact.cpp](../opt/fdf/src/fdf-source/rinab/tests/long_leaf_exact.cpp) | the type semtpl::leaf_type gives every string, printed one per line. |  |
| [map_prefix.cpp](../opt/fdf/src/fdf-source/rinab/tests/map_prefix.cpp) | proof: a prefix registers with a locator set under the DIF's site key, is answered by map_request and map_list, a wrong key is refused, a raw write is not a mapping, and a session-bound mapping is gone when the session ends (and a watcher is told). | refuses |
| [map_removal_persists.cpp](../opt/fdf/src/fdf-source/rinab/tests/map_removal_persists.cpp) | a mapping that was removed stays removed across a RAM host restart. | refuses |
| [mapown_oracle.sh](../opt/fdf/src/fdf-source/rinab/tests/mapown_oracle.sh) | two live clients register the same EID with own:true: the second is REFUSED with the holder named; when the first leaves, the second's periodic assertion (FDF_ASSERT_SEC) registers it within seconds. | refuses |
| [net_config_test.cpp](../opt/fdf/src/fdf-source/rinab/tests/net_config_test.cpp) | net_config_test RINA_RAM_HOST:PORT EXPECT_REACH EXPECT_MAP --   over FNW1, as every member speaks: (pond, config, net) is there with the expected reach and map; a member's write of it is refused; a member's remove of it removes nothing; an ordinary pond cell i | refuses |
| [order_race.cpp](../opt/fdf/src/fdf-source/rinab/tests/order_race.cpp) | can a reader that follows `after` miss a write for good? | refuses |
| [peek.cpp](../opt/fdf/src/fdf-source/rinab/tests/peek.cpp) | peek VARIABLE -- every cell of rina/<VARIABLE> in the region: id, instance, bag (a debugging aid; op=rina peek) include <cstdio> include "fdf_region_client.hpp |  |
| [plumb.cpp](../opt/fdf/src/fdf-source/rinab/tests/plumb.cpp) | step 0: op=rina reaches the region, and each session is told its own id. |  |
| [prime_dedupe.cpp](../opt/fdf/src/fdf-source/rinab/tests/prime_dedupe.cpp) | IN OUT --  one exemplar per TEMPLATE, keyed exactly as the engines key a template (method + semtpl::canonical_semantic_key). |  |
| [reach_alias_test.py](../opt/fdf/src/fdf-source/rinab/tests/reach_alias_test.py) |  | refuses |
| [rmem_probe.cpp](../opt/fdf/src/fdf-source/rinab/tests/rmem_probe.cpp) | rmem-probe PROC / FID/PROC --  a debugging aid: a program's input space (events numbered, the oldest segment still kept, gone?) or a flow direction (contiguous taken count, credit published, gone?), as the region holds them include <cstdio> include <cstring> i |  |
| [seen_race.cpp](../opt/fdf/src/fdf-source/rinab/tests/seen_race.cpp) | does the RAM host answer one session with another session's result? |  |
| [shape_key_exact.cpp](../opt/fdf/src/fdf-source/rinab/tests/shape_key_exact.cpp) | proof: bodies with the same shape (keys and structure, values elided) have the same template key, for every body shape the library writes, with values of every kind the library puts in them; and bodies of different shapes get different shapes. |  |
| [test_exact_extract.cpp](../opt/fdf/src/fdf-source/rinab/tests/test_exact_extract.cpp) | the structural check against the probe it replaces. | refuses |
| [transport_conformance.cpp](../opt/fdf/src/fdf-source/rinab/tests/transport_conformance.cpp) | T2: a transport answers every definition in src/transport.hpp. |  |
| [write_rate.cpp](../opt/fdf/src/fdf-source/rinab/tests/write_rate.cpp) | W writer sessions x N new cells each, one variable per writer, no reader. |  |

## `opt/fdf/src/fdf-source/rinab/tools`

| test | what it checks | |
|---|---|---|
| [chat-check.sh](../opt/fdf/src/fdf-source/rinab/tools/chat-check.sh) | each message its sender's own cell (chat, msg, <from>.<ms>), and a page reading the room -- that family -- all through the shared space, with no service. |  |
| [coalesce-check.sh](../opt/fdf/src/fdf-source/rinab/tools/coalesce-check.sh) | the host needs a file for the region's Permanent records; a fresh one per run unless given |  |
| [daf-check.sh](../opt/fdf/src/fdf-source/rinab/tools/daf-check.sh) | [TEST ...] --  the DAF model's tests against a fresh build/fdf-ram: each test program runs phase 1, the host is killed with SIGKILL and restarted on the same region and DAF files, then phase 2. |  |
| [dashboard-check.sh](../opt/fdf/src/fdf-source/rinab/tools/dashboard-check.sh) | the FD&F dashboard's server side, as a browser uses it: the page is served; getParticipants.php returns the participants; waitParticipants.php?gen=0 is HELD until the set changes and then returns it. |  |
| [discovery-check.sh](../opt/fdf/src/fdf-source/rinab/tools/discovery-check.sh) | three machines announce; the participants query lists them; one leaves. |  |
| [kart-check.sh](../opt/fdf/src/fdf-source/rinab/tools/kart-check.sh) | Shared memory creating and managing games, across machines. | refuses |
| [loop-test.sh](../opt/fdf/src/fdf-source/rinab/tools/loop-test.sh) | the host needs a file for the region's Permanent records; a fresh one per run unless given |  |
| [map-oracle-check.sh](../opt/fdf/src/fdf-source/rinab/tools/map-oracle-check.sh) | LISPERS_LISP_DIR --  the mapping region's answers against the incumbent's. | refuses |
| [map-region-check.sh](../opt/fdf/src/fdf-source/rinab/tools/map-region-check.sh) | LISP's mapping semantics in a region, over the session. | refuses |
| [map-removal-check.sh](../opt/fdf/src/fdf-source/rinab/tools/map-removal-check.sh) | a removed mapping stays removed across a RAM host restart, and a session-bound mapping held at an UNCLEAN stop is not restored (tests/map_removal_persists.cpp). |  |
| [mapwait-check.sh](../opt/fdf/src/fdf-source/rinab/tools/mapwait-check.sh) | a member waiting on the mapping learns the RAM manager moved, with no timer: the RAM manager starts at 127.0.0.2 (registering itself); a watcher waits (rina-lisp map-wait); the RAM manager is killed and restarted at 127.0.0.3, registering itself again. |  |
| [memory-order-check.sh](../opt/fdf/src/fdf-source/rinab/tools/memory-order-check.sh) | [WRITERS] [WRITES] -- three properties of the RAM host, against a fresh build/fdf-ram:  a reader following `after` never skips a cell, on one variable and on a whole service (tests/order_race.cpp; WRITERS sessions x WRITES new cells each)  a region request is  | refuses |
| [move-check.sh](../opt/fdf/src/fdf-source/rinab/tools/move-check.sh) | the RAM manager moves; every machine finds it again through the mapping, by itself. |  |
| [netns-admit-kt-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-admit-kt-test.sh) |  | refuses |
| [netns-c-behind-ab-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-c-behind-ab-test.sh) |  | refuses |
| [netns-egress-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-egress-test.sh) | the graph test's network (tools/netns-graph-test.sh: y on z's closed LAN, z and a each with a WireGuard tunnel to the hub on the RAM manager's machine, routes and names from the region) with a WAN on each site's leg to the hub: a namespace holding tools/l2dela | refuses |
| [netns-enroll-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-enroll-test.sh) |  | refuses |
| [netns-graph-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-graph-test.sh) | PLAN-RAM-DISCOVERY §6 for REAL on one box: the RAM manager + fdf-hub in `hub` (the "Internet" is a veth bridge 10.77.0.0/24); two sites z (10.3.3.0/24) and a (10.7.7.0/24) with real uplinks (default route toward the hub's address, pinged by fdf-facts); a child | refuses |
| [netns-hub-addr-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-hub-addr-test.sh) |  | refuses |
| [netns-hub-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-hub-test.sh) | PLAN-FROGNET-ON-FDF Stage 1 test (1.4) and the Stage 2 wg_config, for REAL, on one Linux box: three network namespaces on a veth "Internet" (10.77.0.0/24), the RAM manager + fdf-hub in `hub`, two members n1 (10.1.1.0/24) and n2 (10.2.2.0/24) each with its fdf- | refuses |
| [netns-invisible-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-invisible-test.sh) | the region as it is now built, on one box, with the REAL tunnel daemon on the members: the RAM manager listens only on the hub's tunnel address, a member is admitted by invitation before it ever speaks, and from the "Internet" the hub shows one UDP port that a | refuses |
| [netns-join-kt-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-join-kt-test.sh) |  | refuses |
| [netns-lan-only-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-lan-only-test.sh) | LAN-only FrogNet: two nodes on one LAN, NO RAM manager anywhere, no broker, no WireGuard. |  |
| [netns-latency-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-latency-test.sh) | netns-graph-test.sh --  PLAN-RAM-DISCOVERY §6 for REAL on one box: the RAM manager + fdf-hub in `hub` (the "Internet" is a veth bridge 10.77.0.0/24); two sites z (10.3.3.0/24) and a (10.7.7.0/24) with real uplinks (default route toward the hub's address, pinge | refuses |
| [netns-leaf-tunnel-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-leaf-tunnel-test.sh) | TRANSITION-ANDROID §6's first experiment, in namespaces, with the real programs: fdf-ram + fdf-hub (wireguard-go, the userspace WireGuard that wireguard-android's GoBackend embeds) + the hub's own fdf-client on "hub"; the Kotlin member as a leaf on "kt", takin | refuses |
| [netns-member-death-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-member-death-test.sh) | the Kotlin member's liveness, measured the way rinab/tools/netns-latency-test.sh measures fdf-client's, side by side with fdf-client in the same topology: (1) clean death: the member's process killed (-9); its sockets close -> first event on a watcher (fdf-eve |  |
| [netns-org-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-org-test.sh) |  | refuses |
| [netns-placement-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-placement-test.sh) | the member uses the address it already has. |  |
| [netns-ponds-daemon-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-ponds-daemon-test.sh) | PLAN-PONDS §4 with the REAL tunnel daemon (r19's region loop): one node in two ponds, the forward one switched in place. |  |
| [netns-public-wifi-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-public-wifi-test.sh) |  | refuses |
| [netns-reach-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-reach-test.sh) | a node reaching a pond it is a PARTICIPANT in, as that pond's (pond, config, net) allows, with a 1:1 alias for what collides with its own network. | refuses |
| [netns-region-loop-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-region-loop-test.sh) | the REAL tunnel daemon's region loop (run_region_loop: world read, bringup, applier, publish, elections) on z and a, in network namespaces, against the real RAM manager and fdf-hub. | refuses |
| [netns-regions-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-regions-test.sh) |  | refuses |
| [netns-scale-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-scale-test.sh) | experiment S (experiments/day-claims/EXPERIMENTS.md): S subnets crossing E egress points, memory arm (the FD&F region), on the REAL tunnel daemon. | refuses |
| [netns-space-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-space-test.sh) |  | refuses |
| [netns-spaces-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-spaces-test.sh) |  |  |
| [netns-system-space-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-system-space-test.sh) |  | refuses |
| [netns-targets-test.sh](../opt/fdf/src/fdf-source/rinab/tools/netns-targets-test.sh) |  | refuses |
| [region-file-check.sh](../opt/fdf/src/fdf-source/rinab/tools/region-file-check.sh) | a DIF's policy survives kill -9 of the host; an IPCP (re-asserted, not Permanent) does not. |  |
| [rule-check.sh](../opt/fdf/src/fdf-source/rinab/tools/rule-check.sh) | completely hands off, by RULE (John, 2026-10-07: option B; experiments/ DESIGN-MR-RULE.md): a machine is given ONLY the area's name. |  |
| [selfreg-check.sh](../opt/fdf/src/fdf-source/rinab/tools/selfreg-check.sh) | the RAM manager registers its own LISP mapping when it listens, and again after it moves. |  |
| [test_app_rename.py](../opt/fdf/src/fdf-source/rinab/tools/test_app_rename.py) |  | refuses |
| [test_fdf_app.py](../opt/fdf/src/fdf-source/rinab/tools/test_fdf_app.py) | fdf-app as the design has it (the doc "FrogNet SystemRam, FrogNetHost Admin and App Services -- Design", 2026-11-04, sections 5, 7 and 9) and the roles on api.php (, 2026-11-07), with four machines a, b, c, d, each with its own fdf-app serve and its own .1 (12 | refuses |
| [test_fdf_setup_ui.py](../opt/fdf/src/fdf-source/rinab/tools/test_fdf_setup_ui.py) |  | refuses |
| [test_frognet_host.py](../opt/fdf/src/fdf-source/rinab/tools/test_frognet_host.py) | the FrogNetHost Admin against two real role hosts: two api.php (this tree's var/www/html, each on its own MariaDB database) on port 80 of two loopback addresses, as databasehost-control and the SystemRam, named by a hosts file the test rewrites. | refuses |
| [test_reconnect.py](../opt/fdf/src/fdf-source/rinab/tools/test_reconnect.py) | what happens to a machine that comes back to a Role. | refuses |
| [test_region_migrate.sh](../opt/fdf/src/fdf-source/rinab/tools/test_region_migrate.sh) |  | refuses |

## `opt/fdf/src/frognet-android/communicator-test`

| test | what it checks | |
|---|---|---|
| [SecretQrTest.java](../opt/fdf/src/frognet-android/communicator-test/SecretQrTest.java) |  | refuses |
| [test_android_core.py](../opt/fdf/src/frognet-android/communicator-test/test_android_core.py) | COMMS_BUILD COMMS_ROOT CORE_CLASSES MEDIA_DIR OUT_DIR |  |
| [test_android_frame.py](../opt/fdf/src/frognet-android/communicator-test/test_android_frame.py) | RIBBIT_CPP JVM_CLASSES -- the phone's frame (core/ChannelFrame.java) against the C++ library. | refuses |
| [test_android_secure.py](../opt/fdf/src/frognet-android/communicator-test/test_android_secure.py) | BUILD COMMS JVM TESTMEDIA -- the Android Communicator's core under the protocol layer's frame. | refuses |
| [test_app_cycle.py](../opt/fdf/src/frognet-android/communicator-test/test_app_cycle.py) | COMMS_BUILD COMMS_ROOT CLASSPATH ROBO_DEPS --  runs AppCycleTest (the app's CommunicatorActivity under Robolectric) against two comms-ram and a comms-media, the Role sealed, playing "Home" (the Python Communicator, its planes under the frame): Home calls the p | refuses |
| [test_app_flow.py](../opt/fdf/src/frognet-android/communicator-test/test_app_flow.py) | COMMS_BUILD COMMS_ROOT CLASSPATH -- runs AppFlowTest (the app's MainActivity under Robolectric) against a live comms-ram + comms-media, playing "Home" (the Python Communicator): Home waits for the phone in the lobby, calls it, sends video + a 440 Hz tone and a | refuses |

## `opt/fdf/src/frognet-android/communicator-test/robo`

| test | what it checks | |
|---|---|---|
| [AppCycleTest.java](../opt/fdf/src/frognet-android/communicator-test/robo/AppCycleTest.java) | AppCycleTest --  the app's own CommunicatorActivity (Robolectric, SDK 33) in sealed calls with "Home" (the Python Communicator, test_app_cycle.py) through a live comms-media, two comms-ram. | refuses |
| [AppFlowTest.java](../opt/fdf/src/frognet-android/communicator-test/robo/AppFlowTest.java) | AppFlowTest -- the app's own CommunicatorActivity, run on the Android framework's code (Robolectric, SDK 33), against a live comms-ram + comms-media and a Python participant "Home" (test_app_flow.py drives Home). | refuses |

## `opt/fdf/src/frognet-android/tools`

| test | what it checks | |
|---|---|---|
| [netns-fdftun-test.sh](../opt/fdf/src/frognet-android/tools/netns-fdftun-test.sh) | fdf-tun alone, against three plain WireGuard hubs whose LANs ALL serve 10.7.7.0/24, and which ALL gave the phone 10.252.0.1: the forward pond (F), and islands A and B reached at once through 1:1 aliases. | refuses |
| [netns-leaf-tunnel-test.sh](../opt/fdf/src/frognet-android/tools/netns-leaf-tunnel-test.sh) | a leaf (the Kotlin member, as the Linux leaf, the Windows bridge and the phone all run it) joins a region by its invitation alone, in namespaces, with the real programs: hub 198.18.0.1 fdf-hub --iface-only, fdf-ram on 10.253.253.254:8840 (inside the tunnel onl | refuses |
| [netns-member-death-test.sh](../opt/fdf/src/frognet-android/tools/netns-member-death-test.sh) | the Kotlin member's liveness, measured the way rinab/tools/netns-latency-test.sh measures fdf-client's, side by side with fdf-client in the same topology: (1) clean death: the member's process killed (-9); its sockets close -> first event on a watcher (fdf-eve |  |
| [netns-placement-test.sh](../opt/fdf/src/frognet-android/tools/netns-placement-test.sh) | the member uses the address it already has. |  |
| [netns-two-ponds-test.sh](../opt/fdf/src/frognet-android/tools/netns-two-ponds-test.sh) | PLAN-PONDS §4 for the member side (the phone's logic, fdf-member-kt `ponds`): pond A: fdf-ram + fdf-hub (hubA) + its fdf-client on "ha"; a leaf member mA (fdf-client) with its own tunnel pond B: the same on "hb"; a leaf member mB, which also posts the notice ( |  |

## `opt/fdf/src/frognet-ram-java/test`

| test | what it checks | |
|---|---|---|
| [EnrollTest.java](../opt/fdf/src/frognet-ram-java/test/EnrollTest.java) | Enroll on a JVM: the line there and back (the same text frogqr.js writes), and a lead's Sponsor on a loopback port: a member enrolls and gets the invitation the lead asked the door for, plus the card; a wrong password, a stranger and another app are refused wi | refuses |

## `opt/fdf/src/openeoc-app/test`

| test | what it checks | |
|---|---|---|
| [test_admin.py](../opt/fdf/src/openeoc-app/test/test_admin.py) |  | refuses |
| [test_admin_page.py](../opt/fdf/src/openeoc-app/test/test_admin_page.py) | window.SENT = []; window.SAVED = null; window.rtNative = { send(l) { SENT.push(JSON.parse(l)) }, saveFile(n, b) { SAVED = [n, b] } } |  |
| [test_app.py](../opt/fdf/src/openeoc-app/test/test_app.py) | rtDeliver(JSON.stringify({ev:'devices',peer:'Pat (Alpha)',name:'EOC Desk',answer:false,ram:'10.170.170.1:8800',media:'10.170.170.1:8994',saved:{}, cameras:[{value:'video=Integrated Camera',label:'Integrated Camera'}],mics:[{n:'0',label:'Microphone Array'},{n:' | refuses |
| [test_connect_page.py](../opt/fdf/src/openeoc-app/test/test_connect_page.py) | window.__sent = []; window.rtNative = { send: l => __sent.push(['send', JSON.parse(l)]), log() {}, scanTeam: () => __sent.push(['scan']), enroll: j => __sent.push(['enroll', JSON.parse(j)]), teamMembers() {}, teamHost() {}, teamPlace() {}, ensureHotspot: () => | refuses |
| [test_enroll_page.py](../opt/fdf/src/openeoc-app/test/test_enroll_page.py) | window.__sent = []; window.rtNative = { send: l => __sent.push(['send', JSON.parse(l)]), scanTeam: () => __sent.push(['scan']), enroll: j => __sent.push(['enroll', JSON.parse(j)]), teamMembers: () => __sent.push(['members']), addMember: (n, p) => __sent.push([ | refuses |
| [test_fema.py](../opt/fdf/src/openeoc-app/test/test_fema.py) |  |  |
| [test_frogqr.py](../opt/fdf/src/openeoc-app/test/test_frogqr.py) |  | refuses |
| [test_header_page.py](../opt/fdf/src/openeoc-app/test/test_header_page.py) |  |  |
| [test_kinds_page.py](../opt/fdf/src/openeoc-app/test/test_kinds_page.py) |  |  |
| [test_leads.py](../opt/fdf/src/openeoc-app/test/test_leads.py) | the EOC's Leads against r52's api.php and fdf-app, with the door from the tree (DOOR_PHP): the EOC app real (AppCore + its page, DevHost) adds a lead with roles; the lead creates its team at the door. | refuses |
| [test_no_mission.py](../opt/fdf/src/openeoc-app/test/test_no_mission.py) |  |  |
| [test_nogps_page.py](../opt/fdf/src/openeoc-app/test/test_nogps_page.py) |  |  |
| [test_team_host.py](../opt/fdf/src/openeoc-app/test/test_team_host.py) |  |  |

## `opt/frognet_semantic`

| test | what it checks | |
|---|---|---|
| [test_resp_same_decision_sim.py](../opt/frognet_semantic/test_resp_same_decision_sim.py) | does the SAME/DIFF DECISION survive a realistic wire? | refuses |

## `opt/frognet_semantic/agent_workload/tests`

| test | what it checks | |
|---|---|---|
| [__init__.py](../opt/frognet_semantic/agent_workload/tests/__init__.py) |  |  |
| [test_regions_collectives.py](../opt/frognet_semantic/agent_workload/tests/test_regions_collectives.py) | every collective Psychedelic serves, on FrogTorch regions, with no peer links. |  |
| [test_regions_ddp.py](../opt/frognet_semantic/agent_workload/tests/test_regions_ddp.py) | DDP training on FrogTorch regions: every rank must end with the same parameters. | refuses |

## `opt/frognet_semantic/core`

| test | what it checks | |
|---|---|---|
| [channel_test.py](../opt/frognet_semantic/core/channel_test.py) | the protocol layer's full test for a REAL network: what must happen, and what must not, with traffic running the whole time. | refuses |
| [homa_sim.py](../opt/frognet_semantic/core/homa_sim.py) | a Homa simulator: Homa's protocol in user space, over UDP, behind Homa's socket calls. | refuses |
| [test_a_session_ending_ends_its_own_holds_oracle.py](../opt/frognet_semantic/core/test_a_session_ending_ends_its_own_holds_oracle.py) |  |  |
| [test_a_switch_is_completed_where_it_is_read_oracle.py](../opt/frognet_semantic/core/test_a_switch_is_completed_where_it_is_read_oracle.py) | a switch of key or algorithm loses nothing and ends nothing, whichever end's own copy of the setting is ahead. |  |
| [test_adaptive_pool.py](../opt/frognet_semantic/core/test_adaptive_pool.py) | core/adaptive_pool.AdaptivePool. | refuses |
| [test_admin_signature.py](../opt/frognet_semantic/core/test_admin_signature.py) | what the administrator signs, on a node or in the admin tool, every member checks; and the public key a member keeps signs nothing. | refuses |
| [test_an_end_that_is_behind_oracle.py](../opt/frognet_semantic/core/test_an_end_that_is_behind_oracle.py) | core/channel_setting.py. |  |
| [test_capability_no_age_oracle.py](../opt/frognet_semantic/core/test_capability_no_age_oracle.py) |  | refuses |
| [test_channel_frame_lib.py](../opt/frognet_semantic/core/test_channel_frame_lib.py) | core/channel_frame_lib.Link (the frame done by libchannel_frame) against itself and against core/channel_frame.Link, on socket pairs. |  |
| [test_channel_frame_oracle.py](../opt/frognet_semantic/core/test_channel_frame_oracle.py) | what the channel frame, version 16, must do (John, 29 Nov 2026; docs/CHANNEL-FRAME-V16-RULINGS-20261129.md), checked between two ends on a real socket pair in one process. | refuses |
| [test_channel_setting_oracle.py](../opt/frognet_semantic/core/test_channel_setting_oracle.py) | The parts of a channel's setting that can be checked in one process: whose setting a memory's name says it is, a registered protocol's word, the two algorithms, and the setting proving itself (). | refuses |
| [test_codec_int64_oracle.py](../opt/frognet_semantic/core/test_codec_int64_oracle.py) | TYPE_INT must carry signed 64-bit values. | refuses |
| [test_crack.py](../opt/frognet_semantic/core/test_crack.py) | core/crack.py: every piece is rebuilt exactly; what each form costs on the wire, side by side with the same binary object written as ASCII (hex, base64) and templated as text. |  |
| [test_flight_oracle.py](../opt/frognet_semantic/core/test_flight_oracle.py) | core/flight.py held to what it says it records. |  |
| [test_flight_sh_oracle.sh](../opt/frognet_semantic/core/test_flight_sh_oracle.sh) |  | refuses |
| [test_flight_site_oracle.py](../opt/frognet_semantic/core/test_flight_site_oracle.py) | a FrogNet Python program is on the flight record without a line of its own, and nothing else on the machine is touched. | refuses |
| [test_held_fire_oracle.py](../opt/frognet_semantic/core/test_held_fire_oracle.py) | oracle, under the frame: a role host's daemon puts a held read's fire on the connection the holder's node opened; the holder's proxy hands it to the holder's socket. |  |
| [test_held_sockets_survive_the_merge_oracle.py](../opt/frognet_semantic/core/test_held_sockets_survive_the_merge_oracle.py) | The merge's wipe of /run/frognet, run as the script has it, on a directory made here: what a merge must leave, and what it must still remove. | refuses |
| [test_homa_carrier_oracle.py](../opt/frognet_semantic/core/test_homa_carrier_oracle.py) | which carrier a hop of the semantic wire runs on. | refuses |
| [test_homa_layout_oracle.py](../opt/frognet_semantic/core/test_homa_layout_oracle.py) | core/homa_socket.py's structs and constants are homa.h's. | refuses |
| [test_homa_liveness_oracle.py](../opt/frognet_semantic/core/test_homa_liveness_oracle.py) | a peer's liveness is a held read on its capability tuple. | refuses |
| [test_homa_liveness_ram_oracle.py](../opt/frognet_semantic/core/test_homa_liveness_ram_oracle.py) | core/homa_liveness on the REAL memory. | refuses |
| [test_homa_sim_oracle.py](../opt/frognet_semantic/core/test_homa_sim_oracle.py) | the Homa simulator (core/homa_sim.py) keeps Homa's rules. | refuses |
| [test_memory_host_keeps_newest_setting_oracle.py](../opt/frognet_semantic/core/test_memory_host_keeps_newest_setting_oracle.py) | oracle: a Role's Admin makes one write, and each machine that hosts a memory of the Role keeps its own cell there at the newest setting among the Role's memories. | refuses |
| [test_pace_oracle.py](../opt/frognet_semantic/core/test_pace_oracle.py) | core/pace.py: a sender's window toward one far end, from the times of its own calls. | refuses |
| [test_report_ends_with_its_process_oracle.py](../opt/frognet_semantic/core/test_report_ends_with_its_process_oracle.py) | oracle: at its first report a process removes the reports of THIS node's processes that are no longer running, and nothing else. | refuses |
| [test_secret_moves_forward_oracle.py](../opt/frognet_semantic/core/test_secret_moves_forward_oracle.py) | oracle. | refuses |
| [test_setting_not_written_from_behind_oracle.py](../opt/frognet_semantic/core/test_setting_not_written_from_behind_oracle.py) | oracle, and what `channel_admin.py show` says of steps and ignored settings. | refuses |
| [test_site_protocol.py](../opt/frognet_semantic/core/test_site_protocol.py) | the gate alone, with no network. | refuses |
| [test_transport_file_watch_oracle.py](../opt/frognet_semantic/core/test_transport_file_watch_oracle.py) | what the watcher does for each change to the node's transport file. | refuses |
| [test_turned_away_oracle.py](../opt/frognet_semantic/core/test_turned_away_oracle.py) | oracle. | refuses |
| [test_what_a_listener_sees.py](../opt/frognet_semantic/core/test_what_a_listener_sees.py) | one message, sent by several Roles on one connection between two machines. |  |

## `opt/frognet_semantic/daemon`

| test | what it checks | |
|---|---|---|
| [test_coalesce_per_peer_oracle.py](../opt/frognet_semantic/daemon/test_coalesce_per_peer_oracle.py) | test_coalesce_per_peer_oracle - . | refuses |
| [test_engine_error_reason_oracle.py](../opt/frognet_semantic/daemon/test_engine_error_reason_oracle.py) | test_engine_error_reason_oracle - . | refuses |
| [test_writer_gone_oracle.py](../opt/frognet_semantic/daemon/test_writer_gone_oracle.py) | the permanent socket closing is the machine leaving. | refuses |

## `opt/frognet_semantic/daemon/engine`

| test | what it checks | |
|---|---|---|
| [test_reply_nowhere_oracle.py](../opt/frognet_semantic/daemon/engine/test_reply_nowhere_oracle.py) |  | refuses |

## `opt/frognet_semantic/discovery`

| test | what it checks | |
|---|---|---|
| [dbhost_switch_sim.py](../opt/frognet_semantic/discovery/dbhost_switch_sim.py) | simulator: databasehost.frognet switchover from the region's facts, no store. | refuses |
| [test_alive_retry_oracle.py](../opt/frognet_semantic/discovery/test_alive_retry_oracle.py) | Oracle -  a transient :9009 miss must not reap a route. | refuses |
| [test_attached_onlink_oracle.py](../opt/frognet_semantic/discovery/test_attached_onlink_oracle.py) | regression. |  |
| [test_ballot_admissibility_oracle.py](../opt/frognet_semantic/discovery/test_ballot_admissibility_oracle.py) |  | refuses |
| [test_behind_relay_dot2_oracle.py](../opt/frognet_semantic/discovery/test_behind_relay_dot2_oracle.py) | a node BEHIND a seg-relay is found on .2 or not at all. | refuses |
| [test_blank_authname_oracle.py](../opt/frognet_semantic/discovery/test_blank_authname_oracle.py) | replays the sea5 2026-06-21 12:38 livelock. | refuses |
| [test_boot_gate_oracle.py](../opt/frognet_semantic/discovery/test_boot_gate_oracle.py) |  |  |
| [test_capability_no_age_oracle.py](../opt/frognet_semantic/discovery/test_capability_no_age_oracle.py) |  | refuses |
| [test_child_onlink_uplink_oracle.py](../opt/frognet_semantic/discovery/test_child_onlink_uplink_oracle.py) | a child routes the upstream mesh through its parent over an ON-LINK uplink gateway. | refuses |
| [test_clean_install_oracle.py](../opt/frognet_semantic/discovery/test_clean_install_oracle.py) | a CLEAN machine, installed, then merged, in the sim. | refuses |
| [test_conf_lib_oracle.py](../opt/frognet_semantic/discovery/test_conf_lib_oracle.py) |  |  |
| [test_data_cache_gen_oracle.py](../opt/frognet_semantic/discovery/test_data_cache_gen_oracle.py) |  | refuses |
| [test_databasehost_converge_oracle.py](../opt/frognet_semantic/discovery/test_databasehost_converge_oracle.py) | replays the sea3/sea5 2026-06-21 databasehost split. | refuses |
| [test_dbhost_ballot_freshness_oracle.py](../opt/frognet_semantic/discovery/test_dbhost_ballot_freshness_oracle.py) | test_dbhost_ballot_freshness_oracle - . | refuses |
| [test_dbhost_incumbency_oracle.py](../opt/frognet_semantic/discovery/test_dbhost_incumbency_oracle.py) | test_dbhost_incumbency_oracle - . | refuses |
| [test_dbhost_rank_malformed_oracle.py](../opt/frognet_semantic/discovery/test_dbhost_rank_malformed_oracle.py) |  | refuses |
| [test_dbhost_row_pick_oracle.py](../opt/frognet_semantic/discovery/test_dbhost_row_pick_oracle.py) |  | refuses |
| [test_dbhost_static_rank_oracle.py](../opt/frognet_semantic/discovery/test_dbhost_static_rank_oracle.py) | test_dbhost_static_rank_oracle - . | refuses |
| [test_descend_depth_oracle.py](../opt/frognet_semantic/discovery/test_descend_depth_oracle.py) | test_descend_depth_oracle — descend must crawl to a FIXPOINT, not stop at grandchildren. | refuses |
| [test_descend_oracle.py](../opt/frognet_semantic/discovery/test_descend_oracle.py) | test_descend_oracle - descend crawl proof, driven by the REAL sim topology (build_ny1), not hand-built fakes. |  |
| [test_direct_neighbors_oracle.py](../opt/frognet_semantic/discovery/test_direct_neighbors_oracle.py) | regression. | refuses |
| [test_elector_oracle.py](../opt/frognet_semantic/discovery/test_elector_oracle.py) | Gated wrapper - runs the post-merge databasehost elector proof. |  |
| [test_empty_array_template_oracle.py](../opt/frognet_semantic/discovery/test_empty_array_template_oracle.py) | an empty array is not a sample of a shape. | refuses |
| [test_fabric_integration.py](../opt/frognet_semantic/discovery/test_fabric_integration.py) | integrated whole-system check: 1. | refuses |
| [test_fastpath_existing_route_oracle.py](../opt/frognet_semantic/discovery/test_fastpath_existing_route_oracle.py) |  | refuses |
| [test_fixdefault_modeb.py](../opt/frognet_semantic/discovery/test_fixdefault_modeb.py) | test_fixdefault_modeb - structural proof of the newly-ported fixDefaultRoute paths that the oracle never exercises: the FORCED override and Mode B (mesh exit-host synthesis). | refuses |
| [test_fixdefault_oracle.py](../opt/frognet_semantic/discovery/test_fixdefault_oracle.py) | prove fixDefaultRoute reproduces the oracle's decision lines (purge keep, discover 1 candidate, compute metric 601, INSTALL skip already_exact, DECISION) and leaves the eth1 default unchanged. |  |
| [test_getfrognet_cache_oracle.sh](../opt/frognet_semantic/discovery/test_getfrognet_cache_oracle.sh) |  | refuses |
| [test_healthcheck_oracle.py](../opt/frognet_semantic/discovery/test_healthcheck_oracle.py) | + | refuses |
| [test_host_records_oracle.py](../opt/frognet_semantic/discovery/test_host_records_oracle.py) | test_host_records_oracle - /etc/hosts built from the DB record set is the FULL set, with NO route gate. | refuses |
| [test_host_reset_oracle.py](../opt/frognet_semantic/discovery/test_host_reset_oracle.py) | Gated wrapper - runs the hostReset reconcile proof across the real modules. |  |
| [test_hosts_authoritative_oracle.py](../opt/frognet_semantic/discovery/test_hosts_authoritative_oracle.py) | [HOSTS_AUTHORITATIVE_NAME_V1 / HOSTS_NAME_CHANGE_RUNAGAIN_V1] | refuses |
| [test_hosts_oracle.py](../opt/frognet_semantic/discovery/test_hosts_oracle.py) | full-merge proof. | refuses |
| [test_hosts_order_not_a_change_oracle.py](../opt/frognet_semantic/discovery/test_hosts_order_not_a_change_oracle.py) | the same hosts in another order are the same hosts. | refuses |
| [test_identity_preflight_oracle.py](../opt/frognet_semantic/discovery/test_identity_preflight_oracle.py) | decision table for the front-of-runMerge identity gate (discovery.identity_preflight.decide). | refuses |
| [test_inherited_admission_oracle.py](../opt/frognet_semantic/discovery/test_inherited_admission_oracle.py) | a node connected to a member is admitted on that member's word. | refuses |
| [test_kernel_oracle.py](../opt/frognet_semantic/discovery/test_kernel_oracle.py) | prove the FakeKernel `ip route` engine is faithful by replaying the EXACT mutation sequence from the uploaded merge log (the oracle) and asserting the resulting table equals the oracle's own readback at each checkpoint |  |
| [test_kernel_parity.py](../opt/frognet_semantic/discovery/test_kernel_parity.py) | test_kernel_parity - guard against the RealKernel-missing-a-method class of bug. | refuses |
| [test_lan_chain_oracle.py](../opt/frognet_semantic/discovery/test_lan_chain_oracle.py) | proves the simulator reproduces the Seattle LAN-chain "deep children don't learn their ancestors" scenario from the four runMerge logs, and that the base (return-path-blind) fabric does NOT reproduce it. |  |
| [test_leaf_src_oracle.py](../opt/frognet_semantic/discovery/test_leaf_src_oracle.py) | regression for the bug the fabric oracles missed: a leaf that reaches the mesh over a BORROWED discovery lease on another node's segment must originate from its own identity .1, not the lease. | refuses |
| [test_license_oracle.py](../opt/frognet_semantic/discovery/test_license_oracle.py) |  |  |
| [test_loop9009_hairpin_oracle.py](../opt/frognet_semantic/discovery/test_loop9009_hairpin_oracle.py) |  | refuses |
| [test_malformed_capability_guard_oracle.py](../opt/frognet_semantic/discovery/test_malformed_capability_guard_oracle.py) |  | refuses |
| [test_mapinterfaces_oracle.py](../opt/frognet_semantic/discovery/test_mapinterfaces_oracle.py) | prove mapInterfaces classify() against the setup_lillypad_v4 trace (oracle): the NY-1 box at setup time classifies to FROGNET_INTERFACES='eth0 eth1 frognet0', FROGNET_DEVS=eth0, DHCP=eth0, UPSTREAM_SEEDS=10.102.60.1, UPSTREAM_DEVIPS=eth1=192.168.1.245, TRANSIT |  |
| [test_merge_request_kept_oracle.py](../opt/frognet_semantic/discovery/test_merge_request_kept_oracle.py) | an event that asked for a merge gets a merge. | refuses |
| [test_multitunnel_failcache_oracle.py](../opt/frognet_semantic/discovery/test_multitunnel_failcache_oracle.py) | guards descend._probe_through's per-merge fail-cache KEY against the recurring tunnel-collapse regression. | refuses |
| [test_nameless_host_oracle.py](../opt/frognet_semantic/discovery/test_nameless_host_oracle.py) | replays the sea 2026-06-25 05:59 merge crash. | refuses |
| [test_neighbor_client_dot1_oracle.py](../opt/frognet_semantic/discovery/test_neighbor_client_dot1_oracle.py) |  | refuses |
| [test_not_frognet_skip_oracle.py](../opt/frognet_semantic/discovery/test_not_frognet_skip_oracle.py) |  | refuses |
| [test_ny2_alive_gate_oracle.py](../opt/frognet_semantic/discovery/test_ny2_alive_gate_oracle.py) | regression for the 10.28.28-on-eth0 black hole + oscillation folded in from John's 2026-06-07 Seattle5 runMerge. | refuses |
| [test_onsegment_gate_oracle.py](../opt/frognet_semantic/discovery/test_onsegment_gate_oracle.py) |  | refuses |
| [test_pingpong_return_ip_oracle.py](../opt/frognet_semantic/discovery/test_pingpong_return_ip_oracle.py) |  |  |
| [test_prewarm_pip_serial_oracle.py](../opt/frognet_semantic/discovery/test_prewarm_pip_serial_oracle.py) |  | refuses |
| [test_propagate_oracle.py](../opt/frognet_semantic/discovery/test_propagate_oracle.py) | prove the propagation layer against the oracle: A. |  |
| [test_propagate_reach_oracle.py](../opt/frognet_semantic/discovery/test_propagate_reach_oracle.py) |  | refuses |
| [test_prune_dest_extras_oracle.py](../opt/frognet_semantic/discovery/test_prune_dest_extras_oracle.py) |  | refuses |
| [test_prune_kernel_route_oracle.py](../opt/frognet_semantic/discovery/test_prune_kernel_route_oracle.py) |  |  |
| [test_real_backends.py](../opt/frognet_semantic/discovery/test_real_backends.py) | exercise the network-free parts of the Real backends: - echo CSV validation against the oracle's 8 echo CSVs (BABox empty rejected) - frognet_alive rtt parse - getHosts JSON parse - TunnelState file I/O against a fixture handshake_rtts.json + active/*.json, re | refuses |
| [test_reap_stale_winner_oracle.py](../opt/frognet_semantic/discovery/test_reap_stale_winner_oracle.py) |  | refuses |
| [test_record_walk_oracle.py](../opt/frognet_semantic/discovery/test_record_walk_oracle.py) | test_record_walk_oracle - the record-driven pass asks EVERY interface and never skips a dest that a route exists for. | refuses |
| [test_reflect_pinned_path_oracle.py](../opt/frognet_semantic/discovery/test_reflect_pinned_path_oracle.py) |  | refuses |
| [test_reflect_promote_vouch_oracle.py](../opt/frognet_semantic/discovery/test_reflect_promote_vouch_oracle.py) |  |  |
| [test_reflect_vouch_gate_oracle.py](../opt/frognet_semantic/discovery/test_reflect_vouch_gate_oracle.py) |  | refuses |
| [test_region_backends_oracle.py](../opt/frognet_semantic/discovery/test_region_backends_oracle.py) | test_region_backends_oracle -  the REAL merge engine (descend -> routes -> kernel) with the gather answered from the FD&F region's records instead of the echo/getHosts crawl. | refuses |
| [test_resolv_layout_oracle.py](../opt/frognet_semantic/discovery/test_resolv_layout_oracle.py) |  | refuses |
| [test_role_election_uncoupled_oracle.py](../opt/frognet_semantic/discovery/test_role_election_uncoupled_oracle.py) | every registered service's platform-selection callback runs at the end of every converged runMerge, and its line is committed. | refuses |
| [test_role_registry_lxmlfree_oracle.py](../opt/frognet_semantic/discovery/test_role_registry_lxmlfree_oracle.py) |  |  |
| [test_routes_oracle.py](../opt/frognet_semantic/discovery/test_routes_oracle.py) | prove the decision layer (route_matches / install_if_changed / sweep_probe_routes) reproduces the oracle's promote stage: the KEEP-vs-write decisions AND the final table, driven through Routes (which goes through RTMUT -> kernel), not by hand-applied mutations |  |
| [test_runagain_convergence_oracle.py](../opt/frognet_semantic/discovery/test_runagain_convergence_oracle.py) |  | refuses |
| [test_runagain_real_delta_oracle.py](../opt/frognet_semantic/discovery/test_runagain_real_delta_oracle.py) | oracle. | refuses |
| [test_runmerge_oracle.py](../opt/frognet_semantic/discovery/test_runmerge_oracle.py) | top-level proof: a full runMerge pass over the NY-1 oracle topology reproduces the converge_decision line AND both artifacts. | refuses |
| [test_safeboot_oracle.py](../opt/frognet_semantic/discovery/test_safeboot_oracle.py) |  |  |
| [test_seattle5_reflect_oracle.py](../opt/frognet_semantic/discovery/test_seattle5_reflect_oracle.py) | models the REAL Seattle5 node from the July-09 logs so the simulator finally EXERCISES descend._probe_through's reflect path (the code that shipped untested all day and had to be debugged on hardware). | refuses |
| [test_seattle6_oracle.py](../opt/frognet_semantic/discovery/test_seattle6_oracle.py) | Seattle6 real-hardware scenarios as regression-suite members. | refuses |
| [test_service_election_oracle.py](../opt/frognet_semantic/discovery/test_service_election_oracle.py) | Gated wrapper - runs the service-host-selection proof (control + data + off-mesh install_databasehost candidates + dnsmasq HUP) as part of the discovery regression suite, so the paradigm stays proven on every gate run. | refuses |
| [test_service_handlers_static_oracle.py](../opt/frognet_semantic/discovery/test_service_handlers_static_oracle.py) | test_service_handlers_static_oracle — . |  |
| [test_service_host_consistency_oracle.py](../opt/frognet_semantic/discovery/test_service_host_consistency_oracle.py) | [NO_DBHOST_FLOOR_V1 / NO_REACHABILITY_CULL_V1] | refuses |
| [test_shipped_paths_oracle.py](../opt/frognet_semantic/discovery/test_shipped_paths_oracle.py) |  |  |
| [test_snapshot_struct.py](../opt/frognet_semantic/discovery/test_snapshot_struct.py) | STRUCTURAL proofs (no oracle artifact in the log): emit_routes_snapshot route classifier, snapshot payload shape, and the commit_only no-op contract (table unchanged with empty observations). |  |
| [test_sync_on_route_mutation_oracle.py](../opt/frognet_semantic/discovery/test_sync_on_route_mutation_oracle.py) |  | refuses |
| [test_transit_from_winners_oracle.py](../opt/frognet_semantic/discovery/test_transit_from_winners_oracle.py) |  |  |
| [test_tunnel_kernel_immediate_oracle.py](../opt/frognet_semantic/discovery/test_tunnel_kernel_immediate_oracle.py) | a merge must REBUILD tunnel reachability from the kernel, never ASSUME the tunnel daemon's cached state file is present. | refuses |
| [test_tunnel_peer_dot2_oracle.py](../opt/frognet_semantic/discovery/test_tunnel_peer_dot2_oracle.py) | a tunnel peer is measured on .2 and nowhere else. |  |
| [test_upstream_lease_dot1_oracle.py](../opt/frognet_semantic/discovery/test_upstream_lease_dot1_oracle.py) |  | refuses |
| [test_verify_route_oracle.py](../opt/frognet_semantic/discovery/test_verify_route_oracle.py) | regression. | refuses |
| [test_vouch_route_oracle.py](../opt/frognet_semantic/discovery/test_vouch_route_oracle.py) | regression. | refuses |
| [test_vouch_ts_gate_oracle.py](../opt/frognet_semantic/discovery/test_vouch_ts_gate_oracle.py) | John's rule 2026-07-06: the tuple has a timestamp; USING it is the consumer's responsibility. | refuses |
| [test_walk_oracle.py](../opt/frognet_semantic/discovery/test_walk_oracle.py) | end-to-end proof of the candidate-generation + promote + sweep chain. | refuses |
| [test_walk_pingpong_gate_oracle.py](../opt/frognet_semantic/discovery/test_walk_pingpong_gate_oracle.py) | (walk, ALL kinds) |  |
| [test_wave_parallel_equivalence_oracle.py](../opt/frognet_semantic/discovery/test_wave_parallel_equivalence_oracle.py) |  | refuses |
| [test_winner_hysteresis_nexthop_oracle.py](../opt/frognet_semantic/discovery/test_winner_hysteresis_nexthop_oracle.py) |  | refuses |
| [test_winner_via_hysteresis_oracle.py](../opt/frognet_semantic/discovery/test_winner_via_hysteresis_oracle.py) | via-level + 50% bar | refuses |

## `opt/frognet_semantic/discovery/sim`

| test | what it checks | |
|---|---|---|
| [boot_gate_check.py](../opt/frognet_semantic/discovery/sim/boot_gate_check.py) | proves the frognet-discovered boot gate's unit graph and its merge wiring from the ACTUAL files: the gate service blocks on the discovered sentinel; the target requires+orders-after the gate service; consumers (gps; the dashboard unit is gone, T5) order after  | refuses |
| [conf_lib_check.py](../opt/frognet_semantic/discovery/sim/conf_lib_check.py) | the conf library exists and honours its contract. |  |
| [databasehost_convergence_check.py](../opt/frognet_semantic/discovery/sim/databasehost_convergence_check.py) | every host must elect the SAME databasehost. | refuses |
| [elector_check.py](../opt/frognet_semantic/discovery/sim/elector_check.py) | proves the post-merge databasehost elector's two gates and its change/HUP idempotency, using the REAL elect_once decision from frognet_dbhost_elector.py. | refuses |
| [host_reset_check.py](../opt/frognet_semantic/discovery/sim/host_reset_check.py) | proves hostReset is the one reconcile path (memory, not messages) across the REAL modules: core.frognet_host_reset (host_reset_all and HostResetWatcher), core.role_publish (RolePublishReconcile -> publish_all) and the shipped role handler's advertise (core.dat | refuses |
| [kernel_check.py](../opt/frognet_semantic/discovery/sim/kernel_check.py) | Kernel Route OK" bring-up tool. |  |
| [license_check.py](../opt/frognet_semantic/discovery/sim/license_check.py) | every source file carries the GPL-2.0-only notice, and the repository carries the license itself. | refuses |
| [malformed_capability_guard_check.py](../opt/frognet_semantic/discovery/sim/malformed_capability_guard_check.py) | one corrupt peer blob must not zero a role. | refuses |
| [multi_merge_thrash_check.py](../opt/frognet_semantic/discovery/sim/multi_merge_thrash_check.py) | does the via fix actually stop the loop across merges? | refuses |
| [random_reconnect_check.py](../opt/frognet_semantic/discovery/sim/random_reconnect_check.py) | Convergence under random reconnection, driving the REAL discovery engine (discovery.discovery.Discovery + discovery.routes.Routes + disc.promote), not a Python model of it. |  |
| [role_registry_lxmlfree_check.py](../opt/frognet_semantic/discovery/sim/role_registry_lxmlfree_check.py) | proves role election does NOT depend on lxml. |  |
| [safeboot_check.py](../opt/frognet_semantic/discovery/sim/safeboot_check.py) | proves the boot-time databasehost neutralizer: a stale remote becomes localhost, the name is added if absent, co-located names and other entries survive, it is idempotent, AND the converge path (apply_to_etc_hosts) drops the localhost placeholder BY NAME so it | refuses |
| [service_election_check.py](../opt/frognet_semantic/discovery/sim/service_election_check.py) | proves the service-host selection paradigm that sets a well-known .frognet name from candidate capability on the CONTROL host | refuses |
| [shipped_paths_check.py](../opt/frognet_semantic/discovery/sim/shipped_paths_check.py) |  | refuses |

## `opt/frognet_semantic/internet_tunnels_v3`

| test | what it checks | |
|---|---|---|
| [test_region_oracle.py](../opt/frognet_semantic/internet_tunnels_v3/test_region_oracle.py) | oracle: this node's side of the region, with controls. | refuses |

## `opt/frognet_semantic/internet_tunnels_v3/tests`

| test | what it checks | |
|---|---|---|
| [__init__.py](../opt/frognet_semantic/internet_tunnels_v3/tests/__init__.py) |  |  |
| [graph_apply_oracle.py](../opt/frognet_semantic/internet_tunnels_v3/tests/graph_apply_oracle.py) | PLAN-RAM-DISCOVERY §6 cases 4-5 and the admission/failure contracts, against a fake world. | refuses |

## `opt/frognet_semantic/proxy`

| test | what it checks | |
|---|---|---|
| [test_channel_sets.py](../opt/frognet_semantic/proxy/test_channel_sets.py) | UNIT tests for the driver-private socket-set allocator. | refuses |
| [test_connect_retire_oracle.py](../opt/frognet_semantic/proxy/test_connect_retire_oracle.py) | test_connect_retire_oracle -  under . | refuses |
| [test_dialed_destination_oracle.py](../opt/frognet_semantic/proxy/test_dialed_destination_oracle.py) |  |  |
| [test_fanout_wire_order_oracle.py](../opt/frognet_semantic/proxy/test_fanout_wire_order_oracle.py) |  |  |
| [test_ham_accept_encoding_oracle.py](../opt/frognet_semantic/proxy/test_ham_accept_encoding_oracle.py) | Oracle - a terminal external (HAM) fetch must negotiate content-encoding with the origin. | refuses |
| [test_homa_ordering_oracle.py](../opt/frognet_semantic/proxy/test_homa_ordering_oracle.py) |  | refuses |
| [test_instance_references_oracle.py](../opt/frognet_semantic/proxy/test_instance_references_oracle.py) | on the Python proxy and daemon |  |
| [test_no_fallback_oracle.py](../opt/frognet_semantic/proxy/test_no_fallback_oracle.py) |  | refuses |
| [test_no_import_guard_oracle.py](../opt/frognet_semantic/proxy/test_no_import_guard_oracle.py) | Tier 2 gate. | refuses |
| [test_op_selects_template_oracle.py](../opt/frognet_semantic/proxy/test_op_selects_template_oracle.py) |  |  |
| [test_per_peer_window_oracle.py](../opt/frognet_semantic/proxy/test_per_peer_window_oracle.py) | the proxy's requests in flight to each peer's daemon. | refuses |
| [test_reply_order_oracle.py](../opt/frognet_semantic/proxy/test_reply_order_oracle.py) | what a session's reader does with replies, in order. |  |
| [test_resp_same_reference_oracle.py](../opt/frognet_semantic/proxy/test_resp_same_reference_oracle.py) |  |  |
| [test_serve_before_publish_oracle.py](../opt/frognet_semantic/proxy/test_serve_before_publish_oracle.py) |  |  |
| [test_tuple_key_oracle.py](../opt/frognet_semantic/proxy/test_tuple_key_oracle.py) |  | refuses |
| [test_worker_liveness_oracle.py](../opt/frognet_semantic/proxy/test_worker_liveness_oracle.py) | Tier 0 gate. | refuses |

## `opt/frognet_semantic/proxy/cache`

| test | what it checks | |
|---|---|---|
| [test_semcache_proxy_efficiency_oracle.py](../opt/frognet_semantic/proxy/cache/test_semcache_proxy_efficiency_oracle.py) | [SEMCACHE_PROXY_LZ4_V1 / SEMCACHE_PROXY_LRU_V1] oracle. |  |

## `opt/frognet_semantic/ribbit/cpp/tests`

| test | what it checks | |
|---|---|---|
| [audit_memory.cpp](../opt/frognet_semantic/ribbit/cpp/tests/audit_memory.cpp) | audit of ram_memory.hpp, 11-12 Dec 2026: three stress tests, one a finding. |  |
| [bagtext_check.cpp](../opt/frognet_semantic/ribbit/cpp/tests/bagtext_check.cpp) | bagtext_check --  ribbit::stored_bag(text) is, byte for byte, the wire's own form of the same value, semtpl::dumps_ascii(semcodec::json_loads(text), false): for texts as writers send them (spaced as Python's json.dumps does, compact, raw UTF-8, escaped, every  |  |
| [bench_semcodec.cpp](../opt/frognet_semantic/ribbit/cpp/tests/bench_semcodec.cpp) | S2 performance: ns per operation for the semantic codec, single thread, in memory. |  |
| [bench_semcodec_python.py](../opt/frognet_semantic/ribbit/cpp/tests/bench_semcodec_python.py) | S2 performance, Python side: the operations of tests/bench_semcodec.cpp on John's core/codec.py. |  |
| [bench_semtpl.cpp](../opt/frognet_semantic/ribbit/cpp/tests/bench_semtpl.cpp) | bench_semtpl: S3 C++ learn / extract / rebuild on one reply, N rounds; median / p90 microseconds. |  |
| [bench_semtpl.py](../opt/frognet_semantic/ribbit/cpp/tests/bench_semtpl.py) |  |  |
| [bench_semwire.cpp](../opt/frognet_semantic/ribbit/cpp/tests/bench_semwire.cpp) | S1 performance: ns per operation for semwire encode and parse, single thread, in memory (no socket, no copy out). |  |
| [bench_semwire_python.py](../opt/frognet_semantic/ribbit/cpp/tests/bench_semwire_python.py) | S1 performance, Python side: the operations of tests/bench_semwire.cpp on John's core/semcache_wire.py. |  |
| [bench_snapshot.cpp](../opt/frognet_semantic/ribbit/cpp/tests/bench_snapshot.cpp) | include "ebr.hpp" include <algorithm> include <atomic> include <chrono> include <iomanip> include <iostream> include <memory> include <vector> |  |
| [ebr_stress.cpp](../opt/frognet_semantic/ribbit/cpp/tests/ebr_stress.cpp) | many threads, each new: guard, read a slot's object, replace it, retire the old one. |  |
| [fnwp_driver.cpp](../opt/frognet_semantic/ribbit/cpp/tests/fnwp_driver.cpp) | fnwp_driver: S4a request building, one command per stdin line (canonical value form of tools/semcodec_driver.cpp). |  |
| [fnwp_server_driver.cpp](../opt/frognet_semantic/ribbit/cpp/tests/fnwp_server_driver.cpp) | fnwp_server_driver: S5a, one command per stdin line (canonical value form of tools/semcodec_driver.cpp). |  |
| [gen_pyuni_s3.py](../opt/frognet_semantic/ribbit/cpp/tests/gen_pyuni_s3.py) |  |  |
| [gen_pyuni_tables.py](../opt/frognet_semantic/ribbit/cpp/tests/gen_pyuni_tables.py) | Generate include/pyuni_tables.hpp: the code points Python's int() treats as whitespace (str.isspace) and as decimal digits (unicodedata.decimal), from the running interpreter's Unicode database. |  |
| [lf_ebr_bench.cpp](../opt/frognet_semantic/ribbit/cpp/tests/lf_ebr_bench.cpp) | the RAM host's reclaimer under load: T threads, each takes a guard, reads a shared pointer, and one time in 64 replaces it and retires the old one. |  |
| [measure_frame_cpp_against_python.py](../opt/frognet_semantic/ribbit/cpp/tests/measure_frame_cpp_against_python.py) | the v16 frame in C++ (libchannel_frame, called from Python through python/channel_codec.py, as a daemon would call it) against the nodes' Python frame (core/channel_frame.py's Link). |  |
| [measure_session_fairness.cpp](../opt/frognet_semantic/ribbit/cpp/tests/measure_session_fairness.cpp) | what the sessions with little to do get from the RAM host while one session has a great deal queued. |  |
| [ramrows_driver.cpp](../opt/frognet_semantic/ribbit/cpp/tests/ramrows_driver.cpp) | ramrows_driver -- one JSON op per stdin line: {"op":"check","ref":TEXT,"new":TEXT}. |  |
| [semcodec_driver.cpp](../opt/frognet_semantic/ribbit/cpp/tests/semcodec_driver.cpp) | semcodec oracle driver: one command per stdin line, one answer per stdout line (see tools/test_semcodec_oracle.py for the commands and the canonical value form). |  |
| [semcodec_mutants.sh](../opt/frognet_semantic/ribbit/cpp/tests/semcodec_mutants.sh) |  | refuses |
| [semtpl_driver.cpp](../opt/frognet_semantic/ribbit/cpp/tests/semtpl_driver.cpp) | semtpl oracle driver: one command per stdin line, one answer per stdout line. | refuses |
| [semtpl_mutants.sh](../opt/frognet_semantic/ribbit/cpp/tests/semtpl_mutants.sh) |  | refuses |
| [semwire_driver.cpp](../opt/frognet_semantic/ribbit/cpp/tests/semwire_driver.cpp) | semwire oracle driver: one request per stdin line, one answer per stdout line (see tools/test_semwire_oracle.py). |  |
| [semwire_mutants.sh](../opt/frognet_semantic/ribbit/cpp/tests/semwire_mutants.sh) |  | refuses |
| [shaped_relay.py](../opt/frognet_semantic/ribbit/cpp/tests/shaped_relay.py) | a shaped TCP wire between a client and a RAM server, for the data-plane tests. |  |
| [test_capabilities.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_capabilities.cpp) | include "ribbit_pp.hpp" include <chrono> include <condition_variable> include <cmath> include <cstdio> include <mutex> include <thread> include <unistd.h> | refuses |
| [test_cellwire.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_cellwire.cpp) | writes encoded on several threads at once; at the "memory" each chain (a writer's writes of a family) is its own job, run on a pool of four, every chain at the same time. | refuses |
| [test_channel_frame_oracle.py](../opt/frognet_semantic/ribbit/cpp/tests/test_channel_frame_oracle.py) | the C++ frame (src/channel_frame.cpp, through python/channel_codec.py) against the nodes' own, core/channel_frame.py's Link, on real sockets: version 16 (docs/CHANNEL-FRAME-V16-RULINGS-20261129.md). | refuses |
| [test_ebr_stress.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_ebr_stress.cpp) | include "ebr.hpp" include <atomic> include <cstdint> include <iostream> include <thread> include <vector> |  |
| [test_family_hooks.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_family_hooks.cpp) | oracle: readers of families, each on its own thread with one wake word, reading by position while writers write in parallel with no order between them. | refuses |
| [test_fanin_data.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_fanin_data.cpp) | test_fanin_data:  several large payloads fanned in at once, over a shaped wire. |  |
| [test_fnwp_e2e.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_fnwp_e2e.cpp) | test_fnwp_e2e: the C++ FNWP client engine against the C++ FNWP server engine, the RAM op being ram_server.cpp's own api() (compiled in). | refuses |
| [test_fnwp_oracle.py](../opt/frognet_semantic/ribbit/cpp/tests/test_fnwp_oracle.py) |  |  |
| [test_fnwp_reply_oracle.py](../opt/frognet_semantic/ribbit/cpp/tests/test_fnwp_reply_oracle.py) |  |  |
| [test_fnwp_server_oracle.py](../opt/frognet_semantic/ribbit/cpp/tests/test_fnwp_server_oracle.py) |  |  |
| [test_held_read_object.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_held_read_object.cpp) | oracle: a held read that is an object hooked to a family (ramm::HeldRead, Memory::hold), in both kinds the platform supports. | refuses |
| [test_lf_primitives.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_lf_primitives.cpp) | the in-process lock-free primitives (lf/primitives.hpp) under real contention, one check per promise each makes. | refuses |
| [test_lockfree_snapshot.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_lockfree_snapshot.cpp) | include <atomic> include <iostream> |  |
| [test_ram_memory.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_ram_memory.cpp) | oracle for ribbit_cpp/ram_memory.hpp. |  |
| [test_ramrows.py](../opt/frognet_semantic/ribbit/cpp/tests/test_ramrows.py) | The spec's shape: the address set, and per address its bag's object structure (keys in order, nesting); arrays and scalars are leaves. |  |
| [test_ribbit_pp.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_ribbit_pp.cpp) | API++  through real sessions: one process holds the memory and answers other sessions on a port; every participant here is its own session to it, as on separate machines. | refuses |
| [test_row_scan_bound.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_row_scan_bound.cpp) | test_row_scan_bound:  a held read that falls back to the rows (its "after" is further back than the write window reaches) must not report a write while missing an earlier one that landed on a row the walk had already passed. | refuses |
| [test_rowcodec.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_rowcodec.cpp) | rows through the encoder and decoder must come out the same rows: the same ids, times, coordinates, and bags equal as JSON. |  |
| [test_rows_forward.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_rows_forward.cpp) | oracle. | refuses |
| [test_sealed_stream.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_sealed_stream.cpp) | one socket under the frame, as a byte stream. | refuses |
| [test_semcodec_oracle.py](../opt/frognet_semantic/ribbit/cpp/tests/test_semcodec_oracle.py) | S2 oracle: C++ include/semcodec.hpp against John's core/codec.py (SemanticCodec, WIRE_VERSION 5), imported and run. | refuses |
| [test_semtpl_oracle.py](../opt/frognet_semantic/ribbit/cpp/tests/test_semtpl_oracle.py) | First declined case _coerce_atomic_array / the top-level branch would hit for one array value, else None. | refuses |
| [test_semwire_oracle.py](../opt/frognet_semantic/ribbit/cpp/tests/test_semwire_oracle.py) | S1 oracle: C++ include/semwire.hpp against John's core/semcache_wire.py, imported and run. | refuses |
| [test_session_tcp.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_session_tcp.cpp) | test_session_tcp: frogram::Session (fnwp::ClientEngine inside) against ram_server.cpp (fnwp::ServerEngine inside its socket loop) over real TCP on loopback, the server in this process so its own api() is the ground truth. |  |
| [test_window_wire.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_window_wire.cpp) | A client engine and a server engine on one in-process wire: an MQTT-like writer fills a moving window of cells (msg.<box>/<n mod W>), interleaved with latest-value cells (retain/<topic>, set and cleared) and a second family. |  |
| [test_write_window.cpp](../opt/frognet_semantic/ribbit/cpp/tests/test_write_window.cpp) | test_write_window:  a held read ("everything written past id X") must return exactly the rows whose current id is past X -- inside the window, beyond it (lapped: the rows answer), and while writers race it -- and no reader following its own "after" may ever mi | refuses |

## `opt/frognet_semantic/ribbit/cpp/tools`

| test | what it checks | |
|---|---|---|
| [flight_check.sh](../opt/frognet_semantic/ribbit/cpp/tools/flight_check.sh) |  |  |

## `opt/frognet_semantic/ribbit/defaults/api/tests`

| test | what it checks | |
|---|---|---|
| [named_ram.cpp](../opt/frognet_semantic/ribbit/defaults/api/tests/named_ram.cpp) | a RAM host for the default API's tests: any vendor id, no operations of its own. |  |
| [test_tuples.py](../opt/frognet_semantic/ribbit/defaults/api/tests/test_tuples.py) | PORT -- the default API (frognet_tuples over libtuples) against a real RAM host (named-ram tuples). | refuses |

## `opt/frognet_semantic/ribbit/examples/chat/tests`

| test | what it checks | |
|---|---|---|
| [test_chat.py](../opt/frognet_semantic/ribbit/examples/chat/tests/test_chat.py) | PORT -- the chat client library from Python (ctypes, client/chat.py) against a real chat-ram. | refuses |
| [test_chat_client.cpp](../opt/frognet_semantic/ribbit/examples/chat/tests/test_chat_client.cpp) | PORT -- chat::Client against a real chat-ram on 127.0.0.1:PORT. |  |

## `opt/frognet_semantic/ribbit/examples/communicator/tests`

| test | what it checks | |
|---|---|---|
| [test_audio.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_audio.cpp) | test_audio < mixer vectors -- the C++ mixer against fnphone_pa.py's own Mixer (tools/gen_mixer.py): every pulled block byte for byte, and every damage counter. |  |
| [test_bearer.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_bearer.cpp) | test_bearer < vectors -- the C++ bearer against fnav.py's own Bearer.sample (tools/gen_bearer.py): the same rung after every sample, through clean running, drops, bursts, slow frame rates, audio sheds and backlogs. |  |
| [test_bottom.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_bottom.cpp) | test_bottom -- : under a narrow uplink the sender's picture gets SMALLER instead of disappearing ("video is not gone; it is smaller"), and when the wire opens again it grows back and climbs. | refuses |
| [test_call.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_call.cpp) | test_call -- two participants through a real media server. |  |
| [test_call_audio.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_call_audio.cpp) | test_call_audio -- audio and video together through comms-media. | refuses |
| [test_channel.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_channel.cpp) | test_channel --  planes under the protocol layer's frame. | refuses |
| [test_edges.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_edges.cpp) | test_edges -- every send size, encoded from a source picture and decoded: the rightmost and bottom pixels must continue the picture. | refuses |
| [test_feed_view.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_feed_view.cpp) | test_feed_view RAM_PORT FEED_NAME -- requirement 1 from a viewer's seat: the unattended feed is in the lobby as "*<name>", its call is offered, the viewer joins it and receives the picture. |  |
| [test_frame.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_frame.cpp) | test_frame < vectors -- the C++ frame layer against fnav.py's own packing (tools/gen_frames.py). | refuses |
| [test_fullrange.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_fullrange.cpp) | test_fullrange WHITE.avi BLACK.avi -- : MJPEG in the full-range yuvj422p format (what a USB webcam such as the eMeet C950 delivers) arrives at the encoder as limited-range yuv420p: white at luma 235, black at 16. |  |
| [test_jitter.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_jitter.cpp) | test_jitter -- : the jitter setting also delays what a participant RECEIVES. |  |
| [test_live.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_live.cpp) | test_live VIDEO -- : a live input hands the sender its NEWEST frame. |  |
| [test_media_fan.py](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_media_fan.py) | FNAV_DIR MEDIA_BIN -- comms-media step 1, driven by clients that speak fnav.py's own wire (fnav.pack_typed / send_frame / recv_frame): sessions, audio fan, keyframe anchoring, segmented delivery, teardown. |  |
| [test_media_link.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_media_link.cpp) | test_media_link -- requirement 3 from the MEASURED link: a 720p upload; one viewer reads freely, one reads only ~40 KB/s (~320 kb/s). | refuses |
| [test_media_rates.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_media_rates.cpp) | test_media_rates -- decision 2 end to end: one 1280x720 VP8 upload, three viewers with different download caps. | refuses |
| [test_plane.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_plane.cpp) | test_plane FNAV_DIR -- the C++ data plane against fnav.py's own send_frame/recv_frame over real TCP. |  |
| [test_resample.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_resample.cpp) | test_resample -- the device <-> wire resampler: a 440 Hz tone keeps its pitch and its duration from 44.1 kHz (the eMeet C950's microphone) to the 16 kHz wire, and from the wire to 44.1 and 48 kHz speakers. |  |
| [test_ring.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_ring.cpp) | test_ring RAM_PORT --   on a real comms-ram: a call rings the callee while the caller offers it, and stops ringing when the caller hangs up -- though the invitation row stays. | refuses |
| [test_room.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_room.cpp) | test_room RAM_PORT -- the Communicator on its shared memory (a real comms-ram): the lobby, chat, and a viewer's download cap written as MediaSpeed and applied by the media server to that viewer only. | refuses |
| [test_room_watch.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_room_watch.cpp) | test_room_watch RAM_PORT -- the room's copy of the region is kept by a held read (): a chat line and a new participant reach the other rooms in milliseconds, and an idle room costs almost nothing. |  |
| [test_segment.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_segment.cpp) | test_segment < vectors -- the C++ rate meter and whole-frame ceiling against fnav.py's own _note_sent and whole_frame_max (tools/gen_segment.py), then the reassembler's every case. | refuses |
| [test_transcode.cpp](../opt/frognet_semantic/ribbit/examples/communicator/tests/test_transcode.cpp) | test_transcode -- one 1280x720 VP8 upload, transcoded to 640x360 and 160x120 once each; every output decoded by an independent decoder: its size, a keyframe first, gray at the bottom size, and its bitrate held near its budget. |  |

## `opt/frognet_semantic/ribbit/examples/communicator/tests/py`

| test | what it checks | |
|---|---|---|
| [test_call_interop.py](../opt/frognet_semantic/ribbit/examples/communicator/tests/py/test_call_interop.py) | BUILD_DIR -- calls across the two implementations, through the C++ media server: C++ -> Python: the C++ comms-feed (stock video + 440 Hz tone) watched by a Python room + call Python -> C++: a Python unattended feed, found and watched by the C++ test_feed_view |  |
| [test_call_under_the_frame.py](../opt/frognet_semantic/ribbit/examples/communicator/tests/py/test_call_under_the_frame.py) | BUILD_DIR --  a real call, video and audio, across the two implementations and through the media server, while its owner switches the Role's key, algorithm and protocol. |  |
| [test_fnav.py](../opt/frognet_semantic/ribbit/examples/communicator/tests/py/test_fnav.py) | FNAV_DIR -- the Python fnav wire against fnav.py, with the SAME vectors that proved the C++ one: frames, the rate meter and ceiling, the reassembler, the bearer, and the data plane over real TCP (echo, abort). |  |
| [test_room_interop.py](../opt/frognet_semantic/ribbit/examples/communicator/tests/py/test_room_interop.py) | BUILD_DIR -- the Python room and the C++ room in one comms-ram: each sees the other in the lobby, each reads the other's chat, and an invitation from C++ reaches Python intact. |  |
| [test_the_memory_goes_and_comes_back.py](../opt/frognet_semantic/ribbit/examples/communicator/tests/py/test_the_memory_goes_and_comes_back.py) | BUILD_DIR --  John's Windows window, 27 Nov 2026: comms-ram on the node went away during a call and the window ended ("Qt has caught an exception thrown from an event handler"). |  |
| [test_the_memory_moves.py](../opt/frognet_semantic/ribbit/examples/communicator/tests/py/test_the_memory_moves.py) | BUILD_DIR --  the owner changes the RAM host under a running call. | refuses |
| [test_the_whole_cycle.py](../opt/frognet_semantic/ribbit/examples/communicator/tests/py/test_the_whole_cycle.py) | BUILD_DIR [CALLS] [OUT_DIR] [JOHN,DONNA] --  the Communicator used as a person uses it, twice over and again, with every switch made from the window while the call runs. |  |

## `opt/frognet_semantic/ribbit/examples/frogtastic-ram/harness`

| test | what it checks | |
|---|---|---|
| [rt-oracle.sh](../opt/frognet_semantic/ribbit/examples/frogtastic-ram/harness/rt-oracle.sh) |  |  |
| [run-oracle.sh](../opt/frognet_semantic/ribbit/examples/frogtastic-ram/harness/run-oracle.sh) |  |  |

## `opt/frognet_semantic/ribbit/examples/homa/tools`

| test | what it checks | |
|---|---|---|
| [field_order_check.cpp](../opt/frognet_semantic/ribbit/examples/homa/tools/field_order_check.cpp) | (ribbit/cpp/include/cellwire.hpp) Compares the field order a cell write computes today (infer_schema, leaves classified) with shape_only's, over generated bags: nested objects, lists of scalars / objects / lists / mixed, empty lists and objects, unsafe keys, t | refuses |

## `opt/frognet_semantic/ribbit/examples/kafka/tests`

| test | what it checks | |
|---|---|---|
| [test_write_ids_are_unique.sh](../opt/frognet_semantic/ribbit/examples/kafka/tests/test_write_ids_are_unique.sh) |  |  |

## `opt/frognet_semantic/ribbit/examples/lispers.net/client/tests`

| test | what it checks | |
|---|---|---|
| [test_lisper.py](../opt/frognet_semantic/ribbit/examples/lispers.net/client/tests/test_lisper.py) | PORT -- the LISP client library from Python (ctypes) against a real lisper-ram: a site, a real authenticated Map-Register (built by the acceptance suite's own encoder) answered with a valid Map-Notify, the lookup. | refuses |
| [test_lisper_client.cpp](../opt/frognet_semantic/ribbit/examples/lispers.net/client/tests/test_lisper_client.cpp) | PORT -- lisper::Client against a real lisper-ram on 127.0.0.1:PORT. | refuses |

## `opt/frognet_semantic/ribbit/examples/lispers.net/tests`

| test | what it checks | |
|---|---|---|
| [__init__.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tests/__init__.py) |  |  |
| [test_ddt_contract.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tests/test_ddt_contract.py) |  |  |
| [test_mapping_contract.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tests/test_mapping_contract.py) |  | refuses |
| [test_read_contract.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tests/test_read_contract.py) | Bytes on the wire are the evidence for transport claims: the participant must expose its own FNW1 session counters (bytes out/in, raw/REPEAT/SAME requests). |  |
| [test_registration_contract.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tests/test_registration_contract.py) |  | refuses |
| [test_roundtrip_contract.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tests/test_roundtrip_contract.py) |  |  |
| [test_site_authorization.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tests/test_site_authorization.py) |  | refuses |
| [test_sync_architecture.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tests/test_sync_architecture.py) |  |  |
| [test_wire_contract.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tests/test_wire_contract.py) | Build a Map-Register containing independent IPv4 mapping records. | refuses |

## `opt/frognet_semantic/ribbit/examples/lispers.net/tools`

| test | what it checks | |
|---|---|---|
| [control_wire_oracle.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/control_wire_oracle.py) | Offline byte oracle using Dino Farinacci's own lisp.py packet classes. | refuses |
| [package_check.sh](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/package_check.sh) |  | refuses |
| [test_boundary_hol.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_boundary_hol.py) | A Map-Request must not wait behind Map-Registers. | refuses |
| [test_control_wire_oracle.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_control_wire_oracle.py) |  | refuses |
| [test_etr_registrar.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_etr_registrar.py) |  | refuses |
| [test_etr_registrar_notify.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_etr_registrar_notify.py) |  | refuses |
| [test_fail_loudly.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_fail_loudly.py) | When the RAM host goes away, ribbit-lisp says so ONCE -- naming the endpoint and the cause -- and exits with status 3. | refuses |
| [test_held_database_mapping.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_held_database_mapping.py) |  |  |
| [test_held_ddt.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_held_ddt.py) |  |  |
| [test_held_etr_request.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_held_etr_request.py) |  |  |
| [test_held_map_cache.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_held_map_cache.py) |  |  |
| [test_held_resolver.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_held_resolver.py) |  |  |
| [test_lisp_handler.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_lisp_handler.py) |  | refuses |
| [test_lisp_service.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_lisp_service.py) | The LISP service, end to end (). |  |
| [test_native_liveness.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_native_liveness.py) |  | refuses |
| [test_native_registration.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_native_registration.py) |  | refuses |
| [test_native_regovernance.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_native_regovernance.py) |  | refuses |
| [test_python_no_fallbacks_oracle.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_python_no_fallbacks_oracle.py) |  | refuses |
| [test_read_your_write.py](../opt/frognet_semantic/ribbit/examples/lispers.net/tools/test_read_your_write.py) | John 2026-09-27: put() is complete when THIS participant's own consequences of the write are observable. |  |

## `opt/frognet_semantic/ribbit/examples/mqtt/region`

| test | what it checks | |
|---|---|---|
| [test_sub_address.cpp](../opt/frognet_semantic/ribbit/examples/mqtt/region/test_sub_address.cpp) | the addressed lookup finds exactly the subscriptions Mosquitto's own matcher (mosquitto_topic_matches_sub) says match: for every (filter, topic) pair drawn from a vocabulary that covers literal, '+', '#', '$' topics, empty levels and $share, "a subscription on |  |

## `opt/frognet_semantic/ribbit/examples/redis/tests`

| test | what it checks | |
|---|---|---|
| [accept_beyond.py](../opt/frognet_semantic/ribbit/examples/redis/tests/accept_beyond.py) | acceptance, part 2: what the Redis region does beside stock Redis set up the way an operator would set it up for the same job. | refuses |
| [accept_metrics.py](../opt/frognet_semantic/ribbit/examples/redis/tests/accept_metrics.py) | lines of code and cyclomatic complexity: stock Redis 7.2.11's server (src/*.c, *.h; deps/ such as Lua, jemalloc and hiredis excluded) beside the Redis region (src/ and the vendored platform it builds on, counted separately). |  |
| [accept_triage.py](../opt/frognet_semantic/ribbit/examples/redis/tests/accept_triage.py) | sorts every suite test green on stock and not green on the region by what a CLIENT can observe, and says for each class what the supported contract says about it. | refuses |
| [coordinated.py](../opt/frognet_semantic/ribbit/examples/redis/tests/coordinated.py) | a coordinated test and benchmark of one Redis region from many machines, coordinated through Redis itself. | refuses |
| [internet_wrapper.py](../opt/frognet_semantic/ribbit/examples/redis/tests/internet_wrapper.py) | Redis's suite across a simulated Internet: install as src/redis-server (via RIBBIT_REDIS). | refuses |
| [rehearse_coordinated.sh](../opt/frognet_semantic/ribbit/examples/redis/tests/rehearse_coordinated.sh) |  | refuses |
| [run_big_replies.py](../opt/frognet_semantic/ribbit/examples/redis/tests/run_big_replies.py) | every reply reaches its front, however it is cut. |  |
| [run_concurrency.py](../opt/frognet_semantic/ribbit/examples/redis/tests/run_concurrency.py) | the concurrency audit. | refuses |
| [run_same_after_raw.py](../opt/frognet_semantic/ribbit/examples/redis/tests/run_same_after_raw.py) | the session's answer references stay equal on both ends. |  |
| [run_two_fronts.py](../opt/frognet_semantic/ribbit/examples/redis/tests/run_two_fronts.py) | fronts on one memory : the keyspace is in the memory, once; a front holds none of it and answers its clients from its calls. | refuses |

## `opt/frognet_semantic/ribbit/examples/worldshepherd/harness`

| test | what it checks | |
|---|---|---|
| [session_check.cpp](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/session_check.cpp) | the session library itself (libworldshepherd.so, as a SARA's Python loads it), exercised from C++ so it can be run on a machine type that has no Python here: under emulation, for aarch64. | refuses |
| [test_a_candidate_is_a_machine_that_is_up.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_a_candidate_is_a_machine_that_is_up.py) | the race controller's rule for who is a candidate, and fdfram's rule for which machine is up, against capability tuples as the SystemRam hands them out. | refuses |
| [test_a_claimant_is_done_with_a_ticket.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_a_claimant_is_done_with_a_ticket.py) |  | refuses |
| [test_a_count_is_of_a_copy_of_the_keys.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_a_count_is_of_a_copy_of_the_keys.py) | One thread puts tickets in a SARA's own copies and takes them out while another counts them, as the attach thread does when the memory goes during a race. |  |
| [test_a_hold_not_taken.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_a_hold_not_taken.py) | (John's nodes, 1 Dec 2026: Seattle7's claimant ended with "HoldError: hold fdf-app at 10.188.188.1: timed out"; New-York-2's stopped following the RAM when the thread that follows it ended with "HTTP 503 ... | refuses |
| [test_a_job_is_its_value.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_a_job_is_its_value.py) | the job of worldshepherd_ram.cpp, with ribbit_job.py, on one worldshepherd-ram this test starts. | refuses |
| [test_a_qcrypto_decision_is_an_object.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_a_qcrypto_decision_is_an_object.py) | Brandon Davis's QCRYPTO decision held as WorldShepherd's job object, on worldshepherd-ram programs this test starts. | refuses |
| [test_a_session_ended_by_the_far_end.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_a_session_ended_by_the_far_end.py) | (Seattle7, 2026-11-30 and 2026-12-01: its session alone was closed by the far end in two 400,000-ticket races the other six claimants finished on the same RAM host.) A SARA reaches WorldShepherd's RAM host through a relay that stands for the path between them. | refuses |
| [test_a_signature_is_a_jobs_value.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_a_signature_is_a_jobs_value.py) | Brandon Davis's external custody signer on WorldShepherd's job (qcrypto_signer.py), on worldshepherd-ram programs this test starts. | refuses |
| [test_copies_kept_by_two_threads.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_copies_kept_by_two_threads.py) |  |  |
| [test_many_calls_and_the_far_end_goes.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_many_calls_and_the_far_end_goes.py) | (John's nodes, 1 Dec 2026: claimants on Seattle7 and BAMacBook ended with "Segmentation fault" and "free(): invalid pointer" when their session went while their claims were being answered.) Thousands of calls are in flight on one session, with reads held on it |  |
| [test_one_session_many_threads.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_one_session_many_threads.py) |  |  |
| [test_the_apphost_moves.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_the_apphost_moves.py) | WorldShepherd's memory as a FrogNet app service, and what its SARAs do when the service moves. | refuses |
| [test_the_ram_host_says_how_it_is_doing.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_the_ram_host_says_how_it_is_doing.py) | WorldShepherd's RAM host keeps its stats cell, (worldshepherd, stats, <its address>), in its own memory: the base's numbers and WorldShepherd's own. |  |
| [test_the_ram_moves_during_a_run.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_the_ram_moves_during_a_run.py) | What a claimant does when the RAM is served from somewhere else while a run is going (John's nodes, 4 Dec 2026): , . |  |
| [test_the_unassigned_tickets_are_asserted.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_the_unassigned_tickets_are_asserted.py) | (John Fawcett, 23 Dec 2026): a ticket nobody was assigned is the ticket manager's. | refuses |
| [test_two_answer_shapes_at_once.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_two_answer_shapes_at_once.py) |  |  |
| [test_what_it_holds_after_its_session_ended.py](../opt/frognet_semantic/ribbit/examples/worldshepherd/harness/test_what_it_holds_after_its_session_ended.py) |  |  |

## `opt/frognet_semantic/simulation`

| test | what it checks | |
|---|---|---|
| [admin_state_tier.py](../opt/frognet_semantic/simulation/admin_state_tier.py) | between machines: a Role's Admin makes one write, and each machine that hosts a memory of the Role keeps its own cell there at the newest setting among the Role's memories. | refuses |
| [brownfield_insertion_tier.py](../opt/frognet_semantic/simulation/brownfield_insertion_tier.py) | two ordinary TCP subnets, each behind a FrogNet node. | refuses |
| [collective_tier.py](../opt/frognet_semantic/simulation/collective_tier.py) | the tier that should have caught 2026-09-14. | refuses |
| [daf_discovery_tier.py](../opt/frognet_semantic/simulation/daf_discovery_tier.py) | FrogNet discovery done by John Day's DAF model, in the simulator. | refuses |
| [day_fragment_tier.py](../opt/frognet_semantic/simulation/day_fragment_tier.py) | Run Day's fragment experiment over the actual CroakOS channel frame. |  |
| [db_conn_lifetime_tier.py](../opt/frognet_semantic/simulation/db_conn_lifetime_tier.py) | a thread that dies must take its connection. | refuses |
| [door_semantic_tier.py](../opt/frognet_semantic/simulation/door_semantic_tier.py) | [CODE_ROOT] --  an app's calls to a FrogNet door, through the REAL proxy and the REAL daemon, each node with its OWN template store, and every answer compared with what the door said and every request with what the app sent. | refuses |
| [frognet_sim.py](../opt/frognet_semantic/simulation/frognet_sim.py) | Validates the patched helpers and the route discovery algorithm specified in this session. | refuses |
| [homa_door_tier.py](../opt/frognet_semantic/simulation/homa_door_tier.py) | the simulator's door tier (door_semantic_tier.py: an app's calls to a FrogNet door through the REAL proxy and the REAL daemon, each node on its own template store) with the one thing that tier substitutes, the socket hop, replaced by the REAL Homa driver on ch | refuses |
| [lisp_slow_tier.py](../opt/frognet_semantic/simulation/lisp_slow_tier.py) | Ribbit-LISP against lispers.net in the simulator, over slow links. |  |
| [return_channel_tier.py](../opt/frognet_semantic/simulation/return_channel_tier.py) | the proxy's RETURN channel, against a real socket. | refuses |
| [role_port_tier.py](../opt/frognet_semantic/simulation/role_port_tier.py) | a Role's own RAM manager, reached over the wire, between machines. | refuses |
| [roles_exercise_tier.py](../opt/frognet_semantic/simulation/roles_exercise_tier.py) | the protocol layer demonstration, between machines. | refuses |
| [s_scale_tier.py](../opt/frognet_semantic/simulation/s_scale_tier.py) | TIER 3: experiment S (day-claims) in the simulator. | refuses |
| [s_topo_tier.py](../opt/frognet_semantic/simulation/s_topo_tier.py) | TIER 3, the rest of it: every topology the simulator knows, discovered the FD&F way -- from memory -- over slow links, through events, with the complete verification plan after every step. | refuses |
| [sotf_media_tier.py](../opt/frognet_semantic/simulation/sotf_media_tier.py) | (M_media) - exercise the REAL FrogNet codex with a SotF-ACP media codex, end-to-end through the REAL FNW1 wire protocol over a loopback socket. | refuses |
| [sotf_video_stream_test.py](../opt/frognet_semantic/simulation/sotf_video_stream_test.py) | Stream a REAL video file through SotF over the parameterized WireMedium and measure delivered quality. |  |
| [test_aiconnect_ramp_oracle.py](../opt/frognet_semantic/simulation/test_aiconnect_ramp_oracle.py) | AIConnect ramp oracle — the three defects behind the 1024-thread meltdown of 2026-09-04, each asserted on CODE rather than on the comment explaining it. | refuses |
| [test_cache_coherence_oracle.py](../opt/frognet_semantic/simulation/test_cache_coherence_oracle.py) | the two caches that stand in front of MySQL must not be pickier than MySQL, and must not go stale behind a batch write. | refuses |
| [test_channel_sets_transport.py](../opt/frognet_semantic/simulation/test_channel_sets_transport.py) | INTEGRATION test (uses the transport simulator). |  |
| [test_flight_feed_oracle.py](../opt/frognet_semantic/simulation/test_flight_feed_oracle.py) | the loop closed on itself: node recorder files are written for machines whose behaviour is known (the simulator's own 5-node chain and 4-node ring, with a machine going down), flight_feed reads nothing but those files, rebuilds the network from them, replays t | refuses |
| [test_resp_hash_oracle.py](../opt/frognet_semantic/simulation/test_resp_hash_oracle.py) | [RESP_HASH_DISCRIMINATES] | refuses |
| [test_tuple_address_oracle.py](../opt/frognet_semantic/simulation/test_tuple_address_oracle.py) | the tuple space is addressed by THREE coordinates. | refuses |
| [test_unrest_handler_interface_oracle.py](../opt/frognet_semantic/simulation/test_unrest_handler_interface_oracle.py) | guards the one-interface refactor. | refuses |
| [transport_sim_tier.py](../opt/frognet_semantic/simulation/transport_sim_tier.py) | (M_transport) - FAITHFUL FrogNet transport-layer simulator with adjustable wire characteristics. | refuses |
| [transport_tier.py](../opt/frognet_semantic/simulation/transport_tier.py) | (M4 transport) - the proxy/daemon DATA PATH over real sockets, and the calibration-capture plumbing that turns a real run into model feedback. | refuses |
| [two_roles_one_wire_tier.py](../opt/frognet_semantic/simulation/two_roles_one_wire_tier.py) | WorldShepherd and the Communicator on the same connection. | refuses |
| [wire_between_machines_tier.py](../opt/frognet_semantic/simulation/wire_between_machines_tier.py) | the semantic wire between MACHINES on a topology, on a transport the tier is told, with a battery of tests run from every machine to every other. | refuses |
| [worldshepherd_slow_tier.py](../opt/frognet_semantic/simulation/worldshepherd_slow_tier.py) | WorldShepherd SARA's read-ticket ledger in the simulator, with every SARA on its own link. | refuses |

## `opt/frognet_semantic/simulation/spec_compliance`

| test | what it checks | |
|---|---|---|
| [test_html_compliance.py](../opt/frognet_semantic/simulation/spec_compliance/test_html_compliance.py) | WHATWG HTML compliance for the FULL-FIDELITY core/html_handler.py (lxml.html-backed, BUILD 2026-06-08+), exercised LIVE. | refuses |
| [test_json_compliance.py](../opt/frognet_semantic/simulation/spec_compliance/test_json_compliance.py) | RFC 8259 compliance for core/json_handler.py (JsonFormatHandler), exercised LIVE through learn/extract/rebuild. | refuses |
| [test_text_compliance.py](../opt/frognet_semantic/simulation/spec_compliance/test_text_compliance.py) | plain-text / raw compliance for core/text_handler.py (TextFormatHandler, RawFormatHandler), exercised LIVE. | refuses |
| [test_xml_compliance.py](../opt/frognet_semantic/simulation/spec_compliance/test_xml_compliance.py) | W3C XML 1.0 (5th Ed) compliance for the FULL-FIDELITY core/xml_handler.py (lxml-backed, BUILD 2026-06-08+), exercised LIVE. | refuses |

## `usr/local/bin`

| test | what it checks | |
|---|---|---|
| [frognet_tunnel_check.sh](../usr/local/bin/frognet_tunnel_check.sh) |  |  |

## `usr/local/bin/frognet_monitor_cpp/tests`

| test | what it checks | |
|---|---|---|
| [dashboard_oracle.cpp](../usr/local/bin/frognet_monitor_cpp/tests/dashboard_oracle.cpp) | the dashboard's numbers and status thresholds, exercised without a terminal. |  |
| [parser_oracle.cpp](../usr/local/bin/frognet_monitor_cpp/tests/parser_oracle.cpp) | run ../frognet_monitor_shared/parser_vectors.json. | refuses |

## `usr/local/bin/frognet_monitor_py`

| test | what it checks | |
|---|---|---|
| [test_merge_oracle.py](../usr/local/bin/frognet_monitor_py/test_merge_oracle.py) |  | refuses |
| [test_parser_vectors_oracle.py](../usr/local/bin/frognet_monitor_py/test_parser_vectors_oracle.py) | run the shared vectors against the REAL frognet_monitor_py parsers. | refuses |
| [test_snapshot_view_oracle.py](../usr/local/bin/frognet_monitor_py/test_snapshot_view_oracle.py) | what the Python monitor shows from a node snapshot: the title (name, .1), mode, build, ponds (forward marked), hub link, the member rows with the databasehost/control marks, and no broker vocabulary anywhere on the screen or in --once's frame. | refuses |

