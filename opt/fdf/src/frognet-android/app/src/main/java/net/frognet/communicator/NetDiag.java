// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package net.frognet.communicator;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.TrafficStats;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.PowerManager;
import android.os.Process;

/**
 * [DIAG-NET] 29 Nov 2026 (John: "fully instrument the paths so I only have to do this once. Not just the expected path
 * -- all of them"). What is under the call's two connections on this phone, said once a second for as long as the app
 * is up and at once when it changes: the network the phone is on and what it says of itself (kind, the link's own
 * estimate of its speed each way, whether it is validated), the radio (signal, link speed each way, frequency), the
 * bytes and packets that have actually left and entered this app at the IP layer (to set beside what the planes say
 * the socket accepted), every change of network, and the phone's own state (threads, memory, thermal status: a hot
 * phone slows its encoder). Nothing here changes what the app does.
 */
final class NetDiag {
    private final Context ctx;
    private final ConnectivityManager cm;
    private final WifiManager wifi;
    private final PowerManager pm;
    private final int uid = Process.myUid();
    private volatile boolean run = true;
    private ConnectivityManager.NetworkCallback cb;

    NetDiag(Context c) {
        ctx = c.getApplicationContext();
        cm = (ConnectivityManager) ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
        WifiManager w = null;
        try { w = (WifiManager) ctx.getSystemService(Context.WIFI_SERVICE); }
        catch (Throwable t) { Diag.log("[DIAG-NET] the radio is not read on this system: " + t); }   // (a test framework without that service)
        wifi = w;
        pm = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
    }

    void start() {
        try {
            cb = new ConnectivityManager.NetworkCallback() {
                @Override public void onAvailable(Network n) { Diag.log("[DIAG-NET] EVENT the default network is now " + n + " | " + line()); }
                @Override public void onLost(Network n) { Diag.log("[DIAG-NET] EVENT the default network " + n + " is LOST | " + line()); }
                @Override public void onLosing(Network n, int maxMs) { Diag.log("[DIAG-NET] EVENT the default network " + n + " is about to be lost (in at most " + maxMs + " ms)"); }
                @Override public void onUnavailable() { Diag.log("[DIAG-NET] EVENT no network is available"); }
                @Override public void onCapabilitiesChanged(Network n, NetworkCapabilities nc) { Diag.log("[DIAG-NET] EVENT " + n + " capabilities: " + caps(nc)); }
                @Override public void onLinkPropertiesChanged(Network n, LinkProperties lp) { Diag.log("[DIAG-NET] EVENT " + n + " link: " + link(lp)); }
                @Override public void onBlockedStatusChanged(Network n, boolean blocked) { Diag.log("[DIAG-NET] EVENT " + n + " blocked for this app: " + blocked); }
            };
            cm.registerDefaultNetworkCallback(cb);
        } catch (Throwable e) { Diag.log("[DIAG-NET] the network's events are not watched: " + e); }
        Thread t = new Thread(new Runnable() { public void run() {
            while (run) {
                try { Diag.log("[DIAG-NET] " + line()); } catch (Throwable e) { Diag.log("[DIAG-NET] not read: " + e); }
                try { Thread.sleep(1000); } catch (InterruptedException e) { return; }
            }
        } }, "net-diag");
        t.setDaemon(true);
        t.start();
    }

    void stop() {
        run = false;
        try { if (cb != null) cm.unregisterNetworkCallback(cb); } catch (RuntimeException ignored) { }
    }

    private static String caps(NetworkCapabilities nc) {
        if (nc == null) return "(none)";
        StringBuilder t = new StringBuilder();
        if (nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) t.append("wifi ");
        if (nc.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) t.append("cellular ");
        if (nc.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) t.append("vpn ");
        if (nc.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) t.append("ethernet ");
        if (nc.hasTransport(NetworkCapabilities.TRANSPORT_BLUETOOTH)) t.append("bluetooth ");
        return "transport=" + t.toString().trim() + " up_kbps=" + nc.getLinkUpstreamBandwidthKbps() + " down_kbps=" + nc.getLinkDownstreamBandwidthKbps()
            + " validated=" + nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) + " internet=" + nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            + " not_metered=" + nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED) + " not_suspended=" + nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED)
            + " signal=" + nc.getSignalStrength();
    }

    private static String link(LinkProperties lp) {
        if (lp == null) return "(none)";
        return "if=" + lp.getInterfaceName() + " mtu=" + lp.getMtu() + " addrs=" + lp.getLinkAddresses() + " routes=" + lp.getRoutes().size() + " dns=" + lp.getDnsServers();
    }

    @SuppressWarnings("deprecation")
    String line() {
        StringBuilder s = new StringBuilder();
        Network n = cm.getActiveNetwork();
        s.append("net=").append(n).append(' ').append(caps(n == null ? null : cm.getNetworkCapabilities(n)));
        s.append(" | ").append(link(n == null ? null : cm.getLinkProperties(n)));
        try {
            WifiInfo w = wifi == null ? null : wifi.getConnectionInfo();
            if (w != null) s.append(" | radio rssi_dBm=").append(w.getRssi()).append(" link_Mbps=").append(w.getLinkSpeed()).append(" tx_Mbps=").append(w.getTxLinkSpeedMbps())
                    .append(" rx_Mbps=").append(w.getRxLinkSpeedMbps()).append(" freq_MHz=").append(w.getFrequency()).append(" state=").append(w.getSupplicantState());
        } catch (Throwable e) { s.append(" | radio not read: ").append(e); }
        s.append(" | this app at the IP layer: tx_bytes=").append(TrafficStats.getUidTxBytes(uid)).append(" tx_pkts=").append(TrafficStats.getUidTxPackets(uid))
         .append(" rx_bytes=").append(TrafficStats.getUidRxBytes(uid)).append(" rx_pkts=").append(TrafficStats.getUidRxPackets(uid))
         .append(" | the phone: tx_bytes=").append(TrafficStats.getTotalTxBytes()).append(" rx_bytes=").append(TrafficStats.getTotalRxBytes())
         .append(" mobile_tx=").append(TrafficStats.getMobileTxBytes()).append(" mobile_rx=").append(TrafficStats.getMobileRxBytes());
        Runtime r = Runtime.getRuntime();
        s.append(" | threads=").append(Thread.activeCount()).append(" heap_used_kB=").append((r.totalMemory() - r.freeMemory()) / 1024).append(" heap_max_kB=").append(r.maxMemory() / 1024);
        try { s.append(" thermal=").append(pm.getCurrentThermalStatus()).append(" power_save=").append(pm.isPowerSaveMode()).append(" interactive=").append(pm.isInteractive())
               .append(" doze=").append(pm.isDeviceIdleMode()); }
        catch (Throwable e) { s.append(" power not read: ").append(e); }
        return s.toString();
    }
}
