// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// worldshepherd_ram.cpp -- worldshepherd-ram: the RAM host of the app worldshepherd. [THE_APPS_RAM_HOST_DECIDES_ITS_WRITES_V1]
//
// John, 2026-11-25, on who may write a cell: "That is an app problem and the ram host for the app should enforce it.
// Remember that every ram server is derived from the system, but they are not bound by it. This is all by design."
// Found by Brandon Davis reading ribbit_claim_store.py (2026-11-25): on the platform's general RAM host any session
// in WorldShepherd's memory could write claim.<anyone>.<n> saying "won": 1, with any digest and any time, and every
// SARA took it as the claim that consumed the ticket.
//
// This is the platform's RAM host (ribbit::RamHost) with WorldShepherd's tickets in it, written the way a lockless
// multithreaded program on one machine keeps a table of tickets. [A_TICKET_IS_ONE_RECORD_V1]
//
// (John, 2026-11-25. On 0.9, where every claimant wrote its claim into the ticket's family: "That's not froggish. One
// thread is writing into the process space of another thread." "The ticket should be writing into its own space,
// after it does what it needs to do. If you're going to go OO, go fully OO." On the first rebuild, which walked the
// service's log and took four calls a claim: "You do not have to use what is in ram_memory.hpp. You can derive or
// just write your own thing. You can combine things so there's only one call to the server." On 0.10, which kept the
// ticket as bookkeeping cells and read its state back as text on every call: "There should be no walks. No acks, no
// copying things around." "Stop now and restart. You have learned what you need to know about how the algorithms
// work. You have the contract and the validation. The rest is now greenfield. Write it like a single machine
// multithreaded lockless system.")
//
// A ticket is one record in this process, found by its id in a table that is only ever added to:
//     its issue    one word. Set once, by one compare-and-swap, from nothing to the issue (digest, expiry, issuer).
//     its winner   one word. Set once, by one compare-and-swap, from nothing to the claim that won.
//     its held     claims that say "held", made before its issue was (below).
// Nothing is locked, nothing is searched for but the ticket by its id, nothing is moved, and nothing is freed while
// the memory lives -- so there is nothing to reclaim and nobody to ask whether it is safe to.
//
// The ticket's two methods are this host's region operations. Each is one call on the caller's own session:
//     op=issue {"who","ticket","sha","exp","n"}            -> {"state": the ticket's state, or null}
//     op=claim {"who","ticket","sha","at","n"[,"held":1]}  -> {"outcome": claimed|consumed|digest|expired|absent|unknown, "state"}
//     op=again (a line {"who"}, then a line an issue or claim) -> every issue and every won claim of one SARA, in one call
// A claim is refused, in this order: no such ticket (absent); another digest; "at" past its expiry; a winner already
// (consumed); its outcome unknown (below).
// A call made again (its session ended under it) carries the same "n" and is answered as it was before.
//
// The ticket writes in its own space, two cells, each once ([EACH_FACT_ITS_OWN_CELL_V1]; John 2026-11-26: "You are not
// locked into any specific tuple indices. If the ones you have aren't working, use others."):
//     (worldshepherd, ticket, <ticket>)        {"sha","exp","by","bn"}   when it is issued
//     (worldshepherd, won.<issuer>, <ticket>)  {"won","wn","at"}         when it is won
// The model (John Fawcett, 12 Dec 2026): "The creator creates them. The ticket manager hands them out. The claimants
// claim and assert them. The claimants delete them when they are done." This program is the ticket manager: a
// factory. It creates a ticket (op=issue), says it has some in one tuple, (worldshepherd, available, tickets), hands
// the next one to whoever asks (op=next), and writes the assigned ticket into its owner's family,
// (ticketmanager, <owner>, <ticket>). Its owner deletes that tuple when it is done (op=done).
//
// After the memory is replaced each claimant asserts what it owns in one call (op=again), and the ticket is made here
// as it was: created by its creator, owned by that claimant. The first to assert a ticket owns it. A creator says
// nothing. A ticket nobody owned is not in the new memory.
//
// [A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1] A ticket brought into this memory from an earlier one -- asserted by its
// owner, or registered again by its creator ("again") -- may have been won where this memory cannot see. In this
// memory it is never granted to a new claim: a claim on it is answered "unknown" while it is in its life and
// "expired" after.
//
//   [A_SARA_WRITES_ONLY_ITS_OWN_SPACE_V1]  <who> belongs to the machine whose session first named it, for the life of
//       this memory, and while that session is up to that session alone. A call or a presence cell naming <who> from
//       another machine, or from another session while the first is up, is refused. The machine is the address the
//       session arrives from: on a FrogNet network that is the node's own address, which the network admitted by key.
//       The only cell a SARA writes itself is (worldshepherd, sara, <who>): it is here; it goes with its session.
//
// [A_JOB_IS_ITS_VALUE_V1] (11 Dec 2026; the rule is ARCHITECTURAL-HISTORY.md entry 33.) The second object of this Role: a
// job whose value is produced outside the memory, at a provider (Brandon Davis's hybrid quantum jobs). It is below,
// after the ticket: its identity, its id and its tag, its three tuples and its one operation, op=job.
//
// [THE_TICKET_MANAGER_ASSERTS_ITS_UNASSIGNED_TICKETS_V1] (23 Dec 2026) A ticket nobody was assigned is the ticket manager's.
// When its machine serves the RAM no longer it says those tickets in the RAM that is served then (leaves(), op=unassigned).
//
//     worldshepherd-ram [--listen HOST:PORT] [--api PATH]      PATH: the endpoint fdf-app's clients use (fdfram.API)
#include "ram_host.hpp"
#include "ram_memory.hpp"
#include "frogram.hpp"
#include "ram_client.hpp"
#include <openssl/sha.h>
#include <sys/resource.h>
#include <unistd.h>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <deque>
#include <fstream>
#include <functional>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#define WORLDSHEPHERD_RAM_BUILD "worldshepherd-ram 0.46 2026-12-26a [A_JOB_HAS_AN_OWNER_V1] [A_QCRYPTO_DECISION_FOLLOWS_ITS_TEMPLATE_V1] [THE_TICKET_MANAGER_ASSERTS_ITS_UNASSIGNED_TICKETS_V1] [THE_CREATOR_DOES_NOTHING_ON_FAILOVER_V1] [A_CLAIMANT_DELETES_ITS_TICKET_WHEN_IT_IS_DONE_V1] [THE_VERDICT_IS_WHAT_THE_CLAIMANTS_OWN_V1] [TICKETS_AVAILABLE_IS_ONE_TUPLE_V1] [A_TICKET_IT_CREATES_IS_ITS_OWN_FROM_THE_FIRST_V1] [THE_JOBS_HOLD_ONE_READ_V1] [A_HELD_READ_IS_AN_OBJECT_V1] [A_JOBS_IDENTITY_IS_ITS_TUPLES_JSON_V1] [A_JOB_IS_ITS_VALUE_V1] [A_ROLES_PORT_RIDES_THE_WIRE_V1] [SLOW_IS_NOT_GONE_V1] [A_TICKET_IS_UNASSIGNED_UNTIL_IT_IS_ASSIGNED_V1] [A_REGISTRATION_MADE_AGAIN_IN_ANOTHER_MEMORY_IS_NOT_A_NEW_TICKET_V1] [THE_CREATOR_SAYS_WHO_IT_SAW_GRANTED_V1] [THE_WINNER_IS_GRANTED_ITS_TICKET_V1] [ONLY_A_TICKET_SOMEBODY_HOLDS_IS_BROUGHT_FORWARD_V1] [A_RAM_HOST_SAYS_HOW_IT_IS_DOING_V1] [A_TICKET_IS_AN_OBJECT_V1] [A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1] [THE_APPS_RAM_HOST_DECIDES_ITS_WRITES_V1] [A_TICKET_IS_ONE_RECORD_V1] [A_SARA_BRINGS_ITS_OWN_BACK_IN_ONE_CALL_V1] [THE_ISSUER_SAYS_WHO_WON_V1] [A_SARA_WRITES_ONLY_ITS_OWN_SPACE_V1]"

using frogram::Json;
static const std::string SVC = "worldshepherd";
static const std::string GRANTED = "ticketmanager";      // (ticketmanager, <winner>, <ticket>): written by the ticket, read by its winner and its creator
static std::string API = "/worldshepherd-api";
static double now_s() { return std::chrono::duration<double>(std::chrono::system_clock::now().time_since_epoch()).count(); }
static ramm::Memory& MEM() { return ribbit::RamHost::memory(); }
// every line says when (John's nodes, 2026-11-30: registering 400,000 tickets stopped twice for 19 and 27 s, and the
// count lines, one a second, could not say whether this host had stopped: they carried no time)
static void said(const std::string& line) {
    const time_t t = time(nullptr); struct tm tmv; localtime_r(&t, &tmv); char when[32]; strftime(when, sizeof when, "%Y-%m-%d %H:%M:%S", &tmv);
    fprintf(stderr, "[WS-RAM] %s %s\n", when, line.c_str()); fflush(stderr);
}
static const std::string MEMORY = std::to_string(uint64_t(now_s() * 1e6)) + "." + std::to_string(long(getpid()));   // this memory, and no other
static bool is_number(const Json& j) { return j.type == Json::Num; }
static bool is_true(const Json& j) { return (j.type == Json::Bool && j.b) || (j.type == Json::Num && j.n != 0); }
static std::string num(double x) { char b[40]; snprintf(b, sizeof b, "%.17g", x); return b; }

// A table that is only ever added to. A record is found by its id, is added once, and is never moved or freed, so a
// reader needs no protection and a writer needs one compare-and-swap. R has `id` and `next`.
template <class K, class R> struct Table {
    static const size_t N = size_t(1) << 18;
    std::atomic<R*> first[N];
    std::atomic<R*>& home(const K& id) { return first[std::hash<K>()(id) & (N - 1)]; }
    R* find(const K& id) { for (R* r = home(id).load(std::memory_order_acquire); r; r = r->next) if (r->id == id) return r; return nullptr; }
    template <class Make> R* find_or_add(const K& id, Make make) {
        std::atomic<R*>& b = home(id); R* mine = nullptr; R* seen = nullptr;
        for (;;) {
            R* head = b.load(std::memory_order_acquire);
            for (R* r = head; r != seen; r = r->next) if (r->id == id) { delete mine; return r; }
            if (!mine) mine = make();
            mine->next = seen = head;
            if (b.compare_exchange_strong(head, mine, std::memory_order_acq_rel)) return mine;
        }
    }
};

// ---- who may call: [A_SARA_WRITES_ONLY_ITS_OWN_SPACE_V1] ----------------------------------------------------------
struct Session { const uint64_t id; const std::string peer; Session* next = nullptr; std::atomic<bool> up{true};
                 Session(uint64_t i, const std::string& p) : id(i), peer(p) {} };
// [SLOW_IS_NOT_GONE_V1] the tickets op=next gave a SARA, in the order it was given them: so that a call for the next ticket
// made again (its caller was not answered in time, or its session ended) is given the ticket it was given the first
// time. Appended once each; looked through from the newest back, only for a call that says it is made again.
class Ticket;
struct Given {
    static constexpr uint64_t CH = 4096, DIR = 4096;
    std::atomic<std::atomic<Ticket*>*> dir[DIR] = {};
    std::atomic<uint64_t> n{0};
    std::atomic<Ticket*>* slot(uint64_t i, bool make) {
        if (i / CH >= DIR) return nullptr;
        std::atomic<std::atomic<Ticket*>*>& d = dir[i / CH]; std::atomic<Ticket*>* c = d.load(std::memory_order_acquire);
        if (!c && make) { auto* m = new std::atomic<Ticket*>[CH](); if (d.compare_exchange_strong(c, m, std::memory_order_acq_rel)) c = m; else delete[] m; }
        return c ? &c[i % CH] : nullptr;
    }
    void put(Ticket* t) { if (auto* s = slot(n.fetch_add(1, std::memory_order_acq_rel), true)) s->store(t, std::memory_order_release); }
    Ticket* by_claim(const std::string& who, uint64_t claim);    // below, where a ticket's winner can be read
};
struct Name    { const std::string id; const std::string peer; Name* next = nullptr; std::atomic<uint64_t> session; Given given;
                 Name(const std::string& w, const std::string& p, uint64_t s) : id(w), peer(p), session(s) {} };
static Table<uint64_t, Session> g_sessions;
static Table<std::string, Name> g_names;
static std::string peer_of(uint64_t session) { Session* s = session ? g_sessions.find(session) : nullptr; return s ? s->peer : ""; }
// "" when <who> is this session's
static std::string owns(uint64_t session, const std::string& who) {
    if (!session) return "a WorldShepherd call is made on a session; this one has none";
    Name* n = g_names.find(who);
    if (n && n->session.load(std::memory_order_acquire) == session) return "";      // the usual case: one read
    Session* me = g_sessions.find(session);
    if (!me) return "the session's address is not known to this host";
    if (!n) n = g_names.find_or_add(who, [&] { return new Name(who, me->peer, session); });
    if (n->peer != me->peer) return who + " is the SARA at " + n->peer + "; this is from " + me->peer;
    for (;;) {
        uint64_t theirs = n->session.load(std::memory_order_acquire);
        if (theirs == session) return "";
        Session* t = g_sessions.find(theirs);
        if (t && t->up.load(std::memory_order_acquire)) return who + " is session " + std::to_string(theirs) + "'s, which is up; this is on session " + std::to_string(session);
        if (n->session.compare_exchange_strong(theirs, session, std::memory_order_acq_rel)) return "";   // its session ended: the name is this one's
    }
}

// ---- the ticket: [A_TICKET_IS_ONE_RECORD_V1] [A_TICKET_IS_AN_OBJECT_V1] ---------------------------------------------
// John, 2026-11-25: "If you're going to go OO, go fully OO and take advantage of all of it." 2026-11-30, of the rule for
// a ticket brought from an earlier memory: "There shouldn't be any guards."
// A ticket is an object, and what it does with a claim is what kind of ticket it is. Its kind is its issue, made once:
//   IssuedHere                   issued in this memory. It takes the first valid claim.
//   BroughtFromAnEarlierMemory   made again here by its issuer ([A_TICKET_BROUGHT_BACK_IS_NOT_GRANTED_AGAIN_V1]). It has
//                                no way to take a new claim: nobody here can know whether it was won before. It
//                                answers "unknown".
// Either kind keeps the claim its winner brings back (held_before). Nothing tests a flag to decide: the operation that
// makes the issue makes it of its kind (op=issue, op=again), and the ticket asks its issue.
// [WHAT_BRANDON_ASKED_TO_SEE_V1] (Brandon Davis, 1 Dec 2026: "distinguish attempted registrations, successful unique registrations,
// completed authorizations, refusals and unresolved outcomes"; "distinguish execution authorization from restoration of
// consumption".) Counted where each is decided; said in the stats cell.
static std::atomic<uint64_t> g_issue_calls{0}, g_claim_calls{0}, g_authorized{0}, g_said_consumed{0}, g_said_digest{0}, g_said_expired{0}, g_said_absent{0};
static std::atomic<uint64_t> g_next_calls{0}, g_next_none{0}, g_next_again{0}, g_done{0};   // op=next: calls, and those answered that there is none
static std::atomic<uint64_t> g_dropped{0};            // tickets not created: no claimant held a read on the tickets, and their policy is drop
static std::atomic<uint64_t> g_issued{0}, g_again{0}, g_consumed{0}, g_unknown{0}, g_calls{0}; static std::atomic<int64_t> g_told{0};
static std::atomic<uint64_t> g_asserted_unassigned{0};   // [THE_TICKET_MANAGER_ASSERTS_ITS_UNASSIGNED_TICKETS_V1] tickets an earlier memory's manager said again here
static std::atomic<bool> g_left{false}; static std::atomic<int64_t> g_in{0};   // this manager has left; the ticket operations running now
static std::atomic<uint64_t> g_job_calls{0}, g_jobs{0}, g_job_values{0}, g_jobs_dropped{0};
static void count() {                                             // at most once a second, by whichever call notices
    g_calls.fetch_add(1, std::memory_order_relaxed);
    const int64_t now = int64_t(now_s()); int64_t was = g_told.load(std::memory_order_relaxed);
    if (now > was && g_told.compare_exchange_strong(was, now))
        said("tickets: issued " + std::to_string(g_issued.load()) + " (" + std::to_string(g_again.load()) + " brought from an earlier memory), consumed " + std::to_string(g_consumed.load())
             + "; claims not granted because the outcome is unknown: " + std::to_string(g_unknown.load()) + "; jobs asked " + std::to_string(g_jobs.load())
             + ", with their value " + std::to_string(g_job_values.load()) + "; calls " + std::to_string(g_calls.load()));
}

struct Claim { const std::string who, sha; const double at; const uint64_t n; Claim* next = nullptr; };
class Ticket;
class Issue {
public:
    const std::string sha, who; const double exp; const uint64_t n;
    Issue(const std::string& sha_, const std::string& who_, double exp_, uint64_t n_) : sha(sha_), who(who_), exp(exp_), n(n_) {}
    virtual ~Issue() = default;
    // A claim nobody made before, on a ticket nobody has won in this memory. The answer, and `winner` as it then stands.
    virtual const char* a_new_claim(Ticket& t, const Claim* mine, const Claim*& winner) const = 0;
    virtual const char* in_its_cell() const { return ""; }        // what its cell and its state say of its kind
    virtual bool offered() const { return false; }                // is it there for whoever asks for the next ticket
    virtual void made() const { g_issued.fetch_add(1, std::memory_order_relaxed); }
};

// [A_TICKET_IS_UNASSIGNED_UNTIL_IT_IS_ASSIGNED_V1] (John, 2 Dec 2026: "When you create the tickets, you add them to a family
// tickets.unassigned.ticketnumber. Then when you assign it, you remove it from tickets.unassigned.ticketnumber and put it
// where it belongs. To find out if there are any tickets, you query ticket.unassigned.*" "Every claimant gets a held
// read that says there is a new ticket. Not the other way around. The ticket exists, therefore the claimant can see
// it." "Have an API that gives you the next available ticket, or NULL.")
//     (worldshepherd, unassigned, <ticket>)   {"sha","exp","by","bn"}   there from its creation until it is assigned
//     (ticketmanager, <winner>, <ticket>)                                 where it belongs after
// The tickets created here, in the order they were made, for op=next: appended once each, taken once each. Lock-free:
// a slot is filled after its place is reserved, and a taker that meets a place not yet filled is told there is none
// (the ticket's tuple, written after, is the trigger that brings it back).
class Ticket;
struct Unassigned {
    static constexpr uint64_t CH = 4096, DIR = 1 << 16;
    std::atomic<std::atomic<Ticket*>*> dir[DIR] = {};
    std::atomic<uint64_t> tail{0}, head{0};
    std::atomic<Ticket*>* chunk(uint64_t i, bool make) {
        if (i / CH >= DIR) return nullptr;
        std::atomic<std::atomic<Ticket*>*>& d = dir[i / CH]; std::atomic<Ticket*>* c = d.load(std::memory_order_acquire);
        if (!c && make) { auto* n = new std::atomic<Ticket*>[CH](); if (d.compare_exchange_strong(c, n, std::memory_order_acq_rel)) c = n; else delete[] n; }
        return c;
    }
    // [TICKETS_AVAILABLE_IS_ONE_TUPLE_V1] (John Fawcett, 12 Dec 2026, of his 1,000,000-ticket run in which every claimant was
    // sent every ticket's row, about 10 MiB/s at the RAM host: "The claimants should not be SENT anything. They should
    // REQUEST the next ticket." "All the claimants need to know is that there are tickets available. That is a held
    // read.") The factory says that it has tickets in one tuple of its own, (worldshepherd, available, tickets),
    // written when a ticket is put and the factory has not said so since somebody last found it empty. A claimant
    // told there is none holds its read on that tuple and on nothing else: it is sent that one small tuple, never a
    // ticket. `said`: the factory has said so and nobody has found it empty since.
    //   put:   the ticket is put, then, if it had not said so, it says so.
    //   take:  finding it empty, it marks that it must say so again, and looks once more: a ticket put before the mark
    //          is found by that look, and one put after it is said.
    std::atomic<bool> said{false};
    std::atomic<uint64_t> times{0};
    void say();
    void put(Ticket* t) {
        const uint64_t i = tail.fetch_add(1, std::memory_order_acq_rel); if (auto* c = chunk(i, true)) c[i % CH].store(t, std::memory_order_release);
        if (!said.exchange(true, std::memory_order_acq_rel)) say();
    }
    Ticket* take() {
        for (bool looked_again = false;;) {
            uint64_t h = head.load(std::memory_order_acquire);
            std::atomic<Ticket*>* c = chunk(h, false);
            Ticket* t = c ? c[h % CH].load(std::memory_order_acquire) : nullptr;
            if (!t) {
                if (looked_again) return nullptr;
                said.store(false, std::memory_order_release); looked_again = true; continue;
            }
            if (head.compare_exchange_weak(h, h + 1, std::memory_order_acq_rel)) return t;
        }
    }
};
static Unassigned g_unassigned;

class Ticket {
public:
    const std::string id; Ticket* next = nullptr;
    explicit Ticket(const std::string& t) : id(t) {}
    static Ticket& named(const std::string& id);                  // the ticket of that name, made if it was not there
    static Ticket* find(const std::string& id);

    const Issue* issue() const { return issue_.load(std::memory_order_acquire); }
    const Claim* winner() const { return won_.load(std::memory_order_acquire); }
    std::string state(const Issue& is) const {
        const Claim* w = won_.load(std::memory_order_acquire);
        return "{\"sha\":" + Json::quote(is.sha) + ",\"exp\":" + num(is.exp) + ",\"by\":" + Json::quote(is.who) + ",\"bn\":" + std::to_string(is.n) + is.in_its_cell()
             + ",\"won\":" + Json::quote(w ? w->who : "") + ",\"wn\":" + std::to_string(w ? w->n : 0) + ",\"at\":" + num(w ? w->at : 0) + "}";
    }

    // Its issue: `mine`, made by this call, or the one there already (this call made again, or a duplicate: its caller
    // reads which). [THE_ISSUER_SAYS_WHO_WON_V1] `seen`: the winner its issuer saw before.
    const Issue* issued_as(const Issue* mine, const Claim* seen = nullptr) {
        const Issue* was = nullptr;
        if (!issue_.compare_exchange_strong(was, mine, std::memory_order_acq_rel)) { delete mine; delete seen; return was; }
        mine->made();
        const Claim* first = seen;                                // what its issuer saw; else, of those that say they held it: the first made (the last on the list)
        if (!first) for (const Claim* h = held_.load(std::memory_order_acquire); h; h = h->next) if (h->sha == mine->sha && h->at <= mine->exp) first = h;
        tell_issued(*mine);
        const Claim* winner = nullptr;
        if (!first || !won_by(*mine, first, winner)) delete seen; // a claim made here already won it: what was seen is not kept
        return mine;
    }

    // [THE_TICKET_MANAGER_ASSERTS_ITS_UNASSIGNED_TICKETS_V1] The manager of an earlier memory says this ticket was never
    // assigned there. True: it is to be had here because of this call. A ticket that is here already keeps what it is,
    // with one exception: its creator's registration, made again here, says its outcome is unknown, and the manager's
    // word is that outcome. It is then offered, unless somebody has said they hold it.
    bool offered_again(const Issue* mine) {
        const Issue* was = nullptr;
        if (!issue_.compare_exchange_strong(was, mine, std::memory_order_acq_rel)) {
            if (was->offered() || was->sha != mine->sha || won_.load(std::memory_order_acquire)
                || !issue_.compare_exchange_strong(was, mine, std::memory_order_acq_rel)) { delete mine; return false; }
            g_again.fetch_sub(1, std::memory_order_relaxed);      // it was counted as brought back with its outcome unknown
            g_issued.fetch_sub(1, std::memory_order_relaxed);
        }                                                         // (what was there is never freed: a reader may hold it)
        mine->made();
        for (const Claim* h = held_.load(std::memory_order_acquire); h; h = h->next) if (h->sha == mine->sha && h->at <= mine->exp) {
            const Claim* w = nullptr; won_by(*mine, h, w); return false; }   // somebody said they hold it before it was made here
        tell_issued(*mine);
        return true;
    }
    // Taken from the queue by a manager that is leaving: still to be had, so its new home is wherever the manager says it.
    const Issue* leaving() const {
        const Issue* is = issue_.load(std::memory_order_acquire);
        return is && is->offered() && !won_.load(std::memory_order_acquire) && now_s() <= is->exp ? is : nullptr;
    }

    // A claim made now: claimed | consumed | digest | expired | absent | unknown. `is`: its issue as the claim found it.
    const char* claimed_anew(const std::string& who, const std::string& sha, double at, uint64_t n, const Issue*& is) {
        is = issue_.load(std::memory_order_acquire);
        if (const char* no = refuses(is, sha, at)) { if (is && now_s() > is->exp) not_unassigned(); return no; }   // past its expiry by this host's own clock (not the caller's word): not listed
        const Claim* w = won_.load(std::memory_order_acquire);
        if (!w) {
            const Claim* mine = new Claim{who, sha, at, n};
            const char* answer = is->a_new_claim(*this, mine, w); // its kind decides
            if (w == mine) return answer;                         // it won
            delete mine;                                          // never seen by anyone else
            if (!w) return answer;                                // its kind takes no new claim, and nobody has won it here
        }
        return w->who == who && w->n == n ? "claimed" : "consumed";   // claimed: this call, made again
    }

    // The claim its winner brings back from an earlier memory. It stands whichever of it and the issue arrives first.
    const char* held_before(const std::string& who, const std::string& sha, double at, uint64_t n, const Issue*& is) {
        is = issue_.load(std::memory_order_acquire);
        Claim* kept = nullptr;                                    // on the ticket's held list, the ticket's from then on
        if (!is) {                                                // its issuer has not made it in this memory yet
            kept = new Claim{who, sha, at, n};
            Claim* head = held_.load(std::memory_order_acquire);
            do { kept->next = head; } while (!held_.compare_exchange_weak(head, kept, std::memory_order_acq_rel));
            is = issue_.load(std::memory_order_acquire);          // made since: that issue may not have seen this claim
        }
        if (const char* no = refuses(is, sha, at)) return no;
        const Claim* w = won_.load(std::memory_order_acquire);
        if (!w) {
            const Claim* mine = kept ? kept : new Claim{who, sha, at, n};
            if (won_by(*is, mine, w)) return "claimed";
            if (!kept) delete mine;
        }
        return w->who == who && w->n == n ? "claimed" : "consumed";
    }



    // The ticket is won by this claim if nobody won it first. `winner` is who has it after.
    bool won_by(const Issue& is, const Claim* c, const Claim*& winner) {
        winner = nullptr;
        if (!won_.compare_exchange_strong(winner, c, std::memory_order_acq_rel)) return false;
        winner = c; g_consumed.fetch_add(1, std::memory_order_relaxed); tell_won(is, *c);
        return true;
    }

private:
    std::atomic<const Issue*> issue_{nullptr};
    std::atomic<const Claim*> won_{nullptr};
    std::atomic<Claim*> held_{nullptr};
    // The contract's refusals, in its order: no such ticket; another digest; past its expiry.
    static const char* refuses(const Issue* is, const std::string& sha, double at) {
        if (!is) return "absent";
        if (is->sha != sha) return "digest";
        if (at > is->exp) return "expired";
        return nullptr;
    }
    // [EACH_FACT_ITS_OWN_CELL_V1] In its own space, two cells, each written once by the call that made the fact:
    //   (worldshepherd, ticket, <ticket>)        {"sha","exp","by","bn"[,"again":1]}   that it was issued: read by its name alone
    //   (ticketmanager, <winner>, <ticket>)      {"ticket","sha","exp","by","bn","claim","at"}   "ticket granted": the winner's family
    void tell_issued(const Issue& is) {
        if (!is.offered()) return;                                // brought from an earlier memory: nobody new is given it, so it is not listed
        // [THE_TUPLE_THAT_SAYS_IT_IS_THERE_IS_WRITTEN_LAST_V1] (the audit of 11 Dec 2026, W4.) The ticket is put where op=next
        // takes it, and then its tuple is written: the tuple is what claimants hold a read on, so it is the last
        // write. Until 0.37 the tuple was written first, and a claimant woken by it that asked before the ticket was
        // in place was told there was none, with nothing written after for that ticket.
        g_unassigned.put(this);
        {   ramm::WritingFor mine(0, ramm::LINGER_STAYS);
            cell_.store(MEM().write(SVC, "unassigned", id, "{\"sha\":" + Json::quote(is.sha) + ",\"exp\":" + num(is.exp) + ",\"by\":" + Json::quote(is.who) + ",\"bn\":" + std::to_string(is.n) + "}", now_s()),
                        std::memory_order_release); }
        if (won_.load(std::memory_order_acquire)) not_unassigned();   // claimed by its name while its tuple was being written
    }
public:
    // it is assigned (or can no longer be): its tuple leaves the unassigned family. Whoever gets there first removes it.
    void not_unassigned() {
        const uint64_t was = cell_.exchange(0, std::memory_order_acq_rel);
        if (was) MEM().remove(SVC, "unassigned", was, true);
    }
    // op=next: this ticket to `who`, if it is still to be had. nullptr: it was assigned already, or its time is past.
    const Claim* assigned_to(const std::string& who, uint64_t n, double at, const Issue*& is) {
        is = issue_.load(std::memory_order_acquire);
        if (!is || !is->offered()) return nullptr;
        if (at > is->exp) { not_unassigned(); return nullptr; }   // past its expiry: nobody is given it, and it is not listed
        const Claim* mine = new Claim{who, is->sha, at, n}; const Claim* w = nullptr;
        if (won_by(*is, mine, w)) { count_authorized(); return mine; }
        delete mine; return nullptr;
    }
    static void count_authorized();
private:
    std::atomic<uint64_t> cell_{0};                               // its tuple in (worldshepherd, unassigned), while it is there
    void tell_won(const Issue& is, const Claim& w) {
        not_unassigned();                                         // removed from where it was, then put where it belongs
        ramm::WritingFor mine(0, ramm::LINGER_STAYS);
        // [THE_WINNER_IS_GRANTED_ITS_TICKET_V1] (John, 2 Dec 2026: "The first one to claim the ticket, done through another
        // call to the API on the RAM manager, wins and gets the held read on his 'Ticket granted' tuple set." "...with a
        // creator held read on the ticketmanager.<claimantID>.<ticketID> as the tuple".) The ticket writes into itself
        // (John, 12 Dec 2026: "The manager does not write into the ticket memory. The ticket writes into itself. The
        // manager simply removes the announcement."): this is the ticket's own tuple, in its owner's family, carrying
        // enough to construct the ticket. Its owner holds a read on (ticketmanager, <itself>). The creator holds no
        // read on it ([THE_CREATOR_DOES_NOTHING_ON_FAILOVER_V1]), and nobody is sent it.
        granted_.store(MEM().write(GRANTED, w.who, id, "{\"ticket\":" + Json::quote(id) + ",\"sha\":" + Json::quote(is.sha) + ",\"exp\":" + num(is.exp) + ",\"by\":" + Json::quote(is.who)
                    + ",\"bn\":" + std::to_string(is.n) + ",\"claim\":" + std::to_string(w.n) + ",\"at\":" + num(w.at) + "}", now_s()), std::memory_order_release);
    }
    std::atomic<uint64_t> granted_{0};                            // its tuple in its owner's family, while its owner has it
public:
    // [A_CLAIMANT_DELETES_ITS_TICKET_WHEN_IT_IS_DONE_V1] (John Fawcett, 12 Dec 2026: "The creator creates them. The ticket manager
    // hands them out. The claimants claim and assert them. The claimants delete them when they are done.") Its owner
    // is done with it: its tuple leaves its owner's family. The ticket stays consumed here: asked for again in this
    // memory it is refused, and it is in no memory after this one, because nobody owns it to assert it.
    bool done_by(const std::string& who) {
        const Claim* w = won_.load(std::memory_order_acquire);
        if (!w || w->who != who) return false;
        const uint64_t was = granted_.exchange(0, std::memory_order_acq_rel);
        if (was) MEM().remove(GRANTED, who, was, true);
        return was != 0;
    }
};
static Table<std::string, Ticket> g_tickets;
void Unassigned::say() {
    ramm::WritingFor mine(0, ramm::LINGER_STAYS);
    ramm::WrittenAsItWas whoever_reads;                       // the factory's own word: written whether or not a claimant is waiting now
    MEM().write(SVC, "available", "tickets", "{\"times\":" + std::to_string(times.fetch_add(1, std::memory_order_relaxed) + 1) + "}", now_s());
}
Ticket& Ticket::named(const std::string& id) { return *g_tickets.find_or_add(id, [&] { return new Ticket(id); }); }
Ticket* Ticket::find(const std::string& id) { return g_tickets.find(id); }

class IssuedHere : public Issue {
public:
    using Issue::Issue;
    bool offered() const override { return true; }
    const char* a_new_claim(Ticket& t, const Claim* mine, const Claim*& winner) const override {
        if (!t.won_by(*this, mine, winner)) return "consumed";
        g_authorized.fetch_add(1, std::memory_order_relaxed); return "claimed"; }   // an execution authorized: only here, once a ticket
};
class BroughtFromAnEarlierMemory : public Issue {
public:
    using Issue::Issue;
    const char* a_new_claim(Ticket&, const Claim*, const Claim*& winner) const override { winner = nullptr; g_unknown.fetch_add(1, std::memory_order_relaxed); return "unknown"; }
    const char* in_its_cell() const override { return ",\"again\":1"; }
    void made() const override { Issue::made(); g_again.fetch_add(1, std::memory_order_relaxed); }
};

// [THE_TICKET_MANAGER_ASSERTS_ITS_UNASSIGNED_TICKETS_V1] said again here by the manager of the memory it was in: nobody was
// ever assigned it, so it is to be had like one issued here
class StillUnassigned : public IssuedHere {
public:
    using IssuedHere::IssuedHere;
    void made() const override { Issue::made(); g_asserted_unassigned.fetch_add(1, std::memory_order_relaxed); }
};

// [A_JOB_HAS_AN_OWNER_V1] A job's ticket. The job makes it, named by its tag. It takes the first claim made by its name, as any
// ticket does, and it is not in the queue of tickets op=next hands out: an adapter finds the job, not the ticket.
class ForItsJob : public IssuedHere {
public:
    explicit ForItsJob(const std::string& tag) : IssuedHere(tag, "job", NO_END, 1) {}
    bool offered() const override { return false; }
    static constexpr double NO_END = 1e15;                        // a job has no expiry
};

Ticket* Given::by_claim(const std::string& who, uint64_t claim) {
    const uint64_t top = n.load(std::memory_order_acquire);
    for (uint64_t k = top; k > 0 && top - k < 16384; --k) {
        std::atomic<Ticket*>* s = slot(k - 1, false); Ticket* t = s ? s->load(std::memory_order_acquire) : nullptr;
        const Claim* w = t ? t->winner() : nullptr;
        if (w && w->n == claim && w->who == who) return t;
    }
    return nullptr;
}
void Ticket::count_authorized() { g_authorized.fetch_add(1, std::memory_order_relaxed); }
static long rss_mb() { long pages = 0, res = 0; if (FILE* f = fopen("/proc/self/statm", "r")) { if (fscanf(f, "%ld %ld", &pages, &res) != 2) res = 0; fclose(f); } return res * sysconf(_SC_PAGESIZE) / (1024 * 1024); }
static long cpu_s() { struct rusage u; if (getrusage(RUSAGE_SELF, &u) != 0) return 0; return long(u.ru_utime.tv_sec + u.ru_stime.tv_sec); }

// ---- the job: [A_JOB_IS_ITS_VALUE_V1] -------------------------------------------------------------------------------
// (ARCHITECTURAL-HISTORY.md entry 33, 7 to 8 Dec 2026: "The job is a value named by its own identity." "Ask the job for
// its value: if it is there you get it, and if it is not, producing it -- running the circuit at the provider,
// addressed by the job's own identity -- is the job's own behaviour." "There is no acknowledgement. The handle the
// provider would return is derived from the identity before anything runs, and 'the provider has it' is a change the
// provider's adapter writes and the job reads through a held read." "An empty read is 'not observed', never 'no job'."
// "If the object is keeping track of what it did -- a submitted flag, an uncertain state, a thing it is waiting for --
// you are back in the message model.")
//
// A job is an object in this memory, as a ticket is. Its identity is the JSON data its job tuple points to (John, 11
// Dec 2026: "The identity of the job is the JSON data pointed to by the job tuple"): one JSON object, whatever its
// asker says the job is. This Role names no field of it and reads none. (0.32 fixed three fields, scope, circuit and
// run; that was this Role deciding what a job is, and it is gone.)
// From the identity, by anyone, before anything runs:
//     canonical the identity as text: keys in order, no spaces, ASCII (Python: json.dumps(identity, sort_keys=True,
//               separators=(",", ":"))). Its numbers are whole numbers; any other number is refused, because two
//               programs do not write it the same way. Its top-level keys are ASCII (see op=job, below).
//     its id    SHA-256 of  "worldshepherd.job.v1" \n canonical        (lowercase hex)
//     its tag   SHA-256 of  "worldshepherd.tag.v1" \n id               what the provider's adapter labels the run with at the provider
// [A_JOB_HAS_AN_OWNER_V1] (John Fawcett, 26 Dec 2026, after a decision's result was taken from a participant that was not
// executing it, and changed when the RAM moved.) A job has its ticket (ForItsJob, above), made when the job is asked
// for. The adapter that claims the ticket owns the job. The job takes its run from its owner and from nobody else.
// After the RAM moves the owner asserts its ticket, its own tuple and the job's identity, and the job is there as it was.
// There is one job object for an identity, found by its tag. It keeps two words, each set once by one compare-and-swap:
// its identity, and its value. It keeps nothing about what was done: no submission, no state, no acknowledgement, and
// (0.34) no note that it wrote its tuple and no list of what adapters said. What is so is read from the memory.
//
// [THE_JOBS_HOLD_ONE_READ_V1] (0.36, 11 Dec 2026. John: "You can hold a read on a generic family. You do not need to hold
// a specific instance. When something in the family fires, it carries the instance that caused the trigger with it,
// so you don't have to look shit up.") The jobs read what adapters say through ONE held read, on the generic family
// (provider): every adapter's tuple, (provider, <adapter>, <tag>). It is a ramm::HeldRead, the platform's held read
// that is an object ([A_HELD_READ_IS_AN_OBJECT_V1], ram_memory.hpp), hooked when the first job is asked for. A write
// there fires it on a thread of the pool's; each cell it is given carries its instance, which is the job's tag, and
// its value, so the job is found by its tag and handed the cell. Nothing is read back and nothing is searched for.
// A job that is waiting holds nothing of its own: no hook, no thread, no family. An adapter says what the provider
// shows under a tag when the job's tuple says the job is to be produced, so a job is always there to be told.
// How this was built wrong first (ARCHITECTURAL-HISTORY.md entry 33): 0.32 and 0.33 held no read (the host's write
// rule called the job, which kept a list of what was said and a flag that it wrote its tuple); 0.34 held one read a
// job, each a thread asleep (2,000 waiting jobs, 2,000 threads); 0.35 held one hook a job on one family a job
// (100,000 waiting jobs: 100,000 families, 2.2 GB, 85 s to value them).
//
// Its tuples, each in its owner's own space:
//     (worldshepherd, job, <id>)               the identity, as it is
//         the job's: there from when it is asked for its value and the value is not there, until the value is there.
//         A provider's adapter holds a read on this family: a tuple here is a job to be produced.
//     (provider, <adapter>, <tag>)             {"provider_id"[,"result","result_sha256"]}
//         the adapter's own (only the session that owns <adapter> writes it): what it has seen at the provider under
//         that tag. (provider) is every adapter's word on every job: the jobs hold one read on it. With no result: the provider has the run. With a result: the run is complete. "result" is text;
//         "result_sha256" is the SHA-256 of its bytes, and a tuple whose digest is not its result's is refused.
//     (jobmanager, value, <id>)                {"job","tag","identity","provider_id","result","result_sha256","by"}
//         the job's value, written once by the job: the first complete run it is told of under its tag.
//         (jobmanager, value) is the one family of every job's value. A holder reads one job by a read held on that
//         family naming the job's id as the instance, or all its jobs by one read on the family: each cell carries
//         its job's id. No tuple for an id is "not observed".
//
// The one operation, a call on the caller's session. The caller is nothing: not an owner, not a holder of record.
//     op=job <the identity> -> {"job","tag","value": the value tuple's bag, or null}
// Asking again is the same question of the same object, from the same holder or another one, in this memory or in one
// that replaced it. What the adapter does about a job to be produced (look the tag up at the provider; submit only
// where the provider keys on the tag or the adapter has established that no run exists) is the adapter's, not the job's.
static const std::string JOBS = "jobmanager";             // (jobmanager, value, <job id>): written by the job when its value is there
static std::string sha256_hex(const std::string& text) {
    unsigned char d[SHA256_DIGEST_LENGTH]; SHA256(reinterpret_cast<const unsigned char*>(text.data()), text.size(), d);
    static const char* const H = "0123456789abcdef"; std::string out(2 * SHA256_DIGEST_LENGTH, '0');
    for (int k = 0; k < SHA256_DIGEST_LENGTH; ++k) { out[2 * k] = H[d[k] >> 4]; out[2 * k + 1] = H[d[k] & 15]; }
    return out;
}
static bool is_digest(const Json& j) {
    if (j.type != Json::Str || j.s.size() != 64) return false;
    for (char c : j.s) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    return true;
}
// The identity as text, the same from every program: keys in order, no spaces, ASCII. false: it holds a number that is
// not a whole number.
static bool canonical(const Json& j, std::string& out) {
    switch (j.type) {
    case Json::Null: out += "null"; return true;
    case Json::Bool: out += j.b ? "true" : "false"; return true;
    case Json::Str:  Json::quote_ascii_into(out, j.s); return true;
    case Json::Num: {
        const std::string& n = j.s; size_t k = (!n.empty() && n[0] == '-') ? 1 : 0;
        if (k == n.size() || (n[k] == '0' && n.size() != k + 1)) return false;
        for (size_t d = k; d < n.size(); ++d) if (n[d] < '0' || n[d] > '9') return false;
        out += n; return true; }
    case Json::Arr: {
        out += '[';
        for (size_t k = 0; k < j.a.size(); ++k) { if (k) out += ','; if (!canonical(j.a[k], out)) return false; }
        out += ']'; return true; }
    case Json::Obj: {
        std::vector<const std::pair<std::string, Json>*> in_order; in_order.reserve(j.o.size());
        for (const auto& kv : j.o) in_order.push_back(&kv);
        std::sort(in_order.begin(), in_order.end(), [](const auto* x, const auto* y) { return x->first < y->first; });
        out += '{';
        for (size_t k = 0; k < in_order.size(); ++k) {
            if (k) { out += ','; if (in_order[k]->first == in_order[k - 1]->first) return false; }   // one key said twice
            Json::quote_ascii_into(out, in_order[k]->first); out += ':';
            if (!canonical(in_order[k]->second, out)) return false;
        }
        out += '}'; return true; }
    }
    return false;
}

// [A_QCRYPTO_DECISION_FOLLOWS_ITS_TEMPLATE_V1] An identity that says it is a QCRYPTO decision (its "schema") is one, or is
// refused. The fields and their limits are Brandon Davis's (qcrypto_audit_api.py and qcrypto_audit_adapter.py,
// Sara_pro b65302d). Every other identity is whatever its asker says it is. "" when it follows the template.
struct TemplateField { const char* name; Json::Type type; bool value; size_t most; bool must; };      // value: what a yes-or-no says; most: the longest text
static std::string against_its_template(const Json& b) {
    static const char* const QCRYPTO_DECISION = "WS-QCRYPTO-CONTROL-DECISION-V1";
    static const TemplateField FIELDS[] = {
        {"schema", Json::Str, false, 128, true}, {"asset_id", Json::Str, false, 256, true}, {"echo_state", Json::Str, false, 256, true},
        {"prime_state", Json::Str, false, 256, true}, {"sara_state", Json::Str, false, 256, true}, {"overwatch_state", Json::Str, false, 256, true},
        {"priority", Json::Str, false, 128, true}, {"claim_boundary", Json::Str, false, 512, true}, {"correlation_id", Json::Str, false, 128, false},
        {"human_approval_required", Json::Bool, true, 0, true}, {"migration_executed", Json::Bool, false, 0, true}, {"execution_authority", Json::Bool, false, 0, true},
        {"live_value_authorized", Json::Bool, false, 0, true}, {"federal_compliance_established", Json::Bool, false, 0, true}, {"ws_cae_conformance_established", Json::Bool, false, 0, true}};
    if (b["schema"].type != Json::Str || b["schema"].s != QCRYPTO_DECISION) return "";
    size_t known = 0;
    for (const TemplateField& f : FIELDS) {
        const Json* v = nullptr; for (const auto& kv : b.o) if (kv.first == f.name) v = &kv.second;
        if (!v) { if (f.must) return std::string("a QCRYPTO decision says \"") + f.name + "\""; continue; }
        ++known;
        if (v->type != f.type) return std::string("a QCRYPTO decision's \"") + f.name + "\" is " + (f.type == Json::Str ? "text" : "true or false");
        if (f.type == Json::Bool && v->b != f.value) return std::string("a QCRYPTO decision's \"") + f.name + "\" is " + (f.value ? "true" : "false");
        if (f.type == Json::Str && v->s.empty()) return std::string("a QCRYPTO decision's \"") + f.name + "\" is not empty";
        size_t characters = 0; for (unsigned char c : v->s) characters += (c & 0xC0) != 0x80;
        if (f.type == Json::Str && characters > f.most) return std::string("a QCRYPTO decision's \"") + f.name + "\" is at most " + std::to_string(f.most) + " characters";
    }
    return known == b.o.size() ? "" : "a QCRYPTO decision has a field its template does not name";
}
struct Identity { const std::string job, json; };             // json: the identity, canonical
struct Run { const std::string provider_id, result, sha, by; };  // a complete run an adapter said under the job's tag
static const std::string PROVIDER = "provider";               // (provider, <adapter>, <tag>): what an adapter has seen at the provider under a tag

// [A_JOB_IS_MADE_BY_WHAT_COMES_FIRST_V1] (0.38, the audit of 11 Dec 2026, W1 and W2.) The job is one object for a tag,
// made by whichever comes first: a holder asking for its value, or an adapter saying a run under its tag. It holds
// four words, each its own and each changed by one compare-and-swap:
//     its identity     set once, by the first ask
//     its run          set once: the first complete run an adapter said under its tag
//     its value        set once, when it has both: the thread that sets it writes (jobmanager, value, <id>)
//     its tuple's id   its tuple in (worldshepherd, job), while it is there. Whoever writes the tuple takes the word
//                      first; whoever removes it takes the id out of it. As the ticket does with its own (cell_).
// So each of its tuples has one writer at a time, decided by the object, and a run said before the job was asked is
// the job's when it is asked: an adapter says a run once, in each memory, whenever it likes -- first, after a memory
// was replaced, as every participant says its own.
// How 0.34 to 0.37 had it (ARCHITECTURAL-HISTORY.md entry 33): the job kept no word for its tuple, read the memory to
// see whether the tuple was there, and wrote it if not -- every asker that read it absent wrote it, two threads on
// one tuple; it removed it by reading it and removing by the id the read gave, which for a tuple still being written
// is another job's id. And a run said before the job was asked was dropped, so an adapter had to write the same
// value again to be heard.
class Job {
public:
    const std::string id; Job* next = nullptr;                    // id: its tag, what it is found by here and at the provider
    explicit Job(const std::string& tag) : id(tag) {}
    static std::string id_of(const std::string& canonical_identity) { return sha256_hex("worldshepherd.job.v1\n" + canonical_identity); }
    static std::string tag_of(const std::string& job) { return sha256_hex("worldshepherd.tag.v1\n" + job); }
    static Job& named(const std::string& tag);                    // the job of that tag, made if it was not there

    // Asked for its value. `mine`: its identity as this call says it. The value tuple's bag, or "": it is not there,
    // and the job's tuple says it is to be produced.
    std::string asked(const Identity* mine) {
        const Identity* is = nullptr;
        if (is_.compare_exchange_strong(is, mine, std::memory_order_acq_rel)) {
            is = mine; g_jobs.fetch_add(1, std::memory_order_relaxed);
            Ticket::named(id).issued_as(new ForItsJob(id));       // to be claimed before its tuple says it is to be produced; there already if its owner asserted it
        }
        else delete mine;
        if (const std::string* v = has_its_value()) return *v;
        // its owner may have said already that it is executed (it asserts that before it asserts the job): then it has
        // its value, and at no moment does its tuple say it is to be produced
        if (const Claim* owner = Ticket::named(id).winner()) {
            ramm::Memory::Cursor at = MEM().cursor(PROVIDER, owner->who, id, 0); std::vector<ramm::Cell> its; MEM().read(at, its);
            for (const ramm::Cell& c : its) if (!c.gone) told(c);
            if (const std::string* v = has_its_value()) return *v;
        }
        to_be_produced(*is);
        const std::string* v = value_.load(std::memory_order_acquire);
        return v ? *v : std::string();
    }
    // An adapter said something under this job's tag: the cell the jobs' read was given. A complete run its owner said
    // is the job's run, if it had none. What anyone else says there is theirs, and not this job's.
    void told(const ramm::Cell& c) {
        if (run_.load(std::memory_order_acquire)) return;
        Json b; try { b = Json::parse(c.text()); } catch (const std::exception&) { return; }
        if (b.type != Json::Obj || b["result"].type != Json::Str) return;                // the provider has the run; it is not complete
        const Ticket* ticket = Ticket::find(id); const Claim* owner = ticket ? ticket->winner() : nullptr;
        if (!owner || owner->who != c.variable) return;
        const Run* mine = new Run{b["provider_id"].s, b["result"].s, b["result_sha256"].s, c.variable}; const Run* none = nullptr;
        if (!run_.compare_exchange_strong(none, mine, std::memory_order_acq_rel)) { delete mine; return; }
        has_its_value();
    }
private:
    static constexpr uint64_t BEING_WRITTEN = ~uint64_t(0);
    std::atomic<const Identity*> is_{nullptr};
    std::atomic<const Run*> run_{nullptr};
    std::atomic<const std::string*> value_{nullptr};              // the bag of its value tuple
    std::atomic<uint64_t> cell_{0};                               // its tuple in (worldshepherd, job): 0, BEING_WRITTEN, or its id there

    // Its value, if it is there or can be now: it has its identity and its run. The thread that sets it writes its
    // tuple, once, and the job's tuple no longer says it is to be produced.
    const std::string* has_its_value() {
        if (const std::string* v = value_.load(std::memory_order_acquire)) return v;
        const Identity* is = is_.load(std::memory_order_acquire); const Run* r = run_.load(std::memory_order_acquire);
        if (!is || !r) return nullptr;
        const std::string* v = new std::string("{\"job\":" + Json::quote(is->job) + ",\"tag\":" + Json::quote(id) + ",\"identity\":" + is->json
            + ",\"provider_id\":" + Json::quote(r->provider_id) + ",\"result\":" + Json::quote(r->result) + ",\"result_sha256\":" + Json::quote(r->sha)
            + ",\"by\":" + Json::quote(r->by) + "}");
        const std::string* none = nullptr;
        if (!value_.compare_exchange_strong(none, v, std::memory_order_acq_rel)) { delete v; return none; }
        g_job_values.fetch_add(1, std::memory_order_relaxed);
        not_to_be_produced();                                     // it is no longer to be produced; then its value, the last write
        {   ramm::WritingFor mine(0, ramm::LINGER_STAYS); ramm::WrittenAsItWas whoever_reads;
            MEM().write(JOBS, "value", is->job, *v, now_s()); }
        return v;
    }
    // Its tuple in (worldshepherd, job), written by the one thread that takes its word.
    // [WHEN_NO_READER_V1] (worldshepherd, job) is a family the Role names: with no adapter holding a read on it, the
    // tuple is held for the first adapter back (the default), or not written (drop: the word is given back, and the
    // next ask writes it).
    void to_be_produced(const Identity& is) {
        uint64_t none = 0;
        if (!cell_.compare_exchange_strong(none, BEING_WRITTEN, std::memory_order_acq_rel)) return;   // it is there, or its writer is writing it
        uint64_t at;
        {   ramm::WritingFor mine(0, ramm::LINGER_STAYS);
            at = MEM().write(SVC, "job", is.job, is.json, now_s()); }             // the job tuple points to the identity, and to nothing else
        if (!at) g_jobs_dropped.fetch_add(1, std::memory_order_relaxed);
        cell_.store(at, std::memory_order_release);
        if (value_.load(std::memory_order_acquire)) not_to_be_produced();           // its value arrived while its tuple was being written
    }
    // Whoever gets there first takes its id out and removes it. While it is being written, its writer does.
    void not_to_be_produced() {
        uint64_t was = cell_.load(std::memory_order_acquire);
        while (was && was != BEING_WRITTEN)
            if (cell_.compare_exchange_weak(was, 0, std::memory_order_acq_rel)) { MEM().remove(SVC, "job", was, true); return; }
    }
};
static Table<std::string, Job> g_jobs_by_tag;
Job& Job::named(const std::string& tag) { return *g_jobs_by_tag.find_or_add(tag, [&] { return new Job(tag); }); }

// [THE_JOBS_HOLD_ONE_READ_V1] The one read, on the generic family (provider), from when it is first wanted. Each cell
// it is given names its job by its instance, the tag.
class JobsRead : public ramm::HeldRead {
public:
    // Hooked once, when the host starts, at the beginning of the family: an adapter may say a run before any job is
    // asked ([A_JOB_IS_MADE_BY_WHAT_COMES_FIRST_V1]). (To 0.37 it was hooked by the first op=job, from what was written
    // after: found 12 Dec 2026 when an adapter said its own again in a new memory before any holder had asked there,
    // and those runs were never read.)
    static JobsRead& held() { static JobsRead* const r = new JobsRead; return *r; }
private:
    ramm::Memory::Cursor at_;
    JobsRead() : at_(MEM().cursor(PROVIDER, "", "", 0)) {
        ramm::Memory::hold(at_, this);
        said("the jobs hold one read on (provider): a write there is given to the job of its tag");
    }
    void fired() override {
        std::vector<ramm::Cell> given; MEM().read(at_, given);
        for (const ramm::Cell& c : given) if (!c.gone && (c.arr || !c.bag.empty())) Job::named(c.instance).told(c);   // the job is made if this is the first said of it
    }
};

class WorldShepherdRam : public ribbit::RamHost {
public:
    std::string vendor_id() const override { return "worldshepherd"; }
    std::string vendor_version() const override { return WORLDSHEPHERD_RAM_BUILD; }
    std::string api_path() const override { return API; }
    bool own_flag_decides() const override { return true; }      // a cell stays until it is written again or removed
    bool rules_on_cells() const override { return true; }

    // [A_RAM_HOST_SAYS_HOW_IT_IS_DOING_V1] WorldShepherd's own numbers in its stats cell, beside the base's
    std::string stats() const override {
        return "\"tickets_issued\":" + std::to_string(g_issued.load()) + ",\"tickets_brought_from_an_earlier_memory\":" + std::to_string(g_again.load())
             + ",\"tickets_unassigned_brought_from_an_earlier_memory\":" + std::to_string(g_asserted_unassigned.load())
             + ",\"tickets_dropped_no_claimant\":" + std::to_string(g_dropped.load()) + ",\"tickets_consumed\":" + std::to_string(g_consumed.load()) + ",\"claims_not_granted_outcome_unknown\":" + std::to_string(g_unknown.load())
             + ",\"registration_calls\":" + std::to_string(g_issue_calls.load()) + ",\"claim_calls\":" + std::to_string(g_claim_calls.load())
             + ",\"executions_authorized\":" + std::to_string(g_authorized.load()) + ",\"consumptions_restored\":" + std::to_string(g_consumed.load() - g_authorized.load())
             + ",\"claims_refused_already_consumed\":" + std::to_string(g_said_consumed.load()) + ",\"claims_refused_expired\":" + std::to_string(g_said_expired.load())
             + ",\"claims_refused_other_digest\":" + std::to_string(g_said_digest.load()) + ",\"claims_refused_not_registered\":" + std::to_string(g_said_absent.load())
             + ",\"next_calls\":" + std::to_string(g_next_calls.load()) + ",\"next_answered_none\":" + std::to_string(g_next_none.load()) + ",\"next_made_again_given_the_same\":" + std::to_string(g_next_again.load())
             + ",\"tickets_unassigned\":" + std::to_string(g_issued.load() - g_again.load() - g_authorized.load() > 0 ? g_issued.load() - g_again.load() - g_authorized.load() : 0)
             + ",\"job_calls\":" + std::to_string(g_job_calls.load()) + ",\"jobs\":" + std::to_string(g_jobs.load()) + ",\"jobs_with_their_value\":" + std::to_string(g_job_values.load())
             + ",\"jobs_not_listed_no_adapter\":" + std::to_string(g_jobs_dropped.load())
             + ",\"rss_mb\":" + std::to_string(rss_mb()) + ",\"cpu_s\":" + std::to_string(cpu_s());
    }
    void listening(const std::string& bound) override { said(std::string(WORLDSHEPHERD_RAM_BUILD) + " listening at " + bound + ", answering " + API); JobsRead::held(); }
    void session_up(uint64_t id, const std::string& peer) override { g_sessions.find_or_add(id, [&] { return new Session(id, peer); }); }
    void session_down(uint64_t id) override { if (Session* s = g_sessions.find(id)) s->up.store(false, std::memory_order_release); }

    // The ticket's methods. Each call is its own (it names its caller and its number), never waits, and runs on its
    // session's own thread in the order it arrived.
    // [A_SARA_BRINGS_ITS_OWN_BACK_IN_ONE_CALL_V1] (the acceptance study on the first 0.11, 2026-11-25: a SARA made each
    // of its issues and won claims again as a call of its own, one after another; recovery after the memory was
    // replaced went from 0.9's 0.7 s to 10-33 s on a 100 ms link.) op=again is every issue and every won claim of one
    // SARA in one call: a line {"who"}, then a line {"ticket","sha","exp","n"} for each issue and a line
    // {"ticket","sha","at","n"} for each won claim. Its claims are held claims.
    bool handles(const std::string& op) const override { return op == "issue" || op == "claim" || op == "again" || op == "done" || op == "status" || op == "next" || op == "job" || op == "unassigned"; }
    bool coalesces(const std::string& op) const override { (void)op; return false; }
    bool inline_operation(const std::string& op) const override { return handles(op); }
    static bool says(const Json& b, bool issuing) {
        return b.type == Json::Obj && !b["ticket"].s.empty() && b["sha"].type == Json::Str && !b["sha"].s.empty() && is_number(b["n"]) && is_number(issuing ? b["exp"] : b["at"]);
    }
    ribbit::Reply operation(const std::string& op, const std::string& body) override {
        // nothing is assigned once this manager has begun to take its tickets out of the queue: an operation is counted
        // in before it looks, so either the leaving waits for it or it does nothing. Its caller's session has ended.
        struct In { In() { g_in.fetch_add(1, std::memory_order_seq_cst); } ~In() { g_in.fetch_sub(1, std::memory_order_seq_cst); g_in.notify_all(); } } in;
        if (g_left.load(std::memory_order_seq_cst)) return ribbit::error_reply(503, "this ticket manager has left");
        const bool issuing = op == "issue", done = op == "done", again = op == "again" || op == "unassigned" || done;   // again, unassigned, done: a line for the SARA, then a line a ticket
        // again: a line for the SARA, then a line for each issue and each won claim. Lines, not one document with
        // lists in it: the wire keeps a list out of line, in a file on this host's disk.
        // [A_WRITE_BACK_IS_APPLIED_LINE_BY_LINE_V1] (Seattle3B, 2 Dec 2026: 400,000 tickets written back took this
        // host from 1.8 GB to 4.7 GB in one second and the node with it.) The lines are never all held as objects:
        // each is parsed where it is used and dropped. each(f) calls f for every line after the first.
        Json b;
        auto each = [&body](const std::function<void(const Json&)>& f) {
            bool first = true;
            for (size_t at = 0; at < body.size();) {
                size_t e = body.find('\n', at);
                if (e == std::string::npos) e = body.size();
                if (e > at) { if (first) first = false; else f(Json::parse(body.substr(at, e - at))); }
                at = e + 1;
            }
        };
        try {
            if (!again) b = Json::parse(body);
            else { const size_t e = body.find('\n'); b = Json::parse(body.substr(0, e == std::string::npos ? body.size() : e)); }
        } catch (const std::exception&) { return ribbit::error_reply(400, op + ": the body is not JSON"); }
        if (op == "status") {                                // how a ticket stands: asked of the ticket itself, by its name
            if (b.type != Json::Obj || b["ticket"].s.empty()) return ribbit::error_reply(400, "status says \"ticket\"");
            Ticket* st = Ticket::find(b["ticket"].s); const Issue* si = st ? st->issue() : nullptr;
            return ribbit::Reply{200, std::string("{\"ok\":true,\"state\":") + (si ? st->state(*si) : std::string("null")) + "}"};
        }
        if (op == "unassigned") {
            // [THE_TICKET_MANAGER_ASSERTS_ITS_UNASSIGNED_TICKETS_V1] a line {"who"[,"again":1]}, then a line {"ticket","sha","exp","by","bn"} for
            // each. The answer names this memory, so a manager that was not answered can tell whether the next one to
            // answer is the same. "again": the manager said them to a memory that did not answer and is gone. They may
            // have been assigned there, so here their outcome is unknown and nobody is given them.
            const uint64_t ses = ribbit::current_session();
            if (b.type != Json::Obj || b["who"].s.empty()) return ribbit::error_reply(400, "unassigned says \"who\"");
            const std::string mine = owns(ses, b["who"].s);
            if (!mine.empty()) { said("refused unassigned from session " + std::to_string(ses) + " at " + peer_of(ses) + ": " + mine); return ribbit::error_reply(403, mine); }
            const bool doubt = is_true(b["again"]); uint64_t lines = 0, taken = 0;
            auto is_line = [](const Json& x) { return x.type == Json::Obj && !x["ticket"].s.empty() && !x["sha"].s.empty() && is_number(x["exp"]) && !x["by"].s.empty() && is_number(x["bn"]); };
            try { bool all = true; each([&](const Json& x) { if (!is_line(x)) all = false; });
                  if (!all) return ribbit::error_reply(400, "unassigned: a line is \"ticket\", \"sha\", \"exp\", \"by\" and \"bn\""); }
            catch (const std::exception&) { return ribbit::error_reply(400, "unassigned: a line is not JSON"); }
            ramm::WrittenAsItWas whoever_reads;                // they were created already: said again whatever the tickets' policy is
            each([&](const Json& x) {
                ++lines;
                Ticket& k = Ticket::named(x["ticket"].s);
                if (doubt) k.issued_as(new BroughtFromAnEarlierMemory(x["sha"].s, x["by"].s, x["exp"].n, uint64_t(x["bn"].n)));
                else if (k.offered_again(new StillUnassigned(x["sha"].s, x["by"].s, x["exp"].n, uint64_t(x["bn"].n)))) ++taken; });
            if (lines) said(b["who"].s + " said " + std::to_string(lines) + " ticket(s) nobody was assigned in the memory it left; " + std::to_string(taken) + " are to be had here"
                            + (doubt ? " (they were said before to a memory that did not answer: nobody is given them)" : ""));
            return ribbit::Reply{200, "{\"ok\":true,\"memory\":" + Json::quote(MEMORY) + ",\"taken\":" + std::to_string(taken) + "}"};
        }
        if (op == "job") {
            // [A_JOB_IS_ITS_VALUE_V1] op=job <the identity> -> {"job","tag","value": its value, or null}. The body is
            // the job's identity, one JSON object. The job is asked for its value. null: it is not there, and its
            // tuple in (worldshepherd, job) says it is to be produced; the caller's held read on (jobmanager, value, <job>)
            // says when it is there.
            std::string identity;
            if (b.type != Json::Obj || b.o.empty() || !canonical(b, identity))
                return ribbit::error_reply(400, "job's body is the job's identity: one JSON object, not empty, each key once, its numbers whole numbers");
            // Found 11 Dec 2026: a tuple whose value has a top-level key that is not ASCII is handed to a standing read as
            // {"value": null} (the wire's template engine, cpp/include/semtpl.hpp; a plain read and a held read carry it).
            // An adapter reads the job tuple by a standing read, so such an identity is refused here, loudly, until
            // the engine carries it. Keys below the top level, and every value, are carried.
            for (const auto& kv : b.o) for (unsigned char c : kv.first) if (c >= 0x80)
                return ribbit::error_reply(400, "job's identity has the top-level key " + Json::quote(kv.first) + ", which is not ASCII: a standing read does not carry such a key today, so an adapter could not read this job");
            const std::string not_one = against_its_template(b);
            if (!not_one.empty()) { said("refused a job from session " + std::to_string(ribbit::current_session()) + " at " + peer_of(ribbit::current_session()) + ": " + not_one); return ribbit::error_reply(400, not_one); }
            count(); g_job_calls.fetch_add(1, std::memory_order_relaxed);
            const std::string job = Job::id_of(identity), tag = Job::tag_of(job);
            if (MEM().no_reader_says(SVC, "job", false) == ramm::NO_READER_ERROR)
                return ribbit::error_reply(409, "ENOREADER: no provider's adapter holds a read on the jobs; jobs are set to 'Error if none available', so " + job + " was not asked");
            const std::string v = Job::named(tag).asked(new Identity{job, identity});
            return ribbit::Reply{200, "{\"ok\":true,\"job\":" + Json::quote(job) + ",\"tag\":" + Json::quote(tag) + ",\"value\":" + (v.empty() ? std::string("null") : v) + "}"};
        }
        if (op == "next") {
            // [A_TICKET_IS_UNASSIGNED_UNTIL_IT_IS_ASSIGNED_V1] op=next {"who","n"} -> {"ticket": the caller's granted tuple, or null}.
            // The next ticket to be had is the caller's: nobody else is given it, so nobody asks for a ticket that
            // is taken. null: there is none now. The caller's held read on the unassigned family says when there is.
            if (b.type != Json::Obj || b["who"].s.empty() || !is_number(b["n"])) return ribbit::error_reply(400, "next says \"who\" and \"n\"");
            const uint64_t ses = ribbit::current_session();
            const std::string mine = owns(ses, b["who"].s);
            if (!mine.empty()) { said("refused next from session " + std::to_string(ses) + " at " + peer_of(ses) + ": " + mine); return ribbit::error_reply(403, mine); }
            count(); g_next_calls.fetch_add(1, std::memory_order_relaxed);
            const double at = now_s();
            Name* me = g_names.find(b["who"].s);
            auto grant = [](Ticket* x, const Issue* xi, const Claim* c) {
                return ribbit::Reply{200, "{\"ok\":true,\"ticket\":{\"ticket\":" + Json::quote(x->id) + ",\"sha\":" + Json::quote(xi->sha) + ",\"exp\":" + num(xi->exp) + ",\"by\":" + Json::quote(xi->who)
                                          + ",\"bn\":" + std::to_string(xi->n) + ",\"claim\":" + std::to_string(c->n) + ",\"at\":" + num(c->at) + "}}"}; };
            if (me && is_true(b["again"]))                       // [SLOW_IS_NOT_GONE_V1] this call, made again: what it was given the first time
                if (Ticket* x = me->given.by_claim(b["who"].s, uint64_t(b["n"].n))) { g_next_again.fetch_add(1, std::memory_order_relaxed); return grant(x, x->issue(), x->winner()); }
            while (Ticket* x = g_unassigned.take()) {
                const Issue* xi = nullptr;
                if (const Claim* c = x->assigned_to(b["who"].s, uint64_t(b["n"].n), at, xi)) { if (me) me->given.put(x); return grant(x, xi, c); }
            }
            g_next_none.fetch_add(1, std::memory_order_relaxed);
            return ribbit::Reply{200, "{\"ok\":true,\"ticket\":null}"};
        }
        if (b.type != Json::Obj || b["who"].s.empty() || (!again && !says(b, issuing)))
            return ribbit::error_reply(400, op + " says \"who\", \"ticket\", \"sha\", \"n\" and " + (issuing ? "\"exp\"" : "\"at\""));
        const std::string& who = b["who"].s;
        const uint64_t session = ribbit::current_session();
        const std::string no = owns(session, who);
        if (!no.empty()) { said("refused " + op + " from session " + std::to_string(session) + " at " + peer_of(session) + ": " + no); return ribbit::error_reply(403, no); }
        count();
        Ticket* t = nullptr; const Issue* is = nullptr;
        if (done) {                                           // a line {"who"}, then a line {"ticket"} for each ticket its owner is done with
            uint64_t n = 0, gone = 0;
            try { each([&](const Json& x) { ++n; Ticket* d = x["ticket"].s.empty() ? nullptr : Ticket::find(x["ticket"].s); if (d && d->done_by(who)) ++gone; }); }
            catch (const std::exception&) { return ribbit::error_reply(400, "done: a line is not JSON"); }
            g_done.fetch_add(gone, std::memory_order_relaxed);
            return ribbit::Reply{200, "{\"ok\":true,\"done\":" + std::to_string(gone) + "}"};
        }
        if (again) {
            bool all_say = true;
            try { each([&](const Json& x) { if (!says(x, true) || !is_number(x["at"]) || x["by"].s.empty() || !is_number(x["bn"])) all_say = false; }); }
            catch (const std::exception&) { return ribbit::error_reply(400, "again: a line is not JSON"); }
            if (!all_say) return ribbit::error_reply(400, "again: a line is a ticket its caller holds: \"ticket\", \"sha\", \"exp\", \"by\", \"bn\", \"n\" and \"at\"");
            // [ONLY_A_TICKET_SOMEBODY_HOLDS_IS_BROUGHT_FORWARD_V1] (John, 2 Dec 2026: "Tickets not claimed are not brought
            // forward after a split or merge. Why would they be?" "...the tickets themselves must be reasserted by the
            // claimants, only on failover.") Each line is a ticket its caller holds, as its granted tuple said it:
            // {"ticket","sha","exp","by","bn","n","at"}. The ticket is made here as it was: issued by its creator,
            // consumed by this holder. A ticket nobody held is not in this memory: a claim on it is answered absent.
            // The first to say it holds a ticket has it; anyone after is not given it.
            uint64_t held = 0, kept = 0;
            ramm::WrittenAsItWas whoever_reads;                // what somebody holds is said again whatever the tickets' policy is
            each([&](const Json& x) {
                ++held;
                t = &Ticket::named(x["ticket"].s);
                is = t->issue();
                if (!is) is = t->issued_as(new BroughtFromAnEarlierMemory(x["sha"].s, x["by"].s, x["exp"].n, uint64_t(x["bn"].n)), new Claim{who, x["sha"].s, x["at"].n, uint64_t(x["n"].n)});
                // here already and nobody has it (its creator's registration, made again here, arrived first): its
                // holder's word consumes it, as it would have had it arrived first
                if (!t->winner() && is->sha == x["sha"].s) {
                    const Claim* c = new Claim{who, x["sha"].s, x["at"].n, uint64_t(x["n"].n)}; const Claim* now_ = nullptr;
                    if (!t->won_by(*is, c, now_)) delete c; }
                const Claim* w = t->winner();
                if (w && w->who == who && w->n == uint64_t(x["n"].n)) ++kept; });
            said(who + " said again what it holds: " + std::to_string(held) + " ticket(s), " + std::to_string(kept) + " its in this memory");
            return ribbit::Reply{200, "{\"ok\":true,\"held\":" + std::to_string(kept) + "}"};
        }
        const char* outcome = nullptr;
        if (issuing) {
            // [WHEN_NO_READER_V1] the ticket family's policy, as its admin set it: with no read on the tickets now, a
            // ticket is held for the first claimant back (the default), or not created and its creator told nothing
            // (drop), or not created and the call fails (error).
            // [TICKETS_AVAILABLE_IS_ONE_TUPLE_V1] a claimant that is waiting holds its read on (worldshepherd, available): that is
            // the family whose readers are the available claimants, and whose policy this is.
            const int nobody = MEM().no_reader_says(SVC, "available", true);
            if (nobody == ramm::NO_READER_ERROR) return ribbit::error_reply(409, "ENOREADER: no claimant holds a read on the tickets; tickets are set to 'Error if none available', so " + b["ticket"].s + " was not created");
            if (nobody == ramm::NO_READER_DROP) { g_dropped.fetch_add(1, std::memory_order_relaxed); return ribbit::Reply{200, "{\"ok\":true,\"dropped\":true,\"state\":null}"}; }
            // [A_REGISTRATION_MADE_AGAIN_IN_ANOTHER_MEMORY_IS_NOT_A_NEW_TICKET_V1] "again": its creator already sent this
            // registration to an earlier memory, which may have made the ticket and granted it. Here it is a ticket
            // brought from an earlier memory: its outcome is unknown, and nobody new is granted it.
            t = &Ticket::named(b["ticket"].s);
            is = is_true(b["again"]) ? t->issued_as(new BroughtFromAnEarlierMemory(b["sha"].s, who, b["exp"].n, uint64_t(b["n"].n)))
                                     : t->issued_as(new IssuedHere(b["sha"].s, who, b["exp"].n, uint64_t(b["n"].n)));
        }
        else if (is_true(b["held"])) { t = &Ticket::named(b["ticket"].s); outcome = t->held_before(who, b["sha"].s, b["at"].n, uint64_t(b["n"].n), is); }
        else { t = Ticket::find(b["ticket"].s); outcome = t ? t->claimed_anew(who, b["sha"].s, b["at"].n, uint64_t(b["n"].n), is) : "absent"; }
        (issuing ? g_issue_calls : g_claim_calls).fetch_add(1, std::memory_order_relaxed);
        if (outcome) { const std::string o(outcome);
            if (o == "consumed") g_said_consumed.fetch_add(1, std::memory_order_relaxed); else if (o == "expired") g_said_expired.fetch_add(1, std::memory_order_relaxed);
            else if (o == "digest") g_said_digest.fetch_add(1, std::memory_order_relaxed); else if (o == "absent" && !is_true(b["held"])) g_said_absent.fetch_add(1, std::memory_order_relaxed); }
        return ribbit::Reply{200, std::string("{\"ok\":true,") + (outcome ? std::string("\"outcome\":\"") + outcome + "\"," : std::string())
                                  + "\"state\":" + (is ? t->state(*is) : std::string("null")) + "}"};
    }

    // [THE_TICKET_MANAGER_ASSERTS_ITS_UNASSIGNED_TICKETS_V1] (John Fawcett, 23 Dec 2026: "having the ticket manager host
    // reassert the unassigned tickets after a split".) A ticket has one owner at every moment: the ticket manager until it is
    // assigned, its claimant from then on. This manager serves no longer, and nothing runs in it but this. It takes
    // every ticket out of its queue, attaches to the memory served now as a participant does, and says them there: 1,000
    // to a call, every call launched at once. It is done when every call is answered or the last ticket has expired.
    //   not answered, and the same memory answers next     said again as they were: the memory keeps what it has
    //   not answered, and another memory answers next      said with "again": they may have been assigned where they went
    void leaves(const std::string& where) override {
        g_left.store(true, std::memory_order_seq_cst);
        for (int64_t n; (n = g_in.load(std::memory_order_seq_cst)) != 0;) g_in.wait(n, std::memory_order_seq_cst);
        struct Lot { std::string lines, sent_to; double exp = 0; uint64_t n = 0; std::atomic<int> how{0}; };   // how: 0 to say, 1 on its way, 2 answered, 3 not answered
        std::deque<Lot> lots; uint64_t total = 0; double last = 0;
        while (Ticket* t = g_unassigned.take()) {
            const Issue* is = t->leaving(); if (!is) continue;
            if (lots.empty() || lots.back().n == 1000) lots.emplace_back();
            Lot& l = lots.back(); ++l.n; ++total; l.exp = std::max(l.exp, is->exp); last = std::max(last, is->exp);
            l.lines += "\n{\"ticket\":" + Json::quote(t->id) + ",\"sha\":" + Json::quote(is->sha) + ",\"exp\":" + num(is->exp) + ",\"by\":" + Json::quote(is->who) + ",\"bn\":" + std::to_string(is->n) + "}";
        }
        said("this ticket manager leaves with " + std::to_string(total) + " ticket(s) nobody was assigned");
        const std::string who = "ticket-manager." + MEMORY;
        struct Client : ribbit::RamClient { std::string vendor_id() const override { return "worldshepherd"; } std::string api_path() const override { return API; } };
        std::string why, whys;
        for (uint64_t left = total; left && now_s() <= last;) {
            std::string at; { std::ifstream f(where); std::getline(f, at); }
            const size_t c = at.rfind(':');
            try {
                if (c == std::string::npos) throw frogram::Unreachable("no RAM is served now");
                Client m; m.connect(at.substr(0, c), atoi(at.c_str() + c + 1));
                const std::string memory = m.call("unassigned", "{\"who\":" + Json::quote(who) + "}")["memory"].s;
                std::atomic<int64_t> out{0};
                for (Lot& l : lots) {
                    if (l.how.load() == 2) continue;
                    if (l.exp < now_s()) { l.how.store(2); continue; }
                    const bool doubt = !l.sent_to.empty() && l.sent_to != memory;
                    if (!doubt) l.sent_to = memory;               // in doubt once, in doubt in every memory after
                    l.how.store(1); out.fetch_add(1);
                    m.session().call_async("POST", API + "?op=unassigned", "{\"who\":" + Json::quote(who) + (doubt ? ",\"again\":1}" : "}") + l.lines,
                        [&l, &out](int status, std::string, std::string err) { l.how.store(err.empty() && status == 200 ? 2 : 3); out.fetch_sub(1); out.notify_all(); });
                }
                for (int64_t n; (n = out.load()) != 0;) out.wait(n);
                why.clear();
            } catch (const std::exception& e) { why = e.what(); }
            left = 0; for (Lot& l : lots) if (l.how.load() != 2) left += l.n;
            if (!left) { said("this ticket manager said its unassigned tickets in the memory at " + at + ", and is done"); return; }
            if (why != whys) { whys = why; said(std::to_string(left) + " unassigned ticket(s) are not in another memory yet (" + (at.empty() ? "nobody serves the RAM" : at) + (why.empty() ? "" : ": " + why) + ")"); }
            std::this_thread::sleep_for(std::chrono::milliseconds(250));   // John, 3 Dec 2026: "If you get a failure, pause a quarter second and try again"
        }
        said("this ticket manager is done");
    }

    // the only cell a SARA writes itself: it is here
    std::string refuse_cell(uint64_t session, const std::string& s, const std::string& v, const std::string& i, const std::string& bag_text) const override {
        (void)bag_text;
        if (s == GRANTED) return "(ticketmanager, " + v + ", " + i + ") is written by the ticket when it is won; nobody else writes there";
        if (s == JOBS) return "(jobmanager, " + v + ", " + i + ") is written by the job when its value is there; nobody else writes there";
        if (s == PROVIDER) {                                      // [A_JOB_IS_ITS_VALUE_V1] an adapter's own tuple: what it has seen at the provider under a tag
            std::string no = owns(session, v);                    // v: the adapter; i: the tag. The jobs read it by their one held read
            if (no.empty()) {
                Json b; try { b = Json::parse(bag_text); } catch (const std::exception&) { }
                const bool complete = b.type == Json::Obj && (b["result"].type != Json::Null || b["result_sha256"].type != Json::Null);
                if (i.size() != 64 || b.type != Json::Obj || b["provider_id"].type != Json::Str || b["provider_id"].s.empty())
                    no = "(provider, " + v + ", <tag>) is what an adapter has seen at the provider under a job's tag: \"provider_id\", and for a complete run \"result\" (text) and \"result_sha256\"";
                else if (complete && (b["result"].type != Json::Str || !is_digest(b["result_sha256"]) || sha256_hex(b["result"].s) != b["result_sha256"].s))
                    no = "(provider, " + v + ", " + i + "): \"result_sha256\" is not the SHA-256 of \"result\"";
            }
            if (!no.empty()) said("refused (provider, " + v + ", " + i + ") from session " + std::to_string(session) + " at " + peer_of(session) + ": " + no);
            return no;
        }
        if (s == "sara") {                                        // [NO_THREAD_OF_A_SARA_WAITS_ON_ANOTHER_V1] (sara, <who>, read.<family>): how far
            const std::string no = owns(session, v);              // that SARA's own read of a family has got; only its session writes it
            if (!no.empty()) said("refused (sara, " + v + ", " + i + ") from session " + std::to_string(session) + " at " + peer_of(session) + ": " + no);
            return no;
        }
        if (s != SVC) return "";
        const std::string no = v == "sara" ? owns(session, i)
                             : v == "available" ? (i == "tickets" ? std::string("(worldshepherd, available, tickets) is the ticket manager's own: it says there that it has tickets") : owns(session, i))
                             : "(worldshepherd, " + v + ") is written by the ticket or the job; a SARA writes (worldshepherd, sara, <who>) and (worldshepherd, available, <who>) and calls issue and claim; a provider's adapter writes (provider, <who>, <tag>)";
        if (!no.empty()) said("refused (" + v + ", " + i + ") from session " + std::to_string(session) + " at " + peer_of(session) + ": " + no);
        return no;
    }
};

int main(int argc, char** argv) {
    std::vector<char*> a{argv[0]};
    for (int k = 1; k < argc; ++k) {
        if (!strcmp(argv[k], "--api") && k + 1 < argc) { API = argv[++k]; continue; }
        a.push_back(argv[k]);
    }
    WorldShepherdRam host;
    return host.run(int(a.size()), a.data());
}
