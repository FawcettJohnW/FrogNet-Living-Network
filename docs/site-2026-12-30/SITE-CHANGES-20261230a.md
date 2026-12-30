# fawcettinnovations.com: changes of 30 December 2026 (20261230a)

Written from a comparison of the live site, copied on 30 December, with the new tree.

- Live files: 170. New tree: 173.
- Added: brownfield.html, documents.html, worldshepherd.html.
- Removed: none.
- Footer links only: 38 pages.

## build-and-test.html
links only

## capabilities.html
- was: Cleanup of 12 October 2026 (docs/cleanup-2026-10/, static-no-broker.sh gate: 0 violations); a region is joined by invitation (frognet_install.sh --invite).
- now: Cleanup of 12 October 2026 (
- now: docs/cleanup-2026-10
- now: /, static-no-broker.sh gate: 0 violations); a region is joined by invitation (frognet_install.sh --invite).

## communicator.html
links only

## community.html
links only

## comparison.html
links only

## contact.html
links only

## conversions.html
- was: Fourteen systems, one programming model.
- now: Fifteen systems, one programming model.
- now: WorldShepherd (SARA read-ticket ledger)
- now: the claim-store interface, the ticket format and the reason strings
- now: its own 31 connector tests, unmodified; 2,000,000 tickets on seven machines, each won once
- now: Apache Kafka is under way and is not counted in the fifteen. The first conversation between its brokers, the handing out of producer ids, is now one write to the memory, and librdkafka’s suite gives the changed brokers the result it gives stock: 179 passed, 13 skipped, 0 failed.
- now: The phase 1 report

## croakos-architecture.html
rebuilt from the repository: 19 lines of the live text replaced, 76 new

## croakos-talk.html
- was: fourteen systems built or converted, each with its oracle and its code
- now: fifteen systems built or converted, each with its oracle and its code

## demonstrations.html
- was: Newest recording · November 2026
- was: The recording starts at the hardware and builds up: machines find each other, form a network, and run services called Roles. It then shows two things. Two machines chat while the Role’s channel is sealed and its cipher, key and protocol are changed; the messages continue. Then an Android phone calls a Windows desktop, and the cipher, the key and the protocol are changed during the call without interrupting it. It closes with how the same Role protocol protects an existing water or power site by refusing every request it has no template for.
- now: The channel · recording
- now: The recording starts at the hardware and builds up: machines find each other, form a network, and run services called Roles. It then shows two things. Two machines chat while the Role’s channel is sealed and its cipher, key and protocol are changed; the messages continue. Then an Android phone calls a Windows desktop, and the cipher, the key and the protocol are changed during the call without interrupting it. It closes with how the same Role protocol protects an existing water or power site with a protocol made from that site’s own messages.
- now: Existing sites · December 2026
- now: Brownfield insertion.
- now: A node at the egress of a network that already exists. The machines behind it keep their addresses and their programs, and their traffic to another site crosses inside the framed channel.
- now: How it works, and what was run
- now: Every document and recording

## download.html
- was: The repository contains the network, Ribbit, FD&F integration and the current application trees. The current build is fdf-2026-11-28-r56, on the branch
- now: The repository contains the network, Ribbit, FD&F integration and the current application trees. The current build is fdf-2026-12-07-r73, on the branch

## emergency-operations.html
links only

## enterprise.html
links only

## evidence.html
- was: Current results · November 2026
- now: Current results · December 2026
- now: WorldShepherd, 2,000,000 tickets
- now: each won exactly once; 4,211 registered and 9,572 claimed a second
- now: the rule that a ticket is used once; seven machines in Seattle and New York. The original has not been measured at this scale
- now: worldshepherd RESULTS.md
- now: WorldShepherd, the memory moved during the run
- now: 1,000,000 tickets, five moves: 996,518 claimed once, 0 twice, 3,482 given to nobody
- now: the same rule, with the protocol, cipher and key changed as well
- now: worldshepherd RESULTS.md
- now: Brownfield insertion
- now: 38 of 38 checks; JSON at 34%, XML at 21% and a binary record at 23% of the bytes written
- now: what the programs wrote, and what the device sent, byte for byte
- now: brownfield_insertion_tier.py
- now: The channel between machines
- now: 92 of 92 checks, with the key, cipher and protocol changed under traffic
- now: settings that must be refused, and a machine holding another secret
- now: results-v16-20261201
- now: Fragmentation at a border
- now: repairing only the missing fragment costs 34% less wire at 20% loss
- now: resending the whole datagram; 1,000 messages a run, eight policies
- now: DAY-FRAGMENT-RESULTS.md

## faq.html
links only

## five-minutes.html
links only

## frognet-install-steps.html
links only

## get-started.html
- was: Fourteen systems already built on it, from AI training to emergency operations.
- was: Fourteen systems built or converted, each with its oracle and its code.
- now: Fifteen systems already built on it, from AI training to emergency operations.
- now: Fifteen systems built or converted, each with its oracle and its code.

## how-it-works.html
links only

## implementation.html
- was: The current build is fdf-2026-11-28-r56 on the branch
- was: . This page records the October baseline as it was. That revision used the October 11 source and documentation archive, plus the October 12 recorded demonstration. The broker cleanup ran on 12 October 2026 and its final gates passed on 13 October (docs/cleanup-2026-10/).
- was: docs/cleanup-2026-10/ (T1–T6a, FINAL-GATES.md)
- now: The current build is fdf-2026-12-07-r73 on the branch
- now: . This page records the October baseline as it was. That revision used the October 11 source and documentation archive, plus the October 12 recorded demonstration. The broker cleanup ran on 12 October 2026 and its final gates passed on 13 October (
- now: docs/cleanup-2026-10
- now: /).
- now: docs/cleanup-2026-10
- now: / (T1–T6a, FINAL-GATES.md)

## index.html
- was: CroakOS does not run that race. An application on it publishes no port to the Internet, so there is nothing to scan. Each service seals its own traffic with its own cipher, under a key that never crosses the wire. Its protocol accepts only the messages that service actually uses and refuses everything else before it reaches the equipment. A request the site never makes does not arrive. It goes in front of an existing water, power or business system today, and that system is not changed.
- was: Fourteen systems already built on it, from AI training to emergency operations.
- was: This site describes the working branch,
- was: , not
- now: CroakOS does not run that race. An application on it publishes no port to the Internet, so there is nothing to scan. Each service seals its own traffic with its own cipher, under a key that never crosses the wire. A protocol can be written for one site that accepts only the messages the site actually uses and refuses everything else before it reaches the equipment. It goes in front of an existing water, power or business system today, and that system is not changed.
- now: In front of an existing system
- now: Control over what an AI may do, under load
- now: A system that issues a single-use permission for each action an AI assistant takes, run across seven machines in two cities.
- now: 2,000,000, each won once
- now: None won twice. With the memory moved five times during a run of 1,000,000, still none twice.
- now: Fifteen systems already built on it, from AI training to emergency operations.
- now: This site describes the code on
- now: . The administrator’s signature and the approval of a returning machine, added on 23 December 2026, are on the branch
- now: role-reconnect-20261223

## internals.html
links only

## learn.html
- was: The book: three specifications, every mechanism, fourteen systems, and what broke along the way. Rebuilt 15 November.
- now: The book: three specifications, every mechanism, fifteen systems, and what broke along the way. Rebuilt 30 December.

## lectures.html
links only

## library.html
links only

## living-network.html
links only

## llms.txt
changed

## magnum-croakus.docx
changed

## magnum-croakus.html
rebuilt from the repository: 10 lines of the live text replaced, 101 new

## memory-contract.html
links only

## mistakes.html
links only

## overview.html
- was: Fourteen systems built or converted, each judged by the incumbent’s own tests or a real deployment.
- now: Fifteen systems built or converted, each judged by the incumbent’s own tests or a real deployment.

## press.html
- was: ; the current build is fdf-2026-11-28-r56.
- was: Fourteen systems built or converted, among them PyTorch distributed training, lispers.net, Redis, Mosquitto, Meshtastic and OpenEOC.
- now: ; the current build is fdf-2026-12-07-r73.
- now: Fifteen systems built or converted, among them PyTorch distributed training, lispers.net, Redis, Mosquitto, Meshtastic and OpenEOC.

## products.html
links only

## run-it.html
links only

## security.html
- was: AI now finds and exploits weaknesses faster than people can fix them, and the industry’s answer is the patch: a reaction to an attack that already worked, shipped faster than it can be tested. CroakOS does not run that race. The network, the memory, the service and the channel are secured together, so an attacker has nothing to reach and nothing to read, and a request the site never makes does not arrive.
- was: Current implementation: 29 November 2026
- was: The Role’s protocol refuses what it has no template for.
- was: Every protocol accepts or rejects by template. A Role’s protocol can be written for one job, for example a water system’s sensors and controls: it accepts the message shapes that site uses and rejects everything else at the protocol boundary, before the request reaches the Role’s API or the equipment.
- was: This is how CroakOS goes into an existing site. A node at the site’s boundary carries the site’s traffic and learns its templates, and that set becomes the site’s own protocol. The protocol’s author adds the rare legitimate operations, such as an emergency shutdown, and sets the limits on values. The existing equipment is not changed. This is prevention: a request the site never makes does not arrive.
- was: On 29 November 2026 it ran on a seven-node network with 23 reporting ends. Every one of the 23 ends refused each of the three settings. The memory’s host was moved in 1.7 seconds with no request failed, and 2,423 round trips completed with none failed. Of its 69 checks, 65 passed; the four that did not were on the first two changes and named ends that had been restarted shortly before the run. That run was of the channel as built on that date, in which a sender stated the Role’s name, its own identifier and a key number in the clear. The channel described above, with nothing of the key on the 
- now: AI now finds and exploits weaknesses faster than people can fix them, and the industry’s answer is the patch: a reaction to an attack that already worked, shipped faster than it can be tested. CroakOS does not run that race. The network, the memory, the service and the channel are secured together, so an attacker has nothing to reach and nothing to read, and a site’s protocol can be written to refuse a request the site never makes.
- now: Current implementation: 30 December 2026
- now: A Role’s secret is a phrase its people choose. It is typed on a machine, or taken from another machine as a FrogNet QR code. Nothing sends it over a network, and neither an invitation nor an inherited admission carries it.
- now: No key material crosses the network, while a Role runs or when its secret is changed.
- now: Only the administrator signs, and says who comes back.
- now: admin_signature.py
- now: the design as built
- now: · on the branch
- now: role-reconnect-20261223
- now: A Role’s configuration is signed by its administrator. The signing key is computed from the administrator’s password when it is typed, and it is not kept. Every member holds the matching public key, which checks a signature and cannot make one, so a member that has been taken over cannot write a configuration the others will accept.
- now: Each Role says what happens to a machine that returns after a restart or a split. It is let in, or it is isolated from the Role until the administrator approves it. A machine that waits cannot hold the Role’s memory, and its sessions to that memory are refused. The list of who is in is part of the signed configuration, so after a merge every machine sees the same list.
- now: A Role’s protocol can refuse what it has no template for.
- now: A Role’s protocol can be written for one job, for example a water system’s sensors and controls: it accepts the message shapes that site uses and rejects everything else at the protocol boundary, before the request reaches the Role’s API or the equipment.
- now: This is how CroakOS goes into an existing site. A node at the site’s boundary carries the site’s traffic and learns its templates, and that set becomes the site’s own protocol. The protocol’s author adds the rare legitimate operations, such as an emergency shutdown, and sets the limits on values. The existing equipment is not changed. With that protocol in place, a request the site never makes does not arrive.
- now: The insertion, and what was run
- now: On 29 November 2026 it ran on a seven-node network with 23 reporting ends. Every one of the 23 ends refused each of the three settings. The memory’s host was moved in 1.7 seconds with no request failed, and 2,423 round trips completed with none failed. Of its 69 checks, 65 passed; the four that did not were on the first two changes and named ends that had been restarted shortly before the run. That run was of the channel as built on that date, in which a sender stated the Role’s name, its own identifier and a key number in the clear. The channel described above, with nothing of the key on the 
- now: the ticket runs
- now: between Seattle and New York, with the protocol, the cipher and the key changed and the memory moved while tickets were being claimed. No ticket was claimed twice.

## semantic-engine.html
links only

## services.html
links only

## sitemap.xml
changed

## spec-01-scope.html
- was: r19-a15 (October 12, 2026; now CroakOS fdf-2026-11-28-r56) includes region-driven nodes and device bridges, one forward pond and reach into other permitted ponds. Arbitrary recursive-depth qualification is not established by those tests.
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7; docs/cleanup-2026-10/T3b.md); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).
- now: r19-a15 (October 12, 2026; now CroakOS fdf-2026-12-07-r73) includes region-driven nodes and device bridges, one forward pond and reach into other permitted ponds. Arbitrary recursive-depth qualification is not established by those tests.
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7;
- now: docs/cleanup-2026-10/T3b.md
- now: ); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).

## spec-02-invariants.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7; docs/cleanup-2026-10/T3b.md); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7;
- now: docs/cleanup-2026-10/T3b.md
- now: ); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).

## spec-03-node.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7; docs/cleanup-2026-10/T3b.md); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7;
- now: ); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).

## spec-04-discovery.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7; docs/cleanup-2026-10/T3b.md); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7;
- now: docs/cleanup-2026-10/T3b.md
- now: ); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).

## spec-06-pond.html
- was: docs/cleanup-2026-10/T3a.md:21,39,244
- now: docs/cleanup-2026-10/T3a.md
- now: :21,39,244

## spec-07-broker.html
- was: docs/cleanup-2026-10/
- now: docs/cleanup-2026-10

## spec-08-election.html
- now: A machine that is up (December 2026)
- now: A machine writes its capability tuple again once a minute, unchanged. The request and the answer are the same bytes each time, the memory renews the tuple’s written time, and no held read is woken. A machine three writes behind the newest capability tuple in the same memory is not up, and a selection leaves it out and names it (
- now: fdf/lib/python/fdfram.py
- now: machines_now
- now: ). In a Role that isolates returning machines, a machine that is waiting for its administrator is left out as well (

## spec-09-memory.html
- now: A write nobody reads (December 2026)
- now: A Role names the tuple families it sets, and its administrator sets what a write into each does when no read is held on it: no action (the default, and every family not named), hold, drop, or error. The memory counts the reads held on a family and applies the policy; the writer does not learn who reads. Writing into memory that nobody reads is not an error.

## spec-11-wire.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7; docs/cleanup-2026-10/T3b.md); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7;
- now: docs/cleanup-2026-10/T3b.md
- now: ); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).

## spec-11a-proxy-daemon.html
- now: A program’s connection on the wire (December 2026)
- now: A connection a program makes to a Role’s port on another machine is diverted to the node’s own proxy. Its bytes cross on the one permanent connection between the two machines as that Role’s own sequence, under the Role’s protocol, cipher and key, and the far daemon hands them to the Role’s memory (
- now: core/role_stream.py
- now: ). At a site’s egress the same mechanism takes every TCP connection a machine makes to another site, on every port (
- now: brownfield insertion
- now: ). When either end closes, the other is closed.

## spec-12-security.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7; docs/cleanup-2026-10/T3b.md); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).
- now: The administrator’s signature, and a machine that comes back (December 2026)
- now: A Role’s configuration is signed with a key computed from its administrator’s password. A member holds the public half, which checks a signature and cannot make one (
- now: core/admin_signature.py
- now: ). A Role whose
- now: reconnect
- now: is
- now: quarantine
- now: isolates a machine that returns after a restart or a split until the administrator approves it; the list of approved machines is in the signed configuration. No key material crosses the network while a Role runs or when its secret is changed. This clause describes the branch
- now: role-reconnect-20261223
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7;
- now: docs/cleanup-2026-10/T3b.md
- now: ); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).

## spec-13-failure.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7; docs/cleanup-2026-10/T3b.md); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).
- now: Slow is not gone (December 2026)
- now: A session to a memory is ended by a closed socket and by nothing else. A call that is not answered in its time on a session that is still up is slow. When the wire to another machine ends, each program’s socket that crossed on it is closed, and that is how the program learns its memory is gone. It then attaches where the memory is served now and asserts what it owns.
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the region or the modern Ribbit contract differs, use the implementation-specific scope stated above. Clauses below that name a broker describe the mechanism the region replaced on 12 October 2026 (§7;
- now: docs/cleanup-2026-10/T3b.md
- now: ); the node has two modes, LAN-only and region, and no third (internet_tunnels_v3/config.py [NO_BROKER_V1]).

## spec-14-performance.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the added region or modern Ribbit contract differs, use the implementation-specific scope stated above; where they describe the broker path, that path was removed in the October 2026 cleanup (docs/cleanup-2026-10/).
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the added region or modern Ribbit contract differs, use the implementation-specific scope stated above; where they describe the broker path, that path was removed in the October 2026 cleanup (
- now: docs/cleanup-2026-10
- now: /).

## spec-15-applications.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the added region or modern Ribbit contract differs, use the implementation-specific scope stated above; where they describe the broker path, that path was removed in the October 2026 cleanup (docs/cleanup-2026-10/).
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the added region or modern Ribbit contract differs, use the implementation-specific scope stated above; where they describe the broker path, that path was removed in the October 2026 cleanup (
- now: docs/cleanup-2026-10
- now: /).

## spec-16-conformance.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the added region or modern Ribbit contract differs, use the implementation-specific scope stated above; where they describe the broker path, that path was removed in the October 2026 cleanup (docs/cleanup-2026-10/).
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the added region or modern Ribbit contract differs, use the implementation-specific scope stated above; where they describe the broker path, that path was removed in the October 2026 cleanup (
- now: docs/cleanup-2026-10
- now: /).

## spec-17-limits.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the added region or modern Ribbit contract differs, use the implementation-specific scope stated above; where they describe the broker path, that path was removed in the October 2026 cleanup (docs/cleanup-2026-10/).
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the added region or modern Ribbit contract differs, use the implementation-specific scope stated above; where they describe the broker path, that path was removed in the October 2026 cleanup (
- now: docs/cleanup-2026-10
- now: /).

## spec-18-implementation.html
- was: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the added region or modern Ribbit contract differs, use the implementation-specific scope stated above; where they describe the broker path, that path was removed in the October 2026 cleanup (docs/cleanup-2026-10/).
- now: The detailed clauses, rationale, source citations and author commentary below remain the mechanism reference. Where the added region or modern Ribbit contract differs, use the implementation-specific scope stated above; where they describe the broker path, that path was removed in the October 2026 cleanup (
- now: docs/cleanup-2026-10
- now: /).

## surface.html
links only

## technicalhome.html
- was: The current architecture, November 2026:
- was: . The specification below is Draft 0.9 (2026-08-31). The current build is CroakOS fdf-2026-11-28-r56, on the branch
- was: All twenty detailed specification documents, author walkthroughs, clause ids and citations remain available below. Each now includes current implementation clauses for r19-a15 (October 12, 2026; the CroakOS build now is fdf-2026-11-28-r56) and the modern Ribbit surface, while retaining the full existing technical explanation.
- now: The current architecture, December 2026:
- now: . The specification below is Draft 0.9 (2026-08-31). The current build is CroakOS fdf-2026-12-07-r73, on the branch
- now: . Every document and recording is in
- now: one list
- now: All twenty detailed specification documents, author walkthroughs, clause ids and citations remain available below. Each now includes current implementation clauses for r19-a15 (October 12, 2026; the CroakOS build now is fdf-2026-12-07-r73) and the modern Ribbit surface, while retaining the full existing technical explanation.

## the-claim.html
links only

## track-record.html
links only

## unrest-examples.html
links only

## use-cases.html
links only

## watch.html
links only

## why.html
links only
