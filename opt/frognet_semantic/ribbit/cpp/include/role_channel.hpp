// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// role_channel.hpp -- [EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] (4 Dec 2026)
//
// John, 4 Dec 2026: "ALL client-server communications are from a client to a RAM host of one sort or another. As
// such, there is a dedicated socket and all the rules apply." He had sealed WorldShepherd from its Admin app; its
// tickets went on plain sessions, because only the Communicator's own programs put their RAM connections under the
// frame (comms_ram.cpp, comms/channel.cpp, 29 Nov). This is that, in the platform, for every RAM host and client.
//
// A program that links this file and is started with RIBBIT_CHANNEL_ROLE=<role> in its environment:
//   * as a RAM host (ribbit::RamHost): every connection it accepts is under the protocol layer's frame for that Role
//     (sealed_stream.hpp). It takes no connection that is not, and does not answer plain HTTP.
//   * as a client (frogram::Session): every session it opens is under the frame for that Role.
//   * either way it holds the Role's setting -- protocol, sealed or not, cipher, key number -- by a held read on
//     (channel, setting, <role>) IN THAT RAM, on a session of its own, and gives each setting it proves to every
//     connection it has (sealed_stream::setting). The setting is in the Role's own RAM and moves with it: a RAM on
//     its own port has its own sockets, its own setting and its own failover, and none of it touches the SystemRam.
// A program with RAMs of more than one Role is started with RIBBIT_CHANNEL_ROLES="host:port=role,host:port=role":
// the Role of each RAM by its address (the door's one watch over several Roles' RAMs).
// A program started with neither variable links this and does nothing with it: its sockets are as they were.
//
// Nothing is polled. The read is held. When the session it is on ends, the read is taken again when this program
// next opens a session for the Role (a client that follows its RAM to another machine does exactly that), there.
#pragma once
#include <string>

namespace role_channel {
constexpr const char* BUILD = "role-channel-v2-20261206a";
constexpr const char* SERVICE = "channel";
constexpr const char* SETTING = "setting";
std::string role();                       // RIBBIT_CHANNEL_ROLE, lower case ("": this program's RAM sockets are as they were)
std::string held();                       // what this process holds for its Role, in words, with no number or key
unsigned long long changes();             // how many settings this process has taken
// [A_CHANGE_OF_THE_CHANNEL_IS_RECORDED_V1] what this process's RAM connections for its Role run now, in words: the
// protocol, sealed with which cipher, and the key's step ("tcp, sealed with aes-256-gcm, key step 2"); and each change
// of it since the last call, one a line: "<unix time>\t<those words>\t<how it came: the Role's setting was given to
// this program | a frame from the RAM host proved it>". No number, key or check is in either.
std::string now();
std::string news();
}
