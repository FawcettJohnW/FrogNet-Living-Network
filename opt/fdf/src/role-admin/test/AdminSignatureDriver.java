// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import net.frognet.role.AdminSignature;

/** The admin tool's side, for core/test_admin_signature.py: a line in, a line out, fields between tabs, texts base64.
 *  "pair ROLE USER PHRASE" -> public key, short code. "sign KIND NUMBER TEXT" -> signature. "out" -> signed out. */
public class AdminSignatureDriver {
    static String t(String b) { return new String(Base64.getDecoder().decode(b), StandardCharsets.UTF_8); }
    public static void main(String[] a) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        AdminSignature s = null;
        for (String l; (l = in.readLine()) != null; ) {
            String[] p = l.split("\t", -1);
            try {
                if (p[0].equals("pair")) { s = new AdminSignature(t(p[1]), t(p[2]), t(p[3])); System.out.println("ok\t" + s.publicKey() + "\t" + AdminSignature.shortCode(s.publicKey())); }
                else if (p[0].equals("sign")) System.out.println("ok\t" + s.sign(t(p[1]), Long.parseLong(p[2]), t(p[3])));
                else if (p[0].equals("out")) { s.close(); System.out.println("ok"); }
            } catch (Exception e) { System.out.println("no\t" + e.getMessage()); }
            System.out.flush();
        }
    }
}
