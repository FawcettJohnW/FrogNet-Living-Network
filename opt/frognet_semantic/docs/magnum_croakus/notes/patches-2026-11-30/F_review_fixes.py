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
# F -- after E: the new chapter's number no longer collides with "39b. The Simulator Is a Shared Instrument"
# (it is 39.1); the glossary's chorus entry has its second meaning, and Role and transport driver are defined.
# The Doctrine Index is built with FROGNET_SRC=../../ribbit/examples/communicator (the directory its scan reads);
# built with the tree's root it found no scripts and printed "0 tagged rules".
from patchlib import *
sub('H1("39b.  A Role Seals Its Own Channel"),', 'H1("39.1  A Role Seals Its Own Channel"),')
sub('and chapter 39b is about that.', 'and chapter 39.1 is about that.')
sub('sealed channel (chapter 39b):', 'sealed channel (chapter 39.1):')
sub('''gloss("chorus", "The book's name for a subgroup of nodes within a pond. The broker's choruses went with the broker; 10.254.0.0/16, their old address range, is still kept out of node /24s."),''',
    U('''gloss("chorus", "Two things. In the broker’s time, the book's name for a subgroup of nodes within a pond; those choruses went with the broker, and 10.254.0.0/16, their old address range, is still kept out of node /24s. Since November 2026, also the name of a protocol that runs under a Role’s frame beside tcp and openqasm (chapter 39.1)."),
      gloss("Role", "A service. It has memory, scheduling and participants, one active memory host at a time, selected deterministically, and its own channel: its protocol, its cipher and its secret (chapter 39.1)."),
      gloss("transport driver", "The six calls a transport implements (connect, send, receive, pack, unpack, close) so that everything above it never touches a socket (Part X)."),'''))
done()
