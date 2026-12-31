# The channel's keys: what each is made from, where it is, and how long it lasts

30 December 2026 · frame `channel-frame-v22`, library `channel-frame-cpp-v18`, the phone's `channel-frame-java-v3`

This is the whole key schedule of a Role's sealed channel, in the order a key is made. Every line names the code that does
it. `HMAC` is HMAC-SHA384. `[:32]` is its first 32 bytes.

| | What it is | How it is made | Where it is | How long it lasts |
|---|---|---|---|---|
| 1 | The phrase | Its people choose it; 8 characters or more | Nowhere | It is typed and not kept |
| 2 | The Role's secret, generation 0 | PBKDF2-HMAC-SHA256(phrase, `"frognet role secret\n"` + Role, 600,000 rounds), 32 bytes. Or 32 random bytes, made on one machine | On each machine that carries the Role | Until the first key change |
| 3 | The Role's secret, generation n | HMAC(generation n-1, `"next\n"` + Role + `"\n"` + n) | The same place. The generation before it is erased | Until the next key change |
| 4 | The Role's own key | HMAC(the secret, `"frognet channel key\n"` + Role)[:32] | In memory, while a key is being made from it. Nothing is sealed under it | |
| 5 | An opening | 32 random bytes from each end, one pair for a connection | On the connection, in the clear, once: the first thing each end sends | The connection |
| 6 | The key a frame is sealed under | HMAC(the Role's own key, `"frognet connection key\n"` + the opener's opening + the other's + `"opener"` or `"answerer"`)[:32] | In memory at the two ends | One connection, one direction, one generation |

1 and 2: `core/channel_admin.py` `secret_of_phrase`, `cmd_secret`. 3: `core/channel_frame.py` `next_secret`. 4: `key_for`.
6: `connection_key`. The C++ and Java functions have the same names and give the same bytes.

## What crosses the network

The two openings. No phrase, no secret, no key, no generation number and no machine's name crosses. An opening is random,
is used once, and says nothing about a key to anybody who does not hold the Role's secret.

One pair of openings serves every Role on the connection. Each Role makes its own key from its own secret and that pair. A
key change moves the secret forward and keeps the pair.

Neither end asks the other for anything. Each sends its opening when the connection opens and reads the other's; nothing
sealed is written until the other's is here. That is the time for one message to cross, once for a connection that is held
open. No choice is offered and none is agreed.

## A sealed frame

    <length> <1> <nonce, 12 bytes> <sealed: which message it is, the protocol's word, the message; tag, 16 bytes>

The nonce is 8 random bytes drawn for the connection and a count of its frames. It is on the wire because an end may take
back a unit it has part-written (a video frame dropped on a slow path): the count moves on, and the two ends stay together
without either assuming the other's count. The cipher is the Role's: AES-256-GCM or ChaCha20-Poly1305, or one the site
registers.

## What each part stops

| Somebody who | gets | because |
|---|---|---|
| records a connection | each frame's length and the nonce | everything else is inside the seal |
| plays the recording into a new connection | nothing taken | the end he plays it to has its own opening, so its key is another |
| sends an end's own frames back to it | nothing taken | the two directions have different keys |
| puts a frame on its own connection a second time | nothing taken, and the connection ends | the count has passed it |
| takes one Role's secret today | that Role from now until its phrase is changed; nothing from before its last key change; no other Role | the secret moves one way, and each Role has its own |
| takes a machine's stored secret file | nothing | it is encoded with that machine's own random value |

Tests: `core/test_a_recording_opens_nothing.py` (Python, the library, and fdf's client),
`core/test_channel_frame_oracle.py`, `core/test_what_a_listener_sees.py`, `core/test_secret_moves_forward_oracle.py`,
`ribbit/cpp/tests/`, and for the phone `opt/fdf/src/frognet-android/communicator-test/test_android_frame.py`.

## What rests on the phrase

A phrase can be guessed by somebody who has a recording and the time. 600,000 rounds make each guess cost; the length of the
phrase does the rest. A Role that needs more than a phrase uses a random secret, moved to its other machines by the FrogNet
secret line or its QR code.

The administrator's signing key is also computed from what a person types: PBKDF2-HMAC-SHA256 of the password, 200,000
rounds, then the P-256 pair (`fdf-app` `admin_key`, `core/admin_signature.py`). Every member holds the public half, so a
member can try passwords against it on its own machine. The administrator's password is to be as long as that asks for.

## How it came to be this

| When | What went into the key | Why it changed |
|---|---|---|
| v11, 21 November 2026 | the Role's secret, the sender's FNID, the Role's name, a number the administrator sets | |
| v16, 29 November | the Role's secret and name | The FNID and the number crossed in the clear. They were taken off the wire, and out of the key with them. The key was then one key for every connection, every machine and both directions, and a recording could be played into a new connection. |
| v22, 30 December | the Role's secret and name, an opening from each end, and which end is sending | A key for each connection and each direction, with nothing on the wire that names a machine |

An end on v21 or earlier ends the connection when it is given an opening, and says why. Every machine of a network moves to
v22 together.
