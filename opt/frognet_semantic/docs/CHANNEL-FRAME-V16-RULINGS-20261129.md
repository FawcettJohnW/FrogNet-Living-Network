# The channel frame, version 16: John's rulings of 29 November 2026

**Replaced in one part on 30 December 2026.** The key is no longer made from the secret and the Role's name alone, and a
recorded connection played back is refused by the frame: `docs/KEY-SCHEDULE.md`. John: "Do that, and do it now. This is
critical." Everything else here stands.

Status: ruled, not built. The frame in the tree is v15 (Python), v8 (C++), and the Java one that mirrors them.
Build order: Python (`core/channel_frame.py`, the reference), then C++ (`ribbit/cpp/src/channel_frame.cpp`), then Java.

## The rulings, in his words

- "Computing the new key is deterministic. Changing the key is a point in time on the wire. Before = one key,
  after = newly calculated key."
- "All you need is the secret key that the user itself holds."
- "You have the message and the key and they are in order on the wire. This should be very straightforward.
  Everything in the data segment is sealed."
- "The ram connection already knows the role." (Why would a first frame name it.)
- "Why that dance where a new key is picked? We have a key."
- "Unsealed can exist. If an unsealed data segment is received on a sealed Role it is rejected. Sealed is sealed."
- "Either the role is sealed or not. One setting for all." (Not a setting per end.)
- "There is no such thing as a shared secret. There are secrets that are the same because the admin typed them in
  the same."
- Who may write a tuple: "The responsibility of the app."
- A recorded connection played back: "an administrator setup problem." No per-connection value is added to the key.

## What the frame is

- A Role has one setting, in the Role's own RAM, the same for every end: sealed or not, the cipher, the protocol.
- The key of a sealed Role is computed from the Role's own secret at its current step, and from nothing that is on
  the wire. No number, no sender's FNID.
- On the wire for a sealed Role: a length, the cipher's nonce, and sealed data. Inside the seal: which sequence the
  frame belongs to, the protocol's word, the message. The Role's name is not outside the seal. A receiver finds the
  Role of a frame by opening it with the keys of the Roles it holds.
- A key change is the switch call in the stream, sealed like any frame. Before it the key in use; after it the next
  key, which each end computes by stepping the secret forward once.
- An end that missed key changes steps the secret it holds forward until a frame opens, at most 100 steps
  (MAX_STEPS_AHEAD, his ruling of 28 Nov). Past that the connection is closed and it is logged; the secret is taken
  again through enrollment.
- An unsealed Role's frames are plain. A plain data segment for a sealed Role is rejected and logged.
- A Role reads its own secret file and no other. `default` is removed. A Role with no secret file is not sealed and
  says so.

## What is removed from v15

The number and the FNID in the key and on the wire; the first frame that names a Role in the clear for a sealed
Role; the frame that states the number again at a switch; learning the number from the far end; the sealed
stream's greeting; NOT OPENED / AGAIN (they existed because two ends heard a change at different moments, and the
change is now a point in the stream); the `default` secret.

## The Communicator's memory

Under the Role's frame, with no unsealed state: its first byte is sealed with the key each end holds. The work so
far is on this branch (see the commit before this one): socket_under.hpp, the sealed stream's registry, comms-ram
--channel. It is finished on top of v16.
