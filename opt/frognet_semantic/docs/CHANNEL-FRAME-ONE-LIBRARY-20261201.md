# One frame, in the C++ library, for the daemon, Windows and Android

1 December 2026. Branch `worldshepherd-ribbit-20261124`, where this work and the WorldShepherd work converge (John, 1 December:
"We are converging on the WorldShepherd branch. Use that from now on"). It was begun on
`communicator-ram-sealed-wip-20261129`, which this branch has merged up to `52e37b14`; nothing more goes there. This file is the state of that work and the order of
what is left. It stands on its own: read it before touching the frame.

## The rulings (John, 30 November and 1 December 2026)

- The packet ID stays inside the seal (frame v16). "It takes security up one more level."
- A frame that no key in use opens: "Just hand the whole thing over to multiple threads. Only one will work."
  "Each thread tries its current key, then advances through 100 iterations. It doesn't have to reset the current key
  to do that. If it hits, it does the advance." "The winning thread sets the tuples." "And they all run in parallel."
- "Key progression requires a valid key." "Advance the current secret. Not hunt around for another matching role."
  The walk of up to 100 steps exists only for a machine that missed a key change (ruling of 28 November).
- "Add an explicit thread yield at the end of each iteration. That lets cores run." (1 December, of a Role's walk.)
- "Look for any other opportunities for explicit thread management like that. We do not dominate cores any more than
  we do the wire." (1 December.)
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

## The daemon and proxy on the library (1 December)

`core/channel_carrier.py` builds `core/channel_frame_lib.Link` where it built `core/channel_frame.Link`
(`[THE_DAEMON_CALLS_THE_FRAME_LIBRARY_V1]`, carrier build `channel-carrier-v10-20261201a`, library
`channel-frame-cpp-v11-20261201e`, since v12). Python keeps the socket or the wire session's pipe, the one thread that writes and
the one that reads. Every byte goes through the library. The library gained four calls for it: `pack_on` (a message
on a sequence the far end named), `last` (the packet ID of the message just packed), `named`, and `take_learned` (what
a frame proved for a Role, for the process's other connections).

`[THE_SECRET_IS_AT_THE_LATER_STEP_V1]` came out of the first simulator run. A node has one secret file and each process
is told of a new setting by its own held read, so for a moment the file is a step past the setting a connection was
given. The library read the secret at the setting's step and could not go back: 3 of 418 round trips ended at a key
change (89 of 92). It now starts from the later of the two steps. The Python frame did not meet this because the
process kept the secret in memory beside its setting.

| Run on the same 2-core machine | Channel test | Round trips | Slowest |
|---|---|---|---|
| Python frame | 92 of 92 | 406, 0 failed | 591 ms |
| The library, first run | 89 of 92 | 418, 3 failed | 401 ms |
| The library, with the later-step rule | 92 of 92 | 406, 0 failed | 447 ms |

`[A_HERE_ENDS_THE_CONNECTION_AT_BOTH_ENDS_V1]` came out of the full gate (library `channel-frame-cpp-v12-20261201f`).
With machines told only `auto`, a framed connection rides a wire session's pipe. In 2 of 22 runs of
`roles_exercise_tier.py --run 1 --told auto`, New-York-1 named a Role's sequence under the step its secret file was at
1.3 ms before the file moved a step. Seattle3B, already a step on, could not open it, said HERE and ended the
connection. A socket would have closed and New-York-1 would have read the close. The pipe did not: the wire session
went on carrying other traffic, New-York-1 went on sending into a connection the far end had dropped, and every
request on it timed out for 60 s. The end that is told HERE now ends the connection too, after taking what the HERE
calls prove, and its next message opens a new one. The Python frame has the same gap on a pipe; whether it showed there
was not measured.

With the HERE rule, 21 of 22 told-`auto` runs passed and the 22nd showed the rest of it
(`core/channel_frame_lib.py` v2). Seattle3B was a step behind on `exercise`, was told HERE, ended the connection,
opened a new one and sealed at the old step again, over and over. Two things in the Python that calls the library:
it read what a frame proved after `feed()`, and a `feed()` that ends the connection raised first, so the process was
never told; and it gave the library the step the setting names, when the process can be a step past that and past the
node's file (the Python frame computed its keys from the step the process is on). Both are fixed, and
`core/test_channel_frame_lib.py` has the case: an end a step behind on a connection nothing closes is told HERE, takes
the step, ends the connection, and its next connection's message opens. The test fails with either fix taken out.

On that build 11 told-`auto` runs passed and the 12th showed a third thing (`core/channel_frame_lib.py` v3, library
`channel-frame-cpp-v13-20261201g`). The bytes behind a frame that did not open made the reader end the connection
before the writer had written HERE; HERE went into a closed pipe and the sender never knew. The Python frame's reader
hands its writer HERE and waits for it. The library's Link now does: the library says the connection cannot go on
(`ended`), the reader lets the writer come to a mark, then ends it. The test above sends three messages behind one
another and closes as the carrier does; it fails 3 of 3 without the wait and passes 3 of 3 with it.

All three came from one cause: the Link over the library was written from what `core/channel_carrier.py` uses of a
Link, and not from what the Python frame's reader does with its writer and with the process. Every hand-off from the
Python frame's reader to its writer (here, again, rejected, they have, we have) and every call out of it to the process
(`_setting`, `_secret`, `_step`, `_roles`, `_learned`, `_deliver`, `on_sent`, `on_running`, `on_broken`) has now been
read against the library and its Link, one by one. These three were the ones not carried over.

On library v13 with Link v3: `roles_exercise_tier.py --run 1 --told auto` 40 times, 40 pass; in 6 of the 40 an end was
told HERE, took the step, ended the connection and went on. The tier that failed in the gate
(`--run all --told auto`) passes, and the channel test is 92 of 92 told tcp/chorus and 92 of 92 told `auto`
(`docs/results-v16-20261201/library-v13-*.txt`). The full gate has not been run again on v13.

The other steps of `simulation/roles_exercise_tier.py` on the library, each RESULT PASS: `chat`, `chat-again`,
`admin-restart`, `test-while-sealed` (`docs/results-v16-20261201/daemon-on-the-library-step-*.txt`).

The channel test is a test of correctness at light load: both processes spend it waiting. The time for a new setting
to reach every end is 690 to 1,040 ms with either frame, and is the held reads, not the frame. The speed of the frame
is in the measurements above.

The full gate (`simulation/run_all.py`) on the library, before the HERE rule: 32 tiers pass, 7 do not.
`docs/results-v16-20261201/run_all-on-the-library-32-pass-7-fail.txt`.
- the four Roles runs told only `auto`: the HERE gap above.
- the discovery suite, 86 of 87: the license check named a results script added that day with no notice. Added.
- S scale, topologies, DAF discovery: `fdf-ram`, `fdf-client` and `fdf-events` were not built in that checkout. Not run.
- the wire tier: 19 of 20 hardware topologies. `topo_multilan_shared_wg_transit` lost a MySQL connection in 2 of 240
  checks, as that 2-core machine did on the Python frame.
- the lispers.net tier.

The full gate again, on the final build (library v13, Link v3, the drains' yield, the adaptive pools), with
`fdf-ram`, `fdf-client` and `fdf-events` built so that every tier ran: 36 tiers pass and 3 do not
(`docs/results-v16-20261201/run_all-final-build-36-pass-3-fail.txt`). S scale, topologies, DAF discovery, the DB
connection tier, the channel test told `auto` and the four Roles runs told `auto` all pass. The three:
- the discovery suite, 86 of 87: the license check named four files with no notice (`socket_under.hpp` twice, and
  the two `test_channel_frame_oracle.py`). The notices are added and the license check passes alone; the suite has
  not been run again.
- the wire tier: 19 of 20 hardware topologies; `topo_multilan_shared_wg_transit`, 2 of 240 checks, the MySQL
  connection lost, as on this machine before.
- the lispers.net tier.

`libchannel_frame.so` is built by hand into `ribbit/cpp/bin` (the command is at the top of
`ribbit/cpp/tests/test_channel_frame_oracle.py`). The nodes' build of it, aarch64 first, is not written.

## Cores: where a thread holds one, and where it does not (survey of 1 December)

The rule: a thread gives its core up when others have work, as an end gives the wire up.

Done:
- `Codec::search`: a Role's walk yields after each step (above).

- `ribbit/cpp/src/ram_host.cpp`, both drains (`run_in_order`, a session's tasks, and `Ordered::run`):
  `[A_DRAIN_GIVES_ITS_CORE_UP_V1]`. A drain yields after each task, and yields, where it used to spin, when a task is
  counted and not yet linked. The session keeps its thread and its order. The host's pool is already adaptive, so each
  busy session has a thread of its own and the yield is what shares the cores; nothing is handed back to the pool
  between tasks. `tests/measure_session_fairness.cpp`, 2 cores, four sessions of 1,500,000 writes and four reading
  one cell, three runs each: 595k to 659k writes a second before and 668k to 691k after; the quiet sessions' median
  round trip 0.13 to 0.16 ms before and 0.06 to 0.07 ms after; their 99th percentile 10.6 to 12.8 ms before and 11.2
  to 14.9 ms after (the test's clients share the two cores). A yield every 16 or every 256 tasks measured no better.
  `fdf-ram`, the nodes' RAM manager, is built on this host.
- `daemon/engine/session.py`: the two fixed `ThreadPoolExecutor`s (256 threads, and four for each core for the
  database) are `core/adaptive_pool.AdaptivePool`: a thread when work has waited 2 ms and none is free, ended after a
  minute idle, and a thread the machine will not start is waited for. It is the FrogTorch pool
  (`agent_workload/tuplespace/tensor_plane.py`) with one watcher in place of a timer thread for every piece of work.
  `core/test_adaptive_pool.py`: 7 of 7.
- Already right and left alone: `frogram.cpp` (line 756) and the work ring (`ram_host.cpp` line 443) yield when they
  must wait; the session queues wait on a futex; the lock-free retry loops finish in a try or two, and a yield there
  would slow them.

Not changed: the RAM host on the `worldshepherd-ribbit-20261124` branch (platform 0.76 there, 0.71 here) has the same
two drains as they were, and the Communicator's vendored `third_party/ribbit/cpp/src/ram_host.cpp` already differed
from `ribbit/cpp/src/ram_host.cpp` before this and was left as it is.

Python cannot be given this by a yield: the interpreter runs one thread at a time and takes it away every 5 ms. A
Python thread stops holding the others up when its work is in the library, which runs with the interpreter released.

## The proxy, the daemon and the tunnel daemon: what a profile shows (1 December)

`py-spy record` for 150 seconds on one node's daemon and proxy during the channel test
(`/home/claude/audit/profile-20261201/`, not in the tree). Every frame at the top of both is a wait: held reads
(`frognet_held.Holder.wait_until`, 27% and 35% of samples), the worker pool waiting for work, sockets waiting for bytes.
Nothing in either process is busy at that load, so this profile names no hot path. Finding one needs a run that loads
the proxy, profiled the same way.

The tunnel daemon (`internet_tunnels_v3`) waits on events (held sessions, inotify) and polls in one place, the 100 ms
handshake wait. It starts other programs (`wg`, `ip`) in 35 places across `poll.py`, `region.py`, `wg.py`, `graph_apply.py`
and `config.py`. Each is a process started and waited for. It is not profiled: the simulator here does not run it
with WireGuard, and it needs a profile on a node.

## Left to do, in this order

1. **Finish the daemon on the library.** The connections are on it (above). Left: the wire tiers and the full gate
   (`simulation/run_all.py`) on it; the nodes' build of the library;
   and the rest of the Python frame's callers. `core/channel_setting.py`, `channel_admin.py`, `channel_test.py`, `channel_chat.py`, `chorus.py` and `openqasm.py`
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
