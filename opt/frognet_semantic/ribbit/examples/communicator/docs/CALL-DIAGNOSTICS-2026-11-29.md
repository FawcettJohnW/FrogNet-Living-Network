# The call's diagnostic build (comms-media r9-diag, Android r15-diag), 29 Nov 2026

## Why it exists

On 29 Nov 2026 the phone left every call two to four seconds after its camera started. The phone's log named the
mechanism: its video socket took no bytes for 500 ms partway through a frame (250 ms to finish the frame, 250 ms for
the padding that would close it out), the phone's own sender declared the stream desynced and closed the video
connection (`core/Plane.java`, `sendUnit`), and the app reported that, wrongly, as "the media server ended the video
plane". Audio kept flowing. What the logs could not say is WHY the socket took nothing: the path from the phone to
the media server's node, or the media server not reading. John: "Give me a version of the code that fully instruments
the paths so I only have to do this once. Not just the expected path -- all of them."

This build changes no behaviour except one message (below). It adds lines.

## What is in it

| Where | Tag | When | What |
|---|---|---|---|
| media server | `[DIAG-MEDIA]` | once a second for every connection, once more when it ends (`ENDED`), and at accept | the connection as a sender (IN), its transcoding worker (WORKER), as a receiver (OUT), its plane's counters (PLANE), the kernel's view of its socket (sock:) |
| media server | `[DIAG-HOST]` | once a second while any connection is up | load, every interface's byte/packet/error/drop counters each way, the radio's link quality and signal |
| media server and desktop app | `[DIAG-PLANE]` | at the moment it happens | a part write, the finish wait running out, DESYNCED, the writer stopping, a read ending, a unit taking over 100 ms to arrive, the reader's caller away over 100 ms; each with the socket's state |
| phone | `[DIAG-CALL]` | once a second for each plane and for the call, `LAST` when the call ends, and when the ladder moves | the plane's counters, the call's counters, the state of the ladder that chooses the size sent |
| phone | `[DIAG-PLANE]` | at the moment it happens | the same events as the C++ plane |
| phone | `[DIAG-NET]` | once a second while the app is up; `EVENT` at every change of network | the network, its own speed estimate each way, the radio's signal and link speed, bytes and packets that left and entered this app at the IP layer, threads, heap, thermal status, power saving |
| phone | `[DIAG-APP]` | at the moment it happens | every hang-up with its reason and who called it, lifecycle (onStart, onPause, onStop, onDestroy, onTrimMemory), an uncaught exception with its stack |

Every line of the media server now starts with the wall clock to the millisecond. Counters are cumulative: subtract
the line before. `*_max` fields are since the line before.

The one behaviour change: when the phone's own sender gives up, the app says so ("THIS PHONE's own video sender gave
up and closed the connection (...)") instead of blaming the media server.

## Reading it for the 29 Nov failure

At the second the phone logs `[DIAG-PLANE] video->...: part write` and then `DESYNCED`, read the media server's
`[DIAG-MEDIA]` line for the phone's video connection at the same second:

- `sock: rxq=` large (near `rcvbuf`), and PLANE `recv: away_us max=` or IN `fan_us max=` large: the media server was
  not reading. `away_us` is the reader's own thread away from the socket; `fan_us` is its time fanning one body out;
  OUT `send_us max` on the VIEWER's line says which viewer it was waiting on; `lock_us` says a lock.
- `sock: rxq=` near zero and `recv: wait_us max=` large (the server was waiting for bytes that did not come): the
  path. Then `[DIAG-HOST]` says whether this node's interface was dropping or its radio's signal fell, and the phone's
  `[DIAG-NET]` says whether the phone's bytes left it (`this app at the IP layer: tx_bytes` against the plane's
  `whole_bytes`), what its radio said, and whether the network changed (`EVENT`).
- `sock: rcv_space` / `rcv_ssthresh` small with `rxq` small: the server's kernel advertised a small window.

For a viewer that stops getting picture, the same line's OUT part and `sock: outq= notsent= cwnd= rtt_us= retrans=
rwnd_limited_us= sndbuf_limited_us=` say whether the viewer's own window, the path's loss, or this server's send
buffer held it.

## Not covered

The Windows app prints `[DIAG-PLANE]` events once rebuilt (the plane is shared code) but has no once-a-second line and
no kernel counters (Windows has no TCP_INFO of this kind). The media server's line for the Windows client's
connections carries the kernel's view of that path from the server's side.

## Files

`src/fnav/plane.hpp`, `src/fnav/plane.cpp` (PlaneDiag, `diag()`, `socket_diag()`, events), `src/media/server.hpp`,
`src/media/server.cpp` (per-connection counters, `diag_line`, `diag_tick`, `host_diag`, the clock on every line),
`src/media/main.cpp` (build `comms-media-2026-11-29-r9-diag`). Android: `core/Plane.java`, `core/CallCore.java`,
`NetDiag.java` (new), `CommunicatorActivity.java`, `Diag.java` (build `comms-android-2026-11-29-r15-diag`; the Log
tab keeps 6000 lines).

Tests on this build: the desktop's test_call, test_channel, test_media_link, test_media_rates, test_edges pass; the
phone's `communicator-test/run_tests.sh`, all seven steps, passes.
