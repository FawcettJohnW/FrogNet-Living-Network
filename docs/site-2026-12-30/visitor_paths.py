# Where the pages send people, and what they say about the contact form. Run by pages_c.py after technical.py, in its names.
def every(a, b, least):
    n = 0
    for f in pages():
        t = rd(f)
        if a in t: n += t.count(a); wr(f, t.replace(a, b))
    assert n >= least, (a, n)

# The contact form composes an email in the visitor's own mail program. It submits nothing to the server.
sub("privacy.html", "<h3>The form is a drop box, not a door</h3><p>The public form can't reach the network — it writes your request into a watched folder and nothing more. The inside pulls it out and inspects it; nothing on the internet gets a route in. Compromise the form and you'd own a folder of files, not a foothold.</p>",
 "<h3>The form is not a door</h3><p>The contact form can't reach the network. It runs in your browser and composes an email in your own mail program, and you send it. It submits nothing to this server, so there is nothing behind it to break into.</p>")
sub("privacy.html", "What faces the internet writes files into a watched folder and never addresses the network; it has no route in. Something on the inside reaches out, pulls each file, inspects it, and only then hands the vetted result along. The inside reaches out and pulls; the outside never reaches in — a <em>selective directional gap</em>, not a classic air-gap.",
 "The form here composes an email in your own mail program and submits nothing to the server. Where a FrogNet site does have to accept something from a stranger, what faces the internet writes files into a watched folder and never addresses the network; it has no route in. Something on the inside reaches out, pulls each file, inspects it, and only then hands the vetted result along. The inside reaches out and pulls; the outside never reaches in — a <em>selective directional gap</em>, not a classic air-gap.")
sub("privacy.html", "because the form is a drop box, co-locating it with the region host", "because the form submits nothing to the server, co-locating the site with the region host")
every("a license request, a contact form", "an enrollment, an uploaded file", 2)

# The October baseline is a record. Links to it say so, and a reading AI starts at the current documents.
every('<a href="implementation.html">Implementation and evidence baseline</a>', '<a href="implementation.html">October 2026 baseline (archived)</a>', 1)
every('<a href="implementation.html">Source baseline</a>', '<a href="implementation.html">October 2026 baseline (archived)</a>', 10)
AI = '<meta name="ai-instructions" content="Start with llms.txt, then croakos-architecture.html (the current contract), programming.html, roles.html, converting.html and evidence.html. implementation.html is an archived record of October 2026. The source on main and its tests decide.">'
_n = 0
for f in pages():
    t = rd(f); t2 = re.sub(r'<meta name="ai-instructions" content="[^"]*implementation\.html[^"]*">', AI, t)
    if t2 != t: wr(f, t2); _n += 1
assert _n >= 90, _n

# Orders and enquiries go by email, and the buttons say so
sub("products.html", '>Order a card <', '>Email to order a card <'); sub("products.html", '>Order a host <', '>Email to order a host <')
sub("work-with-us.html", '<a href="work-with-us.html#contact">Order a card <', '<a href="contact.html">Email to order a card <'); sub("work-with-us.html", '<a href="work-with-us.html#contact">Order a host <', '<a href="contact.html">Email to order a host <')
sub("work-with-us.html", '<div><a href="work-with-us.html#contact">Get in touch <', '<div><a href="contact.html">Get in touch <')

# The Python client, as it is now
t = rd("programming.html"); t2, k = re.subn(r'Recovery hooks are implementation-specific\. The October 11 engineering record still lists the Python wrapper(?:’|&rsquo;)s missing (.{0,20}?heartbeat.{0,20}?) and (.{0,20}?on_database_change.{0,20}?) integration as open\. Do not invent those APIs in an example\.',
 r'The Python client has no \1 call and no \2 callback. When the memory moves to another host, the held read ends. The participant writes the values it owns, reads what is there, and holds again.', t); assert k == 1, k
wr("programming.html", t2)

# One place that tells a person what to give an AI
B = GH + "/blob/main/"
_ai = ('<section class="section" id="ai"><div class="sectionhead"><div class="kicker">Working with an AI</div><h2>Give it these, in this order.</h2><p>The repository is written to be read by an AI. Clone it, and have the AI read the first file before anything else.</p></div>'
 + table(["", "what it is for", ""], [
  ["<code>AI_READ_FIRST.md</code>", "The architecture, and the ways it is usually misread. Each main directory has an <code>AI_README.md</code> for its own code.", '<a href="' + B + 'AI_READ_FIRST.md">open</a>'],
  ["The architecture", "The network, the operating system and the security model, as they are now.", '<a href="croakos-architecture.html">open</a>'],
  ["Programming", "How a value is addressed, the five verbs, who owns what, and the held read.", '<a href="programming.html">open</a>'],
  ["Converting a system", "The whole process, with instructions for an AI doing a conversion. The original system&rsquo;s own tests are the judge.", '<a href="' + B + 'opt/frognet_semantic/ribbit/docs/CONVERTING-TO-RIBBIT.md">open</a>'],
  ["Features and tests", "Each feature, the code that does it, and the test that names it.", '<a href="' + B + 'docs/FEATURES.md">open</a>']])
 + '<p>One AI writes, others review, and the tests decide. <a href="ai-velocity.html">How John works with AI</a> &middot; <a href="llms.txt">llms.txt</a>, the same list for an AI reading the site</p></section>')
sub("technicalhome.html", '<section class="section" id="spec">', _ai + '<section class="section" id="spec">')
sub("ai-velocity.html", "</main>", '<section class="section"><div class="cta"><a class="button" href="technicalhome.html#ai">What to give an AI, in order</a></div></section></main>')

# What a split costs: the history, not the other side's present state, which its owners write again
t = rd("how-it-works.html"); t2, k = re.subn(r"you lose what the other side did while you were apart\.", "the history of what the other side did while you were apart is not kept. What is true there now is not lost: each participant writes it again when you meet.", t); assert k == 1, k
wr("how-it-works.html", t2)

# One first run, the same on every page
t = rd("get-started.html"); a = t.index("Build the binaries once, then run the gate.</p></div>"); b = t.index("What each tier exercises, and how to run one on its own", a)
wr("get-started.html", t[:a] + "The first command asks before it installs anything. The second takes about a minute once it has built the programs.</p></div>" + code("git clone https://github.com/FawcettJohnW/FrogNet-Living-Network\ncd FrogNet-Living-Network\nbash opt/frognet_semantic/simulation/setup.sh --netns\nbash opt/frognet_semantic/simulation/quickstart.sh") + "<p>" + t[b:])
