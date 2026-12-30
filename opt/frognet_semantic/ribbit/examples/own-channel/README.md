# A protocol and a cipher of your own

What crosses the wire belongs to the Role. This example puts a protocol and a cipher of its own on one, in one C++ file.

| name | what it does |
|---|---|
| protocol `padded` | every message leaves at a multiple of 1,024 bytes, so its length says nothing about it |
| cipher `two-ciphers` | AES-256-GCM, and ChaCha20-Poly1305 around it, each under a key of its own |

Both are examples. Change what is between the braces in `own_channel.cpp`.

## The four functions

    pad(message)               -> what your protocol puts in the frame        unpad(that) -> the message
    seal(key, nonce, bytes)    -> what crosses the wire                       open(key, nonce, that) -> true, and the bytes

`unpad` throws and `open` returns false when what arrived is not theirs. The key, its changes, the nonce, the order of the
frames and the connection are done for you. Keep a cipher to algorithms that are well tested.

## Put it in

    cd opt/frognet_semantic/ribbit/examples/own-channel
    ./put_in.sh arm64            # or x86_64; run it for each kind of machine you have
    python3 own_channel_test.py

Then build the node packages from this tree (`opt/fdf/src/fdf-source/rinab/tools/make_deliverables.sh`) and install them on
every machine that carries the Role. Programs that hold their own sealed connection, such as the Communicator, are built
with the same file.

## Use it

    cd /opt/frognet_semantic/core
    python3 channel_admin.py set <role> --protocol padded
    python3 channel_admin.py set <role> --algorithm two-ciphers

A Role is changed while it runs. Nothing is restarted.

## What was run (30 December 2026)

Bytes on the wire for messages of 20, 21, 100, 345 and 900 bytes:

    tcp, aes-256-gcm         55    56   136   381   936
    padded, two-ciphers    1076  1076  1076  1076  1076

`own_channel_test.py` checks that a message comes back whole, that every one is the same length, that nothing of it can be
read on the wire, that one changed bit is refused, that another secret opens nothing, that an unsealed message is not taken,
and that the cipher and then the protocol are changed on an open connection with nothing lost.

Between three machines in the simulator, with two clients talking through the Role
(`roles_exercise_tier.py --step chat`): sealed in 529 ms, the protocol changed in 411 ms, the cipher in 508 ms and the key in
451 ms, each held by every end. 44 of 44 lines were answered.
