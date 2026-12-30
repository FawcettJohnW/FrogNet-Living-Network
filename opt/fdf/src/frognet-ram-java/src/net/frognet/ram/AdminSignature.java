// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package net.frognet.ram;

import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.security.AlgorithmParameters;
import java.security.KeyFactory;
import java.security.PrivateKey;
import java.security.PublicKey;
import java.security.Signature;
import java.security.spec.ECFieldFp;
import java.security.spec.ECGenParameterSpec;
import java.security.spec.ECParameterSpec;
import java.security.spec.ECPoint;
import java.security.spec.ECPrivateKeySpec;
import java.security.spec.ECPublicKeySpec;
import java.util.ArrayList;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import javax.crypto.Mac;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * [ONLY_THE_ADMINISTRATOR_SIGNS_V1] The administrator's pair, in the admin tool (the design: "Detailed Design:
 * NetworkWatch", section 10, 23 Dec 2026). The private key is computed from the administrator's password, stretched
 * as it always was, when the administrator signs in; it is held here in memory and dropped at close(). It is written
 * nowhere and sent nowhere. Members keep the public key and check with core/admin_signature.py, whose text and
 * encodings these are, byte for byte.
 *
 *   private key  1 + (HMAC-SHA384(the stretched password, "frognet administrator's pair") mod (n - 1))
 *   public key   P-256, its compressed point, base64url without padding: 44 characters
 *   signature    ECDSA over SHA-256 of signedText, DER, base64url without padding
 */
public final class AdminSignature implements AutoCloseable {
    public static final String BUILD = "admin-signature-v1-20261223a";

    private static final ECParameterSpec P256 = p256();
    private static final BigInteger P = ((ECFieldFp) P256.getCurve().getField()).getP(), A = P256.getCurve().getA(), N = P256.getOrder();

    private final String publicKey;
    private PrivateKey key;                       // null once closed
    private final PublicKey open;

    /** The pair of the administrator whose stretched password this is (PBKDF2-SHA256, the salt and rounds the Role's
     *  configuration names: 32 bytes). The same password gives the same pair on any device. */
    public AdminSignature(byte[] stretched) throws Exception {
        if (stretched.length != 32) throw new IllegalArgumentException("the stretched password is 32 bytes");
        Mac h = Mac.getInstance("HmacSHA384");
        h.init(new SecretKeySpec(stretched, "HmacSHA384"));
        BigInteger d = new BigInteger(1, h.doFinal("frognet administrator's pair".getBytes(StandardCharsets.UTF_8)))
                .mod(N.subtract(BigInteger.ONE)).add(BigInteger.ONE);
        key = KeyFactory.getInstance("EC").generatePrivate(new ECPrivateKeySpec(d, P256));
        ECPoint q = times(P256.getGenerator(), d);
        publicKey = encoded(q);
        open = KeyFactory.getInstance("EC").generatePublic(new ECPublicKeySpec(q, P256));
    }

    public String publicKey() { return publicKey; }

    /** The administrator's signature on one record. number goes up with every record of a kind (a clock in ms serves). */
    public String sign(String kind, String role, long number, String text) throws Exception {
        if (key == null) throw new Exception("the administrator is not signed in");
        Signature s = Signature.getInstance("SHA256withECDSA");
        s.initSign(key);
        s.update(signedText(kind, role, number, text));
        return Base64.getUrlEncoder().withoutPadding().encodeToString(s.sign());
    }

    /** Whether this administrator signed the record. An admin app builds its next change on a configuration it read from the
     *  network, where any member can write: one this administrator did not sign is not built on, and so never signed. */
    public boolean signed(String kind, String role, long number, String text, String signature) {
        try {
            Signature s = Signature.getInstance("SHA256withECDSA");
            s.initVerify(open);
            s.update(signedText(kind, role, number, text));
            return s.verify(Base64.getUrlDecoder().decode(signature));
        } catch (Exception e) { return false; }
    }

    /** The configuration an admin app builds on: what the door read (SIGNED: {config, seq, sig}), when this administrator signed
     *  it, with what the door adds to it (READ). ADMIN is the
     *  definition the administrator signed in with: the network's may since have been written by a machine. The text that was signed is what is used, not the door's reading of it. */
    public Map<String, Object> configuration(String role, Map<String, Object> admin, Map<String, Object> signed, Map<String, Object> read) throws Exception {
        long seq = (long) Json.num(signed.get("seq"));
        String text = Json.str(signed.get("config"));
        if (!signed("config", role, seq, text, Json.str(signed.get("sig"))))
            throw new Exception("the configuration of " + role + " on this network was not signed by its administrator: a machine wrote it. The machines do not take it, and no change is built on it here");
        Map<String, Object> c = new LinkedHashMap<String, Object>(Json.obj(Json.parse(text)));
        for (String k : new String[] { "places", "guid", "member", "addr", "node" }) if (read.containsKey(k)) c.put(k, read.get(k));
        c.put("admin", admin); c.put("seq", seq);
        return c;
    }

    /** Signed out: nothing can be signed with this any more. */
    @Override public void close() { key = null; }

    // ------------------------------------------------------------------ what an admin app does with it
    /** The administrator signed in: ADMIN is the definition the configuration carries ({user, salt, n, public}). The pair,
     *  or null when that user and password are not its administrator's. */
    public static AdminSignature signIn(Map<String, Object> admin, String user, String password) throws Exception {
        if (!Json.str(admin.get("user")).equals(user)) return null;
        AdminSignature s = new AdminSignature(stretched(admin, password));
        if (s.publicKey.equals(Json.str(admin.get("public")))) return s;
        s.close();
        return null;
    }

    /** The definition with a new password's public key in it, signed with this pair: every member that keeps this pair's
     *  public key takes the new one, and nothing signed with this pair afterwards. next: the new password's pair. */
    public Map<String, Object> handOver(Map<String, Object> admin, AdminSignature next, String role, long seq) throws Exception {
        if (next.publicKey.equals(publicKey)) throw new Exception("that is the password it has now");
        List<Object> handed = new ArrayList<Object>(Json.arr(admin.get("handed")));
        handed.add(Json.o("public", next.publicKey, "seq", seq, "sig", sign("administrator", role, seq, next.publicKey)));
        Map<String, Object> a = new LinkedHashMap<String, Object>(admin);
        a.remove("shared"); a.put("public", next.publicKey); a.put("handed", handed);
        return a;
    }

    /** the pair a new password gives this administrator */
    public static AdminSignature of(Map<String, Object> admin, String password) throws Exception {
        if (password.length() < 8) throw new Exception("the new password is 8 characters or more");
        return new AdminSignature(stretched(admin, password));
    }

    private static byte[] stretched(Map<String, Object> admin, String password) throws Exception {
        String h = Json.str(admin.get("salt")); byte[] salt = new byte[h.length() / 2];
        for (int i = 0; i < salt.length; i++) salt[i] = (byte) Integer.parseInt(h.substring(2 * i, 2 * i + 2), 16);
        // the definition is read from the network: salt and rounds that would make the password quick to guess are not used
        if (salt.length < 16 || Json.num(admin.get("n")) < 200000) throw new Exception("the administrator's definition on this network is not one fdf-app writes");
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
                .generateSecret(new PBEKeySpec(password.toCharArray(), salt, (int) Json.num(admin.get("n")), 256)).getEncoded();
    }

    static byte[] signedText(String kind, String role, long number, String text) {
        if (number < 1) throw new IllegalArgumentException("the number of a signed record is 1 or more");
        return ("frognet administrator\n" + oneLine("kind", kind) + "\n" + oneLine("Role", role).toLowerCase(Locale.ROOT) + "\n" + number + "\n" + text)
                .getBytes(StandardCharsets.UTF_8);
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
