// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// channel_frame.cpp -- [THE_FRAME_IS_A_LIBRARY_V1] see channel_frame.hpp. Every rule here is core/channel_frame.py's
// (build channel-frame-v13-20261123f); the names in brackets are that file's. Where the two differ it is because this
// one has no socket and no thread of its own, and those places say so.
#include <algorithm>
#include <filesystem>
#include <set>
#include "channel_frame.hpp"

#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <openssl/rand.h>

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <chrono>
#include <condition_variable>
#include <fstream>
#include <thread>
#include <sstream>
#ifndef _WIN32
#  include <fcntl.h>
#  include <sys/file.h>
#  include <sys/stat.h>
#  include <unistd.h>
#endif

namespace channel_frame {
namespace {

const std::string SWITCH_PROTOCOL("SWP\x01", 4), SWITCH_ENCRYPTION("SWE\x01", 4), HERE("HRE\x01", 4), REJECTED("REJ\x01", 4), AGAIN("AGN\x01", 4), RECEIVED("RCV\x01", 4);
const std::string NO_ROLE = "default";      // the file of the secret of traffic that belongs to no Role; no Role falls back to it
const std::string STEPPED = "FROGNET ROLE SECRET AT STEP ";
enum { NAMED, CHANGED, SAY_REJECTED, SAY_HERE, SEND_AGAIN, THEY_HAVE, SAY_RECEIVED };

std::string lower(std::string s) { for (auto& c : s) if (c >= 'A' && c <= 'Z') c = char(c + 32); return s; }
Bytes bytes_of(const std::string& s) { return Bytes(s.begin(), s.end()); }
std::string hex(const uint8_t* p, size_t n) {
    static const char* d = "0123456789abcdef"; std::string out;
    for (size_t i = 0; i < n; ++i) { out += d[p[i] >> 4]; out += d[p[i] & 15]; }
    return out;
}
void varint(Bytes& out, uint64_t z) { while (z >= 0x80) { out.push_back(uint8_t(0x80 | (z & 0x7f))); z >>= 7; } out.push_back(uint8_t(z)); }
Bytes with_number(const std::string& call, uint64_t n) { Bytes b(call.begin(), call.end()); varint(b, n); return b; }
uint64_t number_in(const uint8_t* p, size_t n) {
    uint64_t z = 0; int shift = 0;
    for (size_t i = 0; i < n; ++i) { z |= uint64_t(p[i] & 0x7f) << shift; shift += 7; if (!(p[i] & 0x80)) return z; }
    throw Gone("a call's number does not end");
}
void be64(uint8_t out[8], uint64_t v) { for (int i = 7; i >= 0; --i) { out[i] = uint8_t(v); v >>= 8; } }
Bytes hmac(const EVP_MD* md, const Bytes& key, const std::string& text) {
    uint8_t out[EVP_MAX_MD_SIZE]; unsigned n = 0;
    static const uint8_t none = 0;
    if (!HMAC(md, key.empty() ? &none : key.data(), int(key.size()), reinterpret_cast<const uint8_t*>(text.data()), text.size(), out, &n))
        throw DoesNotOpen("this machine's libcrypto refused an HMAC");
    return Bytes(out, out + n);
}
uint64_t packet_id(uint64_t counter, int stream, bool reply) { return (counter << 9) | (uint64_t(stream) << 1) | (reply ? 1 : 0); }

// ---- the algorithms: this machine's libcrypto, as core/channel_protection.py reaches it
struct Protection { SealFn seal; OpenFn open; };
std::map<std::string, Protection>& protections() {
    static std::map<std::string, Protection> m = [] {
        std::map<std::string, Protection> p;
        auto aead = [](const EVP_CIPHER* (*which)()) {
            Protection pr;
            pr.seal = [which](const Bytes& key, const uint8_t nonce[12], const uint8_t aad[8], const uint8_t* d, size_t n) {
                Bytes out(n + TAG + 16); int got = 0, m2 = 0;
                EVP_CIPHER_CTX* c = EVP_CIPHER_CTX_new();
                bool ok = c && EVP_EncryptInit_ex(c, which(), nullptr, nullptr, nullptr) == 1
                          && EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_AEAD_SET_IVLEN, 12, nullptr) == 1
                          && EVP_EncryptInit_ex(c, nullptr, nullptr, key.data(), nonce) == 1
                          && EVP_EncryptUpdate(c, nullptr, &m2, aad, 8) == 1
                          && EVP_EncryptUpdate(c, out.data(), &got, d, int(n)) == 1
                          && EVP_EncryptFinal_ex(c, out.data() + got, &m2) == 1
                          && EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_AEAD_GET_TAG, int(TAG), out.data() + got + m2) == 1;
                if (c) EVP_CIPHER_CTX_free(c);
                if (!ok) throw Gone("libcrypto refused to seal: the key, the nonce or the data");
                out.resize(size_t(got + m2) + TAG);
                return out;
            };
            pr.open = [which](const Bytes& key, const uint8_t nonce[12], const uint8_t aad[8], const uint8_t* d, size_t n, Bytes& out) {
                if (n < TAG) return false;
                out.resize(n - TAG + 16); int got = 0, m2 = 0;
                EVP_CIPHER_CTX* c = EVP_CIPHER_CTX_new();
                bool ok = c && EVP_DecryptInit_ex(c, which(), nullptr, nullptr, nullptr) == 1
                          && EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_AEAD_SET_IVLEN, 12, nullptr) == 1
                          && EVP_DecryptInit_ex(c, nullptr, nullptr, key.data(), nonce) == 1
                          && EVP_DecryptUpdate(c, nullptr, &m2, aad, 8) == 1
                          && EVP_DecryptUpdate(c, out.data(), &got, d, int(n - TAG)) == 1
                          && EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_AEAD_SET_TAG, int(TAG), const_cast<uint8_t*>(d + n - TAG)) == 1
                          && EVP_DecryptFinal_ex(c, out.data() + got, &m2) == 1;
                if (c) EVP_CIPHER_CTX_free(c);
                if (ok) out.resize(size_t(got + m2));
                return ok;
            };
            return pr;
        };
        p["aes-256-gcm"] = aead(EVP_aes_256_gcm);
        p["chacha20-poly1305"] = aead(EVP_chacha20_poly1305);
        return p;
    }();
    return m;
}

// ---- the protocols under the frame
struct Driver { std::string word; PackFn pack; UnpackFn unpack; };
struct Drivers { std::map<std::string, Driver> by_name; std::map<std::string, std::string> by_word; };

constexpr size_t PREFIX = 24;        // core/chorus.py
constexpr size_t SPAN = 4096;        // core/openqasm.py

uint64_t take_number(const uint8_t* d, size_t n, size_t& p, uint64_t pid, const char* whose) {
    uint64_t z = 0; int shift = 0;
    for (;;) {
        if (p >= n || shift > 35) throw Gone("packet " + std::to_string(pid) + " opened to something that is not " + whose);
        uint8_t c = d[p++]; z |= uint64_t(c & 0x7f) << shift; shift += 7;
        if (!(c & 0x80)) return z;
    }
}

Drivers& drivers() {
    static Drivers d = [] {
        Drivers r;
        auto add = [&r](const std::string& name, const std::string& word, PackFn pack, UnpackFn unpack) {
            r.by_name[name] = Driver{word, std::move(pack), std::move(unpack)}; r.by_word[word] = name;
        };
        // tcp: the message as it is. Its length and number are the frame's.
        add("tcp", std::string("TCP\x01", 4), [](DriverState&, uint64_t, const Bytes& m) { return m; },
            [](DriverState&, uint64_t, const uint8_t* p, size_t n) { return Bytes(p, p + n); });
        // chorus (core/chorus.py _frame_pack): a message's first PREFIX bytes cross as a difference against the
        // message before it for the same Role in the same direction.
        add("chorus", std::string("CHO\x03", 4),
            [](DriverState& st, uint64_t, const Bytes& m) {
                Bytes& was = st["first"]; if (was.empty()) was.assign(PREFIX, 0);
                size_t k = std::min(PREFIX, m.size()), nb = (k + 7) / 8;
                Bytes out(1 + nb, 0), diff; out[0] = uint8_t(k);
                for (size_t i = 0; i < k; ++i) if (m[i] != was[i]) { out[1 + i / 8] |= uint8_t(1 << (i % 8)); diff.push_back(m[i]); }
                std::copy(m.begin(), m.begin() + long(k), was.begin());
                out.insert(out.end(), diff.begin(), diff.end());
                out.insert(out.end(), m.begin() + long(k), m.end());
                return out;
            },
            [](DriverState& st, uint64_t pid, const uint8_t* d, size_t n) {
                Bytes& was = st["first"]; if (was.empty()) was.assign(PREFIX, 0);
                size_t k = n ? d[0] : PREFIX + 1, nb = (k + 7) / 8, ones = 0;
                if (k <= PREFIX && n >= 1 + nb) for (size_t i = 0; i < k; ++i) ones += (d[1 + i / 8] >> (i % 8)) & 1;
                if (k > PREFIX || n < 1 + nb + ones) throw Gone("packet " + std::to_string(pid) + " opened to something that is not chorus's");
                size_t at = 1 + nb; Bytes out(was.begin(), was.begin() + long(k));
                for (size_t i = 0; i < k; ++i) if ((d[1 + i / 8] >> (i % 8)) & 1) out[i] = d[at++];
                std::copy(out.begin(), out.end(), was.begin());
                out.insert(out.end(), d + at, d + n);
                return out;
            });
        // openqasm (core/openqasm.py): the whole message, up to SPAN bytes, as a difference against the one before.
        add("openqasm", std::string("OQ3\x02", 4),
            [](DriverState& st, uint64_t, const Bytes& f) {
                Bytes& was = st["was"];
                size_t m = std::min({f.size(), was.size(), SPAN}), i = 0;
                Bytes out; varint(out, m);
                while (i < m) {
                    size_t j = i;
                    while (j < m && f[j] == was[j]) ++j;
                    varint(out, j - i);
                    if (j >= m) break;
                    size_t k = j;
                    while (k < m && !(k + 3 <= m && f[k] == was[k] && f[k + 1] == was[k + 1] && f[k + 2] == was[k + 2])) ++k;
                    varint(out, k - j);
                    out.insert(out.end(), f.begin() + long(j), f.begin() + long(k));
                    i = k;
                }
                out.insert(out.end(), f.begin() + long(m), f.end());
                was.assign(f.begin(), f.begin() + long(std::min(f.size(), SPAN)));
                return out;
            },
            [](DriverState& st, uint64_t pid, const uint8_t* d, size_t n) {
                Bytes& was = st["was"]; size_t p = 0;
                uint64_t m = take_number(d, n, p, pid, "OpenQASM's");
                if (m > std::min(was.size(), SPAN))
                    throw Gone("packet " + std::to_string(pid) + " is a difference against " + std::to_string(m) + " bytes and this end holds " + std::to_string(was.size()));
                Bytes out;
                while (out.size() < m) {
                    uint64_t same = take_number(d, n, p, pid, "OpenQASM's");
                    size_t from = out.size(), to = std::min<size_t>(was.size(), from + same);
                    out.insert(out.end(), was.begin() + long(from), was.begin() + long(to));
                    if (out.size() >= m) break;
                    uint64_t k = take_number(d, n, p, pid, "OpenQASM's");
                    size_t take = std::min<size_t>(k, n - p);
                    out.insert(out.end(), d + p, d + p + take); p += take;
                    if (!same && !k) break;                  // nothing moved: the difference does not come to m
                }
                if (out.size() != m) throw Gone("packet " + std::to_string(pid) + ": its difference does not come to the " + std::to_string(m) + " bytes it says");
                out.insert(out.end(), d + p, d + n);
                was.assign(out.begin(), out.begin() + long(std::min(out.size(), SPAN)));
                return out;
            });
        return r;
    }();
    return d;
}



std::string read_file(const std::string& path, bool& there) {
    std::ifstream f(path, std::ios::binary);
    there = bool(f);
    std::ostringstream s; s << f.rdbuf();
    return s.str();
}
bool is_file(const std::string& path) {
#ifdef _WIN32
    std::ifstream f(path, std::ios::binary); return bool(f);
#else
    struct stat st; return ::stat(path.c_str(), &st) == 0 && S_ISREG(st.st_mode);
#endif
}

// [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] core/channel_frame.py v15, byte for byte. John, 28 Nov 2026: "the item reads the
// value from sealed memory, but it is its own sealed memory, not somebody else. That will only decode with the key it
// has and no other. It can then use that to advance." "nobody but the node needs to know the encoded secret." "It is
// some random string or a guid or whatever."
//     <secrets>/<Role>                  "FROGNET SECRET ENCODED 1 <step>\n" <12 bytes> <the secret, sealed: aes-256-gcm>
//     <secrets>/../channel_node_value   this machine's random value, 64 hex characters, mode 600 (FROGNET_NODE_VALUE names another)
const std::string ENCODED = "FROGNET SECRET ENCODED 1 ";

std::string node_value_path(const std::string& d) {
    if (const char* e = std::getenv("FROGNET_NODE_VALUE")) if (*e) return e;
    std::string a = d;
#ifndef _WIN32
    if (a.empty() || a[0] != '/') { char cwd[4096]; if (::getcwd(cwd, sizeof cwd)) a = std::string(cwd) + "/" + a; }
#endif
    while (a.size() > 1 && (a.back() == '/' || a.back() == '\\')) a.pop_back();
    const size_t cut = a.find_last_of("/\\");
    return (cut == std::string::npos ? std::string(".") : cut == 0 ? std::string("") : a.substr(0, cut)) + "/channel_node_value";
}

// This machine's own random value, made the first time it is needed.
Bytes node_value(const std::string& d) {
    const std::string path = node_value_path(d);
    for (int attempt = 0; attempt < 2; ++attempt) {
        bool there = false;
        std::string v = read_file(path, there);
        while (!v.empty() && (v.back() == '\n' || v.back() == '\r' || v.back() == ' ')) v.pop_back();
        if (there) {
            if (v.size() >= 32) return bytes_of(v);
            throw DoesNotOpen("this machine's own value for its stored secrets, " + path + ", is " + std::to_string(v.size()) + " bytes: it is damaged. The secrets stored with it cannot be read; place them again");
        }
        uint8_t r[32];
        if (RAND_bytes(r, sizeof r) != 1) throw DoesNotOpen("this machine's libcrypto gave no random bytes for its own value");
        const std::string text = hex(r, sizeof r) + "\n";
#ifdef _WIN32
        std::ofstream f(path, std::ios::binary); f << text;
        if (!f) throw DoesNotOpen("this machine's own value for its stored secrets cannot be made at " + path);
#else
        int fd = ::open(path.c_str(), O_WRONLY | O_CREAT | O_EXCL, 0600);   // another process of this machine may make it first
        if (fd < 0) { if (errno == EEXIST) continue; throw DoesNotOpen("this machine's own value for its stored secrets cannot be made at " + path + ": " + std::strerror(errno)); }
        const bool ok = ::write(fd, text.data(), text.size()) == ssize_t(text.size()) && ::fsync(fd) == 0;
        ::close(fd);
        if (!ok) throw DoesNotOpen("this machine's own value for its stored secrets could not be written at " + path);
#endif
    }
    throw DoesNotOpen("this machine's own value for its stored secrets could not be made or read at " + path);
}

Bytes store_key(const std::string& d, const std::string& name, long step) {
    Bytes k = hmac(EVP_sha384(), node_value(d), "frognet secret store\n" + name + "\n" + std::to_string(step));
    k.resize(32);
    return k;
}

std::string encoded(const std::string& d, const std::string& name, long step, const Bytes& secret) {
    uint8_t nonce[12]; const uint8_t aad[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    if (RAND_bytes(nonce, sizeof nonce) != 1) throw Gone("this machine's libcrypto gave no random bytes to store a secret with");
    const Bytes sealed = protections()["aes-256-gcm"].seal(store_key(d, name, step), nonce, aad, secret.data(), secret.size());
    std::string out = ENCODED + std::to_string(step) + "\n";
    out.append(reinterpret_cast<const char*>(nonce), sizeof nonce);
    out.append(reinterpret_cast<const char*>(sealed.data()), sealed.size());
    return out;
}

// [A_ROLE_READS_ITS_OWN_SECRET_AND_NO_OTHER_V1] (v16) John, 29 Nov 2026: "There is no such thing as a shared secret. There
// are secrets that are the same because the admin typed them in the same." Until v16 a Role with no file of its own
// used the file `default`. Traffic that belongs to no Role has its own file, and no Role falls back to it.
Secret read_secret_held(const std::string& role_given, const std::string& d, bool* plain = nullptr) {
    const std::string role = role_given.empty() ? NO_ROLE : role_given;
    const bool own = true;
    if (role.find('/') != std::string::npos || role[0] == '.') throw DoesNotOpen("'" + role + "' is not a Role's name: this machine holds no secret for it");
    const std::string path = d + "/" + role;
    bool there = false;
    std::string raw = read_file(path, there);
    if (!there) throw DoesNotOpen("this machine holds no secret for '" + role + "' (" + path + "): it does not carry that Role's sealed traffic");
    if (plain) *plain = true;
    if (raw.compare(0, ENCODED.size(), ENCODED) == 0) {      // [A_NODE_STORES_ITS_SECRETS_ENCODED_V1]
        const std::string name = role;
        const size_t nl = raw.find('\n');
        const std::string line = raw.substr(ENCODED.size(), nl == std::string::npos ? std::string::npos : nl - ENCODED.size());
        char* end = nullptr; const long at = std::strtol(line.c_str(), &end, 10);
        if (line.empty() || *end || nl == std::string::npos) throw DoesNotOpen("the stored secret for '" + name + "' in " + path + " does not say its step");
        const std::string rest = raw.substr(nl + 1);
        const uint8_t aad[8] = {0, 0, 0, 0, 0, 0, 0, 0};
        Bytes value;
        if (rest.size() < 12 + TAG || !protections()["aes-256-gcm"].open(store_key(d, name, at), reinterpret_cast<const uint8_t*>(rest.data()), aad,
                                                                       reinterpret_cast<const uint8_t*>(rest.data()) + 12, rest.size() - 12, value))
            throw DoesNotOpen("the stored secret for '" + name + "' in " + path + " does not decode with this machine's own value: it was encoded on another machine, "
                              "or this machine's value has been replaced. It is not a secret this machine holds: place the secret here again, or take it again from the FrogNet QR code");
        if (value.size() < 32) throw DoesNotOpen("the secret for '" + role + "' in " + path + " is " + std::to_string(value.size()) + " bytes; a secret is at least 32");
        if (plain) *plain = false;
        return Secret{value, at, own};
    }
    long step = 0;
    if (own && raw.compare(0, STEPPED.size(), STEPPED) == 0) {
        size_t nl = raw.find('\n');
        const std::string line = raw.substr(STEPPED.size(), nl == std::string::npos ? std::string::npos : nl - STEPPED.size());
        char* end = nullptr; step = std::strtol(line.c_str(), &end, 10);
        if (line.empty() || *end) throw DoesNotOpen("the secret for '" + role + "' in " + path + " does not say its step");
        raw = nl == std::string::npos ? "" : raw.substr(nl + 1);
    }
    if (raw.size() < 32) throw DoesNotOpen("the secret for '" + role + "' in " + path + " is " + std::to_string(raw.size()) + " bytes; a secret is at least 32");
    return Secret{bytes_of(raw), step, own};
}

}  // namespace

// ------------------------------------------------------------------------------------------ secrets, keys, checks
Secret read_secret(const std::string& role, const std::string& dir) {
#ifdef _WIN32
    // Windows: the same store, the file rewritten in place (no other process of the machine moves it).
    bool plain = false; Secret s = read_secret_held(role, dir, &plain);
    if (plain) {
        try {
            const std::string name = role.empty() ? NO_ROLE : role;
            const std::string text = encoded(dir, name, s.step, s.value);
            std::ofstream f(dir + "/" + name, std::ios::binary | std::ios::trunc); f << text;
            if (f) std::fprintf(stderr, "[channel-frame] %s [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] the secret for '%s' in %s arrived plain: it is stored encoded with "
                                        "this machine's own value from here on\n", BUILD, name.c_str(), dir.c_str());
        } catch (const std::exception&) {}
    }
    return s;
#else
    // [A_SECRET_IS_NOT_READ_WHILE_IT_IS_BEING_REPLACED_V1] a read holds the directory shared while it has the file open
    int dfd = ::open(dir.c_str(), O_RDONLY);
    if (dfd < 0) throw DoesNotOpen("this machine holds no secret for '" + role + "' and no default secret (" + dir + "): it does not carry that Role's sealed traffic");
    ::flock(dfd, LOCK_SH);
    bool plain = false; Secret s;
    try { s = read_secret_held(role, dir, &plain); ::close(dfd); }
    catch (...) { ::close(dfd); throw; }
    if (!plain) return s;
    // [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] it arrived plain: it is stored encoded from here on, and its plain bytes
    // are overwritten. Every process of the machine that reads it plain does this; the first writes, the rest find it done.
    dfd = ::open(dir.c_str(), O_RDONLY);
    if (dfd < 0) return s;
    ::flock(dfd, LOCK_EX);
    int old = -1;
    try {
        bool still = false; const Secret now = read_secret_held(role, dir, &still);
        if (still) {
            const std::string name = role.empty() ? NO_ROLE : role;
            const std::string path = dir + "/" + name, tmp = path + ".encoded." + std::to_string(::getpid());
            struct stat st; old = ::open(path.c_str(), O_RDWR);
            int fd = old >= 0 && ::fstat(old, &st) == 0 ? ::open(tmp.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0600) : -1;
            if (fd >= 0) {
                const std::string text = encoded(dir, name, now.step, now.value);
                const bool ok = ::write(fd, text.data(), text.size()) == ssize_t(text.size()) && ::fsync(fd) == 0;
                ::close(fd);
                if (ok && ::rename(tmp.c_str(), path.c_str()) == 0) {
                    const std::string zeros(size_t(st.st_size), '\0');
                    ::lseek(old, 0, SEEK_SET);
                    if (::write(old, zeros.data(), zeros.size()) == ssize_t(zeros.size())) ::fsync(old);
                    ::fsync(dfd);
                    std::fprintf(stderr, "[channel-frame] %s [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] the secret for '%s' in %s arrived plain: it is stored encoded with "
                                         "this machine's own value from here on, and its plain bytes are overwritten\n", BUILD, name.c_str(), dir.c_str());
                } else ::unlink(tmp.c_str());
            } else
                std::fprintf(stderr, "[channel-frame] %s [A_NODE_STORES_ITS_SECRETS_ENCODED_V1] the secret for '%s' in %s arrived plain and could not be stored "
                                     "encoded (%s)\n", BUILD, name.c_str(), dir.c_str(), std::strerror(errno));
        }
    } catch (...) {}
    if (old >= 0) ::close(old);
    ::close(dfd);
    return s;
#endif
}

// The Roles this machine holds a secret for: the names of the files in its secrets directory.
std::vector<std::string> roles_held(const std::string& dir) {
    std::vector<std::string> out;
    std::error_code ec;
    for (auto it = std::filesystem::directory_iterator(dir, ec); !ec && it != std::filesystem::directory_iterator(); it.increment(ec)) {
        const std::string n = it->path().filename().string();
        if (n.empty() || n[0] == '.' || n.find(".encoded.") != std::string::npos || n.find(".tmp") != std::string::npos) continue;
        out.push_back(n == NO_ROLE ? std::string() : n);
    }
    std::sort(out.begin(), out.end());
    return out;
}

Bytes next_secret(const Bytes& secret, const std::string& role, long step) {
    return hmac(EVP_sha384(), secret, "next\n" + role + "\n" + std::to_string(step));
}

Secret secret_at(const std::string& role, long step, const std::string& dir) {
    Secret s = read_secret(role, dir);
    if (!s.own || step < 0) return s;
    if (step < s.step)
        throw DoesNotOpen("step " + std::to_string(step) + " is lower than the step this machine's secret for '" + role + "' is at (" + std::to_string(s.step) + ")");
    Bytes v = s.value;
    for (long k = s.step + 1; k <= step; ++k) v = next_secret(v, role, k);
    return Secret{v, s.step, true};
}

bool keep_secret(const std::string& role, const Bytes& secret, long step, const std::string& dir) {
#ifdef _WIN32
    (void)role; (void)secret; (void)step; (void)dir;
    throw Gone("moving a Role's secret file forward is not built for Windows: the secret is worked out in memory there");
#else
    const std::string path = dir + "/" + role, tmp = path + ".next." + std::to_string(::getpid());
    int dfd = ::open(dir.c_str(), O_RDONLY);
    if (dfd < 0) throw DoesNotOpen("no secrets directory " + dir);
    ::flock(dfd, LOCK_EX);                           // reading the file's step and replacing the file is one act on a machine
    int old = -1; bool wrote = false;
    try {
        if (read_secret_held(role, dir).step < step) {
            old = ::open(path.c_str(), O_RDWR);
            struct stat st; if (old < 0 || ::fstat(old, &st) != 0) throw Gone("the secret file " + path + " cannot be opened to be replaced");
            int fd = ::open(tmp.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0600);
            if (fd < 0) throw Gone("cannot write " + tmp);
            const std::string text = encoded(dir, role, step, secret);        // [A_NODE_STORES_ITS_SECRETS_ENCODED_V1]
            bool ok = ::write(fd, text.data(), text.size()) == ssize_t(text.size()) && ::fsync(fd) == 0;
            ::close(fd);
            if (!ok || ::rename(tmp.c_str(), path.c_str()) != 0) throw Gone("the secret for '" + role + "' could not be written at step " + std::to_string(step));
            const std::string zeros(size_t(st.st_size), '\0');          // erase the secret it replaced
            ::lseek(old, 0, SEEK_SET);
            if (::write(old, zeros.data(), zeros.size()) != ssize_t(zeros.size())) throw Gone("the earlier secret for '" + role + "' could not be erased");
            ::fsync(old); ::fsync(dfd);
            wrote = true;
        }
    } catch (...) { if (old >= 0) ::close(old); ::close(dfd); throw; }
    if (old >= 0) ::close(old);
    ::close(dfd);
    return wrote;
#endif
}

// [THE_KEY_IS_THE_ROLES_SECRET_V1] (v16) the first 32 bytes of HMAC-SHA384 over the Role's name, keyed with the Role's
// secret. Nothing that goes into it is on the wire. A new key is the secret moved forward a step (next_secret).
Bytes key_for(const Bytes& secret, const std::string& role) {
    Bytes k = hmac(EVP_sha384(), secret, "frognet channel key\n" + role);
    k.resize(32);
    return k;
}

std::string secret_fingerprint(const Bytes& secret) {
    Bytes h = hmac(EVP_sha256(), secret, "frognet channel secret fingerprint");
    return hex(h.data(), 4);
}

std::string check_text(const std::string& role, const std::map<std::string, std::string>& fields) {
    std::string text = lower(role);
    for (auto& kv : fields) if (kv.first != "check" && kv.first != "ts") text += "\n" + kv.first + "=" + kv.second;
    return text;
}

std::string check_of(const Bytes& secret, const std::string& role, const std::map<std::string, std::string>& fields) {
    Bytes h = hmac(EVP_sha384(), secret, check_text(role, fields));
    return hex(h.data(), h.size());
}

std::string fnid_here() {
    const char* named = std::getenv("FROGNET_GUID_FILE");
    const std::string path = named && *named ? named : "/etc/fnid";
    bool there = false;
    std::string s = read_file(path, there);
    if (!there) throw DoesNotOpen("this node has no FNID (" + path + "): it cannot compute the key it sends a sealed Role under");
    size_t a = s.find_first_not_of(" \t\r\n"), b = s.find_last_not_of(" \t\r\n");
    s = a == std::string::npos ? "" : s.substr(a, b - a + 1);
    if (s.empty() || s.size() > 255) throw DoesNotOpen("the FNID in " + path + " is " + std::to_string(s.size()) + " bytes; it is 1 to 255");
    return s;
}

Taken take_setting(const std::string& role_as_named, const std::map<std::string, std::string>& fields, const std::string& dir) {
    const std::string role = lower(role_as_named);
    auto get = [&fields](const char* k) { auto it = fields.find(k); return it == fields.end() ? std::string() : it->second; };
    Taken t;
    if (!get("driver").empty()) t.setting.driver = get("driver");
    if (!get("protection").empty()) t.setting.protection = get("protection");
    t.setting.number = std::strtoull(get("number").c_str(), nullptr, 10);
    t.setting.step = std::strtol(get("step").c_str(), nullptr, 10);
    Secret s;
    try { s = secret_at(role, t.setting.step, dir); }
    catch (const DoesNotOpen& e) {
        if (std::string(e.what()).rfind("step ", 0) == 0) { t.why = std::string(e.what()) + ": a setting does not take a Role's secret back"; return t; }
        t.taken = true;                              // no secret here: nothing to verify with, nothing to protect
        return t;
    }
    if (get("check") != check_of(s.value, role, fields)) {
        t.why = "its check does not verify against this machine's secret for " + role + (s.own ? " at step " + std::to_string(t.setting.step) : "") + "; nothing is written";
        return t;
    }
#ifndef _WIN32
    if (s.own && t.setting.step > s.step) t.moved = keep_secret(role, s.value, t.setting.step, dir);
#endif
    t.taken = true;
    t.fingerprint = secret_fingerprint(s.value);
    return t;
}

void register_protection(const std::string& name, SealFn seal, OpenFn open) { protections()[name] = Protection{std::move(seal), std::move(open)}; }
bool protection_known(const std::string& name) { return protections().count(name) != 0; }

void register_driver(const std::string& name, const char word[4], PackFn pack, UnpackFn unpack) {
    const std::string w(word, 4);
    Drivers& d = drivers();
    auto it = d.by_word.find(w);
    if (w == SWITCH_PROTOCOL || w == SWITCH_ENCRYPTION || w == HERE || w == REJECTED || w == AGAIN || w == RECEIVED || (it != d.by_word.end() && it->second != name)) throw Gone("the protocol '" + name + "' cannot have that word");
    d.by_name[name] = Driver{w, std::move(pack), std::move(unpack)};
    d.by_word[w] = name;
}
bool driver_known(const std::string& name) { return drivers().by_name.count(name) != 0; }

// ------------------------------------------------------------------------------------------------------ the Codec
// v16 (29 Nov 2026), the frame of core/channel_frame.py channel-frame-v16: docs/CHANNEL-FRAME-V16-RULINGS-20261129.md.
//   on the connection   <length> <0: plain | 1: sealed> <the frame>          sealed: <nonce, 12> <sealed bytes>
//   the frame, opened   <which message it is> <the protocol's word, 4 bytes> <what that protocol's driver packed>
// The key is computed from the Role's own secret and from nothing on the wire. A change is a point in the stream.
// Everything of a sealed Role is inside the seal. A plain frame for a sealed Role is rejected.
Codec::Codec(bool opener, std::string far, std::string fnid, std::string secrets, Say say)
    : opener_(opener), far_(std::move(far)), secrets_(std::move(secrets)), fnid_(std::move(fnid)), say_(std::move(say)) {
    if (RAND_bytes(nonce_head_, 8) != 1) throw Gone("this machine's libcrypto gave no random bytes for the nonce");
}

void Codec::setting(const std::string& role, std::optional<Setting> s) {
    {
        std::lock_guard<std::mutex> g(guard_);
        auto l = learned_.find(role);
        if (s && l != learned_.end() && !(l->second.step > (s->step < 0 ? 0 : s->step))) learned_.erase(l);   // the Role's own setting is here, and it is not behind
        settings_[role] = std::move(s);
        handed_.push_back(Item{CHANGED, 0, 0, role});
    }
    if (wake_) wake_();
}

// The Role's setting as this end has it: the program's, unless a frame has since opened only with the secret moved
// further forward than that setting says ([AN_END_THAT_IS_BEHIND_TAKES_WHAT_IT_LEARNED_V1]).
std::optional<Setting> Codec::setting_of(const std::string& role) {
    std::lock_guard<std::mutex> g(guard_);
    auto it = settings_.find(role);
    auto l = learned_.find(role);
    if (l != learned_.end() && (it == settings_.end() || !it->second || l->second.step > (it->second->step < 0 ? 0 : it->second->step))) return l->second;
    if (it != settings_.end() && it->second) return it->second;
    return std::nullopt;
}

void Codec::hand(Item i) {
    { std::lock_guard<std::mutex> g(guard_); handed_.push_back(std::move(i)); }
    if (wake_) wake_();
}

static std::pair<uint64_t, std::string> wanted(const std::optional<Setting>& s) {
    if (!s) return {0, DEFAULT_PROTECTION};
    return {s->number, s->protection.empty() ? std::string(DEFAULT_PROTECTION) : s->protection};
}

// [THE_KEY_IS_THE_ROLES_SECRET_V1] This side's key as the Role's setting stands: from the Role's own secret at the
// step this end is on, and from nothing else. No key when the Role is not sealed.
// [THE_SECRET_IS_AT_THE_LATER_STEP_V1] The Role's secret as this machine holds it for this connection, and the step it
// is at: the later of the step the process's setting names and the step the machine's secret file is at. The file is
// one for the node and each process is told of a new setting by its own held read, so for a moment the file is a step
// past the setting this connection was last given (simulator, 1 Dec 2026: the daemon on this library ended 3 of 418
// round trips at a key change, "step 2 is lower than the step this machine's secret is at (3)"). A secret moves forward
// only, so the later step is the one that can be computed and the one the far end is at or is coming to.
static Secret secret_now(const std::string& role, long want, const std::string& dir, long& step) {
    Secret at = secret_at(role, -1, dir);
    step = at.step;
    if (want >= 0) {
        if (!at.own) step = want;
        else if (want > at.step) { at = secret_at(role, want, dir); step = want; }
    }
    return at;
}

void Codec::key_now(Side& s, const std::optional<Setting>& held) {
    const auto want = wanted(held);
    if (want.first && !protection_known(want.second)) throw DoesNotOpen("the channel of '" + s.role + "' names the algorithm '" + want.second + "', which this machine has not registered");
    s.number = want.first; s.protection = want.second; s.key.clear(); s.secret.clear(); s.sealed = false; s.step = -1;
    if (!want.first) return;
    long step = -1;
    const Secret at = secret_now(lower(s.role), held ? held->step : -1, secrets_, step);
    s.step = step;
    s.key = key_for(at.value, lower(s.role));
    s.secret = at.value;
    s.sealed = true;
}

// Which message a frame is, as what is not already known at the far end ([_id_out]). For a sealed Role, inside the seal.
void Codec::id_out(Bytes& inner, uint64_t pid) {
    const uint64_t counter = pid >> 9; const int stream = int((pid >> 1) & 0xff); const bool reply = pid & 1;
    const bool same = stream == o_.last;
    uint64_t x = 0;
    if (counter) {
        const int64_t d = int64_t(counter) - int64_t(o_.count[stream]) - 1;
        x = 1 + (d >= 0 ? uint64_t(d) << 1 : (uint64_t(-d) << 1) - 1);
        o_.count[stream] = counter;
    }
    varint(inner, (x << 2) | (reply ? 2 : 0) | (same ? 1 : 0));
    if (!same) inner.push_back(uint8_t(stream));
    o_.last = stream;
}

// One frame of a Role appended to the unit ([_put]). [EVERYTHING_IN_THE_DATA_SEGMENT_IS_SEALED_V1]
void Codec::put(Bytes& unit, Side& s, uint64_t pid, const Bytes& data) {
    Bytes inner; inner.reserve(data.size() + 12);
    id_out(inner, pid);
    inner.insert(inner.end(), data.begin(), data.end());
    Bytes body;
    if (!s.sealed) { body.reserve(inner.size() + 1); body.push_back(0); body.insert(body.end(), inner.begin(), inner.end()); }
    else {
        // 12 bytes never used twice under any key: 8 drawn for this connection (and again when the count runs out) and
        // a count. An undone unit's nonce is not used again either: undo() does not put the count back.
        if (++nonce_n_ == 0) { if (RAND_bytes(nonce_head_, 8) != 1) throw Gone("no random bytes for the nonce"); nonce_n_ = 1; }
        uint8_t nonce[12]; const uint8_t aad[8] = {0, 0, 0, 0, 0, 0, 0, 0};
        std::memcpy(nonce, nonce_head_, 8);
        nonce[8] = uint8_t(nonce_n_ >> 24); nonce[9] = uint8_t(nonce_n_ >> 16); nonce[10] = uint8_t(nonce_n_ >> 8); nonce[11] = uint8_t(nonce_n_);
        const Bytes sealed = protections()[s.protection].seal(s.key, nonce, aad, inner.data(), inner.size());
        body.reserve(13 + sealed.size()); body.push_back(1);
        body.insert(body.end(), nonce, nonce + 12);
        body.insert(body.end(), sealed.begin(), sealed.end());
    }
    const size_t was = unit.size();
    varint(unit, body.size());
    unit.insert(unit.end(), body.begin(), body.end());
    o_.counts.sent += unit.size() - was;
}

static const Driver& driver_named(const std::optional<Setting>& s, const std::string& role) {
    const std::string name = s && !s->driver.empty() ? s->driver : "tcp";
    auto it = drivers().by_name.find(name);
    if (it == drivers().by_name.end()) throw Gone("the channel of '" + role + "' names the protocol '" + name + "', which this machine has not registered");
    return it->second;
}

static std::string running_of(const std::string& word, uint64_t number, const std::string& protection, bool sealed) {
    auto it = drivers().by_word.find(word);
    return "driver=" + (it == drivers().by_word.end() ? std::string() : it->second) + " number=" + std::to_string(number)
           + " protection=" + (sealed ? protection : std::string()) + " sealed=" + (sealed ? "true" : "false");
}

// This end's sending side for a Role, named on the connection before its first frame ([_out_side]). The name is a
// frame of the Role like any other: sealed when the Role is.
std::pair<int, Codec::Side*> Codec::out_side(Bytes& unit, const std::string& role, int stream) {
    if (stream < 0) {
        auto it = o_.stream.find(role);
        if (it == o_.stream.end()) {
            if (!opener_) throw Gone("this end did not open the connection to " + far_ + " and has no sequence for '" + role + "'");
            if (int(o_.stream.size()) >= STREAMS) throw Gone("the connection to " + far_ + " already carries " + std::to_string(STREAMS) + " Roles");
            it = o_.stream.emplace(role, int(o_.stream.size())).first;
        }
        stream = it->second;
    }
    Side& s = o_.side[stream];
    if (!s.named) {
        s.role = role;
        const auto held = setting_of(role);
        key_now(s, held);
        s.word = driver_named(held, role).word;
        put(unit, s, packet_id(0, stream, false), bytes_of(role));
        s.named = true;
        say("to " + far_ + ", sequence " + std::to_string(stream) + " is '" + role + "': " + running_of(s.word, s.number, s.protection, s.sealed));
    }
    return {stream, &s};
}

void Codec::call(Bytes& unit, int stream, Side& s, const Bytes& data) { put(unit, s, packet_id(0, stream, true), data); }

// [A_CHANGE_IS_A_POINT_IN_THE_STREAM_V1] Bring this end's sending for a Role to its setting: the switch call goes out
// the way things were, and everything after it is the new way. John, 29 Nov 2026: "Changing the key is a point in
// time on the wire. Before = one key, after = newly calculated key."
void Codec::catch_up(Bytes& unit, int stream, Side& s) {
    const auto held = setting_of(s.role);
    const std::string word = driver_named(held, s.role).word;
    if (word != s.word) {
        call(unit, stream, s, bytes_of(SWITCH_PROTOCOL));
        o_.counts.protocol[0]++;
        const std::string was = s.word;
        s.word = word; s.state.clear();
        say("to " + far_ + " for '" + s.role + "': SWITCH PROTOCOL sent; " + drivers().by_word[was] + " until here, " + drivers().by_word[word] + " from here");
    }
    const auto want = wanted(held);
    const long step = !want.first ? -1 : (held && held->step >= 0 ? held->step : s.step);
    // (a setting at a lower step than this side is at is the older one: [THE_SECRET_IS_AT_THE_LATER_STEP_V1])
    if ((want.first != 0) != s.sealed || (want.first && (want.second != s.protection || step > s.step))) {
        call(unit, stream, s, bytes_of(SWITCH_ENCRYPTION));
        o_.counts.encryption[0]++;
        key_now(s, held);
        s.state.clear();                                       // the protocol starts again from nothing at the switch, at both ends
        say("to " + far_ + " for '" + s.role + "': SWITCH ENCRYPTION sent; now " + running_of(s.word, s.number, s.protection, s.sealed));
    } else s.number = want.first;                              // (the owner wrote the setting again and the key did not change)
}

void Codec::take_handed() {
    std::deque<Item> got;
    { std::lock_guard<std::mutex> g(guard_); got.swap(handed_); }
    for (auto& i : got) o_.owed.push_back(std::move(i));
}

// What this end owes the far end without being asked, appended to the unit: a switch after a setting changed, REJECTED
// for a plain request that was not taken, HERE before a connection is ended. True when anything was appended.
bool Codec::owed_into(Bytes& unit) {
    const size_t was = unit.size();
    while (!o_.owed.empty()) {
        Item i = std::move(o_.owed.front()); o_.owed.pop_front();
        if (i.kind == NAMED) {                                  // the far end named a sequence: this end, which did not open the connection, sends that Role on it
            if (!opener_) o_.stream.emplace(i.role, i.stream);
        } else if (i.kind == CHANGED) {
            for (auto& kv : o_.side) if (kv.second.named && (i.role.empty() || kv.second.role == i.role)) catch_up(unit, kv.first, kv.second);
        } else if (i.kind == SAY_REJECTED) {
            auto sp = out_side(unit, i.role, i.stream);
            catch_up(unit, sp.first, *sp.second);
            call(unit, sp.first, *sp.second, with_number(REJECTED, i.n));
            o_.counts.not_opened_calls[0]++;
        } else if (i.kind == SEND_AGAIN) {                      // the far end said REJECTED from message i.n
            send_again(unit, i.stream, i.n);
        } else if (i.kind == THEY_HAVE) {                       // the far end said RECEIVED: no copy of those is kept
            auto k = kept_.find(i.stream);
            if (k != kept_.end() && i.n > k->second.base) {
                const uint64_t n = std::min<uint64_t>(i.n - k->second.base, k->second.kept.size());
                k->second.kept.erase(k->second.kept.begin(), k->second.kept.begin() + long(n));
                k->second.base = i.n;
            }
        } else if (i.kind == SAY_RECEIVED) {
            auto sp = out_side(unit, i.role, i.stream);
            call(unit, sp.first, *sp.second, with_number(RECEIVED, i.n));
            o_.counts.received_calls[0]++;
        } else if (i.kind == SAY_HERE) {
            // [AN_END_THAT_IS_BEHIND_IS_TOLD_WHERE_THE_ROLE_IS_V1] one call under each sealed Role's key as it is now
            std::vector<std::string> roles;
            { std::lock_guard<std::mutex> g(guard_); for (auto& kv : settings_) roles.push_back(kv.first); for (auto& kv : learned_) roles.push_back(kv.first); }
            std::sort(roles.begin(), roles.end()); roles.erase(std::unique(roles.begin(), roles.end()), roles.end());
            int said = 0;
            for (auto& role : roles) {
                try {
                    const auto held = setting_of(role);
                    if (!wanted(held).first) continue;
                    Side t; t.role = role; key_now(t, held);
                    Bytes d = bytes_of(HERE); d.insert(d.end(), role.begin(), role.end());
                    put(unit, t, packet_id(0, STREAMS - 1, true), d);
                    ++said;
                } catch (const DoesNotOpen&) {}
            }
            say("to " + far_ + ": what it sent opens under no key this machine holds; HERE said for " + std::to_string(said) + " sealed Role(s), and the connection is ended");
        }
    }
    return unit.size() != was;
}

void Codec::message(Bytes& unit, Side& s, uint64_t pid, const Bytes& m) {
    Bytes data = bytes_of(s.word);
    const Bytes packed = drivers().by_name[drivers().by_word[s.word]].pack(s.state, pid, m);
    data.insert(data.end(), packed.begin(), packed.end());
    put(unit, s, pid, data);
}

// [A_REJECTED_MESSAGE_IS_SEALED_AND_SENT_AGAIN_V1] The far end holds the Role sealed and did not take this end's plain
// messages from number `first` on: this end's copy of the Role's setting was a moment behind. The far end said so under
// the Role's key, and this end has taken what that proved. It switches, as at any change, says where it starts again,
// and sends those messages again, sealed, in their order. Nothing is lost and nothing is taken twice. An end that
// cannot seal (it holds no secret for the Role, or no setting says the Role is sealed) ends the connection with the
// reason. (core/channel_frame.py's _send_again.)
void Codec::send_again(Bytes& unit, int stream, uint64_t first) {
    auto it = o_.side.find(stream);
    if (it == o_.side.end() || !it->second.named) return;
    Side& s = it->second;
    Kept& k = kept_[stream];
    if (first < k.base || first > k.base + k.kept.size())
        throw Gone(far_ + " asks for '" + s.role + "''s messages again from number " + std::to_string(first) + " and this end holds " + std::to_string(k.base) + " to " + std::to_string(k.base + k.kept.size()));
    catch_up(unit, stream, s);
    if (!s.sealed)
        throw Gone(far_ + " holds '" + s.role + "' sealed and rejected this end's plain messages, and nothing this end holds says the Role is sealed: it cannot send them again");
    s.state.clear();
    call(unit, stream, s, with_number(AGAIN, first));
    o_.counts.again[0]++;
    uint64_t n = 0;
    for (size_t j = size_t(first - k.base); j < k.kept.size(); ++j, ++n) message(unit, s, k.kept[j].pid, k.kept[j].message);
    o_.counts.sent_again += n;
    say("to " + far_ + " for '" + s.role + "': " + std::to_string(n) + " message(s) rejected plain are sent again, sealed, from number " + std::to_string(first) + ", under " + running_of(s.word, s.number, s.protection, s.sealed));
}

bool Codec::next(Bytes& unit) {
    before_ = o_; can_undo_ = true; undo_kept_ = -1;
    if (!pending_.empty()) { unit.insert(unit.end(), pending_.begin(), pending_.end()); pending_.clear(); }
    take_handed();
    if (owed_into(unit)) return true;
    if (!ended_.empty()) throw Gone(ended_);
    return false;
}

bool Codec::one(Bytes& unit, const std::string& role, int stream, uint64_t counter, bool reply, const Bytes& m) {
    before_ = o_; can_undo_ = true; undo_kept_ = -1;
    if (!pending_.empty()) { unit.insert(unit.end(), pending_.begin(), pending_.end()); pending_.clear(); }
    take_handed();
    owed_into(unit);
    if (!ended_.empty()) throw Gone(ended_);
    auto sp = out_side(unit, role, stream);
    Side& s = *sp.second;
    if (!reply) counter = ++s.count;
    last_sequence_ = sp.first; last_counter_ = counter;
    catch_up(unit, sp.first, s);
    const uint64_t pid = packet_id(counter, sp.first, reply);
    kept_[sp.first].kept.push_back(KeptOne{pid, reply, m});     // until the far end says it has it
    undo_kept_ = sp.first;
    message(unit, s, pid, m);
    return true;
}

bool Codec::pack(const std::string& role, const Bytes& m, Bytes& unit) { return one(unit, role, -1, 0, false, m); }
bool Codec::pack_reply(const std::string& role, int sequence, uint64_t counter, const Bytes& m, Bytes& unit) { return one(unit, role, sequence, counter, true, m); }
bool Codec::pack_on(const std::string& role, int sequence, const Bytes& m, Bytes& unit) { return one(unit, role, sequence, 0, false, m); }
std::map<int, std::string> Codec::named() { std::lock_guard<std::mutex> g(guard_); return named_in_; }
std::vector<std::pair<std::string, Setting>> Codec::take_learned() { std::lock_guard<std::mutex> g(guard_); std::vector<std::pair<std::string, Setting>> out; out.swap(learned_news_); return out; }

void Codec::undo() {
    if (!can_undo_) return;
    o_ = before_; can_undo_ = false;
    if (undo_kept_ >= 0) { auto k = kept_.find(undo_kept_); if (k != kept_.end() && !k->second.kept.empty()) k->second.kept.pop_back(); undo_kept_ = -1; }
}

std::map<std::string, std::string> Codec::running() {
    std::map<std::string, std::string> out;
    for (auto& kv : o_.side) if (kv.second.named) out[kv.second.role] = running_of(kv.second.word, kv.second.number, kv.second.protection, kv.second.sealed);
    return out;
}

Counts Codec::counts() const {
    Counts c = o_.counts;
    c.received = received_; c.not_opened = rejected_;
    c.protocol[1] = protocol_in_; c.encryption[1] = encryption_in_; c.not_opened_calls[1] = rejected_calls_in_; c.again[1] = again_in_; c.received_calls[1] = received_calls_in_;
    return c;
}

// ---- the reader
bool Codec::try_open(const Bytes& key, const std::string& protection, const Bytes& body, Bytes& inner) {
    const uint8_t aad[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    return protections()[protection].open(key, body.data() + 1, aad, body.data() + 13, body.size() - 13, inner);
}

// [THE_SECRET_IS_ADVANCED_UNTIL_ITS_KEY_OPENS_V1] The secret this machine holds for the Role is moved forward a step at
// a time, in memory, and at each step its key is tried on this frame under each registered algorithm. Nothing is
// written to the secret's file here.
// `opened` is set when another Role's key has opened the frame: this Role's walk ends at its next step.
// The steps tried are first_step to last_step ahead of the step this machine is at.
bool Codec::search(const std::string& role, const Bytes& body, Bytes& inner, Side& found, int& ahead_out, const std::atomic<bool>* opened, int first_step, int last_step) {
    Secret at;
    long base = 0;
    try {
        const auto held = setting_of(role);
        at = secret_now(lower(role), held && held->number ? held->step : -1, secrets_, base);   // [THE_SECRET_IS_AT_THE_LATER_STEP_V1]
    } catch (const DoesNotOpen&) { return false; }
    Bytes secret = at.value;
    for (int ahead = 0; ahead <= last_step; ++ahead) {
        if (opened && opened->load(std::memory_order_relaxed)) return false;
        if (ahead) secret = next_secret(secret, lower(role), base + ahead);
        if (ahead < first_step) continue;
        const Bytes key = key_for(secret, lower(role));
        for (auto& kv : protections()) {
            if (!try_open(key, kv.first, body, inner)) continue;
            found.role = role; found.key = key; found.secret = secret; found.protection = kv.first; found.sealed = true; found.step = base + ahead;
            ahead_out = ahead;
            return true;
        }
        // John, 1 Dec 2026: "Add an explicit thread yield at the end of each iteration. That lets cores run." With more
        // Roles than cores, each walk gives its core up after a step, so every Role's walk moves a step at a time and
        // the one whose key opens the frame is reached after that many steps of each, not after the others' 100.
        if (opened) std::this_thread::yield();
    }
    return false;
}

namespace {
// [EVERY_ROLES_KEYS_ARE_TRIED_AT_ONCE_V1] The threads that try the Roles' keys on a frame no key in use opens. A thread
// is started when there is more work than threads waiting for it, and a thread that has waited a minute with no work
// ends. There is no fixed number of them.
class KeySearchThreads {
 public:
    void run(std::function<void()> work) {
        std::lock_guard<std::mutex> g(m_);
        work_.push_back(std::move(work));
        if (work_.size() > waiting_) { ++started_; std::thread([this] { thread(); }).detach(); }
        else wake_.notify_one();
    }
    unsigned long started() { std::lock_guard<std::mutex> g(m_); return started_; }
 private:
    void thread() {
        std::unique_lock<std::mutex> g(m_);
        for (;;) {
            if (work_.empty()) {
                ++waiting_;
                const bool some = wake_.wait_for(g, std::chrono::seconds(60), [this] { return !work_.empty(); });
                --waiting_;
                if (!some) return;                              // a minute with no work: this thread ends
            }
            auto work = std::move(work_.front());
            work_.pop_front();
            g.unlock();
            work();
            g.lock();
        }
    }
    std::mutex m_;
    std::condition_variable wake_;
    std::deque<std::function<void()>> work_;
    size_t waiting_ = 0;
    unsigned long started_ = 0;
};
KeySearchThreads& key_search_threads() { static auto* t = new KeySearchThreads; return *t; }   // (never destroyed: its threads outlive main's statics)
}  // namespace

// [EVERY_ROLES_KEYS_ARE_TRIED_AT_ONCE_V1] John, 30 Nov 2026: "Just hand the whole thing over to multiple threads. Only
// one will work." "Each thread tries its current key, then advances through 100 iterations. It doesn't have to reset
// the current key to do that. If it hits, it does the advance." "The winning thread sets the tuples."
// A frame no key in use opens is tried under every Role's current key, and when none opens it, it is given to one
// thread for each Role this machine holds a secret for, all at once. Each
// walks its own Role's secret forward in memory ([THE_SECRET_IS_ADVANCED_UNTIL_ITS_KEY_OPENS_V1]). At most one Role's
// key opens the frame, since every Role has a secret of its own. The thread whose key opens it records what the frame
// proved for the Role (learn) and the other walks end at their next step. A cipher checks its tag after the whole
// frame, so a wrong key is not known wrong sooner than that. The thread that takes the bytes off the connection holds
// its place here and does none of the search, so the frames after this one are still taken in order.
bool Codec::search_every_role(const std::vector<std::string>& roles, const Bytes& body, Bytes& inner, Side& found, int& ahead, std::string& role) {
    if (roles.empty()) return false;
    const auto began = std::chrono::steady_clock::now();
    // Every Role's current key first, on this thread: one try a Role, and in a network where nobody missed a key change
    // one of them opens the frame. Measured 1 Dec 2026 on 2 cores with a thread a Role from the first try: about half a
    // millisecond for each Role held, because the wrong Roles' walks of 100 steps held the cores before the right
    // Role's thread ran. The walks go to the threads only when no current key opens the frame.
    for (const auto& r : roles) {
        bool ok = false;
        try { ok = search(r, body, inner, found, ahead, nullptr, 0, 0); }
        catch (const std::exception& e) { say("from " + far_ + ": the key search for '" + r + "' stopped: " + e.what()); }
        if (ok) { role = r; learn(r, found, 0); return true; }
    }
    struct All {
        std::mutex m; std::condition_variable done; size_t left = 0; std::atomic<bool> opened{false};
        bool got = false; std::string role; Bytes inner; Side f; int ahead = 0;
    };
    auto all = std::make_shared<All>();
    all->left = roles.size();
    for (const auto& r : roles) {
        key_search_threads().run([this, all, r, &body] {
            Bytes in; Side f; int a = 0; bool ok = false;
            try { ok = search(r, body, in, f, a, &all->opened, 1, MAX_STEPS_AHEAD); }
            catch (const std::exception& e) { say("from " + far_ + ": the key search for '" + r + "' stopped: " + e.what()); }
            bool won = false;
            {
                std::lock_guard<std::mutex> g(all->m);
                if (ok && !all->got) { all->got = won = true; all->opened.store(true); all->role = r; all->inner = std::move(in); all->f = f; all->ahead = a; }
            }
            if (won) {
                try { learn(r, all->f, a); }
                catch (const std::exception& e) { say("from " + far_ + " for '" + r + "': what its frame proved could not be recorded: " + e.what()); }
            }
            std::lock_guard<std::mutex> g(all->m);
            if (--all->left == 0) all->done.notify_all();
        });
    }
    std::unique_lock<std::mutex> g(all->m);
    all->done.wait(g, [&] { return all->left == 0; });
    const double took = std::chrono::duration<double>(std::chrono::steady_clock::now() - began).count();
    char t[32]; std::snprintf(t, sizeof t, "%.6f", took);
    say("[EVERY_ROLES_KEYS_ARE_TRIED_AT_ONCE_V1] from " + far_ + ": a sealed frame of " + std::to_string(body.size()) + " bytes that no Role's current key opens was tried under "
        + std::to_string(roles.size()) + " Role(s) at once, a thread each, in " + t + " s (" + std::to_string(key_search_threads().started()) + " key-search thread(s) started so far): "
        + (all->got ? "opened by '" + all->role + "', " + std::to_string(all->ahead) + " step(s) ahead, " + all->f.protection : std::string("opened by none")));
    if (!all->got) return false;
    role = all->role; inner = std::move(all->inner); found = all->f; ahead = all->ahead;
    return true;
}

void Codec::found(const std::string& role, Side* side, const Side& f, int ahead) {
    if (side) { side->key = f.key; side->secret = f.secret; side->protection = f.protection; side->step = f.step; side->sealed = true; side->unsure = false; }
    say("from " + far_ + " for '" + role + "': its frame opens with this machine's secret moved forward " + std::to_string(ahead) + " step(s), " + f.protection);
}

// What a frame proved for a Role, recorded by the thread whose key opened it ([EVERY_ROLES_KEYS_ARE_TRIED_AT_ONCE_V1]).
void Codec::learn(const std::string& role, const Side& f, int ahead) {
    (void)ahead;
    bool learned = false;
    {
        std::lock_guard<std::mutex> g(guard_);
        auto it = settings_.find(role);
        const bool none = it == settings_.end() || !it->second;
        if (none || !it->second->number || f.step > (it->second->step < 0 ? 0 : it->second->step)) {
            Setting l; l.number = none || !it->second->number ? 1 : it->second->number; l.protection = f.protection; l.step = f.step;
            l.driver = none ? std::string("tcp") : it->second->driver;
            auto was = learned_.find(role);
            learned = was == learned_.end() || was->second.protection != l.protection || was->second.step != l.step;
            if (was != learned_.end()) l.driver = was->second.driver;
            if (!(none ? false : (it->second->number && it->second->step == f.step && it->second->protection == f.protection))) learned_[role] = l; else learned = false;
            if (learned) { handed_.push_back(Item{CHANGED, 0, 0, role}); learned_news_.emplace_back(role, l); }
        }
    }
    if (learned) {
        say("for '" + role + "': this end runs what that frame proved, " + f.protection + " at step " + std::to_string(f.step) + ", until it is given the Role's setting at that step or later");
        if (wake_) wake_();
    }
}

// Whether this end can send the Role now: it opened the connection, or the far end has named the Role's sequence.
bool Codec::can_send(const std::string& role) {
    if (opener_) return true;
    take_handed();
    Bytes none; owed_into(none);                               // (a NAMED handed by the reader is taken; anything owed stays owed)
    if (!none.empty()) { /* put back what was produced: it is sent by the next unit */ pending_.insert(pending_.end(), none.begin(), none.end()); }
    return o_.stream.count(role) != 0;
}

std::optional<Setting> Codec::proved(const std::string& role) {
    std::lock_guard<std::mutex> g(guard_);
    auto l = learned_.find(role);
    if (l == learned_.end()) return std::nullopt;
    return l->second;
}

bool Codec::take(Bytes& body) {
    size_t p = at_;
    uint64_t n = 0; int shift = 0;
    for (;;) {
        if (p >= buf_.size()) return false;
        const uint8_t b = buf_[p++]; n |= uint64_t(b & 0x7f) << shift; shift += 7;
        if (!(b & 0x80)) break;
        if (shift > 70) throw Gone("a number from " + far_ + " does not end: the far end does not speak this frame");
    }
    if (n < 1 || n > MAX_FRAME) throw Gone("a frame from " + far_ + " gives its length as " + std::to_string(n) + ": the far end does not speak this frame");
    if (buf_.size() - p < n) return false;
    body.assign(buf_.begin() + long(p), buf_.begin() + long(p + n));
    p += n;
    received_ += p - at_; at_ = p;
    return true;
}

// One frame taken in: a name, a call, or a message ([_one]).
void Codec::frame(const Bytes& body, std::vector<Message>& out) {
    std::string role; bool sealed = false, searched = false; Side f; int ahead = 0;
    Bytes inner;
    if (body[0] == 1) {
        sealed = true;
        if (body.size() < 1 + 12 + TAG) throw Gone("a sealed frame from " + far_ + " is " + std::to_string(body.size()) + " bytes");
        std::vector<int> order;
        if (in_.count(opened_last_)) order.push_back(opened_last_);
        for (auto& kv : in_) if (kv.first != opened_last_) order.push_back(kv.first);
        bool opened = false;
        for (int st : order) {
            Side& x = in_[st];
            if (!x.sealed) continue;
            if (try_open(x.key, x.protection, body, inner)) { role = x.role; opened_last_ = st; f = x; opened = true; break; }
        }
        if (!opened) {
            // [A_SWITCH_IS_COMPLETED_WHERE_IT_IS_READ_V1] (2 Dec 2026) A switch of encryption was read on a sequence, and
            // this is what follows it. The switch is completed here, on the thread that reads the connection, before
            // anything more is read: the new key is computed from the secret THAT SIDE OF THE CONNECTION is using,
            // moved forward, under each algorithm. John: "The key is switched inline and there is no resend." "If
            // there is a switch, you do the switch then and there and do not return from that call until you do."
            // Until this the new key was looked for from the secret this PROCESS is on, which its own copy of the
            // Role's setting moves by another path: when that copy was already a step past the sender's switch (two
            // switches close together, this machine quicker to wake), no key this end could still compute opened
            // what followed, HERE was said, the connection was ended and every request on it failed.
            for (auto& kv : in_) {
                Side& x = kv.second;
                if (!x.unsure || !x.sealed || x.secret.empty()) continue;
                Bytes secret = x.secret;
                for (int a = 0; a <= MAX_STEPS_AHEAD && !opened; ++a) {
                    if (a) secret = next_secret(secret, lower(x.role), x.step + a);
                    const Bytes key = key_for(secret, lower(x.role));
                    for (auto& p : protections()) {
                        if (!try_open(key, p.first, body, inner)) continue;
                        f = Side(); f.role = x.role; f.key = key; f.secret = secret; f.protection = p.first; f.sealed = true; f.step = x.step + a;
                        role = x.role; ahead = a; opened = searched = true; opened_last_ = kv.first;
                        break;
                    }
                }
                if (opened) {
                    try { learn(role, f, ahead); }               // this process's own sending for the Role moves to it too, as when any frame proves it
                    catch (const std::exception& e) { say("from " + far_ + " for '" + role + "': what the switch proved could not be recorded: " + e.what()); }
                    break;
                }
            }
        }
        if (!opened) {
            std::vector<std::string> roles;
            for (auto& kv : in_) roles.push_back(kv.second.role);
            { std::lock_guard<std::mutex> g(guard_); for (auto& kv : settings_) roles.push_back(kv.first); for (auto& kv : learned_) roles.push_back(kv.first); }
            for (auto& r : roles_held(secrets_)) roles.push_back(r);
            std::set<std::string> seen;
            std::vector<std::string> each;
            for (auto& r : roles) if (seen.insert(r).second) each.push_back(r);
            if (search_every_role(each, body, inner, f, ahead, role)) opened = searched = true;
        }
        if (!opened) {
            ended_ = "a sealed frame from " + far_ + " opens under no key this machine holds, nor under any of the " + std::to_string(MAX_STEPS_AHEAD)
                     + " steps after the secrets it holds. If this machine's secret is the one that is wrong, take it again from the FrogNet QR code";
            say(ended_);
            hand(Item{SAY_HERE, 0, 0, ""});
            return;
        }
        uint32_t n = (uint32_t(body[9]) << 24) | (uint32_t(body[10]) << 16) | (uint32_t(body[11]) << 8) | uint32_t(body[12]);
        if (nonce_in_set_ && std::memcmp(nonce_in_head_, body.data() + 1, 8) == 0 && n <= nonce_in_n_)
            throw Gone("a sealed frame from " + far_ + " was already taken on this connection: refused");
        std::memcpy(nonce_in_head_, body.data() + 1, 8); nonce_in_n_ = n; nonce_in_set_ = true;
    } else if (body[0] == 0) inner.assign(body.begin() + 1, body.end());
    else throw Gone("a frame from " + far_ + " begins with no word this frame knows: the far end does not speak it");
    // which message it is ([_id_in]): once for each frame, in order, and only for a frame that is taken
    size_t i = 0; uint64_t z = 0; int shift = 0;
    for (;;) {
        if (i >= inner.size() || shift > 70) throw Gone("a frame from " + far_ + " does not say which message it is");
        const uint8_t b = inner[i++]; z |= uint64_t(b & 0x7f) << shift; shift += 7;
        if (!(b & 0x80)) break;
    }
    int stream = last_in_;
    if (!(z & 1)) { if (i >= inner.size()) throw Gone("a frame from " + far_ + " does not say which sequence it is on"); stream = inner[i++]; }
    last_in_ = stream;
    uint64_t x = z >> 2, counter = 0;
    if (x) {
        x -= 1;
        counter = uint64_t(int64_t(count_in_[stream]) + 1 + ((x & 1) ? -int64_t((x + 1) >> 1) : int64_t(x >> 1)));
        count_in_[stream] = counter;
    }
    const bool reply = (z & 2) != 0;
    const Bytes data(inner.begin() + long(i), inner.end());
    const std::string first4(data.begin(), data.begin() + long(std::min<size_t>(4, data.size())));
    if (counter == 0 && reply && first4 == HERE) {              // [AN_END_THAT_IS_BEHIND_IS_TOLD_WHERE_THE_ROLE_IS_V1]
        if (!sealed || std::string(data.begin() + 4, data.end()) != role) throw Gone("a HERE call from " + far_ + " that is not sealed under its Role's key: refused");
        if (searched) found(role, nullptr, f, ahead);
        here_in_++;                                             // [A_HERE_ENDS_THE_CONNECTION_AT_BOTH_ENDS_V1]: feed() ends it
        return;
    }
    if (counter == 0 && !reply) {                               // the first frame of a sequence, this direction: its Role
        const std::string name(data.begin(), data.end());
        if (!sealed) role = name;                               // (a name is only a name: what follows on it is judged frame by frame)
        else if (name != role) throw Gone("a sequence from " + far_ + " named '" + name + "' in a frame that the key of '" + role + "' opened: refused");
        Side& s = in_[stream] = Side();
        s.role = role; s.named = true;
        if (sealed) { s.key = f.key; s.secret = f.secret; s.protection = f.protection; s.step = f.step; s.sealed = true; opened_last_ = stream; }
        { std::lock_guard<std::mutex> g(guard_); named_in_[stream] = role; }
        hand(Item{NAMED, stream, 0, role});
        if (searched) found(role, &s, f, ahead);
        say("from " + far_ + ", sequence " + std::to_string(stream) + " is '" + role + "'" + (s.sealed ? ", sealed with " + s.protection : ", not sealed"));
        return;
    }
    auto it = in_.find(stream);
    if (it == in_.end()) throw Gone("a frame from " + far_ + " on sequence " + std::to_string(stream) + ", which nothing has named");
    Side& side = it->second;
    if (!sealed) {
        // [SEALED_IS_SEALED_V1] John, 29 Nov 2026: "Unsealed can exist. If an unsealed data segment is received on a
        // sealed Role it is rejected. Sealed is sealed." "Either the role is sealed or not. One setting for all."
        // A sender that holds the Role's secret and goes plain says so first, under the key: the switch call is the point
        // in the stream, and what follows it on that sequence is taken plain. Nobody without the secret can make that call.
        if (wanted(setting_of(side.role)).first && counter && !side.unsure) {
            // Not taken, and nothing after it on its sequence is until the sender starts again under the key. Its sender
            // is told REJECTED, with the number of the first message not taken, under the Role's key
            // ([A_REJECTED_MESSAGE_IS_SEALED_AND_SENT_AGAIN_V1]).
            rejected_++;
            if (side.lost) return;
            side.lost = true; side.state.clear();
            say("[SEALED_IS_SEALED_V1] from " + far_ + " for '" + side.role + "', which is sealed: a plain message, rejected. Nothing of this sequence is taken from message number "
                + std::to_string(side.got) + " until the sender starts again under the key");
            hand(Item{SAY_REJECTED, stream, side.got, side.role});
            return;
        }
        side.sealed = false; side.key.clear();
    } else if (role != side.role) throw Gone("a frame from " + far_ + " on the sequence of '" + side.role + "' that the key of '" + role + "' opened: refused");
    else { if (searched) found(role, &side, f, ahead); side.unsure = false; }
    if (counter == 0) {                                         // a call
        if (first4 == SWITCH_PROTOCOL && data.size() == 4) { protocol_in_++; side.state.clear(); say("from " + far_ + " for '" + side.role + "': SWITCH PROTOCOL read"); }
        else if (first4 == SWITCH_ENCRYPTION && data.size() == 4) { encryption_in_++; side.unsure = sealed;   /* only a switch said under the key lets plain frames follow */ side.state.clear(); say("from " + far_ + " for '" + side.role + "': SWITCH ENCRYPTION read: what follows is the new way"); }
        else if (!sealed && (first4 == REJECTED || first4 == AGAIN || first4 == RECEIVED) && wanted(setting_of(side.role)).first) {
            /* said plain of a sealed Role: it changes nothing here */
        } else if (first4 == REJECTED && sealed) {
            rejected_calls_in_++;
            // The far end, which holds the Role's secret, says under its key that the Role is sealed: this end's copy of
            // the setting is behind. It runs what this frame of the Role proved, and sends again from there.
            const uint64_t first = number_in(data.data() + 4, data.size() - 4);
            say("from " + far_ + " for '" + side.role + "': REJECTED: this end's messages from number " + std::to_string(first) + " were plain and the Role is sealed; they were not taken");
            learn(side.role, side, 0);
            hand(Item{SEND_AGAIN, stream, first, side.role});
        } else if (first4 == AGAIN) {
            again_in_++;
            const uint64_t first = number_in(data.data() + 4, data.size() - 4);
            side.state.clear();
            if (first > side.got) {                             // the sender is past what this end has: it has not started again from what this end lacks
                if (side.lost) hand(Item{SAY_REJECTED, stream, side.got, side.role});
            } else if (side.lost || first < side.got) {
                side.lost = false; side.skip = side.got - first;
                say("from " + far_ + " for '" + side.role + "': the sender starts again from message number " + std::to_string(first) + "; this end has " + std::to_string(side.got));
            }
        } else if (first4 == RECEIVED) {
            received_calls_in_++;
            hand(Item{THEY_HAVE, stream, number_in(data.data() + 4, data.size() - 4), ""});
        } else throw Gone("a call from " + far_ + " for '" + side.role + "' that this end does not know");
        return;
    }
    auto name = drivers().by_word.find(first4);
    if (first4.size() != 4 || name == drivers().by_word.end()) throw Gone("data from " + far_ + " for '" + side.role + "' begins with no registered protocol's word: refused");
    if (first4 != side.word) { side.word = first4; side.state.clear(); }
    if (side.lost) return;                                      // (after a rejected one: not taken until the sender starts again)
    Message m;
    m.data = drivers().by_name[name->second].unpack(side.state, packet_id(counter, stream, reply), data.data() + 4, data.size() - 4);
    if (side.skip) { side.skip--; return; }                     // sent again, and this end already had it
    side.got++;
    if (++side.since >= uint64_t(SAY_RECEIVED_EVERY)) { side.since = 0; hand(Item{SAY_RECEIVED, stream, side.got, side.role}); }
    m.role = side.role; m.sequence = stream; m.counter = counter; m.reply = reply;
    out.push_back(std::move(m));
}

void Codec::feed(const uint8_t* p, size_t n, std::vector<Message>& out) {
    if (!ended_.empty()) throw Gone(ended_);
    buf_.insert(buf_.end(), p, p + n);
    Bytes body;
    while (ended_.empty() && take(body)) frame(body, out);
    // [A_HERE_ENDS_THE_CONNECTION_AT_BOTH_ENDS_V1] HERE is said by an end that could not open what this end sent, before
    // it ends the connection. On a socket this end then reads the close. On a wire session's pipe nothing closes: the
    // session goes on carrying other traffic, and this end went on sending into a connection the far end had dropped
    // (simulator, 1 Dec 2026, machines told only auto: New-York-1 named a Role under the step its secret file was at
    // 1.3 ms before the file moved; Seattle3B, a step on, could not open it, said HERE and ended; every request from
    // New-York-1 on that connection timed out for 60 s). So the end that is told HERE ends the connection too, once it
    // has taken what the HERE calls it has in hand prove. It is in step, and what it sends next opens a new one.
    if (here_in_ && ended_.empty()) {
        ended_ = far_ + " said HERE for " + std::to_string(here_in_) + " Role(s): it could not open what this end sent and has ended this connection. "
                 "This end has taken where those Roles are, and the next message opens a connection again";
        say(ended_);
        throw Gone(ended_);
    }
    if (at_ > 0 && (at_ == buf_.size() || at_ > (1u << 16))) { buf_.erase(buf_.begin(), buf_.begin() + long(at_)); at_ = 0; }
}

}   // namespace channel_frame
