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
    if a in t: wr(f, t.replace(a, "The build now is fdf-2026-12-30-r74. Every program says its build in the first lines of its log. The packages are in the repository tree."))
sub("specification.html", "All twenty detailed specification documents, author walkthroughs, clause ids and citations remain available below. Each now includes current implementation clauses for r19-a15 (October 12, 2026; the CroakOS build now is fdf-2026-12-30-r74) and the modern Ribbit surface, while retaining the full existing technical explanation.",
    "Every section, author walkthrough, clause id and citation is below. A section opens with what is in force now, in CroakOS fdf-2026-12-30-r74, and the detail follows it.")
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
