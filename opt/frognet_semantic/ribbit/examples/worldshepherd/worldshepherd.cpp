// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
// worldshepherd.cpp -- [WORLDSHEPHERD_ON_THE_SESSION_V1] WorldShepherd's session client, as a C interface (libworldshepherd.so / worldshepherd.dll) over
// this tree's own session client, frogram::Session: one permanent FNW1 connection per region, semantically
// compressed, the same client fdf-client uses. Python reaches it through ctypes (ribbit.py).
//
//   kr_open(host, port, api, &err)                    a session to the region at host:port (api: "/ram.php")
//   kr_write(h, s, v, i, bag_json, flags, &err)       posted: goes out, nothing is waited for. flags 1 (own): the tuple
//                                                     goes ({} written) when this session ends [OWNED_CELL_GOES_WITH_THE_SESSION_V1];
//                                                     flags 2 (permanent): filed, and back after the region restarts [PERMANENT_CELL_V1]
//   kr_read(h, s, v, i, after, wait_s, &err)          a family read (i "" = any instance); after>=0 with wait_s>0 is the
//                                                     trigger: held until something is written past `after`.
//                                                     Returns a JSON array of {id, variable, instance, bag}
//   kr_call(h, method, path, body, &err)              any request on the session (FD&F's op=rina); returns its JSON
//   kr_call_many(h, method, path, bodies, &err)       many calls in flight at once; returns when all are answered
//   kr_call_text(h, method, path, body, timeout_s, &err)  the same, answered as text (FD&F's held op=rina_block wait)
//   kr_refused(h)                                     how many posted writes the region refused so far
//   kr_newest(h, service, variable, &err)             the newest id in a family now: where "from now" begins
//   kr_follow(h, service, variable, after, &err)      a standing read on a family (after < 0: what is written from now
//                                                     on); kr_follow_next(f, wait_s, &err): its rows since the last
//                                                     call, as kr_read gives them ("[]" when wait_s passed with none);
//                                                     kr_follow_hold(f, on, &err): suspend (0) or resume (1) it;
//                                                     kr_follow_free(f)
//   kr_end(h)                                         ends the session (its sockets are shut down); kr_close frees it
//   kr_channel_now(); kr_channel_news()              the Role's channel as this process runs it, and its changes
//   kr_close(h); kr_free(s)
// A failure returns NULL / -1 and sets *err (free it with kr_free). Nothing is retried here: the caller says it.
#include "frogram.hpp"
#include "role_channel.hpp"
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <memory>
#include <mutex>
#include <vector>
#include <string>
#ifdef _WIN32
#  define KR_API extern "C" __declspec(dllexport)
#else
#  define KR_API extern "C" __attribute__((visibility("default")))
#endif
using frogram::Json;

namespace {
struct KR { frogram::Session s; std::string api; KR(const char* h, int p, const char* a) : s(h, p, a), api(a) {} };
char* dupe(const std::string& x) { char* r = static_cast<char*>(malloc(x.size() + 1)); memcpy(r, x.c_str(), x.size() + 1); return r; }
void fail(char** err, const std::string& why) { if (err) *err = dupe(why); }
void dump(const Json& j, std::string& o) {
    switch (j.type) {
        case Json::Null: o += "null"; return;
        case Json::Bool: o += j.b ? "true" : "false"; return;
        case Json::Num: { char b[40]; snprintf(b, sizeof b, "%.17g", j.n); o += b; return; }
        case Json::Str: o += Json::quote(j.s); return;
        case Json::Arr: o += '['; for (size_t k = 0; k < j.a.size(); ++k) { if (k) o += ','; dump(j.a[k], o); } o += ']'; return;
        case Json::Obj: o += '{'; for (size_t k = 0; k < j.o.size(); ++k) { if (k) o += ','; o += Json::quote(j.o[k].first); o += ':'; dump(j.o[k].second, o); } o += '}'; return;
    }
}
std::string urlenc(const std::string& s) {
    static const char* hx = "0123456789ABCDEF"; std::string o;
    for (unsigned char c : s) { if (isalnum(c) || c == '-' || c == '_' || c == '.' || c == '~') o += char(c); else { o += '%'; o += hx[c >> 4]; o += hx[c & 15]; } }
    return o;
}
}  // namespace

KR_API void* kr_open(const char* host, int port, const char* api, char** err) {
    try { return new KR(host, port, api); } catch (const std::exception& e) { fail(err, std::string(host) + ":" + std::to_string(port) + ": " + e.what()); return nullptr; }
}
KR_API void kr_close(void* h) { delete static_cast<KR*>(h); }
// [A_MACHINE_GONE_IS_SAID_BY_THE_PLATFORM_V1] end the session without freeing it: its sockets are shut down, every call on it
// (a held read on another thread included) fails as it does for a closed socket, and kr_close frees it later
KR_API void kr_end(void* h) { if (h) static_cast<KR*>(h)->s.shutdown(); }
KR_API void kr_free(char* s) { free(s); }
// [A_CHANGE_OF_THE_CHANNEL_IS_RECORDED_V1] (John, 6 Dec 2026: "I was making key and protocol changes during this run. I
// need to have those reflected in the log.") what this process's RAM connections for its Role run now, in words
// (protocol, cipher, key step); and each change of it since the last call, one a line "<unix time>\t<words>\t<how>".
// Free each with kr_free.
KR_API char* kr_channel_now() { return strdup(role_channel::now().c_str()); }
KR_API char* kr_channel_news() { return strdup(role_channel::news().c_str()); }
KR_API int kr_write(void* h, const char* s, const char* v, const char* i, const char* bag, int flags, char** err) {
    KR* k = static_cast<KR*>(h);
    try { k->s.post("POST", k->api + "?op=write", "{\"service\":" + Json::quote(s) + ",\"variable\":" + Json::quote(v) + ",\"instance\":" +
                    Json::quote(i) + ",\"bag\":" + bag + ((flags & 1) ? ",\"own\":true" : "") + ((flags & 2) ? ",\"permanent\":true" : "") + "}"); return 0; }
    catch (const std::exception& e) { fail(err, e.what()); return -1; }
}
KR_API char* kr_read(void* h, const char* s, const char* v, const char* i, long long after, double wait_s, char** err) {
    KR* k = static_cast<KR*>(h);
    std::string q = k->api + "?op=read&service=" + urlenc(s);
    if (*v) q += "&variable=" + urlenc(v);
    if (*i) q += "&instance=" + urlenc(i);
    if (after >= 0) q += "&after=" + std::to_string(after);
    if (wait_s > 0) { char b[32]; snprintf(b, sizeof b, "&wait_s=%.3f", wait_s); q += b; }
    try {
        Json o = k->s.call("GET", q, "", 15.0 + wait_s);
        const Json& rows = o["rows"].type == Json::Arr ? o["rows"] : o["cells"];
        std::string out = "["; bool first = true;
        for (auto& r : rows.a) {
            out += first ? "{" : ",{"; first = false;
            out += "\"id\":" + std::to_string(uint64_t(r["id"].n)) + ",\"variable\":" + Json::quote(r["variable"].s) +
                   ",\"instance\":" + Json::quote(r["instance"].s) + ",\"bag\":"; dump(r["bag"], out); out += "}";
        }
        return dupe(out + "]");
    } catch (const std::exception& e) { fail(err, e.what()); return nullptr; }
}
KR_API char* kr_call(void* h, const char* method, const char* path, const char* body, char** err) {
    KR* k = static_cast<KR*>(h);
    try { std::string out; dump(k->s.call(method, path, body ? body : ""), out); return dupe(out); }
    catch (const std::exception& e) { fail(err, e.what()); return nullptr; }
}
// [MANY_CALLS_ARE_IN_FLIGHT_AT_ONCE_V1] (John's nodes, 1 Dec 2026: in a race the machines in Seattle finished in 7 s and the
// ones in New York in 24 and 49 s -- "That indicates sequential operations again". Each claim was a call a thread
// waited on, so a machine 100 ms from the RAM host made as many claims a second as it had threads.) Every body is sent
// at once on the session (Session::call_async: any number in flight, [NOBODY_WAITS_V1]) and this returns when each
// has been answered. bodies: one request body a line. Returns one line for each, in the same order:
// "<milliseconds it took>\t<the reply's JSON>". A call that could not be made or whose session went fails the whole:
// NULL and *err, and the caller makes them again (each carries its own number).
KR_API char* kr_call_many(void* h, const char* method, const char* path, const char* bodies, char** err) {
    KR* k = static_cast<KR*>(h);
    try {
        std::vector<std::string> in; { std::string all(bodies ? bodies : ""); size_t a = 0;
            while (a <= all.size()) { size_t b = all.find('\n', a); if (b == std::string::npos) b = all.size();
                if (b > a) in.push_back(all.substr(a, b - a)); a = b + 1; } }
        struct Wait { std::mutex m; std::condition_variable cv; size_t left; std::string bad; std::vector<std::string> out; };
        auto w = std::make_shared<Wait>(); w->left = in.size(); w->out.resize(in.size());
        for (size_t i = 0; i < in.size(); ++i) {
            const auto t0 = std::chrono::steady_clock::now();
            k->s.call_async(method, path, in[i], [w, i, t0](int status, std::string body, std::string e) {
                const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
                for (char& c : body) if (c == '\n') c = ' ';
                std::lock_guard<std::mutex> g(w->m);
                if (!e.empty()) { if (w->bad.empty()) w->bad = e; }
                else if (status != 200) { if (w->bad.empty()) w->bad = "HTTP " + std::to_string(status) + ": " + body.substr(0, 300); }
                else { char t[32]; snprintf(t, sizeof t, "%.3f\t", ms); w->out[i] = t + body; }
                if (--w->left == 0) w->cv.notify_all();
            });
        }
        std::unique_lock<std::mutex> l(w->m); w->cv.wait(l, [&] { return w->left == 0; });
        if (!w->bad.empty()) { fail(err, w->bad); return nullptr; }
        std::string all; for (auto& o : w->out) { all += o; all += '\n'; }
        return dupe(all);
    } catch (const std::exception& e) { fail(err, e.what()); return nullptr; }
}
KR_API char* kr_call_text(void* h, const char* method, const char* path, const char* body, double timeout_s, char** err) {
    KR* k = static_cast<KR*>(h);
    try { return dupe(k->s.call_text(method, path, body ? body : "", timeout_s)); }
    catch (const std::exception& e) { fail(err, e.what()); return nullptr; }
}
// [NEWEST_ID_V1] the newest id written to a family now (variable "": the whole service): where a reader that wants only
// what is written from now on begins. -1 and *err when it could not be asked.
KR_API long long kr_newest(void* h, const char* s, const char* v, char** err) {
    KR* k = static_cast<KR*>(h);
    try { frogram::Memory m(k->s, k->api); return (long long)m.newest_id(s ? s : "", v ? v : ""); }
    catch (const std::exception& e) { fail(err, e.what()); return -1; }
}
// [A_STANDING_READ_IS_SUSPENDED_BY_ITS_READER_V1] the platform's standing read ([FOLLOW_STREAM_V1]): one request, and the memory
// gives each batch written to the family as it is written. Its rows wait here until kr_follow_next takes them.
namespace {
struct Standing { KR* k; std::string s, v; std::mutex m; std::condition_variable cv; std::string rows, err; };
}
KR_API void* kr_follow(void* h, const char* s, const char* v, long long after, char** err) {
    KR* k = static_cast<KR*>(h);
    auto* box = new std::shared_ptr<Standing>(std::make_shared<Standing>());
    std::shared_ptr<Standing> st = *box; st->k = k; st->s = s ? s : ""; st->v = v ? v : "";
    try {
        frogram::Memory m(k->s, k->api);
        m.follow(st->s, st->v, "", after, [st](std::vector<frogram::RawCell>& rows, const std::string& e) {
            std::string out;
            for (auto& r : rows) {
                out += out.empty() ? "{" : ",{";
                out += "\"id\":" + std::to_string(r.id) + ",\"variable\":" + Json::quote(r.variable) + ",\"instance\":" + Json::quote(r.instance) +
                       ",\"bag\":" + (r.gone ? std::string("{}") : r.text()) + "}";
            }
            std::lock_guard<std::mutex> g(st->m);
            if (!out.empty()) { if (!st->rows.empty()) st->rows += ","; st->rows += out; }
            if (!e.empty()) st->err = e;
            st->cv.notify_all();
        });
        return box;
    } catch (const std::exception& e) { delete box; fail(err, e.what()); return nullptr; }
}
KR_API char* kr_follow_next(void* f, double wait_s, char** err) {
    std::shared_ptr<Standing> st = *static_cast<std::shared_ptr<Standing>*>(f);
    std::unique_lock<std::mutex> g(st->m);
    st->cv.wait_for(g, std::chrono::duration<double>(wait_s > 0 ? wait_s : 0), [&] { return !st->rows.empty() || !st->err.empty(); });
    if (st->rows.empty() && !st->err.empty()) { fail(err, "the standing read ended: " + st->err); return nullptr; }
    std::string out = "[" + st->rows + "]"; st->rows.clear();
    return dupe(out);
}
KR_API int kr_follow_hold(void* f, int on, char** err) {
    std::shared_ptr<Standing> st = *static_cast<std::shared_ptr<Standing>*>(f);
    try { frogram::Memory m(st->k->s, st->k->api); m.follow_hold(st->s, st->v, on != 0); return 0; }
    catch (const std::exception& e) { fail(err, e.what()); return -1; }
}
KR_API void kr_follow_free(void* f) { delete static_cast<std::shared_ptr<Standing>*>(f); }
KR_API long long kr_refused(void* h) { return (long long)static_cast<KR*>(h)->s.stats().posts_refused; }
