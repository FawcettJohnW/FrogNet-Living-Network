// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// measure_session_fairness.cpp -- what the sessions with little to do get from the RAM host while one session has a
// great deal queued. John, 1 Dec 2026: "We do not dominate cores any more than we do the wire."
//
//     g++ -std=c++20 -O2 -pthread -Iinclude tests/measure_session_fairness.cpp bin/frogram.o bin/ram_client.o src/lf_ebr.cpp -o bin/measure-session-fairness -llz4 -lcrypto
//     bin/ribbit-ram --listen 127.0.0.1:8941 &
//     bin/measure-session-fairness 127.0.0.1 8941 [busy sessions, default 4] [writes each, default 150000] [quiet sessions, default 4]
//
// Each busy session puts all its writes in at once and then reads its last one back, which the host answers in the
// session's order, so the read's return is the moment the host finished that session. While they run, each quiet
// session reads one cell, waits for the answer, and reads again. Reported: the busy sessions' writes a second, and
// the quiet sessions' round trips (how many, median, 99th percentile, slowest).
#include "frogram.hpp"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <thread>
#include <vector>

static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

int main(int argc, char** argv) {
    if (argc < 3) { std::fprintf(stderr, "usage: %s host port [busy] [writes] [quiet]\n", argv[0]); return 2; }
    const std::string host = argv[1]; const int port = std::atoi(argv[2]);
    const int busy = argc > 3 ? std::atoi(argv[3]) : 4, writes = argc > 4 ? std::atoi(argv[4]) : 150000, quiet = argc > 5 ? std::atoi(argv[5]) : 4;
    const std::string api = "/ram.php";
    std::atomic<int> busy_left{busy};
    std::vector<double> busy_s(size_t(busy), 0.0);
    std::vector<std::vector<double>> trips{size_t(quiet)};
    std::vector<std::thread> ts;
    { frogram::Session s(host, port, api); frogram::Memory m(s, api); m.write_nowait("fair", "quiet", "cell", "{\"v\":1}"); m.read("fair", "quiet", "cell"); }
    const double t0 = now();
    for (int b = 0; b < busy; ++b) ts.emplace_back([&, b] {
        frogram::Session s(host, port, api); frogram::Memory m(s, api);
        const std::string var = "busy" + std::to_string(b);
        for (int i = 0; i < writes; ++i) m.write_nowait("fair", var, std::to_string(i % 2000), "{\"v\":" + std::to_string(i) + "}");
        m.read("fair", var, "0");                               // answered after every write before it: the host is done with this session
        busy_s[size_t(b)] = now() - t0;
        busy_left.fetch_sub(1);
    });
    for (int q = 0; q < quiet; ++q) ts.emplace_back([&, q] {
        frogram::Session s(host, port, api); frogram::Memory m(s, api);
        while (busy_left.load() > 0) {
            const double a = now();
            m.read("fair", "quiet", "cell");
            trips[size_t(q)].push_back((now() - a) * 1000.0);
        }
    });
    for (auto& t : ts) t.join();
    const double all = *std::max_element(busy_s.begin(), busy_s.end());
    std::vector<double> v; for (auto& t : trips) v.insert(v.end(), t.begin(), t.end());
    std::sort(v.begin(), v.end());
    auto at = [&](double p) { return v.empty() ? 0.0 : v[std::min(v.size() - 1, size_t(p * double(v.size())))]; };
    std::printf("busy sessions %d, %d writes each: all done in %.2f s, %.0f writes a second; first done %.2f s, last %.2f s\n",
                busy, writes, all, double(busy) * writes / all, *std::min_element(busy_s.begin(), busy_s.end()), all);
    std::printf("quiet sessions %d: %zu round trips, %.0f a second each; median %.2f ms, 99th %.2f ms, slowest %.2f ms\n",
                quiet, v.size(), quiet ? double(v.size()) / quiet / all : 0.0, at(0.5), at(0.99), v.empty() ? 0.0 : v.back());
    return 0;
}
