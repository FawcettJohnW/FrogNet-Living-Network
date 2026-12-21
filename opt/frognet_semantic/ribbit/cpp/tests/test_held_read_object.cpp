// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// test_held_read_object.cpp -- [A_HELD_READ_IS_AN_OBJECT_V1] oracle: a held read that is an object hooked to a family
// (ramm::HeldRead, Memory::hold), in both kinds the platform supports.
//   The platform's kind (fired() only; fire() is the platform's):
//     1  every write to the family is read: after the writers end, the object has read all of them
//     2  fired() is never running twice at once for one object, and runs fewer times than there were writes
//     3  the writer is released: writes return while fired() is still reading
//     4  a read that is waiting is no thread: 100,000 objects hooked to 100,000 families start none
//     5  a write to one family fires that family's object and no other
//     6  an unhooked object is not fired again, and the family has no reader
//   A Role's own kind (fire() is the Role's):
//     7  what a write does is the Role's: here fired() runs where the write is, once for every write
//     8  the two kinds on one family: each write fires both
//   One read on a generic family:
//     9  one object holds one read on a whole service; writes to 1,000 variables and instances of it are each given to
//        it once, each carrying its own variable and instance
#include "ram_memory.hpp"
#include <cstdio>
#include <fstream>
#include <set>
#include <thread>
// The objects here are never freed, as an object in a RAM host is not: a fired() already handed to a thread may run after unhook.
using namespace ramm;
static int fails = 0;
static void check(bool ok, const std::string& what) { std::printf("%s %s\n", ok ? "PASS" : "FAIL", what.c_str()); if (!ok) ++fails; }
static int threads_now() { std::ifstream f("/proc/self/status"); std::string k; while (f >> k) if (k == "Threads:") { int n; f >> n; return n; } return -1; }
static void until(const std::function<bool()>& so) { for (int k = 0; k < 20000 && !so(); ++k) std::this_thread::sleep_for(std::chrono::milliseconds(1)); }

static Memory* the_memory = nullptr;
#define mem (*the_memory)
// the platform's kind: it reads its family from where it stopped
struct Reads : HeldRead {
    std::string v; Memory::Cursor at; std::atomic<int> runs{0}, in_flight{0}, twice{0}; std::atomic<size_t> read{0}; int slow_ms = 0;
    std::set<std::string> which;                                  // variable/instance of each cell it was given
    explicit Reads(std::string var) : v(std::move(var)), at(mem.cursor("svc", v, "", 0)) {}
    Hook* hold() { return Memory::hold(at, this); }
    void fired() override {
        if (in_flight.fetch_add(1) != 0) twice.fetch_add(1);
        runs.fetch_add(1);
        if (slow_ms) std::this_thread::sleep_for(std::chrono::milliseconds(slow_ms));
        std::vector<Cell> given; mem.read(at, given);
        for (const Cell& c : given) { which.insert(c.variable + "/" + c.instance); read.fetch_add(1); }
        in_flight.fetch_sub(1);
    }
};
// a Role's own kind: what a write does is the Role's. Here: read where the write is.
struct ReadsWhereTheWriteIs : Reads {
    using Reads::Reads;
    std::atomic<int> fires{0};
    void fire() override { fires.fetch_add(1); fired(); }
};

int main() {
    the_memory = new Memory;
    const int W = 4, N = 5000;
    {   Reads& r = *new Reads("a"); Hook* h = r.hold();
        std::vector<std::thread> ws;
        for (int w = 0; w < W; ++w) ws.emplace_back([w] { for (int k = 0; k < N; ++k) mem.write("svc", "a", "w" + std::to_string(w) + "." + std::to_string(k), "{\"k\":1}", 0.0); });
        for (auto& t : ws) t.join();
        until([&] { return r.read.load() == size_t(W * N); });
        check(r.read.load() == size_t(W * N), "1 every write is read: " + std::to_string(r.read.load()) + " of " + std::to_string(W * N));
        check(r.twice.load() == 0 && r.runs.load() >= 1 && r.runs.load() < W * N, "2 fired() never ran twice at once, and ran " + std::to_string(r.runs.load()) + " times for " + std::to_string(W * N) + " writes");
        Memory::unhook(h);
    }
    {   Reads& r = *new Reads("b"); r.slow_ms = 300; Hook* h = r.hold();
        const auto t0 = std::chrono::steady_clock::now();
        for (int k = 0; k < 100; ++k) mem.write("svc", "b", "i" + std::to_string(k), "{}", 0.0);
        const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - t0).count();
        const size_t read_then = r.read.load();
        until([&] { return r.read.load() == 100; });
        check(ms < 300 && read_then < 100 && r.read.load() == 100, "3 the writer is released: 100 writes returned in " + std::to_string(ms) + " ms while a 300 ms read had read " + std::to_string(read_then) + "; all 100 were read after");
        Memory::unhook(h);
    }
    {   const int M = 100000; const int before = threads_now();
        std::vector<Reads*> rs; std::vector<Hook*> hs; rs.reserve(M); hs.reserve(M);
        for (int k = 0; k < M; ++k) { rs.push_back(new Reads("m" + std::to_string(k))); hs.push_back(rs.back()->hold()); }
        const int held = threads_now();
        check(held <= before, "4 100,000 reads held on 100,000 families: threads " + std::to_string(before) + " before, " + std::to_string(held) + " while they wait");
        for (int k = 0; k < M; k += 100) mem.write("svc", "m" + std::to_string(k), "x", "{}", 0.0);
        until([&] { size_t n = 0; for (int k = 0; k < M; k += 100) n += rs[k]->read.load(); return n == size_t(M / 100); });
        size_t right = 0, wrong = 0;
        for (int k = 0; k < M; ++k) { if (k % 100 == 0) right += rs[k]->read.load() == 1; else wrong += rs[k]->runs.load(); }
        check(right == size_t(M / 100) && wrong == 0, "5 1,000 families written: their 1,000 objects each read their one write, and the other 99,000 were not fired (" + std::to_string(wrong) + ")");
        for (Hook* h : hs) Memory::unhook(h);
        const int runs_then = rs[0]->runs.load();
        mem.write("svc", "m0", "y", "{}", 0.0);
        std::this_thread::sleep_for(std::chrono::milliseconds(200));
        check(rs[0]->runs.load() == runs_then && mem.match("svc", "m0", "", 0, 1 << 30, 0.0).size() == 2,
              "6 unhooked: a later write to its family is written and does not fire it");
    }
    {   ReadsWhereTheWriteIs& own = *new ReadsWhereTheWriteIs("c"); Reads& plat = *new Reads("c"); Hook* h1 = own.hold(); Hook* h2 = plat.hold();
        const std::thread::id me = std::this_thread::get_id(); (void)me;
        for (int k = 0; k < 1000; ++k) mem.write("svc", "c", "i" + std::to_string(k), "{}", 0.0);
        const size_t own_read_at_once = own.read.load();
        until([&] { return plat.read.load() == 1000; });
        check(own.fires.load() == 1000 && own.runs.load() == 1000 && own_read_at_once == 1000, "7 a Role's own kind: its fire() ran fired() where the write was, once for each of 1,000 writes, all read before the last write returned");
        check(plat.read.load() == 1000 && plat.runs.load() <= 1000 && plat.twice.load() == 0, "8 both kinds on one family: the platform's kind read the same 1,000 writes in " + std::to_string(plat.runs.load()) + " runs");
        Memory::unhook(h1); Memory::unhook(h2);
    }
    {   struct Generic : Reads { Generic() : Reads("") { at = mem.cursor("gen", "", "", 0); } };
        Generic& g = *new Generic; Hook* h = g.hold(); const int before = threads_now();
        std::set<std::string> written;
        for (int k = 0; k < 1000; ++k) { const std::string v = "v" + std::to_string(k % 10), i = "i" + std::to_string(k); mem.write("gen", v, i, "{}", 0.0); written.insert(v + "/" + i); }
        until([&] { return g.read.load() == 1000; });
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        check(g.read.load() == 1000 && g.which == written && threads_now() <= before + 1, "9 one read on a whole service: 1,000 writes to 10 variables and 1,000 instances were each given to it once, carrying their variable and instance, in " + std::to_string(g.runs.load()) + " runs");
        Memory::unhook(h);
    }
    std::printf("%s\n", fails ? "FAILED" : "ALL PASS");
    return fails ? 1 : 0;
}
