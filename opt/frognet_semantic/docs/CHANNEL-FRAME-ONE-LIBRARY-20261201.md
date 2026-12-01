# One frame, in the C++ library, for the daemon, Windows and Android

1 December 2026. Branch `communicator-ram-sealed-wip-20261129`. This file is the state of that work and the order of
what is left. It stands on its own: read it before touching the frame.

## The rulings (John, 30 November and 1 December 2026)

- The packet ID stays inside the seal (frame v16). "It takes security up one more level."
- A frame that no key in use opens: "Just hand the whole thing over to multiple threads. Only one will work."
  "Each thread tries its current key, then advances through 100 iterations. It doesn't have to reset the current key
  to do that. If it hits, it does the advance." "The winning thread sets the tuples." "And they all run in parallel."
- "Key progression requires a valid key." "Advance the current secret. Not hunt around for another matching role."
  The walk of up to 100 steps exists only for a machine that missed a key change (ruling of 28 November).
- "Add an explicit thread yield at the end of each iteration. That lets cores run." (1 December, of a Role's walk.)
- "It would be faster and more stable if the daemon python code called the C++ library."
- "Crypto is also more secure in c++."
- "Having one library gets rid of that kind of drift."
- "The windows and android code should use the c++ library too. One code base insofar as it is possible."
- A full conversion of the proxy and daemon to C++ was considered and not chosen. The frame moves first, one path at
  a time, each proved in the simulator against the Python it replaces.

## Where the three frames stand

| Frame | File | Lines | Version | Used by |
|---|---|---|---|---|
| Python | `core/channel_frame.py` | 1,150 | v16 (`channel-frame-v16-20261129a`) | the daemon and proxy, through `core/channel_carrier.py` |
| C++ | `ribbit/cpp/src/channel_frame.cpp` | about 1,150 | v16 (`channel-frame-cpp-v10-20261201c`) | the Windows Communicator (its vendored copy), the Communicator's Python planes |
| Java | `opt/fdf/src/frognet-android/app/.../core/ChannelFrame.java` | 1,163 | v14/v15 (`channel-frame-java-v2-20261128a`) | the Android Communicator. It does not speak v16. |

There is also a second copy of the C++ library in `ribbit/examples/communicator/third_party/ribbit/cpp`. It is kept
byte for byte the same as `ribbit/cpp` and should become one copy (`-DRIBBIT_ROOT` already allows it).

## Done on 1 December

1. **The C++ codec caught up with the Python frame.** The Python frame gained
   `[A_REJECTED_MESSAGE_IS_SEALED_AND_SENT_AGAIN_V1]` on 29 November at 18:37, after the codec was written: a message
   rejected as plain is sealed and sent again on the same connection (calls AGAIN and RECEIVED, kept messages). The
   codec now has it. `tests/test_channel_frame_oracle.py` (C++ against Python on sockets): 12 of 12.
   `tests/test_sealed_stream.cpp`: 11 of 11.
2. **The key search in the codec** (`[EVERY_ROLES_KEYS_ARE_TRIED_AT_ONCE_V1]`, `Codec::search_every_role`). Every
   Role's current key is tried first on the thread that took the frame. When none opens it, each Role's walk of 100
   steps goes to a thread of its own, all at once; the thread that opens the frame records the Role's setting and the
   others stop at their next step. A walk gives its core up after each step, so with more Roles than cores every
   walk moves a step at a time. The threads come from a pool that starts one when there is work and none waiting,
   and ends one that has waited a minute.
3. **Measured.** `tests/measure_frame_cpp_against_python.py`; results in `docs/results-v16-20261201/`.

### The measurements (2 cores; C++ called from Python through `channel_codec.py`, as a daemon would call it)

Milliseconds to find the Role of the first sealed frame of a new sequence and take its 64-byte message:

| Roles held | The frame's Role is | Steps ahead | Python frame | C++ v10a, a thread a Role from the first try | C++ v10b, current keys first | C++ v10c, and a yield after each step |
|---|---|---|---|---|---|---|
| 8 | first in the list | 0 | 0.58 | 0.32 | 0.04 | 0.04 |
| 8 | first in the list | 5 | 0.75 | 0.33 | 0.42 | 0.39 |
| 8 | last in the list | 0 | 20.24 | 3.99 | 0.14 | 0.14 |
| 8 | last in the list | 5 | 20.57 | 4.01 | 4.05 | 0.75 |
| 8 | not held here | 0 | 28.57 | 4.76 | 5.74 | 5.84 |
| 32 | first in the list | 0 | 0.50 | 0.57 | 0.05 | 0.06 |
| 32 | first in the list | 5 | 0.76 | 0.52 | 1.27 | 2.06 |
| 32 | last in the list | 0 | 86.65 | 17.37 | 0.48 | 0.57 |
| 32 | last in the list | 5 | 85.91 | 19.73 | 16.58 | 2.29 |
| 32 | not held here | 0 | 91.51 | 22.43 | 18.54 | 20.78 |

(The Python column is from the v10b run; it was measured again in each run and moves by a few per cent.)

With a thread a Role from the first try, the wrong Roles' walks held both cores before the right Role's thread ran,
about half a millisecond for each Role held. Trying every current key first removes that. The yield after each step
takes a machine 5 steps behind among 32 Roles from 16.58 ms to 2.29 ms. "Not held here" has to finish every walk and
is limited by the number of cores. The rows "5 steps ahead" and "not held here" happen only when a machine missed a
key change.

In Python a thread a Role was slower than one thread (the interpreter runs one thread at a time):
`docs/results-v16-20261201/measure-python-three-ways-20261130.txt`. That change was not committed.

Sealing and sending at one end, opening and taking at the other, over a socket pair:

| Cipher | Bytes | Python msg/s | Python MB/s | C++ msg/s | C++ MB/s | C++ is |
|---|---|---|---|---|---|---|
| aes-256-gcm | 64 | 6,414 | 0.4 | 14,331 | 0.9 | 2.2x |
| aes-256-gcm | 1,200 | 5,759 | 6.9 | 11,423 | 13.7 | 2.0x |
| aes-256-gcm | 16,384 | 4,762 | 78.0 | 9,364 | 153.4 | 2.0x |
| chacha20-poly1305 | 64 | 5,649 | 0.4 | 12,010 | 0.8 | 2.1x |
| chacha20-poly1305 | 1,200 | 4,892 | 5.9 | 9,270 | 11.1 | 1.9x |
| chacha20-poly1305 | 16,384 | 4,124 | 67.6 | 9,486 | 155.4 | 2.3x |

These are on one machine with the caller in Python. They are not yet a run of the daemon in the simulator.

## Left to do, in this order

1. **The daemon on the codec.** `core/channel_carrier.py` builds `F.Link` in four places and uses these members of it:
   `submit`, `submit_on`, `submit_reply`, `named_to_this_end`, `setting_changed`, `running`, `pump`, `close`, and the
   attributes `_deliver`, `on_broken`, `on_sent`, `on_running`, `far`, `sock`, `received`, `wire_failed`, `gone`,
   `_in`, `_answered`. The connection is a socket or a pipe (chorus, openqasm). The replacement is a Link with the same
   members that keeps the socket or pipe and the one writer in Python and gives every byte to the codec.
   Two things the codec does not hand to Python today and the daemon needs:
   - what a frame proved for a Role (`channel_setting.learned`), so the process's other connections run it. The codec
     keeps it for its own connection only. It needs one call in `channel_frame_c.cpp` that returns it.
   - the Role's setting, pushed into the codec with `cf_setting` whenever the held read fires (`setting_changed`).
   `core/channel_setting.py`, `channel_admin.py`, `channel_test.py`, `channel_chat.py`, `chorus.py` and `openqasm.py`
   also import the Python frame, for the secret store, the key tag, the setting's check and the protocol registry.
   The library has `cf_secret`, `cf_key_tag`, `cf_check_of` and `cf_take_setting` for those.
   Proof: every step of `simulation/roles_exercise_tier.py` (the channel test is 92 checks), then the wire tiers.
   Then `core/channel_frame.py` is deleted, and the cross test with it.
2. **Keys and secrets wiped in the codec.** They are in ordinary vectors today: no wipe after use, no lock against
   swap, no constant-time compare. Its own step with its own test.
3. **Windows.** The Communicator links `ribbit/cpp` from the tree and the vendored copy is deleted.
4. **Android.** `libchannel_frame` built for arm64-v8a, armeabi-v7a and x86_64 with libcrypto, called through JNI;
   `ChannelFrame.java` deleted. The app already loads native libraries (`libfdftun.so`).
5. **The RAM host's data path**, where a measurement says Python is the limit. `ram_host.cpp` and `ram_client.cpp`
   are in the library.
