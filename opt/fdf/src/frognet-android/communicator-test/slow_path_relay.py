#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""A slow path between a sender and the media server, for test_slow_path.py.

    slow_path_relay.py LISTEN_PORT MEDIA_PORT BYTES_PER_SECOND [STALL_MS EVERY_MS]

Every connection to LISTEN_PORT is carried to 127.0.0.1:MEDIA_PORT. Toward the media server it carries at most
BYTES_PER_SECOND on each connection (as the path of 29 Nov 2026 did: about 110 kB/s for a phone sending 150 kB/s and
more); the other way it is not limited. It holds almost nothing itself (small socket buffers, and it does not read what
it may not yet send), so a sender that outruns it finds its own socket full, as on the real path.

With STALL_MS and EVERY_MS it also carries nothing at all toward the media server for STALL_MS in every EVERY_MS (a
path recovering from a lost packet does this: on 29 Nov the phone's socket took nothing for 515 ms).
"""
import socket, sys, threading, time

def carry(src, dst, rate, stall=0, every=0):
    allowance, last = 0.0, time.monotonic()
    t0 = last
    try:
        while True:
            if rate:
                now = time.monotonic(); allowance = min(rate * 0.05, allowance + (now - last) * rate); last = now
                if every and ((now - t0) * 1000.0) % every >= every - stall: allowance = 0.0; time.sleep(0.005); continue
                if allowance < 1: time.sleep(0.005); continue
                data = src.recv(int(min(allowance, 4096)))
            else:
                data = src.recv(65536)
            if not data: break
            allowance -= len(data)
            dst.sendall(data)
    except OSError:
        pass
    for s, how in ((dst, socket.SHUT_WR), (src, socket.SHUT_RD)):
        try: s.shutdown(how)
        except OSError: pass

def main():
    port, media, rate = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    stall, every = (int(sys.argv[4]), int(sys.argv[5])) if len(sys.argv) > 5 else (0, 0)
    ls = socket.socket(); ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    ls.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8192)             # inherited by each accepted connection
    ls.bind(("127.0.0.1", port)); ls.listen(16)
    print("relay: 127.0.0.1:%d -> 127.0.0.1:%d at %d bytes/s toward the media server" % (port, media, rate), flush=True)
    while True:
        c, _ = ls.accept()
        u = socket.create_connection(("127.0.0.1", media))
        u.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 8192)
        threading.Thread(target=carry, args=(c, u, rate, stall, every), daemon=True).start()
        threading.Thread(target=carry, args=(u, c, 0), daemon=True).start()

main()
