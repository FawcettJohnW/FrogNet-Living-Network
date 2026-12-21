// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// Probe.java -- the Android Communicator's core (net.frognet.communicator.core) on the JVM, in the roles the phone
// plays, against the real comms-ram / comms-media and the C++ and Python Communicators (test_android_core.py drives it).
//   room   RAM_PORT                                  lobby, chat, invitations, close time
//   watch  RAM_PORT FEED SECONDS DUMP                watch an unattended feed; VP8 sizes, counts, Opus packets dumped
//   call   RAM_PORT MEDIA_PORT ME CALLEE IVF OPUS SECONDS DUMP   offer + invite + join, send both, receive both
//   answer RAM_PORT ME FROM IVF OPUS SECONDS DUMP    wait for an invitation from FROM, join it, send both, receive both
//   feed   RAM_PORT MEDIA_PORT ME IVF OPUS SECONDS   an unattended feed ("*ME"), as comms-feed
//   watchlog RAM_PORT FEED SECONDS                  watch a feed and print "S ms video audio" every 10 ms, then where the
//                                                   memory is, how often the room followed it, the settings taken, the chat
//   owner  RAM_PORT show | set --protocol P | --seal | --unseal | --new-key | --algorithm A | move HOST:PORT
//                                                   the Security tab's work (core/Channel.java show, change)
// PROBE_CHANNEL=ROLE puts the probe's planes under the frame for that Role; PROBE_SECRETS is its secrets directory.
// With or without it the probe holds the read on the Role's setting, as the app does, so it follows the memory.
import net.frognet.communicator.core.*;

import java.io.*;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.*;

public class Probe {
    static final String H = System.getenv("PROBE_HOST") != null ? System.getenv("PROBE_HOST") : "127.0.0.1";   // the Communicator host (on the mesh: from the pond's where cell)

    static String SECRETS = System.getenv("PROBE_SECRETS") != null ? System.getenv("PROBE_SECRETS") : "/nonexistent/channel_secrets";

    public static void main(String[] a) throws Exception {
        String role = System.getenv("PROBE_CHANNEL");
        boolean framed = role != null && !role.isEmpty();
        if (!a[0].equals("owner")) {
            String me = a[0].equals("call") || a[0].equals("feed") || a[0].equals("slider") || a[0].equals("slowpath") ? a[3] : a[0].equals("answer") ? a[2] : "Phone";
            RamAt.start(H, Integer.parseInt(a[1]));
            Channel.forProgram(framed ? role : Channel.ROLE, framed, me, SECRETS, new Channel.Logger() { public void log(String l) { System.out.println(l); } });
        }
        switch (a[0]) {
            case "watchlog": watchlog(Integer.parseInt(a[1]), a[2], Integer.parseInt(a[3])); break;
            case "owner": owner(Integer.parseInt(a[1]), framed ? role : Channel.ROLE, a); break;
            case "room": room(Integer.parseInt(a[1])); break;
            case "watch": watch(Integer.parseInt(a[1]), a[2], Integer.parseInt(a[3]), a[4]); break;
            case "call": call(Integer.parseInt(a[1]), Integer.parseInt(a[2]), a[3], a[4], a[5], a[6], Integer.parseInt(a[7]), a[8]); break;
            case "answer": answer(Integer.parseInt(a[1]), a[2], a[3], a[4], a[5], Integer.parseInt(a[6]), a[7]); break;
            case "slider": slider(Integer.parseInt(a[1]), Integer.parseInt(a[2]), a[3], Long.parseLong(a[4]), Integer.parseInt(a[5]), Long.parseLong(a[6]), Integer.parseInt(a[7]), a[8]); break;
            case "viewslider": viewslider(Integer.parseInt(a[1]), a[2], Long.parseLong(a[3]), Integer.parseInt(a[4]), Long.parseLong(a[5]), Integer.parseInt(a[6]), a[7]); break;
            case "slowpath": slowpath(Integer.parseInt(a[1]), Integer.parseInt(a[2]), a[3], Integer.parseInt(a[4]), a[5]); break;
            case "feed": feed(Integer.parseInt(a[1]), Integer.parseInt(a[2]), a[3], a[4], a[5], Integer.parseInt(a[6])); break;
            default: throw new IllegalArgumentException(a[0]);
        }
        System.exit(0);
    }

    static Room.Logger LOG = new Room.Logger() { public void log(String l) { System.out.println(l); } };

    static void room(int port) throws Exception {
        Room r = new Room(H, port, "Phone", "video,audio", LOG);
        r.sendChat("S1", "hello from android");
        r.invite("Pythonia", "S2", H, 8994);
        long end = System.currentTimeMillis() + 8000;
        while (System.currentTimeMillis() < end) {
            boolean cplusChat = false, cplusInv = false, py = false, cp = false;
            for (Room.Line l : r.readChat("S1")) if (l.fromName.equals("Cplus") && l.text.equals("hello from c++")) cplusChat = true;
            for (Room.Offer o : r.invitations()) if (o.session.equals("S1") && o.offeredBy.equals("Cplus") && o.mediaPort == 8994) cplusInv = true;
            for (Room.Member m : r.roster()) { if (m.name.equals("Pythonia")) py = true; if (m.name.equals("Cplus")) cp = true; }
            if (cplusChat && cplusInv && py && cp) break;
            r.waitChange(r.version(), 500);
        }
        StringBuilder ros = new StringBuilder();
        for (Room.Member m : r.roster()) ros.append(m.name).append(",");
        System.out.println("ROSTER " + ros);
        for (Room.Line l : r.readChat("S1")) System.out.println("CHAT " + l.fromName + ": " + l.text);
        for (Room.Offer o : r.invitations()) System.out.println("INVITATION " + o.session + " from " + o.offeredBy + " at " + o.mediaHost + ":" + o.mediaPort);
        long t0 = System.nanoTime();
        r.close();
        System.out.printf("CLOSED %.3f%n", (System.nanoTime() - t0) / 1e9);
    }

    // ---- media helpers -------------------------------------------------------------------------------------------
    static final class Rx implements CallCore.Listener {
        final Map<String, int[]> dims = new HashMap<String, int[]>();
        final Map<String, Integer> vcount = new HashMap<String, Integer>(), acount = new HashMap<String, Integer>();
        final DataOutputStream dump; volatile String ended; int keyreqs;
        Rx(String path) throws IOException { dump = new DataOutputStream(new BufferedOutputStream(new FileOutputStream(path))); }
        public synchronized void onVideo(String src, Fnav.Video v) {
            vcount.put(src, vcount.containsKey(src) ? vcount.get(src) + 1 : 1);
            byte[] p = v.packet;                                  // VP8 keyframe: tag(3) 9d 01 2a w(2) h(2)
            if (v.codec == Fnav.CODEC_VP8 && p.length >= 10 && (p[0] & 1) == 0 && (p[3] & 0xFF) == 0x9d && (p[4] & 0xFF) == 0x01 && (p[5] & 0xFF) == 0x2a)
                dims.put(src, new int[]{((p[7] & 0x3F) << 8) | (p[6] & 0xFF), ((p[9] & 0x3F) << 8) | (p[8] & 0xFF)});
        }
        public synchronized void onAudio(String src, byte[] opus) {
            acount.put(src, acount.containsKey(src) ? acount.get(src) + 1 : 1);
            try { dump.writeUTF(src); dump.writeInt(opus.length); dump.write(opus); } catch (IOException e) { throw new RuntimeException(e); }
        }
        public void onKeyRequest() { keyreqs++; }
        public void onPlaneEnded(String plane, String why) { ended = plane + ": " + why; }
        synchronized void report() throws IOException {
            dump.flush();
            for (String s : vcount.keySet()) {
                int[] d = dims.get(s);
                System.out.println("VIDEO " + s + " frames=" + vcount.get(s) + " keyframe_size=" + (d == null ? "none" : d[0] + "x" + d[1]));
            }
            for (String s : acount.keySet()) System.out.println("AUDIO " + s + " packets=" + acount.get(s));
            if (ended != null) System.out.println("ENDED " + ended);
        }
    }

    /** IVF frames (VP8 from ffmpeg/libvpx) and length-prefixed Opus packets: what the phone's encoders would make. */
    static List<byte[]> ivf(String path) throws IOException {
        byte[] f = Files.readAllBytes(Paths.get(path));
        List<byte[]> out = new ArrayList<byte[]>();
        int o = 32;
        while (o + 12 <= f.length) {
            int n = (f[o] & 0xFF) | (f[o + 1] & 0xFF) << 8 | (f[o + 2] & 0xFF) << 16 | (f[o + 3] & 0xFF) << 24;
            out.add(Arrays.copyOfRange(f, o + 12, o + 12 + n)); o += 12 + n;
        }
        return out;
    }

    static List<byte[]> opus(String path) throws IOException {
        DataInputStream in = new DataInputStream(new BufferedInputStream(new FileInputStream(path)));
        List<byte[]> out = new ArrayList<byte[]>();
        while (in.available() > 0) { byte[] p = new byte[in.readInt()]; in.readFully(p); out.add(p); }
        return out;
    }

    /** Sends both media for `seconds` the way the phone does: one tick per camera frame, audio every 20 ms. */
    static void send(final CallCore c, String ivfPath, String opusPath, int seconds) throws Exception {
        final List<byte[]> v = ivf(ivfPath), au = opus(opusPath);
        final long end = System.currentTimeMillis() + seconds * 1000L;
        Thread at = new Thread(new Runnable() { public void run() {
            long next = System.nanoTime(); int k = 0;
            try {
                while (System.currentTimeMillis() < end) {
                    c.sendAudio(au.get(k++ % au.size()));
                    next += 20_000_000L;
                    long s = next - System.nanoTime(); if (s > 0) Thread.sleep(s / 1_000_000L, (int) (s % 1_000_000L));
                }
            } catch (Exception e) { System.out.println("AUDIO-TX ended: " + e.getMessage()); }
        } });
        at.start();
        c.startVideo(1280, 720);
        long next = System.nanoTime(); int k = 0, ticks = 0, keyAnswers = 0; Map<Integer, Integer> sizes = new TreeMap<Integer, Integer>();
        while (System.currentTimeMillis() < end) {
            int size = c.tick(); ticks++;
            sizes.put(size, sizes.containsKey(size) ? sizes.get(size) + 1 : 1);
            if (c.takeWantKey()) {                              // KEYREQ: as an encoder would, the next frame is a keyframe
                int j = k; while ((v.get(j % v.size())[0] & 1) != 0) j++;
                k = j; keyAnswers++;
            }
            byte[] f = v.get(k % v.size()); boolean key = (f[0] & 1) == 0;
            // the pre-encoded stream is 1280x720 only: it is sent at L7 whatever the size, as a phone at its ceiling
            c.sendEncoded(f, key, Ladder.SIZES[1]);
            k++;
            next += 1_000_000_000L / 24;
            long s = next - System.nanoTime(); if (s > 0) Thread.sleep(s / 1_000_000L, (int) (s % 1_000_000L));
        }
        at.join();
        System.out.println("SENT video=" + c.stats.vSent + " dropped=" + c.stats.vDropped + " keys=" + c.stats.keysSent
                + " audio=" + c.stats.aSent + " shed=" + c.stats.aShed + " ticks=" + ticks + " keyreqs_answered=" + keyAnswers + " sizes=" + sizes + " rung=" + c.stats.rung);
    }

    static void watch(int ram, String feedName, int seconds, String dump) throws Exception {
        Room r = new Room(H, ram, "Phone", "video,audio", LOG);
        Room.Offer off = null;
        long end = System.currentTimeMillis() + 5000;
        while (off == null && System.currentTimeMillis() < end) {
            List<String> on = r.callsOf(feedName);
            for (Room.Offer o : r.offers()) if (on.contains(o.session)) off = o;
            if (off == null) r.waitChange(r.version(), 500);
        }
        if (off == null) { System.out.println("NO-OFFER from " + feedName); r.close(); return; }
        System.out.println("WATCHING " + off.session + " at " + off.mediaHost + ":" + off.mediaPort);
        r.joinCall(off.session, off.mediaHost, off.mediaPort);
        Rx rx = new Rx(dump);
        CallCore c = new CallCore(off.mediaHost, off.mediaPort, "Phone", off.session, 24, rx);
        c.start();
        Thread.sleep(seconds * 1000L);
        c.stop(); rx.report(); r.close();
    }

    static void watchlog(int ram, String feedName, int seconds) throws Exception {
        Room r = new Room(H, ram, "Phone", "video,audio", LOG);
        Room.Offer off = null;
        long end = System.currentTimeMillis() + 5000;
        while (off == null && System.currentTimeMillis() < end) {
            List<String> on = r.callsOf(feedName);
            for (Room.Offer o : r.offers()) if (on.contains(o.session)) off = o;
            if (off == null) r.waitChange(r.version(), 500);
        }
        if (off == null) { System.out.println("NO-OFFER from " + feedName); r.close(); return; }
        r.joinCall(off.session, off.mediaHost, off.mediaPort);
        r.setMediaSpeed(off.session, 0);
        Rx rx = new Rx("/dev/null");
        CallCore c = new CallCore(off.mediaHost, off.mediaPort, "Phone", off.session, 24, rx);
        c.start();
        r.sendChat(off.session, "said by the phone before the memory moved");
        System.out.println("WATCHING " + off.session);
        long t0 = System.nanoTime(), until = t0 + seconds * 1_000_000_000L;
        StringBuilder b = new StringBuilder();
        while (System.nanoTime() < until && rx.ended == null) {
            b.append("S ").append((System.nanoTime() - t0) / 1_000_000L).append(' ').append(c.stats.vRecv).append(' ').append(c.stats.aRecv).append('\n');
            if (b.length() > 4000) { System.out.print(b); System.out.flush(); b.setLength(0); }
            Thread.sleep(10);
        }
        System.out.print(b);
        StringBuilder ros = new StringBuilder();
        for (Room.Member m : r.roster()) ros.append(m.name).append(",");
        StringBuilder chat = new StringBuilder();
        for (Room.Line l : r.readChat(off.session)) chat.append(l.text).append("|");
        Channel ch = Channel.watching();
        System.out.println("END memory=" + RamAt.text() + " attached=" + r.attached() + " settings=" + ch.changes() + " held=" + ch.held().replace(' ', '_')
                + " feed_call=" + r.callsOf(feedName).contains(off.session) + " roster=" + ros + " chat=" + chat);
        c.stop(); rx.report(); r.close(); ch.close();
    }

    static void owner(int ram, String role, String[] a) throws Exception {
        if (a[2].equals("show")) {
            Channel.Now n = Channel.show(H, ram, role);
            System.out.println("SETTING " + n.setting);
            for (Map.Entry<String, Map<String, String>> e : n.ends.entrySet()) System.out.println("END " + e.getKey() + " " + e.getValue());
            return;
        }
        Channel.Change ch = new Channel.Change();
        for (int i = 2; i < a.length; i++) {
            if (a[i].equals("set")) continue;
            if (a[i].equals("--protocol")) ch.protocol = a[++i];
            else if (a[i].equals("--algorithm")) ch.algorithm = a[++i];
            else if (a[i].equals("--seal")) ch.seal = true;
            else if (a[i].equals("--unseal")) ch.unseal = true;
            else if (a[i].equals("--new-key")) ch.newKey = true;
            else if (a[i].equals("move")) { String to = a[++i]; ch.moveHost = to.substring(0, to.lastIndexOf(':')); ch.movePort = Integer.parseInt(to.substring(to.lastIndexOf(':') + 1)); }
        }
        try {
            Channel.Done d = Channel.change(H, ram, role, ch, 8.0, SECRETS);
            for (String l : d.lines) System.out.println("LINE " + l);
            System.out.println("DONE " + d.summary() + (d.moved ? "; chat carried " + d.chatCarried : "") + (d.checked ? "" : "; NO CHECK"));
        } catch (IllegalArgumentException e) { System.out.println("REFUSED " + e.getMessage()); }
    }

    /** slider RAM_PORT MEDIA_PORT ME LOW_BPS LOW_SECONDS HIGH_BPS HIGH_SECONDS DUMP -- [THE_PICTURE_COMES_BACK_V1] the
     *  link slider lowered and then raised, as on the phone: a call's video sent the way CameraGl sends it (a 30 frames/s
     *  camera, a frame encoded when a 24 frames/s period has passed, at the size tick() chose, each frame the size that
     *  rung's bitrate makes, a keyframe after every size change and on request). One line a second says the rung, the
     *  size and why; the last line says how long after the link came back the picture left the gray sizes. */
    // [A_SLOW_PATH_WALKS_THE_LADDER_DOWN_V1] 29 Nov 2026. The phone as it is on a real call (camera at 1280x720, the link
    // slider untouched, audio every 20 ms), with the media server reached at MEDIA: the test puts a slow path there. A
    // line a second, then RESULT lines: whether the call stayed up, what size it settled at, and what became of audio.
    static void slowpath(int ram, int media, String me, int seconds, String dump) throws Exception {
        Plane.diagLog = new Channel.Logger() { public void log(String l) { if (l.contains("DIAG-PLANE") || l.contains("the ladder moved") || l.contains("read loop ends")) System.out.println(l); } };
        Room r = new Room(H, ram, me, "video,audio", LOG);
        String s = Room.newSession();
        r.offerCall(s, H, media); r.joinCall(s, H, media);
        Rx rx = new Rx(dump);
        final CallCore c = new CallCore(H, media, me, s, 24, rx);
        c.start(); c.startVideo(1280, 720);
        final boolean[] over = {false}; final String[] audioEnded = {null};
        Thread mic = new Thread(new Runnable() { public void run() {      // the microphone: 20 ms of Opus, 50 a second
            byte[] opus = new byte[60];
            long next = System.nanoTime();
            while (!over[0]) {
                try { c.sendAudio(opus); } catch (Plane.Closed e) { audioEnded[0] = e.getMessage(); return; }
                next += 20_000_000L;
                long sl = next - System.nanoTime();
                if (sl > 0) try { Thread.sleep(sl / 1_000_000L, (int) (sl % 1_000_000L)); } catch (InterruptedException e) { return; }
            }
        } }, "probe-mic");
        mic.setDaemon(true); mic.start();
        final long t0 = System.nanoTime(), period = 1_000_000_000L / 24, cam = 1_000_000_000L / 30;
        long lastEncode = 0, nextCam = t0, lastLine = t0; int encSize = -2; boolean key = true; int sentThisSec = 0;
        String videoEnded = null; double endedAt = -1; long aShedWas = 0, aSentWas = 0;
        int lastSize = -2; double settledAt = 0;
        while (true) {
            long now = System.nanoTime(); double t = (now - t0) / 1e9;
            if (t >= seconds) break;
            if (rx.ended != null) { videoEnded = rx.ended; endedAt = t; break; }
            if (now - lastEncode >= period - 4_000_000L) {
                lastEncode = (now - lastEncode > 2 * period) ? now : lastEncode + period;
                int size = c.tick();
                if (size != encSize) { encSize = size; key = true; }
                if (c.takeWantKey()) key = true;
                if (size >= 0) {
                    Ladder.Size z = Ladder.SIZES[size];
                    byte[] f = new byte[Math.max(40, z.bitrate / 8 / 24 * (key ? 4 : 1))];
                    f[0] = (byte) (key ? 0 : 1);
                    try { if (c.sendEncoded(f, key, z)) { sentThisSec++; key = false; } }
                    catch (Plane.Closed e) { videoEnded = "the video sender: " + e.getMessage(); endedAt = t; break; }
                }
                if (size != lastSize) { lastSize = size; settledAt = t; }
            }
            if (now - lastLine >= 1_000_000_000L) {
                lastLine += 1_000_000_000L;
                String z = encSize < 0 ? "audio only" : Ladder.SIZES[encSize].toString();
                System.out.println(String.format(java.util.Locale.ROOT, "T %3.0f L%d %s video sent=%d/s dropped=%d | audio sent=%d/s shed=%d/s  %s", t,
                        c.stats.rung, z, sentThisSec, c.stats.vDropped, c.stats.aSent - aSentWas, c.stats.aShed - aShedWas, c.stats.reason));
                sentThisSec = 0; aSentWas = c.stats.aSent; aShedWas = c.stats.aShed;
            }
            nextCam += cam;
            long sl = nextCam - System.nanoTime(); if (sl > 0) Thread.sleep(sl / 1_000_000L, (int) (sl % 1_000_000L));
        }
        over[0] = true;
        System.out.println(videoEnded == null && audioEnded[0] == null
                ? "RESULT UP the call was still up after " + seconds + " s"
                : String.format(java.util.Locale.ROOT, "RESULT ENDED the call ended %.1f s after the camera started: %s", endedAt,
                                videoEnded != null ? videoEnded : "audio: " + audioEnded[0]));
        System.out.println(String.format(java.util.Locale.ROOT, "RESULT SIZE %s, held for the last %.0f s; video sent=%d dropped=%d", lastSize < 0 ? "audio only" : Ladder.SIZES[lastSize].toString(),
                seconds - settledAt, c.stats.vSent, c.stats.vDropped));
        System.out.println("RESULT AUDIO sent=" + c.stats.aSent + " shed=" + c.stats.aShed);
        c.stop(); r.leaveCall(s); r.close();
    }

    static void slider(int ram, int media, String me, long lowBps, int lowS, long highBps, int highS, String dump) throws Exception {
        Room r = new Room(H, ram, me, "video,audio", LOG);
        String s = Room.newSession();
        r.offerCall(s, H, media); r.joinCall(s, H, media);
        Rx rx = new Rx(dump);
        CallCore c = new CallCore(H, media, me, s, 24, rx);
        c.start(); c.startVideo(1280, 720);
        final long t0 = System.nanoTime(), period = 1_000_000_000L / 24, cam = 1_000_000_000L / 30;
        long lastEncode = 0, nextCam = t0, lastLine = t0; int encSize = -2; boolean key = true; int sentThisSec = 0;
        double backAt = -1, colourAt = -1; String worst = "";
        // PROBE_CYCLES=n: the slider is lowered and raised n-1 times first (LOW_SECONDS down, 15 s up), as a person plays with it
        final int cycles = System.getenv("PROBE_CYCLES") == null ? 1 : Integer.parseInt(System.getenv("PROBE_CYCLES"));
        final int pre = 5 + (cycles - 1) * (lowS + 15);
        long applied = -1;
        while (true) {
            long now = System.nanoTime(); double t = (now - t0) / 1e9;
            if (t >= pre + lowS + highS) break;
            long want = t < 5 ? 0 : t < pre ? (((int) (t - 5)) % (lowS + 15) < lowS ? lowBps : highBps) : t < pre + lowS ? lowBps : highBps;
            if (want != applied) { c.setThrottle(want); applied = want; }           // as applyLink: set when the slider moves
            if (t >= pre + lowS && backAt < 0) backAt = t;
            if (now - lastEncode >= period - 4_000_000L) {                       // CameraGl.frame's pacing
                lastEncode = (now - lastEncode > 2 * period) ? now : lastEncode + period;
                int size = c.tick();
                if (size != encSize) { encSize = size; key = true; }
                if (c.takeWantKey()) key = true;
                if (size >= 0) {
                    Ladder.Size z = Ladder.SIZES[size];
                    byte[] f = new byte[Math.max(40, z.bitrate / 8 / 24 * (key ? 4 : 1))];
                    f[0] = (byte) (key ? 0 : 1);
                    if (c.sendEncoded(f, key, z)) { sentThisSec++; key = false; }
                }
                if (backAt >= 0 && colourAt < 0 && size >= 0 && !Ladder.SIZES[size].gray) colourAt = t;
            }
            if (now - lastLine >= 1_000_000_000L) {
                lastLine += 1_000_000_000L;
                String z = encSize < 0 ? "audio only" : Ladder.SIZES[encSize] + (Ladder.SIZES[encSize].gray ? " gray" : "");
                System.out.println(String.format(java.util.Locale.ROOT, "T %3.0f link=%s L%d %s sent=%d/s dropped=%d  %s", t,
                        applied == 0 ? "unlimited" : (applied / 1000) + "k",
                        c.stats.rung, z, sentThisSec, c.stats.vDropped, c.stats.reason));
                sentThisSec = 0;
            }
            nextCam += cam;
            long sl = nextCam - System.nanoTime(); if (sl > 0) Thread.sleep(sl / 1_000_000L, (int) (sl % 1_000_000L));
        }
        System.out.println(colourAt < 0 ? "RESULT the picture was still gray " + highS + " s after the link came back"
                : String.format(java.util.Locale.ROOT, "RESULT the picture left the gray sizes %.0f s after the link came back", colourAt - backAt));
        c.stop(); r.leaveCall(s); r.close();
    }

    /** viewslider RAM_PORT FEED LOW_BPS LOW_SECONDS HIGH_BPS HIGH_SECONDS DUMP -- [THE_PICTURE_COMES_BACK_V1] the other
     *  direction: the phone watches a feed and its link slider is lowered, then raised (MediaSpeed and the local
     *  throttle, as applyLink does). One line a second says the size of the picture the media server serves it. */
    static void viewslider(int ram, String feedName, long lowBps, int lowS, long highBps, int highS, String dump) throws Exception {
        Room r = new Room(H, ram, "Phone", "video,audio", LOG);
        Room.Offer off = null;
        long end = System.currentTimeMillis() + 5000;
        while (off == null && System.currentTimeMillis() < end) {
            List<String> on = r.callsOf(feedName);
            for (Room.Offer o : r.offers()) if (on.contains(o.session)) off = o;
            if (off == null) r.waitChange(r.version(), 500);
        }
        if (off == null) { System.out.println("NO-OFFER from " + feedName); r.close(); return; }
        r.joinCall(off.session, off.mediaHost, off.mediaPort);
        Rx rx = new Rx(dump);
        CallCore c = new CallCore(off.mediaHost, off.mediaPort, "Phone", off.session, 24, rx);
        c.start();
        final int pre = 6; double backAt = -1, bigAt = -1; int last = 0;
        for (int t = 0; t < pre + lowS + highS; t++) {
            long b = t < pre ? 0 : t < pre + lowS ? lowBps : highBps;
            if (t == 0 || t == pre || t == pre + lowS) { c.setThrottle(b); r.setMediaSpeed(off.session, b); }
            if (t >= pre + lowS && backAt < 0) backAt = t;
            Thread.sleep(1000);
            int[] d; int n;
            synchronized (rx) { d = rx.dims.get(feedName); n = rx.vcount.containsKey(feedName) ? rx.vcount.get(feedName) : 0; }
            System.out.println("T " + t + " link=" + (b == 0 ? "unlimited" : (b / 1000) + "k") + " served " + (d == null ? "nothing yet" : d[0] + "x" + d[1]) + " frames=" + (n - last) + "/s");
            last = n;
            if (backAt >= 0 && bigAt < 0 && d != null && d[0] >= 854) bigAt = t;
        }
        System.out.println(bigAt < 0 ? "RESULT the served picture was still a gray size " + highS + " s after the link came back"
                : "RESULT the served picture left the gray sizes " + (int) (bigAt - backAt) + " s after the link came back");
        c.stop(); r.leaveCall(off.session); r.close();
    }

    static void call(int ram, int media, String me, String callee, String ivf, String opus, int seconds, String dump) throws Exception {
        Room r = new Room(H, ram, me, "video,audio", LOG);
        String s = Room.newSession();
        r.offerCall(s, H, media); r.invite(callee, s, H, media); r.joinCall(s, H, media);
        r.announce("in a call");
        System.out.println("CALLING " + callee + " session " + s);
        Rx rx = new Rx(dump);
        CallCore c = new CallCore(H, media, me, s, 24, rx);
        c.start();
        r.sendChat(s, "hi from the phone");
        send(c, ivf, opus, seconds);
        for (Room.Line l : r.readChat(s)) System.out.println("CHAT " + l.fromName + ": " + l.text);
        c.stop(); rx.report(); r.leaveCall(s); r.close();
    }

    static void answer(int ram, String me, String from, String ivf, String opus, int seconds, String dump) throws Exception {
        Room r = new Room(H, ram, me, "video,audio", LOG);
        Room.Offer inv = null;
        long end = System.currentTimeMillis() + 20000;
        while (inv == null && System.currentTimeMillis() < end) {
            for (Room.Offer o : r.invitations()) if (o.offeredBy.equals(from)) inv = o;
            if (inv == null) r.waitChange(r.version(), 500);
        }
        if (inv == null) { System.out.println("NO-INVITATION"); r.close(); return; }
        System.out.println("ANSWERING " + inv.offeredBy + " session " + inv.session + " at " + inv.mediaHost + ":" + inv.mediaPort);
        r.joinCall(inv.session, inv.mediaHost, inv.mediaPort);
        r.announce("in a call");
        Rx rx = new Rx(dump);
        CallCore c = new CallCore(inv.mediaHost, inv.mediaPort, me, inv.session, 24, rx);
        c.start();
        send(c, ivf, opus, seconds);
        c.stop(); rx.report(); r.leaveCall(inv.session); r.close();
    }

    static void feed(int ram, int media, String me, String ivf, String opus, int seconds) throws Exception {
        Room r = new Room(H, ram, "*" + me, "cam=1,mic=1,unattended=1", LOG);
        String s = Room.newSession();
        r.offerCall(s, H, media); r.joinCall(s, H, media);
        Rx rx = new Rx("/dev/null");
        CallCore c = new CallCore(H, media, me, s, 24, rx);
        c.start();
        System.out.println("FEEDING session " + s);
        send(c, ivf, opus, seconds);
        c.stop(); r.close();
    }
}
