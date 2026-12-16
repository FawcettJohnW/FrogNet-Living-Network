// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// kafka_client.cpp -- libkafka_ribbit.so: the Kafka Role's client, with the plain C ABI ram_client.hpp describes, so
// the Java broker loads it (java/org/frognet/kafka/RibbitMemory.java) and a C++ front links it.
//
// Nothing here falls back. A call that fails returns its failure value and sets *error to a message the caller must
// free with kafka_ribbit_free; the Java side turns that into an exception.
#include "ram_client.hpp"
#include <cstring>
#include <exception>

namespace {
class KafkaClient : public ribbit::RamClient {
public:
    std::string vendor_id() const override { return "kafka"; }
};
char* owned(const std::string& s) { char* p = new char[s.size() + 1]; std::memcpy(p, s.c_str(), s.size() + 1); return p; }
}

extern "C" {

void* kafka_ribbit_open(const char* host, int port, char** error) {
    auto* c = new KafkaClient();
    try { c->connect(host, port); return c; }
    catch (const std::exception& x) { *error = owned(std::string("RAM host ") + host + ":" + std::to_string(port) + ": " + x.what()); delete c; return nullptr; }
}

// Writes the cell and returns its id: its place in the variable's own write order. -1 and *error on failure.
long long kafka_ribbit_write(void* handle, const char* service, const char* variable, const char* instance,
                             const char* bag_json, char** error) {
    try { return (long long)static_cast<KafkaClient*>(handle)->write(service, variable, instance, bag_json); }
    catch (const std::exception& x) { *error = owned(std::string("write ") + service + "." + variable + "." + instance + ": " + x.what()); return -1; }
}

// Reads cells as a JSON array's text. With after >= 0 and wait_s > 0 the host holds the read until something is
// written past `after`. An empty instance reads the variable's family. Null and *error on failure.
char* kafka_ribbit_read(void* handle, const char* service, const char* variable, const char* instance,
                        long long after, double wait_s, char** error) {
    try { return owned(ribbit::RamClient::to_json(static_cast<KafkaClient*>(handle)->read(service, variable, instance, after, wait_s))); }
    catch (const std::exception& x) { *error = owned(std::string("read ") + service + "." + variable + "." + instance + ": " + x.what()); return nullptr; }
}

void kafka_ribbit_free(char* text) { delete[] text; }
void kafka_ribbit_close(void* handle) { delete static_cast<KafkaClient*>(handle); }

}  // extern "C"
