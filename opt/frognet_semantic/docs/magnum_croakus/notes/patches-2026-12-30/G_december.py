################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#                                                              #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#                                                              #
#  This program is free software; you can redistribute it      #
#  and/or modify it under the terms of the GNU General Public  #
#  License as published by the Free Software Foundation;       #
#  version 2 of the License, and no other version.             #
#                                                              #
#  This program is distributed in the hope that it will be     #
#  useful, but WITHOUT ANY WARRANTY; without even the implied  #
#  warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR     #
#  PURPOSE.  See the GNU General Public License for details.   #
#                                                              #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
# G -- the book brought to 29 December 2026 (branch role-reconnect-20261223): how a RAM session is protected now (the
# 4-5 December design it still described was removed on 6 December: ROLES-ON-THE-WIRE-DESIGN-20261206.md,
# ARCHITECTURAL-HISTORY.md 35 to 38); no key material crosses the network; the administrator's signature; a machine that
# comes back; the RAM moved and the channel changed under load; a job's value; fifteen systems; Kafka begun; the
# October cleanup's records cited where they still are.
from patchlib import *
import patchlib
def P(x): return U(x)
def para(*runs): return '      P([ ' + ', '.join(runs) + ' ]),\n'
def T(x): return 't("' + U(x) + '")'
def B(x): return 'b("' + U(x) + '")'
def M(x): return 'mono("' + x + '")'
def H(x): return '      H2("' + U(x) + '"),\n'
def between(a, z, new):
    s = patchlib.s; assert s.count(a) == 1, (a[:80], s.count(a)); i = s.index(a); j = s.index(z, i); patchlib.s = s[:i] + new + s[j:]

# 1. How a session to a Role's RAM is protected (replaces the design of 4 and 5 December)
between(H("Every session to a Role’s RAM is under the Role’s channel"), "      // [A_DEVICE_IS_GIVEN_ITS_ROLES_SECRET_SEALED_V1",
  "      // [ROLES ON THE WIRE - John 2026-12-06] confirmed against core/role_stream.py, core/channel_carrier.py, fdf-app (spawn of a RAM manager), simulation/role_port_tier.py\n"
  + H("Between machines, a Role’s RAM traffic is under the Role’s channel")
  + para(T("A Role’s RAM manager takes plain connections on its own machine. A program on any other machine reaches it over the wire: the node takes the program’s connection, and its bytes cross on the one permanent connection between the two machines as that Role’s own sequence, sealed under the Role’s cipher and key. The RAM manager never holds the Role’s setting and never seals anything; the two ends of the wire do. The Communicator’s own RAM is the exception: its program seals its connections itself, under the same frame. When the administrator changes the cipher or the key, the sequence switches in its own stream and no program’s connection is closed."))
  + para(T("When the RAM moves to another machine, the setting moves with it and the SystemRam is not involved. A Role may instead be carried in the SystemRam’s channel, where its traffic is mixed with the rest of the network’s; that is a choice made when the system is set up."))
  + para(T("It was measured under load on 12 December 2026. Five machines in Seattle and New York claimed 1,000,000 WorldShepherd tickets while the RAM was moved to another machine five times and the protocol, the cipher and the key were changed. No ticket was claimed twice."))
)
# 2. The secret: no key material crosses the network
sub(U("A device on a network whose gateway serves the Role needs no secret.\") ]),\n      H2(\"One Admin app for every Role\"),"),
    U("A device on a network whose gateway serves the Role needs no secret.\") ]),\n")
    + para(T("A changed secret arrives the way the first one did: the new phrase typed on a machine that held the old one, or the FrogNet secret line, shown as a QR code on one machine and scanned on the other. Nothing in the tree sends a secret over a network, and neither an invitation nor an inherited admission carries one. "), B("No key material crosses the network, while a Role runs or when its secret is changed."))
    + '      H2("One Admin app for every Role"),')
# 3. The signature and the machine that comes back
sub('      H2("Building a Role"),\n',
    "      // [ONLY_THE_ADMINISTRATOR_SIGNS_V1] [A_MACHINE_THAT_COMES_BACK_WAITS_FOR_ITS_ADMIN_V1 - 2026-12-23] confirmed against core/admin_signature.py, fdf-app r83, core/app_hosts.py, ram_host.cpp, rinab/tools/test_reconnect.py (19 checks)\n"
    + H("Only the administrator signs")
    + para(T("A Role’s one configuration is signed by its administrator. The signing key is computed from the administrator’s password when it is typed, and it is not kept. Every member holds the matching public key, which checks a signature and cannot make one. A member that has been taken over cannot write a configuration the others will accept."))
    + H("A machine that comes back")
    + para(T("Each Role says what happens to a machine that returns to it after a restart or a split. It is let in, or it is isolated from the Role until the administrator approves it. The setting belongs to the Role, so one machine can be let into one Role and wait in another. A machine that waits cannot be elected to serve the Role’s RAM, and its sessions to that RAM are refused."))
    + para(T("The list of who is in is part of the signed configuration, and there is no other record. After a merge every machine therefore sees the same list. Two records, one from each side of a split, would have left each side approving its own half and electing its own RAM host. No machine can write an approval, the SystemRam’s included. The document is "), M("RECONNECT-PER-ROLE-DESIGN-20261223.md"), T("."))
    + H("A value produced outside the memory")
    + para(T("Some values have to be fetched: a run at an outside provider, a signature from a custody signer. In the memory such a value is an object named by its own identity, and a program asks it for its value. The value is there or it is not. When it is not, the object’s tuple says it is to be produced, one adapter claims it and owns it, and the object takes its value from its owner and from nobody else. A replacement program asks the same object the same question. If the RAM moves while a value is being produced, its owner says so in the new memory. WorldShepherd’s job is the worked example ("), M("JOB-INTERFACE.md"), T(")."))
    + '      H2("Building a Role"),\n')
# 4. A site's own protocol, and what a listener sees (30 Dec 2026): core/site_protocol.py, core/test_what_a_listener_sees.py,
# simulation/brownfield_insertion_tier.py (47 of 47)
sub('      H2("The SystemRam and the ControlRam have the network\\u2019s own channel"),', H("The site’s own protocol")
    + para(T("What the node has learned becomes the site’s own protocol when the administrator says so. From then on a request from another site goes to a machine here only if it is, whole, one of the site’s messages. Nothing of a refused message is written to the machine, and a port the site does not use is not even connected to. A message cut into pieces is held until it is whole. While it is enforced nothing is parsed: the bytes are compared, so there is no second reading for the machine behind to disagree with."))
    + para(T("The administrator adds the operations that are legitimate but rare, sets the limits on values, and can end it with one command. In a binary record some bytes say what the message is; for Modbus that is the function code, so a site that only reads is never written to. The run of 30 December enforced it between two nodes: the site’s traffic went on being answered, and other paths, queries, bodies, messages, record kinds and ports were refused with not one byte given to the machine behind (47 of 47 checks). The code is "), M("core/site_protocol.py"), T("."))
    + '      H2("The SystemRam and the ControlRam have the network\\u2019s own channel"),')
sub('      H2("Keys are computed, never sent"),', H("One message, three Roles, one wire")
    + para(T("Three Roles that send the same message on the same connection put three unrelated sets of bytes on it. Each Role’s protocol encodes the message its own way, and each is sealed under its own cipher and key. Outside the seal there is a frame’s length and a nonce, one count for the whole connection, and neither says which Role is speaking. "), M("core/test_what_a_listener_sees.py"), T(" prints what someone recording the wire keeps."))
    + '      H2("Keys are computed, never sent"),')
# 5. What was not built then and is now; the newest test of the channel
between('      P([ b("Not built yet:"), t(" the Channel panel on the admin pages;', '\n      ...partTitle("Part XII\\u00bd"',
  para(T("The channel this chapter describes, with nothing of the key on the wire, passes the same test between machines (92 of 92 checks, 1 December). On real machines it carried the runs of 12 December in chapter 17a, with the protocol, the cipher and the key changed while tickets were being claimed. The administrator changes the channel from the Role’s Admin app, on Windows or Android, or on a node with "), M("core/channel_admin.py"), T(". The whole account, layer by layer, is "), M("docs/CroakOS-End-to-End-Architecture-2026-12-30s.md"), T(".")))
# 6. One sentence that spoke for the whole system and is true of the fabric under a Role
sub("FrogNet implements no cryptography of its own. Bearer confidentiality is WireGuard\\u2019s, supplied by you.", "the fabric under a Role implements no cryptography of its own. Bearer confidentiality is WireGuard\\u2019s, supplied by you, and a Role seals its own channel above it (chapter 39.1).")
# 7. Fifteen systems
sub('"Fourteen Systems"', '"Fifteen Systems"'); sub("the model has been used for: fourteen systems, some", "the model has been used for: fifteen systems, some")
sub('        "Comcast Redirector    examined               --                               set aside",\n',
    '        "WorldShepherd SARA    converted              its own 31 connector tests       2,000,000 tickets",\n        "Comcast Redirector    examined               --                               set aside",\n        "Apache Kafka 4.4.0    under way              librdkafka\'s own suite           phase 1",\n')
sub("Sourri\\u2019s developer built and ran the converted version without help.\") ]),\n",
    "Sourri\\u2019s developer built and ran the converted version without help.\") ]),\n"
    + para(T("Kafka is under way and is not counted in the fifteen. Its stock brokers were stood up and baselined first, and the first conversation between the brokers, the handing out of producer ids, is now one write to the memory. librdkafka’s suite gives the changed brokers the result it gives stock: 179 passed, 13 skipped, 0 failed. Its record is in "), M("ribbit/examples/kafka"), T("."))
    + "\n      H1(\"58c1.  WorldShepherd\"),\n"
    + para(T("Brandon Davis’s WorldShepherd issues a single-use ticket for each action an AI assistant is allowed to take. Its SARA is written to work across machines through a database that every machine asks who won. On shared memory the ticket is an object with an owner. A creator makes it, the ticket manager hands it out once, and from then on it belongs to its claimant. The claimant asserts it when the memory moves and deletes it when it is done. Nobody waits on anybody, and a waiting claimant holds one read on one tuple that says tickets are available."))
    + para(T("On 4 December 2026 seven machines in Seattle and New York claimed 2,000,000 tickets, each won exactly once. On 12 December, with the RAM moved five times and the channel changed five times in a run of 1,000,000, 996,518 were claimed once, none twice, and 3,482 had been given to nobody when a memory was replaced. The ticket manager now asserts those in the new memory, because it owns a ticket until the ticket is assigned."))
    )
# 8. The cleanup's records
sub('mono("docs/cleanup-2026-10/t4a-tools")', 'mono("docs/cleanup-2026-10/t4a-tools"), t(" (in the repository\\u2019s history, at commit e84b1ff8)")', 2)
# 9. The two recordings of the system as it is now, where the text describes what they show
W1='https://drive.google.com/file/d/1vPFkItX9IhbFqj5DMHnSoTzARKoOKl3M/view'; W2='https://drive.google.com/file/d/1ggw3RAZ2uAuY-P6HJd2QKqxYlNCHpgtl/view'
sub('      H2("What has been run"),\n      P([ t("The channel has its own test', '      ...watch("Implied and Explicit Security", "'+W1+'", "' + U("the cipher, the key, the protocol and the RAM host are changed during a chat and during a call between Android and Windows") + '"),\n      H2("What has been run"),\n      P([ t("The channel has its own test')
sub('      H2("The shape of what a socket carries"),', '      ...watch("Brownfield Insertion", "'+W2+'", "a node at the egress of a network that already exists"),\n      H2("The shape of what a socket carries"),')
# 10. A Role from its definition to every machine; a device on any network; how the simulator is used
sub('      H2("A site that already exists: a node at its egress"),',
    H("From a file to every machine")
    + para(T("The description file, "), M("role.json"), T(", says what the Role is: its memories, whether its traffic shares the node’s connection, what a machine needs to hold its memory, what happens when that machine is gone, and its own settings. The Role is packed once for each kind of machine. On each machine that takes part, one command installs it: "), M("fdf-app install ROLE --admin USER:PASSWORD"), T(". The command asks for the Role’s secret phrase, and neither the phrase nor the secret made from it is sent anywhere."))
    + para(T("The first machine to install it writes the Role’s configuration into the network’s memory, signed by its administrator. Every later one finds it there, checks the signature and adopts it. Each participant holds a read on the configuration, so a change by the administrator reaches all of them at once. Every participant writes what it is capable of, every machine computes the same host from those facts, and the machine it names serves the memory. When that machine is gone the next one is computed, and each participant writes what it owns into the new memory, sets its holds, and reads."))
    + H("A phone or a laptop on any network")
    + para(T("A device in a café or on cellular reaches its region through one UDP conversation that it starts. Nothing is opened on the router. The region host shows the Internet one port, the tunnel’s, and its memory and its door are reached only inside. The device makes its own key and logs in with what its administrator gave it, often a QR code with a user and a password. It keeps its address when it goes from Wi-Fi to cellular, and a Role’s own seal is inside the tunnel. When a device is stolen, "), M("fdf-org revoke NAME"), T(" cuts it off at every region host of the organization."))
    + para(T("On 30 December 2026 this was run with the real region host, the member and the packet engine that Android and Windows use, and a café, a carrier and a home router made of network namespaces. A customer beside the device recorded everything it sent and found no word of what it did. The change from Wi-Fi to cellular took 16 to 21 milliseconds. A revoked device was cut off in about 1.1 seconds. The run also found a fault: devices that logged in at the same moment could take each other’s answers, because they knock with the same key. Each try is now a handshake of its own. "), M("docs/ANY-NETWORK.md"), T(" has the set-up for both kinds of device and the whole record."))
    + '      H2("A site that already exists: a node at its egress"),')
sub('      H1("41.  The Simulator"),', '      H1("41.  The Simulator"),\n' + para(T("To use it, two commands on one Linux machine: "), M("simulation/setup.sh --netns"), T(" says what is missing and installs it when told to, and "), M("simulation/quickstart.sh"), T(" shows a network forming, breaking and healing in about a minute. How to run each part, bring a network of your own, and run a failure again from the machines’ own recordings is in "), M("docs/SIMULATOR.md"), T(". Every test is listed in "), M("docs/TESTS.md"), T(", and everything the system does, with the code and the test for it, in "), M("docs/FEATURES.md"), T(".")).rstrip("\n"))
done()
