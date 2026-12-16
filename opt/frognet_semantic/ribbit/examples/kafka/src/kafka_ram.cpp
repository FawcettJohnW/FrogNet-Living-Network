// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// kafka_ram.cpp -- ribbit-kafka-host: the Kafka Role's RAM host. In phase 1 it is the memory and FNW1 alone, at
// /kafka-api: the cells the changed Java broker writes and reads in place of a conversation between its own parts.
// The region (topics, partitions and groups as objects in it) is added here in phase 2 (DESIGN.md).
//
//     ribbit-kafka-host [--listen HOST:PORT]
#include "ram_host.hpp"

class KafkaRam : public ribbit::RamHost {
public:
    std::string vendor_id() const override { return "kafka"; }
    std::string vendor_version() const override { return "0.2"; }
    std::string default_listen() const override { return "0.0.0.0:8890"; }
};

int main(int argc, char** argv) { return KafkaRam().run(argc, argv); }
