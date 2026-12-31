// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package net.frognet.communicator.core;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import javax.crypto.Cipher;
import javax.crypto.Mac;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.IvParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * [THE_FRAME_IS_A_LIBRARY_V1] The protocol layer's frame, for the phone: ribbit/cpp/src/channel_frame.cpp in Java, rule for
 * rule and byte for byte (library build channel-frame-cpp-v18, the frame of core/channel_frame.py v22). The names in
 * brackets are that file's. A Codec is one end of one connection and touches no socket: the plane hands it a message and
 * gets the bytes to put on the connection, hands it the bytes that arrived and gets the messages.
 *
 *     first, each way     [33] [2] [32 random bytes: this end's opening]
 *     on the connection   [length] [0: plain, 1: sealed] [12 bytes, when sealed] [the frame, sealed or not]
 *     the frame, opened   [which message] [the protocol's word, 4 bytes] [what that protocol packed]
 *
 * [A_KEY_IS_ONE_CONNECTIONS_V1] The key is computed, never stored and never sent, and is one connection's in one direction:
 * from the Role's secret at its step, the Role's name, the two ends' openings and which end is sending (connectionKey).
 * (v2 of this file was the frame of v13 to v15: it could not speak to a library of v16 or later.)
 *
 * Threads, as in the C++: pack(), next() and undo() are the writer's, feed() is the reader's, setting() is anyone's.
 * The only guarded things are this end's copy of the settings and what the reader hands the writer.
 *
 * Java only: javax.crypto has AES-GCM, HMAC-SHA384 and (Android 9 / API 28 and later) ChaCha20-Poly1305.
 */
public final class ChannelFrame {
    public static final String BUILD = "channel-frame-java-v3-20261230a (the frame of channel-frame-cpp-v18-20261230a)";
    public static final String DEFAULT_PROTECTION = "aes-256-gcm";
    public static final int MAX_FRAME = 64 << 20, STREAMS = 256, TAG = 16,
            MAX_STEPS_AHEAD = 100;   // John, 28 Nov 2026: "If we go too many generations (100?), it fails and must be reset by hand"

    /** The connection cannot go on; the reason is the message. */
    public static class Gone extends Exception { public Gone(String m) { super(m); } }
    /** This device cannot make the key or the check: no secret, no sender's ID, an algorithm it does not have. */
    public static final class DoesNotOpen extends Gone { public DoesNotOpen(String m) { super(m); } }

    public static final class Setting {
        public String driver = "tcp";
        public long number = 0;                       // 0: not sealed
        public String protection = DEFAULT_PROTECTION;
        public long step = -1;                        // the step of the Role's own secret; -1: the setting names none
        public Setting() { }
        public Setting(String driver, long number, String protection, long step) {
            this.driver = driver; this.number = number; this.protection = protection; this.step = step;
        }
    }

    public static final class Message { public String role; public int sequence; public long counter; public boolean reply; public byte[] data; }

    public interface Say { void say(String text); }

    private static final String SWITCH_PROTOCOL = "SWP\u0001", SWITCH_ENCRYPTION = "SWE\u0001", HERE = "HRE\u0001",
            REJECTED = "REJ\u0001", AGAIN = "AGN\u0001", RECEIVED = "RCV\u0001";
    private static final String DEFAULT_SECRET = "default", STEPPED = "FROGNET ROLE SECRET AT STEP ";
    private static final int NAMED = 0, CHANGED = 1, SAY_HERE = 2;
    private static final Object FILES = new Object();          // reading a secret's step and replacing its file is one act

    private ChannelFrame() { }

    // ------------------------------------------------------------------------------------------------ small things
    static String lower(String s) {
        StringBuilder b = new StringBuilder(s.length());
        for (int i = 0; i < s.length(); i++) { char c = s.charAt(i); b.append(c >= 'A' && c <= 'Z' ? (char) (c + 32) : c); }
        return b.toString();
    }
    private static byte[] latin(String s) { return s.getBytes(StandardCharsets.ISO_8859_1); }
    private static byte[] utf8(String s) { return s.getBytes(StandardCharsets.UTF_8); }
    static String hex(byte[] p, int n) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < n; i++) { b.append("0123456789abcdef".charAt((p[i] >> 4) & 15)); b.append("0123456789abcdef".charAt(p[i] & 15)); }
        return b.toString();
    }
    private static void varint(ByteArrayOutputStream out, long z) {
        while ((z & ~0x7fL) != 0) { out.write((int) (0x80 | (z & 0x7f))); z >>>= 7; }
        out.write((int) z);
    }
    private static long packetId(long counter, int stream, boolean reply) { return (counter << 9) | ((long) stream << 1) | (reply ? 1 : 0); }
    private static String word(byte[] d) { return d.length < 4 ? "" : new String(d, 0, 4, StandardCharsets.ISO_8859_1); }

    static byte[] hmac(String algorithm, byte[] key, String text) throws DoesNotOpen {
        try {
            Mac m = Mac.getInstance(algorithm);
            m.init(new SecretKeySpec(key, algorithm));
            return m.doFinal(utf8(text));
        } catch (GeneralSecurityException e) {
            throw new DoesNotOpen("this device refused an HMAC (" + algorithm + "): " + e.getMessage());
        } catch (IllegalArgumentException e) {
            throw new DoesNotOpen("this device refused an HMAC (" + algorithm + "): " + e.getMessage());
        }
    }

    // ------------------------------------------------------------------------------------------------ the algorithms
    public static boolean protectionKnown(String name) { return "aes-256-gcm".equals(name) || "chacha20-poly1305".equals(name); }

    private static Cipher cipher(String protection, int mode, byte[] key, byte[] nonce, byte[] aad) throws GeneralSecurityException {
        Cipher c;
        if ("aes-256-gcm".equals(protection)) {
            c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(mode, new SecretKeySpec(key, "AES"), new GCMParameterSpec(TAG * 8, nonce));
        } else {
            c = Cipher.getInstance("ChaCha20-Poly1305");
            c.init(mode, new SecretKeySpec(key, "ChaCha20"), new IvParameterSpec(nonce));
        }
        c.updateAAD(aad);
        return c;
    }

    /** True when this device can seal with the algorithm (ChaCha20-Poly1305 needs Android 9 or later). */
    public static boolean protectionWorks(String name) {
        if (!protectionKnown(name)) return false;
        try { cipher(name, Cipher.ENCRYPT_MODE, new byte[32], new byte[12], new byte[8]); return true; }
        catch (GeneralSecurityException e) { return false; }
    }

    // ------------------------------------------------------------------------------------- the protocols under the frame
    private static final int PREFIX = 24, SPAN = 4096;        // core/chorus.py, core/openqasm.py
    private static final Map<String, String> WORD_OF = new HashMap<String, String>(), NAME_OF = new HashMap<String, String>();
    static {
        WORD_OF.put("tcp", "TCP\u0001"); WORD_OF.put("chorus", "CHO\u0003"); WORD_OF.put("openqasm", "OQ3\u0002");
        for (Map.Entry<String, String> e : WORD_OF.entrySet()) NAME_OF.put(e.getValue(), e.getKey());
    }
    public static boolean driverKnown(String name) { return WORD_OF.containsKey(name); }

    private static byte[] packBy(String name, Map<String, byte[]> st, byte[] m) {
        if (name.equals("tcp")) return m;
        ByteArrayOutputStream out = new ByteArrayOutputStream(m.length + 8);
        if (name.equals("chorus")) {                           // a message's first PREFIX bytes as a difference against the one before
            byte[] was = st.get("first");
            if (was == null) { was = new byte[PREFIX]; st.put("first", was); }
            int k = Math.min(PREFIX, m.length), nb = (k + 7) / 8;
            byte[] head = new byte[1 + nb]; head[0] = (byte) k;
            ByteArrayOutputStream diff = new ByteArrayOutputStream();
            for (int i = 0; i < k; i++) if (m[i] != was[i]) { head[1 + i / 8] |= (byte) (1 << (i % 8)); diff.write(m[i]); }
            System.arraycopy(m, 0, was, 0, k);
            out.write(head, 0, head.length);
            out.write(diff.toByteArray(), 0, diff.size());
            out.write(m, k, m.length - k);
            return out.toByteArray();
        }
        byte[] was = st.get("was");                            // openqasm: the whole message, up to SPAN bytes, as a difference
        if (was == null) was = new byte[0];
        int n = Math.min(Math.min(m.length, was.length), SPAN), i = 0;
        varint(out, n);
        while (i < n) {
            int j = i;
            while (j < n && m[j] == was[j]) j++;
            varint(out, j - i);
            if (j >= n) break;
            int k = j;
            while (k < n && !(k + 3 <= n && m[k] == was[k] && m[k + 1] == was[k + 1] && m[k + 2] == was[k + 2])) k++;
            varint(out, k - j);
            out.write(m, j, k - j);
            i = k;
        }
        out.write(m, n, m.length - n);
        st.put("was", Arrays.copyOf(m, Math.min(m.length, SPAN)));
        return out.toByteArray();
    }

    private static long takeNumber(byte[] d, int[] p, int end, long pid, String whose) throws Gone {
        long z = 0; int shift = 0;
        for (;;) {
            if (p[0] >= end || shift > 35) throw new Gone("packet " + pid + " opened to something that is not " + whose);
            int c = d[p[0]++] & 0xff; z |= (long) (c & 0x7f) << shift; shift += 7;
            if ((c & 0x80) == 0) return z;
        }
    }

    private static byte[] unpackBy(String name, Map<String, byte[]> st, long pid, byte[] d, int off) throws Gone {
        int n = d.length - off;
        if (name.equals("tcp")) return Arrays.copyOfRange(d, off, d.length);
        if (name.equals("chorus")) {
            byte[] was = st.get("first");
            if (was == null) { was = new byte[PREFIX]; st.put("first", was); }
            int k = n > 0 ? d[off] & 0xff : PREFIX + 1, nb = (k + 7) / 8, ones = 0;
            if (k <= PREFIX && n >= 1 + nb) for (int i = 0; i < k; i++) ones += (d[off + 1 + i / 8] >> (i % 8)) & 1;
            if (k > PREFIX || n < 1 + nb + ones) throw new Gone("packet " + pid + " opened to something that is not chorus's");
            int at = off + 1 + nb;
            byte[] first = Arrays.copyOf(was, k);
            for (int i = 0; i < k; i++) if (((d[off + 1 + i / 8] >> (i % 8)) & 1) != 0) first[i] = d[at++];
            System.arraycopy(first, 0, was, 0, k);
            byte[] out = new byte[k + (d.length - at)];
            System.arraycopy(first, 0, out, 0, k);
            System.arraycopy(d, at, out, k, d.length - at);
            return out;
        }
        byte[] was = st.get("was");
        if (was == null) was = new byte[0];
        int[] p = {off};
        long m = takeNumber(d, p, d.length, pid, "OpenQASM's");
        if (m > Math.min(was.length, SPAN)) throw new Gone("packet " + pid + " is a difference against " + m + " bytes and this end holds " + was.length);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        while (out.size() < m) {
            long same = takeNumber(d, p, d.length, pid, "OpenQASM's");
            int from = out.size(), to = (int) Math.min((long) was.length, from + same);
            if (to > from) out.write(was, from, to - from);
            if (out.size() >= m) break;
            long k = takeNumber(d, p, d.length, pid, "OpenQASM's");
            int take = (int) Math.min(k, (long) (d.length - p[0]));
            out.write(d, p[0], take); p[0] += take;
            if (same == 0 && k == 0) break;                    // nothing moved: the difference does not come to m
        }
        if (out.size() != m) throw new Gone("packet " + pid + ": its difference does not come to the " + m + " bytes it says");
        out.write(d, p[0], d.length - p[0]);
        byte[] whole = out.toByteArray();
        st.put("was", Arrays.copyOf(whole, Math.min(whole.length, SPAN)));
        return whole;
    }

    // ---------------------------------------------------------------------------------------- secrets, keys, checks
    public static final class Secret { public byte[] value; public long step; public boolean own; }

    // [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] core/channel_frame.py v15 and channel_frame.cpp v8, the same bytes. John, 28 Nov
    // 2026: "the item reads the value from sealed memory, but it is its own sealed memory, not somebody else. That will
    // only decode with the key it has and no other. It can then use that to advance." "nobody but the node needs to
    // know the encoded secret." "It is some random string or a guid or whatever."
    //     [dir]/[Role]                 "FROGNET SECRET ENCODED 1 [step]\n" [12 bytes] [the secret, sealed: aes-256-gcm]
    //     [dir]/../channel_node_value  this device's random value, 64 hex characters, in the app's private storage
    // A secret that arrives plain (kept by a build before this one) is encoded where it lies at its first read.
    private static final String ENCODED = "FROGNET SECRET ENCODED 1 ", NODE_VALUE = "channel_node_value";
    private static final SecureRandom STORE_RANDOM = new SecureRandom();

    /** This device's own random value, made the first time it is needed. With FILES held. */
    private static byte[] nodeValue(String dir) throws DoesNotOpen {
        File parent = new File(dir).getAbsoluteFile().getParentFile();
        File path = new File(parent == null ? new File(".") : parent, NODE_VALUE);
        try {
            if (path.isFile()) {
                byte[] v = new String(readFile(path), StandardCharsets.ISO_8859_1).trim().getBytes(StandardCharsets.ISO_8859_1);
                if (v.length >= 32) return v;
                throw new DoesNotOpen("this device's own value for its stored secrets, " + path + ", is " + v.length + " bytes: it is damaged. The secrets stored with it cannot be read; take them again from the FrogNet QR code");
            }
            byte[] r = new byte[32]; STORE_RANDOM.nextBytes(r);
            byte[] text = latin(hex(r, r.length) + "\n");
            FileOutputStream f = new FileOutputStream(path);
            try { f.write(text); f.getFD().sync(); } finally { f.close(); }
            path.setReadable(false, false); path.setReadable(true, true); path.setWritable(false, false); path.setWritable(true, true);
            return latin(hex(r, r.length));
        } catch (IOException e) {
            throw new DoesNotOpen("this device's own value for its stored secrets cannot be made or read at " + path + ": " + e.getMessage());
        }
    }

    private static byte[] storeKey(String dir, String name, long step) throws DoesNotOpen {
        Mac m;
        try { m = Mac.getInstance("HmacSHA384"); m.init(new SecretKeySpec(nodeValue(dir), "HmacSHA384")); }
        catch (GeneralSecurityException e) { throw new DoesNotOpen("this device cannot compute HmacSHA384: " + e.getMessage()); }
        return Arrays.copyOf(m.doFinal(utf8("frognet secret store\n" + name + "\n" + step)), 32);
    }

    private static byte[] encoded(String dir, String name, long step, byte[] secret) throws Gone {
        byte[] nonce = new byte[12]; STORE_RANDOM.nextBytes(nonce);
        try {
            byte[] sealed = cipher("aes-256-gcm", Cipher.ENCRYPT_MODE, storeKey(dir, name, step), nonce, new byte[8]).doFinal(secret);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] head = latin(ENCODED + step + "\n");
            out.write(head, 0, head.length); out.write(nonce, 0, 12); out.write(sealed, 0, sealed.length);
            return out.toByteArray();
        } catch (GeneralSecurityException e) { throw new Gone("this device could not encode the secret '" + name + "' to store it: " + e.getMessage()); }
    }

    /** Writes [dir]/[name] encoded, whole, and overwrites the bytes of the file it replaces. With FILES held. */
    private static void store(String dir, String name, long step, byte[] secret, String suffix) throws Gone {
        File path = new File(dir, name), tmp = new File(dir, name + suffix);
        RandomAccessFile old = null;
        try {
            long size = 0;
            if (path.isFile()) { old = new RandomAccessFile(path, "rw"); size = old.length(); }
            FileOutputStream f = new FileOutputStream(tmp);
            try { f.write(encoded(dir, name, step, secret)); f.getFD().sync(); } finally { f.close(); }
            if (!tmp.renameTo(path)) throw new Gone("the secret '" + name + "' could not be written");
            if (old != null) { old.seek(0); old.write(new byte[(int) size]); old.getFD().sync(); }
        } catch (IOException e) {
            throw new Gone("the secret '" + name + "' could not be written: " + e.getMessage());
        } finally {
            if (old != null) try { old.close(); } catch (IOException ignored) { }
        }
    }

    private static byte[] readFile(File f) throws IOException {
        RandomAccessFile r = new RandomAccessFile(f, "r");
        try { byte[] b = new byte[(int) r.length()]; r.readFully(b); return b; } finally { r.close(); }
    }

    /** The Role's secret as its file is: [dir]/[role]. [A_ROLE_READS_ITS_OWN_SECRET_AND_NO_OTHER_V1] (v16) No Role falls back
     *  to another file; "default" is the secret of traffic that belongs to no Role. */
    public static Secret readSecret(String role, String dir) throws DoesNotOpen {
        synchronized (FILES) {
            final boolean own = true;
            File path = new File(dir, role.isEmpty() ? DEFAULT_SECRET : role);
            byte[] raw;
            try { raw = readFile(path); }
            catch (IOException e) {
                throw new DoesNotOpen("this device holds no secret for '" + role + "' (" + path + "): it does not carry that Role's sealed traffic");
            }
            Secret s = new Secret(); s.own = own;
            String name = role.isEmpty() ? DEFAULT_SECRET : role;
            byte[] enc = latin(ENCODED);
            if (raw.length >= enc.length && Arrays.equals(Arrays.copyOf(raw, enc.length), enc)) {   // [A_NODE_STORES_ITS_SECRETS_ENCODED_V1]
                int nl = enc.length;
                while (nl < raw.length && raw[nl] != '\n') nl++;
                long at;
                try { at = Long.parseLong(new String(raw, enc.length, nl - enc.length, StandardCharsets.ISO_8859_1)); }
                catch (NumberFormatException e) { throw new DoesNotOpen("the stored secret for '" + name + "' in " + path + " does not say its step"); }
                if (raw.length < nl + 1 + 12 + TAG) throw new DoesNotOpen("the stored secret for '" + name + "' in " + path + " is cut short");
                try {
                    s.value = cipher("aes-256-gcm", Cipher.DECRYPT_MODE, storeKey(dir, name, at), Arrays.copyOfRange(raw, nl + 1, nl + 13), new byte[8])
                                  .doFinal(raw, nl + 13, raw.length - nl - 13);
                } catch (GeneralSecurityException e) {
                    throw new DoesNotOpen("the stored secret for '" + name + "' in " + path + " does not decode with this device's own value: it was encoded on another "
                                          + "device, or this device's value has been replaced. It is not a secret this device holds: take it again from the FrogNet QR code");
                }
                if (s.value.length < 32) throw new DoesNotOpen("the secret for '" + role + "' in " + path + " is " + s.value.length + " bytes; a secret is at least 32");
                s.step = own ? at : 0;
                return s;
            }
            byte[] head = latin(STEPPED);
            if (own && raw.length >= head.length && Arrays.equals(Arrays.copyOf(raw, head.length), head)) {
                int nl = head.length;
                while (nl < raw.length && raw[nl] != '\n') nl++;
                String line = new String(raw, head.length, nl - head.length, StandardCharsets.ISO_8859_1);
                try { if (line.isEmpty() || line.charAt(0) == '+') throw new NumberFormatException(); s.step = Long.parseLong(line); }
                catch (NumberFormatException e) { throw new DoesNotOpen("the secret for '" + role + "' in " + path + " does not say its step"); }
                raw = nl >= raw.length ? new byte[0] : Arrays.copyOfRange(raw, nl + 1, raw.length);
            }
            if (raw.length < 32) throw new DoesNotOpen("the secret for '" + role + "' in " + path + " is " + raw.length + " bytes; a secret is at least 32");
            s.value = raw;
            // it arrived plain: stored encoded from here on, and its plain bytes overwritten
            try { store(dir, name, s.step, s.value, ".encoded"); } catch (Gone ignored) { }
            return s;
        }
    }

    /** [A_SECRET_IS_SHOWN_TO_BE_SCANNED_V1] Keeps a secret this device was shown (a QR code on a machine that holds it) as
     *  that machine keeps it: [dir]/default, the bytes; or [dir]/[role], the Role's own, with the step it is at. */
    public static void placeSecret(String name, byte[] value, long step, String dir) throws Gone {
        if (name == null || !name.matches("[a-z0-9][a-z0-9_.-]{0,63}")) throw new Gone("'" + name + "' is not the name of a secret");
        if (value == null || value.length < 32 || value.length > 65536) throw new Gone("a secret is 32 bytes to 64 KiB; this one is " + (value == null ? 0 : value.length));
        if (step < 0) throw new Gone("a secret's step is 0 or more");
        byte[] enc = latin(ENCODED);
        if (value.length >= enc.length && Arrays.equals(Arrays.copyOf(value, enc.length), enc))
            throw new Gone("that is a machine's stored copy of the secret '" + name + "', which only that machine can read. Take the secret from the FrogNet QR code that machine shows");
        synchronized (FILES) {
            new File(dir).mkdirs();
            store(dir, name, step, value, ".new");                 // [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] encoded on receipt
        }
    }

    /** [THE_PHONE_IS_RESET_V1] Every secret this device holds is written over and removed. Returns how many. */
    public static int forgetSecrets(String dir) {
        synchronized (FILES) {
            File[] all = new File(dir).listFiles();
            int n = 0;
            if (all != null) for (File f : all) {
                if (!f.isFile()) continue;
                try { RandomAccessFile r = new RandomAccessFile(f, "rw"); try { r.write(new byte[(int) r.length()]); r.getFD().sync(); } finally { r.close(); } }
                catch (IOException ignored) { }
                if (f.delete()) n++;
            }
            return n;
        }
    }

    /** The Roles this device holds a secret for: the names of the files in its secrets directory. */
    static List<String> rolesHeld(String dir) {
        List<String> held = new ArrayList<String>();
        String[] all = new File(dir).list();
        if (all != null) for (String n : all) if (!n.startsWith(".") && !n.contains(".encoded") && !n.endsWith(".new") && !n.endsWith(".next")) held.add(n.equals(DEFAULT_SECRET) ? "" : n);
        java.util.Collections.sort(held);
        return held;
    }

    public static byte[] nextSecret(byte[] secret, String role, long step) throws DoesNotOpen {
        return hmac("HmacSHA384", secret, "next\n" + role + "\n" + step);
    }

    /** The Role's secret at a step, worked out in memory. step -1: as the file is. */
    public static Secret secretAt(String role, long step, String dir) throws DoesNotOpen {
        Secret s = readSecret(role, dir);
        if (!s.own || step < 0) return s;
        if (step < s.step) throw new DoesNotOpen("step " + step + " is lower than the step this device's secret for '" + role + "' is at (" + s.step + ")");
        byte[] v = s.value;
        for (long k = s.step + 1; k <= step; k++) v = nextSecret(v, role, k);
        Secret r = new Secret(); r.value = v; r.step = s.step; r.own = true;
        return r;
    }

    /** [A_ROLES_OWN_SECRET_MOVES_FORWARD_V1] Replaces the Role's own secret file with the secret at `step` and erases the old one. */
    public static boolean keepSecret(String role, byte[] secret, long step, String dir) throws Gone {
        synchronized (FILES) {
            if (readSecret(role, dir).step >= step) return false;
            store(dir, role, step, secret, ".next");               // encoded; the secret it replaced is overwritten
            return true;
        }
    }

    /** [THE_KEY_IS_THE_ROLES_SECRET_V1] The Role's own key at its secret's step. Nothing is sealed under it: a connection's
     *  keys are made from it (connectionKey). The first 32 of HMAC-SHA384's 48 bytes. */
    public static byte[] keyFor(byte[] secret, String role) throws DoesNotOpen {
        return Arrays.copyOf(hmac("HmacSHA384", secret, "frognet channel key\n" + role), 32);
    }

    /** [A_KEY_IS_ONE_CONNECTIONS_V1] What a frame is sealed under: one connection's key, in one direction, made from the
     *  Role's own key, the two ends' openings and which end is sending (channel_frame.cpp connection_key). */
    public static byte[] connectionKey(byte[] roleKey, byte[] openerSaid, byte[] answererSaid, boolean fromOpener) throws DoesNotOpen {
        try {
            Mac m = Mac.getInstance("HmacSHA384");
            m.init(new SecretKeySpec(roleKey, "HmacSHA384"));
            m.update(utf8("frognet connection key\n")); m.update(openerSaid); m.update(answererSaid);
            return Arrays.copyOf(m.doFinal(utf8(fromOpener ? "opener" : "answerer")), 32);
        } catch (GeneralSecurityException e) { throw new DoesNotOpen("this device refused an HMAC: " + e.getMessage()); }
    }

    /** What a screen or a log may show of a secret: 8 characters. */
    public static String secretFingerprint(byte[] secret) throws DoesNotOpen {
        return hex(hmac("HmacSHA256", secret, "frognet channel secret fingerprint"), 4);
    }

    /** The text a setting's check is made over: the Role's name, then each other field as name=value, sorted by name. */
    public static String checkText(String role, Map<String, String> fields) {
        StringBuilder t = new StringBuilder(lower(role));
        for (Map.Entry<String, String> e : new TreeMap<String, String>(fields).entrySet())
            if (!e.getKey().equals("check") && !e.getKey().equals("ts")) t.append('\n').append(e.getKey()).append('=').append(e.getValue());
        return t.toString();
    }

    public static String checkOf(byte[] secret, String role, Map<String, String> fields) throws DoesNotOpen {
        byte[] h = hmac("HmacSHA384", secret, checkText(role, fields));
        return hex(h, h.length);
    }

    public static final class Taken { public boolean taken, moved; public String why = "", fingerprint = ""; public Setting setting = new Setting(); }

    private static long number(String s) { try { return s.isEmpty() ? 0 : Long.parseLong(s); } catch (NumberFormatException e) { return 0; } }

    /**
     * [A_SETTING_PROVES_ITSELF_V1] A setting as it was read from its tuple, taken or ignored. `fields` is every field of
     * the tuple's JSON, "check" included, each value as text. A device that holds the Role's secret takes the setting
     * only if its check verifies under the secret at the setting's step, and then moves its own file to that step. A
     * device with no secret has nothing to verify with: it takes the setting and cannot open the Role's sealed frames.
     */
    public static Taken takeSetting(String roleAsNamed, Map<String, String> fields, String dir) throws Gone {
        String role = lower(roleAsNamed);
        Taken t = new Taken();
        String v;
        if ((v = fields.get("driver")) != null && !v.isEmpty()) t.setting.driver = v;
        if ((v = fields.get("protection")) != null && !v.isEmpty()) t.setting.protection = v;
        t.setting.number = number(fields.get("number") == null ? "" : fields.get("number"));
        t.setting.step = number(fields.get("step") == null ? "" : fields.get("step"));
        Secret s;
        try { s = secretAt(role, t.setting.step, dir); }
        catch (DoesNotOpen e) {
            if (e.getMessage().startsWith("step ")) { t.why = e.getMessage() + ": a setting does not take a Role's secret back"; return t; }
            t.taken = true;                                    // no secret here: nothing to verify with, nothing to protect
            return t;
        }
        String check = fields.get("check");
        if (!checkOf(s.value, role, fields).equals(check == null ? "" : check)) {
            t.why = "its check does not verify against this device's secret for " + role + (s.own ? " at step " + t.setting.step : "") + "; nothing is written";
            return t;
        }
        if (s.own && t.setting.step > s.step) t.moved = keepSecret(role, s.value, t.setting.step, dir);
        t.taken = true;
        t.fingerprint = secretFingerprint(s.value);
        return t;
    }

    // ------------------------------------------------------------------------------------------------------ the Codec
    // ribbit/cpp/src/channel_frame.cpp's Codec (channel-frame-cpp-v18), rule for rule. Names in brackets are that file's.
    //   first, each way     <33> <2> <this end's opening: 32 random bytes>
    //   on the connection   <length> <0: plain | 1: sealed> <the frame>          sealed: <nonce, 12> <sealed bytes>
    //   the frame, opened   <which message it is> <the protocol's word, 4 bytes> <what that protocol packed>
    public static final class Counts {
        public long sent, received, notOpened, sentAgain;
        public final long[] protocol = new long[2], encryption = new long[2], notOpenedCalls = new long[2], again = new long[2], receivedCalls = new long[2];
        Counts copy() {
            Counts c = new Counts(); c.sent = sent; c.received = received; c.notOpened = notOpened; c.sentAgain = sentAgain;
            for (int i = 0; i < 2; i++) { c.protocol[i] = protocol[i]; c.encryption[i] = encryption[i]; c.notOpenedCalls[i] = notOpenedCalls[i]; c.again[i] = again[i]; c.receivedCalls[i] = receivedCalls[i]; }
            return c;
        }
    }

    private static final class Side {
        String role = "", protection = DEFAULT_PROTECTION, word = "";
        long number, count, step = -1, plainRefused;
        boolean sealed, named;
        boolean unsure;                                // receiving: a switch of encryption was read
        boolean plainBefore;                           // receiving: it carried plain while the Role was not sealed here
        byte[] key, secret;                            // the key, and the Role's secret it was made from (a receiving side moves it forward at a switch)
        Map<String, byte[]> state = new HashMap<String, byte[]>();
        Side copy() {
            Side s = new Side();
            s.role = role; s.protection = protection; s.word = word; s.number = number; s.count = count; s.step = step; s.plainRefused = plainRefused;
            s.sealed = sealed; s.named = named; s.unsure = unsure; s.plainBefore = plainBefore; s.key = key; s.secret = secret;
            for (Map.Entry<String, byte[]> e : state.entrySet()) s.state.put(e.getKey(), e.getValue().clone());
            return s;
        }
    }

    private static final class Item {
        final int kind, stream; final String role;
        Item(int kind, int stream, String role) { this.kind = kind; this.stream = stream; this.role = role; }
    }

    /** Everything the writer changes: copied whole for undo(). */
    private static final class Out {
        TreeMap<Integer, Side> side = new TreeMap<Integer, Side>();
        HashMap<String, Integer> stream = new HashMap<String, Integer>();
        HashMap<Integer, Long> count = new HashMap<Integer, Long>();
        ArrayDeque<Item> owed = new ArrayDeque<Item>();
        int last = -1;
        boolean openingSent = false;
        Counts counts = new Counts();
        Out copy() {
            Out o = new Out();
            for (Map.Entry<Integer, Side> e : side.entrySet()) o.side.put(e.getKey(), e.getValue().copy());
            o.stream.putAll(stream); o.count.putAll(count); o.owed.addAll(owed);
            o.last = last; o.openingSent = openingSent; o.counts = counts.copy();
            return o;
        }
    }

    /** A sealed Role, and the far end's opening is not here ([A_KEY_IS_ONE_CONNECTIONS_V1]). */
    private static final class NotYet extends RuntimeException { NotYet() { super(null, null, false, false); } }

    public static final class Codec {
        private static final byte[] NO_AAD = new byte[8];
        private static final String[] ALGORITHMS = {"aes-256-gcm", "chacha20-poly1305"};
        private final boolean opener;
        private final String far, secrets;
        private final Say say;
        private volatile Runnable wake;
        private final Object guard = new Object();             // this end's settings and what is handed to the writer; nothing else
        private final HashMap<String, Setting> settings = new HashMap<String, Setting>();
        private final HashMap<String, Setting> learned = new HashMap<String, Setting>();   // [AN_END_THAT_IS_BEHIND_TAKES_WHAT_IT_LEARNED_V1]
        private ArrayDeque<Item> handed = new ArrayDeque<Item>();
        private Out o = new Out(), before = null;
        private final SecureRandom random = new SecureRandom();
        private final byte[] ours = new byte[32];              // [A_KEY_IS_ONE_CONNECTIONS_V1] the two ends' openings
        private volatile byte[] theirs = null;
        private final byte[] nonceHead = new byte[8];
        private int nonceN = 0;
        // the reader's
        private final TreeMap<Integer, Side> in = new TreeMap<Integer, Side>();
        private final HashMap<Integer, Long> countIn = new HashMap<Integer, Long>();
        private int lastIn = -1, openedLast = -1;
        private byte[] nonceInHead = null;
        private long nonceInN = 0;
        private byte[] buf = new byte[0];
        private int at = 0, end = 0;
        private volatile String ended = "";
        private int hereIn = 0;
        private boolean retiredSaid = false;
        private volatile long received, rejected, protocolIn, encryptionIn;

        /**
         * opener: true at the end that opened the connection (it gives each Role its sequence). far: the other end's
         * name, for what is said. sender: this device's ID (it is in no key since v16). secrets: the directory of the
         * Roles' secrets.
         */
        public Codec(boolean opener, String far, String sender, String secrets, Say say) {
            this.opener = opener; this.far = far; this.secrets = secrets; this.say = say;
            random.nextBytes(nonceHead); random.nextBytes(ours);
        }

        /** The Role's setting as the program holds it now (null: none). Call it again whenever the held read on it fires. */
        public void setting(String role, Setting s) {
            synchronized (guard) {
                Setting l = learned.get(role);
                if (s != null && l != null && !(l.step > Math.max(0, s.step))) learned.remove(role);
                settings.put(role, s); handed.add(new Item(CHANGED, 0, role));
            }
            wakeWriter();
        }

        /** Called, from the reader's thread or whoever changed a setting, when the writer owes the far end something. */
        public void whenOwing(Runnable wake) { this.wake = wake; }
        private void wakeWriter() { Runnable w = wake; if (w != null) w.run(); }

        public String far() { return far; }
        /** The far end's opening has been read, so a sealed Role can be sent ([A_KEY_IS_ONE_CONNECTIONS_V1]). */
        public boolean opened() { return theirs != null; }
        /** Why this connection cannot go on, or "". What this end owes because of it (HERE) is still to be written by next(). */
        public String ended() { return ended; }

        private Setting settingOf(String role) {
            synchronized (guard) {
                Setting s = settings.get(role), l = learned.get(role);
                return l != null && (s == null || l.step > Math.max(0, s.step)) ? l : s;
            }
        }
        private void hand(Item i) { synchronized (guard) { handed.add(i); } wakeWriter(); }
        private void say(String text) { if (say != null) say.say(text); }

        private static long wantedNumber(Setting s) { return s == null ? 0 : s.number; }
        private static String wantedProtection(Setting s) { return s == null || s.protection == null || s.protection.isEmpty() ? DEFAULT_PROTECTION : s.protection; }

        /** [A_KEY_IS_ONE_CONNECTIONS_V1] a Role's key on this connection, for what this end sends or for what it reads. */
        private byte[] keyOf(byte[] secret, String role, boolean sending) throws DoesNotOpen {
            byte[] t = theirs;
            return connectionKey(keyFor(secret, role), opener ? ours : t, opener ? t : ours, opener == sending);
        }

        /** [THE_SECRET_IS_AT_THE_LATER_STEP_V1] the Role's secret and the step it is at: the later of the setting's and the file's. */
        private Secret secretNow(String role, long want) throws DoesNotOpen {
            Secret f = secretAt(role, -1, secrets);
            if (want <= f.step) return f;
            Secret s = secretAt(role, want, secrets); s.step = want;
            return s;
        }

        private void keyNow(Side s, Setting held) throws DoesNotOpen {
            long number = wantedNumber(held); String protection = wantedProtection(held);
            if (number != 0 && !protectionKnown(protection)) throw new DoesNotOpen("the channel of '" + s.role + "' names the algorithm '" + protection + "', which this device does not have");
            if (number != 0 && !protectionWorks(protection)) throw new DoesNotOpen("the channel of '" + s.role + "' names the algorithm '" + protection + "', which this version of Android does not have");
            if (number != 0 && !opened()) throw new NotYet();
            s.number = number; s.protection = protection; s.key = null; s.secret = null; s.sealed = false; s.step = -1;
            if (number == 0) return;
            Secret f = secretNow(lower(s.role), held.step);
            s.step = f.step; s.secret = f.value; s.key = keyOf(f.value, lower(s.role), true); s.sealed = true;
        }

        private void openingInto(ByteArrayOutputStream unit) {
            if (o.openingSent) return;
            int was = unit.size();
            varint(unit, 1 + ours.length); unit.write(2); unit.write(ours, 0, ours.length);
            o.openingSent = true; o.counts.sent += unit.size() - was;
        }

        /** One frame of a Role appended to the unit ([_put]): everything of a sealed Role is inside the seal. */
        private void put(ByteArrayOutputStream unit, Side s, long pid, byte[] data) throws Gone {
            long counter = pid >>> 9; int stream = (int) ((pid >>> 1) & 0xff); boolean reply = (pid & 1) != 0, same = stream == o.last;
            ByteArrayOutputStream inner = new ByteArrayOutputStream(data.length + 12);
            long x = 0;
            if (counter != 0) {
                Long c = o.count.get(stream);
                long d = counter - (c == null ? 0 : c) - 1;
                x = 1 + (d >= 0 ? d << 1 : ((-d) << 1) - 1);
                o.count.put(stream, counter);
            }
            varint(inner, (x << 2) | (reply ? 2 : 0) | (same ? 1 : 0));
            if (!same) inner.write(stream);
            o.last = stream;
            inner.write(data, 0, data.length);
            int was = unit.size();
            if (!s.sealed) { varint(unit, 1 + inner.size()); unit.write(0); byte[] b = inner.toByteArray(); unit.write(b, 0, b.length); }
            else {
                // 12 bytes never used twice under any key: 8 drawn for this connection (and again when the count runs out)
                // and a count. An undone unit's nonce is not used again either: undo() does not put the count back.
                if (++nonceN == 0) { random.nextBytes(nonceHead); nonceN = 1; }
                byte[] nonce = Arrays.copyOf(nonceHead, 12);
                nonce[8] = (byte) (nonceN >>> 24); nonce[9] = (byte) (nonceN >>> 16); nonce[10] = (byte) (nonceN >>> 8); nonce[11] = (byte) nonceN;
                byte[] sealed;
                try { sealed = cipher(s.protection, Cipher.ENCRYPT_MODE, s.key, nonce, NO_AAD).doFinal(inner.toByteArray()); }
                catch (GeneralSecurityException e) { throw new Gone("this device refused to seal with " + s.protection + ": " + e.getMessage()); }
                varint(unit, 13 + sealed.length); unit.write(1); unit.write(nonce, 0, 12); unit.write(sealed, 0, sealed.length);
            }
            o.counts.sent += unit.size() - was;
        }

        private String driverWord(Setting s, String role) throws Gone {
            String name = s != null && s.driver != null && !s.driver.isEmpty() ? s.driver : "tcp";
            String w = WORD_OF.get(name);
            if (w == null) throw new Gone("the channel of '" + role + "' names the protocol '" + name + "', which this device does not have");
            return w;
        }

        private static String runningOf(String word, long number, String protection, boolean sealed) {
            String name = NAME_OF.get(word);
            return "driver=" + (name == null ? "" : name) + " number=" + number + " protection=" + (sealed ? protection : "") + " sealed=" + (sealed ? "true" : "false");
        }

        private int outStream(String role) throws Gone {
            Integer it = o.stream.get(role);
            if (it == null) {
                if (!opener) throw new Gone("this end did not open the connection to " + far + " and has no sequence for '" + role + "'");
                if (o.stream.size() >= STREAMS) throw new Gone("the connection to " + far + " already carries " + STREAMS + " Roles");
                it = o.stream.size(); o.stream.put(role, it);
            }
            return it;
        }

        /** This end's sending side for a Role, named on the connection before its first frame ([_out_side]). */
        private Side outSide(ByteArrayOutputStream unit, String role, int stream) throws Gone {
            Side side = o.side.get(stream);
            if (side == null) { side = new Side(); o.side.put(stream, side); }
            if (!side.named) {
                side.role = role;
                Setting s = settingOf(role);
                keyNow(side, s);
                side.word = driverWord(s, role);
                put(unit, side, packetId(0, stream, false), utf8(role));
                side.named = true;
                say("to " + far + ", sequence " + stream + " is '" + role + "': " + runningOf(side.word, side.number, side.protection, side.sealed));
            }
            return side;
        }

        /** [A_CHANGE_IS_A_POINT_IN_THE_STREAM_V1] the switch goes out the way things were; what follows is the new way. */
        private void catchUp(ByteArrayOutputStream unit, int stream, Side s) throws Gone {
            Setting held = settingOf(s.role);
            String word = driverWord(held, s.role);
            if (!word.equals(s.word)) {
                put(unit, s, packetId(0, stream, true), latin(SWITCH_PROTOCOL));
                o.counts.protocol[0]++;
                String was = NAME_OF.get(s.word);
                s.word = word; s.state.clear();
                say("to " + far + " for '" + s.role + "': SWITCH PROTOCOL sent; " + was + " until here, " + NAME_OF.get(word) + " from here");
            }
            long number = wantedNumber(held); String protection = wantedProtection(held);
            long step = number == 0 ? -1 : held.step >= 0 ? held.step : s.step;
            if ((number != 0) != s.sealed || (number != 0 && (!protection.equals(s.protection) || step > s.step))) {
                put(unit, s, packetId(0, stream, true), latin(SWITCH_ENCRYPTION));
                o.counts.encryption[0]++;
                keyNow(s, held);
                s.state.clear();
                say("to " + far + " for '" + s.role + "': SWITCH ENCRYPTION sent; now " + runningOf(s.word, s.number, s.protection, s.sealed));
            } else s.number = number;
        }

        private void takeHanded() {
            ArrayDeque<Item> got;
            synchronized (guard) { got = handed; handed = new ArrayDeque<Item>(); }
            o.owed.addAll(got);
        }

        private boolean owedInto(ByteArrayOutputStream unit) throws Gone {
            int was = unit.size();
            while (!o.owed.isEmpty()) {
                Item i = o.owed.pollFirst();
                if (i.kind == NAMED) { if (!opener && !o.stream.containsKey(i.role)) o.stream.put(i.role, i.stream); }
                else if (i.kind == CHANGED) {
                    for (Map.Entry<Integer, Side> kv : o.side.entrySet()) if (kv.getValue().named && kv.getValue().role.equals(i.role)) catchUp(unit, kv.getKey(), kv.getValue());
                } else {                                       // SAY_HERE [AN_END_THAT_IS_BEHIND_IS_TOLD_WHERE_THE_ROLE_IS_V1]
                    java.util.TreeSet<String> roles = new java.util.TreeSet<String>();
                    synchronized (guard) { roles.addAll(settings.keySet()); roles.addAll(learned.keySet()); }
                    int said = 0;
                    for (String role : roles) {
                        Setting held = settingOf(role);
                        if (wantedNumber(held) == 0) continue;
                        try {
                            Side t = new Side(); t.role = role; keyNow(t, held);
                            byte[] r = utf8(role), d = new byte[4 + r.length];
                            System.arraycopy(latin(HERE), 0, d, 0, 4); System.arraycopy(r, 0, d, 4, r.length);
                            put(unit, t, packetId(0, STREAMS - 1, true), d);
                            said++;
                        } catch (DoesNotOpen ignored) { }
                    }
                    say("to " + far + ": what it sent opens under no key this device holds; HERE said for " + said + " sealed Role(s), and the connection is ended");
                }
            }
            return unit.size() != was;
        }

        /** What this end owes the far end with no message to carry it: its opening first, a switch, HERE. null: nothing. */
        public byte[] next() throws Gone {
            takeHanded();
            before = o.copy();
            ByteArrayOutputStream unit = new ByteArrayOutputStream();
            if (!o.openingSent) { openingInto(unit); return unit.toByteArray(); }
            try { if (owedInto(unit)) return unit.toByteArray(); }
            catch (NotYet e) { o = before; before = null; return null; }
            if (!ended.isEmpty()) throw new Gone(ended);
            before = null;
            return null;
        }

        /** The bytes that carry one message; null when the Role is sealed and the far end's opening is not here yet. */
        public byte[] pack(String role, byte[] m) throws Gone {
            takeHanded();
            Out was = o.copy();
            ByteArrayOutputStream unit = new ByteArrayOutputStream(m.length + 64);
            try {
                openingInto(unit);
                owedInto(unit);
                if (!ended.isEmpty()) throw new Gone(ended);
                int stream = outStream(role);
                Side s = outSide(unit, role, stream);
                long counter = ++s.count;
                catchUp(unit, stream, s);
                byte[] packed = packBy(NAME_OF.get(s.word), s.state, m), data = new byte[4 + packed.length];
                System.arraycopy(latin(s.word), 0, data, 0, 4); System.arraycopy(packed, 0, data, 4, packed.length);
                put(unit, s, packetId(counter, stream, false), data);
            } catch (NotYet e) { o = was; before = null; return null; }
            before = was;
            return unit.toByteArray();
        }

        /** Takes back the unit pack() or next() just returned: the plane did not put it on the connection whole. */
        public void undo() throws Gone {
            if (before == null) throw new Gone("undo() with no unit to take back");
            o = before; before = null;
        }

        /** Role -> what this end is sending it as (the writer's). */
        public Map<String, String> running() {
            Map<String, String> r = new TreeMap<String, String>();
            for (Side s : o.side.values()) if (s.named) r.put(s.role, runningOf(s.word, s.number, s.protection, s.sealed));
            return r;
        }

        public Counts counts() {
            Counts c = o.counts.copy();
            c.received = received; c.notOpened = rejected; c.protocol[1] = protocolIn; c.encryption[1] = encryptionIn;
            return c;
        }

        // ------------------------------------------------------------------------------------------- receiving
        private static byte[] tryOpen(byte[] key, String protection, byte[] body) {
            if (!protectionWorks(protection)) return null;
            try { return cipher(protection, Cipher.DECRYPT_MODE, key, Arrays.copyOfRange(body, 1, 13), NO_AAD).doFinal(body, 13, body.length - 13); }
            catch (GeneralSecurityException e) { return null; }
        }

        /** A secret moved forward a step at a time, its key tried at each under each algorithm ([THE_SECRET_IS_ADVANCED_UNTIL_ITS_KEY_OPENS_V1]). */
        private byte[] walk(String role, byte[] secret, long base, byte[] body, Side f, int[] ahead) throws DoesNotOpen {
            for (int a = 0; a <= MAX_STEPS_AHEAD; a++) {
                if (a > 0) secret = nextSecret(secret, lower(role), base + a);
                byte[] key = keyOf(secret, lower(role), false);
                for (String name : ALGORITHMS) {
                    byte[] inner = tryOpen(key, name, body);
                    if (inner == null) continue;
                    f.role = role; f.key = key; f.secret = secret; f.protection = name; f.sealed = true; f.step = base + a;
                    ahead[0] = a;
                    return inner;
                }
            }
            return null;
        }

        /** What a frame proved for a Role ([learn]). */
        private void learn(String role, Side f) {
            boolean news = false;
            synchronized (guard) {
                Setting s = settings.get(role);
                if (s == null || s.number == 0 || f.step > Math.max(0, s.step)) {
                    Setting was = learned.get(role);
                    Setting l = new Setting(was != null ? was.driver : s != null ? s.driver : "tcp", s == null || s.number == 0 ? 1 : s.number, f.protection, f.step);
                    news = was == null || !was.protection.equals(l.protection) || was.step != l.step;
                    learned.put(role, l);
                    if (news) handed.add(new Item(CHANGED, 0, role));
                }
            }
            if (news) {
                say("for '" + role + "': this end runs what that frame proved, " + f.protection + " at step " + f.step + ", until it is given the Role's setting at that step or later");
                wakeWriter();
            }
        }

        private void found(String role, Side side, Side f, int ahead) {
            if (side != null) { side.key = f.key; side.secret = f.secret; side.protection = f.protection; side.step = f.step; side.sealed = true; side.unsure = false; }
            say("from " + far + " for '" + role + "': its frame opens with this device's secret moved forward " + ahead + " step(s), " + f.protection);
        }

        private byte[] take() throws Gone {
            int p = at, shift = 0; long n = 0;
            for (;;) {
                if (p >= end) return null;
                int b = buf[p++] & 0xff; n |= (long) (b & 0x7f) << shift; shift += 7;
                if ((b & 0x80) == 0) break;
                if (shift > 63) throw new Gone("a number from " + far + " does not end: the far end does not speak this frame");
            }
            if (n < 1 || n > MAX_FRAME) throw new Gone("a frame from " + far + " gives its length as " + n + ": the far end does not speak this frame");
            if (end - p < n) return null;
            byte[] body = Arrays.copyOfRange(buf, p, p + (int) n);
            p += (int) n; received += p - at; at = p;
            return body;
        }

        /** One frame taken in: an opening, a name, a call, or a message ([_one]). */
        private void frame(byte[] body, List<Message> out) throws Gone {
            if (body[0] == 2) {                                // [A_KEY_IS_ONE_CONNECTIONS_V1] the far end's opening
                byte[] t = Arrays.copyOfRange(body, 1, body.length);
                if (opened()) throw new Gone(far + " opened this connection a second time: refused");
                if (Arrays.equals(t, ours)) throw new Gone(far + " gave this end's own opening back: refused");
                if (t.length != ours.length) throw new Gone(far + " gave an opening of " + t.length + " bytes: refused");
                theirs = t;
                wakeWriter();
                return;
            }
            String role = ""; boolean sealed = false, searched = false; Side f = null; int[] ahead = {0};
            byte[] inner = null;
            if (body[0] == 1) {
                sealed = true;
                if (!opened()) throw new Gone("a sealed frame from " + far + " came before its opening: it is on a build before channel-frame-v22, or it is not an end of this connection: refused");
                if (body.length < 1 + 12 + TAG) throw new Gone("a sealed frame from " + far + " is " + body.length + " bytes");
                ArrayList<Integer> order = new ArrayList<Integer>();
                if (in.containsKey(openedLast)) order.add(openedLast);
                for (Integer st : in.keySet()) if (st != openedLast) order.add(st);
                for (Integer st : order) {
                    Side x = in.get(st);
                    if (!x.sealed) continue;
                    inner = tryOpen(x.key, x.protection, body);
                    if (inner != null) { role = x.role; openedLast = st; f = x; break; }
                }
                if (inner == null) for (Map.Entry<Integer, Side> kv : in.entrySet()) {   // [A_SWITCH_IS_COMPLETED_WHERE_IT_IS_READ_V1]
                    Side x = kv.getValue();
                    if (!x.unsure || !x.sealed || x.secret == null) continue;
                    Side g = new Side();
                    inner = walk(x.role, x.secret, x.step, body, g, ahead);
                    if (inner != null) { f = g; role = x.role; searched = true; openedLast = kv.getKey(); learn(role, f); break; }
                }
                if (inner == null) {
                    java.util.LinkedHashSet<String> roles = new java.util.LinkedHashSet<String>();
                    for (Side x : in.values()) roles.add(x.role);
                    synchronized (guard) { roles.addAll(settings.keySet()); roles.addAll(learned.keySet()); }
                    roles.addAll(rolesHeld(secrets));
                    for (String r : roles) {
                        Side g = new Side();
                        try {
                            Setting held = settingOf(r);
                            Secret from = secretNow(lower(r), held != null && held.number != 0 ? held.step : -1);
                            inner = walk(r, from.value, from.step, body, g, ahead);
                        } catch (DoesNotOpen e) { say("from " + far + " for '" + r + "': " + e.getMessage()); }
                        if (inner != null) { f = g; role = r; searched = true; learn(r, f); break; }
                    }
                }
                if (inner == null) {
                    ended = "a sealed frame from " + far + " opens under no key this device holds, nor under any of the " + MAX_STEPS_AHEAD
                            + " steps after the secrets it holds. If this device's secret is the one that is wrong, take it again from the FrogNet QR code";
                    say(ended);
                    hand(new Item(SAY_HERE, 0, ""));
                    return;
                }
                byte[] head = Arrays.copyOfRange(body, 1, 9);
                long n = ((body[9] & 0xFFL) << 24) | ((body[10] & 0xFFL) << 16) | ((body[11] & 0xFFL) << 8) | (body[12] & 0xFFL);
                if (nonceInHead != null && Arrays.equals(nonceInHead, head) && n <= nonceInN) throw new Gone("a sealed frame from " + far + " was already taken on this connection: refused");
                nonceInHead = head; nonceInN = n;
            } else if (body[0] == 0) inner = Arrays.copyOfRange(body, 1, body.length);
            else throw new Gone("a frame from " + far + " begins with no word this frame knows: the far end does not speak it");
            // which message it is ([_id_in])
            int i = 0, shift = 0; long z = 0;
            for (;;) {
                if (i >= inner.length || shift > 63) throw new Gone("a frame from " + far + " does not say which message it is");
                int b = inner[i++] & 0xff; z |= (long) (b & 0x7f) << shift; shift += 7;
                if ((b & 0x80) == 0) break;
            }
            int stream = lastIn;
            if ((z & 1) == 0) { if (i >= inner.length) throw new Gone("a frame from " + far + " does not say which sequence it is on"); stream = inner[i++] & 0xff; }
            lastIn = stream;
            long x = z >>> 2, counter = 0;
            if (x != 0) {
                x -= 1;
                Long c = countIn.get(stream);
                counter = (c == null ? 0 : c) + 1 + ((x & 1) != 0 ? -((x + 1) >>> 1) : (x >>> 1));
                countIn.put(stream, counter);
            }
            boolean reply = (z & 2) != 0;
            byte[] data = Arrays.copyOfRange(inner, i, inner.length);
            String first4 = word(data);
            if (counter == 0 && reply && first4.equals(HERE)) {
                if (!sealed || !new String(data, 4, data.length - 4, StandardCharsets.UTF_8).equals(role)) throw new Gone("a HERE call from " + far + " that is not sealed under its Role's key: refused");
                if (searched) found(role, null, f, ahead[0]);
                hereIn++;                                      // [A_HERE_ENDS_THE_CONNECTION_AT_BOTH_ENDS_V1]: feed() ends it
                return;
            }
            if (counter == 0 && !reply) {                      // the first frame of a sequence, this direction: its Role
                String name = new String(data, StandardCharsets.UTF_8);
                if (!sealed) role = name;
                else if (!name.equals(role)) throw new Gone("a sequence from " + far + " named '" + name + "' in a frame that the key of '" + role + "' opened: refused");
                Side s = new Side();
                s.role = role; s.named = true;
                if (sealed) { s.key = f.key; s.secret = f.secret; s.protection = f.protection; s.step = f.step; s.sealed = true; openedLast = stream; }
                in.put(stream, s);
                hand(new Item(NAMED, stream, role));
                if (searched) found(role, s, f, ahead[0]);
                say("from " + far + ", sequence " + stream + " is '" + role + "'" + (s.sealed ? ", sealed with " + s.protection : ", not sealed"));
                return;
            }
            Side side = in.get(stream);
            if (side == null) throw new Gone("a frame from " + far + " on sequence " + stream + ", which nothing has named");
            if (!sealed) {                                     // [SEALED_IS_SEALED_V1] [A_SIDE_IS_PLAIN_UNTIL_ITS_SENDERS_SWITCH_IS_READ_V1]
                boolean sealedHere = wantedNumber(settingOf(side.role)) != 0;
                if (!sealedHere && counter != 0) side.plainBefore = true;
                if (sealedHere && counter != 0 && !side.unsure && !side.plainBefore) {
                    rejected++; side.plainRefused++;           // [A_PLAIN_MESSAGE_FOR_A_SEALED_ROLE_IS_NOT_TAKEN_AND_NOT_ANSWERED_V1]
                    if ((side.plainRefused & (side.plainRefused - 1)) == 0)
                        say("[SEALED_IS_SEALED_V1] from " + far + " for '" + side.role + "', which is sealed: a plain message, NOT TAKEN and not answered (" + side.plainRefused + " on this sequence so far)");
                    return;
                }
                side.sealed = false; side.key = null;
            } else if (!role.equals(side.role)) throw new Gone("a frame from " + far + " on the sequence of '" + side.role + "' that the key of '" + role + "' opened: refused");
            else { if (searched) found(role, side, f, ahead[0]); side.unsure = false; side.plainBefore = false; }
            if (counter == 0) {                                // a call
                if (first4.equals(SWITCH_PROTOCOL) && data.length == 4) { protocolIn++; side.state.clear(); say("from " + far + " for '" + side.role + "': SWITCH PROTOCOL read"); }
                else if (first4.equals(SWITCH_ENCRYPTION) && data.length == 4) {
                    encryptionIn++; side.unsure = sealed; side.plainBefore = false; side.state.clear();
                    say("from " + far + " for '" + side.role + "': SWITCH ENCRYPTION read: what follows is the new way");
                } else if (first4.equals(REJECTED) || first4.equals(AGAIN) || first4.equals(RECEIVED)) {
                    if (!retiredSaid) { retiredSaid = true; say("from " + far + ": it sent an acknowledgement or send-again call of the frame before v18; this end does nothing with them"); }
                } else throw new Gone("a call from " + far + " for '" + side.role + "' that this end does not know");
                return;
            }
            String name = NAME_OF.get(first4);
            if (first4.length() != 4 || name == null) throw new Gone("data from " + far + " for '" + side.role + "' begins with no registered protocol's word: refused");
            if (!first4.equals(side.word)) { side.word = first4; side.state.clear(); }
            Message m = new Message();
            m.data = unpackBy(name, side.state, packetId(counter, stream, reply), data, 4);
            m.role = side.role; m.sequence = stream; m.counter = counter; m.reply = reply;
            out.add(m);
        }

        /** The bytes that arrived, in order. The messages that opened are added to `out`. */
        public void feed(byte[] p, int off, int n, List<Message> out) throws Gone {
            if (!ended.isEmpty()) throw new Gone(ended);
            if (at == end) { at = 0; end = 0; }
            if (buf.length - end < n) {
                byte[] b = new byte[Math.max((end - at) + n, 4096)];
                System.arraycopy(buf, at, b, 0, end - at);
                end -= at; at = 0; buf = b;
            }
            System.arraycopy(p, off, buf, end, n); end += n;
            byte[] body;
            while (ended.isEmpty() && (body = take()) != null) frame(body, out);
            if (hereIn > 0 && ended.isEmpty()) {
                ended = far + " said HERE for " + hereIn + " Role(s): it could not open what this end sent and has ended this connection. "
                        + "This end has taken where those Roles are, and the next message opens a connection again";
                say(ended);
                throw new Gone(ended);
            }
        }

        /** What a frame proved here that the program's setting does not say (null: nothing beyond it): for the next connection. */
        public Setting proved(String role) { synchronized (guard) { return learned.get(role); } }
    }

    static Set<String> drivers() { return WORD_OF.keySet(); }
}
