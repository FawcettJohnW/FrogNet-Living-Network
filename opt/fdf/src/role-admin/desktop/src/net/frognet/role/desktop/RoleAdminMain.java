// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package net.frognet.role.desktop;

import javafx.application.Application;
import javafx.application.Platform;
import javafx.concurrent.Worker;
import javafx.scene.Scene;
import javafx.scene.web.WebEngine;
import javafx.scene.web.WebView;
import javafx.stage.Stage;
import net.frognet.ram.Json;
import net.frognet.role.RoleAdminCore;
import netscape.javascript.JSObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Map;

/**
 * [ROLE_ADMIN_BASE_V1] the Admin app of a Role on the desktop: its own window, the base's page (ui/) with the Role's
 * own layer and splash beside it, the base's core (RoleAdminCore). What the Role is comes from the role.json packed
 * beside the page (ui/role.json): its name, its splash. It keeps the node and the admin's user name in
 * ~/.frognet-role-admin/<role>.json; never the password.
 *   --ui=DIR   the page's folder (default: ui beside the launcher)
 */
public final class RoleAdminMain extends Application {
    private WebEngine web;
    private RoleAdminCore core;
    private final Bridge bridge = new Bridge();
    private Map<String, Object> role = Json.o();
    private Path file() { return Paths.get(System.getProperty("user.home"), ".frognet-role-admin", Json.str(role.get("role")) + ".json"); }

    public final class Bridge {
        public void send(String line) {
            try {
                Map<String, Object> m = Json.obj(Json.parse(line));
                if ("connect".equals(Json.str(m.get("op")))) save(Json.o("door", Json.str(m.get("door")), "user", Json.str(m.get("user"))));
            } catch (Exception ignored) { }
            new Thread(() -> core.handle(line), "role-admin-core").start();
        }
    }

    @Override public void start(Stage stage) {
        String ui = getParameters().getNamed().getOrDefault("ui", Paths.get(System.getProperty("rt.home", "."), "ui").toString());
        try { role = Json.obj(Json.parse(new String(Files.readAllBytes(Paths.get(ui, "role.json")), StandardCharsets.UTF_8))); }
        catch (Exception e) { System.err.println("no ui/role.json (" + e.getMessage() + "): this Admin app opens on any Role, asked for on its connect screen"); }
        final String name = Json.str(role.get("name")).isEmpty() ? Json.str(role.get("role")) : Json.str(role.get("name"));
        WebView v = new WebView(); web = v.getEngine();
        core = new RoleAdminCore(line -> Platform.runLater(() -> {
            try { web.executeScript("rtDeliver(" + Json.quote(line) + ")"); } catch (Exception e) { System.err.println("page: " + e); }
        }));
        web.getLoadWorker().stateProperty().addListener((o, was, now) -> {
            if (now != Worker.State.SUCCEEDED) return;
            ((JSObject) web.executeScript("window")).setMember("rtNative", bridge);
            Map<String, Object> init = load();
            init.put("role", Json.str(role.get("role"))); init.put("name", name); init.put("build", RoleAdminCore.BUILD);
            init.put("lockRole", !Json.str(role.get("role")).isEmpty());
            init.put("splash", Json.obj(Json.obj(role.get("installer")).get("splash")));
            web.executeScript("rtInit(" + Json.write(init) + ")");
        });
        web.load(Paths.get(ui, "index.html").toUri().toString());
        stage.setTitle((name.isEmpty() ? "Role" : name) + " -- Admin — powered by the FrogNet Living Network");   // [NAMES_ARE_THE_CONVENTION_V1]
        Path mark = Paths.get(ui, "icon.png");
        if (Files.exists(mark)) stage.getIcons().add(new javafx.scene.image.Image(mark.toUri().toString()));
        stage.setScene(new Scene(v, 1200, 820));
        stage.setOnCloseRequest(e -> { core.close(); Platform.exit(); System.exit(0); });
        stage.show();
        System.out.println(name + " -- Admin " + RoleAdminCore.BUILD + ", page " + ui);
    }

    private Map<String, Object> load() {
        try { return Json.obj(Json.parse(new String(Files.readAllBytes(file()), StandardCharsets.UTF_8))); }
        catch (Exception e) { return Json.o(); }
    }
    private void save(Map<String, Object> s) {
        try { Files.createDirectories(file().getParent()); Files.write(file(), Json.write(s).getBytes(StandardCharsets.UTF_8)); }
        catch (IOException e) { System.err.println("admin settings not saved: " + e.getMessage()); }
    }

    public static void main(String[] a) { launch(a); }
}
