// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// sealed_stream.cpp -- [A_CONNECTION_IS_A_SEALED_STREAM_V1] see sealed_stream.hpp.
#include "sealed_stream.hpp"
#include <cerrno>
#include <chrono>
#include <cstring>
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

namespace {
constexpr uint8_t GREETING = 0x00, DATA = 0x01;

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
}   // namespace

Stream::Stream(int fd, bool opener, std::string role, std::string far_end, std::string fnid, std::string secrets, Say say)
    : fd_(fd), opener_(opener), role_(std::move(role)), codec_(opener, std::move(far_end), std::move(fnid), std::move(secrets), std::move(say)) {}

void Stream::setting(std::optional<channel_frame::Setting> s) {
    codec_.setting(role_, std::move(s));
    if (!greeted_.load()) return;                              // nothing is on the connection yet: it starts from this setting
    std::lock_guard<std::mutex> g(write_);
    send_owed();
}

bool Stream::raw_send(const Bytes& unit) {
    size_t off = 0;
    while (off < unit.size()) {
        const auto n = ::send(fd_, reinterpret_cast<const char*>(unit.data()) + off, sock_len_t(unit.size() - off), NOSIGNAL);
        if (n <= 0) { if (n < 0 && would_block()) { readable(fd_, 5); continue; } why_ = "the connection ended while this end was writing"; return false; }
        off += size_t(n);
    }
    return true;
}

// What this end owes the far end without being asked: calls, and messages sent again. With write_ held.
bool Stream::send_owed() {
    Bytes unit;
    try {
        while (codec_.next(unit)) { if (!raw_send(unit)) return false; unit.clear(); }
    } catch (const channel_frame::Gone& e) { why_ = e.what(); return false; }
    return true;
}

// Read the socket once and give the frame what arrived. Opened messages: a greeting is answered (by the end that did
// not open) or noted (by the one that did); data is queued for the program. With read_ held.
bool Stream::take(bool wait) {
    if (!wait && !readable(fd_, 0)) return false;
    char buf[64 * 1024];
    const auto n = ::recv(fd_, buf, sizeof buf, 0);
    if (n <= 0) { if (n < 0 && would_block()) return wait; why_ = "the far end closed the connection"; return false; }
    std::vector<channel_frame::Message> out;
    try { codec_.feed(reinterpret_cast<const uint8_t*>(buf), size_t(n), out); }
    catch (const channel_frame::Gone& e) { why_ = e.what(); return false; }
    bool answer = false;
    for (auto& m : out) {
        if (m.data.empty()) continue;
        if (m.data[0] == GREETING) { if (opener_) greeted_.store(true); else answer = true; }
        else if (m.data[0] == DATA) {
            if (at_ && at_ == in_.size()) { in_.clear(); at_ = 0; }
            in_.append(reinterpret_cast<const char*>(m.data.data()) + 1, m.data.size() - 1);
        }
    }
    std::lock_guard<std::mutex> g(write_);
    if (!send_owed()) return false;
    if (answer) { greeted_.store(true); if (!one(GREETING, nullptr, 0)) return false; }
    return true;
}

// One message onto the connection, behind whatever this end owes. With write_ held.
bool Stream::one(uint8_t kind, const char* p, size_t n) {
    Bytes m(1 + n); m[0] = kind;
    if (n) std::memcpy(m.data() + 1, p, n);
    Bytes unit;
    try {
        while (!codec_.pack(role_, m, unit)) {                 // messages are being sent again: they go first
            unit.clear();
            if (!send_owed()) return false;
        }
    } catch (const channel_frame::Gone& e) { why_ = e.what(); return false; }
    return raw_send(unit) && send_owed();
}

bool Stream::greet(int wait_ms) {
    { std::lock_guard<std::mutex> g(write_); if (!one(GREETING, nullptr, 0)) return false; }
    const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(wait_ms);
    std::lock_guard<std::mutex> g(read_);
    while (!greeted_.load()) {
        int left = -1;
        if (wait_ms > 0) {
            left = int(std::chrono::duration_cast<std::chrono::milliseconds>(until - std::chrono::steady_clock::now()).count());
            if (left <= 0) { why_ = "the far end did not answer this end's greeting: it does not speak the frame, or cannot open what this end sends"; return false; }
        }
        if (!readable(fd_, left)) continue;
        if (!take(true)) return false;
    }
    return true;
}

bool Stream::send_all(const char* p, size_t n) {
    // A socket the program only writes still carries the far end's calls: take what has arrived, without waiting.
    if (read_.try_lock()) {
        std::lock_guard<std::mutex> g(read_, std::adopt_lock);
        while (readable(fd_, 0)) if (!take(true)) return false;
    }
    std::lock_guard<std::mutex> g(write_);
    return one(DATA, p, n);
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

}   // namespace sealed_stream
