# The Communicator's RAM connection under the frame

Status: IN PROGRESS, 2026-11-28. Steps 1 and 2 of 6 are done and pushed. Read this before touching
`ribbit/cpp/src/ram_host.cpp`, `frogram.cpp`, `channel_frame.cpp` or Android's `RamSession.java` / `ChannelFrame.java`.

## The ruling

John, 28 Nov 2026 11:32 PT: "Why the hell isnt the communicator ram secured?" 11:33: "Fix it."

Until this work only a call's audio and video were under the frame (Role `mediahost`). Presence, chat text, the call
offers and the channel setting itself crossed the RAM connection (`comms-ram`, port 8800) plain.

## Why it was left plain, and what removed the reason

Each end reads the Role's setting from the Communicator's RAM. Sealing that connection meant an end needed the setting
to read the setting. The frame's v14 rules (core/channel_frame.py, 28 Nov 2026; C++ v7) remove that: a sender states
its number in the clear, a receiver advances the secret it holds until the key opens, and an end given no setting
runs what it learned until it reads the Role's own. An end needs only the secret to start.

## The design

- One Role for the whole Communicator: `mediahost`. One secret, one setting, one Security tab.
- The RAM connection is three sockets (request, RETURN, DATA). Each becomes a sealed byte stream: what the program
  writes to the socket is one frame message; what arrives is opened and handed to the program's reader as the bytes
  it expects. The RAM protocol (FNW1) above it does not change.
- It is opt-in in Ribbit's stock RAM host and client: a host whose subclass names no Role reads and writes as before.
  `comms-ram` names `mediahost`.
- A plain client against a sealed RAM is not taken: the host says NOT OPENED at once, sealed, with its number stated.
- The host needs the Role's setting to know it is sealed. It is the memory the setting lives in, so it reads its own
  tuple; with no setting written yet it runs unsealed, as a Role with no setting does everywhere.

## Steps

- [x] 1. C++ frame v7: the v14 rules. Oracle 35 of 35 against the Python frame; a real call across C++ and Python
      with nine switches, the memory moving, the memory going and coming back: pass. (0388532)
- [x] 2. A sealed byte stream over the Codec: `ribbit/cpp/include/sealed_stream.hpp`, `src/sealed_stream.cpp`. Its test,
      `ribbit/cpp/tests/test_sealed_stream.cpp`, 9 of 9: plain; an end that knows only the secret starting against a
      sealed one at 0, 3 and 100 steps; six changes of key, algorithm and protocol under traffic; a 3 MB piece; a socket
      the opener only writes; another secret.
- [ ] 3. Ribbit's RAM host and client use it when a Role is named; `comms-ram` names `mediahost`. The Windows app,
      `comms-media`, `comms-channel` and the Python window get it through the client.
- [ ] 4. Android: `ChannelFrame.java` to the v14 rules; `RamSession.java` over the sealed stream.
- [ ] 5. The Communicator's own secret (`<secrets>/mediahost`), set from the Security tab and the QR code, so it never
      writes `default` (the network's secret) again.
- [ ] 6. Tests: the C++ room and channel tests and the phone's seven steps with the RAM sealed; a phone-to-Windows
      call sealed end to end here. Then the zips and the node tarball.

## Step 3 as designed (read from the code 28 Nov 12:50 PT, not yet built)

What the code is:
- The client (`ribbit/cpp/src/frogram.cpp`, `Session::Session`) opens three sockets a session: `req_` (it only
  writes), `ret_` (HELLO "RETURN:<token>", it only reads), `dat_` (HELLO "DATA:<token>"). All its socket I/O goes
  through the file's `send_all(fd, ...)` and `recv_n(fd, ...)`; `Plane` (line ~1060) uses the same two.
- The host (`ribbit/cpp/src/ram_host.cpp`) has its own `send_all`/`recv_n` (lines 110, 111), one gathered `::recv`
  (line 125), and an HTTP front on the same port (line 1241, `serve_http`, lines 1213 to 1221).

How it goes under the frame:
1. A registry in the library, socket -> `sealed_stream::Stream`. `send_all`, `recv_n` and the gathered `recv` look
   the socket up; a socket with no stream reads and writes as before. A stream is made when the socket is dialled
   (client) or accepted (host) and removed when it is closed.
2. The client is told the Role for an API path by the program, once, at start (`comms-app`, `comms-media`,
   `comms-channel`, the Python window through `pyabi`): `/comms-api` -> `mediahost`. Each of the three sockets greets
   before its HELLO.
3. The host is told by its subclass: `virtual std::string channel_role() const` (default: none). `comms-ram` returns
   `mediahost`. A host with a Role takes no connection that does not greet, and refuses its HTTP front.
4. The Role's setting is held once a process and given to every stream of the Role, the ones open and the ones
   opened later. `comms::Channel` already holds it for the planes; it gives it here too.
5. The host has to hold the setting, or it cannot refuse a plain client. It reads it as every end does, with a
   `comms::Channel` of its own on a connection to itself. After the RAM starts empty there is no setting tuple until
   its owner or an end writes it again; until then the first socket that opens a sealed frame makes the WHOLE host
   sealed at what that client stated (what a stream learns is given to the registry), so a plain client is not let
   in behind a sealed one.

## Log

- 28 Nov 11:40 to 12:30 PT. Merged the protocol layer's branch into `communicator-keys-20261124` (ad23583) for the
  Python frame v14. Step 1 built and tested.
- 28 Nov 12:30 to 12:50 PT. Step 2 built and tested. The greeting (one round trip when a socket opens) is what lets an
  end that knows only the secret start: the RAM session's request socket is written by the client and never read by
  it, so without the greeting the host's NOT OPENED would sit unread and the session would never start. The HTTP front
  of the RAM host (GET/POST on the same port, used by fdfram) is NOT under the frame: step 3 has to refuse it for a
  host that names a Role.
- 28 Nov 12:50 PT. Stopped here at a checkpoint: steps 1 and 2 pushed, step 3 designed above. Nothing of step 3 is in
  the tree.

## The secret is stored encoded by its own node (ruled 28 Nov 2026 13:22 to 13:27 PT; BUILT in Python, C++ and Java)

John: "the item reads the value from sealed memory, but it is its own sealed memory, not somebody else. That will only
decode with the key it has and no other. It can then use that to advance." "nobody but the node needs to know the
encoded secret." "It is some random string or a guid or whatever."

Today a Role's secret file (`<secrets>/<Role>`, `/etc/frognet/channel_secrets`) is the raw bytes, and
`next_secret(secret, role, step)` needs nothing else. To build, in the Python, C++ and Java frames alike:
- Each node makes a random value of its own, once, and keeps it. No other machine has it or needs it.
- The node stores each Role's secret encoded with that value. Enrollment (the QR code, a file placed by the admin)
  hands the secret over once; the node encodes it on receipt.
- To advance, the node decodes what it stored, advances (the same computation on every node, so every node arrives at
  the same next secret), and stores the result encoded again. An absent end still catches up alone, up to 100 steps.
- An administrator who no longer wants a Role on a machine removes it from that machine. A key change is not for that.

Built 28 Nov 13:30 to 14:00 PT, on John's "Write it.": `core/channel_frame.py` v15 and `ribbit/cpp/src/channel_frame.cpp`
v8, the same bytes ([A_NODE_STORES_ITS_SECRETS_ENCODED_V1]):

    <secrets>/<Role>                  "FROGNET SECRET ENCODED 1 <step>\n" <12 bytes> <the secret, sealed: aes-256-gcm>
    <secrets>/../channel_node_value   the machine's random value, 64 hex characters, mode 600 (FROGNET_NODE_VALUE names another)
    the storing key                   the first 32 bytes of HMAC-SHA384(the node's value, "frognet secret store\n" <name> "\n" <step>)

A secret that arrives plain (placed by the admin, from the QR code, or left by an earlier build) is encoded where it
lies at its first read and its plain bytes are overwritten; the network's `default` secret too. A stored secret that
does not decode here says it was encoded on another machine. Checked: `core/test_secret_moves_forward_oracle.py` 38 of
38 (ten new checks); `ribbit/cpp/tests/test_channel_frame_oracle.py` 35 of 35, where the Python and the C++ frame move
and read the same encoded files; the Communicator's test_channel, a call across C++ and Python with nine switches and
the memory moving: pass. NOT done: Android's `ChannelFrame.java` (the phone still stores its secrets plain in the
app's private directory); the Windows path compiles only under MSVC with OpenSSL and was not compiled here; the
simulator's full gate has not been run on this.

## 28 Nov 2026, later: the phone's frame

`core/ChannelFrame.java` is `channel-frame-java-v2-20261128a`: the v14 rules (a switch states the sender's number, the
secret is advanced up to 100 steps, an end with no setting learns it, NOT OPENED once for each stated number) and the
encoded store (`files/channel_node_value`). Import secret goes through the same store. The phone's frame test has the
start-with-only-the-secret check at 0, 3, 100 and 101 steps in all three pairings (Java/C++, C++/Java, Java/Java).
Found on the way and fixed in the C++ frame (v8b): an unsealed message into a sealed end was asked for again every time
it came, so two ends whose settings differed went round until the late one arrived. Step 4's `RamSession` wiring is
not built; it waits on step 3.
