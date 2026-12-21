// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
// RoleDriver -- [ROLE_ADMIN_BASE_V1] the Admin app's real core (RoleAdminCore) for the tests only: a JSON line on
// stdin is a line to the core (as the page sends it), and every line the core says is a line on stdout.
import net.frognet.role.RoleAdminCore;
import java.io.BufferedReader;
import java.io.InputStreamReader;

public class RoleDriver {
    public static void main(String[] a) throws Exception {
        final RoleAdminCore core = new RoleAdminCore(l -> { synchronized (System.out) { System.out.println(l); System.out.flush(); } });
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        for (String l; (l = in.readLine()) != null; ) { final String line = l; new Thread(() -> core.handle(line)).start(); }
        core.close(); System.exit(0);
    }
}
