# 20261230c -- what the system does and what tests it; a Role from definition to running; a device on any network; the
# simulator's page brought to date. Run by build_site.py, in its names.
import json as _j, runpy as _rp
_f = _rp.run_path(os.path.join(REPO, "docs/features/features.py")); _N, _NG, _IDX, _R, _T = _j.load(open("/tmp/fcount.json"))
q2 = lambda x: html.escape(x, quote=False).replace("'", "&rsquo;")
BLD = "opt/frognet_semantic/docs/BUILDING-A-ROLE.md"; WIFI = "opt/fdf/src/fdf-source/rinab/tools/netns-public-wifi-test.sh"
code = lambda t: '<div class="code">' + html.escape(t) + "</div>"
cards = lambda L: '<div class="grid3">' + "".join('<div class="card"><h3>' + h + "</h3><p>" + p + "</p></div>" for h, p in L) + "</div>"

# ---- What it does
page("features.html", "What the system does, and the test for each part | CroakOS",
 "Every capability of CroakOS in one page: finding the network, joining it, sealing it, sharing memory, running Roles, moving work when a machine dies, and what each part refuses.",
 '<a href="how-it-works.html">How it works</a> / What it does', "The whole system", "What it does, from end to end.",
 "Each line on this page is tied to a name written in the code beside what does it. The repository holds the full list, with the code and the tests for each.",
 '<section class="section"><div class="cta"><a class="button" href="tests.html">What it has been put through</a><a class="button alt" href="' + NEW + 'docs/FEATURES.md">Each one, with its code and tests</a><a class="button alt" href="' + NEW + 'docs/FEATURE-INDEX.md">All ' + format(_IDX, ",") + " named features</a></div></section>"
 + sec("One path through it", "From nothing to a system that survives.", table(["", "what happens", "read"], [
  ["1", "A few machines are switched on. They find each other, agree on every route, and work out which of them holds the memory.", '<a href="five-minutes.html">Five minutes</a>'],
  ["2", "An organization&rsquo;s service is defined as a Role and installed with one command on each machine that takes part.", '<a href="roles.html">A Role</a>'],
  ["3", "An existing site joins through one node at its edge. Its equipment is not changed, and anything that is not one of its own messages is refused.", '<a href="brownfield.html">Existing sites</a>'],
  ["4", "People join from a caf&eacute; or on cellular, on Android and Windows.", '<a href="any-network.html">Any network</a>'],
  ["5", "The administrator changes the protocol, the cipher and the key while everybody works.", '<a href="security.html">Security</a>'],
  ["6", "The machine holding the memory dies. Another takes over, each participant writes what it owns into it, and the work goes on.", '<a href="worldshepherd.html">Two million tickets</a>'],
  ["7", "The network is cut in two. Both halves work. They meet again and are one.", '<a href="failure.html">Splits and recovery</a>'],
  ["8", "What happened is read back from the machines&rsquo; own recordings and run again in the simulator.", '<a href="simulator.html">The simulator</a>']]))
 + "".join(sec("", q2(h), '<ul>' + "".join("<li>" + q2(w) + "</li>" for w, _ in L) + "</ul>") for h, L in _f["F"])
 + sec("Building on it", "The programming, the conversions, and the work with AI.", cards([
  ('<a href="programming.html">Programming with shared memory</a>', "Each participant writes what it owns, holds a read on what it depends on, and acts when that changes. The memory is the interface between programs."),
  ('<a href="converting.html">Converting a system</a>', "How an existing system is taken apart into who owns what, and what is left when the plumbing is gone. It is judged by its own tests."),
  ('<a href="conversions.html">The conversions</a>', "Redis, Mosquitto, lispers.net, Meshtastic, PyTorch, WorldShepherd, OpenEOC and others, with what each one measured."),
  ('<a href="method.html">The method</a>', "One AI writes all the code, others review it, and acceptance tests decide. How the work is directed and where it goes wrong."),
  ('<a href="ai-velocity.html">What that produced</a>', "The amount of work, by date, from the repository."),
  ('<a href="how-to-think-like-a-frog.html">How to think like a frog</a>', "The way of thinking the system asks of a programmer.")])))

# ---- Tests
page("tests.html", "What it has been put through: scale, failure, and attack | CroakOS",
 "The stress CroakOS has been under, on real machines and in the simulator, and the things that must be refused with the test for each.",
 '<a href="evidence.html">The record</a> / Tests', "Under stress", "What it has been put through.",
 "A test of a system like this has two halves: what must work, and what must not. There are " + format(_N) + " test programs written for it, and " + format(_NG) + " of them also check something that has to be refused, damaged or made to fail.",
 '<section class="section"><div class="cta"><a class="button" href="simulator.html">Run them yourself</a><a class="button alt" href="' + NEW + 'docs/TESTS.md">Every test</a><a class="button alt" href="evidence.html">The record of results</a></div></section>'
 + sec("Load and failure", "What had to keep working.", table(["what was done to it", "what happened", "where"], [
  ["2,000,000 single-use tickets, seven machines in Seattle and New York competing for them", "each won exactly once; 9,572 claims a second", 'real machines &middot; <a href="worldshepherd.html">WorldShepherd</a>'],
  ["1,000,000 tickets, with the memory moved to another machine five times and the protocol, cipher and key changed", "none won twice; 3,482 left with nobody, and the cause fixed in the next build", 'real machines &middot; <a href="worldshepherd.html">WorldShepherd</a>'],
  ["200 machines join at once, and every one of 40,000 paths is walked", "0 wrong; the whole network in 6.4 seconds", '<a href="simulator.html">simulator</a>'],
  ["20 networks recorded on real hardware, with links cut, exits lost, machines moved and slow links", "every pair that can be reached is reached, and between sites only through the region host", '<a href="simulator.html">simulator</a>'],
  ["A video call on a link cut to 100 kb/s", "the picture gets smaller, the sound goes on, and the picture comes back with the link", 'real devices &middot; <a href="communicator.html">Communicator</a>'],
  ["Wi-Fi to cellular while a page is open", "read again after 16 to 21 ms at the same address", '<a href="any-network.html">namespaces</a>'],
  ["Cipher, key and protocol changed while a Role works", "nothing lost; 92 of 92 checks", 'simulator &middot; <a href="security.html">Security</a>'],
  ["Redis&rsquo;s, Mosquitto&rsquo;s, lispers.net&rsquo;s and Meshtastic&rsquo;s own tests", "run against the converted systems, and reported line by line", '<a href="conversions.html">Conversions</a>']]))
 + sec("Refusals", "What had to be refused.", table(["what is tried", "what happens", ""], [[q2(a), q2(b), lk(f, "the test")] for a, b, f, _ in _f["NEG"]]))
 + sec("Found by testing", "A fault of its own, and what became of it.", "<p>On 30 December 2026 the caf&eacute; test showed that when two devices logged in at the same moment, one of them could wait ten seconds and have to begin again. Every device with the same join line knocks with the same key, and the region host answered whichever had used it last. Each try is now a handshake of its own. Eight devices together went from 25 seconds and five abandoned logins to at most 9.3 seconds and none. The test stays, so it cannot come back unseen.</p>")
 + sec("Run them", "On one Linux machine.", code("bash opt/frognet_semantic/simulation/setup.sh --netns\nbash opt/frognet_semantic/simulation/quickstart.sh") + '<p>The first prepares the machine and asks before it installs anything. The second takes about a minute once it has built the programs. <a href="simulator.html">How to use the simulator</a>.</p>'))

# ---- A Role
sk = "opt/frognet_semantic/ribbit/examples/skeleton-role"
page("roles.html", "A Role: how it is defined, installed and spread to every machine | CroakOS",
 "A Role is a service with its own memory, participants, protocol, cipher and key. How one is defined in a file, packaged, installed with one command, adopted by every other machine, moved when a machine fails, and administered.",
 '<a href="how-it-works.html">How it works</a> / A Role', "Programming &middot; Roles", "A Role, from a file to a running service.",
 "A Role is a service. It has a memory, the machines that take part in it, and a protocol, cipher and key of its own. A machine that is not in a Role knows nothing about it. This page follows one from its definition to every machine that runs it.",
 '<section class="section"><div class="cta"><a class="button" href="' + NEW + BLD + '">Building a Role, in full</a><a class="button alt" href="' + GH + "/tree/" + C + "/" + sk + '">The smallest Role there is</a><a class="button alt" href="security.html">How a Role is secured</a></div></section>'
 + sec("1 &middot; Define", "One file says what it is.", "<p>A Role is a directory with a <code>role.json</code> in it. This is most of the skeleton&rsquo;s:</p>"
  + code('{\n "role": "skeleton",\n "name": "Skeleton Role",\n "build": "VERSION",\n "rams": {"general": {}},\n "transport": "shared",\n "install": "node/install.sh",\n "configuration": {"partition": "relocate", "login": false},\n "settings": {"greeting": "hello"}\n}')
  + table(["it says", "which means"], [
   ["<code>rams</code>", "the memories it has. An empty one uses the system&rsquo;s own memory host. Naming a program there gives the Role a memory with rules of its own, decided at every write."],
   ["<code>transport: shared</code>", "its traffic crosses on the node&rsquo;s one connection, sealed under the Role&rsquo;s own key"],
   ["<code>partition</code>", "what happens when the machine holding the memory is gone: <code>relocate</code> puts it on another participant, <code>fail</code> stops the Role until that machine is back"],
   ["<code>settings</code>", "its own settings, which its administrator changes while it runs"],
   ["<code>ports</code>", "the ports of a program that already exists. The program is not changed. What it sends goes out under the Role."],
   ["<code>select</code>", "what a machine needs to hold the memory, such as memory size, a disk, or being the machine that holds the system&rsquo;s"]]))
 + sec("2 &middot; Install", "One command, the same on every machine.", "<p>The Role is packed once for each kind of machine. On each machine that will take part:</p>"
  + code("cd / && tar xvzf - < /tmp/skeleton-role-node-<build>-<arch>.tgz\n/opt/fdf/bin/fdf-app install skeleton --admin USER:PASSWORD")
  + "<p>It then asks for the Role&rsquo;s secret phrase, which is something a person can remember. The phrase is stretched into the secret that stays on that machine. Neither one is sent anywhere. A machine knows the phrase was right because the Role opens.</p>")
 + sec("3 &middot; Spread", "The first machine writes it. The others adopt it.", cards([
   ("One configuration", "The first install writes the Role&rsquo;s configuration into the network&rsquo;s memory, signed by its administrator. Every later install finds it there and adopts it. Nothing is copied from machine to machine by hand."),
   ("Signed", "Every participant can check the administrator&rsquo;s signature. None of them can make one. A configuration that was changed by anybody else is not taken."),
   ("Changes arrive by themselves", "Each participant holds a read on the configuration. When the administrator changes it, every one of them has it at once and says so in the Admin app."),
   ("The secret does not travel", "A phone takes it by scanning a QR code on the screen of a machine that has it. A device on a node&rsquo;s own network does not need it."),
   ("A new machine", "It is installed the same way at any time, takes the same configuration, and can hold the memory if the election names it."),
   ("A machine that comes back", 'The Role says whether it is let straight in or waits for its administrator. <a href="' + NEW + 'opt/frognet_semantic/docs/RECONNECT-PER-ROLE-DESIGN-20261223.md">How</a>.')]))
 + sec("4 &middot; Run", "Where the memory is, and what happens when that changes.", "<p>Each participant writes what it is capable of. Every machine reads the same facts, does the same arithmetic, and gets the same answer, so there is no vote and nobody to ask. The machine that is named serves the memory, and every machine&rsquo;s hosts file calls it <code>skeletonHost.frognet</code>.</p><p>When that machine goes, the others compute the next one. The new memory is empty. Each participant does three things, in this order:</p>"
  + cards([("Write", "It writes what it owns, from the copy it keeps outside the memory."), ("Hold", "It sets its held reads."), ("Read", "It reads what the others wrote.")])
  + "<p>A participant sees one thing when this happens: its socket closed. A machine that is slow is slow, and nothing is moved for that.</p>")
 + sec("5 &middot; Administer", "One Admin app for every Role.", table(["tab", "what the administrator does there"], [
   ["General", "sees every participant and whether it has the current configuration"],
   ["Channel and RAM", "changes the protocol, the cipher and the key, and puts the memory on a named machine"],
   ["Metrics", "watches every machine and the numbers each memory reports"],
   ["The Role&rsquo;s own", "changes the settings the Role declared, and sees whatever panels it adds"]], "The same app on Windows and Android. A Role adds nothing to be in it."))
 + sec("More than one", "Roles share what they should and nothing else.", cards([
   ("One connection", "Every Role between two machines crosses on one connection, each under its own protocol, cipher and key. A listener cannot tell which one is speaking."),
   ("A narrower view", "A second Role can use the same memory and offer only some of its operations. The people who should see less are given that one."),
   ("Six that ship", "WorldShepherd, the Communicator, FrogNet Kart, MQTT, FrogTorch and the skeleton are all packaged this way.")]))
 + sec("Tested", "What was run.", '<p>The skeleton is installed on three machines by the one command; its memory is served where the election says; two participants write, hold and read; the serving machine is stopped; another is named and each writes its own again. WorldShepherd, the Communicator, the kart and MQTT are each installed and moved the same way: ' + lk("opt/fdf/src/fdf-source/rinab/tools/test_fdf_app.py") + ". The port, the seal, a machine outside the Role and a memory that is killed: " + lk("opt/frognet_semantic/simulation/role_port_tier.py") + ".</p>"))

# ---- Any network
page("any-network.html", "A phone or laptop on any network: the caf&eacute;, cellular, home | CroakOS".replace("&eacute;", "e"),
 "How an Android phone or a Windows laptop joins its own network from a cafe's Wi-Fi or a cellular carrier through one outward UDP port, what a stranger on the same Wi-Fi can see, and what was tested.",
 '<a href="how-it-works.html">How it works</a> / Any network', "Android and Windows", "Your network, from a caf&eacute;.",
 "You sit down, join the Wi-Fi, and have your own network: its machines, its services, a call home. The person at the next table can record everything your device sends and read none of it. Then you walk out, the phone goes to cellular, and it keeps working.",
 '<section class="section"><div class="cta"><a class="button" href="' + NEW + 'docs/ANY-NETWORK.md">The full guide</a><a class="button alt" href="' + NEW + WIFI + '">The test</a><a class="button alt" href="communicator.html">The Communicator</a></div></section>'
 + sec("How", "One port, outward.", cards([
   ("The caf&eacute; opens nothing", "The device starts one UDP conversation with its region host. The router forwards nothing and is told nothing, and the device listens on nothing."),
   ("The region host shows one port", "Its tunnel&rsquo;s. The memory, the door where devices log in, and everything else are reached only from inside."),
   ("The device has its own key", "It makes the key itself and never sends it. It logs in with what its administrator gave it, often a QR code with a user and a password."),
   ("A Role is sealed again, inside", "The tunnel protects what crosses the caf&eacute;. The Role&rsquo;s own protocol, cipher and key protect it from every machine that is not in the Role."),
   ("At home it does less", "On the Wi-Fi of one of your own nodes the device makes no tunnel. It is already there."),
   ("It keeps its address", "From Wi-Fi to cellular the device is the same participant at the same address. Nothing is typed.")]))
 + sec("30 December 2026", "The caf&eacute;, tested.", "<p>The region host, its door, the member and the packet engine are the real programs, and the member and the engine are the ones the Android app and the Windows bridge run. The caf&eacute;, the carrier, the home router and the other customer are Linux network namespaces, each router doing its own NAT.</p>"
  + table(["what was done", "what happened"], [
   ["From the caf&eacute;, 1,032 TCP ports of the region host were tried", "none answered"],
   ["Two devices logged in from behind two different routers", "1.8 to 2.6 seconds; no port was opened on either router"],
   ["Another customer recorded the caf&eacute;&rsquo;s air", "only the tunnel&rsquo;s packets, and no word of the page or the request for it"],
   ["That customer tried to reach both devices", "reached neither"],
   ["The Wi-Fi went and cellular came up", "the page was read again after 16 to 21 ms, at the same address"],
   ["A device was stolen and its administrator revoked it", "cut off in about 1.1 seconds, and refused when it logged in again. The other device went on."],
   ["The caf&eacute; blocked UDP", "the device did not join, and said so"],
   ["Eight more devices logged in at the same moment", "all eight were in, the last after 3.4 to 9.3 seconds"]], "Nine checks, passed in each of nine runs."))
 + sec("On real devices", "October and November 2026.", table(["", ""], [
   ["7 October", "A Windows laptop behind a NAT, through a rented server: video at 850&times;480 and 24 frames a second in 400 to 800 kb/s."],
   ["11 October", "A Windows PC off the network reached a node by ping and SSH through the bridge."],
   ["12 October", "An Android phone and a Windows desktop in a call at 1280&times;720 and 20 frames a second."],
   ["27 November", 'An Android phone and a Windows desktop in a call while its cipher, key and protocol were changed. <a href="watch.html">Watch</a>.']]))
 + sec("Set it up", "The region host, once.", code("fdf-region-create AREA PUBLIC_IP\n\nfdf-org level Team --password --reach open\nfdf-org user Team alice        # asks for alice's password\nfdf-org line Team              # prints the join line and its QR code") + "<p>Any machine every device can reach will do; a small rented server is enough. For one device by name, <code>fdf-identity PHONE1 --leaf</code> on any node prints a line that is that device&rsquo;s key and address. It is a secret.</p>")
 + sec("Android", "Paste the line or scan the code.", "<p>Build the app from <code>opt/fdf/src/frognet-android</code> in Android Studio, or with <code>./gradlew :app:assembleDebug</code>. Paste the line or scan the QR code, press Start, and allow the VPN when Android asks. It joins again by itself when the phone starts.</p>")
 + sec("Windows", "One command, as Administrator.", code("setup.cmd fdfinv1.<...>               the line fdf-identity printed\nsetup.cmd fdfenroll1 URL APP USER     an Admin app's line; it asks for the password") + "<p><code>make_package.sh</code> in <code>opt/fdf/src/frognet-android/windows</code> builds the zip. <code>setup.cmd</code> checks what it needs before it changes anything, and makes a task that starts the member with Windows. <code>setup.cmd remove</code> takes it away.</p>")
 + sec("Stolen or lost", "One command at the region host.", code("fdf-org list\nfdf-org revoke NAME") + "<p>The device is cut off everywhere the organization has a region host, and refused when it tries again. Remove its user as well, or change the password, since whoever has the device may know it.</p>"))

# ---- The simulator, to date
SIMP = "simulator.html"; t = rd(SIMP); i = t.index('<section class="section" id="run">'); j = t.index('<section class="section"><div class="sectionhead"><div class="kicker">The tiers</div>')
rows = [("200 machines form one network, and all 40,000 paths are checked", "$PY simulation/s_scale_tier.py --bin $BIN --S 200"), ("one network recorded on hardware, on slow links", "$PY simulation/s_topo_tier.py --bin $BIN --only topo_asym_three_sites --links mixed --out /tmp/st"),
 ("nodes talking through every proxy and daemon", "sudo $PY simulation/wire_between_machines_tier.py --topology trial3 --transport chorus"), ("existing sites joined, and a site that refuses what is not its own", "sudo $PY simulation/brownfield_insertion_tier.py"),
 ("a Role&rsquo;s port, seal and memory, and 20,000 tickets fought over", "sudo $PY simulation/role_port_tier.py"), ("one Role over three protocols, its cipher and key changed as it runs", "sudo $PY simulation/roles_exercise_tier.py --step test --run all"),
 ("an administrator&rsquo;s changes while the network is split", "sudo $PY simulation/admin_state_tier.py"), ("everything, in about an hour on two cores", "$PY simulation/run_all.py")]
t = t[:i] + '<section class="section" id="run"><div class="sectionhead"><div class="kicker">Use it</div><h2>One Linux machine, two commands.</h2></div>' + code("git clone https://github.com/FawcettJohnW/FrogNet-Living-Network && cd FrogNet-Living-Network\nbash opt/frognet_semantic/simulation/setup.sh --netns\nbash opt/frognet_semantic/simulation/quickstart.sh") + "<p><code>setup.sh</code> says what is missing, asks once, and installs it. <code>quickstart.sh</code> builds the programs the first time and then takes about a minute: machines at three sites become one network, links and exits are lost and come back, machines leave and return, and after each of those every path between every pair is checked.</p></section>" \
 + sec("One part at a time", "Choose what to see.", code("cd opt/frognet_semantic\nexport PYTHONPATH=$PWD FROGNET_PROXY_ROOT=$PWD FROGNET_BIN_ROOT=$PWD/../../usr/local/bin\nPY=~/.frogsim/venv/bin/python3; BIN=../fdf/src/fdf-source/rinab/build/static") + table(["to see", "run"], [[a, "<code>" + b + "</code>"] for a, b in rows]) + "<p>Each check prints <code>PASS</code> or <code>FAIL</code> with what was asked and what was seen. <code>--keep</code> leaves the machines up at the end, so that you can go into one and look.</p>") \
 + sec("Bring your own", "Your network, your failure, your Role.", cards([("Your network", "Networks are JSON files in <code>simulation/baselines</code>: the machines and what connects them. Copy one and change it."), ("What happened to you", "Every node records its own calls. <code>flight_feed.py</code> rebuilds the network from those files, runs the fault again, and says whether it was reproduced. Add another failure to it and see what would have happened."), ("Your Role", '<code>role_port_tier.py</code> is the example to copy. <a href="roles.html">How a Role is made</a>.')]) + '<p><a href="' + NEW + 'docs/SIMULATOR.md">The simulator&rsquo;s guide</a> &middot; <a href="tests.html">What it has been put through</a> &middot; <a href="' + NEW + 'docs/TESTS.md">every test</a></p>') + t[j:]
t = t.replace('<tr><td>5</td><td>the semantic proxy data plane', '<tr><td>5, wire</td><td>December: nodes to nodes through every proxy and daemon over TCP, Chorus and OpenQASM; Roles and their channels; an administrator&rsquo;s changes across a split; existing sites and their own protocol</td></tr><tr><td>5</td><td>the semantic proxy data plane')
assert t.count("Fourteen systems already built on it") == 1; t = t.replace("Fourteen systems already built on it", "Fifteen systems already built on it")
wr(SIMP, t)

# ---- Run it: the devices
R_ = "run-it.html"; t = rd(R_); i = t.index('<section class="section"><div class="sectionhead"><h2>Windows bridge.</h2>'); j = t.index('<section class="section"><div class="sectionhead"><h2>Observe the network you actually joined.</h2>')
t = t[:i] + '<section class="section"><div class="sectionhead"><h2>Windows.</h2></div><p>Build <code>fdf-windows-&lt;build&gt;.zip</code> with <code>opt/fdf/src/frognet-android/windows/make_package.sh</code> and unzip it on the PC. On a node, <code>fdf-identity PC1 --leaf</code> prints the PC&rsquo;s line. In a terminal opened as Administrator:</p><pre class="code"><code>setup.cmd fdfinv1.&lt;...&gt;\n\n# In another terminal:\nfdf-bridge.cmd ask status\nfdf-bridge.cmd ask comms</code></pre><p>It checks what it needs first, then starts the member with Windows. <code>setup.cmd remove</code> takes it away.</p></section>' \
 '<section class="section"><div class="sectionhead"><h2>Android.</h2></div><p>Build the app from <code>opt/fdf/src/frognet-android</code> in Android Studio, or with <code>./gradlew :app:assembleDebug</code>. Paste the line from <code>fdf-identity PHONE1 --leaf</code>, press &ldquo;Use invitation&rdquo;, then Start, and allow the VPN when Android asks. The Communicator button opens calls and chat.</p><p>Both work from a caf&eacute; or on cellular: <a href="any-network.html">a phone or laptop on any network</a>.</p></section>' + t[j:]
wr(R_, t)
sub(R_, "opt/fdf/windows/bridge/</td>", "opt/fdf/src/frognet-android/windows/</td>"); sub(R_, "Administrator terminal; amd64 wintun.dll from its authors.", "Administrator terminal, 64-bit Windows; the line from fdf-identity.")

# ---- Ways in
sub("how-it-works.html", '<p class="reveal" style="color:var(--mist-dim, #aec1bd)">Also: ', '<p class="reveal" style="color:var(--mist-dim, #aec1bd)">Each part, in full: ' + ", ".join('<a href="%s" style="color:var(--amber, #3DBA6A)">%s</a>' % x for x in (("features.html", "everything it does"), ("roles.html", "a Role, from a file to a running service"), ("any-network.html", "phones and laptops from a caf&eacute;"), ("brownfield.html", "existing sites"), ("tests.html", "what it has been put through"))) + '.</p>\n<p class="reveal" style="color:var(--mist-dim, #aec1bd)">Also: ')
for f, a, b in (("programming.html", "</main>", sec("As a service", "Put it in a Role.", '<p>A program that shares memory this way becomes a service by being made a Role: a memory of its own, a protocol, cipher and key of its own, and one command to install it anywhere. <a href="roles.html">A Role, from a file to a running service</a>.</p>') + "</main>"),
 ("communicator.html", "</main>", sec("From anywhere", "A call from a caf&eacute;.", '<p>The phone and the laptop reach the Communicator from any Wi-Fi or on cellular, through one outward port. <a href="any-network.html">How, and what a stranger on the same Wi-Fi can see</a>.</p>') + "</main>")): sub(f, a, b)

wr("assets/site.css", rd("assets/site.css").rstrip() + "\n/* 30 Dec 2026: a block of commands keeps its lines */\ndiv.code{white-space:pre-wrap;overflow-wrap:anywhere}\npre.code{overflow-x:auto}\n")

t = rd("croakos-architecture.html"); assert 'href="ANY-NETWORK.md"' in t and 'href="FEATURES.md"' in t
wr("croakos-architecture.html", t.replace('href="ANY-NETWORK.md"', 'href="any-network.html"').replace('href="FEATURES.md"', 'href="' + NEW + 'docs/FEATURES.md"'))
sub("index.html", '<a class="button alt" href="the-case.html">Why nothing else does i', '<a class="button alt" href="features.html">Everything it does</a><a class="button alt" href="tests.html">What it has been put through</a><a class="button alt" href="the-case.html">Why nothing else does i')

# Three pages load these and are blank or half drawn without them. They were left behind when the site moved; from the
# repository's history: the-13-shifts, frognet-living-network, frognet-for-farsight-ugvs
for x in ("shifts-video.jsx", "deck-stage.js", "deck-scenes.jsx"): shutil.copy(os.path.join(REPO, "docs/site-2026-12-30/files", x), os.path.join(DST, x))

t = rd("technicalhome.html"); assert t.count("document of 29 November 2026") == 1; wr("technicalhome.html", t.replace("document of 29 November 2026", "document of 30 December 2026"))
# The way to TechnicalHome is the first thing on the front page
TALK = '<a class="talkbanner" href="croakos-talk.html">From the IETF 127 CroakOS talk? Start here &rarr;</a>'; TECH = '<a class="techbanner" href="technicalhome.html">Technical users click here &rarr;</a>'
sub("index.html", TALK + TECH, TECH.replace("Technical users click here &rarr;", '<strong>Technical users click here &rarr;</strong><span>How it works, what is exposed, the code, and how to run it</span>') + TALK)
wr("assets/site.css", rd("assets/site.css").rstrip() + "\n/* 30 Dec 2026: the way to TechnicalHome */\nmain>.techbanner{display:block;padding:26px 20px;text-align:center;line-height:1.3}.techbanner strong{display:block;font-size:30px;letter-spacing:0}.techbanner span{display:block;margin-top:6px;font-size:17px;font-weight:600;letter-spacing:0}.techbanner:hover strong,.techbanner:focus-visible strong{text-decoration:underline}@media(max-width:700px){main>.techbanner{padding:20px 16px}.techbanner strong{font-size:24px}.techbanner span{font-size:16px}}\n")

# John, 30 December 2026: the one line that is added to the privacy page
sub("privacy.html", "and I've built it that way on purpose.", "and I've built it that way on purpose. I do run site analytics based on the Apache server logs, and nothing more.")

exec(compile(open(os.path.join(REPO, 'docs/site-2026-12-30/technical.py'), encoding='utf-8').read(), 'technical.py', 'exec'))
exec(compile(open(os.path.join(REPO, 'docs/site-2026-12-30/visitor_paths.py'), encoding='utf-8').read(), 'visitor_paths.py', 'exec'))
exec(compile(open(os.path.join(REPO, 'docs/site-2026-12-30/pages_d.py'), encoding='utf-8').read(), 'pages_d.py', 'exec'))
exec(compile(open(os.path.join(REPO, 'docs/site-2026-12-30/pages_e.py'), encoding='utf-8').read(), 'pages_e.py', 'exec'))

# The last thing on a page: site_counts.py says what it is for
import base64 as _b
open(os.path.join(DST, "assets/end.gif"), "wb").write(_b.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"))
for f in pages():
    t = rd(f)
    if 'http-equiv="refresh"' in t or os.sep in f: continue
    img = '<img loading="lazy" width="1" height="1" alt="" src="assets/end.gif?page=' + f + '">'      # loading before src: React sets them in this order
    k = max(t.rfind("</x-dc>"), -1); k = k if k > 0 else t.rfind("</body>"); wr(f, t[:k] + img + t[k:] if k > 0 else t.rstrip("\n") + img + "\n")

NEWPAGES = ("specification.html", "features.html", "tests.html", "roles.html", "any-network.html", "objects.html", "own-protocol.html", "logging.html", "leapfrog.html", "networkwatch.html")

# The branch was merged into main on 30 December 2026
sub("index.html", ' A site&rsquo;s own protocol, the administrator&rsquo;s signature and the approval of a returning machine, added since 21 December 2026, are on the branch <a href="' + GH + '/tree/role-reconnect-20261223"><code>role-reconnect-20261223</code></a>.', "")
sub("security.html", " \u00b7 on the branch <code>role-reconnect-20261223</code></p>", "</p>") if " \u00b7 on the branch" in rd("security.html") else sub("security.html", " &middot; on the branch <code>role-reconnect-20261223</code></p>", "</p>")
sub("spec-12-security.html", " This clause describes the branch <code>role-reconnect-20261223</code>.", " This clause describes the code on <code>main</code>.")
sub("croakos-architecture.html", "on the branch <code>role-reconnect-20261223</code>", "on the branch <code>main</code>")
exec(compile(open(os.path.join(REPO, 'docs/site-2026-12-30/spec_now.py'), encoding='utf-8').read(), 'spec_now.py', 'exec'))
exec(compile(open(os.path.join(REPO, 'docs/site-2026-12-30/live_check.py'), encoding='utf-8').read(), 'live_check.py', 'exec'))

# The scene's name in deck-scenes.jsx is SwarmScene; rewording the page had renamed it there
sub("frognet-living-network.html", 'component="fleetScene"', 'component="SwarmScene"')
