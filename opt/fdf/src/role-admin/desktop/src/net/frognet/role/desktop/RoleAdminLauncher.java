// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package net.frognet.role.desktop;

/** the class a .cmd starts: JavaFX from the class path needs a main that is not the Application itself */
public final class RoleAdminLauncher {
    public static void main(String[] a) { javafx.application.Application.launch(RoleAdminMain.class, a); }
}
