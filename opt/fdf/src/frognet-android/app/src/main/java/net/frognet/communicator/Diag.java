// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package net.frognet.communicator;

import android.util.Log;

import java.text.SimpleDateFormat;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/** The app's own log: every line to logcat (tag FrogComms) AND to a ring the Diagnostics screen shows, so what the phone
 *  did is readable on the phone itself, no adb needed. The build is the first line. */
public final class Diag {
    public static final String BUILD = "comms-android-2026-11-29-r15-diag";   // r14: the frame of channel-frame-v15: this phone keeps its secrets encoded with its own value (a secret it already holds is encoded at its first read; Import secret refuses a machine's stored copy); a sender states its number at each switch and a receiver moves its secret forward up to 100 steps to open it. r13: a call is joined at this phone's own address for the media server, whatever address the offer carries. r12: the phone always speaks the frame (the switch that turned it off is gone). r11: a raised link restores the picture at once (the ladder restarts at the size the link affords); a call the media server would refuse (sealed, this phone not speaking the frame) is not made and says why. r10: the Communicator used is the one on the SystemRam's node (the where cell that says at=systemram), not the first listed. r9: the scanned code is a FrogNet QR code holding a short fdfsec1 line. r8: Scan secret (a QR code on a machine that holds it), Reset this phone. r7: cipher, key, protocol and memory switched from the call; the Stats show the channel; a call ends when the other person leaves
    private static final ArrayDeque<String> RING = new ArrayDeque<String>();
    private static final int MAX = 6000;                 // [DIAG-APP] r15: the once-a-second lines must not push a call's story out of the Log tab
    private static final SimpleDateFormat TS = new SimpleDateFormat("HH:mm:ss.SSS", Locale.ROOT);

    private Diag() { }

    public static void log(String s) {
        Log.i("FrogComms", s);
        String line;
        synchronized (TS) { line = TS.format(new Date()) + " " + s; }
        synchronized (RING) {
            RING.addLast(line);
            while (RING.size() > MAX) RING.pollFirst();
        }
    }

    public static List<String> lines() {
        synchronized (RING) { return new ArrayList<String>(RING); }
    }
}
