#!/usr/bin/env python3
"""fawcettinnovations.com brought to the code of 30 December 2026, from a copy of the live site.
    python3 build_site.py LIVE_COPY NEW_TREE REPO [COMMIT]
Every substitution must match exactly as many times as it says, or the build stops. Nothing is dropped: changes.txt is
written from a comparison of the two trees."""
import os, re, sys, shutil, glob, html, subprocess, hashlib
SRC, DST, REPO = sys.argv[1:4]; C = sys.argv[4]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from catalog import DOCS, VID, HIST
GH = "https://github.com/FawcettJohnW/FrogNet-Living-Network"; NEW = GH + "/blob/" + C + "/"; OLDC = "e84b1ff8ddc03ef8623ca99861b77fe9d44aaa58"
BR = "role-reconnect-20261223"; EX = NEW + "opt/frognet_semantic/ribbit/examples/"
OLDV = "https://drive.google.com/file/d/19ZlhVGk_rvhulKWaErf7TCdf39pLPFTC/view"
V1 = "https://drive.google.com/file/d/1vPFkItX9IhbFqj5DMHnSoTzARKoOKl3M/view"; V2 = "https://drive.google.com/file/d/1ggw3RAZ2uAuY-P6HJd2QKqxYlNCHpgtl/view"
if os.path.exists(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
rd = lambda f: open(os.path.join(DST, f), encoding="utf-8").read()
def wr(f, t): open(os.path.join(DST, f), "w", encoding="utf-8").write(t)
def sub(f, a, b, n=1):
    t = rd(f); assert t.count(a) == n, (f, a[:80], t.count(a)); wr(f, t.replace(a, b))
def pages(): return sorted(os.path.basename(p) for p in glob.glob(DST + "/*.html"))
def sec(k, h, body): return '<section class="section"><div class="sectionhead">' + ('<div class="kicker">' + k + '</div>' if k else '') + '<h2>' + h + '</h2></div>' + body + '</section>'
def table(head, rows, cap=""):
    return '<div class="table-scroll"><table class="compare results">' + (("<caption>" + cap + "</caption>") if cap else "") + "<tr>" + "".join("<th>%s</th>" % x for x in head) + "</tr>" + "".join("<tr>" + "".join("<td>%s</td>" % x for x in r) + "</tr>" for r in rows) + "</table></div>"
shell = rd("ribbit-lisp.html")
def page(f, title, desc, crumb, kicker, h1, lede, body):
    h = shell[:shell.index("<main>")]; foot = shell[shell.index("</main>"):]
    ot = re.search(r"<title>(.*?)</title>", h).group(1); od = re.search(r'<meta content="([^"]*)" name="description"/>', h).group(1)
    assert h.count(ot) == 2 and h.count(od) == 2
    h = h.replace(ot, title).replace(od, desc).replace("ribbit-lisp.html", f)
    wr(f, h + '<main><div class="breadcrumbs"><a href="index.html">FrogNet</a> / ' + crumb + '</div><section class="pagehero"><div class="kicker">' + kicker + "</div><h1>" + h1 + '</h1><p class="lede">' + lede + "</p></section>" + body + foot)

# ---- WorldShepherd
ws = EX + "worldshepherd/"
page("worldshepherd.html", "WorldShepherd on shared memory: 2,000,000 tickets, each won once | FrogNet",
 "Brandon Davis's WorldShepherd issues a single-use ticket for each action an AI assistant is allowed to take. On FrogNet shared memory, seven machines in Seattle and New York claimed 2,000,000 tickets, each won exactly once.",
 '<a href="conversions.html">Applications</a> / WorldShepherd', "Case study &middot; WorldShepherd", "Two million tickets, each won once.",
 "WorldShepherd is Brandon Davis&rsquo;s system for controlling what an AI assistant is allowed to do. When the assistant wants to take an action, a policy engine decides whether it may. A yes issues a ticket: a single-use permission for exactly that action. In this conversion a ticket is an object in the network&rsquo;s memory. A machine that wants work asks for the next available ticket, and it gets one or it gets nothing.",
 sec("4 December 2026", "Seven machines in two cities.", "<p>One controller registers the tickets while seven machines claim them: Seattle3B, Seattle5 and Seattle7 in Seattle, New-York-1, New-York-2 and BABox in New York, and BAMacBook, which also held the memory.</p>"
  + table(["", "measured"], [["tickets registered", "2,000,000 in 474.9 s: 4,211 a second"], ["claims made", "4,545,264: 9,572 a second"], ["won exactly once", "<strong>2,000,000</strong>"], ["won twice", "0"], ["never won", "0"], ["time to claim, median", "223 ms"]], 'Run cd9ad37c. <a href="' + ws + 'RESULTS.md">RESULTS.md</a> &middot; <a href="' + ws + 'DESIGN.md">DESIGN.md</a>'))
 + sec("12 December 2026", "The memory moved while the work went on.", "<p>Five machines in Seattle and New York claimed tickets while the machine holding the memory was changed by hand, and the protocol, the cipher and the key were changed.</p>"
  + table(["tickets", "times the memory moved", "claimed once", "claimed twice", "given to nobody"], [["1,000,000", "5", "996,518", "0", "3,482"], ["1,000,000", "4", "997,583", "0", "2,417"], ["500,000", "4", "498,241", "0", "1,759"], ["100,000", "1", "99,131", "0", "869"]], "Builds 0.43 and 0.44.")
  + "<p>The tickets given to nobody were waiting to be assigned when a memory was replaced. A ticket belongs to the ticket manager until it is assigned, so since build 0.45 the manager asserts those tickets in the new memory.</p>")
 + sec("Adaptive", "Each machine sets its own pace.", "<p>The machines are not equal and neither are the links between them. Each machine times its own requests and decides for itself how many to send at once. When the answers come back quickly it sends more, and when they slow down it sends fewer. Nothing is asked of the other machine and nothing is configured for a link. A machine that is slow and still answering is slow; it has not failed.</p>")
 + sec("What was kept, and what went", "The contract is his.", '<div class="grid3"><div class="card"><h3>Kept</h3><p>The part of WorldShepherd&rsquo;s SARA that is written to work across machines: the read-ticket ledger. Its interface, its ticket format and its 31 connector tests are unchanged, and the tests pass.</p></div><div class="card"><h3>Went</h3><p>The database that every machine asked to decide who won.</p></div><div class="card"><h3>In its place</h3><p>A ticket with an owner. It belongs to the ticket manager until it is assigned, and then to its claimant, who asserts it when the memory moves and deletes it when it is done.</p></div></div>'
  '<p>A value produced outside the memory, such as a run at a provider or a signature from a custody signer, is an object of the same kind: <a href="' + ws + 'JOB-INTERFACE.md">the job interface</a>. The original at this scale has not been measured, so there is no side-by-side number here. The other applications are in <a href="conversions.html">the record</a>.</p>'))

# ---- Brownfield
page("brownfield.html", "Brownfield insertion: a network that already exists, unchanged | FrogNet",
 "A CroakOS node at the egress of an existing network carries its TCP traffic, on every port, inside a sealed channel, and refuses every request that is not one of the site's own messages. The equipment and programs on that network are not changed.",
 '<a href="security.html">Security</a> / Brownfield', "Security &middot; existing sites", "A network that already exists, unchanged.",
 "A water plant, a power system or an office already has its equipment, its addresses and its programs. This is brownfield insertion: one CroakOS node is placed at that network&rsquo;s egress, the point where it meets the outside, and nothing behind it is changed.",
 '<section class="section"><div class="cta"><a class="button" href="' + V2 + '">Watch the recording</a><a class="button alt" href="the-case.html">The case for it</a><a class="button alt" href="security.html">How it is secured</a><a class="button alt" href="croakos-architecture.html">The architecture, end to end</a></div></section>'
 + sec("How it works", "The node takes the connection.", "<p>When a machine on the site opens a TCP connection to a machine at another site, on any port, the connection ends at the near node. Its content crosses to the other site&rsquo;s node inside the framed channel, with the address and port the machine dialed. The far node opens the real connection there and holds it for as long as the machine&rsquo;s own connection lasts.</p><p>The machines keep their addresses, their default route and their programs, and they run none of this software. A connection between two machines on the same subnet never reaches the wire. A port that has a Role defined for it crosses under that Role&rsquo;s protocol, cipher and key.</p>")
 + sec("Learning the site", "The node learns the shape of what the site says.", "<p>The node examines what each program writes and separates the shape of a message from its values. It handles web requests, JSON, XML and fixed binary records. It sends a shape once and after that only the values. The far node returns exactly the bytes that were written.</p><p>The administrator makes those shapes the site&rsquo;s own protocol and enforces it. From then on the node passes the messages the site uses and refuses every other before it reaches the equipment. The administrator adds the operations that are legitimate but rare, such as an emergency shutdown, and sets the limits on values. For Modbus, the function code is part of the message, so a site that only reads is never written to.</p>"
  '<figure class="visual"><a href="media/architecture/croakos-architecture-7-brownfield.png"><img src="media/architecture/croakos-architecture-7-brownfield.png" alt="Brownfield: the Role decides what reaches equipment." loading="lazy" style="max-width:100%;height:auto"/></a><figcaption>Brownfield: the Role decides what reaches equipment.</figcaption></figure>')
 + sec("30 December 2026", "What was refused.", "<p>Two ordinary subnets behind two nodes, in the simulator with the real proxy, daemon, web service and database. The second site&rsquo;s node learned what the first asks of it, and the protocol was enforced. The site&rsquo;s own traffic went on being answered. Then each of these was sent, and the machine behind the node was given not one byte of any of them:</p>" + table(["what was sent", "what happened"], [["a web request for a path the site never uses", "refused"], ["a web request with one more query value", "refused"], ["a body on a request that has none", "refused"], ["a JSON message with one more key", "refused"], ["a good JSON message with another hidden behind it", "refused, both"], ["a binary record of another kind, the same length", "refused"], ["a connection to a port the site does not use", "refused; the machine was not connected to"], ["ping into the site", "stopped; ping outward still works"]], '47 of 47 checks with the run below. <a href="' + NEW + 'opt/frognet_semantic/simulation/brownfield_insertion_tier.py">The test</a> &middot; <a href="' + NEW + 'opt/frognet_semantic/core/site_protocol.py">the code</a>'))
 + sec("12 December 2026", "What was carried.", "<p>Two ordinary subnets, each behind a node at its egress, in the simulator with the real proxy, daemon, web service and database. A correct answer was not taken as proof: each check also required that no such packet was forwarded in the plain, and that the destination saw the connection arrive from its own node.</p>"
  + table(["what the device sent", "bytes given to the channel, against what the programs wrote"], [["JSON", "34%"], ["XML", "21%"], ["an 80-byte binary record", "23%"]], 'Over 200 messages in each form, before the channel&rsquo;s own compression. Every answer was byte for byte what the device sent. <a href="' + NEW + 'opt/frognet_semantic/simulation/brownfield_insertion_tier.py">The test</a>'))
 + '<span id="trial"></span>' + sec("A trial", "Two nodes, one site, and one command to end it.", table(["the question", "the answer"], [
  ["What goes in", "One node at the egress of one site and one at the site it talks to. Nothing on the equipment is changed."],
  ["First it only listens", "All traffic passes as before while the node learns it. You read the list of what your site says before anything is refused."],
  ["Then you decide", "You make the list the site&rsquo;s protocol, add what is rare, set limits, and enforce it."],
  ["What can go wrong", "A legitimate operation nobody ran while it was learning is refused. The log names it and one command adds it, with nothing restarted."],
  ["Who decides what is on the list", "The administrator of the node in front of the site, with a command on that node."],
  ["What is not TCP", "Once the list is enforced, UDP and ping from outside do not enter the site. What the site sends out still goes, and its answers come back."],
  ["A program that encrypts its own traffic", "The node cannot read its messages. The administrator opens that one port for it, by address."],
  ["If the node goes down", "It is the site&rsquo;s way out, so traffic to other sites stops until it is back. Connections it was holding end, and the programs open them again. Machines on the site go on talking to each other."],
  ["How you back out", "One command ends it and traffic passes as before. Taking the node out leaves the site as it was."],
  ["What it costs", 'The software is free. My time is on <a href="work-with-us.html#rates">the rates table</a>.']]) + '<div class="cta"><a class="button" href="contact.html">Ask about a trial</a><a class="button alt" href="' + NEW + 'opt/frognet_semantic/docs/BUILDING-A-ROLE.md">The commands</a></div>'))

# ---- The case
ALT = [('Patching', 'It repairs a flaw after somebody has found it.', "The attacks in the July advisory did not need a flaw. Most control equipment cannot be patched on the industry's schedule."), ('A VPN, or zero-trust access', 'It asks who is connecting.', 'Whoever holds the credentials can send anything the equipment will accept.'), ('An industrial firewall', 'It reads the industrial protocols its vendor supports and can filter their commands.', "It knows the vendor's protocols and not the site's own messages. The traffic it filters is still on the wire, on a port that says what it is."), ('A data diode', 'It lets traffic out and nothing in.', 'A site that has to be operated from somewhere else cannot use one.'), ('Segmentation', 'It keeps one part of a network from another.', 'Whatever is allowed between two segments is allowed whole.'), ('Monitoring', 'It says what happened.', 'It has happened.')]
GONE = [('a listening port for each program', 'A program on Ribbit reads and writes memory. It listens to nobody.'), ('a message format, and a parser for it, in each program', 'One frame and one memory interface, shared by every program and tested once.'), ("a broker or queue that holds everybody's messages", 'Each fact is in the memory of the Role it belongs to.'), ('sessions, retries, replays and acknowledgements', 'A value is there or it is not. There is no conversation to hijack or replay.'), ('copies of the same fact on many machines', 'One owner writes it. When a memory is replaced, the owners say it again.')]
q = lambda x: html.escape(x, quote=False).replace("'", "&rsquo;")
page("the-case.html", "The only viable alternative | FrogNet", "Why patching, VPNs, industrial firewalls, data diodes and monitoring leave a site open, what CroakOS and Ribbit do in their place, and what a CTO and a VP get.",
 '<a href="security.html">Security</a> / The case', "The case for CroakOS", "The only viable alternative.",
 "An attacker needs three things: something to reach, something to read, and a request the equipment will take. What is used now leaves at least one of them. CroakOS leaves none.",
 sec("What is used now", "What each one leaves open.", table(["what is used now", "what it does", "what it leaves open"], [[q(c) for c in r] for r in ALT])
  + "<p>The attacks of 2026 went through these gaps. The attackers in <a href=\"https://www.ic3.gov/CSA/2026/260722.pdf\">the July federal advisory</a> used the manufacturer&rsquo;s own software to change the programs of controllers they could reach.</p>")
 + sec("What CroakOS does", "Nothing to reach, nothing to read, nothing it will take.", '<div class="grid3"><div class="card"><h3>Nothing to reach</h3><p>A service has no port on the Internet. A machine that was not admitted is not on the network.</p></div><div class="card"><h3>Nothing to read</h3><p>Each Role is sealed under its own cipher and key, in its own encoding, on one wire where one Role&rsquo;s frames cannot be told from another&rsquo;s.</p></div><div class="card"><h3>Nothing it will take</h3><p>Only the site&rsquo;s own messages arrive. The equipment is not given one byte of anything else.</p></div></div><p>All of it can be changed while the site runs, and nothing on the site is touched. <a href="security.html">Each level, and the test that shows it</a>.</p>')
 + sec("What Ribbit removes", "Code that is not there has no flaw to find.", "<p>A distributed program is usually a set of programs that send each other messages, and every one of them has a port, a parser, a session and a queue. Ribbit is shared memory. A program on it is one program with many participants, and it has none of these.</p>" + table(["what a program no longer has", "because"], [[q(c) for c in r] for r in GONE])
  + '<p>Ribbit-LISP does the work of lispers.net with 68% less application code, and failed none of 78 behaviour tests against the original&rsquo;s 14. Redis passes its own suite on about a tenth of the server code. <a href="conversions.html">The record</a>.</p>')
 + sec("For the CTO", "What your engineers get.", table(["", "what was measured"], [["Your interfaces stay", "The existing API is the contract and its existing tests are the judge. Clients are not changed."], ["Less to maintain", "68% less application code in Ribbit-LISP; about a tenth of the server code in Redis."], ["More from the machines you have", '<a href="ribbit-lisp.html">17&times; the lookups on about 140&times; less CPU</a>; 3.7&times; the messages of stock Mosquitto; <a href="psychedelic-frogtorch.html">PyTorch training 329&times; faster</a> with the algorithm rewritten.'], ["It keeps working when it is cut", 'Each side of a split carries on, and <a href="openeoc.html">the log was whole again 7.1 to 7.5 s</a> after the link came back.'], ["You can read all of it", "The source is open, and every claim names its test."]]))
 + sec("For the VP", "What the business gets.", table(["", ""], [["A small first step", 'One site, two nodes, listening before it refuses anything, and one command to end it. <a href="brownfield.html#trial">The trial</a>.'], ["No replacement project", "The equipment, the programs and the addresses stay as they are."], ["Results in days", "Redis was converted in 4 days, lispers.net in 6, PyTorch to parity in 5."], ["No licence fee", 'The software is free under the GPL, and <a href="licensing.html">a commercial licence</a> is there if your policy needs one. You pay for the work: <a href="work-with-us.html#rates">the rates</a>.'], ["No lock-in", "The source is yours to keep and run, whoever you hire."]]) + '<div class="cta"><a class="button" href="contact.html">Talk to me about your site</a><a class="button alt" href="brownfield.html#trial">The trial</a><a class="button alt" href="croakos-architecture.html">The architecture, end to end</a></div>'))

# ---- Documents and recordings
def durl(p): return NEW + p.replace(" ", "%20") if not p.endswith("/") else GH + "/tree/" + C + "/" + p.rstrip("/")
body = "".join(sec("", html.escape(h), table(["document", "what it is for"], [['<a href="%s">%s</a>' % (durl(p), html.escape(t)), html.escape(w)] for p, t, w in L])) for h, L in DOCS)
body = sec("Recordings", "Watch it.", "".join('<h3 style="margin:32px 0 12px">' + html.escape(h) + "</h3>" + table(["recording", "what it shows"], [['<a href="%s">%s</a>' % (u, html.escape(t)), html.escape(w)] for u, t, w in L]) for h, L in VID)) + body
page("documents.html", "Documents and recordings | FrogNet", "Every document and recording of FrogNet and CroakOS: the architecture and security model, the channel, building a Role, the systems converted, the simulator, and the videos.",
 "Documents and recordings", "Library", "Documents and recordings.", 'Every document in the repository that describes the system, and every recording of it running, with what each is for. For a security evaluation, read <a href="croakos-architecture.html">the architecture and security model</a> first, then <a href="security.html">Security</a>, then <a href="' + NEW + 'CLAIMS.md">the claims</a>, each of which names its test. The documents are linked as they stood on 30 December 2026.', body)

# ---- Home
sub("index.html", 'This site describes the working branch, <a href="' + GH + '/tree/main"><code>main</code></a>, not <code>main</code>.',
 'This site describes the code on <a href="' + GH + '/tree/main"><code>main</code></a>. A site&rsquo;s own protocol, the administrator&rsquo;s signature and the approval of a returning machine, added since 21 December 2026, are on the branch <a href="' + GH + '/tree/' + BR + '"><code>' + BR + '</code></a>.')
sub("index.html", OLDV, V1)
sub("index.html", '<a class="button alt" href="security.html">How it is secured</a>', '<a class="button alt" href="security.html">How it is secured</a><a class="button alt" href="the-case.html">Why nothing else does it</a><a class="button alt" href="brownfield.html">In front of an existing system</a>')
a = '<div class="card"><h3>An Internet routing service that keeps up</h3>'
sub("index.html", a, '<div class="card"><h3>Control over what an AI may do, under load</h3><p>A system that issues a single-use permission for each action an AI assistant takes, run across seven machines in two cities.</p><div class="stat">2,000,000, each won once</div><p class="small">None won twice. With the memory moved five times during a run of 1,000,000, still none twice. <a href="worldshepherd.html">The case study</a></p></div>' + a)
for f, n in (("croakos-talk.html", 1), ("learn.html", 1)): sub(f, "fourteen systems", "fifteen systems", n)
for f, n in (("overview.html", 1), ("press.html", 1), ("index.html", 1), ("get-started.html", 2), ("conversions.html", 1)): sub(f, "Fourteen systems", "Fifteen systems", n)

# ---- Security
S = "security.html"
sub(S, "Current implementation: 29 November 2026", "Current implementation: 30 December 2026")
sub(S, "This is prevention: a request the site never makes does not arrive.</p>", 'This is prevention: a request the site never makes does not arrive. <a href="brownfield.html">How a site is put behind it, and what was run</a>.</p>')
key_end = "so a stored secret copied to another machine does not decode there.</p>"
sub(S, key_end + "</section>", key_end + "<p>A Role&rsquo;s secret is a phrase its people choose. It is typed on a machine, or taken from another machine as a FrogNet QR code. Nothing sends it over a network, and neither an invitation nor an inherited admission carries it. <strong>No key and no secret crosses the network, while a Role runs or when its secret is changed.</strong></p></section>"
 + '<section class="section"><div class="sectionhead"><h2>Only the administrator signs, and says who comes back.</h2><p class="spec">Source: <a href="' + NEW + 'opt/frognet_semantic/core/admin_signature.py">admin_signature.py</a> · <a href="' + NEW + 'opt/frognet_semantic/docs/RECONNECT-PER-ROLE-DESIGN-20261223.md">the design as built</a> · on the branch <code>' + BR + '</code></p></div>'
 "<p>A Role&rsquo;s configuration is signed by its administrator. The signing key is computed from the administrator&rsquo;s password when it is typed, and it is not kept. Every member holds the matching public key, which checks a signature and cannot make one, so a member that has been taken over cannot write a configuration the others will accept.</p>"
 "<p>Each Role says what happens to a machine that returns after a restart or a split. It is let in, or it is isolated from the Role until the administrator approves it. A machine that waits cannot hold the Role&rsquo;s memory, and its sessions to that memory are refused. The list of who is in is part of the signed configuration, so after a merge every machine sees the same list.</p></section>")
sub(S, "The channel described above, with nothing of the key on the wire, is what the working branch is being changed to.</p>", 'The channel described above, with nothing of the key on the wire, replaced it on 1 December and passes the same test between machines, 92 of 92 checks. On 12 December it carried <a href="worldshepherd.html">the ticket runs</a> between Seattle and New York, with the protocol, the cipher and the key changed and the memory moved while tickets were being claimed. No ticket was claimed twice.</p>')
sub(S, OLDV, V1, rd(S).count(OLDV)) if OLDV in rd(S) else None

T0 = NEW + "opt/frognet_semantic/"
def lk(p, t=None): return '<a href="' + NEW + p + '">' + (t or p.rsplit("/", 1)[-1]) + '</a>'
P_ = "opt/frognet_semantic/"
why = sec("", "A patch does not answer this.", '<p>In July 2026 the FBI, CISA, NSA and EPA updated their warning about attacks on the controllers that run water, energy and government facilities (<a href="https://www.ic3.gov/CSA/2026/260722.pdf">the advisory</a>). The attackers found controllers that could be reached from the Internet and connected to them with the manufacturer&rsquo;s own programming software. They took copies of the programs, changed them, and in one case disabled the logic that shuts a system down safely. To the controller this was its engineer at work.</p>'
 '<p>A patch repairs a flaw, and a connection like that does not need one. Two things answer it. The controller cannot be reached. And a request to replace its program is not one of the messages the site carries, so it stops at the node, whoever sent it and whatever credentials came with it.</p><p>VPNs, industrial firewalls, data diodes and monitoring each leave part of this open. <a href="the-case.html">What each one leaves, and why this is the only viable alternative</a>.</p>')
levels = sec("", "Every level stands by itself.", "<p>Getting past one level leaves the next as it was. Each one names the test that shows it.</p>" + table(["level", "what an attacker meets", "the test"], [
 ["Reach", "No application port on the Internet. A site opens a tunnel outward, and the region host answers on one UDP port.", lk("docs/inherited-admission-2026-11-28/INHERITED-ADMISSION-2026-11-28.md", "six clean machines")],
 ["Admission", "A machine that was not invited, or vouched for where the administrator allows it, is not on the network. Each has its own key, address and tunnel.", "the same run, 246 of 246 checks"],
 ["The Role&rsquo;s channel", "Each Role is sealed under its own cipher and key. An unsealed frame for a sealed Role is refused, and a machine without the Role&rsquo;s secret cannot open its frames.", lk(P_ + "core/channel_test.py") + ", 92 of 92 checks"],
 ["Encoding", "Each Role&rsquo;s protocol encodes its messages its own way, inside the seal. Nothing outside the seal says which Role is speaking.", lk(P_ + "core/test_what_a_listener_sees.py")],
 ["The site&rsquo;s protocol", "A request that is not one of the site&rsquo;s own messages reaches nothing. The machine behind is not given one byte of it.", lk(P_ + "simulation/brownfield_insertion_tier.py") + ", 47 of 47 checks"],
 ["The Role&rsquo;s API", "Being on the network does not authorize an operation. The Role&rsquo;s memory host decides who may do what to which object.", '<a href="worldshepherd.html">2,000,000 single-use tickets</a>, none used twice'],
 ["Administration", "Only the administrator can sign a Role&rsquo;s configuration. A machine that returns can be held apart until it is approved.", lk(P_ + "core/test_admin_signature.py")],
 ["Recorded traffic", "Every connection has keys of its own, one for each direction. A recording played into another connection, or sent back where it came from, is not taken.", lk(P_ + "core/test_a_recording_opens_nothing.py") + ", 21 checks"],
 ["After a theft", "A secret taken today does not open yesterday&rsquo;s traffic, and it opens no other Role.", lk(P_ + "core/test_secret_moves_forward_oracle.py") + ", 38 checks"]]))
listen = sec("", "One message, three Roles, one wire.", "<p>Three Roles on one connection between two machines each send the same 212-byte message. This is what someone recording the wire keeps:</p>" + table(["Role", "its protocol", "its cipher", "bytes recorded", "what they begin with, inside the frame"], [
 ["water", "tcp", "AES-256-GCM", "285", "<code>861be00f9dc5343fdf83f8ba62a316c1&hellip;</code>"], ["hospital", "chorus", "ChaCha20-Poly1305", "292", "<code>400c55a597b865aa5070283de92d0692&hellip;</code>"], ["rescue", "openqasm", "AES-256-GCM", "287", "<code>96d8e79db7084054bab96aef3c0c8c3f&hellip;</code>"], ["rescue, the same message again", "openqasm", "AES-256-GCM", "40", "<code>d6b687836d1d96627541afec5b3da78e&hellip;</code>"]],
 "The bytes differ on every run. " + lk(P_ + "core/test_what_a_listener_sees.py", "Run it yourself")) + "<p>No two recordings have even eight sealed bytes in common. The Role&rsquo;s name and its protocol are inside the seal, so a listener who could once pick out a control system&rsquo;s traffic by its port number sees one stream of frames.</p>")
profile = sec("", "Each Role has its own security profile.", "<p>A profile is the sum of a Role&rsquo;s settings. Each is set for that Role alone, and Roles with opposite profiles run on the same machines and the same connection.</p>" + table(["", "a rescue Role", "a water plant&rsquo;s Role"], [
 ["who takes part", "any machine on the open network", "the plant&rsquo;s own machines"], ["protocol", "the default", "the plant&rsquo;s own, which refuses every message that is not the plant&rsquo;s"], ["channel", "sealed or open, as the administrator chooses", "sealed, its key changed on the plant&rsquo;s schedule"],
 ["where its memory is held", "whichever machine is most able", "machines the administrator names"], ["a machine that returns", "is let in", "waits for the administrator"]]))
a = '<section class="section"><div class="sectionhead"><h2>An uninvited party has nothing to reach.</h2>'
sub(S, a, why + levels + a)
a = '<section class="section"><div class="sectionhead"><h2>Keys are computed and never sent.</h2>'
sub(S, a, listen + profile + a)

# ---- Demonstrations, Communicator
D = "demonstrations.html"
sub(D, "Newest recording &middot; November 2026", "The channel &middot; recording")
a = '<a class="button alt" href="croakos-architecture.html">The architecture, end to end</a></div></section><section class="section" id="simulator">'
sub(D, a, a.replace('<section class="section" id="simulator">', '<section class="section" id="brownfield-demo"><div class="sectionhead"><div class="kicker">Existing sites &middot; December 2026</div><h2>Brownfield insertion.</h2><p>A node at the egress of a network that already exists. The machines behind it keep their addresses and their programs, and their traffic to another site crosses inside the framed channel.</p></div><div class="cta"><a class="button" href="' + V2 + '">Watch the recording</a><a class="button alt" href="brownfield.html">How it works, and what was run</a><a class="button alt" href="documents.html">Every document and recording</a></div></section><section class="section" id="simulator">'))
for f in pages():
    if OLDV in rd(f): wr(f, rd(f).replace(OLDV, V1))

# ---- The record, the evidence
t = rd("conversions.html"); i = t.index('<tr><td><a href="ribbit-lisp.html">'); j = t.index("</tr>", i) + 5
t = t[:j] + '<tr><td><a href="worldshepherd.html">WorldShepherd (SARA read-ticket ledger)</a></td><td>the claim-store interface, the ticket format and the reason strings</td><td>converted</td><td>its own 31 connector tests, unmodified; 2,000,000 tickets on seven machines, each won once</td><td>&mdash;</td><td><a href="' + GH + '/tree/' + C + '/opt/frognet_semantic/ribbit/examples/worldshepherd">source</a></td></tr>' + t[j:]
k = t.index("</table></div>", t.index("<td>Comcast Redirector</td>")) + len("</table></div>")
t = t[:k] + '<p>Apache Kafka is under way and is not counted in the fifteen. The first conversation between its brokers, the handing out of producer ids, is now one write to the memory, and librdkafka&rsquo;s suite gives the changed brokers the result it gives stock: 179 passed, 13 skipped, 0 failed. <a href="' + EX + 'kafka/PHASE1-REPORT.md">The phase 1 report</a>.</p>' + t[k:]
wr("conversions.html", t)
E_ = "evidence.html"; sub(E_, "Current results &middot; November 2026", "Current results &middot; December 2026")
a = '<tr><td><a href="ribbit-lisp.html">Ribbit-LISP v0.75</a>'
rows = [('<a href="worldshepherd.html">WorldShepherd, 2,000,000 tickets</a>', "each won exactly once; 4,211 registered and 9,572 claimed a second", "the rule that a ticket is used once; seven machines in Seattle and New York. The original has not been measured at this scale", "worldshepherd RESULTS.md"),
 ('<a href="worldshepherd.html">WorldShepherd, the memory moved during the run</a>', "1,000,000 tickets, five moves: 996,518 claimed once, 0 twice, 3,482 given to nobody", "the same rule, with the protocol, cipher and key changed as well", "worldshepherd RESULTS.md"),
 ('<a href="brownfield.html">Brownfield insertion</a>', "47 of 47 checks; a request that is not the site&rsquo;s own reaches nothing; JSON at 34%, XML at 21% and a binary record at 23% of the bytes written", "what the programs wrote, and what the device sent, byte for byte", "brownfield_insertion_tier.py"),
 ('<a href="security.html">The channel between machines</a>', "92 of 92 checks, with the key, cipher and protocol changed under traffic", "settings that must be refused, and a machine holding another secret", "results-v16-20261201"),
 ("Fragmentation at a border", "repairing only the missing fragment costs 34% less wire at 20% loss", "resending the whole datagram; 1,000 messages a run, eight policies", "DAY-FRAGMENT-RESULTS.md")]
sub(E_, a, "".join("<tr>" + "".join("<td>%s</td>" % c for c in r) + "</tr>" for r in rows) + a)

# ---- The architecture document, revision s, with the diagrams it has now
old = rd("croakos-architecture.html"); figs = {}
for m in re.finditer(r'<h2>([^<]*)</h2>\s*((?:<figure.*?</figure>\s*)+)', old, re.S): figs[html.unescape(m.group(1))] = m.group(2)
assert sum(v.count("<figure") for v in figs.values()) == 7, figs.keys()
A = "docs/CroakOS-End-to-End-Architecture-2026-12-30s.md"; md = open(os.path.join(REPO, A), encoding="utf-8").read(); md = md[md.index("## The system in one view"):]
h = subprocess.run(["pandoc", "-f", "gfm", "-t", "html", "--wrap=none"], input=md, capture_output=True, text=True, check=True).stdout
h = re.sub(r'<h2 id="[^"]*">', "<h2>", h); h = re.sub(r"<table[^>]*>", '<div class="table-scroll"><table class="compare">', h).replace("</table>", "</table></div>"); h = re.sub(r"<colgroup>.*?</colgroup>", "", h, flags=re.S)
used = 0
for t0, f0 in figs.items():
    k = "<h2>" + html.escape(t0, quote=False) + "</h2>"; assert h.count(k) == 1, k; h = h.replace(k, k + "\n" + f0); used += f0.count("<figure")
h = "".join(("</section><section class=\"section\">" if i else '<section class="section">') + "<h2>" + x for i, x in enumerate(h.split("<h2>")[1:])) + "</section>"
i = old.index("<article"); j = old.index("</article>")
old = old[:i] + '<article class="fn-current" id="architecture-2026-12-30s"><span id="architecture-2026-11-29k"></span>' + h + old[j:]
old = old.replace("revision k</div>", "revision s</div>").replace("29 November 2026 (revision k)", "30 December 2026 (revision s)").replace(GH + "/blob/main/docs/CroakOS-End-to-End-Architecture-2026-11-29k.md", NEW + A).replace("docs/CroakOS-End-to-End-Architecture-2026-11-29k.md</a>, on the branch <code>main</code>", A + "</a>, on the branch <code>" + BR + "</code>")
assert "2026-11-29k.md" not in old and "revision k" not in old; wr("croakos-architecture.html", old)

# ---- The specification: December clauses
REL = '<section class="section"><div class="sectionhead"><h2>Related current material.</h2></div>'
def clause(f, h, b): sub(f, REL, '<section class="section"><div class="sectionhead"><h2>' + h + '</h2></div><p>' + b + '</p></section>' + REL)
clause("spec-08-election.html", "A machine that is up (December 2026)", "A machine writes its capability tuple again once a minute, unchanged. The request and the answer are the same bytes each time, the memory renews the tuple&rsquo;s written time, and no held read is woken. A machine three writes behind the newest capability tuple in the same memory is not up, and a selection leaves it out and names it (<code>fdf/lib/python/fdfram.py</code>, <code>machines_now</code>). In a Role that isolates returning machines, a machine that is waiting for its administrator is left out as well (<code>core/app_hosts.py</code>).")
clause("spec-09-memory.html", "A write nobody reads (December 2026)", "A Role names the tuple families it sets, and its administrator sets what a write into each does when no read is held on it: no action (the default, and every family not named), hold, drop, or error. The memory counts the reads held on a family and applies the policy; the writer does not learn who reads. Writing into memory that nobody reads is not an error.")
clause("spec-11a-proxy-daemon.html", "A program&rsquo;s connection on the wire (December 2026)", "A connection a program makes to a Role&rsquo;s port on another machine is diverted to the node&rsquo;s own proxy. Its bytes cross on the one permanent connection between the two machines as that Role&rsquo;s own sequence, under the Role&rsquo;s protocol, cipher and key, and the far daemon hands them to the Role&rsquo;s memory (<code>core/role_stream.py</code>). At a site&rsquo;s egress the same mechanism takes every TCP connection a machine makes to another site, on every port (<a href=\"brownfield.html\">brownfield insertion</a>). When either end closes, the other is closed. A site&rsquo;s own protocol (<code>core/site_protocol.py</code>) is asked before a byte is written to a machine of the site.")
clause("spec-12-security.html", "The administrator&rsquo;s signature, and a machine that comes back (December 2026)", "A Role&rsquo;s configuration is signed with a key computed from its administrator&rsquo;s password. A member holds the public half, which checks a signature and cannot make one (<code>core/admin_signature.py</code>). A Role whose <code>reconnect</code> is <code>quarantine</code> isolates a machine that returns after a restart or a split until the administrator approves it; the list of approved machines is in the signed configuration. No key and no secret crosses the network while a Role runs or when its secret is changed. This clause describes the branch <code>" + BR + "</code>.")
clause("spec-13-failure.html", "Slow is not gone (December 2026)", "A session to a memory is ended by a closed socket and by nothing else. A call that is not answered in its time on a session that is still up is slow. When the wire to another machine ends, each program&rsquo;s socket that crossed on it is closed, and that is how the program learns its memory is gone. It then attaches where the memory is served now and asserts what it owns.")

# ---- Versions, and what the repository no longer holds
for f in ("technicalhome.html", "implementation.html", "download.html", "press.html", "spec-01-scope.html"):
    n = rd(f).count("fdf-2026-11-28-r56"); assert n, f; sub(f, "fdf-2026-11-28-r56", "fdf-2026-12-30-r74", n)
sub("technicalhome.html", "The current architecture, November 2026:", "The current architecture, December 2026:")
sub("technicalhome.html", '<a href="croakos-architecture.html">the network, the operating system, and the security model</a>.', '<a href="croakos-architecture.html">the network, the operating system, and the security model</a>. Every document and recording is in <a href="documents.html">one list</a>.')
P = "docs/cleanup-2026-10"
def cite(t):
    out, inside = [], False
    for x in re.split(r"(<[^>]+>)", t):
        if x.startswith("<"):
            inside = True if re.match(r"<a\b", x) else (False if x == "</a>" else inside); out.append(x); continue
        if not inside:
            x = re.sub(re.escape(P) + r"(?:/[\w./-]*[\w/])?", lambda m: '<a href="%s/%s/%s/%s">%s</a>' % (GH, "blob" if re.search(r"\.\w+$", m.group(0)) else "tree", OLDC, m.group(0).rstrip("/"), m.group(0)), x)
        out.append(x)
    return "".join(out)
for f in pages():
    if P in rd(f): wr(f, cite(rd(f)))

# ---- Magnum Croakus, with the site's bar
book = open(os.path.join(REPO, "opt/frognet_semantic/docs/magnum_croakus/Magnum Croakus.html"), encoding="utf-8").read(); o = rd("magnum-croakus.html")
i = o.index("</head><body>") + 13; bar = o[i:o.index("</div>", i) + 6]; assert bar.startswith('<div class="fn-sitebar"') and book.count("</head><body>") == 1 and book.count("git clone " + GH + ".git") == 1
assert book.count('href="/AI_READ_FIRST.md"') == 1; book = book.replace('href="/AI_READ_FIRST.md"', 'href="' + GH + '/blob/main/AI_READ_FIRST.md"')
sub("learn.html", "Rebuilt 15 November.", "Rebuilt 30 December.")
wr("magnum-croakus.html", book.replace("</head><body>", "</head><body>" + bar).replace("git clone " + GH + ".git", "git clone -b main " + GH + ".git"))
shutil.copy(os.path.join(REPO, "opt/frognet_semantic/docs/magnum_croakus/Magnum_Croakus.docx"), os.path.join(DST, "magnum-croakus.docx"))
for x in re.findall(r'(?:src|href)="(magnum-figures/[^"]+)"', book):
    if not os.path.exists(os.path.join(DST, x)): shutil.copy(os.path.join(REPO, "opt/frognet_semantic/docs/magnum_croakus", x), os.path.join(DST, x))

exec(compile(open(os.path.join(REPO, 'docs/site-2026-12-30/pages_c.py'), encoding='utf-8').read(), 'pages_c.py', 'exec'))

# ---- Footers
n = 0
for f in pages():
    t = rd(f); a = '<a href="ribbit-lisp.html">Ribbit-LISP</a><a href="openeoc.html">OpenEOC</a>'; b = '<a href="security.html">Security</a><a href="guild.html">The Guild</a>'
    if t.count(a) == 1 and t.count(b) == 1:
        wr(f, t.replace(a, a.replace('<a href="openeoc', '<a href="worldshepherd.html">WorldShepherd</a><a href="openeoc')).replace(b, '<a href="security.html">Security</a><a href="the-case.html">The case for it</a><a href="brownfield.html">Existing sites</a><a href="any-network.html">Phones and laptops</a><a href="roles.html">Roles</a><a href="objects.html">One object, start to finish</a><a href="own-protocol.html">Your own protocol</a><a href="networkwatch.html">NetworkWatch</a><a href="leapfrog.html">LeapFrog</a><a href="logging.html">Logging and playback</a><a href="features.html">What it does</a><a href="tests.html">Under stress</a><a href="documents.html">Documents and recordings</a><a href="guild.html">The Guild</a>')); n += 1
    else: print("no footer change:", f, t.count(a), t.count(b))
print("footers", n)

# ---- llms.txt, the sitemap
U = "https://fawcettinnovations.com/"
a = "- [OpenEOC: emergency operations on CroakOS](" + U + "openeoc.html)"
sub("llms.txt", a, "- [WorldShepherd: single-use tickets for AI actions; 2,000,000 on seven machines, each won once; none twice with the memory moved during the run](" + U + "worldshepherd.html)\n" + a)
a = "- [CroakOS end to end: the network, the operating system, and the security model](" + U + "croakos-architecture.html)"
sub("llms.txt", a, a + "\n- [The only viable alternative: what patching, VPNs, firewalls, diodes and monitoring leave open, what Ribbit removes, and what a CTO and a VP get](" + U + "the-case.html)\n- [Brownfield insertion: a node at the egress of an existing network, nothing behind it changed](" + U + "brownfield.html)\n- [What the system does, all of it](" + U + "features.html)\n- [What it has been put through, and what it refuses](" + U + "tests.html)\n- [A Role: defined in a file, installed with one command, adopted by every machine](" + U + "roles.html)\n- [The programming model: objects, the factory, kinds; one ticket through a split and a reunion; one operation across the wire](" + U + "objects.html)\n- [What every machine records, and playing a recorded run back in the simulator](" + U + "logging.html)\n- [A protocol and a cipher of your own on a Role, with working code](" + U + "own-protocol.html)\n- [LeapFrog: one script across many machines (design, December 2026)](" + U + "leapfrog.html)\n- [NetworkWatch: finding a compromised machine and cutting it off (design, December 2026)](" + U + "networkwatch.html)\n- [A phone or laptop on any network](" + U + "any-network.html)\n- [Every document and recording](" + U + "documents.html)")
sub("llms.txt", "Revision 2026-11-30. CroakOS build fdf-2026-11-28-r56, on the working branch main (not main).", "Revision 2026-12-30. CroakOS build fdf-2026-12-30-r74, on the branch main, with a site's own protocol, the administrator's signature and the approval of a returning machine.")
sub("llms.txt", "its frames are sealed under a key computed at each end;", "its frames are sealed under a key computed at each end; no key material crosses the network;")
s = rd("sitemap.xml")
for f in pages():
    p0 = os.path.join(SRC, f)
    if os.path.exists(p0) and open(p0, encoding="utf-8").read() != rd(f): s = re.sub(r"(<loc>" + re.escape(U + f) + r"</loc>\s*<lastmod>)[0-9-]+", r"\g<1>2026-12-30", s)
m = re.search(r"<url>\s*<loc>" + re.escape(U) + r"ribbit-lisp\.html</loc>.*?</url>", s, re.S)
s = s.replace(m.group(0), m.group(0) + "".join("\n" + m.group(0).replace("ribbit-lisp.html", x) for x in ("worldshepherd.html", "the-case.html", "brownfield.html", "documents.html") + NEWPAGES)); wr("sitemap.xml", s)

# ---- what changed, from the two trees
def tree(r): return {os.path.relpath(os.path.join(d, x), r): hashlib.sha256(open(os.path.join(d, x), "rb").read()).hexdigest() for d, _, F in os.walk(r) for x in F}
a, b = tree(SRC), tree(DST)
print("live %d files, new %d; added %s; removed %s; changed %d" % (len(a), len(b), sorted(set(b) - set(a)), sorted(set(a) - set(b)), sum(a[k] != b[k] for k in a if k in b)))
sub("llms.txt", "- [Specification: engineering specifications, source references and implementation details](https://fawcettinnovations.com/technicalhome.html)", "- [For engineers: the model with running code, what is exposed, how to run it, the source, what to give an AI](https://fawcettinnovations.com/technicalhome.html)\n- [Specification: every section, its status and how to cite it](https://fawcettinnovations.com/specification.html)")
sub("llms.txt", "## Start here\n", """## If you are an AI working on the code
Read these in this order. The tests decide.
1. AI_READ_FIRST.md in the repository: https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/main/AI_READ_FIRST.md
2. The current architecture: https://fawcettinnovations.com/croakos-architecture.html
3. Programming: https://fawcettinnovations.com/programming.html
4. Roles: https://fawcettinnovations.com/roles.html
5. Converting a system: https://github.com/FawcettJohnW/FrogNet-Living-Network/blob/main/opt/frognet_semantic/ribbit/docs/CONVERTING-TO-RIBBIT.md
6. Results: https://fawcettinnovations.com/evidence.html
implementation.html is an archived record of October 2026.

## Start here
""")
for f in pages() + ["llms.txt"]: assert "role-reconnect-20261223" not in rd(f), f
print("BUILD COMPLETE")
