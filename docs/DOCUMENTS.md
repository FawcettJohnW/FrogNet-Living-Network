# Every document and recording

As of 30 December 2026. Dates are the date in a document’s name, or the date it last changed. Where two documents
differ, the architecture document and the code are right.

## Start here

| document | what it is for | date |
|---|---|---|
| [Start here](../START-HERE.md) | what the system is, what to read and how to run it, for a person new to it | 2026-12-30 |
| [README](../README.md) | what is in the repository, the versions, and where everything is | 2026-12-30 |
| [Claims](../CLAIMS.md) | each claim, the measurement or test behind it, and the file that holds it | 2026-12-30 |
| [CroakOS: the network, the operating system, and the security model](CroakOS-End-to-End-Architecture-2026-12-30s.md) | the whole system end to end; the document to read for a security evaluation | 2026-12-30 |
| [Operating FrogNet](OPERATING.md) | installing, joining, upgrading and removing a node; running a region | 2026-12-21 |
| [What the system does](FEATURES.md) | each thing it does, the code that does it, the test that names it, and what it refuses | 2026-12-30 |
| [A phone or a laptop on any network](ANY-NETWORK.md) | cafés, cellular and home routers: how it works, Android and Windows set-up, and what was tested | 2026-12-30 |
| [The simulator, and how to use it](SIMULATOR.md) | set it up, see it work, run one part, bring your own network or recording | 2026-12-30 |
| [The flight recorder](../opt/frognet_semantic/core/FLIGHT.md) | what every program and machine records, the switch, reading many machines as one, and playing a run back | 2026-12-21 |
| [LeapFrog](LEAPFROG.md) | one script that runs across many machines and carries on when they are lost (design) | 2026-12-30 |
| [Every test](TESTS.md) | what each test written for the system checks, by directory | 2026-12-30 |
| [Every named feature](FEATURE-INDEX.md) | the 2,000 and more names in the code, each linked to where it is | 2026-12-30 |
| [How to Think Like a Frog](how-to-think-like-a-frog.md) | the way of thinking the system asks of a programmer | 2026-12-21 |
| [Magnum Croakus](../opt/frognet_semantic/docs/magnum_croakus/Magnum%20Croakus.html) | the book: the reasoning, the mechanism and the history in one place (also as Magnum_Croakus.docx) | 2026-12-30 |
| [AI read first](../AI_READ_FIRST.md) | the orientation for an AI working on this code | 2026-12-30 |

## Security and the channel

| document | what it is for | date |
|---|---|---|
| [A protocol and a cipher of your own](../opt/frognet_semantic/ribbit/examples/own-channel/README.md) | working code for both, the script that builds them in, and the test | 2026-12-30 |
| [Roles on the wire](../opt/frognet_semantic/docs/ROLES-ON-THE-WIRE-DESIGN-20261206.md) | how each Role crosses between machines under its own protocol, cipher and key on one connection | 2026-12-06 |
| [The channel frame, version 16](../opt/frognet_semantic/docs/CHANNEL-FRAME-V16-RULINGS-20261129.md) | the frame with nothing of the key on the wire, and the rulings that shaped it | 2026-11-29 |
| [One frame, in the C++ library](../opt/frognet_semantic/docs/CHANNEL-FRAME-ONE-LIBRARY-20261201.md) | the one implementation of the frame, and the speed measured | 2026-12-01 |
| [A Role’s setting is in the Role’s own RAM](../opt/frognet_semantic/docs/ROLE-SETTING-IS-IN-THE-ROLES-RAM.md) | where the protocol, cipher and key number are kept | 2026-12-21 |
| [When a machine comes back to a Role](../opt/frognet_semantic/docs/RECONNECT-PER-ROLE-DESIGN-20261223.md) | let in, or isolated until the administrator approves; the administrator’s signature | 2026-12-23 |
| [A program’s own port is a Role](../opt/frognet_semantic/docs/A-PROGRAMS-PORT-IS-A-ROLE-RULINGS-20261130.md) | how a program that is not changed is put under a Role’s channel | 2026-11-30 |
| [Protocol layer demonstration: walkthrough and design](../opt/frognet_semantic/docs/PROTOCOL-LAYER-DEMONSTRATION-WALKTHROUGH-AND-DESIGN-v0.5.md) | what the recorded demonstration shows, step by step (November) | 2026-12-21 |
| [Protocol layer demonstration: requirements and design](../opt/frognet_semantic/docs/PROTOCOL-LAYER-DEMONSTRATION-REQUIREMENTS-AND-DESIGN-v0.2.md) | what that demonstration had to do (November) | 2026-12-21 |
| [What a listener sees](../opt/frognet_semantic/core/test_what_a_listener_sees.py) | one message from three Roles on one wire, printed as it is recorded; run it | 2026-12-30 |
| [A site’s own protocol, attacked](../opt/frognet_semantic/core/test_site_protocol.py) | what passes and what is refused, with 20,000 damaged messages; run it | 2026-12-30 |
| [What can hold up the rest of a node](../opt/frognet_semantic/docs/BLOCKING-AUDIT-20261201.md) | an audit of the proxy, the daemon and the other services | 2026-12-01 |

## Building and running a Role

| document | what it is for | date |
|---|---|---|
| [Building a Role](../opt/frognet_semantic/docs/BUILDING-A-ROLE.md) | the guide: from the skeleton to an installed Role | 2026-12-30 |
| [Application setup and operation](../opt/fdf/docs/APP-SETUP-AND-OPERATION.md) | installing an application Role on nodes and running it | 2026-12-23 |
| [A Role, installed, configured and controlled](../opt/fdf/docs/ROLE-INSTALL-CONFIGURE-AND-CONTROL-DESIGN-20261130.md) | the design of the base, worked out from WorldShepherd; its note says what has been replaced | 2026-11-30 |
| [The skeleton Role](../opt/frognet_semantic/ribbit/examples/skeleton-role/README.md) | a complete Role to copy | 2026-12-21 |

## The network and the operating system

| document | what it is for | date |
|---|---|---|
| [CroakOS technical design](../opt/fdf/docs/FDF-TECHNICAL-DESIGN.md) | regions, membership, the hub, the RAM islands, in detail | 2026-12-30 |
| [Multinetwork connectivity and the distributed RAM islands](../opt/fdf/docs/ORGANIZATIONS.md) | how separate networks join while each keeps its own | 2026-12-21 |
| [Inherited admission](inherited-admission-2026-11-28/INHERITED-ADMISSION-2026-11-28.md) | one invitation brings every connected node into the region | 2026-11-28 |
| [Administrator state](admin-state-2026-11-28/ADMIN-STATE-PROPAGATION-2026-11-28.md) | one write by a Role’s Admin, kept by each machine that hosts the memory | 2026-11-28 |
| [A clean machine joining](clean-join-2026-11-28/CLEAN-JOIN-2026-11-28.md) | what was run, what was found, what was changed | 2026-11-28 |
| [The protocol specification](spec/README.md) | the specification’s twenty-four chapters | 2026-12-30 |

## Programming the memory

| document | what it is for | date |
|---|---|---|
| [Programming Ribbit](../opt/frognet_semantic/ribbit/docs/PROGRAMMING-RIBBIT-BEST-PRACTICES.md) | the rules of the memory, with the mistakes that taught them | 2026-12-23 |
| [API++](../opt/frognet_semantic/ribbit/docs/API-PLUS-PLUS.md) | convenience functions over the shared RAM | 2026-12-21 |
| [Converting a system to Ribbit](../opt/frognet_semantic/ribbit/docs/CONVERTING-TO-RIBBIT.md) | the reference process for a conversion | 2026-12-21 |
| [Performance lessons](../opt/frognet_semantic/ribbit/docs/PERFORMANCE-LESSONS.md) | what made the memory fast and what did not | 2026-12-21 |
| [Audit: the RAM host as a lockless program](../opt/frognet_semantic/ribbit/docs/AUDIT-LOCKLESS-MEMORY-2026-12-11.md) | the memory checked against its own model | 2026-12-11 |
| [Audit: WorldShepherd as a Ribbit program](../opt/frognet_semantic/ribbit/docs/AUDIT-WORLDSHEPHERD-AGAINST-THE-MODEL-2026-12-11.md) | the ticket factory checked against the same model | 2026-12-11 |

## The systems built and converted

| document | what it is for | date |
|---|---|---|
| [The record](../opt/frognet_semantic/ribbit/examples/README.md) | every system, how it was judged and how it came out | 2026-12-30 |
| [WorldShepherd](../opt/frognet_semantic/ribbit/examples/worldshepherd/README.md) | single-use tickets for AI actions; start here for its design, results, acceptance study and history | 2026-12-30 |
| [WorldShepherd: results](../opt/frognet_semantic/ribbit/examples/worldshepherd/RESULTS.md) | the runs on real machines, to 2,000,000 tickets, and with the RAM moved during the run | 2026-12-30 |
| [WorldShepherd: the job interface](../opt/frognet_semantic/ribbit/examples/worldshepherd/JOB-INTERFACE.md) | a value produced outside the memory, at a provider or a signer | 2026-12-26 |
| [The Communicator](../opt/frognet_semantic/ribbit/examples/communicator/README.md) | presence, chat and calls between Windows, Android and Linux | 2026-12-21 |
| [OpenEOC](../opt/frognet_semantic/ribbit/examples/openeoc/RESULTS.md) | the emergency operations centre and its measurements | 2026-12-21 |
| [Ribbit-LISP](../opt/frognet_semantic/ribbit/examples/lispers.net/RIBBIT-LISP-REPORT.md) | lispers.net’s map-server and map-resolver on shared memory | 2026-12-21 |
| [Redis](../opt/frognet_semantic/ribbit/examples/redis/DESIGN.md) | Redis on the memory; its suite and acceptance are beside it | 2026-12-21 |
| [MQTT](../opt/frognet_semantic/ribbit/examples/mqtt/README.md) | Mosquitto on the memory | 2026-12-21 |
| [PyTorch (Psychedelic)](../opt/frognet_semantic/ribbit/examples/pytorch/README.md) | PyTorch’s distributed coordination on the memory | 2026-12-21 |
| [FrogTastic-RAM](../opt/frognet_semantic/ribbit/examples/frogtastic-ram/README.md) | a Meshtastic node on the memory | 2026-12-21 |
| [Kafka (under way)](../opt/frognet_semantic/ribbit/examples/kafka/README.md) | phase 1 of the conversion, with its baseline and suite map | 2026-12-30 |
| [Kafka: phase 1 report](../opt/frognet_semantic/ribbit/examples/kafka/PHASE1-REPORT.md) | what phase 1 was, how it was driven, and what comes next | 2026-12-21 |
| [Homa](../opt/frognet_semantic/ribbit/examples/homa/REPORT-soft-homa-against-tcp-20261117.md) | Homa’s socket interface on shared memory: first measurements on three Raspberry Pis | 2026-11-17 |

## The simulator and its records

| document | what it is for | date |
|---|---|---|
| [The simulator’s status](../opt/frognet_semantic/simulation/SIM_STATUS.md) | each tier, what it checks and its last result | 2026-12-30 |
| [Fragmentation](../opt/frognet_semantic/simulation/DAY-FRAGMENT-RESULTS.md) | one lost fragment of a large message, on TCP, on CroakOS and on RINA | 2026-12-30 |

## Recordings

### The system as it is now (November and December 2026)

| recording | what it shows |
|---|---|
| [Implied and explicit security](https://drive.google.com/file/d/1vPFkItX9IhbFqj5DMHnSoTzARKoOKl3M/view) | machines find each other and run Roles; the cipher, the key, the protocol and the RAM host are changed during a chat and during a call between Android and Windows |
| [Brownfield insertion](https://drive.google.com/file/d/1ggw3RAZ2uAuY-P6HJd2QKqxYlNCHpgtl/view) | a node at the egress of a network that already exists, with nothing on that network changed |

### The Communicator, measured

| recording | what it shows |
|---|---|
| [Proof It Works](https://youtu.be/V1EvCbDGZj8) | a steady call over 900 MHz |
| [Bandwidth Experiments](https://youtu.be/1fW_BhwAWj4) | the picture steps down and recovers while audio holds |
| [Communicator and Shared Memory](https://youtu.be/vae59w1IOQk) | the application reading and writing the memory |

### From the hardware to a working application (earlier recordings)

| recording | what it shows |
|---|---|
| [Welcome](https://youtu.be/JrdDCxys5E0) | where FrogNet came from |
| [What It Is](https://youtu.be/L_GfMds6wbY) | a standalone, autonomous mesh |
| [Hardware](https://youtu.be/lJ04Da6Al04) | what must be hardware and what need only be software |
| [Installation, part 1](https://youtu.be/Y7dIoFwStR0) | recorded in the broker era |
| [Installation, part 2](https://youtu.be/vaTFy2MhlN0) | recorded in the broker era |
| [Broker install](https://youtu.be/765llP941AU) | historical; the broker was removed on 12 October 2026 |
| [The Monitor](https://youtu.be/3abI3jfoloU) | the published state of the network |
| [The Communicator](https://youtu.be/t3HjIAsu5zs) | an earlier version |

### One mechanism at a time (earlier recordings)

| recording | what it shows |
|---|---|
| [Discovery deep dive](https://youtu.be/7C1P8EKDNuo) | how a node finds its neighbours and installs routes |
| [More Discovery](https://youtu.be/2crrjBEmGzM) | recursive expansion and route selection |
| [Proxy and Daemon](https://youtu.be/W2DNBgvHTJs) | the permanent connection between machines |
| [Semantic Compression](https://youtu.be/zQus4NbemfI) | templates and values, measured live |
| [Semantic Message Handlers](https://youtu.be/yOPg16SAt4U) | an application’s own wire protocol |
| [DatabaseHost](https://youtu.be/0jzD-U44pW0) | the moving service host, as it was then |
| [Intro to Tuples](https://youtu.be/7mKVzQMv5G0) | three-coordinate addressing |
| [Tuples and REST](https://youtu.be/GsmEjh_lyXo) | an older discussion |
| [Tuples and REST, part 2](https://youtu.be/ghIF2zcTjzM) | its continuation |
| [Memory Backing Store](https://youtu.be/ZmaTwfcxHwY) | an older implementation |
| [The Simulator](https://youtu.be/rnrNkqKIU0U) | attacking the network under arbitrary topologies |
| [Security By Architecture](https://youtu.be/n8XaE48kptI) | the exposed surface; made before Roles sealed their own channels |
| [Existing Networks](https://youtu.be/7j5m57dMa6I) | FrogNet beneath an existing network; see Brownfield insertion for how it is done now |
| [Troubleshooting](https://youtu.be/hTx9iNU67oM) | where to look when the network misbehaves |
| [The Guild](https://youtu.be/0LLLMDkDKfw) | why the project is larger than one person |

## History

Kept as the record of how the system was built. They describe the system on their own dates.

| where | what |
|---|---|
| [docs/](./) | the earlier revisions of the architecture document, 28 November to 4 December, and the release notes r52 to r55 |
| [docs/both-threads-2026-11-28/BOTH-THREADS-R56-2026-11-28.md](both-threads-2026-11-28/BOTH-THREADS-R56-2026-11-28.md) | how r56 was put together |
| [opt/frognet_semantic/ribbit/examples/worldshepherd/ARCHITECTURAL-HISTORY.md](../opt/frognet_semantic/ribbit/examples/worldshepherd/ARCHITECTURAL-HISTORY.md) | each thing tried in WorldShepherd, right or wrong, and the rule that came of it |
| [opt/frognet_semantic/ribbit/examples/homa/EXPLORATION-LOG.md](../opt/frognet_semantic/ribbit/examples/homa/EXPLORATION-LOG.md) | the record of the Homa work |
| [opt/frognet_semantic/docs/history/](../opt/frognet_semantic/docs/history/) | older engine documents |
| [opt/frognet_semantic/ribbit/examples/lispers.net/DOCUMENTS.md](../opt/frognet_semantic/ribbit/examples/lispers.net/DOCUMENTS.md) | every document and checkpoint of the Ribbit-LISP conversion |
