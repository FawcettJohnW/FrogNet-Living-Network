# 20261230u -- the programming model itself: objects that own their state and behavior, the factory, the kinds, and one ticket
# and one operation followed from start to finish. From worldshepherd_ram.cpp and harness/one_ticket.py, which was run.
WS_ = "opt/frognet_semantic/ribbit/examples/worldshepherd/"
_o = open(os.path.join(REPO, "docs/site-2026-12-30/one_ticket.txt"), encoding="utf-8").read().rstrip("\n").split("\n")
_h = [i for i, x in enumerate(_o) if not x.startswith(" ")]; assert len(_h) == 4 and _o[_h[3]] == "every answer as it should be", _h
_ln = lambda x: [html.escape(y) for y in re.split(r" {2,}(?=\S+(?: \S+)*$)|(?<=[a-z)]) (?=\[\[?\"|\[\]$|\"[a-z0-9-]+\"$|\d$|null$)", x.strip(), maxsplit=1)]
_pt = [table(["what is done or read", "the memory answers"], [[a, "<code>" + b + "</code>"] for a, b in map(_ln, _o[_h[k] + 1:_h[k + 1]])]) for k in range(3)]
page("objects.html", "One object, start to finish: how a program is built on CroakOS | CroakOS",
 "A Role is a set of objects that own their state and their behavior. A factory makes them, one participant owns each, and a new case is a new kind. One real ticket is followed through assignment, a split and a reunion, and one operation across the wire.",
 '<a href="programming.html">Programming</a> / One object, start to finish', "The programming model", "One object, start to finish.",
 "Write it as one program with many threads and one memory, in which every object looks after itself. The machines are where the threads happen to run. This page follows one real object through its whole life, including the day the network breaks in half.",
 '<section class="section"><div class="cta"><a class="button" href="#ticket">Follow the ticket</a><a class="button alt" href="#wire">Follow one operation across the wire</a><a class="button alt" href="programming.html">Programming</a></div></section>'
 + sec("The test", "Would you do this inside one program?", "<p>Ask that of every mechanism. Threads that share a memory do not send each other requests, wait for acknowledgements, keep copies of each other&rsquo;s variables or vote. Neither do the participants here. Where a design seems to need one of those, something has the wrong owner.</p>")
 + sec("The object", "It keeps its own state, and settles its own outcome.", "<p>The example is a ticket in the WorldShepherd Role. A ticket is permission to do one thing once, such as opening a valve. The question that matters is who has it.</p>"
  + table(["", "how the ticket does it"], [
   ["Its state is its own", "Who made it, when it expires, and who won it. It is in the ticket and nowhere else in the memory."],
   ["It decides who wins", "The first claim takes it, in one step that can only succeed once. There is no lock, and no manager choosing between contenders."],
   ["It writes itself", "When it is won, the ticket puts its own tuple in its owner&rsquo;s family. The memory refuses anybody else who tries to write there."],
   ["It answers for itself", "Asked how it stands, it says. Asked for again after it is taken, it refuses."]])
  + "<p>Nothing stands in front of a ticket checking whether a claim is allowed. The ticket knows.</p>")
 + sec("The factory", "Something makes them. Then it lets go.", "<p>The ticket manager is a factory. It makes a ticket when one is asked for, says in one tuple that there are tickets to be had, and gives the next one to whoever asks. After that the ticket belongs to the participant that has it. The factory has no further part in it, and whoever asked for it to be made needs nothing more about it.</p><p>A participant with nothing to do holds a read on that one tuple. It is never sent a ticket. It learns that there are some, and asks for the next.</p>")
 + sec("Kinds, not conditions", "Something that behaves differently is a different kind of object.", "<p>After a split, a ticket whose outcome nobody knows must not be given to anyone. That could have been a check in front of every claim. It is a kind of ticket instead, and it answers for itself:</p>"
  + pre("""class IssuedHere : public Issue {                  // made in this memory: the first claim wins it
    const char* a_new_claim(Ticket& t, const Claim* mine, const Claim*& winner) const override {
        if (!t.won_by(*this, mine, winner)) return "consumed";
        return "claimed";
    }
};
class BroughtFromAnEarlierMemory : public Issue {  // its outcome there is not known: nobody new is given it
    const char* a_new_claim(Ticket&, const Claim*, const Claim*& winner) const override {
        winner = nullptr;
        return "unknown";
    }
};""")
  + table(["the kind", "what it does with a new claim"], [
   ["made here", "the first one wins it"],
   ["never assigned, and brought here by the factory that had it", "the same: it is still to be had"],
   ["brought from an earlier memory, outcome not known", "refuses it, and says why"],
   ["made for one job", "the first one by name wins it, and it is not handed out to whoever asks for the next"]])
  + "<p>Another case is another class. Nothing that was already there is touched. (Shortened; the whole of it is " + lk(WS_ + "worldshepherd_ram.cpp", "worldshepherd_ram.cpp") + ".)</p>")
 + sec("Where you derive", "The platform has the mechanism. Your Role has the policy.", table(["you derive from", "and decide", "what you do not write"], [
   ["<b>the memory host</b> (<code>RamHost</code>)", "what operations your memory has, who may write what, and what your objects do", "sessions, held reads, ordering, being placed and moved"],
   ["<b>the handler</b> (<code>UnRESTHandler</code>)", "where your Role&rsquo;s connections go and what is called at the far end", "the wire, the frame, the cipher, the keys"],
   ["<b>a held read</b> (<code>HeldRead</code>)", "what happens when something appears in a family", "threads, waking, delivery"],
   ["<b>your protocol and cipher</b>", 'how your messages look on the wire. <a href="own-protocol.html">Your own protocol and cipher</a>', "key changes, order"]])
  + "<p>Some policy is not code at all. The Role&rsquo;s file says what happens to a value that nobody is reading (keep it, hold it for the first reader back, drop it, or refuse it), and whether the Role stops or goes on when its memory is on the other side of a break. The administrator can change those. <a href=\"roles.html\">Roles</a>.</p>")
 + '<section class="section" id="ticket"><div class="sectionhead"><div class="kicker">One ticket</div><h2>Made, assigned, split, brought together, done with.</h2><p>Alice makes tickets. Bob and Carol do the work. Each line below is what WorldShepherd&rsquo;s own memory answered when this was run.</p></div><h3>Everybody on one memory</h3>'
  + _pt[0] + "<p>The ticket was the factory&rsquo;s until Bob asked. From then on it is Bob&rsquo;s. Bob keeps his own copy, outside the memory, for as long as he owns it.</p><h3>The network breaks. Each side has a new, empty memory</h3>"
  + _pt[1] + "<p>Nothing was copied to either side. <b>Bob</b> kept the truth about his ticket, so Bob is the one who says it again. <b>Alice</b> made the ticket and has nothing to say about it. On the other side the ticket is <b>absent</b>. It is not stale or in doubt: its owner is not there, so it is not there, and Carol cannot be given it. Work goes on with new tickets on both sides.</p><p>This is the harder case, in which both sides had to start again. A side that can still reach the old memory simply goes on using it.</p><h3>Together again</h3>"
  + _pt[2] + "<p>Nobody compared the two sides and nothing was merged. Bob said what is Bob&rsquo;s, Carol said what is Carol&rsquo;s, and that is the whole picture. When Bob is done, he removes it.</p>"
  + table(["when the memory moves or the network splits", "who says it again"], [
   ["a ticket somebody owns", "its owner"],
   ["a ticket nobody was assigned", "the factory, as it hands over to the new memory"],
   ["a ticket whose owner is on the other side", "nobody here: it is absent on this side"],
   ["a ticket whose owner has gone for good", "nobody: it is gone"]])
  + '<p>Run it: <code>make</code>, then <code>python3 harness/one_ticket.py</code> in ' + lk(WS_ + "harness/one_ticket.py", "examples/worldshepherd") + '. The same thing with a million tickets and the memory moved five times is on <a href="worldshepherd.html">WorldShepherd&rsquo;s page</a>.</p></section>'
 + '<section class="section" id="wire"><div class="sectionhead"><div class="kicker">One operation</div><h2>From Bob&rsquo;s program to the memory in another city, and to whoever was waiting.</h2></div>' + table(["", "what happens", "where"], [
   ["1", "Bob&rsquo;s program asks for the next ticket. It is an ordinary call, to the Role&rsquo;s memory by name.", "Bob&rsquo;s machine"],
   ["2", "The Role&rsquo;s port is known on that machine, so the node takes the connection. The program is not aware of it.", "Bob&rsquo;s node"],
   ["3", "The Role&rsquo;s handler says where it goes: the machine that holds the Role&rsquo;s memory now.", "the handler"],
   ["4", "What both ends already know is left out. The rest is packed by the Role&rsquo;s protocol and sealed by its cipher, under its key.", "Bob&rsquo;s node"],
   ["5", "It crosses on the one permanent connection between the two machines, beside every other Role&rsquo;s.", "the wire"],
   ["6", "It is opened, unpacked and handed to the Role&rsquo;s memory on that machine.", "the far node"],
   ["7", "The ticket is taken. It writes itself into Bob&rsquo;s family. The answer goes back the way it came.", "the memory"],
   ["8", "Anyone holding a read on that family wakes with what was written. Bob does not know who they are, or whether there is anyone.", "wherever they are"]])
  + '<p>Machines in between carry it and cannot open it. If the connection between the two machines ends, the program&rsquo;s connection ends too. That is how it knows to find the memory again and say what it owns. ' + lk("opt/frognet_semantic/core/role_stream.py", "role_stream.py") + ' is the node&rsquo;s part, and <a href="security.html">Security</a> has the seal.</p></section>'
 + sec("In your own", "Start with the facts, not the components.", "<ol><li>List the facts. For each one: who owns it, what is its name, who reads it, and how long it lives.</li><li>If a fact can be worked out from the others, do not keep it.</li><li>Find the objects. Give each its state, its behavior and its lifetime. Where two behave differently, they are two kinds with one base.</li><li>Write each participant as a plain thread: write what I own, hold reads on what I need, act when they fire.</li><li>Walk one object through a split, a move and its owner leaving. If a case needs a special mechanism, an owner is wrong. Go back to the first step.</li></ol>"))
t = rd("objects.html").replace('<a href="technicalhome.html">Specification</a>', '<a href="technicalhome.html">Technical</a>'); a = '<a href="technicalhome.html">Technical</a><a href="magnum-croakus.html">Magnum Croakus</a>'; assert t.count(a) == 1
wr("objects.html", t.replace(a, '<a href="technicalhome.html">For engineers</a><a href="specification.html">Specification</a><a href="magnum-croakus.html">Magnum Croakus</a>'))

# ---- Programming: who settles a contested thing, and the way in
P_ = "programming.html"
sub(P_, 'Updated October 12, 2026 · <a href="implementation.html">October 2026 baseline (archived)</a>', "30 December 2026")
sub(P_, "If independent participants write the same truth cell, fix the ownership or the address. Claims from competing participants belong in different cells, so every participant can derive the winner from the same published claims.", "If two participants write the same cell, the ownership or the address is wrong. A thing that several participants want is an object of its own, and it settles who has it.")
sub(P_, "<p>For a scarce item, every contender publishes its own claim. Every contender reads the claims and performs the same write-order arithmetic. For work whose result does not yet exist, a participant publishes a Want and holds the result address. A participant able to supply it holds the Wants. A failure can be a published result.</p>",
 '<p>A scarce item is an object in the memory. The first to claim it has it, the object settles that in one step, and then it writes itself into its owner&rsquo;s family. For work that is still to be done, the work itself is in the memory, and those who can do it hold a read on that family. A failure can be a published result.</p><p><a href="objects.html">One object, start to finish</a> follows one through assignment, a split and a reunion.</p>')
sub(P_, '<section class="section" id="address-first">', '<section class="section"><div class="cta"><a class="button" href="objects.html">One object, start to finish</a><a class="button alt" href="roles.html">Roles</a></div></section><section class="section" id="address-first">')
sub("roles.html", '<a class="button alt" href="own-protocol.html">Its own protocol and cipher</a>', '<a class="button alt" href="objects.html">What is inside one: its objects</a><a class="button alt" href="own-protocol.html">Its own protocol and cipher</a>')
t = rd("worldshepherd.html"); i = t.index('<section class="section">', t.index("</div>", t.index('class="pagehero"') if 'class="pagehero"' in t else 0)); wr("worldshepherd.html", t[:i] + sec("How it works", "A factory makes tickets. Each ticket settles who has it.", '<p>A ticket is an object in the Role&rsquo;s memory. The first participant to ask for it has it, and from then on it is that participant&rsquo;s. If the memory moves or the network splits, each participant says again what it owns, and nobody else can. <a href="objects.html">One ticket, from start to finish</a>. What follows is what happened when millions of them were run.</p>') + t[i:])
