# Slow is not gone: what ends a RAM session (5 Dec 2026)

This document says what ends a session to a RAM host as of 5 December 2026, why, where the code is, and what must
not be done to it. It is written for a reader with no knowledge of the conversations that led to it.

## The rule

John Fawcett, 4 Dec 2026: "The only way the RAM goes down is a closed socket, as in a socket error. Just being slow
is not an error."

A session to a RAM host is three TCP connections. Until 5 Dec every one of them, at both ends, carried a kernel time
limit (`[KEEPALIVE_5S_V1]`): `TCP_USER_TIMEOUT` 5000 ms and keepalive probes that give up after 5 s. The kernel ended
a connection whose far end had not answered for 5 seconds. A slow or lossy path does that. On 5 Dec, in a
4,000,000-ticket run on John's nodes, New-York-2's session to a RAM host that was up was closed that way, on a path
with round trips of 150 to 300 ms.

## Why the limit cannot simply be deleted

It was tried (commit 9866a0cb, reverted). The full simulator failed 3 of 46 tiers. With no limit, Linux reports a
dead far end after `tcp_retries2` retransmissions, about 15 minutes, and never on an idle held read. Nothing else in
the platform closes sockets when a machine leaves. A machine that went away without closing its sockets was never
noticed.

## What ends a session now

The platform already has a rule for a machine being up, and it uses no socket: each machine writes its capability
tuples in the SystemRam again every 60 s, and a machine three writes behind the newest is not up
(`fdfram.machines_now`; John Fawcett, 3 Dec 2026: "That's how you tell if the other machine is up"). A machine that
leaves withdraws its tuples, or has them removed with its permanent socket.

That rule now ends sessions, and the socket's clock does not:

| Step | Where | What it does |
|---|---|---|
| 1 | `fdf-app`, `machines_up_said` | Writes the machines that are up to `/opt/fdf/var/machines-up`, one `guid address` a line, whenever the set changes: on every capability event and after its own write each minute. If the SystemRam cannot be read, the file is left as it is. |
| 2 | `ribbit/cpp/src/frogram.cpp`, `namespace platform_says` (every program's end) | Knows its own machine from the node's facts (`/opt/fdf/var/facts.json`), names it in the session's HELLO (`<token>@<guid>`), and reads the file by inotify. A session to an address the file gives an up machine has its limit taken off. When that machine leaves the file, the program shuts the session's sockets. |
| 3 | `ribbit/cpp/src/ram_host.cpp`, `namespace machines` (the host's end) | Started with `RIBBIT_MACHINES_UP_FILE` by `fdf-app`. A session whose HELLO names a machine in the file has its limit taken off. When a machine leaves the file, the host shuts that machine's sessions. |
| 4 | WorldShepherd, `ribbit_claim_store.py`, `_leave_when_the_ram_is_elsewhere` | Held on the file the platform names the app's RAM host in (`/etc/hosts`). When it names another place than the one the session is to, the program ends its session and attaches there. |

In every case the session ends with a socket error, as the rule says: the difference is that the platform's word
shuts the socket, and no time limit does.

## What keeps the limit, and why

A session keeps the 5-second limit when the platform cannot speak for it:

- the program is not on a node (no facts): a phone's or a PC's app;
- the far address is not one the file gives an up machine;
- the node has no `machines-up` file (no `fdf-app` service runs on it).

For these there is no platform word, and without the limit nothing would ever end the session. Do not delete the
limit for them. Give them a platform word first.

## What this costs

A machine that loses power is noticed by the platform's rule: three missed capability writes, so up to about three
minutes, where the 5-second limit noticed in 5 seconds. A machine that leaves in order withdraws its tuples and is
noticed at once.

## Tests

| Test | What it shows |
|---|---|
| `ribbit/examples/worldshepherd/harness/test_slow_is_not_gone.py` (root: it uses iptables) | A real host and real sessions. Every packet dropped for 12 s: the session that names its machine is the same session afterwards; the one with the limit ended. The machine leaves the file: the host ends its session at once. The host's machine goes dark and the file on the program's node drops it: the program ends its own session with no packet from the host. |
| `rinab/tools/test_fdf_app.py`, check 23 | With real `fdf-app` services: the serving machine writes the file and its host takes it; every `fdf-app` service of another machine is stopped where it stands (a lock-up); when the platform's rule says that machine is not up, the host ends its session. |
| `simulation/run_all.py` | Both of the above with the rest of the simulator. |

## Programs that were not changed

The Python session (`fdf/lib/python/fnw1.py`) and the Java session (`frognet-ram-java`, `RamSession`) set no kernel
limit of their own and were not changed. A host still limits their sessions, because they name no machine.
