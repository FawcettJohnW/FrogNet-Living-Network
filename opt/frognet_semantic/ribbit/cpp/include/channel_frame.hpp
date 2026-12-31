// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
//
// channel_frame.hpp -- [THE_FRAME_IS_A_LIBRARY_V1] the protocol layer's frame, for any permanently open connection.
//
// John, 2026-11-24: "the communicator can use the keys and Cypher and encode the video and audio across the wire.
// They would be able to switch protocols and etc. Without interrupting video." "Make it a library kind of thing so it
// can apply to anything."
//
// This is core/channel_frame.py's frame (build channel-frame-v14), byte for byte, with no socket in it. A Codec is
// one end of one connection. The program that owns the connection hands it a message and gets back the bytes to put
// on the connection; it hands it the bytes that arrived and gets back the messages. So it goes under a program that
// already has its own way of writing a socket (the Communicator's Plane, which sheds and aborts frames), as well as
// under one that has none. The same bytes cross a connection whose other end is core/channel_frame.py's Link.
//
//     on the connection   <length> <packet ID> <the data, sealed under the Role's current key, or not sealed>
//     the data, opened    <the protocol's word, 4 bytes> <what that protocol's driver packed>
//
//   * A Role's SETTING says its protocol (driver), the number its key is computed from (0: not sealed) and the
//     algorithm. The program gives the Codec the setting it holds, and gives it again whenever its held read on the
//     setting fires (setting()). The Codec holds no read and asks nobody.
//   * [A_KEY_IS_ONE_CONNECTIONS_V1] (v18, 30 Dec 2026) The KEY is computed, never stored and never sent, and it is one
//     connection's in one direction. Each end begins a connection with its OPENING, 32 random bytes of its own, once
//     and in the clear. The key is computed from the Role's secret at its step, the Role's name, the two openings and
//     which end is sending (connection_key). What somebody records on one connection opens nothing on another, nor
//     sent back at the end it came from. Until v18 the key was the Role's secret and name alone, the same on every
//     connection and both ways. Nothing sealed is written before the far end's opening has been read: pack()
//     returns false until then, and next() gives this end's own opening first.
//   * A SWITCH travels in the stream: the sender's next unit after its setting changed begins with the call (SWP or
//     SWE), sealed the old way, and everything after it is the new way. Nothing is closed or opened for it.
//   * [NO_ACK_NO_RESEND_V1] (v15, 2 Dec 2026) Nothing is acknowledged, kept or sent again. John: "Send does not need an ack
//     and it is not retried. It is a tcp socket and is guaranteed in order delivery." A plain message for a sealed Role
//     is not taken and nothing is said back to its sender ("That is a hacker trying to break in").
//   * v14, 28 Nov 2026, as core/channel_frame.py v14 ([A_SWITCH_STATES_THE_SENDERS_NUMBER_V1],
//     [THE_SECRET_IS_ADVANCED_UNTIL_ITS_KEY_OPENS_V1], [NOT_OPENED_IS_SAID_AT_ONCE_WHEN_NOTHING_OPENS_V1],
//     [AN_END_THAT_HAS_JUST_STARTED_LEARNS_THE_NUMBER_V1]): a sender states its number in the clear at every switch of
//     encryption, not only when it names its sequence. A receiver computes the key from that number and the secret it
//     holds, advancing the secret a step at a time in memory and trying each registered algorithm, until a frame
//     opens (MAX_STEPS_AHEAD; past it, it says the secret must be taken again from the FrogNet QR code). A receiver
//     that can open nothing says NOT OPENED at once, one time for each number stated. An end the program has given
//     no setting for a Role runs what it learned that way until the program gives it one: so a connection whose
//     far end is sealed can be started by an end that knows only the secret, and the Role's setting can be read
//     through the sealed connection itself. John: "all we have to do is advance the existing secret until it has a
//     key that matches the current one, and we're done." "Reset means using the qr code again."
//   * One rule here is not in core/channel_frame.py: when the setting this end holds for a Role is sealed, an
//     unsealed MESSAGE for it is not taken (it goes back for a retry the same way). There, a sender that names its
//     sequence unsealed has its unsealed messages taken whatever the receiver's setting says.
//
// Threads. One thread writes a connection and one reads it; they may be different threads. pack(), next() and undo()
// are the writer's. feed() is the reader's. setting() is anyone's. Nothing here locks a socket: the only guarded
// things are this end's copy of the settings and the list of what the reader hands the writer, inside one process.
//
// Needs only the machine's libcrypto (OpenSSL), as core/channel_protection.py does.
#pragma once
#include <atomic>
#include <cstdint>
#include <deque>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

namespace channel_frame {

constexpr const char* BUILD = "channel-frame-cpp-v18-20261230a (the frame of channel-frame-v22-20261230a) [A_KEY_IS_ONE_CONNECTIONS_V1] [A_SWITCH_IS_COMPLETED_WHERE_IT_IS_READ_V1] [NO_ACK_NO_RESEND_V1]";
using Bytes = std::vector<uint8_t>;

// The connection cannot go on (core/transport_driver.py's ConnectionGone): the reason is what().
struct Gone : std::runtime_error { using std::runtime_error::runtime_error; };
// This machine cannot make the key or the check: no secret, no FNID, an algorithm it has not registered.
struct DoesNotOpen : Gone { using Gone::Gone; };

constexpr const char* DEFAULT_PROTECTION = "aes-256-gcm";
constexpr const char* DEFAULT_SECRETS = "/etc/frognet/channel_secrets";
constexpr size_t MAX_FRAME = size_t(64) << 20;
constexpr int STREAMS = 256;
constexpr size_t TAG = 16;
constexpr int MAX_STEPS_AHEAD = 100;   // John, 28 Nov 2026: "If we go too many generations (100?), it fails and must be reset by hand"

struct Setting {
    std::string driver = "tcp";                    // the protocol: a registered driver's name
    uint64_t number = 0;                           // 0: not sealed
    std::string protection = DEFAULT_PROTECTION;   // the algorithm
    long step = -1;                                // the step of the Role's own secret; -1: the setting names none
};

struct Message {
    std::string role;
    int sequence = 0;
    uint64_t counter = 0;
    bool reply = false;
    Bytes data;
};

// ---- the secret, the key, the check: the computations of core/channel_frame.py and core/channel_setting.py
struct Secret { Bytes value; long step = 0; bool own = false; };
Secret read_secret(const std::string& role, const std::string& dir);                      // the file, as it is
Secret secret_at(const std::string& role, long step, const std::string& dir);             // in memory; step -1: as the file is
Bytes next_secret(const Bytes& secret, const std::string& role, long step);
bool keep_secret(const std::string& role, const Bytes& secret, long step, const std::string& dir);   // moves the file forward
Bytes key_for(const Bytes& secret, const std::string& role);                              // v16: the Role's own key at that step, from its secret and its name. Nothing is sealed under it: connection_key is made from it
Bytes connection_key(const Bytes& role_key, const Bytes& opener, const Bytes& answerer, bool from_opener);   // v18: what a frame is sealed under
std::vector<std::string> roles_held(const std::string& dir);                             // the Roles this machine holds a secret for
std::string secret_fingerprint(const Bytes& secret);
// The text a setting's check is made over: the Role's name, then each other field as name=value, sorted by name.
// `fields` holds every field of the setting but "check" and "ts", each value as Python prints it (true/false for a
// boolean). check_of is HMAC-SHA384 of it keyed with the Role's secret, 96 hex characters.
std::string check_text(const std::string& role, const std::map<std::string, std::string>& fields);
std::string check_of(const Bytes& secret, const std::string& role, const std::map<std::string, std::string>& fields);
std::string fnid_here();                                                                   // /etc/fnid (FROGNET_GUID_FILE)

// A setting as a program read it from its tuple, taken or ignored ([A_SETTING_PROVES_ITSELF_V1],
// [A_ROLES_OWN_SECRET_MOVES_FORWARD_V1]; core/channel_setting.py _proved). `fields` is every field of the tuple's
// JSON, "check" included, each value as text. A machine that holds the Role's secret takes the setting only if its
// check verifies under the secret at the setting's step, and then moves its own file to that step. A machine with no
// secret for the Role has nothing to verify with: it takes the setting and cannot open the Role's sealed frames.
struct Taken { bool taken = false; bool moved = false; std::string why, fingerprint; Setting setting; };
Taken take_setting(const std::string& role, const std::map<std::string, std::string>& fields, const std::string& dir);

// ---- the algorithms (core/channel_protection.py): name -> seal, open. open returns false when it does not open.
using SealFn = std::function<Bytes(const Bytes& key, const uint8_t nonce[12], const uint8_t aad[8], const uint8_t* p, size_t n)>;
using OpenFn = std::function<bool(const Bytes& key, const uint8_t nonce[12], const uint8_t aad[8], const uint8_t* p, size_t n, Bytes& out)>;
void register_protection(const std::string& name, SealFn seal, OpenFn open);
bool protection_known(const std::string& name);

// ---- the protocols under the frame: the word a setting names -> its 4-byte word, pack, unpack.
// `state` is the protocol's own, for one Role in one direction of one connection: empty at the start and after a switch.
using DriverState = std::map<std::string, Bytes>;
using PackFn = std::function<Bytes(DriverState& state, uint64_t packet_id, const Bytes& message)>;
using UnpackFn = std::function<Bytes(DriverState& state, uint64_t packet_id, const uint8_t* p, size_t n)>;
void register_driver(const std::string& name, const char word[4], PackFn pack, UnpackFn unpack);   // tcp, chorus, openqasm are there
bool driver_known(const std::string& name);

struct Counts {            // what this end has put on and taken off the connection, and its calls [sent, received]
    uint64_t sent = 0, received = 0, not_opened = 0, sent_again = 0;
    uint64_t protocol[2] = {0, 0}, encryption[2] = {0, 0}, not_opened_calls[2] = {0, 0}, again[2] = {0, 0}, received_calls[2] = {0, 0};
};

class Codec {
public:
    using Say = std::function<void(const std::string&)>;
    // opener: true at the end that opened the connection (it gives each Role its sequence). fnid: this node's FNID
    // ("" reads /etc/fnid when a sealed Role first needs it). secrets: the directory of the Roles' secrets.
    // far: the other end's name, for what is said.
    Codec(bool opener, std::string far, std::string fnid = "", std::string secrets = DEFAULT_SECRETS, Say say = nullptr);

    // Anyone: the setting this process holds for a Role (nullopt: it holds none). Called when it first has one and
    // whenever its held read on the setting fires. The switch goes into the stream at the writer's next unit.
    void setting(const std::string& role, std::optional<Setting> s);
    // Called (by whoever hands it, never under a lock of this Codec's) each time something is handed to the writer: a
    // setting changed, or the reader read something that makes this end owe the far end a call. A program whose
    // writer waits when it has nothing to send wakes it here, so a switch goes into the stream though nothing else is.
    void when_owing(std::function<void()> wake) { wake_ = std::move(wake); }

    // The writer. Each returns one unit: bytes to put on the connection, whole and in order.
    //   pack()   one message for a Role, behind whatever calls this end owes (a switch). false, and no unit: the Role is
    //            sealed and the far end's opening has not been read yet (opened()); take next(), feed() what arrives,
    //            then pack.
    //   next()   what this end owes the far end without being asked: its opening (the first thing on a connection), a
    //            switch, HERE.
    //            false: nothing. A program that is not sending calls this after feed(), so its calls still go.
    //   undo()   the unit last returned did NOT go on the connection (none of it): this end is as it was before it.
    bool pack(const std::string& role, const Bytes& message, Bytes& unit);
    bool pack_reply(const std::string& role, int sequence, uint64_t counter, const Bytes& message, Bytes& unit);
    // A message this end sends of its own accord on a sequence the far end has already named
    // ([THE_FIRE_RIDES_THE_HOLDERS_CONNECTION_V1], core/channel_frame.py's submit_on).
    bool pack_on(const std::string& role, int sequence, const Bytes& message, Bytes& unit);
    // The writer's: the sequence and counter of the last message pack(), pack_on() or pack_reply() packed.
    void last(int& sequence, uint64_t& counter) const { sequence = last_sequence_; counter = last_counter_; }
    // The reader's: why this connection cannot go on, or empty. Set by a frame that feed() took; what this end owes
    // because of it (HERE) is still to be written, so the program lets its writer write before it ends the connection.
    const std::string& ended() const { return ended_; }
    // Any thread's: the sequences the far end has named on this connection, {its number: the Role it is for}.
    std::map<int, std::string> named();
    // Any thread's: the far end's opening has been read, so a sealed Role can be sent ([A_KEY_IS_ONE_CONNECTIONS_V1]).
    // when_owing()'s wake is called when it is.
    bool opened() const { return far_open_.load(std::memory_order_acquire); }
    // Any thread's: what frames have proved for Roles since the last call ([AN_END_THAT_IS_BEHIND_TAKES_WHAT_IT_LEARNED_V1]),
    // for the program to give to its other connections. Each is given once.
    std::vector<std::pair<std::string, Setting>> take_learned();
    bool next(Bytes& unit);
    void undo();

    // The reader: bytes as they arrived, in order, in any pieces. Messages are added to `out` in the order opened.
    void feed(const uint8_t* p, size_t n, std::vector<Message>& out);

    // What a frame of the Role proved here that the program's setting does not say: the Role is sealed, at this step
    // and with this cipher (nullopt: nothing beyond the program's setting). A program that opens connection after
    // connection keeps it, and gives it to the next one as the Role's setting.
    std::optional<Setting> proved(const std::string& role);
    bool can_send(const std::string& role);           // the writer's: this end opened the connection, or the far end has named the Role's sequence
    std::map<std::string, std::string> running();     // Role -> "driver=.. number=.. protection=.. sealed=.." (the writer's)
    Counts counts() const;
    std::string far() const { return far_; }

private:
    struct Side {
        std::string role, protection = DEFAULT_PROTECTION;
        std::string word;                           // 4 bytes, or empty
        uint64_t number = 0, count = 0;
        bool sealed = false, named = false;
        bool unsure = false;                        // receiving: a switch of encryption was read
        long step = -1;                             // the step of the Role's secret this side's key was computed at
        Bytes key;
        Bytes secret;                               // [A_SWITCH_IS_COMPLETED_WHERE_IT_IS_READ_V1] that secret, in memory: a receiving side moves it forward at a switch
        DriverState state;
        bool plain_before = false;                  // receiving: this side carried plain while the Role was not sealed here, and its sender's switch has not been read
        uint64_t plain_refused = 0;                 // receiving: plain messages for this sealed Role that were not taken
    };
    struct Item { int kind; int stream; uint64_t n; std::string role; };   // what the reader (or anyone) hands the writer
    struct Out {                                    // everything the writer changes: copied whole for undo()
        std::map<int, Side> side;
        std::map<std::string, int> stream;          // a Role's sequence
        std::map<int, uint64_t> count;
        std::deque<Item> owed;
        int last = -1;
        bool opening_sent = false;                  // this end's opening is on the connection
        Counts counts;
    };
    struct NotYet {};                               // a sealed Role, and the far end's opening is not here
    Bytes key_of(const Bytes& secret, const std::string& role, bool sending) const;
    void opening_into(Bytes& unit);

    std::optional<Setting> setting_of(const std::string& role);
    void hand(Item i);
    void take_handed();
    void id_out(Bytes& inner, uint64_t pid);
    void put(Bytes& unit, Side& s, uint64_t pid, const Bytes& data);
    void key_now(Side& s, const std::optional<Setting>& held);
    std::pair<int, Side*> out_side(Bytes& unit, const std::string& role, int stream);
    void call(Bytes& unit, int stream, Side& s, const Bytes& data);
    void message(Bytes& unit, Side& s, uint64_t pid, const Bytes& m);
    void catch_up(Bytes& unit, int stream, Side& s);
    bool one(Bytes& unit, const std::string& role, int stream, uint64_t counter, bool reply, const Bytes& m);
    bool owed_into(Bytes& unit);
    void say(const std::string& text) const { if (say_) say_(text); }
    // the reader's
    bool take(Bytes& body);
    void frame(const Bytes& body, std::vector<Message>& out);
    bool try_open(const Bytes& key, const std::string& protection, const Bytes& body, Bytes& inner);
    bool search(const std::string& role, const Bytes& body, Bytes& inner, Side& found, int& ahead, const std::atomic<bool>* opened = nullptr, int first_step = 0, int last_step = MAX_STEPS_AHEAD);
    bool search_every_role(const std::vector<std::string>& roles, const Bytes& body, Bytes& inner, Side& found, int& ahead, std::string& role);
    void learn(const std::string& role, const Side& f, int ahead);
    void found(const std::string& role, Side* side, const Side& f, int ahead);

    const bool opener_;
    const std::string far_, secrets_;
    std::string fnid_;
    Say say_;
    std::function<void()> wake_;
    std::mutex guard_;                              // this end's settings and what is handed to the writer; nothing else
    std::map<std::string, std::optional<Setting>> settings_;
    std::map<std::string, Setting> learned_;        // [AN_END_THAT_HAS_JUST_STARTED_LEARNS_THE_NUMBER_V1] a Role the program holds no setting for
    std::deque<Item> handed_;
    Out o_, before_;
    bool can_undo_ = false;
    Bytes ours_, theirs_;                           // the two ends' openings; theirs_ is written once, before far_open_
    std::atomic<bool> far_open_{false};
    uint8_t nonce_head_[8];
    uint32_t nonce_n_ = 0;
    // the reader's
    std::map<int, Side> in_;
    std::map<int, uint64_t> count_in_;
    int last_in_ = -1;
    int opened_last_ = -1;                          // the receiving sequence whose key opened the last sealed frame: tried first
    uint8_t nonce_in_head_[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    uint32_t nonce_in_n_ = 0;
    bool nonce_in_set_ = false;
    Bytes pending_;                                 // the writer's: produced while it looked, sent first in the next unit
    std::string ended_;                             // why this connection is ended, once the HERE calls owed have gone
    Bytes buf_;
    size_t at_ = 0;
    uint64_t here_in_ = 0;                          // HERE calls read on this connection
    int last_sequence_ = -1;
    uint64_t last_counter_ = 0;
    std::map<int, std::string> named_in_;           // under guard_
    std::vector<std::pair<std::string, Setting>> learned_news_;   // under guard_
    uint64_t received_ = 0, rejected_ = 0, protocol_in_ = 0, encryption_in_ = 0;
    bool retired_said_ = false;                     // a call of the frame before v18 was read from an end on an earlier build, and said
};

}  // namespace channel_frame
