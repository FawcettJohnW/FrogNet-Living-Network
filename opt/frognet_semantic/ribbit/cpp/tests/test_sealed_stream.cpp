// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// test_sealed_stream.cpp -- [A_CONNECTION_IS_A_SEALED_STREAM_V1] one socket under the frame, as a byte stream.
//
//     g++ -std=c++17 -O2 -Iinclude tests/test_sealed_stream.cpp src/sealed_stream.cpp src/channel_frame.cpp -o bin/test_sealed_stream -lcrypto -lpthread
//     bin/test_sealed_stream            exit 0 only if every line is PASS
#include "sealed_stream.hpp"
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <random>
#include <thread>
#include <vector>

using channel_frame::Bytes;
using channel_frame::Setting;
using sealed_stream::Stream;

static int fails = 0;
static void check(bool ok, const std::string& what) { std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what.c_str()); if (!ok) ++fails; }

static std::string dir_with(const std::string& role, const std::string& secret, long steps) {
    char t[] = "/tmp/sealed-stream-XXXXXX";
    const std::string d = mkdtemp(t);
    std::ofstream(d + "/" + role, std::ios::binary) << secret;
    if (steps) {
        Bytes s = channel_frame::secret_at(role, -1, d).value;
        for (long k = 1; k <= steps; ++k) s = channel_frame::next_secret(s, role, k);
        channel_frame::keep_secret(role, s, steps, d);
    }
    return d;
}
static std::string blob(std::mt19937& rng, size_t n) { std::string b(n, '\0'); for (auto& c : b) c = char(rng()); return b; }
static Setting sealed(uint64_t number, const std::string& protection, long step) { Setting s; s.number = number; s.protection = protection; s.step = step; return s; }

struct Pair {
    int fd[2];
    std::vector<std::string> said[2];
    std::unique_ptr<Stream> ram, app;
    Pair(const std::string& role, const std::string& d_ram, const std::string& d_app) {
        socketpair(AF_UNIX, SOCK_STREAM, 0, fd);
        ram.reset(new Stream(fd[0], false, role, "app", "node-ram", d_ram, [this](const std::string& t) { said[0].push_back(t); }));
        app.reset(new Stream(fd[1], true, role, "ram", "node-app", d_app, [this](const std::string& t) { said[1].push_back(t); }));
    }
    ~Pair() { close(fd[0]); close(fd[1]); }
    bool said_by(int who, const std::string& part) { for (auto& t : said[who]) if (t.find(part) != std::string::npos) return true; return false; }
};

// `n` blobs each way at once; true when each end read exactly what the other wrote.
static bool both_ways(Pair& p, std::mt19937& rng, int n, size_t biggest) {
    std::vector<std::string> a, b; std::string wa, wb;
    for (int i = 0; i < n; ++i) { a.push_back(blob(rng, 1 + rng() % biggest)); b.push_back(blob(rng, 1 + rng() % biggest)); wa += a.back(); wb += b.back(); }
    std::string ra(wb.size(), '\0'), rb(wa.size(), '\0'); bool ok[4] = {true, true, true, true};
    std::thread t1([&] { for (auto& m : a) ok[0] = ok[0] && p.app->send_all(m); });
    std::thread t2([&] { for (auto& m : b) ok[1] = ok[1] && p.ram->send_all(m); });
    std::thread t3([&] { ok[2] = p.app->recv_n(&ra[0], ra.size()); });
    std::thread t4([&] { ok[3] = p.ram->recv_n(&rb[0], rb.size()); });
    t1.join(); t2.join(); t3.join(); t4.join();
    return ok[0] && ok[1] && ok[2] && ok[3] && ra == wb && rb == wa;
}

int main() {
    std::mt19937 rng(20261128);
    const std::string role = "mediahost", secret = "the Communicator's one secret, on every machine that may use it";

    {   // 1: no setting at either end
        const std::string d = dir_with(role, secret, 0);
        Pair p(role, d, d);
        std::thread r([&] { char c; p.ram->recv_n(&c, 1); p.ram->send_all(&c, 1); });
        const bool g = p.app->greet(5000); char c = 'x', back = 0;
        const bool ok = g && p.app->send_all(&c, 1) && p.app->recv_n(&back, 1) && back == 'x'; r.join();
        check(ok && both_ways(p, rng, 50, 4000), "1 no setting at either end: the greeting is answered and 50 pieces each way arrive whole, not sealed (" + p.app->running() + ")");
    }
    for (long behind : {0L, 3L, 100L}) {   // 2: the RAM is sealed; the app has just started and knows only the secret
        const std::string d_ram = dir_with(role, secret, behind), d_app = dir_with(role, secret, 0);
        Pair p(role, d_ram, d_app);
        p.ram->setting(sealed(880000 + uint64_t(behind), "chacha20-poly1305", behind ? behind : -1));
        std::thread r([&] { char c; p.ram->recv_n(&c, 1); });
        const bool g = p.app->greet(8000); char c = 'h';
        const bool sent = g && p.app->send_all(&c, 1); r.join();
        const bool sealed_now = p.app->running().find("sealed=true") != std::string::npos && p.app->running().find("number=" + std::to_string(880000 + behind)) != std::string::npos;
        check(g && sent && sealed_now && p.said_by(0, "UNSEALED message") && p.said_by(1, "moved forward " + std::to_string(behind) + " step") && both_ways(p, rng, 50, 4000),
              "2 the RAM's end is sealed and the app's end was given no setting, its secret " + std::to_string(behind) + " step(s) behind: its plain greeting is not taken, "
              "it advances its secret until the RAM's NOT OPENED opens, seals, greets again and is answered; then 50 pieces each way arrive whole (" + p.app->running() + ")");
        // 3: the key, the algorithm and the protocol change under traffic, each end hearing at a different moment
        bool ok = true;
        const char* algo[] = {"aes-256-gcm", "chacha20-poly1305"}; const char* drv[] = {"tcp", "chorus", "openqasm"};
        for (int i = 0; i < 6 && ok; ++i) {
            Setting s = sealed(990000 + uint64_t(i), algo[i % 2], behind ? behind : -1); s.driver = drv[i % 3];
            (i % 2 ? p.app : p.ram)->setting(s);
            ok = both_ways(p, rng, 20, 3000);
            (i % 2 ? p.ram : p.app)->setting(s);
            ok = ok && both_ways(p, rng, 20, 3000);
        }
        const std::string big = blob(rng, 3u << 20); std::string got(big.size(), '\0');
        std::thread w([&] { p.app->send_all(big); });
        ok = ok && p.ram->recv_n(&got[0], got.size()) && got == big; w.join();
        check(ok, "3 six changes of key, algorithm and protocol under traffic, one end told before the other each time: every piece both ways arrives whole, "
                  "and one piece of 3 MB (" + p.ram->running() + ")");
    }
    {   // 4: a socket the program only writes
        const std::string d = dir_with(role, secret, 0);
        Pair p(role, d, d);
        p.ram->setting(sealed(4242, "aes-256-gcm", -1)); p.app->setting(sealed(4242, "aes-256-gcm", -1));
        std::string all, got; for (int i = 0; i < 2000; ++i) all += blob(rng, 300);
        got.assign(all.size(), '\0'); bool rd = false;
        std::thread r([&] { rd = p.ram->recv_n(&got[0], got.size()); });
        bool ok = p.app->greet(5000);
        for (int i = 0; i < 2000 && ok; ++i) ok = p.app->send_all(all.data() + size_t(i) * 300, 300);
        r.join();
        check(ok && rd && got == all, "4 a connection the opener only writes: 2000 sealed pieces arrive whole, the far end's calls taken as the writer goes");
    }
    {   // 5: another secret
        Pair p(role, dir_with(role, secret, 0), dir_with(role, "not that secret at all, some other machine's", 0));
        p.ram->setting(sealed(5151, "aes-256-gcm", -1));
        std::thread r([&] { char c; p.ram->recv_n(&c, 1); });
        const bool g = p.app->greet(1500);
        shutdown(p.fd[0], SHUT_RDWR); shutdown(p.fd[1], SHUT_RDWR); r.join();
        check(!g && p.said_by(1, "NOTHING OPENS") && p.said_by(1, "QR code") && p.app->why().find("did not answer") != std::string::npos,
              "5 the app's machine holds another secret: nothing opens, the greeting is never answered, and it says the secret must be taken again from the QR code");
    }
    std::printf("RESULT %s (%s; %s)\n", fails ? "FAIL" : "PASS", sealed_stream::BUILD, channel_frame::BUILD);
    return fails ? 1 : 0;
}
