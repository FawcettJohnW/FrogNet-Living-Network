// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// sealed_stream.hpp -- [A_CONNECTION_IS_A_SEALED_STREAM_V1] one socket under the protocol layer's frame, as a byte stream.
//
// John, 28 Nov 2026: "Why the hell isnt the communicator ram secured?" "Fix it."
//
// A program that already reads and writes a socket as bytes (Ribbit's RAM host and client: three sockets a session,
// FNW1 above them) keeps doing exactly that. What it writes goes on the connection as one frame message for a Role,
// sealed under the Role's current key; what arrives is opened and handed back as the bytes the program expects. The
// protocol above does not change, and neither end's program knows a key, a number or a switch.
//
//     the program              send_all(bytes)            recv(buffer, want)
//     this                     one message: 0x01 + bytes  messages opened, their bytes queued
//     channel_frame::Codec     the frame: sealing, switches, NOT OPENED and AGAIN, the secret advanced until a key opens
//     the socket               <length> <packet ID> <data>
//
// The greeting. The end that opened the connection first sends an empty message (0x00) and waits until it has opened
// one from the far end, which answers each greeting with one. Everything the frame needs to start happens inside
// that wait: an end that knows only the Role's secret sends its greeting plain, the far end (sealed) does not take
// it and says NOT OPENED, sealed, with its number stated; this end advances its secret until that opens, seals, and
// sends its greeting again ([AN_END_THAT_HAS_JUST_STARTED_LEARNS_THE_NUMBER_V1], channel_frame.hpp). When greet()
// returns, both directions are keyed. It is one round trip on a connection that stays open; nothing is polled.
//
// A socket the program only writes still carries the far end's calls (RECEIVED, NOT OPENED): each send_all() takes
// whatever has arrived, without waiting. A socket the program only reads still owes calls: recv() sends them.
//
// Threads: one thread may write while another reads. A write, and the reader's sending of what this end owes, are
// under one lock of this object's. Nothing here is shared between connections.
#pragma once
#include "channel_frame.hpp"
#include <atomic>
#include <cstddef>
#include <functional>
#include <mutex>
#include <optional>
#include <string>

namespace sealed_stream {

constexpr const char* BUILD = "sealed-stream-v1-20261128a";

class Stream {
public:
    using Say = std::function<void(const std::string&)>;
    // fd: a connected socket (not closed here). opener: this end opened it. role: the Role whose channel carries it.
    Stream(int fd, bool opener, std::string role, std::string far_end, std::string fnid = "",
           std::string secrets = channel_frame::DEFAULT_SECRETS, Say say = nullptr);

    // The setting this process holds for the Role (nullopt: none). Anyone, any time; the switch goes into the stream.
    void setting(std::optional<channel_frame::Setting> s);

    // The opener: greet and wait for the far end's greeting. false: the connection ended, or `wait_ms` passed
    // (0: no limit). The other end needs no call: it answers a greeting when its reader meets one.
    bool greet(int wait_ms = 0);

    // All of [p, p+n) as one message. false: the connection ended.
    bool send_all(const char* p, size_t n);
    bool send_all(const std::string& b) { return send_all(b.data(), b.size()); }

    // Up to `want` bytes of what the far end wrote, in order. Waits for at least one. <= 0: the connection ended.
    long recv(char* buf, size_t want);
    // Exactly n bytes. false: the connection ended first.
    bool recv_n(char* buf, size_t n);

    std::string running();                 // "driver=.. number=.. protection=.. sealed=.." for the Role, as this end sends
    std::string why() const { return why_; }

private:
    bool raw_send(const channel_frame::Bytes& unit);
    bool send_owed();                      // with write_ held
    bool take(bool wait);                  // read the socket once and feed the frame; false: ended (or nothing, when !wait)
    bool one(uint8_t kind, const char* p, size_t n);

    const int fd_;
    const bool opener_;
    const std::string role_;
    channel_frame::Codec codec_;
    std::mutex write_, read_;
    std::string in_;                       // opened bytes not yet handed to the program
    size_t at_ = 0;
    std::atomic<bool> greeted_{false};
    std::string why_;
};

}   // namespace sealed_stream
