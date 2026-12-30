################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
# H -- a protocol and a cipher of your own, worked (ribbit/examples/own-channel); the flight recorder and its playback
# (core/FLIGHT.md, simulation/flight_feed.py); LeapFrog (docs/LEAPFROG.md, architecture section 11) and NetworkWatch.
from patchlib import *
import patchlib
def para(*r): return '      P([ ' + ', '.join(r) + ' ]),\n'
def T(x): return 't("' + U(x) + '")'
def B(x): return 'b("' + U(x) + '")'
def M(x): return 'mono("' + x + '")'
def H(x): return '      H2("' + U(x) + '"),\n'
def H1(x): return '      H1("' + U(x) + '"),\n'
sub('      H2("One message, three Roles, one wire"),', H("Your own protocol and your own cipher")
  + para(T("The worked example is "), M("ribbit/examples/own-channel"), T(". A protocol is two functions, one that packs a message and one that unpacks it. A cipher is two more. Its protocol, "), M("padded"), T(", sends every message at a multiple of 1,024 bytes, so that the length says nothing. Its cipher, "), M("two-ciphers"), T(", puts AES-256-GCM inside ChaCha20-Poly1305, each under a key of its own. Messages of 20, 100 and 900 bytes are 55, 136 and 936 bytes on the wire as shipped, and 1,076 each with these."))
  + para(T("On 30 December 2026 both were put on a Role between three machines in the simulator while two clients talked through it. Each change reached every end in about half a second, no connection was closed, and 44 of 44 lines were answered. The keys, their changes and the order of the frames are done by the layer below. Every machine that carries the Role needs the library built with the new names."))
  + '      H2("One message, three Roles, one wire"),')
i = patchlib.s.index('      ...partTitle("Part XIV"'); 
patchlib.s = patchlib.s[:i] + (H1("42d.  The Flight Recorder — What Every Machine Did")
  + para(T("The monitor shows what is. The flight recorder says what was. Every program records what it does and nobody has to write a log line for it: the interpreter does it for Python, the linker for C++, the shell for scripts and the web server for pages. A recorder on each machine adds the processor, the memory, the interfaces, every connection, every route that changes, and one echo a second to every other machine."))
  + para(T("One word in "), M("/etc/frognet/flight"), T(" sets the level: "), M("off"), T(", "), M("events"), T(", which is the ordinary one, "), M("io"), T(" or "), M("calls"), T(". It takes effect within a second and nothing is restarted. Secrets and the contents of messages are never written, only their sizes. "), M("core/flight_show.py"), T(" reads the records of any number of machines as one, in time order, and puts the two ends of each connection side by side, byte by byte. The document is "), M("core/FLIGHT.md"), T("."))
  + H("Playing it back")
  + para(T("The record is the simulator’s input. "), M("flight_feed.py extract"), T(" reads from the recordings which machines there were, what joined them, how long each round trip took, what failed and who could still be heard. "), M("flight_feed.py replay"), T(" builds that network, runs the real discovery and routing code on it and applies the same faults. It says REPRODUCED when every machine reaches exactly the machines its real counterpart still heard, and otherwise it names the machine and both sides. A fault can then be left out, or one added, to see what would have happened."))
  + para(T("A saved run is a test from then on. This is how an autopilot is certified: the simulator has to reproduce what was recorded in flight before anybody believes it about what was not flown."))
  + "\n") + patchlib.s[i:]
new = (H1("61a.  LeapFrog")
  + para(B("Designed, December 2026."), T(" LeapFrog runs one script across many machines. A script is a list of steps in order, and each step names a Role. The machine that started the script owns it. For each step it writes a request into its own tuple space, with what the step needs to run and where its progress is to be written. The machines of that Role hold reads on that family. One takes the step by an atomic check-and-set, says that it is executing, and says that it is complete. The owner’s held read on that progress moves the script to its next step, which may be another Role’s. This is how one Role calls another."))
  + para(T("A step’s identity is computed from the script, the step and its inputs, so a step that ran on both sides of a split is one result. A machine that is lost has its step asked for again. A script carries no program: it can only ask for what a Role has defined. The overview is "), M("docs/LEAPFROG.md"), T(", and section 11 of the architecture document has the mechanism. The held reads, the atomic claim, the placement of work and the signatures it stands on are running; the script language and its runner are what remains."))
  + H1("61b.  NetworkWatch")
  + para(B("Designed, December 2026."), T(" NetworkWatch recognizes a network that somebody has broken into and cuts it off from the others without waiting for a person. Two signs are proof and act alone: an opened case, and a machine’s identity on the wrong hardware. Every other sign is evidence, and it takes two different signs from two different networks to act, so one bad network cannot remove a good one."))
  + para(T("Cutting off a network moves one file on the region host. The tunnel closes, the routes behind it go, and the rest of the system sees an ordinary network event. Moving the file back restores it. Only a person ends a network’s membership for good. The administrator’s signature, the approval of a machine that comes back and a site’s own protocol are the parts of it that run now."))
  + "\n")
sub('      ...partTitle("Specification C", ', new + '      ...partTitle("Specification C", ')
done()
