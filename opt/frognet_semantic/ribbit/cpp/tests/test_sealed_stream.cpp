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
    std::mt19937 rng(20261129);
    const std::string role = "mediahost", secret(48, 's');
    {   // 1: both ends hold the secret and neither was given a setting: sealed from the first byte
        const std::string d_ram = dir_with(role, secret, 0), d_app = dir_with(role, secret, 0);
        int tap[2]; socketpair(AF_UNIX, SOCK_STREAM, 0, tap);
        Stream w(tap[0], true, role, "ram", "", d_app);
        std::string opening("\x21\x02", 2); opening += blob(rng, 32);      // [A_KEY_IS_ONE_CONNECTIONS_V1] the far end's opening
        ::send(tap[1], opening.data(), opening.size(), 0);
        const std::string hello = "FNW1 HELLO token-in-the-clear-would-be-here";
        w.send_all(hello);
        char raw[4096]; const ssize_t n = ::recv(tap[1], raw, sizeof raw, 0);
        const std::string on_wire(raw, n > 0 ? size_t(n) : 0);
        check(n > 0 && on_wire.find("HELLO") == std::string::npos && on_wire.find(role) == std::string::npos && on_wire.find("TCP") == std::string::npos,
              "1 the first bytes on the connection are sealed: no name of the Role, no protocol word, nothing of what was written (" + std::to_string(n) + " bytes)");
        close(tap[0]); close(tap[1]);
        Pair p(role, d_ram, d_app);
        check(both_ways(p, rng, 50, 4000) && p.app->running().find("sealed=true") != std::string::npos,
              "1 no setting at either end: 50 pieces each way arrive whole, sealed with the key each end holds (" + p.app->running() + ")");
    }
    for (long behind : {3L, 100L}) {   // 2: the app's secret is behind the RAM's
        const std::string d_ram = dir_with(role, secret, behind), d_app = dir_with(role, secret, 0);
        std::optional<Setting> proved;
        {
            Pair p(role, d_ram, d_app);
            std::thread r([&] { char c; p.ram->recv_n(&c, 1); });
            char c = 'h'; p.app->send_all(&c, 1);
            r.join(); ::shutdown(p.fd[0], SHUT_RDWR);          // the memory's program closes a connection whose read failed
            char back; const bool got = p.app->recv_n(&back, 1);
            check(!got && p.said_by(0, "opens under no key") && p.said_by(0, "HERE said") && p.said_by(1, "moved forward " + std::to_string(behind) + " step"),
                  "2 the app's secret is " + std::to_string(behind) + " step(s) behind: its first piece does not open at the RAM, the RAM says HERE under its key and ends "
                  "the connection, and the app moves its secret forward");
        }
        Pair q(role, d_ram, d_app);
        q.app->setting(sealed(1, "aes-256-gcm", behind));      // what the registry keeps for the process and gives its next connection
        check(both_ways(q, rng, 20, 2000), "2 and on its next connection, at that step, 20 pieces each way arrive whole");
    }
    {   // 3: the key and the cipher change under traffic, each end hearing at a different moment
        const std::string d_ram = dir_with(role, secret, 0), d_app = dir_with(role, secret, 0);
        Pair p(role, d_ram, d_app);
        bool ok = both_ways(p, rng, 10, 2000);
        const char* ciphers[] = {"chacha20-poly1305", "aes-256-gcm"};
        for (int k = 1; k <= 6 && ok; ++k) {
            const Setting s = sealed(900 + uint64_t(k), ciphers[k % 2], (k + 1) / 2);
            Stream* first = k % 2 ? p.ram.get() : p.app.get(); Stream* second = k % 2 ? p.app.get() : p.ram.get();
            first->setting(s); ok = ok && both_ways(p, rng, 10, 2000);
            second->setting(s); ok = ok && both_ways(p, rng, 10, 2000);
        }
        check(ok, "3 six changes of key and cipher under traffic, one end told before the other each time: every piece both ways arrives whole (" + p.app->running() + ")");
        Setting plain; plain.number = 0;
        p.app->setting(plain); p.ram->setting(plain);
        check(both_ways(p, rng, 10, 2000) && p.app->running().find("sealed=true") != std::string::npos,
              "3 a setting that says not sealed does not unseal this connection: it has no unsealed state (" + p.app->running() + ")");
    }
    {   // 4: a connection the opener only writes
        const std::string d_ram = dir_with(role, secret, 0), d_app = dir_with(role, secret, 0);
        Pair p(role, d_ram, d_app);
        std::string all, got; bool ok = true, rd = true;
        std::vector<std::string> pieces; for (int i = 0; i < 2000; ++i) { pieces.push_back(blob(rng, 1 + rng() % 600)); all += pieces.back(); }
        got.resize(all.size());
        std::thread r([&] { rd = p.ram->recv_n(&got[0], got.size()); });
        for (auto& m : pieces) ok = ok && p.app->send_all(m);
        r.join();
        check(ok && rd && got == all, "4 a connection the opener only writes: 2000 sealed pieces arrive whole");
    }
    {   // 5: the app holds another secret
        const std::string d_ram = dir_with(role, secret, 0), d_app = dir_with(role, std::string(48, 'x'), 0);
        Pair p(role, d_ram, d_app);
        std::thread r([&] { char c; p.ram->recv_n(&c, 1); });
        char c = 'h'; p.app->send_all(&c, 1); r.join(); ::shutdown(p.fd[0], SHUT_RDWR);
        char back; const bool got = p.app->recv_n(&back, 1);
        check(!got && p.said_by(0, "opens under no key") && !p.said_by(1, "moved forward"), "5 an app with another secret: nothing of it opens at the RAM, and what the RAM says opens nothing at the app");
    }
    {   // 6: what is not the frame is not taken
        const std::string d_ram = dir_with(role, secret, 0);
        int fd[2]; socketpair(AF_UNIX, SOCK_STREAM, 0, fd);
        Stream ram(fd[0], false, role, "someone", "", d_ram);
        const std::string http = "GET /comms-api/read?service=communicator&var=presence HTTP/1.1\r\nHost: 10.170.170.1:8800\r\nAccept: */*\r\nUser-Agent: curl\r\n\r\n";
        ::send(fd[1], http.data(), http.size(), 0);
        char c; const bool got = ram.recv_n(&c, 1);
        check(!got && !ram.why().empty(), "6 plain HTTP to a memory under the frame is not taken: " + ram.why().substr(0, 90));
        close(fd[0]); close(fd[1]);
    }
    std::printf("%s  %s\n", fails ? "RESULT FAIL" : "RESULT PASS", sealed_stream::BUILD);
    return fails ? 1 : 0;
}
