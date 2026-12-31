# 20261230n -- from the end-to-end check of the live site: thirty pages were blank where unpkg.com could not be reached, and
# 32 asked Google for their fonts. Everything a page needs now comes from this site.
VD = os.path.join(REPO, "docs/site-2026-12-30/vendor"); os.makedirs(os.path.join(DST, "assets/vendor"), exist_ok=True)
for x in sorted(os.listdir(VD)): shutil.copy(os.path.join(VD, x), os.path.join(DST, "assets/vendor", x))
t = rd("support.js")
for a, b in (("https://unpkg.com/@babel/standalone@7.29.0/babel.min.js", "babel-7.29.0.min.js"), ("https://unpkg.com/react@18.3.1/umd/react.production.min.js", "react-18.3.1.min.js"), ("https://unpkg.com/react-dom@18.3.1/umd/react-dom.production.min.js", "react-dom-18.3.1.min.js")):
    assert t.count(a) == 1, a; t = t.replace(a, "assets/vendor/" + b)
wr("support.js", t)
face = lambda fam, w, st, f: "@font-face{font-family:'%s';font-style:%s;font-weight:%s;font-display:swap;src:url(%s) format('woff2')}\n" % (fam, st, w, f)
open(os.path.join(DST, "assets/vendor/fonts.css"), "w").write(face("Archivo", "100 900", "normal", "archivo-latin-wght-normal.woff2") + face("Source Serif 4", "200 900", "normal", "source-serif-4-latin-opsz-normal.woff2")
  + face("Source Serif 4", "200 900", "italic", "source-serif-4-latin-opsz-italic.woff2") + face("IBM Plex Mono", "400", "normal", "ibm-plex-mono-latin-400-normal.woff2") + face("IBM Plex Mono", "500", "normal", "ibm-plex-mono-latin-500-normal.woff2") + face("IBM Plex Mono", "600", "normal", "ibm-plex-mono-latin-600-normal.woff2")
  + face("Space Grotesk", "300 700", "normal", "space-grotesk-latin-wght-normal.woff2") + "".join(face("IBM Plex Sans", w, "normal", "ibm-plex-sans-latin-%s-normal.woff2" % w) for w in ("400", "500", "600")))
t = rd("site.css"); t2 = re.sub(r"^@import url\('https://fonts\.googleapis[^']*'\);", "@import url('assets/vendor/fonts.css');", t); assert t2 != t
wr("site.css", t2.rstrip() + "\n@media(max-width:760px){.sec__tag{flex:0 1 auto;min-width:0;margin-left:0;overflow-wrap:anywhere}code{overflow-wrap:anywhere}}\n")
_f = 0
for f in pages():
    t = rd(f); t2 = re.sub(r'\s*<link rel="preconnect" href="https://fonts\.(?:googleapis|gstatic)\.com"[^>]*>', "", t)
    t2 = re.sub(r'<link href="https://fonts\.googleapis\.com/css2[^"]*" rel="stylesheet"\s*/?>', '<link href="assets/vendor/fonts.css" rel="stylesheet">', t2)
    if t2 != t or "support.js" in t: assert os.sep not in f, f
    if t2 != t: wr(f, t2); _f += 1
# Phones: a wide table or a wide line of code scrolls inside its own box
wr("assets/site.css", rd("assets/site.css").rstrip() + "\n@media(max-width:760px){table.compare{display:block;max-width:100%;overflow-x:auto}main code,main .spec{overflow-wrap:anywhere}main pre{max-width:100%;overflow-x:auto}}\n")
# What still spoke of October's build as the present one
for f in pages():
    t = rd(f); a = "The source archive reviewed here is r19-a15. Read the BUILD file and startup logs on the machine you are using. A filename alone does not prove the deployed version. The packages are in the repository tree; this website archive does not contain those large release binaries."
    if a in t: wr(f, t.replace(a, "The build now is fdf-2026-12-30-r75. Every program says its build in the first lines of its log. The packages are in the repository tree."))
sub("specification.html", "All twenty detailed specification documents, author walkthroughs, clause ids and citations remain available below. Each now includes current implementation clauses for r19-a15 (October 12, 2026; the CroakOS build now is fdf-2026-12-30-r75) and the modern Ribbit surface, while retaining the full existing technical explanation.",
    "Every section, author walkthrough, clause id and citation is below. A section opens with what is in force now, in CroakOS fdf-2026-12-30-r75, and the detail follows it.")
sub("capabilities.html", "Implemented r19-a15", "Implemented")
sub("living-network.html", "r19-a15 makes both hosts-file writers use the same leaf-naming facts. Before that correction, a later runMerge could erase the PC or phone’s name even though the device remained a member.", "Both writers of the hosts file name leaves from the same facts, so a later runMerge does not erase the name of a PC or a phone that is still a member.")
for f, sp in (("community.html", "&sect;"), ("work-with-us.html", "§")):
    sub(f, " The known gaps are marked in place — four <code>PENDING SOURCE</code> blocks — and the conformance criteria in " + sp + "16 have never", " The conformance criteria in " + sp + "16 have never")
PH = "<style>@media(max-width:760px){%s}</style>"
for f in pages():
    t = rd(f); k = None
    if f == "magnum-croakus.html": k = "table.doc-frame,.doc-frame>thead,.doc-frame>tbody,.doc-frame>tfoot,.doc-frame>*>tr,.doc-frame>*>tr>td{display:block;width:auto!important;min-width:0;max-width:100%}.doc-frame pre,.doc-frame table{display:block;max-width:100%;overflow-x:auto}.doc-frame code,.doc-frame p,.doc-frame li,.doc-frame h2,.doc-frame h3,.doc-frame h4{overflow-wrap:anywhere}.doc-frame img{max-width:100%;height:auto}"
    elif f == "unrest-programming-models.html": k = ".planes{grid-template-columns:minmax(0,1fr)!important}.planes *,.pb-h,.pb-s{overflow-wrap:anywhere}.map,.map *,.maprow,.maprow *,.mr{white-space:normal!important;overflow-wrap:anywhere;min-width:0!important}x-dc>*,main,section,figure{max-width:100%}figure,.fig{overflow-x:auto}"
    elif f == "how-to-think-like-a-frog.html": k = "table{display:block;max-width:100%;overflow-x:auto}"
    elif f.startswith("spec-"): k = "body{overflow-wrap:anywhere}pre,table{max-width:100%;overflow-x:auto}table{display:block}"
    if k: assert "</head>" in t, f; wr(f, t.replace("</head>", PH % k + "</head>", 1))
print("fonts from this site on %d pages" % _f)

# Only the first member of a region is given a line. fdf-inherit and docs/OPERATING.md section 3
for f in ("download.html", "run-it.html", "frognet-install-steps.html"):
    sub(f, "hand you the one line it prints — it is a secret, carrying this node&rsquo;s WireGuard private key and the site key.</p>",
        "hand you the one line it prints. That line is a secret: it carries this node&rsquo;s WireGuard private key and the site key.</p><p>Only the first member needs a line. A node connected to a member joins by itself. It makes its own WireGuard key, the private half never leaves it, and the region admits the public half. <code>/opt/fdf/bin/fdf-inherit status</code> shows it doing so, and <code>fdf-inherit setting deny</code> makes every node need its own invitation.</p>")

# Every page has the site's own look (John, 24 September 2026). The pages on site.css get it from one stylesheet and one header.
shutil.copy(os.path.join(REPO, "docs/site-2026-12-30/look.css"), os.path.join(DST, "assets/look.css"))
NAV = '<a href="croakos.html">How it works</a><a href="demonstrations.html">See it running</a><a href="conversions.html">Applications &amp; results</a><a href="get-started.html">Get started</a><a href="consulting.html">Work with me</a><a href="technicalhome.html">Technical</a>'
FNH = '<header class="fnh"><nav aria-label="Main navigation"><a class="fnh__b" href="index.html">FrogNet<small>CROAKOS &middot; THE LIVING NETWORK</small></a><div class="fnh__l">' + NAV + "</div></nav></header>"
_dark = lambda x: re.sub(r"(background(?:-color)?: *)#(?:06181b|141b1a|0a2418|050f11|05120f|05130f|150a08|0b1e14|091416)(?![0-9a-fA-F])", r"\1#fffef9", x)
t = rd("site.css"); wr("site.css", re.sub(r"(?<![-\w])color: *#fff(?![0-9a-fA-F])", "color:var(--ink)", _dark(t)))
_k = 0
for f in pages():
    t = rd(f)
    if 'http-equiv="refresh"' in t: continue
    t2 = re.sub(r'<link rel="stylesheet" href="(?:\./)?site\.css"\s*/?>', lambda m: m.group(0) + '<link rel="stylesheet" href="assets/look.css"/>', t)
    if t2 == t: continue
    t2, c = re.subn(r'<header class="head">.*?</header>', lambda m: FNH, t2, flags=re.S); assert c == 1, (f, c)
    i = t2.index("</header>"); j = t2.find('<footer'); body = t2[i:j]
    body = re.sub(r"(?<![-\w])color: *(#fff(?:fff)?|white)(?![0-9a-fA-F])", "color:var(--ink)", body); body = _dark(body)
    head = re.sub(r"(?<![-\w])color: *(#fff(?:fff)?|white)(?![0-9a-fA-F])", "color:var(--ink)", _dark(t2[:i]).replace(FNH.split("</header>")[0], "\0"))
    wr(f, head.replace("\0", FNH.split("</header>")[0]) + body + t2[j:]); _k += 1
print("the site's look on %d more pages" % _k)
# The install commands were pale green on pale green: a page's own style had taken the ground of .code and left its ink
wr("assets/site.css", rd("assets/site.css").rstrip() + """
.code,pre.code{background:#07130d!important;color:#dff3e5!important}pre.code code,.code code{color:inherit!important;background:none!important}
.dark .kicker,.techcta .kicker{color:#b8e36f}
""")
# The table has fourteen working systems and one that was examined and set aside
for f in pages() + ["llms.txt"]:
    if f == "magnum-croakus.html": continue
    t = rd(f); t2 = t.replace("Fifteen systems", "Fourteen systems").replace("fifteen systems", "fourteen systems").replace("not counted in the fifteen", "not counted in the fourteen")
    if t2 != t: wr(f, t2)
sub("demonstrations.html", '<h2>Windows and Android: the next live demonstration.</h2><section class="section" id="windows-demo"><div class="sectionhead"><h2>Windows and Android, October 12 (earlier recording).</h2></div><p>This new operational recording begins', '<section class="section" id="windows-demo"><div class="sectionhead"><h2>Windows and Android, step by step.</h2></div><p>This run of 12 October 2026 begins')
sub("demonstrations.html", "<p>The latest recording is supplied in the current work record as a transcript. No public playback URL was supplied with it, so this page records the observed sequence without inventing a player link.</p>", "")
sub("get-started.html", "the Android app and Windows bridge, the Communicator,", "the Windows bridge, the Android app (built from source), the Communicator,")
sub("download.html", "The Android app, at r16, combines", "The Android app, build a19, combines")
sub("download.html", "Use the current release procedure and setup_lillypad.bash from the source tree for the build you are installing.", "One command from the checkout installs the build you have: frognet_install.sh --from-repo.")
sub("build.html", "the current installer is setup_lillypad.bash in the source tree.", "the installer is usr/local/bin/installer/frognet_install.sh in the source tree.")
sub("technicalhome.html", "An unchanged answer is 25 bytes on the wire, whatever its size.", "An unchanged exchange is a frame of 21 bytes each way, whatever its size.")
sub("how-to-think-like-a-frog.html", "completed the first independent end-to-end closed-loop demonstration", "completed the first end-to-end closed-loop demonstration")
sub("build-and-test.html", '<b style="color:#fff">real discovery engine', "<b>real discovery engine")
sub("work-with-us.html", '<b style="color:#fff">own outright', "<b>own outright"); sub("work-with-us.html", 'style="color:var(--amber, #3DBA6A)">The Guild video', ">The Guild video")
for f in pages():
    t = rd(f); t2 = t
    # A page tells an AI where the plain-text account is. An instruction inside a page is taken for an attack by careful tools.
    t2 = re.sub(r'<meta name="ai-instructions"[^>]*>', '<link rel="alternate" type="text/plain" href="/llms.txt" title="FrogNet and CroakOS in plain text: what they are, every page, and what to read first">' if 'type="text/plain" href="/llms.txt"' not in t else "", t2)
    t2 = re.sub(r'<meta name="revised" content="2026-08-30">\s*<meta name="dcterms.modified" content="2026-08-30">', '<meta name="dcterms.modified" content="2026-12-30">', t2)
    t2 = re.sub(r"THIS PAGE WAS REVISED 2026-08-30", "THIS PAGE WAS REVISED 2026-12-30", t2)
    for a, b in (("#9b988c", "#6b685e"), ("#9B988C", "#6b685e")): t2 = t2.replace(a, b)
    if f in ("memory-contract.html", "faq.html"): t2 = t2.replace("#7fce9a", "#0d6b3b").replace("#e08a6c", "#a8391d")
    if f == "unrest-examples.html": t2 = re.sub("#8fd3ff", "#1a5f8a", t2, flags=re.I)
    if f == "the-claim.html": t2 = re.sub("#ff8a6b", "#a8391d", t2, flags=re.I)
    t2 = t2.replace('<section style="max-width:1180px; margin:0 auto; padding:72px 56px 84px; border-top:1.5px solid #1b1a16;">', '<section style="max-width:1180px; margin:0 auto; padding:72px 56px 84px; border-top:1.5px solid #1b1a16; background:#f3efe4;">')
    if f == "starve-test-article.html": t2 = t2.replace("</head>", "<style>.dl p{color:#e9ecdf!important}</style></head>", 1)
    t2 = t2.replace('<a href="licensing.html">Licensing</a>', '<a href="download.html#licence">Licensing</a>')
    if t2 != t: wr(f, t2)
sub("licensing.html", "url=download.html", "url=download.html#licence")
t = rd("download.html"); wr("download.html", t.replace("</main>", '<section class="section" id="licence"><div class="sectionhead"><div class="kicker">Licence</div><h2>GPL version 2, or a commercial licence.</h2></div><p>The software is free under the GNU General Public License, version 2 only. The text is in <a href="' + NEW + 'LICENSE">LICENSE</a>. A company whose policy rules out the GPL can have a commercial licence: <a href="mailto:john@fawcettinnovations.com">john@fawcettinnovations.com</a>.</p></section></main>', 1))
assert os.path.exists(os.path.join(REPO, "LICENSE"))
# Claims, one click from the front page, the engineers' page and the results
CL = NEW + "CLAIMS.md"
sub("technicalhome.html", "Fourteen systems converted</a></p>", "Fourteen systems</a> &middot; <a href=\"" + CL + "\">Every claim, and what stands behind it</a></p>")
for f in ("index.html", "evidence.html"):
    t = rd(f); wr(f, t.replace("</main>", '<p class="claimsline"><a href="' + CL + '">Every claim, and what stands behind it</a>: shown by a test, recorded on hardware, or argued.</p></main>', 1))
t = rd("documents.html"); wr("documents.html", t.replace("</main>", sec("Pages", "Also on this site.", '<p><a href="learn.html">Learn</a> &middot; <a href="pond_admin.html">Administering a pond</a> &middot; <a href="pytorch-frognet-ddp-analysis.html">PyTorch DDP on FrogNet, analyzed</a> &middot; <a href="faq.html">Questions, answered</a> &middot; <a href="track-record.html">John&rsquo;s record</a></p>') + "</main>", 1))
t = rd("about.html"); wr("about.html", t.replace("</main>", '<section class="section"><p>Boeing flight simulation, Sierra On-Line, Electronic Arts, Wizards of the Coast, Microsoft. <a href="track-record.html">The record</a>.</p></section></main>', 1))
wr("404.html", re.sub(r"<title>.*?</title>", "<title>Not found | CroakOS</title>", re.sub(r"<main.*?</main>", lambda m: '<main><section class="pagehero"><h1>That page is not here.</h1><p class="lede">It may have moved. These are the ways in.</p><div class="cta"><a class="button" href="/index.html">Front page</a><a class="button alt" href="/technicalhome.html">Technical</a><a class="button alt" href="/documents.html">Every document</a></div></section></main>', rd("features.html"), flags=re.S), flags=re.S).replace("<head>", '<head><base href="/"><meta name="robots" content="noindex">', 1).replace('<link href="https://fawcettinnovations.com/features.html" rel="canonical"/>', ""))
wr("assets/site.css", rd("assets/site.css").rstrip() + "\n.offer .kicker{color:#b8e36f}.offer .button.alt{color:#b8e36f;border-color:#b8e36f}main>.heroaside,main section:not(.hero) .heroaside{color:inherit}main section:not(.hero) .heroaside strong{color:inherit}.claimsline{padding:26px 0 0;border-top:1px solid var(--line);font-size:18px}.step__n{color:#fff!important}\n")
s = rd("llms.txt")
for a, b in (("·", "-"), ("—", "-"), ("–", "-"), ("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("§", "section "), ("×", "x"), ("→", "->"), ("…", "..."), ("&", "&")): s = s.replace(a, b)
assert s.isascii(), sorted({c for c in s if ord(c) > 127}); wr("llms.txt", s)
for f in pages():
    t = rd(f)
    if "assets/look.css" in t: wr(f, re.sub(r"rgba\(9, ?20, ?22, ?\.\d+\)", "#fffef9", t).replace("color:#062015", "color:#fff"))
wr("site.css", re.sub(r"rgba\((?:9, ?20, ?22|6, ?16, ?18), ?\.\d+\)", "#fffef9", rd("site.css")))
# FrogTastic-RAM: a work in progress, paused, that could be completed (John, 30 December 2026)
sub("frogtastic-ram.html", '<section class="section"><div class="sectionhead"><div class="kicker">Compatibility</div>', '<section class="section"><div class="sectionhead"><div class="kicker">Work in progress &middot; paused</div><h2>A good one to complete.</h2><p>This is the Meshtastic implementation. It runs, it passes Meshtastic&rsquo;s own command-line tests, and it talks to stock nodes. Work on it paused in November 2026, and this is what is left:</p></div><ul><li><b>A run across machines.</b> The side-by-side test passes with three nodes on one computer. It needs a bundle for each kind of machine, and the nodes apart.</li><li><b>Real radios.</b> Converted and stock nodes have talked over a simulated air and through an MQTT broker, and not yet over LoRa.</li><li><b>The firmware&rsquo;s native tests.</b> 92 of 1,505 fail, nearly all because they test the copies and the relaying that this removes. Each needs its counterpart on the memory.</li><li><b>The app library</b> needs the licence split that the firmware already has.</li><li><b>A Role,</b> so that the system places, moves and seals its memory.</li></ul><p>If you know Meshtastic and want to finish it, <a href="mailto:john@fawcettinnovations.com">write to John</a>. The code and the list are in <a href="' + GH + '/tree/main/opt/frognet_semantic/ribbit/examples/frogtastic-ram">the repository</a>.</p></section><section class="section"><div class="sectionhead"><div class="kicker">Compatibility</div>')
_a = "Meshtastic's modules unchanged</td><td>converted</td>"
for _q in (_a, _a.replace("'", "&rsquo;"), _a.replace("'", "\u2019")):
    if _q in rd("conversions.html"): sub("conversions.html", _q, _q.replace("<td>converted</td>", "<td>in progress, paused</td>")); break
else: raise AssertionError("conversions: FrogTastic row")
sub("index.html", 'own CLI tests. <a href="frogtastic-ram.html">FrogTastic-RAM</a>', 'own CLI tests. A work in progress: <a href="frogtastic-ram.html">FrogTastic-RAM</a>')
for f in ("get-started.html", "croakos-talk.html", "press.html"): sub(f, "Ribbit-LISP, FrogTastic-RAM, Redis and Mosquitto on Ribbit", "Ribbit-LISP, Redis and Mosquitto on Ribbit; FrogTastic-RAM (Meshtastic), in progress")
s = rd("llms.txt"); _q = "[FrogTastic-RAM: Meshtastic on shared memory]"; assert s.count(_q) == 1; wr("llms.txt", s.replace(_q, "[FrogTastic-RAM: Meshtastic on shared memory (work in progress, paused)]"))
sub("frogtastic-ram.html", "Without <code>MESHTASTIC_RIBBIT</code> the node is stock.", "Without <code>MESHTASTIC_RIBBIT</code> the node holds its own memory.")
# The specification was brought to r74 on 30 December, so that is its revision
for f in pages():
    if f != "specification.html" and not f.startswith("spec-"): continue
    t = rd(f); t2 = t.replace("revision 2026-08-29", "revision 2026-12-30").replace("revision 2026-08-31", "revision 2026-12-30").replace("Draft 0.9 (2026-08-31)", "Draft 0.9 (2026-12-30)")
    if f == "specification.html":
        t2, c = re.subn(r"It is the normative text for a conformance claim made against that revision, and each section(?:\u2019|&rsquo;|')s dated implementation clauses say what has changed since\.", "Each section opens with what is in force now, and the clauses after it are the detail. A conformance claim is made against a revision.", t2); assert c == 1, c
    if t2 != t: wr(f, t2)
# The CAGE code is for a federal buyer: it stays on Contact and beside the SAM registration, and leaves everything else (John, 30 December 2026)
_g = 0
for f in pages():
    if f == "contact.html": body = rd(f); i = body.rindex("<footer"); head, t = body[:i], body[i:]
    else: head, t = "", rd(f)
    t2 = t.replace(" &middot; CAGE 1A5Y5", "").replace("CAGE 1A5Y5 · ", "").replace(" · CAGE 1A5Y5", "").replace(" (CAGE 1A5Y5)", "")
    if not head: t2 = re.sub(r"<div><span>CAGE code</span>1A5Y5</div>\s*", "", t2)
    if t2 != t: wr(f, head + t2); _g += 1
assert sorted(f for f in pages() if "1A5Y5" in rd(f)) == ["contact.html", "how-to-think-like-a-frog.html"], [f for f in pages() if "1A5Y5" in rd(f)]
print("the CAGE code: gone from %d pages" % _g)
sub("how-to-think-like-a-frog.html", "unixpro@ufie.org", "john@fawcettinnovations.com")
# The full-width bands are 100vw, which counts the scrollbar too: a desktop page with a scrollbar went 8px sideways.
wr("assets/site.css", rd("assets/site.css").rstrip() + "\nhtml,body{overflow-x:clip}\n")
# [A_KEY_IS_ONE_CONNECTIONS_V1] (30 Dec 2026) the key is one connection's, in one direction; the whole schedule is one document
_ks = '<a href="' + NEW + 'docs/KEY-SCHEDULE.md">'
sub("security.html", "<p>Each end computes a Role&rsquo;s working key from the Role&rsquo;s secret, which it already holds. No key is stored and no key crosses a link.",
    "<p>When a connection opens, each end sends 32 random bytes of its own, once. Each end then computes a Role&rsquo;s key from the Role&rsquo;s secret, which it already holds, the Role&rsquo;s name, those two values, and which end is sending. The values are no use to anyone without the secret. So every connection has keys of its own, one for each direction, and recorded traffic opens nothing anywhere else. No key is stored and no key crosses a link. " + _ks + "The key schedule, in one place</a>.</p><p>")
sub("spec-12-security.html", "The key is computed at each end from the Role\u2019s secret and never crosses a link;", "Each end begins a connection with 32 random bytes, once. The key is computed at each end from the Role\u2019s secret, the Role\u2019s name, the two values and which end is sending, so it is one connection\u2019s in one direction, and it never crosses a link (<code>docs/KEY-SCHEDULE.md</code>);")
sub("internals.html", "under a key computed from the Role&rsquo;s secret.", "under a key each connection makes for itself, in each direction, from the Role&rsquo;s secret.")

