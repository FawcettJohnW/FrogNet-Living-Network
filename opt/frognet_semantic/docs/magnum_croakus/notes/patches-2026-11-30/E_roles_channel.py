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
# E -- brought to the working branch of 2026-11-29 (communicator-keys-20261124, r56): a Role's channel (protocol,
# cipher, computed key, forward-moving secret), transport drivers, inherited admission, the Communicator's call under
# the channel. The two "encrypts nothing of its own" passages now say which layer that is true of.
# Sources: docs/CroakOS-End-to-End-Architecture-2026-11-29k.md; AI_READ_FIRST.md 10a.2, 10c, 10c.1;
# opt/frognet_semantic/core/transport_driver.py, channel_frame.py, channel_protection.py, channel_test.py;
# docs/inherited-admission-2026-11-28/INHERITED-ADMISSION-2026-11-28.md; opt/frognet_semantic/simulation/SIM_STATUS.md.
from patchlib import *

sub('And it is bounded by the thing this part says next: FrogNet encrypts nothing of its own. It calls OpenSSL for SHA-256 and HMAC-SHA256 to name cache entries, which is integrity, not confidentiality. Confidentiality comes from WireGuard, which is the tunnel and is basic, or from TLS where you configure it.") ]),',
    'And it is bounded by the thing this part says next: the fabric under a Role encrypts nothing of its own. It calls OpenSSL for SHA-256 and HMAC-SHA256 to name cache entries, which is integrity, not confidentiality. Confidentiality there comes from WireGuard, which is the tunnel and is basic, or from TLS where you configure it. Since November 2026 a Role seals its own channel above that fabric, and chapter 39b is about that.") ]),')

sub('b("FrogNet encrypts nothing of its own."), t(" It calls OpenSSL', 'b("the fabric under a Role encrypts nothing of its own."), t(" It calls OpenSSL')

sub('t(" tuple (databasehost is the one role). The election reads those tuples back from the store.") ]),',
    't(" tuple (databasehost, the SystemRam, is the role selected from them). The election reads those tuples back from the store.") ]),')

# ---- 39b, at the end of Part XII
sub(U('''the truer answer is the stronger one: it does not have to be, and if you want it to be, the dial is right here, and it is yours.") ]),
'''), U('''the truer answer is the stronger one: it does not have to be, and if you want it to be, the dial is right here, and it is yours.") ]),

      H1("39b.  A Role Seals Its Own Channel"),
      P([ t("Everything above describes the fabric under a Role, and it stands. In November 2026 the layer above it was built. In CroakOS a Role is a service: it has memory, scheduling and participants. Each Role now also has its own protocol, its own cipher and its own secret. Its owner sets them in one tuple, "), mono("(channel, setting, <Role>)"), t(", kept in the Role’s own memory, and the Role’s admin tool is its only writer.") ]),
      P([ t("Two machines hold one connection between them, and every Role with traffic between them shares it. One layer, "), mono("core/channel_frame.py"), t(", builds, seals, opens and reads every frame for every protocol. The encryption is the outside of a frame and the protocol is the data inside it. A sealed frame shows its length and the cipher’s nonce. The Role’s name, the frame’s place in its sequence, the protocol’s identifier and the message are inside the seal. "), b("Roles share a wire without sharing a protocol, a cipher or a key.") ]),
      P([ t("Three protocols run under the frame today: "), mono("tcp"), t(", "), mono("chorus"), t(" and "), mono("openqasm"), t(". Two ciphers are registered, "), mono("aes-256-gcm"), t(" and "), mono("chacha20-poly1305"), t(", from the machine’s own libcrypto. Neither list is fixed. A protocol is registered with "), mono("register_driver"), t(" and a cipher with "), mono("register_protection"), t(", so a site can run its own.") ]),
      H2("Keys are computed, never sent"),
      P([ t("Each end computes a Role’s working key from the Role’s secret, which it already holds. No key is stored and no key crosses a link. The secret moves forward one way at every key change, by HMAC-SHA384 over the secret before it, and each machine erases the earlier one. A secret taken from a machine today does not open traffic recorded before the last change.") ]),
      P([ t("An end that was away advances the secret it holds one generation at a time, up to one hundred, until a frame opens. Nothing is sent to it to catch up. Past one hundred it takes the secret again by enrollment, which on a phone or a desktop is a FrogNet QR code. Each machine stores its secrets encoded with a random value of its own, so a secret file copied to another machine does not decode there.") ]),
      H2("A switch is one write and one call"),
      P([ t("Protocol, cipher, key and memory host are separate variables, and the owner changes any of them while the Role runs. The owner writes the setting. Each end’s held read wakes it, and each connection’s writer puts one call in its stream that says only “switch”. Everything after the call is the new way. No connection is closed, no session is moved and nothing is negotiated.") ]),
      P([ t("A sealed Role is not taken unsealed. A daemon refuses a sealed Role’s request that arrives outside the frame, and a setting whose cell disappears stays in force. Only the owner, writing a setting that proves itself with the Role’s secret, changes what the Role runs.") ]),
      H2("Every protocol accepts or rejects by template"),
      P([ t("A Role’s protocol can be written for one job. A protocol for a water system accepts the message shapes that site uses and rejects everything else at the protocol boundary, before the request reaches the Role’s API or the equipment. That is how CroakOS goes into a site that already exists (Part VII½): the node at the boundary learns the site’s templates from its real traffic, the protocol’s author adds the rare legitimate operations and the limits on values, and the result is that site’s own protocol. This is prevention. A request the site never makes does not arrive.") ]),
      H2("What has been run"),
      P([ t("The channel has its own test for a real network, "), mono("core/channel_test.py"), t(". With traffic running to a memory of the Role on every other node, it seals the Role, changes the key, the cipher and the protocol in turn, writes three settings that must be refused, and moves a memory to another host. On 29 November 2026 it ran on seven nodes with 23 reporting ends. Every end refused each of the three settings, the memory’s host moved in 1.7 seconds with no request failed, and 2,423 round trips completed with none failed. Of its 69 checks, 65 passed; the four that did not named ends restarted shortly before the run. That run was of the channel as built on that date, in which a sender stated the Role’s name, its own identifier and a key number in the clear. The simulator’s gate runs the same test between machines ("), mono("roles_exercise_tier.py"), t("), passing and, with one machine holding another secret, failing with that machine named.") ]),
      P([ b("Not built yet:"), t(" the Channel panel on the admin pages; the owner’s tool is "), mono("core/channel_admin.py"), t(". The whole account, layer by layer, is "), mono("docs/CroakOS-End-to-End-Architecture-2026-11-29k.md"), t(".") ]),
'''))

# ---- inherited admission, at the end of Part VII
sub('''t("), which runs the real tunnel daemon against the real RAM manager and "), mono("fdf-hub"), t(", so a change can be shown rather than argued.") ]),
''', U('''t("), which runs the real tunnel daemon against the real RAM manager and "), mono("fdf-hub"), t(", so a change can be shown rather than argued.") ]),
      H2("An admission is inherited"),
      P([ t("Only one node on a LAN needs an invitation. A node on one link with a member is admitted on that member’s word: "), mono("fdf-inherit"), t(" runs on every node, a member offers, a node in no region asks, and the member obtains the admission from the region. The admission is the node’s own. It makes its WireGuard key and keeps the private half, the region gives that key an edge address, and the node holds its own tunnel to the hub, so it stays a member when the neighbour that vouched for it powers off. Whether a member’s word admits is one setting of the region’s RAM, "), mono("fdf-inherit setting allow|deny"), t(", enforced on the region host. On six clean installs, one invitation admitted all six: 246 of 246 checks ("), mono("docs/inherited-admission-2026-11-28"), t(").") ]),
'''))

# ---- transport drivers, at the end of Part X
sub('''gets its own part shortly, after the programming surface.", { }) ] }),
''', U('''gets its own part shortly, after the programming surface.", { }) ] }),
      H2("A transport is six calls"),
      P([ t("We own the wire. It is whatever connection the driver chooses to make, held permanently open, and what is on it is data the transport does not need to understand. A transport driver is six calls: "), mono("connect"), t(", "), mono("send"), t(", "), mono("receive"), t(", "), mono("pack"), t(", "), mono("unpack"), t(" and "), mono("close"), t(" ("), mono("core/transport_driver.py"), t("); the daemon’s end has "), mono("listen"), t(" as well. Everything above a driver, the semantic engine included, calls these and never touches a socket. The TCP driver and chorus each pass all twenty hardware topologies between machines in the simulator.") ]),
'''))

# ---- the Communicator, at the end of Part XV
sub(U('''its media on a wire of its own — and exposed where the original boundaries were wrong.") ]),
'''), U('''its media on a wire of its own — and exposed where the original boundaries were wrong.") ]),
      H2("The call under the Role’s channel"),
      P([ t("Since November 2026 the Communicator runs in its Role’s sealed channel (chapter 39b): its audio and video, and its own memory, which carries presence, chat and call signalling. From inside a call, the cipher, the key and the protocol are switched, and the call continues. That was recorded on 27 November 2026 between an Android phone and a Windows desktop. The Role’s secret passes to a phone by a FrogNet QR code shown on the desktop. A path slower than the video being sent sheds video frames and steps the picture size down; it does not end the call, and dropped video does not delay audio. The call has been run down to a 100 kb/s link. The desktop app is at r14 and the Android app at r16.") ]),
'''))
done()
