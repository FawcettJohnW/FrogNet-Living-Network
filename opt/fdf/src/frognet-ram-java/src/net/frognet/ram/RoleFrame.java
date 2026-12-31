// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package net.frognet.ram;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.Mac;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.IvParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * [EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] (4 Dec 2026) A session to a Role's RAM host, under the Role's frame.
 *
 * John, 4 Dec 2026: "ALL client-server communications are from a client to a RAM host of one sort or another. As
 * such, there is a dedicated socket and all the rules apply." A Role's Admin app reads its RAM host on a session of
 * its own (RamSession, Follower). That session is under the Role's frame, sealed from its first byte, as every other
 * client's is (ribbit/cpp role_channel.cpp, sealed_stream.cpp). A RAM host that names its Role takes no other.
 *
 * This is the client's end of ribbit/cpp/src/channel_frame.cpp (channel-frame-cpp-v18) for the one case a RAM
 * session is: this end opened the connection, one Role, sequence 0, the protocol tcp, always sealed
 * ([THE_RAM_CONNECTION_HAS_NO_UNSEALED_STATE_V1]).
 *
 *     first, each way     [33] [0x02] [32 random bytes: this end's opening]
 *     on the connection   [length] [0x01] [12 bytes] [the data, sealed: aes-256-gcm or chacha20-poly1305]
 *     the data, opened    [which message] [the sequence, when it is not the last one's] [the bytes]
 *
 * The secret. A program names the Role once (role()), with the Role's secret at step 0. The Admin app makes it from
 * the admin key, which it makes from the password the admin types: the first 32 bytes of HMAC-SHA384(the admin key,
 * "fdf-channel-secret\n" + the Role) -- what every machine that has the Role makes from the admin key it holds
 * (fdf-app, [A_ROLES_SECRET_IS_MADE_FROM_WHAT_ITS_MACHINES_ALREADY_HOLD_V1]). Nothing is sent and nothing is written to a
 * file here. [A_KEY_IS_ONE_CONNECTIONS_V1] What a frame is sealed under is one connection's key, in one direction: made
 * from the secret, the Role's name, the two ends' openings and which end is sending (connectionKey).
 *
 * The step. Each new key the Role's Admin makes moves the Role's secret forward one step:
 * HMAC-SHA384(the secret, "next\n" + the Role + "\n" + the step). A frame from the RAM host that this end's key does
 * not open is tried under the secret moved forward, a step at a time, up to MAX_STEPS_AHEAD, with each cipher
 * ([THE_SECRET_IS_ADVANCED_UNTIL_ITS_KEY_OPENS_V1]). What opens it is where the Role is, and this process keeps it for
 * its other connections and its later ones. A RAM host that cannot open what this end sent says HERE under its own
 * key and ends the connection: this end takes where the Role is from that, and RamSession opens the session once more.
 *
 * Threads: one thread writes a connection and one reads it.
 */
public final class RoleFrame {
    public static final String BUILD = "role-frame-java-v4-20261230a (a RAM session is plain: its gateway carries it on the wire)";
    static final int MAX_STEPS_AHEAD = 100, TAG = 16, MAX_FRAME = 64 << 20;
    private static final String[] PROTECTIONS = {"aes-256-gcm", "chacha20-poly1305"};
    private static final byte[] TCP = {'T', 'C', 'P', 1}, SWE = {'S', 'W', 'E', 1}, SWP = {'S', 'W', 'P', 1}, HRE = {'H', 'R', 'E', 1};
    private static final byte[] NO_AAD = new byte[8];
    private static final SecureRandom RANDOM = new SecureRandom();

    /** the far end said where the Role is and ended the connection; this process has taken it */
    public static final class Here extends IOException { Here(String m) { super(m); } }

    private RoleFrame() { }

    // ---- the Role this process's RAM sessions are under, and where it is (its secret's step, its cipher)
    private static String role = "";
    private static byte[] secret;
    private static long step;
    private static String protection = PROTECTIONS[0];
    private static long learned;                          // how many times a frame taught this process where the Role is

    /** Name the Role of this process's RAM sessions, with the Role's secret at step 0. null or "": none. */
    public static synchronized void role(String name, byte[] secretAtStep0) {
        if (name == null || name.isEmpty() || secretAtStep0 == null) { role = ""; secret = null; return; }
        String n = name.toLowerCase(java.util.Locale.ROOT);
        if (n.equals(role) && secret != null) return;     // named already: where the Role is now is kept
        role = n; secret = secretAtStep0.clone(); step = 0; protection = PROTECTIONS[0];
    }
    /** [A_DEVICE_IS_GIVEN_ITS_ROLES_SECRET_SEALED_V1] (5 Dec 2026) the same, with the secret where the Role is now: a device
     *  is given the Role's secret by its door (sealed to the device's key), at the step the door's machine holds. */
    public static synchronized void role(String name, byte[] secretNow, long stepNow) {
        if (name == null || name.isEmpty() || secretNow == null) { role = ""; secret = null; return; }
        String n = name.toLowerCase(java.util.Locale.ROOT);
        if (n.equals(role) && secret != null && step >= stepNow) return;
        role = n; secret = secretNow.clone(); step = stepNow; protection = PROTECTIONS[0];
    }
    /** The Role's RAMs, host:port each: only a session to one of them is under the Role's frame. null: every session
     *  of this process (a program whose only RAM is its Role's). An app that also reaches RAMs that are not its Role's
     *  (a team's RAM on its lead's phone) names the Role's here, each time it is told where they are. */
    private static java.util.Set<String> rams = null;
    public static synchronized void rams(java.util.Collection<String> hostPorts) { rams = hostPorts == null ? null : new java.util.HashSet<String>(hostPorts); }
    // [A_ROLES_PORT_RIDES_THE_WIRE_V1] (John W. Fawcett, 6 Dec 2026: "Devices attached to the network serving a role do not
    // need special credentials to access the role." "Each RAM client is a library on the client machines. Its job is to
    // make the connection to the RAM manager it is using. That happens on both sides of the wire, but the wire itself
    // is set up between the proxy and daemon.") A RAM session is a plain connection to the RAM manager's address and
    // port. The node the device is attached to is its gateway: it traps the connection and carries it on the wire
    // under the Role's protocol, cipher and key. No session is framed by this end. (4 to 6 Dec 2026 a session to a
    // Role's RAM was framed and sealed here with the Role's secret, on a socket of its own to the manager.)
    public static synchronized boolean named(String host, int port) { return false; }
    public static synchronized boolean named() { return !role.isEmpty(); }
    public static synchronized long learned() { return learned; }
    /** what this process holds for its Role, in words, with no secret, key or number */
    public static synchronized String held() { return role.isEmpty() ? "no Role named: its RAM sessions are plain" : "'" + role + "', sealed with " + protection; }


    static byte[] hmac384(byte[] key, String text) throws IOException {
        try { Mac m = Mac.getInstance("HmacSHA384"); m.init(new SecretKeySpec(key, "HmacSHA384")); return m.doFinal(text.getBytes(StandardCharsets.UTF_8)); }
        catch (GeneralSecurityException e) { throw new IOException("this machine cannot compute HMAC-SHA384: " + e.getMessage()); }
    }
    static byte[] keyFor(byte[] sec, String r) throws IOException { return Arrays.copyOf(hmac384(sec, "frognet channel key\n" + r), 32); }
    static byte[] connectionKey(byte[] roleKey, byte[] openerSaid, byte[] answererSaid, boolean fromOpener) throws IOException {
        try {
            Mac m = Mac.getInstance("HmacSHA384"); m.init(new SecretKeySpec(roleKey, "HmacSHA384"));
            m.update("frognet connection key\n".getBytes(StandardCharsets.UTF_8)); m.update(openerSaid); m.update(answererSaid);
            return Arrays.copyOf(m.doFinal((fromOpener ? "opener" : "answerer").getBytes(StandardCharsets.UTF_8)), 32);
        } catch (GeneralSecurityException e) { throw new IOException("this machine cannot compute HMAC-SHA384: " + e.getMessage()); }
    }
    static byte[] nextSecret(byte[] sec, String r, long st) throws IOException { return hmac384(sec, "next\n" + r + "\n" + st); }

    private static Cipher cipher(String name, int mode, byte[] key, byte[] nonce) throws GeneralSecurityException {
        Cipher c;
        if ("aes-256-gcm".equals(name)) { c = Cipher.getInstance("AES/GCM/NoPadding"); c.init(mode, new SecretKeySpec(key, "AES"), new GCMParameterSpec(TAG * 8, nonce)); }
        else { c = Cipher.getInstance("ChaCha20-Poly1305"); c.init(mode, new SecretKeySpec(key, "ChaCha20"), new IvParameterSpec(nonce)); }
        c.updateAAD(NO_AAD);
        return c;
    }
    /** null: it does not open under this key and cipher (or this machine has no such cipher) */
    private static byte[] open(String name, byte[] key, byte[] body) {
        try { return cipher(name, Cipher.DECRYPT_MODE, key, Arrays.copyOfRange(body, 1, 13)).doFinal(body, 13, body.length - 13); }
        catch (GeneralSecurityException e) { return null; }
    }

    private static void varint(ByteArrayOutputStream out, long z) { while (z >= 0x80) { out.write((int) (0x80 | (z & 0x7f))); z >>>= 7; } out.write((int) z); }

    static Conn under(Socket s) throws IOException { return new Conn(s); }

    /** one connection under the frame: out() is written a message at a time, in() gives the far end's bytes in order */
    static final class Conn {
        private final Socket sock;
        private final InputStream rawIn;
        private final OutputStream rawOut;
        private final String r;
        // the writer's
        private final byte[] key; private final String prot;
        private final byte[] nonceHead = new byte[8]; private int nonceN = 0;
        private boolean named = false; private long count = 0; private int lastOut = -1;
        // the reader's
        private byte[] inKey, inSecret; private long inStep; private String inProt;
        private int lastIn = -1; private final java.util.HashMap<Integer, Long> countIn = new java.util.HashMap<Integer, Long>();
        private byte[] lastNonceHead; private long lastNonceN = -1;
        private byte[] ready = new byte[0]; private int at = 0;
        private final byte[] ours = new byte[32], theirs;   // [A_KEY_IS_ONE_CONNECTIONS_V1] the two ends' openings

        Conn(Socket s) throws IOException {
            sock = s; rawIn = s.getInputStream(); rawOut = s.getOutputStream();
            synchronized (RoleFrame.class) {
                if (role.isEmpty()) throw new IOException("no Role is named for this process's RAM sessions");
                r = role; inSecret = secret.clone(); inStep = step; inProt = prot = protection;
            }
            RANDOM.nextBytes(nonceHead); RANDOM.nextBytes(ours);
            byte[] opening = new byte[34]; opening[0] = 33; opening[1] = 2; System.arraycopy(ours, 0, opening, 2, 32);
            rawOut.write(opening); rawOut.flush();
            byte[] first = readBody();
            if (first == null || first.length != 33 || first[0] != 2 || Arrays.equals(Arrays.copyOfRange(first, 1, 33), ours))
                throw new IOException("the RAM host did not open this connection" + (first == null ? "" : ": it is on a build before channel-frame-v22, or it is not the RAM host"));
            theirs = Arrays.copyOfRange(first, 1, 33);
            key = connectionKey(keyFor(inSecret, r), ours, theirs, true); inKey = connectionKey(keyFor(inSecret, r), ours, theirs, false);
        }

        // ---- the writer
        private byte[] frame(long counter, boolean reply, byte[] head, byte[] data) throws IOException {
            ByteArrayOutputStream inner = new ByteArrayOutputStream(data.length + head.length + 4);
            final boolean same = lastOut == 0;
            long x = 0;
            if (counter != 0) { long d = counter - count - 1; x = 1 + (d >= 0 ? d << 1 : ((-d) << 1) - 1); count = counter; }
            varint(inner, (x << 2) | (reply ? 2 : 0) | (same ? 1 : 0));
            if (!same) inner.write(0);
            lastOut = 0;
            inner.write(head, 0, head.length); inner.write(data, 0, data.length);
            if (++nonceN == 0) { RANDOM.nextBytes(nonceHead); nonceN = 1; }
            byte[] nonce = Arrays.copyOf(nonceHead, 12);
            nonce[8] = (byte) (nonceN >>> 24); nonce[9] = (byte) (nonceN >>> 16); nonce[10] = (byte) (nonceN >>> 8); nonce[11] = (byte) nonceN;
            byte[] sealed;
            try { sealed = cipher(prot, Cipher.ENCRYPT_MODE, key, nonce).doFinal(inner.toByteArray()); }
            catch (GeneralSecurityException e) { throw new IOException("this machine cannot seal with " + prot + ": " + e.getMessage()); }
            ByteArrayOutputStream f = new ByteArrayOutputStream(sealed.length + 20);
            varint(f, 13 + sealed.length); f.write(1); f.write(nonce, 0, 12); f.write(sealed, 0, sealed.length);
            return f.toByteArray();
        }
        private synchronized void send(byte[] m, int off, int len) throws IOException {
            if (len == 0) return;
            ByteArrayOutputStream unit = new ByteArrayOutputStream(len + 80);
            if (!named) { byte[] n = frame(0, false, new byte[0], r.getBytes(StandardCharsets.UTF_8)); unit.write(n, 0, n.length); named = true; }
            byte[] f = frame(count + 1, false, TCP, Arrays.copyOfRange(m, off, off + len));
            unit.write(f, 0, f.length);
            rawOut.write(unit.toByteArray()); rawOut.flush();
        }
        OutputStream out() {
            return new OutputStream() {
                @Override public void write(int b) throws IOException { send(new byte[] {(byte) b}, 0, 1); }
                @Override public void write(byte[] b, int off, int len) throws IOException { send(b, off, len); }
            };
        }

        // ---- the reader
        private byte[] readBody() throws IOException {
            long n = 0; int shift = 0;
            for (;;) {
                int b = rawIn.read();
                if (b < 0) return null;
                n |= (long) (b & 0x7f) << shift; shift += 7;
                if ((b & 0x80) == 0) break;
                if (shift > 70) throw new IOException("a number from the RAM host does not end: it does not speak the Role's frame");
            }
            if (n < 1 || n > MAX_FRAME) throw new IOException("a frame from the RAM host gives its length as " + n + ": it does not speak the Role's frame");
            byte[] body = new byte[(int) n]; int got = 0;
            while (got < body.length) { int k = rawIn.read(body, got, body.length - got); if (k < 0) return null; got += k; }
            return body;
        }
        /** the frame's data, opened; where the Role is, if this frame showed it to be further on, is taken */
        private byte[] opened(byte[] body) throws IOException {
            if (body[0] != 1) throw new IOException("the RAM host sent a frame that is not sealed: refused");
            if (body.length < 13 + TAG) throw new IOException("a sealed frame from the RAM host is " + body.length + " bytes");
            byte[] inner = open(inProt, inKey, body);
            if (inner == null) {
                byte[] sec = inSecret;
                for (int a = 0; a <= MAX_STEPS_AHEAD && inner == null; a++) {
                    if (a > 0) sec = nextSecret(sec, r, inStep + a);
                    byte[] k = connectionKey(keyFor(sec, r), ours, theirs, false);
                    for (String p : PROTECTIONS) {
                        inner = open(p, k, body);
                        if (inner == null) continue;
                        inKey = k; inSecret = sec; inStep += a; inProt = p;
                        synchronized (RoleFrame.class) {
                            if (r.equals(role) && (inStep > step || (inStep == step && !p.equals(protection)))) { secret = sec.clone(); step = inStep; protection = p; learned++; }
                        }
                        break;
                    }
                }
            }
            if (inner == null) throw new IOException("a sealed frame from the RAM host opens under no key made from this Role's secret, nor under any of the "
                    + MAX_STEPS_AHEAD + " steps after it: the password typed here is not the one this Role's machines were given, or the Role's key has moved further than that");
            byte[] head = Arrays.copyOfRange(body, 1, 9);
            long n = ((body[9] & 0xFFL) << 24) | ((body[10] & 0xFFL) << 16) | ((body[11] & 0xFFL) << 8) | (body[12] & 0xFFL);
            if (lastNonceHead != null && Arrays.equals(lastNonceHead, head) && n <= lastNonceN) throw new IOException("a sealed frame from the RAM host was already taken on this connection: refused");
            lastNonceHead = head; lastNonceN = n;
            return inner;
        }
        /** the next message's bytes (never empty), or null: the connection ended */
        private byte[] message() throws IOException {
            for (;;) {
                byte[] body = readBody();
                if (body == null) return null;
                byte[] inner = opened(body);
                int i = 0; long z = 0; int shift = 0;
                for (;;) {
                    if (i >= inner.length || shift > 70) throw new IOException("a frame from the RAM host does not say which message it is");
                    int b = inner[i++] & 0xFF; z |= (long) (b & 0x7f) << shift; shift += 7;
                    if ((b & 0x80) == 0) break;
                }
                int stream = lastIn;
                if ((z & 1) == 0) { if (i >= inner.length) throw new IOException("a frame from the RAM host does not say which sequence it is on"); stream = inner[i++] & 0xFF; }
                lastIn = stream;
                long x = z >>> 2, counter = 0;
                if (x != 0) {
                    x -= 1;
                    Long was = countIn.get(stream);
                    counter = (was == null ? 0 : was) + 1 + ((x & 1) != 0 ? -((x + 1) >> 1) : (x >> 1));
                    countIn.put(stream, counter);
                }
                final boolean reply = (z & 2) != 0;
                final int n = inner.length - i;
                if (counter == 0 && reply) {                               // a call
                    if (n >= 4 && same(inner, i, HRE))
                        throw new Here("the RAM host could not open what this end sent, said where the Role is, and ended the connection");
                    if (n == 4 && (same(inner, i, SWE) || same(inner, i, SWP))) continue;   // what follows is the new way: the next frame shows it
                    continue;                                              // (a call of an earlier build of the frame: nothing is done with it)
                }
                if (counter == 0) {                                        // the far end names its sequence: this Role's
                    if (!new String(inner, i, n, StandardCharsets.UTF_8).equals(r)) throw new IOException("the RAM host named another Role on this connection: refused");
                    continue;
                }
                if (n < 4 || !same(inner, i, TCP)) throw new IOException("data from the RAM host begins with a protocol's word a RAM connection does not carry: refused");
                if (n == 4) continue;
                return Arrays.copyOfRange(inner, i + 4, inner.length);
            }
        }
        private static boolean same(byte[] a, int at, byte[] w) { for (int k = 0; k < w.length; k++) if (a[at + k] != w[k]) return false; return true; }
        InputStream in() {
            return new InputStream() {
                @Override public int read() throws IOException { byte[] one = new byte[1]; return read(one, 0, 1) < 0 ? -1 : one[0] & 0xFF; }
                @Override public int read(byte[] b, int off, int len) throws IOException {
                    if (len == 0) return 0;
                    while (at >= ready.length) { byte[] m = message(); if (m == null) return -1; ready = m; at = 0; }
                    int k = Math.min(len, ready.length - at);
                    System.arraycopy(ready, at, b, off, k); at += k;
                    return k;
                }
            };
        }
        Socket socket() { return sock; }
    }
}
