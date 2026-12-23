// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// ram_host.hpp -- the Ribbit RAM host as a base class.
//
// A RAM host is one vendor's shared memory on the network: the memory itself (cells addressed by service, variable
// and instance; row locks and no other lock; held reads), FNW1 (the semantic wire) to its participants, and the
// vendor's region -- the operations that run in the memory itself. The platform supplies everything but the region.
// A vendor derives from RamHost, says who it is, adds its operations, and its main() is one line:
//
//     class LisperRam : public ribbit::RamHost {
//         std::string vendor_id() const override      { return "lisper"; }
//         std::string vendor_version() const override { return LISPER_VERSION; }
//         bool handles(const std::string& op) const override { return op == "lisp"; }
//         ribbit::Reply operation(const std::string& op, const std::string& body) override { ... }
//     };
//     int main(int argc, char** argv) { return LisperRam().run(argc, argv); }
//
// The result is one executable -- lisper-ram -- with the vendor's API compiled in. Its user runs it, and names an
// address and port only if the default does not suit (--listen HOST:PORT). Nothing else is configured.
#pragma once
#include <functional>
#include <memory>
#include <cctype>
#include <cstdlib>
#include <string>
#include "frogram.hpp"

namespace ramm { class Memory; }
namespace ribbit {

struct Reply { int status; std::string body; };
// {"ok":false,"error":msg} with an HTTP status
Reply error_reply(int status, const std::string& msg);

// [SESSION_ORDER_V1] Work for the host's pool, in order: tasks run one at a time, in the order run() was called, on
// the pool's threads; different Ordered run in parallel. Lock-free (one list, one flag); run() never waits. A vendor
// keeps one per thing whose work must stay in order .
class Ordered {
public:
    Ordered(); ~Ordered();
    Ordered(const Ordered&) = delete; Ordered& operator=(const Ordered&) = delete;
    void run(std::function<void()> f);
private:
    struct Impl; Impl* d_;
};
// [ADAPTIVE_POOL_V1] a task for the process's one pool, in parallel with every other: a thread starts when a task has
// waited past the trigger and none is free, and retires after a minute idle. Never waits.
void pool_run(std::function<void()> f);
// [DEFERRED_ANSWER_V1] A region operation that cannot answer yet takes its request's continuation (non-null only on
// the thread running a request) and answers later, from any thread; the session's writer sends it.
void* defer_answer();
void answer_later(void* continuation, const std::string& body);
// [SESSION_OF_THE_CALL_V1] the session the request this thread is running arrived on (the id session_up named; 0 when
// this thread is running none): a region that keeps state for a session's life keys it by this.
uint64_t current_session();

class RamHost {
public:
    virtual ~RamHost() = default;

    // ---- only the vendor can say these --------------------------------------------------------------------------
    // Who this host belongs to: the vendor whose region it serves. It names the API (/<vendor_id>-api by default),
    // the executable's log lines and --version.
    virtual std::string vendor_id() const = 0;
    // The vendor's own version; --version prints it with the platform's.
    virtual std::string vendor_version() const = 0;

    // ---- defaults a vendor may override -------------------------------------------------------------------------
    // The endpoint this host answers. A request to any other path is refused.
    virtual std::string api_path() const { return "/" + vendor_id() + "-api"; }
    // Where the host listens when the user does not say: every address, on this port.
    virtual std::string default_listen() const { return "0.0.0.0:8800"; }
    // The region's own operations: a request with op=<name> that the memory does not answer itself. They run on the
    // request's own thread, in the memory itself (see resident_operation). A host without a region answers none.
    virtual bool handles(const std::string& op) const { (void)op; return false; }
    virtual Reply operation(const std::string& op, const std::string& body);
    // [INLINE_REGION_OP_V1] A region operation that never waits may run on the session's own thread, in wire order,
    // instead of on a request thread of its own: no thread is created per call. Default: none do.
    virtual bool inline_operation(const std::string& op) const { (void)op; return false; }
    // A service the network API never serves: the region's secrets. Default: a name beginning with '#'.
    virtual bool private_service(const std::string& service) const { return !service.empty() && service[0] == '#'; }
    // The service whose cells a region operation returns to its caller whole, so the caller holds its own writes at
    // once ([OWN_WRITES_HELD_V1]). Default: the vendor's id.
    virtual std::string region_service() const { return vendor_id(); }
    // [SESSION_IS_LIVENESS_V1] [SESSION_PEER_V1] A session is up (its id, unique for the life of the process, and the
    // address it arrived from) / has ended. Default: nothing to do.
    virtual void session_up(uint64_t id, const std::string& peer) { (void)id; (void)peer; }
    virtual void session_down(uint64_t id) { (void)id; }
    // [OWN_FLAG_DECIDES_V1] FD&F's write contract (fdf-ram's [OWNED_CELL_GOES_WITH_THE_SESSION_V1]): a write that says
    // "own":true goes with its session; any other write stays until it is written again or removed. Default (false):
    // the platform's [GONE_WITH_ITS_WRITER_V1], every write a session makes goes with it. A host that serves FD&F's
    // clients (the Team app's team RAM, openeoc-app/android/teamram) says true.
    virtual bool own_flag_decides() const { return false; }
    // [REGION_HOOKS_V1] (FD&F's RAM manager, fdf-ram, 2026-11-02: the hooks fdf-ram's server patches gave its region)
    // [REGION_COALESCE_PER_SESSION_V1] Whether two identical calls of this region operation from DIFFERENT sessions may be
    // answered by one execution. A region that keys state by the calling session (its liveness, its owned records) says
    // false for those operations: each session's call then runs as its own. Default: true.
    virtual bool coalesces(const std::string& op) const { (void)op; return true; }
    // [PERMANENT_CELL_V1] A host that keeps a file says true and files each "permanent":true write in permanent() --
    // durably, BEFORE the write is published -- and writes them back into the memory itself when it starts (listening).
    // A host that keeps none refuses "permanent":true. Default: none.
    virtual bool keeps_permanent() const { return false; }
    virtual void permanent(const std::string& s, const std::string& v, const std::string& i, const std::string& bag) { (void)s; (void)v; (void)i; (void)bag; }
    // [NET_CONFIG_IS_THE_RAM_MANAGERS_V1] A write the network may not make (a tuple only the host itself writes): why, or
    // "" to allow it. Asked of every write that arrives on the network API, in any form. Default: every write allowed.
    virtual std::string refuse_write(const std::string& s, const std::string& v, const std::string& i) const { (void)s; (void)v; (void)i; return ""; }
    // [THE_APPS_RAM_HOST_DECIDES_ITS_WRITES_V1] (John, 2026-11-25: who may write a cell "is an app problem and the ram host
    // for the app should enforce it"; "every ram server is derived from the system, but they are not bound by it".) A host
    // with rules about WHO writes a cell and WHAT it says answers true to rules_on_cells(); refuse_cell is then asked of
    // every write that arrives on the network API, in any form, once its coordinates and its bag are known: the session
    // it arrived on (0: a plain-HTTP write, which has none), its three coordinates and its bag as JSON text. Why it is
    // refused, or "" to take it. Default: no such rules, and nothing is asked (the bag's text is not made).
    virtual bool rules_on_cells() const { return false; }
    virtual std::string refuse_cell(uint64_t session, const std::string& s, const std::string& v, const std::string& i, const std::string& bag) const { (void)session; (void)s; (void)v; (void)i; (void)bag; return ""; }
    // [HOST_ANNOUNCES_ITSELF_V1] The host is listening at `bound` (HOST:PORT, the port the system gave when 0 was asked),
    // before the first session is served: a region restores what it keeps and publishes what it owns here. Default: nothing.
    virtual void listening(const std::string& bound) { (void)bound; }
    // [A_RAM_HOST_SAYS_HOW_IT_IS_DOING_V1] (John, 30 Nov 2026: a configuration and control app "that includes whatever
    // stats you got".) Every host keeps one cell in its own memory, (<region_service>, stats, <the address it listens
    // at>): its build and the platform's, when it started, its sessions now and ever, the operations and writes it has
    // taken and the writes it refused. It is the host's own truth at its own place: whoever shows it holds a read on
    // it, and nothing asks the host. It is written when a number in it changed, at most once a second.
    // A host adds its own numbers by overriding this: the members of a JSON object, with no braces
    // ("\"issued\":3,\"consumed\":2"), or nothing. Called on any thread.
    virtual std::string stats() const { return ""; }
    // [A_RAM_HOST_LEAVES_V1] (John Fawcett, 23 Dec 2026: the ticket manager's host asserts its unassigned tickets after a
    // split.) This host's machine serves the RAM no longer: SIGUSR1, from whoever started it. It listens no more, every
    // session has ended, and no request will run again. What this host itself owns, and nobody else has, it asserts here in the
    // RAM that is served now, and returns; the program then ends. `where`: a file with one line, HOST:PORT of the RAM
    // that is served now, or nothing while none is; its writer keeps it right. Default: it owns nothing.
    virtual void leaves(const std::string& where) { (void)where; }
    // [A_PROCESS_NAMES_THE_ROLE_OF_ITS_RAM_CONNECTIONS_V1] The Role this host's connections are under ("": none, and
    // they are read and written as they are). A host that names one takes no connection that is not under the frame
    // and does not answer plain HTTP. Its program links the sealed stream and says where the secrets are
    // (sealed_stream::host).
    // [EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] (4 Dec 2026) every RAM host: the Role named in RIBBIT_CHANNEL_ROLE by
    // whoever started it (fdf-app names the Role it serves). A program that links role_channel.cpp is then under it.
    virtual std::string channel_role() const { const char* e = std::getenv("RIBBIT_CHANNEL_ROLE"); std::string r = e ? e : ""; for (auto& ch : r) ch = char(std::tolower(static_cast<unsigned char>(ch))); return r; }

    // ---- the platform -------------------------------------------------------------------------------------------
    // Parses --listen HOST:PORT, --version and --help; serves until SIGTERM or SIGINT. A vendor's main() calls this.
    int run(int argc, char** argv);
    // Starts serving on listen_on and returns (0, or an errno): for tests that embed a host in their own process.
    int start(const std::string& listen_on, bool quiet);
    // [NODE_IS_ITS_OWN_RAM_V1] The memory this process holds (ram_memory.hpp): a process that hosts it reads and
    // writes it directly -- no session, no frame -- while other nodes reach it at the address start() listens on.
    static ramm::Memory& memory();

protected:
    // Runs one region operation with the memory itself as its memory. `f` receives a MemoryApi whose reads are of the
    // rows they name (each under its row's shared lock) and whose writes are of the operation's own rows (each under
    // its exclusive lock) -- no session, no view, no copy -- and returns the operation's result as JSON text. The reply
    // carries that result, the id of every cell the operation wrote, and the region service's cells whole.
    Reply resident_operation(const std::string& what,
                             const std::function<std::string(std::unique_ptr<frogram::MemoryApi>)>& f);
};

// The platform's version: the memory, the wire and this host.
const char* platform_version();

}  // namespace ribbit
