// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package net.frognet.role;

import net.frognet.ram.AdminSignature;
import net.frognet.ram.Follower;
import net.frognet.ram.Json;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * [ROLE_ADMIN_BASE_V1] The core of the Admin app of any Role: the base. John, 30 November 2026: "work out what the
 * generic, base class, role installation and configuration processes are, including an Android and a Windows
 * configuration and control app, that includes whatever stats you got"; "Think of this as the master config for the
 * service"; "The admin should have a 'new key now' and 'change ram host' too."
 * The design is opt/fdf/docs/ROLE-INSTALL-CONFIGURE-AND-CONTROL-DESIGN-20261130.md.
 *
 * It does for a Role what `fdf-app` does on a node's console, through the door of any node (/dc/ram.php), on a desktop
 * or a phone. Its plumbing is the apps': JSON lines in (handle), JSON lines out (Ui.deliver).
 *
 *   The Role's one configuration is read at the door (op=admin) with every machine's answer to it. The admin's
 *   password is checked on this device: PBKDF2-SHA256 over the salt gives the admin key, and HMAC(key,
 *   "fdf-admin-check") must be the check value. The key never leaves this device and is in no line this core says.
 *   A change is the WHOLE configuration as text with what the Admin changed in it, a seq, and HMAC(key, text + "\n" +
 *   seq). Everything the Admin did not change is sent back as it was read, whatever it is: the Role's RAMs, their RAM
 *   hosts, its own settings. This core does not know a Role's keys and drops none.
 *   The stats are each RAM host's own cell, (<role>, stats, <its address>), in the Role's own RAM: this core holds a
 *   read on it (a Follower) and says what it holds when it changes. Nothing asks the host.
 *
 * Ops:    connect {door, role, user, password}
 *         set {partition?, login?, select?, ports?, settings?}     the Admin's changes to the master configuration
 *         changeRamHost {ram, guid}                                guid "": given back to the calculation
 *         channel {protocol?, sealed?, cipher?, newKey?}           the Role's protocol, its cipher, a new key
 *         refresh
 * Events: status {text}, error {text}, connected {role, user, door, build},
 *         state {current, machines, applied, served, sent}, stats {ram, at, cells}, cells {ram, variable, at, cells}
 *         (op follow {variable}: the page asks for a family of the Role's own service to be read as the stats are)
 *
 * A Role's own Admin derives from this class: it adds its own ops (own) and what it follows in the Role's RAM
 * (followed). OpenEOC's admin core (net.frognet.openeoc.admin.AdminCore) is from before this base and is not yet
 * derived from it.
 */
public class RoleAdminCore {
    public interface Ui { void deliver(String json); }
    public static final String BUILD = "role-admin-2026-12-23-r11";   // [THE_ADMIN_APP_SETS_THE_CHANNEL_V1]
    /** the RAM hosts' API on a node (fdfram.API) */
    public static final String API = "/FawcettInnovations.RINA.ram_interface.php";
    /** what `fdf-app` ranks by when a Role has no selection (fdf_select.DEFAULT) */
    private static final String[] DEFAULT_RANK = { "mem_total_kb", "cores" };
    private static final String PLACED_HERE = "placed_here";

    private final Ui ui;
    protected volatile String door = "", role = "", user = "";
    private volatile AdminSignature key;            // [ONLY_THE_ADMINISTRATOR_SIGNS_V1] the administrator's pair, while signed in
    private volatile long last = -1, sent = 0;
    private volatile Thread watcher;
    protected volatile Map<String, Object> current = Json.o();
    private final Map<String, Follower> stats = new HashMap<String, Follower>();   // RAM -> its follower
    private final Map<String, String> statsAt = new HashMap<String, String>();     // RAM -> where it is followed
    // [THE_PAGE_FOLLOWS_A_FAMILY_V1] families of the Role's own service the page asked to be shown (op follow), read as the
    // stats are: one held read on each, at each RAM host, where the door says the RAM is served now
    private final java.util.Set<String> also = new java.util.LinkedHashSet<String>();
    private final Map<String, Follower> said = new HashMap<String, Follower>();    // RAM + "\n" + variable -> its follower
    private Map<String, Object> servedNow = new HashMap<String, Object>();

    public RoleAdminCore(Ui ui) { this.ui = ui; }
    protected final void out(Object... kv) { ui.deliver(Json.write(Json.o(kv))); }
    // [THE_APP_SAYS_WHAT_IT_DOES_V1] (John's phone, 4 Dec 2026: its system log had the app's start line and nothing after.)
    // What the app says and every error also goes to the platform's log (logcat on Android, the console on Windows):
    // one line each, never a password, a key or a configuration's text.
    protected final void say(String t) { System.out.println("[role-admin] " + BUILD + " " + t); out("ev", "status", "text", t); }
    protected final boolean isAdmin() { return key != null; }

    // ------------------------------------------------------------------ what a Role's own Admin overrides
    /** a Role's own op; true when it was this Role's */
    protected boolean own(String op, Map<String, Object> m) throws Exception { return false; }
    /** the Role's RAM is followed at host:port for the first time, or somewhere new: a Role's own followers start here */
    protected void followed(String ram, String host, int port) { }
    protected void unfollowed(String ram) { }

    public final synchronized void handle(String line) {
        Map<String, Object> m;
        try { m = Json.obj(Json.parse(line)); } catch (IllegalArgumentException e) { out("ev", "error", "text", "bad request"); return; }
        String op = Json.str(m.get("op"));
        try {
            if (op.equals("connect")) connect(m);
            else if (op.equals("refresh")) read(false);
            else if (op.equals("set")) set(m);
            else if (op.equals("password")) password(m);
            else if (op.equals("follow")) { String v = Json.str(m.get("variable")); if (!v.isEmpty() && also.add(v)) followStats(servedNow); }
            else if (op.equals("changeRamHost")) changeRamHost(Json.str(m.get("ram")), Json.str(m.get("guid")));
            else if (op.equals("channel")) channel(m);
            else if (op.equals("reconnect")) reconnect(Json.str(m.get("how")));
            else if (op.equals("approve")) approve(Json.arr(m.get("guids")));
            else if (!own(op, m)) throw new Exception("unknown op " + op);
        } catch (Exception e) {
            System.out.println("[role-admin] " + BUILD + " ERROR " + op + ": " + (e.getMessage() == null ? e.toString() : e.getMessage()));
            out("ev", "error", "text", op + ": " + (e.getMessage() == null ? e.toString() : e.getMessage()));
        }
    }

    // ------------------------------------------------------------------ the door
    private static final ThreadLocal<Integer> lastStatus = new ThreadLocal<Integer>();
    static String http(String method, String url, String body, int readMs) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(5000); c.setReadTimeout(readMs); c.setRequestMethod(method);
        if (body != null) {
            c.setDoOutput(true); c.setRequestProperty("Content-Type", "application/json");
            OutputStream o = c.getOutputStream(); o.write(body.getBytes(StandardCharsets.UTF_8)); o.close();
        }
        lastStatus.set(c.getResponseCode());
        InputStream in = c.getResponseCode() >= 400 ? c.getErrorStream() : c.getInputStream();
        ByteArrayOutputStream b = new ByteArrayOutputStream(); byte[] k = new byte[8192]; int n;
        while (in != null && (n = in.read(k)) > 0) b.write(k, 0, n);
        return new String(b.toByteArray(), StandardCharsets.UTF_8);
    }
    protected final Map<String, Object> door(String q, String body, int readMs) throws Exception {
        String r = http(body == null ? "GET" : "POST", "http://" + door + "/dc/ram.php?" + q, body, readMs);
        Map<String, Object> o;
        try { o = Json.obj(Json.parse(r)); }
        catch (IllegalArgumentException e) {
            if (r.contains("404")) throw new Exception("the node at " + door + " has no door (/dc/ram.php)");
            // (John, 9 Dec 2026: both apps said only "did not answer as a door"; what the node had answered was thrown away.)
            String got = r.trim().replaceAll("\\s+", " ");
            throw new Exception("the node at " + door + " did not answer as a door: HTTP " + lastStatus.get() + ", "
                    + (got.isEmpty() ? "an empty answer" : "it said: " + (got.length() > 300 ? got.substring(0, 300) + "…" : got)));
        }
        if (!Json.bool(o.get("ok"))) {
            String why = Json.str(o.get("why")); if (why.isEmpty()) why = Json.str(o.get("error"));
            throw new Exception(why.isEmpty() ? "the door at " + door + " refused " + q.replaceAll("&.*", "") + " with no reason (HTTP " + lastStatus.get() + "): "
                    + (r.length() > 300 ? r.substring(0, 300) + "…" : r) : why);
        }
        return o;
    }

    // ------------------------------------------------------------------ connect and read
    private volatile Map<String, Object> admin = new HashMap<String, Object>();     // the definition signed in with
    private void signOut() { AdminSignature k = key; key = null; if (k != null) k.close(); }

    private void connect(Map<String, Object> m) throws Exception {
        stopWatch(); stopStats();
        door = Json.str(m.get("door")).trim(); role = Json.str(m.get("role")).trim(); user = Json.str(m.get("user")).trim();
        signOut();
        if (door.isEmpty() || role.isEmpty()) throw new Exception("the node and the Role are needed");
        say("reading " + role + "'s configuration through the node at " + door + " (" + BUILD + ")");
        Map<String, Object> st = read(false);
        Map<String, Object> adm = Json.obj(current.get("admin"));
        if (Json.str(adm.get("public")).isEmpty())
            throw new Exception(role + " has no admin on this network: on a node, fdf-app install " + role + " --admin USER:PASSWORD");
        AdminSignature k = AdminSignature.signIn(adm, user, Json.str(m.get("password")));
        if (k == null) throw new Exception("that user and password are not " + role + "'s admin");
        try { current = k.configuration(role, adm, Json.obj(st.get("signed")), current); } catch (Exception e) { k.close(); throw e; }
        key = k; admin = adm;
        // [A_ROLES_SECRET_IS_A_PHRASE_V1] (6 Dec 2026) This app holds no secret of the Role and seals nothing: its sessions
        // to the Role's RAM are plain sockets, carried by the node it is attached to. (From 4 to 6 Dec it made the
        // Role's secret from the admin key and sealed its own sockets with it.)
        out("ev", "connected", "role", role, "user", user, "door", door, "build", BUILD);
        deliverState(st);
        startWatch();
    }

    /** every machine that has the Role, its answer, where each RAM is served; the current configuration is the newest */
    private Map<String, Object> read(boolean held) throws Exception {
        String q = "op=admin&app=" + URLEncoder.encode(role, "UTF-8") + (held ? "&after=" + last + "&wait=20" : "");
        Map<String, Object> st = door(q, null, held ? 35000 : 10000);
        if (!st.containsKey("configs"))
            throw new Exception("the door at " + door + " (" + Json.str(st.get("door")) + ") has no admin op");
        if (!held) say("the door at " + door + " is " + Json.str(st.get("door")));
        last = (long) Json.num(st.get("last"));
        Map<String, Object> best = null;
        for (Object c0 : Json.arr(st.get("configs"))) {
            Map<String, Object> c = Json.obj(c0);
            if (best == null || Json.num(c.get("seq")) > Json.num(best.get("seq"))) best = c;
        }
        if (best == null) throw new Exception("the door at " + door + " found no configuration of " + role);
        if (Json.num(best.get("seq")) >= Json.num(current.get("seq"))) {
            AdminSignature k = key;
            try { current = k == null ? best : k.configuration(role, admin, Json.obj(st.get("signed")), best); }
            catch (Exception e) { out("ev", "error", "text", e.getMessage()); }
        }   // never back to one from before what this app last sent
        remember(st);
        if (!held && key != null) deliverState(st);
        return st;
    }

    /** the machines of the last state read: guid -> what the door said of it; and where each RAM is served */
    private Map<String, Map<String, Object>> here = new LinkedHashMap<String, Map<String, Object>>();
    private Map<String, Object> servedAt = Json.o();

    /** [A_MACHINE_THAT_COMES_BACK_WAITS_FOR_ITS_ADMIN_V1] the machines that take part now. The list its administrator signed names
     * them, and the machine that serves the Role's memory says in its capability tuple ("out") which of them left since.
     * fdf_admitted.py waiting() is the same. */
    private java.util.Set<String> takesPart() {
        java.util.Set<String> in = new java.util.LinkedHashSet<String>();
        if (!"quarantine".equals(Json.str(current.get("reconnect")))) { in.addAll(here.keySet()); return in; }
        String at = Json.str(servedAt.get("general")); at = at.contains(":") ? at.substring(0, at.indexOf(':')) : at;
        boolean served = false;
        for (String judge : here.keySet()) {
            java.util.Set<String> v = inside(judge);
            if (!v.contains(judge)) continue;
            boolean serves = Json.str(here.get(judge).get("addr")).equals(at);
            if (serves ? !served || v.size() > in.size() : !served && v.size() > in.size()) in = v;
            served |= serves;
        }
        return in;
    }
    private java.util.Set<String> inside(String judge) {
        Map<String, Object> listed = Json.obj(Json.obj(current.get("admitted")).get("machines"));
        List<Object> out = out(judge);
        java.util.Set<String> v = new java.util.LinkedHashSet<String>();
        for (Map.Entry<String, Map<String, Object>> e : here.entrySet())
            if (Json.str(e.getValue().get("addr")).equals(Json.str(listed.get(e.getKey()))) && listed.containsKey(e.getKey())
                && !out.contains(e.getKey()) && !out(e.getKey()).contains(e.getKey())) v.add(e.getKey());
        return v;
    }
    private List<Object> out(String g) { Object n = here.get(g).get("node"); return n == null ? new ArrayList<Object>() : Json.arr(Json.obj(n).get("out")); }

    private void admitted(Map<String, Object> c, java.util.Set<String> guids) throws Exception {
        if (guids.isEmpty()) throw new Exception("no machine is in the Role now: nothing changed");
        Map<String, Object> machines = new LinkedHashMap<String, Object>();
        for (String g : guids) machines.put(g, Json.str(here.get(g).get("addr")));
        c.put("admitted", Json.o("n", (long) Json.num(Json.obj(c.get("admitted")).get("n")) + 1, "machines", machines));
    }
    /** op reconnect {how}: what happens to a machine that comes back to the Role, admit or quarantine */
    private void reconnect(String how) throws Exception {
        if (!how.equals("admit") && !how.equals("quarantine")) throw new Exception("a machine that comes back is let in or waits: " + how);
        read(false);
        Map<String, Object> c = text();
        if (how.equals("quarantine")) { if (how.equals(Json.str(c.get("reconnect")))) return; admitted(c, takesPart()); c.put("reconnect", how); }
        else c.remove("reconnect");
        send(c);
    }
    /** op approve {guids}: these machines, which wait, take part from now on */
    private void approve(List<Object> guids) throws Exception {
        read(false);
        java.util.Set<String> in = takesPart(); int was = in.size();
        for (Object g : guids) if (here.containsKey(Json.str(g))) in.add(Json.str(g));
        if (in.size() == was) throw new Exception("none of these machines waits: nothing changed");
        Map<String, Object> c = text(); admitted(c, in); send(c);
    }

    private void remember(Map<String, Object> st) {
        Map<String, Map<String, Object>> h = new LinkedHashMap<String, Map<String, Object>>();
        for (Object c0 : Json.arr(st.get("configs"))) { Map<String, Object> c = Json.obj(c0); if (!Json.str(c.get("guid")).isEmpty()) h.put(Json.str(c.get("guid")), c); }
        here = h; servedAt = st.get("served") == null ? Json.o() : Json.obj(st.get("served"));
    }

    private void deliverState(Map<String, Object> st) {
        java.util.Set<String> in = takesPart();
        // a machine's row is what the door said of it, without the admin's salt and check value repeated on each
        List<Object> machines = new ArrayList<Object>();
        for (Object c0 : Json.arr(st.get("configs"))) {
            Map<String, Object> c = Json.obj(c0);
            // "node": what the machine says of itself in its capability tuple (memory, disk, load ...), as of when it wrote it
            machines.add(Json.o("waits", !in.contains(Json.str(c.get("guid"))), "guid", Json.str(c.get("guid")), "member", Json.str(c.get("member")), "addr", Json.str(c.get("addr")), "seq", c.get("seq"),
                                "node", c.get("node") == null ? Json.o() : c.get("node")));
        }
        Map<String, Object> served = st.get("served") == null ? Json.o() : Json.obj(st.get("served"));
        out("ev", "state", "current", shown(current), "machines", machines, "applied", st.get("applied"), "served", served, "sent", sent);
        followStats(served);
    }

    /** the configuration as the page is given it: all of it but the users' verifiers */
    private static Map<String, Object> shown(Map<String, Object> c) {
        Map<String, Object> o = new LinkedHashMap<String, Object>(c);
        Map<String, Object> users = new LinkedHashMap<String, Object>();
        for (Map.Entry<String, Object> e : Json.obj(c.get("users")).entrySet())
            users.put(e.getKey(), Json.o("role", Json.obj(e.getValue()).get("role"), "lead", Json.bool(Json.obj(e.getValue()).get("lead"))));
        o.put("users", users);
        Map<String, Object> a = Json.obj(c.get("admin"));
        o.put("admin", Json.bool(a.get("shared")) ? Json.o("user", Json.str(a.get("user")), "shared", true) : Json.o("user", Json.str(a.get("user"))));
        return o;
    }

    private void startWatch() {
        final Thread t = new Thread(new Runnable() { public void run() {
            while (watcher == Thread.currentThread()) {
                try { Map<String, Object> st = read(true); if (watcher == Thread.currentThread()) deliverState(st); }
                catch (Exception e) {
                    if (watcher != Thread.currentThread()) return;
                    out("ev", "error", "text", "reading the machines' answers: " + e.getMessage());
                    try { read(false); } catch (Exception again) { return; }     // the door is gone: the Admin connects again
                }
            }
        } }, "role-admin-watch");
        watcher = t; t.setDaemon(true); t.start();
    }
    private void stopWatch() { Thread t = watcher; watcher = null; if (t != null) t.interrupt(); }
    public void close() { stopWatch(); stopStats(); }

    // ------------------------------------------------------------------ [A_RAM_HOST_SAYS_HOW_IT_IS_DOING_V1] the stats
    /** a read held on each RAM host's own stats cell, where the door says the RAM is served now */
    private synchronized void followStats(Map<String, Object> served) {
        servedNow = new HashMap<String, Object>(served);
        for (String ram : new ArrayList<String>(stats.keySet()))
            if (!Json.str(served.get(ram)).equals(statsAt.get(ram))) {
                for (String k : new ArrayList<String>(said.keySet())) if (k.startsWith(ram + "\n")) {
                    said.remove(k).stop(); out("ev", "cells", "ram", ram, "variable", k.substring(ram.length() + 1), "at", "", "cells", Json.o()); }
                stats.remove(ram).stop(); statsAt.remove(ram); unfollowed(ram);
                out("ev", "stats", "ram", ram, "at", "", "cells", Json.o());
            }
        // [EVENTS_NOT_TIMERS_V1] a follower whose RAM host was not answering opens its session again now: what the door
        // just said (a machine's answer, a RAM served, a RAM host started) is the event. Nothing retries on a timer.
        for (Follower f : stats.values()) if (!f.up()) f.again();
        for (Follower f : said.values()) if (!f.up()) f.again();
        for (Map.Entry<String, Object> e : served.entrySet()) {
            final String ram = e.getKey(), at = Json.str(e.getValue());
            if (at.isEmpty()) continue;
            final String h = at.substring(0, at.lastIndexOf(':')); final int pt = Integer.parseInt(at.substring(at.lastIndexOf(':') + 1));
            for (final String v : also) {
                final String k = ram + "\n" + v;
                if (said.containsKey(k)) continue;
                said.put(k, new Follower("role-admin-" + v, h, pt, API, role, v, new Follower.Log() { public void say(String l) { } }, null, new Runnable() { public void run() {
                    Follower f; synchronized (RoleAdminCore.this) { f = said.get(k); }
                    if (f != null) out("ev", "cells", "ram", ram, "variable", v, "at", at, "cells", new HashMap<String, Object>(f.family(v)));
                } }));
            }
            if (stats.containsKey(ram)) continue;
            // a RAM host that stops answering is said once, as what is so; where the RAM is served next comes from the door
            final Follower.Log lg = new Follower.Log() { public void say(String l) {
                boolean mine; synchronized (RoleAdminCore.this) { mine = at.equals(statsAt.get(ram)); }
                if (mine && l.contains("FAIL")) RoleAdminCore.this.say(ram + "'s RAM host at " + at + " is not answering");
            } };
            statsAt.put(ram, at);
            stats.put(ram, new Follower("role-admin-stats", h, pt, API, role, "stats", lg, null, new Runnable() { public void run() {
                Follower f; synchronized (RoleAdminCore.this) { f = stats.get(ram); }
                if (f != null) out("ev", "stats", "ram", ram, "at", at, "cells", new HashMap<String, Object>(f.family("stats")));
            } }));
            followed(ram, h, pt);
        }
    }
    private synchronized void stopStats() {
        for (Follower f : stats.values()) f.stop();
        for (Follower f : said.values()) f.stop();
        said.clear();
        for (String ram : stats.keySet()) unfollowed(ram);
        stats.clear(); statsAt.clear();
    }

    // ------------------------------------------------------------------ the Admin's changes
    /** the configuration's own keys as they were read: everything but what the door added to it */
    private Map<String, Object> text() {
        Map<String, Object> c = new LinkedHashMap<String, Object>(current);
        for (String k : new String[] { "seq", "admin", "places", "guid", "member", "addr", "node", "_bag" }) c.remove(k);
        return c;
    }

    protected final void send(Map<String, Object> cfg) throws Exception {
        if (key == null) throw new Exception("not connected as the admin");
        for (String k : new ArrayList<String>(cfg.keySet())) {        // an empty part is absent, as fdf-app signs it
            Object v = cfg.get(k);
            if (v == null || ((k.equals("hosts") || k.equals("role") || k.equals("placed")) && Json.obj(v).isEmpty())) cfg.remove(k);
        }
        String t = Json.write(cfg);
        long seq = Math.max(System.currentTimeMillis(), (long) Json.num(current.get("seq")) + 1);
        door("op=admin&app=" + URLEncoder.encode(role, "UTF-8"),
             Json.write(Json.o("config", t, "seq", seq, "user", user, "sig", key.sign("config", role, seq, t), "admin", admin)), 10000);
        // [A_CHANGE_IS_BUILT_ON_THE_LAST_ONE_SENT_V1] (the test of this app, 4 Dec 2026, one run in two: a setting made a moment
        // before a channel change was gone after it. Each change is the whole configuration, built from the one this
        // app last READ; the second was built before the first had been read back.) What was just sent is what
        // the next change is built on: it is this app's current configuration from here, with what the door adds.
        Map<String, Object> next = new LinkedHashMap<String, Object>(cfg);
        for (String k : new String[] { "admin", "places", "guid", "member", "addr", "node", "_bag" }) if (current.containsKey(k)) next.put(k, current.get(k));
        next.put("seq", seq);
        current = next;
        sent = seq;
        say("sent to the machines (configuration " + seq + "): each checks the administrator's signature and says so");
    }

    /** [ONLY_THE_ADMINISTRATOR_SIGNS_V1] op password {password}: the administrator's password changed, here and once. The new
     *  public key goes to the machines signed with the present one, and from then on they take only what the new one signs. */
    private void password(Map<String, Object> m) throws Exception {
        AdminSignature was = key;
        if (was == null) throw new Exception("not connected as the admin");
        Map<String, Object> adm = admin;
        AdminSignature next = AdminSignature.of(adm, Json.str(m.get("password")));
        long seq = Math.max(System.currentTimeMillis(), (long) Json.num(current.get("seq")) + 1);
        Map<String, Object> now = was.handOver(adm, next, role, seq);
        String t = Json.write(text());
        door("op=admin&app=" + URLEncoder.encode(role, "UTF-8"),
             Json.write(Json.o("config", t, "seq", seq, "user", user, "sig", next.sign("config", role, seq, t), "admin", now)), 10000);
        key = next; admin = now; was.close();
        Map<String, Object> c = new LinkedHashMap<String, Object>(current); c.put("admin", now); c.put("seq", seq);
        current = c; sent = seq;
        say("the administrator's password is changed (configuration " + seq + "): each machine keeps the new public key and says so");
        read(false);
    }

    private void set(Map<String, Object> m) throws Exception {
        Map<String, Object> c = text();
        if (m.containsKey("partition")) { String p = Json.str(m.get("partition")); if (!p.equals("relocate") && !p.equals("fail")) throw new Exception("when the serving machine is unreachable: relocate or fail"); c.put("partition", p); }
        if (m.containsKey("login")) c.put("login", Json.bool(m.get("login")));
        if (m.containsKey("select")) c.put("select", Json.obj(m.get("select")));
        if (m.containsKey("ports")) {
            Map<String, Object> ports = new LinkedHashMap<String, Object>(Json.obj(c.get("ports")));
            for (Map.Entry<String, Object> e : Json.obj(m.get("ports")).entrySet()) {
                long p = (long) Json.num(e.getValue());
                if (!ports.containsKey(e.getKey())) throw new Exception(e.getKey() + " is not one of " + role + "'s RAMs");
                if (p < 20000 || p > 65535) throw new Exception("a RAM's port is 20000 to 65535");
                ports.put(e.getKey(), p);
            }
            if (new java.util.HashSet<Object>(ports.values()).size() != ports.size()) throw new Exception("two RAMs have one port");
            c.put("ports", ports);
        }
        if (m.containsKey("settings")) {                               // the Role's own settings: read only by the Role
            Map<String, Object> own = new LinkedHashMap<String, Object>(Json.obj(c.get("role")));
            own.putAll(Json.obj(m.get("settings")));
            c.put("role", own);
        }
        send(c);
    }

    /**
     * [THE_ADMIN_CHANGES_THE_RAM_HOST_V1] the Admin names the machine that serves a RAM, or gives it back to the
     * calculation (guid ""). The machine named says so in its own capability tuple (placed_here, fdf-app r57), and
     * the selection ranks that first: the election is what it was. The machine named gone, the rest of the selection
     * decides.
     */
    private void changeRamHost(String ram, String guid) throws Exception {
        Map<String, Object> c = text();
        if (!Json.arr(c.get("rams")).contains(ram)) throw new Exception(ram + " is not one of " + role + "'s RAMs");
        Map<String, Object> placed = new LinkedHashMap<String, Object>(Json.obj(c.get("placed")));
        Map<String, Object> select = new LinkedHashMap<String, Object>(Json.obj(c.get("select")));
        Map<String, Object> spec = Json.obj(select.get(ram));
        if (spec.isEmpty()) spec = Json.obj(select.get("*"));
        List<Object> rank = new ArrayList<Object>(), need = new ArrayList<Object>(Json.arr(spec.get("need")));
        for (Object k : Json.arr(spec.get("rank"))) if (!PLACED_HERE.equals(k)) rank.add(k);
        if (guid.isEmpty()) {
            placed.remove(ram);
            if (rank.isEmpty() && need.isEmpty()) select.remove(ram); else select.put(ram, Json.o("need", need, "rank", rank));
            // a selection that only repeats the default is no selection
            if (need.isEmpty() && rank.equals(java.util.Arrays.asList((Object[]) DEFAULT_RANK)) && Json.obj(Json.obj(c.get("select")).get("*")).isEmpty()) select.remove(ram);
        } else {
            if (rank.isEmpty()) for (String k : DEFAULT_RANK) rank.add(k);
            rank.add(0, PLACED_HERE);
            placed.put(ram, guid);
            select.put(ram, Json.o("need", need, "rank", rank));
        }
        c.put("placed", placed); c.put("select", select);
        send(c);
    }

    /**
     * [THE_ADMIN_APP_SETS_THE_CHANNEL_V1] (John, 4 Dec 2026: "The UIs need to have the ability to change protocols and
     * ciphers, and to switch keys, added to them.") The Role's channel, in its one configuration: the protocol its
     * traffic is sent in, whether it is sealed and with which cipher, and a number that this app changes to ask for a
     * new key (it is not the key and no key is made from it: it only says "change"). Every machine adopts the
     * configuration; the one serving the Role's memory makes the change with the node's own command, which needs
     * the Role's secret on that node, and says in its answer whether it did. A protocol and an encryption are not
     * changed in one configuration: the node changes one, then the other.
     */
    private void channel(Map<String, Object> m) throws Exception {
        Map<String, Object> c = text();
        Map<String, Object> was = Json.obj(c.get("channel")), ch = new LinkedHashMap<String, Object>();
        ch.put("protocol", was.containsKey("protocol") ? Json.str(was.get("protocol")) : "tcp");
        ch.put("sealed", Json.bool(was.get("sealed")));
        ch.put("cipher", Json.str(was.get("cipher")));
        ch.put("new_key", (long) Json.num(was.get("new_key")));
        boolean protocol = false, encryption = false;
        if (m.containsKey("protocol")) {
            String p = Json.str(m.get("protocol"));
            if (!p.matches("[a-z0-9]+")) throw new Exception("a protocol is a name");
            protocol = !p.equals(ch.get("protocol")); ch.put("protocol", p);
        }
        if (m.containsKey("sealed")) { boolean b = Json.bool(m.get("sealed")); encryption |= b != Json.bool(ch.get("sealed")); ch.put("sealed", b); }
        if (m.containsKey("cipher")) {
            String a = Json.str(m.get("cipher"));
            if (!a.matches("[a-z0-9-]*")) throw new Exception("a cipher is a name");
            encryption |= !a.equals(ch.get("cipher")); ch.put("cipher", a);
        }
        if (Json.bool(m.get("newKey"))) {
            if (!Json.bool(ch.get("sealed"))) throw new Exception(role + " is not sealed: seal it, and it has a key");
            long n; do { n = 1 + new java.security.SecureRandom().nextInt(Integer.MAX_VALUE - 1); } while (n == (long) Json.num(ch.get("new_key")));
            ch.put("new_key", n); encryption = true;
        }
        if (protocol && encryption) throw new Exception("a protocol and an encryption are not changed together: change one, then the other");
        if (!protocol && !encryption) throw new Exception("the channel is that already");
        c.put("channel", ch);
        send(c);
    }
}
