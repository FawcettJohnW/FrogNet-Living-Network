// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
// RoleDevHost UI_DIR PORT INIT_JSON -- [ROLE_ADMIN_BASE_V1] the Admin app's real core and its real page, for the tests
// only: the page is served to a browser here, and the bridge the desktop and the phone give it (rtNative.send,
// rtDeliver) is carried over HTTP: POST /send is a line to the core, GET /recv?after=N is held until the core has
// said something past N. Nothing else differs from the apps.
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import net.frognet.role.RoleAdminCore;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

public class RoleDevHost {
    static final List<String> lines = new ArrayList<>();
    public static void main(String[] a) throws Exception {
        final Path ui = Paths.get(a[0]); final String init = a[2];
        final RoleAdminCore core = new RoleAdminCore(l -> { synchronized (lines) { lines.add(l); lines.notifyAll(); } });
        HttpServer s = HttpServer.create(new InetSocketAddress("127.0.0.1", Integer.parseInt(a[1])), 0);
        s.setExecutor(java.util.concurrent.Executors.newCachedThreadPool());
        s.createContext("/send", x -> { String l = new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            new Thread(() -> core.handle(l)).start(); reply(x, 200, "ok".getBytes(), "text/plain"); });
        s.createContext("/recv", x -> {
            int after = Integer.parseInt(x.getRequestURI().getQuery().replace("after=", ""));
            List<String> out = new ArrayList<>(); long end = System.currentTimeMillis() + 25000;
            synchronized (lines) {
                while (lines.size() <= after && System.currentTimeMillis() < end) try { lines.wait(1000); } catch (InterruptedException e) { }
                out.addAll(lines.subList(Math.min(after, lines.size()), lines.size()));
            }
            reply(x, 200, ("[" + String.join(",", out) + "]").getBytes(StandardCharsets.UTF_8), "application/json"); });
        s.createContext("/", x -> {
            String p = x.getRequestURI().getPath(); if (p.equals("/")) p = "/index.html";
            Path f = ui.resolve(p.substring(1)).normalize();
            if (!f.startsWith(ui) || !Files.exists(f)) { reply(x, 404, "no".getBytes(), "text/plain"); return; }
            String type = p.endsWith(".js") ? "text/javascript" : p.endsWith(".svg") ? "image/svg+xml" : p.endsWith(".png") ? "image/png" : "text/html";
            byte[] b = Files.readAllBytes(f);
            if (p.equals("/index.html")) b = new String(b, StandardCharsets.UTF_8).replace("<script src=\"role.js\" onerror=\"void 0\"></script>",
                "<script src=\"role.js\" onerror=\"void 0\"></script><script>window.rtNative={send:(l)=>fetch('/send',{method:'POST',body:l})};" +
                "window.addEventListener('load',async()=>{let n=0;rtInit(" + init + ");for(;;){try{const r=await (await fetch('/recv?after='+n)).json();" +
                "for(const l of r){n++;rtDeliver(l)}}catch(e){await new Promise(z=>setTimeout(z,500))}}})</script>").getBytes(StandardCharsets.UTF_8);
            reply(x, 200, b, type); });
        s.start(); System.out.println("role devhost on " + a[1]); System.out.flush();
    }
    static void reply(HttpExchange x, int c, byte[] b, String type) throws IOException {
        x.getResponseHeaders().set("Content-Type", type); x.sendResponseHeaders(c, b.length); x.getResponseBody().write(b); x.close();
    }
}
