# 20261230m -- what a machine records and playing it back; a protocol and a cipher of your own; LeapFrog; NetworkWatch; and,
# on the Roles page, the two Roles every network has and the Roles that ship. Run by pages_c.py, in its names.
OWN = "opt/frognet_semantic/ribbit/examples/own-channel"
pre = lambda t: '<div class="code" style="white-space:pre;overflow-x:auto;overflow-wrap:normal;margin-bottom:22px">' + html.escape(t) + "</div>"

# ---- What a machine records, and playing it back
page("logging.html", "Logging and playback: what every machine records, and running it again | CroakOS",
 "Every CroakOS program and every machine records what it did, without being asked. Records from any number of machines are read as one, in time order, and a recorded run is played back in the simulator, where the failure happens again.",
 '<a href="how-it-works.html">How it works</a> / Logging and playback', "The flight recorder", "Every machine records what it did. Then you can run it again.",
 "An aircraft carries a recorder because nobody knows in advance what will matter. CroakOS works the same way. Every program records what it does, the machine records what was happening around it, and the record is enough to rebuild the network and make the same thing happen again.",
 '<section class="section"><div class="cta"><a class="button" href="#playback">Play it back</a><a class="button alt" href="' + NEW + 'opt/frognet_semantic/core/FLIGHT.md">The flight recorder, in full</a><a class="button alt" href="simulator.html">The simulator</a></div></section>'
 + sec("What is recorded", "Everything, by what runs underneath the program.", "<p>No programmer decides what is worth a log line. The recording is done under the program: by the interpreter for Python, by the linker for C++, by the shell for scripts and by the web server for pages. A program written tomorrow is recorded the day it is written.</p>"
  + table(["", "what it records"], [
   ["Every program", "when it started and ended, its threads, every connection it made and lost and the bytes each one carried, every failed or slow request, every exception, every command in a script that failed"],
   ["The machine", "once a second: processor, memory, every interface, every TCP connection by the machine at the far end, Wi-Fi, temperature, and the busiest programs"],
   ["The network around it", "every route, link and address that changes, as it changes. One echo a second to every other machine, so the record says who could be heard, and when that stopped."],
   ["After a lock-up", "Each line about the machine is on the disk before the next one begins. When a machine freezes and is restarted, the first thing it says is what it was doing when it stopped."]])
  + '<p>A thread of its own writes the file, so a busy disk does not hold up the work. The cost at the ordinary level is too small to see: four machines racing for tickets took 3.6 seconds with the record on and 3.8 with it off.</p>')
 + sec("What is never recorded", "No secrets, and nothing anybody said.", "<p>The bytes a program sends are counted and never written down. A value that could be a secret is recorded as its type and its length. A password on a command line is recorded as its length.</p>")
 + sec("One switch", "Four levels, changed while the machine runs.", pre("echo io > /etc/frognet/flight") + table(["level", "what is written"], [
   ["<code style=\"white-space:nowrap\">off</code>", "that the program started, and that recording was off"],
   ["<code style=\"white-space:nowrap\">events</code>", "the ordinary level: everything in the table above"],
   ["<code style=\"white-space:nowrap\">io</code>", "also every send and every receive, with its size, its time and its place in the connection"],
   ["<code style=\"white-space:nowrap\">calls</code>", "also every function call in the system&rsquo;s own code, for seconds at a time"]]) + "<p>It takes effect within a second. Nothing is restarted.</p>")
 + sec("Reading it", "Any number of machines, one record.", "<p>Copy the folders from the machines you care about. One command puts every line from all of them in true time order, whatever time zone each one is in.</p>"
  + pre("cd /opt/frognet_semantic/core\npython3 flight_show.py --trouble SEATTLE NEW-YORK      only what went wrong\npython3 flight_show.py --from 15:23:00 --to 15:24:30 SEATTLE NEW-YORK\npython3 flight_show.py --pair SEATTLE NEW-YORK         every byte, sent and received")
  + "<p>The last one puts the two ends of every connection side by side. It says how long each byte took to arrive, what was sent and never received, and where each end stood when the connection closed.</p>")
 + '<section class="section" id="playback"><div class="sectionhead"><div class="kicker">Playback</div><h2>What happened to you happens again, on one machine.</h2><p>The record is also the simulator&rsquo;s input. Nothing is typed in by hand: the machines, what joins them, how long each round trip took, what failed and who could still be heard are all read from the recordings.</p></div>'
  + "<p>Four machines in a ring, joined by tunnels. One goes down. These commands were run on their recordings, and this is what they printed:</p>"
  + pre("""$ flight_feed.py extract pump-house RECORDINGS
4 machine(s): A, B, C, D; 12 pair(s) measured; 1 fault(s):
  at 61 s, to the end of the record: A did not hear B; C did not hear B;
  D did not hear B; read as: kill_node B

$ flight_feed.py replay pump-house
[PASS] recorded run pump-house (4 machine(s), 1 recorded fault(s),
       120 s of record): REPRODUCED""")
  + "<p><b>Reproduced</b> has an exact meaning. The real discovery and routing code runs on the rebuilt network, the recorded faults are applied in order, and after each one every machine reaches exactly the machines its real counterpart still heard. If it does not, the difference is printed with both sides.</p></section>"
 + sec("Then change it", "Ask what would have happened.", "<p>Once a failure is reproduced, leave a fault out or add one of your own. Here the link between C and D is cut as well. This is the output, shortened:</p>"
  + pre("""$ flight_feed.py replay pump-house --show --add drop_link:C:D
before any fault:           A reaches B, C, D    C reaches A, B, D
after fault 1 (kill B):     A reaches C, D       C reaches A, D
after fault 2 (cut C-D),    A reaches D          C reaches nobody
  yours, not in the record""")
  + "<p>The ring survives one loss and not two. Nobody had to unplug anything to find out.</p>")
 + sec("What it is used for", "From a bad day to a test that never forgets it.", cards([
   ("A problem in the field", "Turn the switch to <code>calls</code>, do what goes wrong, turn it back, and send the folder. That folder is the whole input. Nobody has to describe it."),
   ("A saved run is a test", "Every recorded run that is kept is played back each time the system is tested. If the simulator stops reproducing it, the test fails."),
   ("A simulator you can trust", "Round trips measured on real machines set the simulator&rsquo;s own timing. A simulator that reproduces recorded runs can be believed about the ones nobody has flown. Aircraft autopilots are certified that way, and John built the system that did it for Boeing."),
   ("A race, played back", 'WorldShepherd&rsquo;s ticket races are played back from the participants&rsquo; own logs: the same tickets, each claimant behind a link as slow as its own was, and the same losses at the same moments. <a href="worldshepherd.html">WorldShepherd</a>.')])
  + "<p>The network playback covers discovery, routing and who can reach whom. What an application did inside its own Role is in the record and is read there.</p>")
 + sec("Tested", "What was run.", '<p>Machines whose behaviour is known are recorded; the network is rebuilt from the files alone; the fault is replayed and must match. One line of the record is then falsified, and the playback must refuse it and name the machine: ' + lk("opt/frognet_semantic/simulation/test_flight_feed_oracle.py", "test_flight_feed_oracle.py") + ". A program&rsquo;s output and exit status are the same recorded and unrecorded: " + lk("opt/frognet_semantic/core/test_flight_oracle.py", "test_flight_oracle.py") + ".</p>"))

# ---- A protocol and a cipher of your own
_src = open(os.path.join(REPO, OWN, "own_channel.cpp"), encoding="utf-8").read()
_part = lambda a, b: _src[_src.index(a):_src.index(b)].rstrip("\n")
page("own-protocol.html", "Your own protocol and cipher on the wire, with working code | CroakOS",
 "Put a protocol and a cipher of your own on a CroakOS Role: four small functions, working code, and what a listener sees. Changed on a running Role while people talk, with nothing lost.",
 '<a href="security.html">Security</a> / Your own protocol and cipher', "Security &middot; your own", "Your own protocol. Your own cipher.",
 "What crosses the wire belongs to the Role, and you decide what it is. A protocol is two functions. A cipher is two more. This page has all four, working, and what happened when they were put on a Role while two people were talking through it.",
 '<section class="section"><div class="cta"><a class="button" href="#code">The code</a><a class="button alt" href="#live">Changed live</a><a class="button alt" href="security.html">The whole security model</a></div></section>'
 + sec("Why", "An attacker&rsquo;s tools only know what everybody uses.", "<p>Scanners, recorders and decoders are written for protocols that everybody has. A Role that speaks its own gives them nothing to recognize. It is inside the seal, so a listener does not see it. If the seal were ever broken, what is underneath is still a format that nobody else has.</p><p>It does not replace a sound cipher. It is one more thing an attacker does not have, and you can change it whenever you like.</p>")
 + sec("Where it goes", "Between the program and the wire.", table(["", "what happens", "whose it is"], [
   ["1", "A program writes a value. It does not know there is a network.", "the program&rsquo;s"],
   ["2", "Only what changed is taken from the message.", "the system&rsquo;s"],
   ["3", "<b>Your protocol packs it.</b>", "<b>yours</b>"],
   ["4", "<b>Your cipher seals it</b>, under a key each machine computes for itself.", "<b>yours</b>"],
   ["5", "It crosses on the one connection between the two machines, beside every other Role&rsquo;s.", "the system&rsquo;s"]]) + "<p>At the far end the same steps run backwards. Keys, key changes, order and delivery are done for you. Nothing you write touches a socket.</p>")
 + '<section class="section" id="code"><div class="sectionhead"><div class="kicker">The protocol</div><h2>Hide the one thing a listener can still see.</h2><p>A sealed frame shows its length and nothing else of use. This protocol takes that away as well. Every message leaves at a multiple of 1,024 bytes, so a short order and a long report look the same.</p></div>' + pre(_part("constexpr size_t BLOCK", "// ---- the cipher")) + "</section>"
 + sec("The cipher", "Two ciphers, one inside the other.", "<p>The message is sealed with AES-256-GCM, and the result is sealed again with ChaCha20-Poly1305, each under a key of its own. Both have to be broken to read anything. If one is found to be weak, the other still holds while you change it.</p>"
  + pre(_part("Bytes seal(const Bytes& key", "// ---- their names")) + "<p>These two are made from the well-tested ciphers every node already has. If you have to use a particular algorithm, or a key that comes from a device in your hand, this is where it goes.</p>")
 + sec("Their names", "Two lines make them choices.", pre('register_driver("padded", "PAD\\x01", pad, unpad);\nregister_protection("two-ciphers", seal, open);') + "<p>One script puts the file into the source tree and builds it into the library that every node loads. Install the result on every machine that carries the Role. From then on both names are in the administrator&rsquo;s list, beside the ones that ship.</p>")
 + sec("What a listener sees", "Five messages, five different sizes. One size on the wire.", table(["the message", "20 bytes", "21", "100", "345", "900"], [
   ["as shipped: <code>tcp</code>, AES-256-GCM", "55", "56", "136", "381", "936"],
   ["<code>padded</code>, <code>two-ciphers</code>", "1,076", "1,076", "1,076", "1,076", "1,076"]], "Bytes on the wire, measured with the library a node loads."))
 + '<section class="section" id="live"><div class="sectionhead"><div class="kicker">Changed live</div><h2>Put on a Role while two people talk.</h2><p>Three machines in the simulator, running the real proxy, daemon and memory. Two people talk through a memory on the third. The administrator gives four commands while they do:</p></div>'
  + pre("channel_admin.py set units --seal\nchannel_admin.py set units --protocol padded\nchannel_admin.py set units --algorithm two-ciphers\nchannel_admin.py set units --new-key")
  + "<p>This is what one of them saw. Every line was answered: 44 of 44.</p>"
  + pre("""12:11:44  line 13 from Seattle5    49 ms  tcp     not sealed
12:11:44  line 14 from Seattle5   209 ms  tcp     SEALED aes-256-gcm  key 1baa1a7b
12:11:48  line 21 from Seattle5    40 ms  padded  SEALED aes-256-gcm  key 1baa1a7b
12:11:52  line 27 from Seattle5   183 ms  padded  SEALED two-ciphers  key 2c8efe9e
12:11:55  line 34 from Seattle5    34 ms  padded  SEALED two-ciphers  key b897b036""")
  + "<p>Each change reached every machine in about half a second. No connection was closed. (What is shown of a key is its fingerprint.)</p></section>"
 + sec("What must be refused", "And is, by the code on this page.", '<ul><li>A message with one bit changed.</li><li>A message from a machine that holds another secret.</li><li>A message that is not sealed, sent to a Role that is.</li></ul><p>The example, the script that builds it and its test are in the repository: <a href="' + GH + "/tree/" + C + "/" + OWN + '">own-channel</a>.</p>')
 + sec("How far it goes", "Each Role decides for itself.", cards([
   ("One Role, not the network", "Your protocol is on the Role you put it on. The others go on as they were, on the same connection."),
   ("A site&rsquo;s own messages", 'In front of equipment that already exists, the protocol is learned from what the site says, and everything else is refused. <a href="brownfield.html">Existing sites</a>.'),
   ("Move it often", "The administrator changes the protocol, the cipher and the key by hand, and a program can give the same commands on a schedule. A recording made yesterday is of something that is no longer in use.")])))

# ---- LeapFrog
page("leapfrog.html", "LeapFrog: one script that runs across many machines and survives losing them | CroakOS",
 "LeapFrog runs one script across many machines and sites. Each step begins when the result of the one before it appears in shared memory, so the script carries on when machines are lost and when the network splits.",
 '<a href="how-it-works.html">How it works</a> / LeapFrog', "Design &middot; December 2026", "One script. Many machines. It carries on when they don&rsquo;t.",
 "A LeapFrog script is a list of steps in order, and each step can run on a different machine in a different city. The next step begins when the result of the one before it appears in shared memory. No program stays running to hold it together.",
 '<section class="section"><div class="cta"><a class="button" href="'+NEW+'docs/LEAPFROG.md">The design overview</a><a class="button alt" href="croakos-architecture.html">In the architecture, section 11</a><a class="button alt" href="roles.html">Roles</a></div></section>'
 + sec("An example", "A flood warning, across four sites.", table(["", "the step", "where"], [
   ["1", "The water passes its limit.", "the river gauge"], ["2", "The flood gate is closed, and says that it is closed.", "the pump house"],
   ["3", "The warning horn is sounded.", "the town"], ["4", "The gate is shown as closed.", "the command center"]])
  + "<p>Each of these is a Role with its own members and its own secret. The script does not know which machine will do a step. It says what is needed, and the network finds the machine.</p>")
 + sec("How it moves", "Four things happen for each step.", cards([
   ("The owner asks", "The machine that started the script owns it. It writes a request into its own shared memory: the Role it needs, what the step needs to run, and where to say how it is going."),
   ("One machine takes it", "The machines that serve that Role hold reads on such requests. One of them takes the step in a single operation that only one can win."),
   ("It does the work", "It says that it is running, and then that it is complete."),
   ("The owner goes on", "The owner holds a read on that answer. It wakes, records the result and asks for the next step, which may be another Role somewhere else.")])
  + "<p>This is how one Role calls on another without either knowing where the other is. A script that waits a week for a value uses nothing while it waits. Steps that do not depend on each other run at the same time.</p>")
 + sec("When something is lost", "The script goes on from what is there.", table(["what is lost", "what the script does"], [
   ["the machine running a step", "The owner asks again, and another machine takes it."],
   ["the machine holding the shared memory", "Another takes over. The owner and the machines doing the work write what they own again, and the script goes on."],
   ["the connection between two sites", "The owner goes on with the machines on its side."],
   ["nothing: the network came back together", "A step that ran on both sides has one identity and becomes one result."],
   ["the owner", "The script stops where it is. Started again, it reads the results already there and does not repeat them."]])
  + "<p>Every step has an identity, computed from the script, the step and what goes into it. Running it twice gives one result, not two. Some work must never happen twice, such as giving a dose of medicine. A Role marks such an action as once only, and if its outcome is not known, the script stops and asks a person.</p>")
 + sec("Who may run what", "A script carries no program of its own.", "<p>It can only ask for what a Role has already defined, inside the limits that Role sets. The administrator of each Role signs the list of scripts that may use it, and the owner of a script has to be a member of every Role it touches. Every running script can be seen and stopped.</p>")
 + sec("What it stands on", "The parts it is made of are running now.", table(["LeapFrog needs", "and CroakOS has"], [
   ["work handed to exactly one machine", '<a href="worldshepherd.html">2,000,000 tickets, each won once</a>, by machines in two cities'],
   ["a step that starts when a value appears", '<a href="programming.html">held reads</a>'],
   ["the best machine for a job, chosen without a vote", '<a href="roles.html">the same selection that places a Role&rsquo;s memory</a>'],
   ["to carry on after a split", '<a href="failure.html">owners write what they own again</a>'],
   ["a signature that only an administrator can make", '<a href="security.html">the administrator&rsquo;s key</a>']])
  + "<p>LeapFrog is a design of December 2026. Its script language and the program that runs a script are being built on these.</p>"))

# ---- NetworkWatch
page("networkwatch.html", "NetworkWatch: finding a compromised machine and cutting it off | CroakOS",
 "NetworkWatch recognizes a network that has been broken into, cuts it off from the others without waiting for a person, and lets an administrator put it back in one action if the alarm was false.",
 '<a href="security.html">Security</a> / NetworkWatch', "Design &middot; December 2026", "Find the compromised machine. Cut it off.",
 "Somebody breaks into a site and takes a machine. NetworkWatch recognizes it and takes away its connection to every other site, without waiting for a person. Everything else keeps running. If it was a false alarm, an administrator puts the site back in one action.",
 '<section class="section"><div class="cta"><a class="button" href="#now">What is in the system now</a><a class="button alt" href="security.html">The whole security model</a><a class="button alt" href="own-protocol.html">Your own protocol and cipher</a></div></section>'
 + sec("What a thief gets", "A machine, and nowhere to go with it.", "<p>A stolen machine holds its own tunnel key and the secrets of the Roles it carried. To use them, the thief needs a connection to the other sites. That connection is what NetworkWatch takes away.</p>")
 + sec("Proof", "Two signs act alone.", cards([
   ("The case was opened", "A sensor on the case, the door or the cabinet leaves its resting value. It is wired so that cutting the wire trips it too."),
   ("The wrong hardware", "A machine&rsquo;s identity is tied to its processor and its network card. A copied disk, or one moved into another machine, brings the right name on the wrong hardware."),
   ("Why these two", "Each is charged to the network whose own tunnel key carried it. An intruder who fakes one cuts off only the site they broke into.")]))
 + sec("Evidence", "The rest take two witnesses.", "<p>An honest machine can cause any of these, so it takes two different signs, seen from two different sites, to act.</p>" + table(["what is seen", "who sees it"], [
   ["its program files are not the same as everyone else&rsquo;s", "every other machine"],
   ["it restarted, and came back from another address", "the region host"],
   ["unsealed requests to a Role that is sealed", "any member of the Role"],
   ["frames that open under no key held here", "any machine"],
   ["requests for a Role it does not have", "any machine"],
   ["writes to a value that is not its own, or outside its limits", "the machine holding the memory"],
   ["messages that are not in the site&rsquo;s own protocol", "the node in front of the site"]])
  + "<p>One bad site cannot remove a good one, because it counts as one witness at most. A flood of alarms cannot take the system down, because after the first site is cut off on evidence, a person decides about the next.</p>")
 + sec("Cutting it off", "One file is moved.", "<p>The region host holds one file for each admitted site. NetworkWatch moves that file aside. The tunnel closes, the routes behind it go, and the other sites see an ordinary network event: Roles that were served there are served somewhere else, and their owners write their values again. Moving the file back restores the same key, address and routes.</p><p>That was tried on the region host&rsquo;s own code. The tunnel&rsquo;s owner was woken in 1.2 milliseconds, the other sites were not touched, and moving the file back restored the site exactly.</p>")
 + sec("Then a person decides", "Release it, or end it.", table(["", "who", "can it be undone"], [
   ["Cut off", "NetworkWatch, or an administrator", "yes"], ["Released", "an administrator", "yes"], ["Revoked for good", "an administrator, never the system", "no"]])
  + "<p>An unstaffed site can also be set to destroy its own secrets when its case is opened.</p>")
 + '<section class="section" id="now"><div class="sectionhead"><div class="kicker">In the system now</div><h2>What it stands on is running.</h2></div>' + table(["", "what it does", "the code"], [
   ["Only the administrator signs", "No machine holds anything that can change a Role&rsquo;s rules or let a machine in.", lk("opt/frognet_semantic/core/admin_signature.py", "admin_signature.py")],
   ["A machine that comes back waits", "A Role can require its administrator to approve every machine that returns after a restart or a split.", lk("opt/frognet_semantic/docs/RECONNECT-PER-ROLE-DESIGN-20261223.md", "how it works")],
   ["A site accepts only its own messages", "Anything else is refused before the equipment sees it, and the refusal is logged.", lk("opt/frognet_semantic/core/site_protocol.py", "site_protocol.py")],
   ["Revoking a site", "One command, and every region host in the organization has it.", "<code>fdf-org revoke</code>"],
   ["Every machine is watched and recorded", "What each one did, and who could hear it, second by second.", '<a href="logging.html">Logging and playback</a>']])
  + "<p>NetworkWatch is a design of December 2026. It joins these parts and adds the signs above.</p></section>")

# ---- Roles: the two every network has, and the Roles that ship
_two = (sec("Two that are always there", "The ControlRam and the SystemRam.", "<p>Every network has two Roles before anybody installs one. They are the memories the system itself works in. They are Roles like any other: each is held by one machine at a time, each moves when that machine goes, and the other machines find it by name.</p>"
  + table(["", "the ControlRam", "the SystemRam"], [
   ["what it is for", "what a machine needs <b>before</b> it can reach anything else", "everything the running network says about itself"],
   ["what is in it", "each Role&rsquo;s configuration, signed by its administrator; what each machine is made of, from which the SystemRam is chosen; how each machine can be reached", "what each machine can do for each Role; which machine serves each Role now; what each machine answered its administrator; what is written by ordinary programs with no Role of their own"],
   ["which machine holds it", "the one with the highest address. Every machine works that out alone, so there is nothing to ask and nobody to ask.", "the best equipped: installed memory, kind of disk, processors. Every machine reads the same facts and gets the same answer. How busy a machine is does not count, so it does not move about."],
   ["its name", "<code>databasehost_control.frognet</code>", "<code>databasehost.frognet</code>"],
   ["when its machine is gone", "the next highest address holds it, and the configurations are written into it again", "the next best holds it, and each machine writes again what it owns"]])
  + "<p>When any machine leaves, what it wrote in the SystemRam is removed, so a machine that is gone is not chosen for anything.</p><p>There are two because of the order things happen in. A machine that has just been switched on cannot look up where the SystemRam is, because the answer depends on facts it does not have yet. It can always work out the ControlRam from the addresses it sees. The ControlRam gives it those facts, and then it can find everything else.</p>")
 + sec("Both at work", "What happens when you install a Role.", table(["", "what happens", "where"], [
   ["1", "The first machine writes the Role&rsquo;s signed configuration.", "the ControlRam"],
   ["2", "Every machine that takes part writes what it can do for the Role.", "the SystemRam"],
   ["3", "Every machine reads those, does the same arithmetic, and names the same machine to hold the Role&rsquo;s memory.", "each machine, by itself"],
   ["4", "That machine starts the memory and says that it is serving it.", "the SystemRam"],
   ["5", "The participants were holding a read on that. They wake, and go to work.", "the Role&rsquo;s own memory"],
   ["6", "From here on the Role&rsquo;s own values, and its protocol, cipher and key, are in its own memory and nowhere else.", "the Role&rsquo;s own memory"]])
  + "<p>The traffic of these two is sealed the same way as a Role&rsquo;s, with a secret of its own, and its key is changed while the network runs. A Role that has to be beside the SystemRam says so in one line, as the Communicator and FrogTorch do.</p>"))
_R = lambda d: '<a href="' + GH + "/tree/" + C + "/" + d + '">code</a>'
_X = "opt/frognet_semantic/ribbit/examples/"
_ships = (sec("Examples", "Six that ship, and yours.", table(["the Role", "what it shows", ""], [
   ["<b>The skeleton</b>", "The smallest Role there is, and the one to copy. It uses the system&rsquo;s own memory host. Its program writes one value, holds a read and reads the others.", _R(_X + "skeleton-role")],
   ['<b><a href="worldshepherd.html">WorldShepherd</a></b>', "A memory with rules of its own. A ticket is given to one claimant, whoever else asks at the same moment. It names the values it writes and what to do when nobody is reading.", _R(_X + "worldshepherd")],
   ['<b><a href="communicator.html">The Communicator</a></b>', "A finished product made into a Role without changing its apps. It has two ports, a second program beside its memory, and it stays with the SystemRam.", _R(_X + "communicator")],
   ["<b>FrogNet Kart</b>", "A game for several players. A service runs beside the platform&rsquo;s own memory host, and the administrator sets how many players start a race.", _R("opt/fdf/src/fdf-source/rinab/kart")],
   ["<b>MQTT</b>", "A stock server made into a Role: Mosquitto, with its own clients on its own port, now with a seal and a machine to move to.", _R(_X + "mqtt")],
   ['<b><a href="psychedelic-frogtorch.html">FrogTorch</a></b>', "The machines training one AI model coordinate through one Role&rsquo;s memory.", _R(_X + "pytorch")],
   ['<b>Your own</b>', "Copy the skeleton. Change the name, and what it writes.", '<a href="' + NEW + BLD + '">how</a>']]))
 + sec("The smallest one, inside", "What a participant&rsquo;s program does.", "<p>This is the heart of the skeleton&rsquo;s, shortened. It finds the Role&rsquo;s memory by name, writes its own value, reads the others and holds a read for what comes next. When the memory moves, the loop comes round and it does the same in the new one.</p>"
  + pre("""while True:
    seen = fdf_appram.wait_served("skeleton", "general", seen)   # held until the memory is served
    ram  = fdfram.Ram(fdf_appram.where("skeleton", "general"))   # by name, from this machine's hosts file
    try:
        ram.write("skeleton", "member", me, mine)                # its own, which nobody else writes
        first = ram.read("skeleton", "member")                   # everybody's, as it is now
        last = max(c["id"] for c in first)
        while True:
            for c in ram.read("skeleton", "member", after=last, wait_s=fdfram.HOLD_S):
                last = max(last, c["id"])
                print(c["instance"], c["bag"])                   # somebody wrote
    except fdfram.RamError:
        pass                                                     # the memory is gone from there""")))
_a = '<section class="section"><div class="sectionhead"><div class="kicker">5 &middot; Administer'; t = rd("roles.html"); assert t.count(_a) == 1, t.count(_a)
_b = '<div class="card"><h3>Six that ship</h3><p>WorldShepherd, the Communicator, FrogNet Kart, MQTT, FrogTorch and the skeleton are all packaged this way.</p></div>'; assert t.count(_b) == 1
_c = '<section class="section"><div class="sectionhead"><div class="kicker">More than one'; assert t.count(_c) == 1
t = t.replace(_b, '<div class="card"><h3>One can call another</h3><p>A step in one Role asks for work from another without knowing where it is. <a href="leapfrog.html">LeapFrog</a>.</p></div>')
t = t.replace(_c, _ships + _c)
_d = '<section class="section"><div class="sectionhead"><div class="kicker">1 &middot; Define'; assert t.count(_d) == 1; wr("roles.html", t.replace(_d, _two + _d))
sub("roles.html", '<a class="button alt" href="security.html">How a Role is secured</a>', '<a class="button alt" href="own-protocol.html">Its own protocol and cipher</a><a class="button alt" href="security.html">How a Role is secured</a>')

# ---- The ways in
sub("security.html", "</main>", sec("Further", "What you can add, and what watches.", cards([
   ('<a href="own-protocol.html">Your own protocol and cipher</a>', "Four small functions, working code, and a Role changed to them while people were using it."),
   ('<a href="networkwatch.html">NetworkWatch</a>', "Finding a machine that has been broken into, and cutting its site off from the others."),
   ('<a href="logging.html">Logging and playback</a>', "What every machine records, and running it again.")])) + "</main>")
sub("features.html", "</main>", sec("Record and playback", "It says what it did, and does it again.", '<ul><li>Every program and every machine records what it does, without being asked.</li><li>Records from any number of machines are read as one, in time order.</li><li>A recorded run is rebuilt in the simulator, and the failure happens again.</li><li>A fault can then be left out, or another added.</li></ul><p><a href="logging.html">Logging and playback</a> &middot; <a href="own-protocol.html">Your own protocol and cipher</a> &middot; <a href="leapfrog.html">LeapFrog</a> &middot; <a href="networkwatch.html">NetworkWatch</a></p>') + "</main>")
sub("simulator.html", "<code>flight_feed.py</code> rebuilds the network from those files, runs the fault again, and says whether it was reproduced. Add another failure to it and see what would have happened.", '<code>flight_feed.py</code> rebuilds the network from those files, runs the fault again, and says whether it was reproduced. Add another failure to it and see what would have happened. <a href="logging.html#playback">Playback</a>.')
t = rd("technicalhome.html"); _k = "<tr><td>Run a service</td>"
if _k not in t: _k = "<tr><td><b>Run a service</b></td>" if "<tr><td><b>Run a service</b></td>" in t else None
assert _k, "technicalhome: the row 'Run a service'"
_i = t.index("</tr>", t.index(_k)) + 5
t = t[:_i] + "".join("<tr><td>%s</td><td>%s</td><td><a href=\"%s\">%s</a></td></tr>" % r for r in (
   ("Say what happened", "Every program and machine records what it does. A recorded run is played back in the simulator, where the failure happens again.", "logging.html", "Logging"),
   ("Carry a job across machines", "A script&rsquo;s next step starts when the last one&rsquo;s result appears, on whichever machine can do it.", "leapfrog.html", "LeapFrog"))) + t[_i:]
_k2 = '<a class="button alt" href="tests.html">Everything that must be refused, with its test</a>'; assert t.count(_k2) == 1
wr("technicalhome.html", t.replace(_k2, '<a class="button alt" href="own-protocol.html">Your own protocol and cipher</a>' + _k2 + '<a class="button alt" href="networkwatch.html">NetworkWatch</a>'))

# The bar and the footer as technical.py left them on the other pages
for f in ("logging.html", "own-protocol.html", "leapfrog.html", "networkwatch.html"):
    t = rd(f).replace('<a href="technicalhome.html">Specification</a>', '<a href="technicalhome.html">Technical</a>')
    a = '<a href="technicalhome.html">Technical</a><a href="magnum-croakus.html">Magnum Croakus</a>'; assert t.count(a) == 1, f
    wr(f, t.replace(a, '<a href="technicalhome.html">For engineers</a><a href="specification.html">Specification</a><a href="magnum-croakus.html">Magnum Croakus</a>'))
