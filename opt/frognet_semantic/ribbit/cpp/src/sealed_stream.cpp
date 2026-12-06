// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// sealed_stream.cpp -- [A_CONNECTION_IS_A_SEALED_STREAM_V1] see sealed_stream.hpp.
#include "sealed_stream.hpp"
#include <cerrno>
#include <chrono>
#include <cstring>
#include <map>
#include <unordered_map>
#include <vector>
#ifdef _WIN32
#include <winsock2.h>
using sock_len_t = int;
static const int NOSIGNAL = 0;
static bool would_block() { const int e = WSAGetLastError(); return e == WSAEWOULDBLOCK || e == WSAETIMEDOUT; }
#else
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
using sock_len_t = size_t;
#ifdef MSG_NOSIGNAL
static const int NOSIGNAL = MSG_NOSIGNAL;
#else
static const int NOSIGNAL = 0;
#endif
static bool would_block() { return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR; }
#endif

namespace sealed_stream {
using channel_frame::Bytes;
void keep_proved(const std::string& role, const channel_frame::Setting& p);

namespace {
// Is there something to read on fd now (wait_ms 0), or within wait_ms (< 0: wait without limit)?
bool readable(int fd, int wait_ms) {
#ifdef _WIN32
    fd_set r; FD_ZERO(&r); FD_SET(SOCKET(fd), &r);
    timeval tv{wait_ms / 1000, (wait_ms % 1000) * 1000};
    return ::select(0, &r, nullptr, nullptr, wait_ms < 0 ? nullptr : &tv) > 0;
#else
    pollfd p{fd, POLLIN, 0};
    for (;;) {
        const int rc = ::poll(&p, 1, wait_ms);
        if (rc < 0 && errno == EINTR) continue;
        return rc > 0;
    }
#endif
}
// [THE_RAM_CONNECTION_HAS_NO_UNSEALED_STATE_V1] John, 29 Nov 2026: "Why that dance where a new key is picked? We have a
// key." A connection under this stream is sealed from its first byte with the key each end computes from the Role's
// secret as its file holds it. A setting can change the cipher and say the step; it cannot unseal the connection.
channel_frame::Setting always_sealed(const std::optional<channel_frame::Setting>& s) {
    channel_frame::Setting out;
    if (s) out = *s;
    if (!out.number) { out.number = 1; out.step = -1; }        // (not sealed in the setting: sealed here, from the file as it is)
    if (out.protection.empty()) out.protection = channel_frame::DEFAULT_PROTECTION;
    out.driver = "tcp";                                        // the connection's own packing is the RAM's wire; no protocol goes under it
    return out;
}
}   // namespace

Stream::Stream(int fd, bool opener, std::string role, std::string far_end, std::string fnid, std::string secrets, Say say)
    : fd_(fd), opener_(opener), role_(std::move(role)), codec_(opener, std::move(far_end), std::move(fnid), std::move(secrets), std::move(say)) {
    codec_.setting(role_, always_sealed(std::nullopt));
}

void Stream::setting(std::optional<channel_frame::Setting> s) {
    codec_.setting(role_, always_sealed(s));
    std::lock_guard<std::mutex> g(write_);
    send_owed();
}

bool Stream::raw_send(const Bytes& unit) {
    size_t off = 0;
    while (off < unit.size()) {
        const auto n = ::send(fd_, reinterpret_cast<const char*>(unit.data()) + off, sock_len_t(unit.size() - off), NOSIGNAL);
        if (n <= 0) { if (n < 0 && would_block()) { readable(fd_, 5); continue; } set_why("the connection ended while this end was writing"); return false; }
        off += size_t(n);
    }
    return true;
}

void Stream::set_why(const std::string& w) { std::lock_guard<std::mutex> g(why_m_); if (why_.empty()) why_ = w; }
std::string Stream::why() const { std::lock_guard<std::mutex> g(why_m_); return why_; }

// What this end owes the far end without being asked: a switch after its setting changed, HERE before the connection
// is ended. With write_ held.
bool Stream::send_owed() {
    Bytes unit;
    try {
        while (codec_.next(unit)) { if (!raw_send(unit)) return false; unit.clear(); }
    } catch (const channel_frame::Gone& e) { set_why(e.what()); return false; }
    return true;
}

// Read the socket once and give the frame what arrived; what it opens is queued for the program. With read_ held.
bool Stream::take(bool wait) {
    if (!wait && !readable(fd_, 0)) return false;
    char buf[64 * 1024];
    const auto n = ::recv(fd_, buf, sizeof buf, 0);
    if (n <= 0) { if (n < 0 && would_block()) return wait; set_why("the far end closed the connection"); return false; }
    std::vector<channel_frame::Message> out;
    bool ok = true;
    try { codec_.feed(reinterpret_cast<const uint8_t*>(buf), size_t(n), out); }
    catch (const channel_frame::Gone& e) { set_why(e.what()); ok = false; }
    for (auto& m : out) {
        if (m.data.empty()) continue;
        if (at_ && at_ == in_.size()) { in_.clear(); at_ = 0; }
        in_.append(reinterpret_cast<const char*>(m.data.data()), m.data.size());
    }
    if (auto p = codec_.proved(role_)) keep_proved(role_, *p);   // a later connection of this process starts from it
    if (!ok) return false;
    std::lock_guard<std::mutex> g(write_);
    return send_owed();
}

bool Stream::send_all(const char* p, size_t n) {
    // A socket the program only writes may still be told something by the far end: take what has arrived, without waiting.
    if (read_.try_lock()) {
        std::lock_guard<std::mutex> g(read_, std::adopt_lock);
        while (readable(fd_, 0)) if (!take(true)) return false;
    }
    // The end that did not open the connection sends on the sequence the opener names: it reads until that is here.
    for (;;) {
        { std::lock_guard<std::mutex> g(write_); try { if (codec_.can_send(role_)) break; } catch (const channel_frame::Gone& e) { set_why(e.what()); return false; } }
        std::lock_guard<std::mutex> g(read_);
        // (another thread of this end may have read the name while this one waited for the reader's lock)
        { std::lock_guard<std::mutex> w(write_); try { if (codec_.can_send(role_)) break; } catch (const channel_frame::Gone& e) { set_why(e.what()); return false; } }
        if (!take(true)) return false;
    }
    std::lock_guard<std::mutex> g(write_);
    Bytes m(reinterpret_cast<const uint8_t*>(p), reinterpret_cast<const uint8_t*>(p) + n), unit;
    try { codec_.pack(role_, m, unit); }
    catch (const channel_frame::Gone& e) { set_why(e.what()); return false; }
    return raw_send(unit);
}

long Stream::recv(char* buf, size_t want) {
    std::lock_guard<std::mutex> g(read_);
    while (at_ >= in_.size()) if (!take(true)) return 0;
    const size_t n = std::min(want, in_.size() - at_);
    std::memcpy(buf, in_.data() + at_, n);
    at_ += n;
    return long(n);
}

bool Stream::recv_n(char* buf, size_t n) {
    size_t off = 0;
    while (off < n) { const long r = recv(buf + off, n - off); if (r <= 0) return false; off += size_t(r); }
    return true;
}

std::string Stream::running() {
    auto all = codec_.running();
    auto it = all.find(role_);
    return it == all.end() ? std::string() : it->second;
}

// ---- [A_PROCESS_NAMES_THE_ROLE_OF_ITS_RAM_CONNECTIONS_V1] ----------------------------------------------------------
namespace {
struct Registry {
    std::mutex m;
    std::map<std::string, Under> by_api, by_far;
    std::optional<Under> hosted;
    std::unordered_map<int, std::pair<std::shared_ptr<Stream>, std::string>> by_fd;      // socket -> its stream, its Role
    std::map<std::string, std::optional<channel_frame::Setting>> held;                   // Role -> the setting held
    std::vector<std::function<void(const std::string&)>> told;
    std::vector<std::function<void(const std::string&, const channel_frame::Setting&, bool)>> changed;   // [A_CHANGE_OF_THE_CHANNEL_IS_RECORDED_V1]
};
Registry& reg() { static Registry* r = new Registry; return *r; }                         // (never destroyed: sockets close late)
}   // namespace

namespace {
std::shared_ptr<socket_under::Io> hook_of(int fd) { return of(fd); }
void hook_detach(int fd) { detach(fd); }
std::string hook_dialled(int fd, const std::string& api, const std::string& far) {
    std::optional<Under> u;
    { auto& r = reg(); std::lock_guard<std::mutex> g(r.m); auto it = r.by_far.find(far); if (it != r.by_far.end()) u = it->second; }   // the Role of that RAM, when the program named one for its address
    if (!u) u = under_for(api);
    if (!u) return "";
    auto ss = attach(fd, true, *u, far);
    (void)ss;                                                  // nothing is said to find a key: each end has it
    return "";
}
bool hook_accepted(int fd, const std::string& role, const std::string& peer) {
    Under u;
    { auto& r = reg(); std::lock_guard<std::mutex> g(r.m); if (!r.hosted || r.hosted->role != role) return false; u = *r.hosted; }
    attach(fd, false, u, peer);
    return true;
}
void fill_hooks() {
    auto& h = socket_under::hooks();
    h.of = hook_of; h.detach = hook_detach; h.dialled = hook_dialled; h.accepted = hook_accepted;
}
}   // namespace

void keep_proved(const std::string& role, const channel_frame::Setting& p) {
    auto& r = reg();
    std::vector<std::function<void(const std::string&, const channel_frame::Setting&, bool)>> tell;
    {
        std::lock_guard<std::mutex> g(r.m);
        auto& h = r.held[role];
        if (!h || !h->number || p.step > (h->step < 0 ? 0 : h->step)) {
            const bool differs = !h || h->driver != p.driver || h->protection != p.protection || h->step != p.step || !h->number != !p.number;
            h = p; socket_under::hooks().proved++;
            if (differs) tell = r.changed;
        }
    }
    for (auto& f : tell) f(role, p, false);                    // (outside the registry's lock)
}

void host(Under u) { fill_hooks(); auto& r = reg(); std::lock_guard<std::mutex> g(r.m); r.hosted = std::move(u); }

void under_far(const std::string& far_end, Under u) { fill_hooks(); auto& r = reg(); std::lock_guard<std::mutex> g(r.m); r.by_far[far_end] = std::move(u); }

void under(const std::string& api_path, Under u) { fill_hooks(); auto& r = reg(); std::lock_guard<std::mutex> g(r.m); r.by_api[api_path] = std::move(u); }

std::optional<Under> under_for(const std::string& api_path) {
    auto& r = reg(); std::lock_guard<std::mutex> g(r.m);
    auto it = r.by_api.find(api_path);
    if (it == r.by_api.end()) return std::nullopt;
    return it->second;
}

std::shared_ptr<Stream> attach(int fd, bool opener, const Under& u, const std::string& far_end) {
    auto s = std::make_shared<Stream>(fd, opener, u.role, far_end, u.fnid, u.secrets, u.say);
    auto& r = reg(); std::lock_guard<std::mutex> g(r.m);
    auto h = r.held.find(u.role);
    if (h != r.held.end()) s->setting(h->second);
    r.by_fd[fd] = {s, u.role};
    socket_under::hooks().any.store(1);
    return s;
}

std::shared_ptr<Stream> of(int fd) {
    auto& r = reg();
    std::lock_guard<std::mutex> g(r.m);
    auto it = r.by_fd.find(fd);
    return it == r.by_fd.end() ? nullptr : it->second.first;
}

void detach(int fd) {
    auto& r = reg();
    std::lock_guard<std::mutex> g(r.m);
    r.by_fd.erase(fd);
}

void setting(const std::string& role, std::optional<channel_frame::Setting> s) {
    auto& r = reg();
    std::vector<std::shared_ptr<Stream>> streams; std::vector<std::function<void(const std::string&)>> tell;
    std::vector<std::function<void(const std::string&, const channel_frame::Setting&, bool)>> changed;
    {
        std::lock_guard<std::mutex> g(r.m);
        const bool was = r.held.count(role) && r.held[role] && r.held[role]->number != 0;
        const auto& h = r.held[role];
        if (s && (!h || h->driver != s->driver || h->protection != s->protection || h->step != s->step || !h->number != !s->number)) changed = r.changed;
        r.held[role] = s;
        for (auto& kv : r.by_fd) if (kv.second.second == role) streams.push_back(kv.second.first);
        if (!was && s && s->number != 0) tell = r.told;
    }
    for (auto& st : streams) st->setting(s);                   // (outside the registry's lock: a stream writes its switch)
    for (auto& f : tell) f(role);
    for (auto& f : changed) f(role, *s, true);
}

bool sealed(const std::string& role) {
    auto& r = reg(); std::lock_guard<std::mutex> g(r.m);
    auto it = r.held.find(role);
    return it != r.held.end() && it->second && it->second->number != 0;
}

void when_changed(std::function<void(const std::string&, const channel_frame::Setting&, bool)> f) { auto& r = reg(); std::lock_guard<std::mutex> g(r.m); r.changed.push_back(std::move(f)); }

std::optional<channel_frame::Setting> held(const std::string& role) {
    auto& r = reg(); std::lock_guard<std::mutex> g(r.m);
    auto it = r.held.find(role);
    return it == r.held.end() ? std::nullopt : it->second;
}

void when_sealed(std::function<void(const std::string&)> f) { auto& r = reg(); std::lock_guard<std::mutex> g(r.m); r.told.push_back(std::move(f)); }

}   // namespace sealed_stream
