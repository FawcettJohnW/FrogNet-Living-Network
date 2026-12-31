# The flight record: everything every FrogNet program does, on a switch

`[EVERYTHING_IS_RECORDED_V1]` John, 1 Dec 2026: "I am not putting in another change until you stick in enough logging
that you can tell what the fuck is going on at any given point in time from the logs alone. Put them on a fucking
switch." "Don't just instrument what you *think* the problem is ... I mean fucking EVERYTHING." "Do the C++ code too.
And the scripts. The logs should tell a complete story that can be reconstructed and reproduced."

**The rule this is built on: nothing is recorded because somebody guessed it mattered.** Every layer is recorded by a
mechanism under the program, so a program written tomorrow is recorded the day it is written and no call site is
picked by hand. A program adds a line of its own only for what nothing under it can know (which request this is, how
deep a queue is).

## The switch

The first word of `/etc/frognet/flight`: `off`, `events`, `io` or `calls` (`pedantic` is another word for `calls`). No file: `events`. It is read again when it
changes (within a second), so it is changed on a running node with no restart:

    echo io > /etc/frognet/flight

| level | what is written | cost measured (4 claimants x 20,000 tickets, one machine, two runs each) |
|---|---|---|
| off | each process's start line (so the record says it was off) | 3.8 s |
| events | starts and ends, threads, exceptions, fatal signals, stalls, every connection made/closed/lost with the kernel's counters and the bytes it carried, children and their exit status, every non-zero status in a script, failed or slow requests, everything a program prints to stderr (and stdout, for a service) | 3.6 s, about 100 KB |
| io | events, and every send, receive, poll and request with its size, its time and its place in the connection's stream | 4.25 s, 90 MB |
| calls | io, and every function call and return in FrogNet's own code | not for a race: seconds of record at a time |

## Where, and the line

`/var/lib/frognet/flight/<node>.<program>.<pid>.log`, one file a process, 64 MB then one `.1`. The node recorder's own
file is `/var/lib/frognet/recorder/recorder.log`, in the same line format. Every line:

    2026-12-01 16:14:51.123456-0800 Seattle3B proxy[1511] thr=reader-10.28.28.1 sock.eof fd=41 local=... peer=... tx_B=... rx_B=... tcp[...]

The node's own clock to the microsecond **with its offset from UTC** (nodes are in different time zones), the node,
the program and pid, the thread, the event, the text.

## What records each kind of program

| programs | mechanism | file |
|---|---|---|
| Python (every one, 237 today) | `frognet_flight.pth` in each interpreter's site directory runs `core/flight_site.py` before the program; it returns at once for a program that is not FrogNet's. Hooks on the interpreter and on the socket class. | `core/flight.py`, `core/flight_site.py` |
| native (C++) | `ribbit/cpp/src/flight.cpp` is linked into every binary and library; the linker's `--wrap` puts it under libc (socket, connect, accept, close, send, recv, read, write, poll, fprintf ...), `-finstrument-functions` under every function. The flags are in one place, `ribbit/cpp/tools/flight_flags.sh`; a package holding a native file without the record is not made (`flight_check.sh`). | `ribbit/cpp/src/flight.cpp`, `include/flight.h` |
| bash (every script) | bash reads `BASH_ENV` before every script: `core/flight.sh`. A DEBUG trap and an EXIT trap. | `core/flight.sh` |
| PHP (every page) | `auto_prepend_file` | `core/flight.php` |
| the machine | the node recorder: once a second cpu, memory, interfaces, TCP, conntrack, wifi, temperature, processes; as they happen kernel messages, every link/address/route change, every `/etc/hosts` rewrite with what went and came; one echo a second to every machine in `/etc/hosts`; the clock's state; packet headers at `io` | `core/node_recorder.py` |

`core/flight_install.sh` puts the hooks in (the node installer runs it; on a region holder run it once by hand).

## Reading it: `core/flight_show.py`

    python3 /opt/frognet_semantic/core/flight_show.py --trouble /var/lib/frognet/flight /var/lib/frognet/recorder
    python3 /opt/frognet_semantic/core/flight_show.py --from 15:23:00 --to 15:24:30 DIR_FROM_NODE_A DIR_FROM_NODE_B ...
    python3 /opt/frognet_semantic/core/flight_show.py --pair DIR_FROM_NODE_A DIR_FROM_NODE_B

It merges any number of files from any number of nodes into one record in true time order. `--trouble` shows only what
went wrong. `--pair` puts every TCP connection's two ends side by side: each send is a range of the connection's
stream (`tx=[1000..1420)`) and the far end's receive of the same bytes is the same range (`rx=[1000..1420)`), so it
says how long every byte took to arrive, what was sent and never received, and where each end stood when it closed.
`--names BINARY` turns native `fn=0x...` addresses into function names.

## The record feeds the simulator: from a field run to certified simulation evidence

`[A_RECORDED_RUN_FEEDS_THE_SIMULATOR_V1]` John, 1 Dec 2026: "These log files can be used as feeder scripts for the
simulator, too. You should use the logs from my real runs to refine the simulation, and to load specific scenarios
that we want to investigate, including failure scenarios. ... You can tell a customer with a problem to turn on
pedantic logging, run their scenario, and send you the file." "It is a way to certify a simulation as representative
of the real thing."

This is the logic an aircraft simulator is certified by (John built Boeing's Automatic Test Control System, ATCS, for
it): an autopilot is certified landed hundreds of times in the air, or thousands of times on a simulator that has
first been shown to reproduce the recorded landings.

1. **Record.** The real machines run with the record on. Nothing is set up by hand: the recorder writes each
   machine's addresses, routes, links and hosts file whole, every change to them, an echo a second to every other
   machine, and every program writes what it did.
2. **Feed.** `simulation/flight_feed.py extract NAME DIR...` reads the machines, their wiring, the round trips they
   measured, the faults (which machine or link went down, when, for how long) and the outcome (who each machine still
   heard, who dropped whom from its hosts) from the records alone, into `simulation/recorded_scenarios/NAME.json`.
3. **Reproduce.** `flight_feed.py replay NAME` stands those machines up on the real planner and committer, applies the
   recorded faults in order, and puts the simulator's outcome against the recorded one: `REPRODUCED`, or each
   difference with both sides. The gate (TIER R) replays every saved run: a recorded run the simulator stops
   reproducing fails the gate.
4. **Then change it.** Once a failure or a slow run is reproduced, `replay NAME --show --without 2 --add
   drop_link:A:B` leaves a fault out or adds one and shows every machine's state at each step: how it got there.
5. **Calibrate.** `flight_feed.py calibrate NAME` folds the measured round trips, by kind of interface, into the
   model's delays, so simulated timing is the field's.

**For a customer with a problem:** `echo pedantic > /etc/frognet/flight`, run the scenario, `echo events >
/etc/frognet/flight`, and send `/var/lib/frognet/flight` and `/var/lib/frognet/recorder` from each machine
(`tar czf` them: they are text). That folder is the whole input.

**What a PASS covers today, and what it does not.** The replay reproduces discovery, routing and reachability under
recorded faults: what the engine tiers model. The applications' own traffic (claim races, a RAM host moving, a Role's
key and protocol switch) is in the record, every request, session and election, and is not yet driven back through
the node-level tiers. Until it is, a recorded application failure is read from the record (`flight_show.py`), not
replayed.

A ticket race has a playback of its own. `ribbit/examples/worldshepherd/harness/scenario_from_logs.py` reads the
participants' logs, and `replay_scenario.py` runs the race again on one machine: the same tickets, each claimant behind a
link as slow as its own was, and a session ended or the memory replaced at the moment it happened. A memory that moved is
run as one that ended and an empty one that took its place, which is what a participant sees.

## What is never written

Secrets and what messages carry. A value is written only when it is a number or a short text whose name and content do
not look like a secret; otherwise its type and length (and, in Python, the first 8 characters of its SHA-256). A
socket's bytes are never written, only how many. A bash command is written as it stands in the script, variables not
expanded; a command that names a password, secret or token is written as its length. The word after `--admin`,
`--key`, `--password` on any command line is written as its length.

## What it does to the programs

Nothing they can see. Every hook calls the real thing first with the same arguments and returns what it returned; a
record that cannot be written is not written. The tests hold each to that: `core/test_flight_oracle.py`,
`core/test_flight_site_oracle.py`, `core/test_flight_sh_oracle.sh` (a script's output and exit status are identical
recorded and unrecorded, under `set -eu`, with its own EXIT trap).

## Who writes the file

`[A_LINE_IS_PUT_ON_THE_DISK_BY_ONE_THREAD_OF_ITS_OWN_V1]` (2 Dec 2026). No thread that does a program's work writes the
record's file: a busy disk must not hold a session's reader or a daemon's loop.

| | where a line goes | who writes it |
|---|---|---|
| C++ (`flight.cpp` v2) | a 1 MB ring in memory: one compare-and-swap, no lock, no allocation | the `flight-write` thread, everything there in one `write(2)` |
| Python (`flight.py` v5) | a queue (at most 20,000 lines) | the `flight-write` thread, up to 1,000 lines in one `write` |
| the node recorder (v4) | a queue | the `recorder-write` thread: write, then fsync |

A line carries the time it was said. On the disk before the caller goes on: `process.start`, `process.end`, a fatal
signal, an uncaught exception, a level change -- and everything queued when the process leaves by exit, `_exit` or
exec. A forked child writes its own lines itself. A full ring or queue makes the thread that has a line wait for room;
no line is dropped. The recorder says `DISK WAITED n s` when its lines took more than a second to reach the disk, so
`DID NOT RUN` is the machine and never the recorder's own disk.

## Limits

- A process killed outright (SIGKILL, the kernel's memory kill) loses the lines its `flight-write` thread had not
  written yet: usually none, at most what was said in its last moments.

- Native function calls are recorded by address, without their arguments.
- A bash script that itself uses a RETURN or DEBUG trap (`fixDefaultRoute`) is recorded without functrace: each of its
  functions is one command in the record.
- Two nodes' records are put side by side by their clocks. The recorder writes each clock's state once a minute; a
  byte range that seems to arrive before it was sent measures the difference between the two clocks.
- The Communicator's servers are built from its own vendored copy of the platform: they have the socket, thread and
  function records, and not the platform's own request lines.
