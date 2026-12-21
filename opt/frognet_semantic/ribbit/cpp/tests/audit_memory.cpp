/***************************************************************
 *  Copyright (C) 2016-2026 Fawcett Innovations LLC            *
 *                                                             *
 *  SPDX-License-Identifier: GPL-2.0-only                      *
 *                                                             *
 *  This program is free software; you can redistribute it     *
 *  and/or modify it under the terms of the GNU General Public *
 *  License as published by the Free Software Foundation;      *
 *  version 2 of the License, and no other version.            *
 *                                                             *
 *  This program is distributed in the hope that it will be    *
 *  useful, but WITHOUT ANY WARRANTY; without even the implied *
 *  warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR    *
 *  PURPOSE.  See the GNU General Public License for details.  *
 *                                                             *
 *  See COPYRIGHT and LICENSE at the root of this tree.        *
 **************************************************************/
// audit_memory.cpp -- audit of ram_memory.hpp, 11-12 Dec 2026: three stress tests, one a finding.
//   ./audit_memory freed        F1: a reader of a family's log is handed a row value that was already retired
//   ./audit_memory wrong-row    F2: match() on a cell still landing gives an id that is another cell's; remove() by it removes that other cell
//   ./audit_memory two-writers  F3: two threads landing on one row: the log's order is not the row's order
#include "ram_memory.hpp"
#include <cstdio>
#include <cstring>
#include <thread>
using namespace ramm;
static double now() { return 1.0; }

static int freed() {
    // One writer rewrites one row. Readers read the family's log from its beginning. A value handed to a reader must
    // be the row's current value or the one the current value replaced (which is kept while the new one lands).
    // Each value carries its write's number; the writer says the newest number it has STARTED. A reader given a
    // value more than one behind the newest started when its read BEGAN was handed a value retired before that
    // read's epoch began: freed, or about to be. (Under -fsanitize=address the same run reports heap-use-after-free.)
    Memory m; std::atomic<bool> stop{false}; std::atomic<uint64_t> started{0}, stale{0}, reads{0}, worst{0};
    std::thread w([&] { for (uint64_t n = 1; !stop.load(); ++n) { started.store(n); m.write("s", "v", "row", "{\"n\":" + std::to_string(n) + "}", now()); } });
    std::vector<std::thread> rs;
    for (int k = 0; k < 2; ++k) rs.emplace_back([&] {
        while (!stop.load()) {
            const uint64_t before = started.load();
            for (const Cell& c : m.match("s", "v", "", 0, 0, now())) {
                const uint64_t n = strtoull(c.bag.c_str() + 5, nullptr, 10);
                if (n + 1 < before) { stale.fetch_add(1); uint64_t d = before - n, x = worst.load(); while (d > x && !worst.compare_exchange_weak(x, d)) {} }
            }
            reads.fetch_add(1);
        } });
    std::this_thread::sleep_for(std::chrono::seconds(5)); stop.store(true); w.join(); for (auto& t : rs) t.join();
    printf("freed: %llu writes of one row, %llu reads of its family's log from the beginning; a reader was handed a value at least two writes old %llu time(s) (the oldest %llu writes behind)\n",
           (unsigned long long)started.load(), (unsigned long long)reads.load(), (unsigned long long)stale.load(), (unsigned long long)worst.load());
    return stale.load() ? 1 : 0;
}

static int wrong_row() {
    // Thread A rewrites cell a. Thread B rewrites cell b and after each write reads it back: it wrote it, nobody else
    // writes or removes b, so it must be there. Thread R reads cell a by its name and removes it by the id it was given.
    Memory m; std::atomic<bool> stop{false}; std::atomic<uint64_t> missing{0}, bw{0}, removes{0};
    std::thread a([&] { for (uint64_t n = 1; !stop.load(); ++n) m.write("s", "v", "a", "{\"n\":" + std::to_string(n) + "}", now()); });
    std::thread b([&] { for (uint64_t n = 1; !stop.load(); ++n) { m.write("s", "v", "b", "{\"n\":" + std::to_string(n) + "}", now()); bw.fetch_add(1);
                                                                   if (m.match("s", "v", "b", -1, 0, now()).empty()) missing.fetch_add(1); } });
    std::thread r([&] { while (!stop.load()) for (const Cell& c : m.match("s", "v", "a", -1, 0, now())) removes.fetch_add(m.remove("s", "v", c.id, true)); });
    std::this_thread::sleep_for(std::chrono::seconds(5)); stop.store(true); a.join(); b.join(); r.join();
    printf("wrong-row: cell b written %llu times by its one writer and read back each time; it was not there %llu time(s). Nothing removes b: the remover read cell a and removed by the id it was given (%llu removals)\n",
           (unsigned long long)bw.load(), (unsigned long long)missing.load(), (unsigned long long)removes.load());
    return missing.load() ? 1 : 0;
}

static int two_writers() {
    // Two threads write one row, each its own increasing numbers. After they stop, the row's value is the last write to
    // win the row. A reader that followed the family's log is given, last, whatever is last in the log.
    uint64_t differ = 0, rounds = 0;
    const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(5);
    while (std::chrono::steady_clock::now() < until) {
        Memory m; std::atomic<int> go{0};
        auto wr = [&](const char* who) { while (!go.load()) {} for (int n = 1; n <= 50; ++n) m.write("s", "v", "row", std::string("{\"w\":\"") + who + std::to_string(n) + "\"}", now()); };
        std::thread x(wr, "x"), y(wr, "y"); go.store(1); x.join(); y.join();
        const std::vector<Cell> row = m.match("s", "v", "row", -1, 0, now()), log = m.match("s", "v", "", 0, 0, now());
        ++rounds; if (row.empty() || log.empty() || row[0].bag != log.back().bag) ++differ;
    }
    printf("two-writers: %llu rounds of two threads writing one row 50 times each; in %llu the last value a follower of the family's log is given is not the row's value\n",
           (unsigned long long)rounds, (unsigned long long)differ);
    return differ ? 1 : 0;
}

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    if (!strcmp(argv[1], "freed")) return freed();
    if (!strcmp(argv[1], "wrong-row")) return wrong_row();
    if (!strcmp(argv[1], "two-writers")) return two_writers();
    return 2;
}
