// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// comms_ram.cpp -- comms-ram: the Communicator's shared memory, one executable.
//
// Presence, chat, the five call-state tuples, each media host's connection info: all of it is tuples on the default
// Ribbit API, written by the party with standing to know it and read by everyone else. The streams themselves go to
// the media host, a separate role that every call meets at; it publishes where it listens as a tuple here, and
// callers read that tuple and dial it. The host needs nothing but the memory, so it has no operations of its own.
//
//     comms-ram [--listen HOST:PORT]        answers /comms-api
#include "../comms/channel.hpp"
#include "sealed_stream.hpp"
#include <cstdlib>
#include <thread>
#include <vector>
#include <cstdio>
#include "../comms/fatal.hpp"
#include "ram_host.hpp"
#define COMMS_RAM_VERSION "communicator 2.2"

// [A_PROCESS_NAMES_THE_ROLE_OF_ITS_RAM_CONNECTIONS_V1] (29 Nov 2026) John, 28 Nov: "Why the hell isnt the communicator ram
// secured?" 29 Nov: "Then seal it!" Started with --channel <Role> (the Communicator's is mediahost), every connection
// this memory accepts is under the protocol layer's frame for that Role, as the planes are: sealed when the Role's
// setting is. It takes no connection that is not under the frame and does not answer plain HTTP. It holds the Role's
// setting as every other program does: a held read on the tuple, here in its own memory.
static std::string g_channel;
static comms::ProgramChannel& g_under = *new comms::ProgramChannel;   // (never destroyed: the process ends with threads still reading it)

class CommsRam : public ribbit::RamHost {
public:
    std::string vendor_id() const override { return "comms"; }
    std::string vendor_version() const override { return COMMS_RAM_VERSION; }
    std::string channel_role() const override { return g_channel; }
    void listening(const std::string& bound) override {
        if (g_channel.empty()) return;
        const int port = std::atoi(bound.substr(bound.rfind(':') + 1).c_str());
        std::thread([port] {
            try { g_under = comms::channel_for_program(g_channel, "ram", "127.0.0.1", port); }
            catch (const std::exception& e) { std::fprintf(stderr, "[ram] %s\n", e.what()); std::fflush(stderr); std::_Exit(1); }
        }).detach();
    }
};

int main(int argc, char** argv) {
    std::fprintf(stderr, "[ram] build comms-ram-2026-12-07-r9 (its connections are under the frame when --channel names the Role; it takes a listening socket handed to it)\n");   // said first: which server runs
    comms::say_why_it_ended("[ram] comms-ram-2026-12-07-r9");
    std::vector<char*> rest;
    for (int i = 0; i < argc; ++i) {
        if (std::string(argv[i]) == "--channel" && i + 1 < argc) { g_channel = argv[++i]; continue; }
        rest.push_back(argv[i]);
    }
    if (!g_channel.empty())
        sealed_stream::host(sealed_stream::Under{g_channel, comms::channel_sender_id("ram"), comms::channel_secrets_dir(), [](const std::string& m) { std::fprintf(stderr, "[ram] channel: %s\n", m.c_str()); }});
    else std::fprintf(stderr, "[ram] no --channel: this memory's connections are not under the frame\n");
    return CommsRam().run(int(rest.size()), rest.data());
}
