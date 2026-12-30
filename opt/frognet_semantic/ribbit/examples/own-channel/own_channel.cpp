// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// own_channel.cpp -- a protocol and a cipher of your own, in the frame library every proxy and daemon loads.
// Change what is between the braces to what you want on the wire. See README.md beside this file.
#include "channel_frame.hpp"
#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <algorithm>
using namespace channel_frame;

namespace {

// ---- the protocol "padded": every message leaves at a multiple of BLOCK bytes, so its length says nothing about it
constexpr size_t BLOCK = 1024;

Bytes pad(DriverState&, uint64_t, const Bytes& m) {
    Bytes out{uint8_t(m.size() >> 24), uint8_t(m.size() >> 16), uint8_t(m.size() >> 8), uint8_t(m.size())};
    out.insert(out.end(), m.begin(), m.end());
    out.resize((out.size() + BLOCK - 1) / BLOCK * BLOCK, 0);
    return out;
}

Bytes unpad(DriverState&, uint64_t, const uint8_t* p, size_t n) {
    if (n < 4) throw Gone("not a message of padded's");
    const size_t m = size_t(p[0]) << 24 | size_t(p[1]) << 16 | size_t(p[2]) << 8 | p[3];
    if (m > n - 4) throw Gone("not a message of padded's");
    return Bytes(p + 4, p + 4 + m);
}

// ---- the cipher "two-ciphers": AES-256-GCM, and ChaCha20-Poly1305 around it, each under a key of its own.
// Both have to be broken to read a message, and both check that nothing in it was changed.
Bytes half(const Bytes& key, const char* which) {
    uint8_t out[EVP_MAX_MD_SIZE]; unsigned n = 0;
    HMAC(EVP_sha384(), key.data(), int(key.size()), reinterpret_cast<const uint8_t*>(which), 5, out, &n);
    return Bytes(out, out + 32);
}

bool run(bool seal, const EVP_CIPHER* c, const Bytes& key, const uint8_t* nonce, const uint8_t* p, size_t n, Bytes& out) {
    if (!seal && n < TAG) return false;
    const size_t body = seal ? n : n - TAG; int a = 0, b = 0;
    out.assign(body + TAG, 0);
    EVP_CIPHER_CTX* x = EVP_CIPHER_CTX_new();
    bool ok = x && EVP_CipherInit_ex(x, c, nullptr, key.data(), nonce, seal) == 1
              && EVP_CipherUpdate(x, out.data(), &a, p, int(body)) == 1
              && (seal || EVP_CIPHER_CTX_ctrl(x, EVP_CTRL_AEAD_SET_TAG, TAG, const_cast<uint8_t*>(p + body)) == 1)
              && EVP_CipherFinal_ex(x, out.data() + a, &b) == 1
              && (!seal || EVP_CIPHER_CTX_ctrl(x, EVP_CTRL_AEAD_GET_TAG, TAG, out.data() + body) == 1);
    EVP_CIPHER_CTX_free(x);
    if (ok) out.resize(seal ? body + TAG : body);
    return ok;
}

Bytes seal(const Bytes& key, const uint8_t nonce[12], const uint8_t*, const uint8_t* p, size_t n) {
    Bytes inner, outer;
    if (!run(true, EVP_aes_256_gcm(), half(key, "inner"), nonce, p, n, inner) ||
        !run(true, EVP_chacha20_poly1305(), half(key, "outer"), nonce, inner.data(), inner.size(), outer)) throw Gone("two-ciphers could not seal");
    return outer;
}

bool open(const Bytes& key, const uint8_t nonce[12], const uint8_t*, const uint8_t* p, size_t n, Bytes& out) {
    Bytes inner;
    return run(false, EVP_chacha20_poly1305(), half(key, "outer"), nonce, p, n, inner) &&
           run(false, EVP_aes_256_gcm(), half(key, "inner"), nonce, inner.data(), inner.size(), out);
}

// ---- their names: what an administrator sets a Role to
const bool registered = [] {
    register_driver("padded", "PAD\x01", pad, unpad);
    register_protection("two-ciphers", seal, open);
    return true;
}();

}  // namespace
