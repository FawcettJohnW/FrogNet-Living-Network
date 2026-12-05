// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
// FrameProbe HOST PORT API ROLE ADMIN_KEY_HEX MARKER [RAMS] : [EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] one session to a
// Role's RAM host under the Role's frame, the secret made from the admin key; writes a cell and reads it back.
import net.frognet.ram.*;
import java.util.Map;
public class FrameProbe {
    public static void main(String[] a) throws Exception {
        byte[] k = new byte[a[4].length() / 2];
        for (int i = 0; i < k.length; i++) k[i] = (byte) Integer.parseInt(a[4].substring(2 * i, 2 * i + 2), 16);
        if (!a[3].isEmpty()) RoleFrame.role(a[3], RoleFrame.secretFromAdminKey(k, a[3]));
        if (a.length > 6) RoleFrame.rams(java.util.Arrays.asList(a[6].split(",")));   // the Role's RAMs: only a session to one of them is framed
        RamSession s = new RamSession(a[0], Integer.parseInt(a[1]), 5000);
        s.call("POST", a[2] + "?op=write", Json.write(Json.o("service", "probe", "variable", "ticket", "instance", a[5], "bag", Json.o("ticket", a[5]))), 10);
        Map<String, Object> r = s.call("GET", a[2] + "?op=read&service=probe&variable=ticket&instance=" + a[5], "", 10);
        System.out.println("READ " + Json.write(r) + " learned=" + RoleFrame.learned() + " " + RoleFrame.held());
        s.close();
    }
}
