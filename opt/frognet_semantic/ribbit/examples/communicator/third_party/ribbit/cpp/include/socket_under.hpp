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
// socket_under.hpp -- [A_PROCESS_NAMES_THE_ROLE_OF_ITS_RAM_CONNECTIONS_V1] (29 Nov 2026)
//
// What Ribbit's RAM host and client ask of whatever is under one of their sockets. They read and write a socket
// through send_all and recv_n; those ask here whether the socket has something under it. A program that links the
// protocol layer's sealed stream (sealed_stream.cpp) and names a Role fills these in. A program that does not has
// nothing here, and its sockets are read and written as they are: it links nothing more than it did.
#pragma once
#include <atomic>
#include <cstddef>
#include <memory>
#include <string>

namespace socket_under {

struct Io {
    virtual ~Io() = default;
    virtual bool send_all(const char* p, size_t n) = 0;
    virtual long recv(char* buf, size_t want) = 0;            // > 0: bytes; 0: the connection ended
    virtual bool recv_n(char* buf, size_t n) = 0;
    virtual std::string why() const = 0;
};

struct Hooks {
    std::atomic<unsigned long long> proved{0};                             // how many times a frame taught this process where a Role is
    std::atomic<int> any{0};                                               // 0: no socket in this process has anything under it
    std::shared_ptr<Io> (*of)(int fd) = nullptr;
    void (*detach)(int fd) = nullptr;
    // A socket the client dialled for an API path. "" : nothing is under it, or it is under the frame and greeted.
    // Otherwise why the far end did not take it.
    std::string (*dialled)(int fd, const std::string& api_path, const std::string& far_end) = nullptr;
    // A socket a host accepted, for the Role its subclass names. false: nothing was put under it.
    bool (*accepted)(int fd, const std::string& role, const std::string& peer) = nullptr;
};
inline Hooks& hooks() { static Hooks h; return h; }
inline std::shared_ptr<Io> of(int fd) { auto& h = hooks(); return h.any.load(std::memory_order_relaxed) && h.of ? h.of(fd) : nullptr; }
inline void detach(int fd) { auto& h = hooks(); if (h.any.load(std::memory_order_relaxed) && h.detach) h.detach(fd); }

}   // namespace socket_under
