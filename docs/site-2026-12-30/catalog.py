# one catalog, two outputs: docs/DOCUMENTS.md and the site's documents.html
E='opt/frognet_semantic/ribbit/examples/'; D='opt/frognet_semantic/docs/'; R='opt/frognet_semantic/ribbit/docs/'; F='opt/fdf/docs/'
DOCS=[
("Start here",[
 ('START-HERE.md','Start here','what the system is, what to read and how to run it, for a person new to it'),
 ('README.md','README','what is in the repository, the versions, and where everything is'),
 ('CLAIMS.md','Claims','each claim, the measurement or test behind it, and the file that holds it'),
 ('docs/CroakOS-End-to-End-Architecture-2026-12-30s.md','CroakOS: the network, the operating system, and the security model','the whole system end to end; the document to read for a security evaluation'),
 ('docs/OPERATING.md','Operating FrogNet','installing, joining, upgrading and removing a node; running a region'),
 ('docs/FEATURES.md','What the system does','each thing it does, the code that does it, the test that names it, and what it refuses'),
 ('docs/ANY-NETWORK.md','A phone or a laptop on any network','cafés, cellular and home routers: how it works, Android and Windows set-up, and what was tested'),
 ('docs/SIMULATOR.md','The simulator, and how to use it','set it up, see it work, run one part, bring your own network or recording'),
 ('opt/frognet_semantic/core/FLIGHT.md','The flight recorder','what every program and machine records, the switch, reading many machines as one, and playing a run back'),
 ('docs/LEAPFROG.md','LeapFrog','one script that runs across many machines and carries on when they are lost (design)'),
 ('docs/TESTS.md','Every test','what each test written for the system checks, by directory'),
 ('docs/FEATURE-INDEX.md','Every named feature','the 2,000 and more names in the code, each linked to where it is'),
 ('docs/how-to-think-like-a-frog.md','How to Think Like a Frog','the way of thinking the system asks of a programmer'),
 ('opt/frognet_semantic/docs/magnum_croakus/Magnum Croakus.html','Magnum Croakus','the book: the reasoning, the mechanism and the history in one place (also as Magnum_Croakus.docx)'),
 ('AI_READ_FIRST.md','AI read first','the orientation for an AI working on this code'),
]),
("Security and the channel",[
 (E+'own-channel/README.md','A protocol and a cipher of your own','working code for both, the script that builds them in, and the test'),
 (D+'ROLES-ON-THE-WIRE-DESIGN-20261206.md','Roles on the wire','how each Role crosses between machines under its own protocol, cipher and key on one connection'),
 (D+'CHANNEL-FRAME-V16-RULINGS-20261129.md','The channel frame, version 16','the frame with nothing of the key on the wire, and the rulings that shaped it'),
 (D+'CHANNEL-FRAME-ONE-LIBRARY-20261201.md','One frame, in the C++ library','the one implementation of the frame, and the speed measured'),
 (D+'ROLE-SETTING-IS-IN-THE-ROLES-RAM.md','A Role’s setting is in the Role’s own RAM','where the protocol, cipher and key number are kept'),
 (D+'RECONNECT-PER-ROLE-DESIGN-20261223.md','When a machine comes back to a Role','let in, or isolated until the administrator approves; the administrator’s signature'),
 (D+'A-PROGRAMS-PORT-IS-A-ROLE-RULINGS-20261130.md','A program’s own port is a Role','how a program that is not changed is put under a Role’s channel'),
 (D+'PROTOCOL-LAYER-DEMONSTRATION-WALKTHROUGH-AND-DESIGN-v0.5.md','Protocol layer demonstration: walkthrough and design','what the recorded demonstration shows, step by step (November)'),
 (D+'PROTOCOL-LAYER-DEMONSTRATION-REQUIREMENTS-AND-DESIGN-v0.2.md','Protocol layer demonstration: requirements and design','what that demonstration had to do (November)'),
 ('opt/frognet_semantic/core/test_what_a_listener_sees.py','What a listener sees','one message from three Roles on one wire, printed as it is recorded; run it'),
 ('opt/frognet_semantic/core/test_site_protocol.py','A site’s own protocol, attacked','what passes and what is refused, with 20,000 damaged messages; run it'),
 (D+'BLOCKING-AUDIT-20261201.md','What can hold up the rest of a node','an audit of the proxy, the daemon and the other services'),
]),
("Building and running a Role",[
 (D+'BUILDING-A-ROLE.md','Building a Role','the guide: from the skeleton to an installed Role'),
 (F+'APP-SETUP-AND-OPERATION.md','Application setup and operation','installing an application Role on nodes and running it'),
 (F+'ROLE-INSTALL-CONFIGURE-AND-CONTROL-DESIGN-20261130.md','A Role, installed, configured and controlled','the design of the base, worked out from WorldShepherd; its note says what has been replaced'),
 (E+'skeleton-role/README.md','The skeleton Role','a complete Role to copy'),
]),
("The network and the operating system",[
 (F+'FDF-TECHNICAL-DESIGN.md','CroakOS technical design','regions, membership, the hub, the RAM islands, in detail'),
 (F+'ORGANIZATIONS.md','Multinetwork connectivity and the distributed RAM islands','how separate networks join while each keeps its own'),
 ('docs/inherited-admission-2026-11-28/INHERITED-ADMISSION-2026-11-28.md','Inherited admission','one invitation brings every connected node into the region'),
 ('docs/admin-state-2026-11-28/ADMIN-STATE-PROPAGATION-2026-11-28.md','Administrator state','one write by a Role’s Admin, kept by each machine that hosts the memory'),
 ('docs/clean-join-2026-11-28/CLEAN-JOIN-2026-11-28.md','A clean machine joining','what was run, what was found, what was changed'),
 ('docs/spec/README.md','The protocol specification','the specification’s twenty-four chapters'),
]),
("Programming the memory",[
 (R+'PROGRAMMING-RIBBIT-BEST-PRACTICES.md','Programming Ribbit','the rules of the memory, with the mistakes that taught them'),
 (R+'API-PLUS-PLUS.md','API++','convenience functions over the shared RAM'),
 (R+'CONVERTING-TO-RIBBIT.md','Converting a system to Ribbit','the reference process for a conversion'),
 (R+'PERFORMANCE-LESSONS.md','Performance lessons','what made the memory fast and what did not'),
 (R+'AUDIT-LOCKLESS-MEMORY-2026-12-11.md','Audit: the RAM host as a lockless program','the memory checked against its own model'),
 (R+'AUDIT-WORLDSHEPHERD-AGAINST-THE-MODEL-2026-12-11.md','Audit: WorldShepherd as a Ribbit program','the ticket factory checked against the same model'),
]),
("The systems built and converted",[
 (E+'README.md','The record','every system, how it was judged and how it came out'),
 (E+'worldshepherd/README.md','WorldShepherd','single-use tickets for AI actions; start here for its design, results, acceptance study and history'),
 (E+'worldshepherd/RESULTS.md','WorldShepherd: results','the runs on real machines, to 2,000,000 tickets, and with the RAM moved during the run'),
 (E+'worldshepherd/JOB-INTERFACE.md','WorldShepherd: the job interface','a value produced outside the memory, at a provider or a signer'),
 (E+'communicator/README.md','The Communicator','presence, chat and calls between Windows, Android and Linux'),
 (E+'openeoc/RESULTS.md','OpenEOC','the emergency operations centre and its measurements'),
 (E+'lispers.net/RIBBIT-LISP-REPORT.md','Ribbit-LISP','lispers.net’s map-server and map-resolver on shared memory'),
 (E+'redis/DESIGN.md','Redis','Redis on the memory; its suite and acceptance are beside it'),
 (E+'mqtt/README.md','MQTT','Mosquitto on the memory'),
 (E+'pytorch/README.md','PyTorch (Psychedelic)','PyTorch’s distributed coordination on the memory'),
 (E+'frogtastic-ram/README.md','FrogTastic-RAM','a Meshtastic node on the memory'),
 (E+'kafka/README.md','Kafka (under way)','phase 1 of the conversion, with its baseline and suite map'),
 (E+'kafka/PHASE1-REPORT.md','Kafka: phase 1 report','what phase 1 was, how it was driven, and what comes next'),
 (E+'homa/REPORT-soft-homa-against-tcp-20261117.md','Homa','Homa’s socket interface on shared memory: first measurements on three Raspberry Pis'),
]),
("The simulator and its records",[
 ('opt/frognet_semantic/simulation/SIM_STATUS.md','The simulator’s status','each tier, what it checks and its last result'),
 ('opt/frognet_semantic/simulation/DAY-FRAGMENT-RESULTS.md','Fragmentation','one lost fragment of a large message, on TCP, on CroakOS and on RINA'),
]),
]
Y='https://youtu.be/'; G='https://drive.google.com/file/d/'
VID=[
("The system as it is now (November and December 2026)",[
 (G+'1vPFkItX9IhbFqj5DMHnSoTzARKoOKl3M/view','Implied and explicit security','machines find each other and run Roles; the cipher, the key, the protocol and the RAM host are changed during a chat and during a call between Android and Windows'),
 (G+'1ggw3RAZ2uAuY-P6HJd2QKqxYlNCHpgtl/view','Brownfield insertion','a node at the egress of a network that already exists, with nothing on that network changed'),
]),
("The Communicator, measured",[
 (Y+'V1EvCbDGZj8','Proof It Works','a steady call over 900 MHz'),(Y+'1fW_BhwAWj4','Bandwidth Experiments','the picture steps down and recovers while audio holds'),(Y+'vae59w1IOQk','Communicator and Shared Memory','the application reading and writing the memory'),
]),
("From the hardware to a working application (earlier recordings)",[
 (Y+'JrdDCxys5E0','Welcome','where FrogNet came from'),(Y+'L_GfMds6wbY','What It Is','a standalone, autonomous mesh'),(Y+'lJ04Da6Al04','Hardware','what must be hardware and what need only be software'),(Y+'Y7dIoFwStR0','Installation, part 1','recorded in the broker era'),(Y+'vaTFy2MhlN0','Installation, part 2','recorded in the broker era'),(Y+'765llP941AU','Broker install','historical; the broker was removed on 12 October 2026'),(Y+'3abI3jfoloU','The Monitor','the published state of the network'),(Y+'t3HjIAsu5zs','The Communicator','an earlier version'),
]),
("One mechanism at a time (earlier recordings)",[
 (Y+'7C1P8EKDNuo','Discovery deep dive','how a node finds its neighbours and installs routes'),(Y+'2crrjBEmGzM','More Discovery','recursive expansion and route selection'),(Y+'W2DNBgvHTJs','Proxy and Daemon','the permanent connection between machines'),(Y+'zQus4NbemfI','Semantic Compression','templates and values, measured live'),(Y+'yOPg16SAt4U','Semantic Message Handlers','an application’s own wire protocol'),(Y+'0jzD-U44pW0','DatabaseHost','the moving service host, as it was then'),(Y+'7mKVzQMv5G0','Intro to Tuples','three-coordinate addressing'),(Y+'GsmEjh_lyXo','Tuples and REST','an older discussion'),(Y+'ghIF2zcTjzM','Tuples and REST, part 2','its continuation'),(Y+'ZmaTwfcxHwY','Memory Backing Store','an older implementation'),(Y+'rnrNkqKIU0U','The Simulator','attacking the network under arbitrary topologies'),(Y+'n8XaE48kptI','Security By Architecture','the exposed surface; made before Roles sealed their own channels'),(Y+'7j5m57dMa6I','Existing Networks','FrogNet beneath an existing network; see Brownfield insertion for how it is done now'),(Y+'hTx9iNU67oM','Troubleshooting','where to look when the network misbehaves'),(Y+'0LLLMDkDKfw','The Guild','why the project is larger than one person'),
]),
]
HIST=[('docs/','the earlier revisions of the architecture document, 28 November to 4 December, and the release notes r52 to r55'),
('docs/both-threads-2026-11-28/BOTH-THREADS-R56-2026-11-28.md','how r56 was put together'),
(E+'worldshepherd/ARCHITECTURAL-HISTORY.md','each thing tried in WorldShepherd, right or wrong, and the rule that came of it'),
(E+'homa/EXPLORATION-LOG.md','the record of the Homa work'),
('opt/frognet_semantic/docs/history/','older engine documents'),
(E+'lispers.net/DOCUMENTS.md','every document and checkpoint of the Ribbit-LISP conversion')]
