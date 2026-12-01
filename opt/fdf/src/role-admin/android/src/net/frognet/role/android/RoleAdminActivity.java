// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package net.frognet.role.android;

import android.app.Activity;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.util.Log;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import net.frognet.ram.Json;
import net.frognet.role.RoleAdminCore;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Map;

/**
 * [ROLE_ADMIN_BASE_V1] the Admin app of a Role on the phone: the base's page (assets/ui) with the Role's own layer and
 * splash beside it, and the base's core (RoleAdminCore), as the Windows Admin app (desktop/RoleAdminMain) has them --
 * the page sends lines to the core (rtNative.send), the core answers the page (rtDeliver). What the Role is comes
 * from the role.json packed with the page (assets/ui/role.json). On the node's LAN it reaches the node's door by its
 * address, and each RAM host's stats where the door says the RAM is served. It keeps the node and the admin's user
 * name in its preferences; never the password.
 */
public final class RoleAdminActivity extends Activity {
    private WebView web;
    private RoleAdminCore core;
    private SharedPreferences prefs;
    private Map<String, Object> role = Json.o();

    public final class Bridge {
        @JavascriptInterface public void send(final String line) {
            try {
                Map<String, Object> m = Json.obj(Json.parse(line));
                if ("connect".equals(Json.str(m.get("op"))))
                    prefs.edit().putString("door", Json.str(m.get("door"))).putString("user", Json.str(m.get("user"))).apply();
            } catch (Exception ignored) { }
            new Thread(new Runnable() { public void run() { core.handle(line); } }, "role-admin-core").start();
        }
    }

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("role-admin", MODE_PRIVATE);
        try {
            InputStream in = getAssets().open("ui/role.json"); ByteArrayOutputStream o = new ByteArrayOutputStream(); byte[] k = new byte[8192]; int n;
            try { while ((n = in.read(k)) > 0) o.write(k, 0, n); } finally { in.close(); }
            role = Json.obj(Json.parse(new String(o.toByteArray(), StandardCharsets.UTF_8)));
        } catch (Exception e) { Log.e("RoleAdmin", "no ui/role.json in this app: " + e); }
        final String id = Json.str(role.get("role")), name = Json.str(role.get("name")).isEmpty() ? id : Json.str(role.get("name"));
        web = new WebView(this);
        WebSettings s = web.getSettings(); s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true);
        core = new RoleAdminCore(new RoleAdminCore.Ui() { public void deliver(final String json) {
            runOnUiThread(new Runnable() { public void run() { web.evaluateJavascript("rtDeliver(" + Json.quote(json) + ")", null); } });
        } });
        web.addJavascriptInterface(new Bridge(), "rtNative");
        web.setWebViewClient(new WebViewClient() { @Override public void onPageFinished(WebView v, String url) {
            v.evaluateJavascript("rtInit(" + Json.write(Json.o("door", prefs.getString("door", ""), "user", prefs.getString("user", ""),
                    "role", id, "name", name, "build", RoleAdminCore.BUILD, "lockRole", !id.isEmpty(),
                    "splash", Json.obj(Json.obj(role.get("installer")).get("splash")))) + ")", null);
        } });
        setContentView(web);
        web.loadUrl("file:///android_asset/ui/index.html");
        Log.i("RoleAdmin", name + " -- Admin " + RoleAdminCore.BUILD + " " + getPackageName());   // [APP_SAYS_ITS_BUILD_V1]
    }

    @Override protected void onDestroy() { core.close(); super.onDestroy(); }
}
