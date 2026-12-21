// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
import org.frognet.kafka.RibbitMemory;

/** Writes its own cell (kafka, pid, <name>) COUNT times and prints the id each write was given, one per line. */
public class WriteIds {
    public static void main(String[] args) {
        String name = args[0];
        int count = Integer.parseInt(args[1]);
        RibbitMemory memory = RibbitMemory.shared();
        StringBuilder out = new StringBuilder();
        for (int n = 0; n < count; n++) out.append(memory.write("kafka", "pid", name, "{}")).append('\n');
        System.out.print(out);
    }
}
