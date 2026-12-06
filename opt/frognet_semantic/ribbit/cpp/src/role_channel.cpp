// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// role_channel.cpp -- [EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] see role_channel.hpp.
#include "role_channel.hpp"
#include "frogram.hpp"
#include "sealed_stream.hpp"
#include "socket_under.hpp"
#include <algorithm>
#include <atomic>
#include <cctype>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <mutex>
#include <optional>
#include <thread>
#include <vector>
#include <unistd.h>
#ifdef __linux__
#include <sys/inotify.h>
#endif
#include <cerrno>

namespace role_channel {
namespace {
constexpr double HOLD_S = 30.0;                     // the memory holds a read at most this long; it is taken again when it comes back with nothing

struct State {
    std::mutex m; std::condition_variable cv;
    std::string api, host; int port = 0;
    uint64_t opened = 0;                            // counts the sessions this program has opened for the Role
    bool watching = false, named = false;
    std::optional<channel_frame::Setting> held;
    std::atomic<unsigned long long> changes{0};
};
// one for each Role this process has RAM connections of (never destroyed: threads read them until the process ends)
State& st(const std::string& r) {
    static std::mutex m; static std::map<std::string, State*>* all = new std::map<std::string, State*>;
    std::lock_guard<std::mutex> g(m);
    auto it = all->find(r);
    if (it == all->end()) it = all->emplace(r, new State).first;
    return *it->second;
}
// RIBBIT_CHANNEL_ROLES="host:port=role,host:port=role": the Role of each RAM this program talks to, by its address
std::string role_at(const std::string& far) {
    const char* e = std::getenv("RIBBIT_CHANNEL_ROLES");
    if (!e || !*e) return "";
    const std::string all = e;
    for (size_t i = 0; i < all.size(); ) {
        size_t j = all.find(',', i); if (j == std::string::npos) j = all.size();
        const std::string one = all.substr(i, j - i); const size_t eq = one.find('=');
        if (eq != std::string::npos && one.substr(0, eq) == far) { std::string r = one.substr(eq + 1); std::transform(r.begin(), r.end(), r.begin(), [](unsigned char c) { return char(std::tolower(c)); }); return r; }
        i = j + 1;
    }
    return "";
}
thread_local bool t_the_watch = false;              // this thread is the watch: its own session does not move the watch

// What the frame says of itself names the setting's number. The number is not said here: no log carries it.
void say(const std::string& m0) {
    std::string m = m0;
    for (size_t at; (at = m.find(" number=")) != std::string::npos; ) {
        size_t end = at + 8; while (end < m.size() && std::isdigit(static_cast<unsigned char>(m[end]))) ++end;
        m.erase(at, end - at);
    }
    std::fprintf(stderr, "[role-channel] %s %s\n", BUILD, m.c_str()); std::fflush(stderr);
}

std::string secrets_dir() { const char* d = std::getenv("FROGNET_CHANNEL_SECRETS"); return d && *d ? d : channel_frame::DEFAULT_SECRETS; }
std::string sender() {
    try { return channel_frame::fnid_here(); }
    catch (const channel_frame::DoesNotOpen&) { return "ram-" + std::to_string(static_cast<long>(::getpid())); }   // not a node: no FNID file
}
std::string words(const std::optional<channel_frame::Setting>& s) {
    if (!s) return "no setting (tcp, not sealed)";
    return s->driver + (s->number ? ", sealed with " + s->protection : ", not sealed");
}
sealed_stream::Under under_of(const std::string& role) {
    return sealed_stream::Under{role, sender(), secrets_dir(), [](const std::string& m) { say(m); }};
}

std::map<std::string, std::string> fields_of(const frogram::Json& v) {
    std::map<std::string, std::string> f;
    if (v.type != frogram::Json::Obj) return f;
    for (auto& kv : v.o) {
        const frogram::Json& x = kv.second;
        if (x.type == frogram::Json::Str) f[kv.first] = x.s;
        else if (x.type == frogram::Json::Bool) f[kv.first] = x.b ? "true" : "false";
        else if (x.type == frogram::Json::Num && !x.s.empty()) f[kv.first] = x.s;
        // [A_SETTINGS_NUMBER_IS_TAKEN_AS_IT_WAS_WRITTEN_V1] (6 Dec 2026) the number as its Admin's command wrote it, digit
        // for digit. The command draws a 62-bit number; taken through a double, one above 2^53 came out as another
        // number, the check made over the real one did not verify, and the setting was IGNORED. Every sealed setting a
        // node's Admin wrote would have been; none was seen because no RAM host was given a setting before fdf-app r73
        // ([THE_RAM_HOST_IS_GIVEN_THE_SETTING_THE_ADMIN_WROTE_V1]), and the tests wrote numbers of seven digits.
        else if (x.type == frogram::Json::Num) {
            char b[64];
            if (x.n == std::floor(x.n) && std::fabs(x.n) < 9e15) std::snprintf(b, sizeof b, "%lld", static_cast<long long>(x.n));
            else std::snprintf(b, sizeof b, "%.17g", x.n);
            f[kv.first] = b;
        }
    }
    return f;
}

void take(const std::string& r, const std::map<std::string, std::string>& fields) {
    auto& s = st(r);
    const channel_frame::Taken t = channel_frame::take_setting(r, fields, secrets_dir());
    std::optional<channel_frame::Setting> was;
    { std::lock_guard<std::mutex> g(s.m); was = s.held; }
    if (!t.taken) { say("a setting of '" + r + "' is IGNORED: " + t.why + ". This process keeps " + words(was)); return; }
    { std::lock_guard<std::mutex> g(s.m); s.held = t.setting; }
    s.changes++;
    const bool new_key = was && was->number && t.setting.number && was->number != t.setting.number && was->protection == t.setting.protection;
    say("the setting of '" + r + "' is now " + words(t.setting) + (new_key ? " (a new key)" : "")
        + (t.fingerprint.empty() ? " (this machine holds no secret for it)" : " (secret " + t.fingerprint + ")")
        + (t.moved ? "; this machine's secret file moved forward to that step" : "") + ": every RAM connection of this process switches in its own stream");
    sealed_stream::setting(r, t.setting);
}

void watch(std::string r) {
    t_the_watch = true;
    auto& s = st(r);
    uint64_t seen = 0;
    for (;;) {
        std::string host, api; int port = 0;
        {   // the event this waits for: the program opened a session for the Role (the first, or one after its RAM moved)
            std::unique_lock<std::mutex> l(s.m);
            s.cv.wait(l, [&] { return s.opened != seen; });
            seen = s.opened; host = s.host; port = s.port; api = s.api;
        }
        try {
            frogram::Session se(host, port, api);
            frogram::Memory mem(se, api);
            int64_t after = -1;
            for (;;) {
                auto cells = after < 0 ? mem.read(SERVICE, SETTING, "") : mem.read(SERVICE, SETTING, "", after, HOLD_S);
                for (auto& c : cells) {
                    if (int64_t(c.id) > after) after = int64_t(c.id);
                    if (c.instance == r && !c.gone) take(r, fields_of(c.bag));
                }
                if (after < 0) after = 0;
                std::lock_guard<std::mutex> g(s.m);
                if (s.host != host || s.port != port) break;       // the program's sessions are at another address now: read there
                seen = s.opened;
            }
        } catch (const std::exception& e) {
            say("the read of the setting of '" + r + "' in the memory at " + host + ":" + std::to_string(port) + " ended (" + e.what()
                + "). The setting held is kept; the read is taken again when this program next opens a session for the Role");
        }
    }
}

void point_at(const std::string& r, const std::string& api, const std::string& host, int port) {
    auto& s = st(r);
    bool start = false;
    {
        std::lock_guard<std::mutex> g(s.m);
        s.api = api; s.host = host; s.port = port; s.opened++;
        if (!s.watching) { s.watching = true; start = true; }
    }
    if (start) std::thread(watch, r).detach();
    s.cv.notify_all();
}

// ---- a host: the Role's setting, from the file whoever started it keeps, into its own memory
// fdf-app keeps the Role's setting as the network holds it in the file RIBBIT_CHANNEL_SETTING_FILE names, and writes
// the file again when the Role's Admin changes the setting. This writes what the file holds into this RAM as
// (channel, setting, <role>): once when the host starts, and each time the file is written (inotify: the event).
// Every client of this RAM holds a read on that tuple, and so does this host, so each proves it and switches.
void file_to_memory(std::string r, std::string api, std::string host, int port, std::string path) {
#ifdef __linux__
    t_the_watch = true;
    const size_t sl = path.rfind('/');
    const std::string dir = sl == std::string::npos ? "." : path.substr(0, sl), name = sl == std::string::npos ? path : path.substr(sl + 1);
    const int in = inotify_init1(IN_CLOEXEC);
    if (in < 0 || inotify_add_watch(in, dir.c_str(), IN_CLOSE_WRITE | IN_MOVED_TO) < 0) { say("the directory of " + path + " could not be watched: the Role's setting is not taken from that file"); return; }
    std::string last;
    try {
        frogram::Session se(host, port, api);
        frogram::Memory mem(se, api);
        for (;;) {
            std::string text;
            if (FILE* f = std::fopen(path.c_str(), "rb")) { char b[4096]; size_t n; while ((n = std::fread(b, 1, sizeof b, f)) > 0) text.append(b, n); std::fclose(f); }
            if (!text.empty() && text != last) {
                try { (void)frogram::Json::parse(text); mem.write(SERVICE, SETTING, r, text); last = text; say("the setting of '" + r + "' as " + path + " holds it is in this memory now"); }
                catch (const frogram::Refused& e) { say(path + " does not hold a setting (" + e.what() + "): nothing is written"); }
            }
            for (bool mine = false; !mine; ) {                       // held: until that file is written
                alignas(inotify_event) char buf[4096];
                const long n = ::read(in, buf, sizeof buf);
                if (n <= 0) { if (errno == EINTR) continue; say("the watch on " + dir + " ended: the Role's setting is no longer taken from " + path); return; }
                for (long o = 0; o < n; ) { auto* ev = reinterpret_cast<inotify_event*>(buf + o); if (ev->len && name == ev->name) mine = true; o += long(sizeof(inotify_event)) + ev->len; }
            }
        }
    } catch (const std::exception& e) { say(std::string("the session that writes the Role's setting into this memory ended (") + e.what() + ")"); }
#else
    (void)r; (void)api; (void)host; (void)port; (void)path;
#endif
}

// ---- what the RAM host and the client call (socket_under.hpp)
void host_starting(const std::string& r) {
    sealed_stream::host(under_of(r));
    say("this RAM host is the Role '" + r + "': every connection it accepts is under the Role's frame; it answers no plain connection and no HTTP");
}
void host_listening(const std::string& r, const std::string& api, const std::string& host, int port) {
    sealed_stream::under(api, under_of(r));                        // its own read of the setting, in its own memory
    point_at(r, api, host, port);
    const char* f = std::getenv("RIBBIT_CHANNEL_SETTING_FILE");
    if (f && *f) std::thread(file_to_memory, r, api, host, port, std::string(f)).detach();
}
void session_opening(const std::string& api, const std::string& host, int port) {
    if (t_the_watch) return;
    const std::string far = host + ":" + std::to_string(port);
    const std::string by_address = role_at(far);
    const std::string r = by_address.empty() ? role() : by_address;
    if (r.empty()) return;
    auto& s = st(r);
    bool first = false;
    { std::lock_guard<std::mutex> g(s.m); if (!s.named) { s.named = true; first = true; } }
    if (!by_address.empty()) sealed_stream::under_far(far, under_of(r));
    else if (first && !sealed_stream::under_for(api)) sealed_stream::under(api, under_of(r));
    if (first) say("this program's RAM sessions for the Role '" + r + "' are under the Role's frame from the first byte");
    point_at(r, api, host, port);
}

// [A_CHANGE_OF_THE_CHANNEL_IS_RECORDED_V1] every change of what this process runs for a Role, with its time, kept for
// the program to print in its own log (a race's result says which protocol, cipher and key step it ran under, and when
// each changed)
struct News { std::mutex m; std::vector<std::string> lines; };
News& news_kept() { static News* n = new News; return *n; }
std::string full_words(const channel_frame::Setting& s) {
    return s.driver + (s.number ? ", sealed with " + s.protection : ", sealed with " + s.protection + " under the Role's own key (no setting seals it)")
           + (s.step >= 0 ? ", key step " + std::to_string(s.step) : "");
}
void changed(const std::string& r, const channel_frame::Setting& now, bool given) {
    if (r != role_channel::role() && !role_channel::role().empty()) return;
    const long long ms = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::system_clock::now().time_since_epoch()).count();
    char t[48]; std::snprintf(t, sizeof t, "%lld.%03lld", ms / 1000, ms % 1000);
    const std::string how = given ? "the Role's setting was given to this program" : "a frame from the RAM host proved it";
    say("[A_CHANGE_OF_THE_CHANNEL_IS_RECORDED_V1] '" + r + "' runs " + full_words(now) + " from now (" + how + ")");
    auto& n = news_kept(); std::lock_guard<std::mutex> g(n.m);
    n.lines.push_back(std::string(t) + "\t" + full_words(now) + "\t" + how);
}

const int filled = [] {
    sealed_stream::when_changed(changed);
    auto& h = socket_under::hooks();
    h.host_starting = host_starting; h.host_listening = host_listening; h.session_opening = session_opening;
    return 0;
}();
}   // namespace

std::string role() {
    const char* e = std::getenv("RIBBIT_CHANNEL_ROLE");
    std::string r = e ? e : "";
    std::transform(r.begin(), r.end(), r.begin(), [](unsigned char c) { return char(std::tolower(c)); });
    return r;
}
std::string held() { auto& s = st(role()); std::lock_guard<std::mutex> g(s.m); return words(s.held); }
unsigned long long changes() { return st(role()).changes.load(); }
std::string now() {
    if (role().empty()) return "";                         // this program's RAM sockets are under no Role's channel
    const auto h = sealed_stream::held(role());
    return h ? full_words(*h) : std::string("tcp, sealed with ") + channel_frame::DEFAULT_PROTECTION + " under the Role's own key (no setting was given and no frame has proved one)";
}
std::string news() {
    auto& n = news_kept(); std::lock_guard<std::mutex> g(n.m);
    std::string out; for (auto& l : n.lines) out += l + "\n";
    n.lines.clear();
    return out;
}

}   // namespace role_channel
