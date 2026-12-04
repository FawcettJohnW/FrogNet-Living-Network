#!/usr/bin/env python3
"""Adds the WorldShepherd load-test result to a copy of the live site. Source tree: site-orig (the live site as mirrored).
Output: site-new. Every substitution must match exactly once, or the build stops."""
import os, re, shutil, glob
SRC, DST = "/home/claude/site-orig", "/home/claude/site-new"
OLD_BR, BR = "communicator-keys-20261124", "worldshepherd-ribbit-20261124"
R = "https://github.com/FawcettJohnW/FrogNet-Living-Network"
WS = R + "/blob/" + BR + "/opt/frognet_semantic/ribbit/examples/worldshepherd"
LOG = []
if os.path.exists(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
def rd(f): return open(os.path.join(DST, f), encoding="utf-8").read()
def wr(f, t): open(os.path.join(DST, f), "w", encoding="utf-8").write(t)
def sub(f, a, b, why, n=1):
    t = rd(f); assert t.count(a) == n, (f, a[:70], t.count(a)); wr(f, t.replace(a, b)); LOG.append((f, why))

# ---- 1. the new page, in the shell of an existing application page
shell = rd("ribbit-lisp.html")
head_end = shell.index("<main>"); foot = shell[shell.index("</main>"):]
head = shell[:head_end]
TITLE = "WorldShepherd on shared memory: 2,000,000 tickets, each won once | FrogNet"
DESC = ("Brandon Davis's WorldShepherd issues a single-use ticket for each action an AI assistant is allowed to take. Rebuilt on "
        "FrogNet shared memory and run on six machines in Seattle and New York on 3 December 2026: 2,000,000 tickets, each won "
        "exactly once, none twice, none lost, with every machine setting its own pace.")
old_title = re.search(r"<title>(.*?)</title>", head).group(1)
old_desc = re.search(r'<meta content="([^"]*)" name="description"/>', head).group(1)
assert head.count(old_title) == 2 and head.count(old_desc) == 2
head = head.replace(old_title, TITLE).replace(old_desc, DESC).replace("ribbit-lisp.html", "worldshepherd.html")
main = '''<main><div class="breadcrumbs"><a href="index.html">FrogNet</a> / <a href="conversions.html">Applications</a> / WorldShepherd</div><section class="pagehero"><div class="kicker">Case study &middot; WorldShepherd</div><h1>Two million tickets, each won once.</h1><p class="lede">WorldShepherd is Brandon Davis&rsquo;s system for controlling what an AI assistant is allowed to do. When the assistant wants to take an action, a policy engine decides whether it may. A yes issues a ticket: a single-use permission for exactly that action, good for at most five minutes. A ticket may be used once, no matter how many machines ask for it and no matter what fails. In this conversion a ticket is an object in the network&rsquo;s memory. A machine that wants work asks for the next available ticket, and it gets one or it gets nothing.</p></section><section class="section"><div class="sectionhead"><div class="kicker">3 December 2026 &middot; build 0.22</div><h2>Measured on six machines in two cities.</h2><p>One machine registers the tickets. Six others claim them while they are being registered: Seattle5, Seattle7 and Seattle3B in Seattle, and New-York-1, New-York-2 and BABox in New York, about 100 ms away. Seattle7 and Seattle3B are on wifi, and Seattle7&rsquo;s wifi is poor. The memory was held on a seventh machine, BAMacBook.</p></div><div class="table-scroll"><table class="compare results"><caption>Run de0ca632. <a href="''' + WS + '''/RESULTS.md">RESULTS.md</a> &middot; <a href="''' + WS + '''/DESIGN.md">DESIGN.md</a></caption><tr><th></th><th>measured</th></tr><tr><td>tickets registered</td><td>2,000,000 in 404.5 s: 4,945 a second</td></tr><tr><td>claim requests, the six machines together</td><td>2,184,636: 5,400 a second</td></tr><tr><td>tickets won exactly once</td><td><strong>2,000,000</strong></td></tr><tr><td>won twice</td><td>0</td></tr><tr><td>never won</td><td>0</td></tr><tr><td>requests that had to be made again</td><td>0</td></tr><tr><td>time to claim, median</td><td>526 ms</td></tr><tr><td>reading every ticket afterwards to verify</td><td>203.7 s</td></tr></table></div><p>The same day, on the same machines and build, 80,000 tickets passed, 800,000 passed in about two minutes, and a second run of 2,000,000 passed.</p><div class="table-scroll"><table class="compare results"><tr><th>machine</th><th>where</th><th>tickets won</th></tr><tr><td>BABox</td><td>New York</td><td>740,984</td></tr><tr><td>New-York-1</td><td>New York</td><td>355,489</td></tr><tr><td>Seattle5</td><td>Seattle</td><td>293,544</td></tr><tr><td>Seattle3B</td><td>Seattle, wifi</td><td>246,084</td></tr><tr><td>New-York-2</td><td>New York</td><td>205,321</td></tr><tr><td>Seattle7</td><td>Seattle, poor wifi</td><td>158,578</td></tr><tr><td>all six</td><td></td><td>2,000,000</td></tr></table></div></section><section class="section"><div class="sectionhead"><div class="kicker">Adaptive</div><h2>Each machine throttles its own side.</h2><p>The machines are not equal and neither are the links between them. Each machine times its own requests and decides for itself how many to send at once. When the answers come back quickly it sends more. When they slow down it sends fewer, and it comes back up when the other side recovers. It does this from the measured performance of the other side. Nothing is asked of the other machine and nothing is configured for a link.</p></div><div class="grid3"><div class="card"><h3>Seattle7, on poor wifi</h3><p>During the run its window grew 15 times and shrank 11 times. Its slowest batch of requests took 4.98 s. None of its requests had to be made again. It won 158,578 tickets.</p></div><div class="card"><h3>Slow is not failed</h3><p>A fast machine on a fast link gets more of the work and a slow one gets less. A machine that is slow and still answering is slow. Nothing fails from being slow, and no ticket is lost because of it.</p></div><div class="card"><h3>Per machine, per Role</h3><p>The pacing belongs to each machine and to this Role. A network with slow and fast links in it carries the same service on all of them, each at the pace it can keep.</p></div></div></section><section class="section"><div class="sectionhead"><div class="kicker">What was kept, and what went</div><h2>The contract is his.</h2></div><div class="grid3"><div class="card"><h3>Kept</h3><p>The part of WorldShepherd&rsquo;s SARA that is written to work across machines: the read-ticket ledger, where a ticket issued by one machine must be claimed exactly once by another. Its interface, its ticket format and its 31 tests are unchanged, and the tests pass.</p></div><div class="card"><h3>Went</h3><p>The database that every machine asked to decide who won. The original design uses one as the single referee.</p></div><div class="card"><h3>In its place</h3><p>A ticket is unassigned from the moment it is created until it is assigned. Asking for the next one is a single call. Nobody fights over a ticket and nobody asks for one that is taken.</p></div></div><p>The original at this scale across the same machines has not been measured, so there is no side-by-side number here. The method is at <a href="converting.html">converting a system</a>; the other applications are in <a href="conversions.html">the record</a>.</p></section>'''
wr("worldshepherd.html", head + main + foot); LOG.append(("worldshepherd.html", "NEW PAGE: the WorldShepherd case study and the 3 December load test"))

# ---- 2. the Applications page
row_lisp = rd("conversions.html"); i = row_lisp.index('<tr><td><a href="ribbit-lisp.html">'); j = row_lisp.index("</tr>", i) + 5
lisp_row = row_lisp[i:j]
ws_row = ('<tr><td><a href="worldshepherd.html">WorldShepherd (SARA read-ticket ledger)</a></td><td>the claim-store interface, the ticket format and the reason strings</td>'
          '<td>converted</td><td>its own 31 connector tests, unmodified; 2,000,000 tickets across six machines, each won once</td><td>1 day</td>'
          '<td><a href="' + WS.replace("/blob/", "/tree/") + '">source</a></td></tr>')
sub("conversions.html", lisp_row, lisp_row + ws_row, "the record: a row for WorldShepherd")
for f, a, b in [("conversions.html", "Fourteen systems, one programming model", "Fifteen systems, one programming model"),
                ("croakos-talk.html", "fourteen systems built or converted", "fifteen systems built or converted"),
                ("overview.html", "Fourteen systems built or converted", "Fifteen systems built or converted"),
                ("press.html", "Fourteen systems built or converted", "Fifteen systems built or converted"),
                ("index.html", "Fourteen systems already built on it", "Fifteen systems already built on it")]:
    sub(f, a, b, "fourteen systems is now fifteen")
t = rd("get-started.html"); assert t.count("Fourteen systems") == 2
wr("get-started.html", t.replace("Fourteen systems", "Fifteen systems")); LOG.append(("get-started.html", "fourteen systems is now fifteen (2 places)"))

# ---- 3. the Evidence page: the result beside the others
ev = rd("evidence.html"); i = ev.index('<tr><td><a href="ribbit-lisp.html">Ribbit-LISP v0.75</a>')
ev_row = ('<tr><td><a href="worldshepherd.html">WorldShepherd, 2,000,000 tickets</a></td><td>each won exactly once, 0 twice, 0 lost; 4,945 registered and 5,400 claimed a second; every machine set its own pace</td>'
          '<td>the rule that a ticket is used once; six machines in Seattle and New York, two on wifi. The original has not been measured at this scale</td><td>worldshepherd RESULTS.md</td></tr>')
wr("evidence.html", ev[:i] + ev_row + ev[i:]); LOG.append(("evidence.html", "current results: a row for the WorldShepherd load test"))
sub("evidence.html", "Current results &middot; November 2026", "Current results &middot; December 2026", "the current-results heading says December")

# ---- 4. the home page: one card beside the other results
home = rd("index.html"); a = '<div class="card"><h3>An Internet routing service that keeps up</h3>'
card = ('<div class="card"><h3>Control over what an AI may do, under load</h3><p>A system that issues a single-use permission for each action an AI assistant takes, '
        'run across six machines in two cities.</p><div class="stat">2,000,000, each won once</div><p class="small">None won twice and none lost. Each machine set its own pace from what it measured, '
        'on fast links and on poor wifi. <a href="worldshepherd.html">The case study</a></p></div>')
sub("index.html", a, card + a, "home page: a card for the WorldShepherd result, beside the other results")

# ---- 5. every page's footer: the application is listed
n = 0
for p in sorted(glob.glob(DST + "/*.html")):
    f = os.path.basename(p); t = rd(f); a = '<a href="ribbit-lisp.html">Ribbit-LISP</a><a href="openeoc.html">OpenEOC</a>'
    if t.count(a) == 1:
        wr(f, t.replace(a, '<a href="ribbit-lisp.html">Ribbit-LISP</a><a href="worldshepherd.html">WorldShepherd</a><a href="openeoc.html">OpenEOC</a>')); n += 1
LOG.append(("(%d pages)" % n, "footer, Applications column: WorldShepherd"))

# ---- 6. GitHub links: the working branch is now worldshepherd-ribbit-20261124
n = 0
for p in sorted(glob.glob(DST + "/*.html")) + [DST + "/llms.txt"]:
    f = os.path.basename(p); t = rd(f)
    if OLD_BR in t: wr(f, t.replace(OLD_BR, BR)); n += 1
LOG.append(("(%d files)" % n, "GitHub links and the home page's footnote name the working branch " + BR + " in place of " + OLD_BR))

# ---- 6a. the architecture page: the three rules of 3 December, in the section on Roles
sub("croakos-architecture.html", "are on the <code>" + BR + "</code> branch. The SARA ticket conversion is on the <code>" + BR + "</code> branch.",
    "and the SARA ticket conversion, are on the <code>" + BR + "</code> branch.", "the architecture page: one sentence that named the same branch twice")
import html as _h
paras = [x for x in open("/home/claude/sitebuild/arch_add.md", encoding="utf-8").read().split("\n\n") if x.strip()]
def md(x):
    x = _h.escape(x, quote=False).replace("'", "\u2019")
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", x)
arch = "".join("<p>" + md(x) + "</p>\n" for x in paras)
arch = arch.replace("none twice, none lost.", 'none twice, none lost (<a href="worldshepherd.html">the case study</a>).')
a2 = '</section><section class="section"><h2>4. The abstraction points a service author controls</h2>'
sub("croakos-architecture.html", a2, arch + a2, "the architecture page, section 3 (Roles): a Role names the families it sets; a machine is up while it keeps saying so; flow control belongs to the sender (added 3 December 2026; the page is otherwise revision k)")

# ---- 6c. the specification pages: current-implementation clauses for the three rules
REL = '<section class="section"><div class="sectionhead"><h2>Related current material.</h2></div>'
def clause(f, h, body, why):
    sub(f, REL, '<section class="section"><div class="sectionhead"><h2>' + h + '</h2></div><p>' + body + '</p></section>' + REL, why)
clause("spec-08-election.html", "A machine that is up (December 3, 2026, r63)",
       "A machine writes its capability tuple again once a minute, unchanged. The request and the answer are the same bytes each time, the memory renews the tuple\u2019s written time, and no held read is woken. A machine three writes behind the newest capability tuple in the same memory is not up. A selection among machines leaves out one that is not up and names it (<code>fdf/lib/python/fdfram.py</code>, <code>machines_now</code>). A session that is open does not show that a machine\u2019s programs are running.",
       "election spec, current clauses: a machine that is up")
clause("spec-13-failure.html", "Slow is not gone (December 3, 2026)",
       "A session that has ended is gone. A call that is not answered in its time on a session that is still up is slow: in the WorldShepherd Role the sender pauses, makes the call again, and reduces how many calls it sends at once, from its own measured call times. This is in that Role\u2019s code, not in the core session layer. A machine that has stopped while its sockets stay open is found by the age of its capability tuple (\u00a78).",
       "failure spec, current clauses: slow is not gone")
clause("spec-09-memory.html", "A write nobody reads (December 2, 2026)",
       "A Role names the tuple families it sets, and its administrator sets what a write into each does when no read is held on it: no action (the default, and every family not named), hold, drop, or error. The memory counts the reads held on a family and applies the policy; the writer does not learn who reads. Writing into memory that nobody reads is not an error.",
       "memory spec, current clauses: a write nobody reads")

# ---- 6b. Magnum Croakus: the book as the generator now builds it, with the site's bar and the branch in its clone command
book = open("/home/claude/FrogNet-Living-Network/opt/frognet_semantic/docs/magnum_croakus/Magnum Croakus.html", encoding="utf-8").read()
old = open(os.path.join(SRC, "magnum-croakus.html"), encoding="utf-8").read()
i = old.index("</head><body>") + len("</head><body>"); j = old.index("</div>", i) + len("</div>")
bar = old[i:j]; assert bar.startswith('<div class="fn-sitebar"'), bar[:40]
assert book.count("</head><body>") == 1 and book.count("git clone " + R + ".git") == 1
book = book.replace("</head><body>", "</head><body>" + bar).replace("git clone " + R + ".git", "git clone -b " + BR + " " + R + ".git")
wr("magnum-croakus.html", book); LOG.append(("magnum-croakus.html", "the book as built on 3 December: chapter 3 gains the load result; chapter 17a gains three sections (a role names the families it sets; a machine is up while it keeps saying so; each sender paces itself)"))

# ---- 7. llms.txt and the sitemap
sub("llms.txt", "- [Ribbit-LISP: lispers.net on shared memory; 17x lookups over the Internet](https://fawcettinnovations.com/ribbit-lisp.html)",
    "- [Ribbit-LISP: lispers.net on shared memory; 17x lookups over the Internet](https://fawcettinnovations.com/ribbit-lisp.html)\n"
    "- [WorldShepherd: single-use tickets for AI actions on shared memory; 2,000,000 tickets on six machines, each won once; each machine paces itself](https://fawcettinnovations.com/worldshepherd.html)",
    "llms.txt: the WorldShepherd page")
sub("llms.txt", "A Role has its own protocol, cipher and secret;", "A Role names the tuple families it sets and its admin sets what a write does when nobody reads (none, hold, drop, error); a machine is up while it rewrites its capability tuple once a minute; in the WorldShepherd Role each sender paces itself from its own measured call times. A Role has its own protocol, cipher and secret;", "llms.txt: the three rules of 3 December")
sub("llms.txt", "Revision 2026-11-30. CroakOS build fdf-2026-11-28-r56,", "Revision 2026-12-03. CroakOS build fdf-2026-12-03-r63,", "llms.txt: revision and build")
changed = sorted(os.path.basename(p) for p in glob.glob(DST + "/*.html") if os.path.exists(os.path.join(SRC, os.path.basename(p))) and rd(os.path.basename(p)) != open(os.path.join(SRC, os.path.basename(p)), encoding="utf-8").read())
s = rd("sitemap.xml")
for f in changed:
    s = re.sub(r"(<loc>https://fawcettinnovations\.com/" + re.escape(f) + r"</loc><lastmod>)[0-9-]+", r"\g<1>2026-12-03", s)
a = '<url><loc>https://fawcettinnovations.com/ribbit-lisp.html</loc><lastmod>2026-12-03</lastmod></url>'
assert s.count(a) == 1, s.count(a)
s = s.replace(a, a + a.replace("ribbit-lisp.html", "worldshepherd.html"))
wr("sitemap.xml", s); LOG.append(("sitemap.xml", "the new page; lastmod 2026-12-03 on every changed page"))
open("/home/claude/sitebuild/CHANGES.txt", "w").write("\n".join("%s: %s" % x for x in LOG) + "\n")
print("\n".join("%s: %s" % x for x in LOG))
