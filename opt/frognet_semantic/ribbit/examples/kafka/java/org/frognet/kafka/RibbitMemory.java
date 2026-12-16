// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package org.frognet.kafka;

import com.sun.jna.Library;
import com.sun.jna.Native;
import com.sun.jna.Pointer;
import com.sun.jna.ptr.PointerByReference;

/**
 * The Kafka Role's memory, as the Java broker sees it during phase 1: cells written and read in place of a
 * conversation between the broker's own parts. It loads build/libkafka_ribbit.so (the C++ Ribbit client) and opens
 * one session to the RAM host named by the environment variable RIBBIT_RAM (host:port).
 *
 * Nothing here falls back. No RIBBIT_RAM, an unreachable host or a refused call is an exception that names it.
 */
public final class RibbitMemory {
    private interface Lib extends Library {
        Pointer kafka_ribbit_open(String host, int port, PointerByReference error);
        long kafka_ribbit_write(Pointer handle, String service, String variable, String instance, String bagJson,
                                PointerByReference error);
        Pointer kafka_ribbit_read(Pointer handle, String service, String variable, String instance, long after,
                                  double waitSeconds, PointerByReference error);
        void kafka_ribbit_free(Pointer text);
        void kafka_ribbit_close(Pointer handle);
    }

    private static final Lib LIB = Native.load("kafka_ribbit", Lib.class);
    private static volatile RibbitMemory shared;

    private final Pointer handle;
    private final String where;

    private RibbitMemory(String host, int port) {
        PointerByReference error = new PointerByReference();
        this.handle = LIB.kafka_ribbit_open(host, port, error);
        this.where = host + ":" + port;
        if (handle == null) throw new IllegalStateException(take(error));
    }

    /** The broker's one session, opened on first use from RIBBIT_RAM. */
    public static RibbitMemory shared() {
        RibbitMemory memory = shared;
        if (memory == null) {
            synchronized (RibbitMemory.class) {
                if (shared == null) {
                    String ram = System.getenv("RIBBIT_RAM");
                    if (ram == null || ram.lastIndexOf(':') < 1)
                        throw new IllegalStateException("RIBBIT_RAM is not set to host:port; the broker has no memory to use");
                    int colon = ram.lastIndexOf(':');
                    shared = new RibbitMemory(ram.substring(0, colon), Integer.parseInt(ram.substring(colon + 1)));
                }
                memory = shared;
            }
        }
        return memory;
    }

    /** Writes the cell and returns its id: its place in the variable's own write order in the memory. */
    public long write(String service, String variable, String instance, String bagJson) {
        PointerByReference error = new PointerByReference();
        long id = LIB.kafka_ribbit_write(handle, service, variable, instance, bagJson, error);
        if (id < 0) throw new IllegalStateException("memory at " + where + ": " + take(error));
        return id;
    }

    /**
     * Reads cells as a JSON array's text. An empty instance reads the variable's family. With after >= 0 and
     * waitSeconds > 0 the host holds the read until something is written past after.
     */
    public String read(String service, String variable, String instance, long after, double waitSeconds) {
        PointerByReference error = new PointerByReference();
        Pointer text = LIB.kafka_ribbit_read(handle, service, variable, instance, after, waitSeconds, error);
        if (text == null) throw new IllegalStateException("memory at " + where + ": " + take(error));
        try { return text.getString(0, "UTF-8"); } finally { LIB.kafka_ribbit_free(text); }
    }

    private static String take(PointerByReference error) {
        Pointer p = error.getValue();
        if (p == null) return "the call failed and gave no reason";
        try { return p.getString(0, "UTF-8"); } finally { LIB.kafka_ribbit_free(p); }
    }
}
