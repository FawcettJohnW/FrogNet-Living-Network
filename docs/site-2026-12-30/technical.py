# TechnicalHome: what an engineer meets first. The specification's index keeps every anchor (#s1..#s22) here, as a compact
# list, and its full page is specification.html. Run by build_site.py after pages_c.py, in its names.
_old = rd("technicalhome.html"); wr("specification.html", _old.replace("<title>", "<title>Specification index | ", 1))
_items = re.findall(r'<a href="(spec-[\w-]+\.html)"(?: id="(s\d+)")?><div class="num">(.*?)</div><span><span>(.*?)</span><span>(.*?)</span>', _old, re.S)
assert len(_items) >= 22, len(_items)
_scroll = lambda t: code(t).replace('<div class="code">', '<div class="code" style="white-space:pre;overflow-x:auto;overflow-wrap:normal">')      # a program's lines are not folded
_watch = '''import fdfram, sys

ram = fdfram.Ram(sys.argv[1])

# every pump, as it is now
cells = ram.read("pumps", "pressure")
after = max([c["id"] for c in cells] + [0])

# held in the memory until one is written
while True:
    for c in ram.read("pumps", "pressure",
                      after=after, wait_s=fdfram.HOLD_S):
        print(c["instance"], c["bag"])
        after = max(after, c["id"])'''
_pump = '''import fdfram, sys

ram = fdfram.Ram(sys.argv[1])

# only pump 7 writes this
ram.write("pumps", "pressure", "pump-7",
          {"psi": 52})'''
_run = '''$ git clone https://github.com/FawcettJohnW/FrogNet-Living-Network
$ cd FrogNet-Living-Network
$ bash opt/frognet_semantic/simulation/setup.sh --netns
$ bash opt/frognet_semantic/simulation/quickstart.sh

== 1. Three sites become one network ==
    [PASS] cold            memory     59 ms  maps     17 ms  verified 64/64
     A_gw -> hub -> B_gw -> B_end1

== 2. A network that changes under you ==
    .. link-down: x1 loses its lease from a1
    [PASS] link-down       memory      2 ms  maps     12 ms  verified 121/121
    .. egress-lost: f's session ends
    [PASS] egress-lost     memory      1 ms  maps      7 ms  verified 100/100
    .. child-moves: a1 from f's LAN to s's
    [PASS] child-moves     memory      7 ms  maps     11 ms  verified 121/121'''
_size = lambda n: 'width="%d" height="%d"' % __import__('struct').unpack('>II', open(os.path.join(DST, 'media/architecture/croakos-architecture-' + n + '.png'), 'rb').read()[16:24])      # the page does not move when a figure arrives
_fig = lambda n, cap: '<figure class="visual"><img src="media/architecture/croakos-architecture-' + n + '.png" alt="' + cap + '" ' + _size(n) + ' style="width:100%;max-width:820px;height:auto;display:block;margin:0 auto"><figcaption>' + cap + "</figcaption></figure>"
_src = lambda p, d: ["<code>" + p + "</code>", d, lk(p, "open")]
page("technicalhome.html", "CroakOS for engineers: the model, the security, the code | FrogNet",
 "CroakOS for systems and security engineers: the shared-memory model with running code, what is exposed and what a listener sees, how to run it in two commands, the source tree, and the specification.",
 "Technical", "For engineers", "One computer, made of the machines on a network.",
 "CroakOS is a distributed operating system. Programs on different machines share memory: one writes what it knows, and another&rsquo;s read is answered when that changes. Finding the machines, routing between them, choosing where the memory lives, sealing the traffic and recovering when a machine dies are the system&rsquo;s work. It runs on Linux, Raspberry Pi, Android and Windows, and the source is GPLv2.",
 '<section class="section"><div class="cta"><a class="button" href="#run">Run it</a><a class="button alt" href="' + GH + '">Source</a><a class="button alt" href="#security">Attack surface</a><a class="button alt" href="croakos-architecture.html">The architecture, in one document</a><a class="button alt" href="#spec">Specification</a></div></section>'
 + sec("The model", "Programs share memory. They do not call each other.", "<p>These two programs run on different machines. Neither knows the other exists. The first writes a value that only it owns. The second holds a read, and the write wakes it.</p>"
  + '<div class="grid2"><div style="min-width:0"><p><b>On the pump&rsquo;s machine</b></p>' + _scroll(_pump) + "</div><div style=\"min-width:0\"><p><b>Anywhere else</b></p>" + _scroll(_watch) + "</div></div>"
  + "<p>There is no server to write, no message format, no subscription, no polling and no retry logic. A thousand programs can hold a read on the same value, and the pump does nothing differently.</p>"
  + _fig("4-one-change-several-consumers", "One write, several independent readers") + '<p><a href="programming.html">Programming</a> &middot; <a href="memory-contract.html">The memory contract</a> &middot; <a href="converting.html">Converting an existing system</a></p>')
 + sec("The system", "What it does so that a program does not have to.", table(["", "how", "read"], [
  ["Find the machines", "Every machine writes its own links into the memory. All of them read the same facts and compute the same routes. No coordinator, no vote.", '<a href="spec-04-discovery.html">&sect;4</a>'],
  ["Place the memory", "Each machine writes what it is capable of. The same selection, run everywhere on the same facts, names the same host.", '<a href="spec-08-election.html">&sect;8</a>'],
  ["Survive a loss", "The memory is not replicated and is never the only copy of the truth. When its host dies the next one starts empty, and each owner writes its own values again.", '<a href="spec-13-failure.html">&sect;13</a>'],
  ["Split and merge", "Both halves of a cut network work, each with its own memory. When they meet they are one again. There is no conflict to resolve, because a value has one owner.", '<a href="failure.html">Splits</a>'],
  ["Spend little on the wire", "A message&rsquo;s shape is sent once, then only what changed. An unchanged answer is 25 bytes on the wire, whatever its size.", '<a href="spec-11-wire.html">&sect;11</a>'],
  ["Run a service", "A service is a Role: its own memory, participants, protocol, cipher and key, defined in one file and installed with one command.", '<a href="roles.html">Roles</a>']]) + _fig("2-split-and-merge", "The network is cut, both sides work, and they become one again"))
 + '<span id="security"></span>' + sec("Security", "What is exposed, and what a listener gets.", table(["the question", "the answer", "the test"], [
  ["What can be reached from the Internet?", "One UDP port on the region host, the tunnel&rsquo;s. From outside, 1,032 TCP ports were tried and none answered. A program publishes no port.", lk("opt/fdf/src/fdf-source/rinab/tools/netns-public-wifi-test.sh", "public Wi-Fi")],
  ["What does somebody recording the wire see?", "A frame&rsquo;s length and one count for the whole connection. Not the content, not the protocol, not which service is speaking.", lk("opt/frognet_semantic/core/test_what_a_listener_sees.py", "what a listener sees")],
  ["Where is the key?", "Computed at each end from the Role&rsquo;s secret and a random value from each end of the connection. It is that connection&rsquo;s key, in one direction. No key and no secret crosses the network.", lk("docs/KEY-SCHEDULE.md", "the key schedule")],
  ["What if the traffic is recorded and played back?", "Nothing of it is taken: not in a new connection, not sent back where it came from, not twice on its own.", lk("opt/frognet_semantic/core/test_a_recording_opens_nothing.py", "a recording opens nothing")],
  ["What if one Role&rsquo;s secret is lost?", "That Role is exposed and no other is. Its administrator changes the secret while it runs.", lk("opt/frognet_semantic/simulation/two_roles_one_wire_tier.py", "two Roles, one wire")],
  ["What about a caller with valid credentials?", "In front of an existing site, only that site&rsquo;s own messages pass. Any other request stops at the node, whoever sent it.", lk("opt/frognet_semantic/core/test_site_protocol.py", "site protocol")],
  ["What does the region host see?", "It forwards packets. A sealed Role crosses it sealed: the host sees each frame&rsquo;s length. An unsealed Role&rsquo;s traffic it can read.", '<a href="security.html">Security</a>']])
  + _fig("6-one-frame-on-the-wire", "One frame: only the length and the packet ID are outside the seal")
  + '<div class="cta"><a class="button" href="security.html">The whole security model</a><a class="button alt" href="tests.html">Everything that must be refused, with its test</a><a class="button alt" href="the-case.html">Compared with what is used now</a></div>')
 + '<section class="section" id="run"><div class="sectionhead"><div class="kicker">Run it</div><h2>One Linux machine, a few minutes.</h2><p>The simulator runs the shipping code, not a model of it. <code>setup.sh</code> asks before it installs anything. <code>quickstart.sh</code> takes about a minute once it has built the programs.</p></div>' + _scroll(_run) + '<p>That is its real output, shortened. &ldquo;Verified&rdquo; means every path between every pair of machines was walked. <a href="simulator.html">Run each part, or bring your own network</a> &middot; <a href="get-started.html">Install it on real machines</a></p></section>'
 + sec("Measured", "Results, with their conditions.", '<div class="grid3">' + "".join('<div class="card"><div class="stat">' + a + "</div><p>" + b + '</p><p class="small"><a href="' + h + '">' + l + "</a></p></div>" for a, b, h, l in (
   ("2,000,000", "single-use tickets claimed by competing machines in Seattle and New York, each won exactly once, with 9,572 claims a second", "worldshepherd.html", "WorldShepherd"),
   ("40,000", "paths between 200 machines, every one checked, the network formed in 6.4 seconds", "simulator.html", "The simulator"),
   ("0 of 78", "tests failed by lispers.net on shared memory, against 14 for the original, with 17 times the lookups", "ribbit-lisp.html", "Ribbit-LISP"))) + '</div><p><a href="evidence.html">Every result, and what is not claimed</a> &middot; <a href="conversions.html">Fifteen systems converted</a></p>')
 + sec("The source", "Where things are.", table(["", "what is there", ""], [
  _src("opt/frognet_semantic/ribbit/cpp", "the memory and its host, in C++"), _src("opt/frognet_semantic/core", "the channel, the frame, Roles on the wire, the site protocol"),
  _src("opt/frognet_semantic/discovery", "discovery, routes and election"), _src("opt/fdf/src/fdf-source/fdf", "regions, admission, and the services that run Roles"),
  _src("opt/fdf/src/frognet-android", "the device member, in Kotlin and Go, for Android and Windows"), _src("opt/frognet_semantic/ribbit/examples", "the converted systems, each with its results"),
  _src("opt/frognet_semantic/simulation", "the simulator")]) + '<p><a href="' + NEW + 'docs/FEATURES.md">Each feature, the code that does it and the test that names it</a> &middot; <a href="' + NEW + 'docs/TESTS.md">every test</a> &middot; <a href="documents.html">all documents and recordings</a> &middot; <a href="magnum-croakus.html">Magnum Croakus, the book</a></p>')
 + '<section class="section" id="spec"><div class="sectionhead"><div class="kicker">Specification</div><h2>The protocol, section by section.</h2><p>Draft 0.9, with dated clauses for what has changed since. <a href="specification.html">Status, conformance and how to cite it</a>.</p></div>'
 + '<div class="table-scroll"><table class="compare"><tbody>' + "".join('<tr' + (' id="' + i + '"' if i else "") + '><td>' + n + '</td><td><a href="' + u + '"><b>' + a + "</b></a><br>" + b + "</td></tr>" for u, i, n, a, b in _items) + "</tbody></table></div></section>")
_new = rd("technicalhome.html"); assert all('id="s%d"' % k in _new for k in range(1, 23)), "an anchor of the specification index is gone"
for f in pages():
    t = rd(f); t2 = t.replace('<a href="technicalhome.html">Specification</a>', '<a href="technicalhome.html">Technical</a>')
    t2 = t2.replace('<a href="technicalhome.html">Technical</a><a href="magnum-croakus.html">Magnum Croakus</a>', '<a href="technicalhome.html">For engineers</a><a href="specification.html">Specification</a><a href="magnum-croakus.html">Magnum Croakus</a>')
    if t2 != t: wr(f, t2)
