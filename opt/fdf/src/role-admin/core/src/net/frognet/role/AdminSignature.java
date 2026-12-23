// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package net.frognet.role;

import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.security.AlgorithmParameters;
import java.security.KeyFactory;
import java.security.MessageDigest;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.spec.ECFieldFp;
import java.security.spec.ECGenParameterSpec;
import java.security.spec.ECParameterSpec;
import java.security.spec.ECPoint;
import java.security.spec.ECPrivateKeySpec;
import java.util.Base64;
import java.util.Locale;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;

/**
 * [ONLY_THE_ADMINISTRATOR_SIGNS_V1] The administrator's pair, in the admin tool (the design: "Detailed Design:
 * NetworkWatch", section 10, 23 Dec 2026). The private key is computed from the administrator's phrase when the
 * administrator signs in, is held here in memory, and is dropped at close(). It is written nowhere and sent nowhere.
 * Members hold the public key and check with core/admin_signature.py, whose text and encodings these are, byte for byte.
 *
 *   private key  1 + (PBKDF2-HMAC-SHA256(phrase, "frognet administrator\nROLE\nUSER", 600000, 48 bytes) mod (n - 1))
 *   public key   P-256, its compressed point, base64url without padding: 44 characters
 *   signature    ECDSA over SHA-256 of signedText, DER, base64url without padding
 */
public final class AdminSignature implements AutoCloseable {
    public static final String BUILD = "admin-signature-v1-20261223a";
    static final int ROUNDS = 600000;

    private static final ECParameterSpec P256 = p256();
    private static final BigInteger P = ((ECFieldFp) P256.getCurve().getField()).getP(), A = P256.getCurve().getA(), N = P256.getOrder();

    private final String role;
    private final String publicKey;
    private PrivateKey key;                       // null once closed

    /** The pair of this Role's administrator, from the phrase. The same phrase gives the same pair on any device. */
    public AdminSignature(String role, String user, String phrase) throws Exception {
        this.role = oneLine("Role", role).toLowerCase(Locale.ROOT);
        String said = words(phrase);
        byte[] salt = ("frognet administrator\n" + this.role + "\n" + oneLine("administrator's name", user)).getBytes(StandardCharsets.UTF_8);
        PBEKeySpec spec = new PBEKeySpec(said.toCharArray(), salt, ROUNDS, 384);
        byte[] b = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
        spec.clearPassword();
        BigInteger d = new BigInteger(1, b).mod(N.subtract(BigInteger.ONE)).add(BigInteger.ONE);
        java.util.Arrays.fill(b, (byte) 0);
        key = KeyFactory.getInstance("EC").generatePrivate(new ECPrivateKeySpec(d, P256));
        publicKey = encoded(times(P256.getGenerator(), d));
    }

    public String publicKey() { return publicKey; }

    /** The administrator's signature on one record. number goes up with every record of a kind (a clock in ms serves). */
    public String sign(String kind, long number, String text) throws Exception {
        if (key == null) throw new Exception("the administrator is not signed in");
        Signature s = Signature.getInstance("SHA256withECDSA");
        s.initSign(key);
        s.update(signedText(kind, role, number, text));
        return Base64.getUrlEncoder().withoutPadding().encodeToString(s.sign());
    }

    /** Signed out: nothing can be signed with this any more. */
    @Override public void close() { key = null; }

    /** What a person compares by eye when a machine was not given the public key by QR code. */
    public static String shortCode(String publicKey) throws Exception {
        byte[] h = MessageDigest.getInstance("SHA-256").digest(("frognet administrator code\n" + publicKey).getBytes(StandardCharsets.US_ASCII));
        String abc = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
        BigInteger v = new BigInteger(1, java.util.Arrays.copyOf(h, 10));
        StringBuilder t = new StringBuilder();
        for (int i = 15; i >= 0; i--) {
            t.append(abc.charAt(v.shiftRight(5 * i).intValue() & 31));
            if (i % 4 == 0 && i > 0) t.append('-');
        }
        return t.toString();
    }

    static byte[] signedText(String kind, String role, long number, String text) {
        if (number < 1) throw new IllegalArgumentException("the number of a signed record is 1 or more");
        return ("frognet administrator\n" + oneLine("kind", kind) + "\n" + oneLine("Role", role).toLowerCase(Locale.ROOT) + "\n" + number + "\n" + text)
                .getBytes(StandardCharsets.UTF_8);
    }

    /** the phrase as its words: capitals, and how much space is between them, do not matter */
    static String words(String phrase) {
        String said = phrase == null ? "" : phrase.trim().toLowerCase(Locale.ROOT).replaceAll("\\s+", " ");
        if (said.split(" ").length < 6) throw new IllegalArgumentException("the administrator's phrase is six words or more");
        return said;
    }

    private static String oneLine(String what, String v) {
        if (v == null || v.isEmpty() || v.indexOf('\n') >= 0) throw new IllegalArgumentException("the " + what + " is one line of text");
        return v;
    }

    // ------------------------------------------------------------------ the public key: d times the generator
    private static ECParameterSpec p256() {
        try {
            AlgorithmParameters a = AlgorithmParameters.getInstance("EC");
            a.init(new ECGenParameterSpec("secp256r1"));
            return a.getParameterSpec(ECParameterSpec.class);
        } catch (Exception e) { throw new IllegalStateException("this device has no P-256", e); }
    }

    /** k times q. The same steps are taken for every bit of k, and the numbers are Java's own. */
    private static ECPoint times(ECPoint q, BigInteger k) {
        ECPoint r0 = ECPoint.POINT_INFINITY, r1 = q;
        for (int i = N.bitLength() - 1; i >= 0; i--) {
            if (k.testBit(i)) { r0 = plus(r0, r1); r1 = plus(r1, r1); }
            else { r1 = plus(r0, r1); r0 = plus(r0, r0); }
        }
        return r0;
    }

    private static ECPoint plus(ECPoint a, ECPoint b) {
        if (a.equals(ECPoint.POINT_INFINITY)) return b;
        if (b.equals(ECPoint.POINT_INFINITY)) return a;
        BigInteger x = a.getAffineX(), y = a.getAffineY(), u = b.getAffineX(), v = b.getAffineY(), m;
        if (x.equals(u)) {
            if (y.add(v).mod(P).signum() == 0) return ECPoint.POINT_INFINITY;
            m = x.multiply(x).multiply(BigInteger.valueOf(3)).add(A).multiply(y.shiftLeft(1).modInverse(P)).mod(P);
        } else {
            m = v.subtract(y).multiply(u.subtract(x).mod(P).modInverse(P)).mod(P);
        }
        BigInteger w = m.multiply(m).subtract(x).subtract(u).mod(P);
        return new ECPoint(w, m.multiply(x.subtract(w)).subtract(y).mod(P));
    }

    private static String encoded(ECPoint q) {
        byte[] x = q.getAffineX().toByteArray(), b = new byte[33];
        b[0] = (byte) (q.getAffineY().testBit(0) ? 3 : 2);
        int n = Math.min(32, x.length);
        System.arraycopy(x, x.length - n, b, 33 - n, n);
        return Base64.getUrlEncoder().withoutPadding().encodeToString(b);
    }
}
