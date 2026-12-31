# 20261230m -- the specification says what is in force now in the present tense, and what was replaced in the past tense.
# Each section opened with "current" clauses dated October or November, some of them overtaken by the code since. They are
# rewritten here against r74. Every replacement must be found exactly once.
def _sec(h): return '<section class="section"><div class="sectionhead"><h2>%s</h2></div>' % h
NOW = {
"01-scope": [
 ("Do not use UnREST as a synonym for every current protocol or infer semantic compression in the Kotlin RAW member.", "UnREST is the programming model, not a name for the protocols under it. The Kotlin member sends its requests uncompressed."),
 ("r19-a15 (October 12, 2026; now CroakOS fdf-2026-12-30-r75) includes region-driven nodes and device bridges, one forward pond and reach into other permitted ponds. Arbitrary recursive-depth qualification is not established by those tests.", "CroakOS fdf-2026-12-30-r75 runs nodes and device bridges from a region, with one forward pond and reach into the other permitted ponds. It carries Roles, each with its own protocol, cipher and secret (§12), and can stand at the edge of a site whose machines have none of it (<a href=\"brownfield.html\">existing sites</a>). The recorded tests cover several overlapping ponds; they do not cover every depth of nesting."),
],
"02-invariants": [
 ("The implementation does not invent an equivalent world from a fallback source. The cleanup of 12 October 2026 removed the legacy fallbacks it listed; its static gate passes with 0 violations", "The implementation does not invent an equivalent world from a fallback source. The fallbacks it once had were removed on 12 October 2026, and a static gate fails if one returns"),
 (", FINAL-GATES.md row 3b)", ")"),
],
"03-node": [
 ("This assignment and alias ledger are real mechanisms; do not describe every address as an allocator-free GUID calculation.", "Those two kinds of address are assigned and recorded. They are not computed from the GUID."),
 ("The broker was removed on 12 October 2026. A node", "A node"),
],
"04-discovery": [
 ("Register event watches before the first world read. The world operation supplies participants and mappings in one response. This removes the startup gap that earlier builds missed.", "Event watches are registered before the first world read, so nothing that happens between the two is missed. The world operation supplies participants and mappings in one response."),
 ("r19 uses the session as member aliveness.", "A member is alive while its session is."),
 ("LAN-only discovery uses the existing local discovery/merge machinery. Its recursive crawl and negative-cache behavior should not be described as the region membership algorithm.", "LAN-only discovery is separate from region membership. It crawls from neighbor to neighbor and remembers which addresses are not FrogNet (§4)."),
],
"04a-triggering": [
 ("r19-a15 makes runMerge and the daemon name alive leaves from the same published facts. The red-first regression prevents an interface merge from erasing a still-live device’s name.", "runMerge and the daemon name live leaves from the same published facts, so a merge started by an interface does not erase the name of a device that is still there."),
],
"05-routing": [
 ("Read the current fdf_graph implementation for the exact ranking and forest rules.", "The exact ranking and forest rules are in <code>fdf_graph</code>."),
 ("A planned hub route is not usable merely because a row exists; it is gated on the handshake.", "A planned route through the hub is used only when the tunnel’s handshake is live."),
 ("Addresses embedded in payloads remain a limitation.", "An address written inside a payload is not translated."),
],
"06-pond": [
 ("Switching forward roles reannounces on existing sessions and changes the path. Notices are tuples that can request attention and offer Bring forward on Android.", "Bringing another pond forward announces it on the sessions that are already open and changes the path. A notice is a tuple, and on Android it offers Bring forward."),
 ("Applications treat it as a changed world, reassert owned truth and discover current dependencies. No general application-history merge is supplied.", "An application treats it as a changed world: it writes again what it owns and reads what it depends on. Histories are not merged."),
 ("Multiple overlapping scopes and repeated switches have namespace evidence. Arbitrary hierarchy depth, every physical bearer and policy composition require their own tests.", "Overlapping scopes and repeated switches are tested in network namespaces. Every depth of nesting, every physical bearer and every combination of policies is not."),
],
"08-election": [
 ("Do not report the local election timing as the complete failover delay.", "The local election time is therefore one part of the failover time, not all of it."),
 ("The mediahost role and the old Python Communicator and game remnants were retired on October 12, 2026; the game role went with them.", "The mediahost and game roles, and the Python Communicator that used them, were retired on 12 October 2026. The Communicator is now a Role of its own (§15)."),
 (">Legacy role remnants<", ">Retired roles<"),
 (">A machine that is up (December 2026)<", ">A machine that is up<"),
],
"09-memory": [
 ("Read, held read after an id, read-fresh, write and remove are the conceptual verbs. Exact binding support and names come from its implementation. The modern C++/Python surface and supplied JavaScript guide must not be confused with every legacy wrapper.", "The verbs are read, held read after an id, read-fresh, write and remove. Each language’s binding gives them its own names (<a href=\"programming.html\">programming</a>). A removal wakes the reads held on that tuple, as a write does."),
 ("This convention is not a claim of arbitrary cross-cell transactional isolation.", "This is a convention of the owner’s. It is not a transaction across cells."),
 (">A write nobody reads (December 2026)<", ">A write nobody reads<"),
],
"10-unrest": [
 ("Give long participants clearer boundaries rather than recreating a private messaging framework.", "A participant that has grown long is divided at a boundary in the state, not by adding messages between its parts."),
 ("Its consistency, permissions and recovery remain explicit contracts.", "Its consistency, its permissions and its recovery are stated as part of the contract."),
],
"11-wire": [
 ("The historical 21-byte SAME figure names the protocol frame. TCP/IP headers, framing, acknowledgments and the concrete exchange add wire cost.", "An unchanged answer is a SAME frame of 21 bytes. That is the frame alone: TCP/IP headers, the channel frame around it and acknowledgments add to it."),
 ("and three protocols run under it: <code>tcp</code>, <code>chorus</code> and <code>openqasm</code>.", "and a Role’s messages are packed by its own protocol. Three ship: <code>tcp</code>, <code>chorus</code> and <code>openqasm</code>. A protocol and a cipher can be added (<a href=\"own-protocol.html\">your own protocol and cipher</a>)."),
 ("The TCP driver has request, return and data sockets, with markers and segmented responses. Do not mix the older FNWP-1 HTTP intercept description with FNW1 session framing as if they were one byte layout.", "A program’s session with a memory (FNW1) has request, return and data sockets, with markers and segmented responses. The messages between two nodes’ semantic engines (FNWP-1) have a different byte layout. The clauses below say which one they describe."),
 ("Its interoperability is evidence of the raw wire contract, not evidence that Kotlin runs the semantic compression engine.", "It was written from the wire contract alone and does not run the semantic engine."),
],
"11a-proxy-daemon": [
 (">Legacy intercept<", ">HTTP programs<"),
 ("The FrogNet proxy/daemon path captures HTTP, learns semantic structure and reconstructs requests for the local application server. It remains part of the node tree.", "The proxy captures a program’s HTTP requests, learns their structure and sends what changed. The daemon at the far end rebuilds each request for the application server there."),
 ("r19 prevents the proxy’s negative host cache from marking an alive region member as not-FrogNet.", "A live region member is never marked as not-FrogNet by the proxy’s record of hosts that did not answer."),
 (_sec("Implementation gaps") + "<p>The October 11 optimization record lists semantic template re-learn and Python wrapper heartbeat/reset integration as open. Existing code must be examined before examples rely on those features.</p></section>", ""),
 (">A program&rsquo;s connection on the wire (December 2026)<", ">A program&rsquo;s connection on the wire<"),
],
"12-security": [
 (">The administrator&rsquo;s signature, and a machine that comes back (December 2026)<", ">The administrator&rsquo;s signature, and a machine that comes back<"),
 (" This clause describes the code on <code>main</code>.", ""),
],
"13-failure": [
 ("Clean close and silent death have different costs; the five-second setting has a documented false-death tradeoff on lossy paths.", "A clean close is seen at once. A machine that dies without closing is found by its connection’s keepalive, set to five seconds; on a very lossy path that setting can end a session that was only slow to answer."),
 ("Do not turn that into a universal application expiration policy.", "That figure belongs to the graph. An application’s values do not expire by it."),
 ("Alias releases enter quarantine.", "A released alias is held back before it is used again."),
 (">Slow is not gone (December 2026)<", ">Slow is not gone<"),
],
"14-performance": [
 ("The r15 namespace address-change experiment measured about 80 ms end to end on a LAN. Region publication and world reads add WAN RTT. Different steady-event medians in r18/r19 were recorded as environment variance, not a new speed regression.", "A change of address took about 80 ms end to end on a LAN, measured in network namespaces in October 2026. In a region, publishing the change and reading the world add the round trip to the region host."),
 ("Silent death measured around four seconds with the newer C++/Kotlin settings in the namespace comparison. Higher random loss produced more false deaths. Hardware timing and battery cost remain distinct questions.", "A machine that died without closing was found in about four seconds, measured in network namespaces. More random loss produced more false deaths."),
 ("The current call reports 1280×720 at 20 fps. The earlier roughly 121 Kbps result is 160×120 at 24 fps. Video adapts and audio gets priority; no universal resolution-at-bandwidth promise follows.", "The recorded call ran at 1280×720 and 20 fps. A call at 160×120 and 24 fps took about 121 Kbps. Video adapts to what the path carries, and audio goes first."),
],
"15-applications": [
 ("The desktop app is at r14 and the Android app at r16.", "The desktop app is <code>comms-app r14</code>, the memory <code>comms-ram r9</code>, and the Android app <code>a19</code>."),
 (">Historical experiments<", ">Earlier applications<"),
 ("Earlier household apps, game integrations and Python mediahost work remain part of the project’s history. They are not represented as a supported current product suite merely because files remain.", "The household apps, the first game integrations and the Python media host came before Roles. They are part of the project’s history and are not in the product."),
],
"16-conformance": [
 ("The r19-a15 hosts regression failed against a14 before it passed against the corrected code. The check makes the failure mechanism concrete.", "A test for a fault is run first on the code that has the fault, where it must fail, and then on the corrected code, where it must pass."),
 ("fdf-tun 20/20 and reach 68/68 are separate r19-a14 suites. Their counts are not a single synthetic acceptance total, and they do not establish all physical-device behavior.", "Each suite tests its own part and reports its own count. The counts are not added together. The suites, and what each one has to refuse, are in the <a href=\"tests.html\">test catalog</a>."),
 ("The October 12 video adds observed Windows/Android use. Tests and measurements reproduced in this site are checkpoint records; the website edit has not rerun those network or compute campaigns.", "Every program and every machine records what it does, and a recorded run is played back in the simulator, which must reproduce it (<a href=\"logging.html\">logging and playback</a>). The recordings of the system in use, on Windows and Android among others, are in the <a href=\"documents.html\">catalog</a>. A measurement on this site is given with its date and conditions."),
],
"17-limits": [
 ("The roughly 58-node arithmetic belonged to the broker-era tunnel allocator, removed 12 October 2026. The region allocates one edge address per member, 64,008 per region (<code>fdf-invite</code>); that is an allocator figure, not a measured region-size ceiling. The reviewed FD&amp;F records do not establish a maximum region population.", "A region has 64,008 edge addresses, one for each member (<code>fdf-invite</code>). That is the number of addresses, not the largest region that has been run. The limit of 58 nodes belonged to the broker, which was replaced on 12 October 2026."),
 ("Aliases translate IPv4 packet addresses and checksums, including quoted ICMP packets. Application payload addresses need their own handling. IPv6 is not established by these IPv4 tests.", "Aliases translate IPv4 packet addresses and checksums, including quoted ICMP packets. An address written inside a payload is not translated. The tests are IPv4."),
 ("Several overlapping ponds are qualified in namespaces. Arbitrary recursive depth and automatic transitive authorization are not established. Resolution refuses when several ponds answer.", "Several overlapping ponds are tested in network namespaces. Permission to reach one pond does not give permission to reach another through it. When several ponds answer to one name, resolution refuses."),
 (", with no broker dependency. Python reset integration, some monitor presentation and hardware failover timing remain open.", "."),
],
"18-implementation": [
 ("Android’s one current Communicator is inside the membership app. The old standalone tree is superseded.", "On Android the Communicator is inside the membership app. It replaced a separate app."),
 ("Network namespaces supply packet-path qualification. This is not evidence of a shipped Kubernetes CNI, orchestration control plane or every container deployment.", "Its packet path is tested in network namespaces. There is no Kubernetes network plug-in in the tree."),
 (">Transition<", ">What was removed<"),
 ("The October 11 tree retained broker runtime and installer coupling. The October 2026 cleanup removed them; its final gates ran on 13 October", "The broker, its installer steps and its enrolment were in the tree until October 2026. They were removed on 12 October, and the final gates ran on the 13th"),
],
}
_H = "In force now: CroakOS r75, 30 December 2026"
_T = "<p>The clauses below are the detail: the mechanism, the reasons for it, the source it was read from and the author&rsquo;s commentary. They are in the present tense where the mechanism is in use and in the past tense where it was replaced.</p></article>"
n = m = 0
for f in sorted(x for x in pages() if x.startswith("spec-")):
    t = rd(f)
    if '<article class="fn-current"' not in t: continue
    k = f[5:-5]; i = t.index('<article class="fn-current"'); j = t.index("</article>", i) + 10; b = t[i:j]
    b, c = re.subn(r"<h2>Current implementation clauses: [^<]*</h2>", "<h2>" + _H + "</h2>", b); assert c == 1, f
    b, c = re.subn(r"<p>The detailed clauses, rationale, source citations.*?</article>", lambda _: _T, b, flags=re.S); assert c == 1, f
    b = b.replace("<h2>Related current material.</h2>", "<h2>Related</h2>")
    for old, new in NOW.pop(k, []):
        assert b.count(old) == 1, (f, b.count(old), old[:90]); b = b.replace(old, new); m += 1
    for w in ("r19", "October 11", "Do not ", "remain open", "historical", "(December 2026)"): assert w not in b, (f, w)
    wr(f, t[:i] + b + t[j:]); n += 1
assert not NOW, sorted(NOW)
for f, old, new in (
 ("spec-06-pond.html", r"PENDING SOURCE — the walk interval, probe timeout, and the number of consecutive failures.*?</div>", "There is no walk interval and no count of failures. A discovery pass is started by an event (§4a), and each pass decides from what answers it.</div>"),
 ("spec-11-wire.html", r"PENDING SOURCE — the disuse interval before a template is discarded.*?</div>", "There is no disuse interval. Nothing in the code discards a template because it has not been used.</div>"),
 ("spec-13-failure.html", r"PENDING SOURCE — the association retry policy and the tuple reaper interval\. The tunnel keepalive and handshake window are no longer pending and are stated in §7\.6: ", "The tunnel’s intervals are in §7.6: ")):
    t, c = re.subn(old, lambda _: new, rd(f), flags=re.S); assert c == 1, (f, c); wr(f, t)
print("specification: %d sections restated, %d clauses rewritten" % (n, m))
