# WorldShepherd 0.13 (build 2026-11-30c, fdf-app r57) on John's real nodes: the race, 30 November 2026

Run by John on his network, 18:25 to 18:27 Pacific, after installing the r57b tarballs with the one command
(`fdf-app install worldshepherd`). The same seven nodes as the 0.12 runs of the same evening
(`real-nodes-0.12b-race-20261130.md`), BAMacBook serving the RAM at 10.188.188.1:38035, store `memory`.

| Tickets | Build | Claims | Won once | Won twice | Never won | Claims a second | Claim p50 | Worst p99 | Slowest claimant |
|---|---|---|---|---|---|---|---|---|---|
| 400 | 0.12 | 2,800 | 400 | 0 | 0 | 3,933 | 363 ms | 650 ms | 0.71 s |
| 400 | 0.13 | 2,800 | 400 | 0 | 0 | 3,458 | 442 ms | 678 ms | 0.81 s |
| 4,000 | 0.12 | 28,000 | 4,000 | 0 | 0 | 3,683 | 456 ms | 5,281 ms | 7.60 s |
| 4,000 | 0.13 | 28,000 | 4,000 | 0 | 0 | 5,238 | 273 ms | 3,001 ms | 5.35 s |
| 40,000 | 0.12 | 280,000 | 40,000 | 0 | 0 | 8,329 | 303 ms | 4,135 ms | 33.62 s |
| 40,000 | 0.13 | 280,000 | 40,000 | 0 | 0 | 8,799 | 311 ms | 5,215 ms | 31.82 s |

One run of each. The differences between the builds are within what one run to the next gives on this network.

Wins by node on 0.13: 400 tickets: BAMacBook 399, BABox 1. 4,000: BAMacBook 2,055, Seattle5 629, BABox 506,
Seattle3B 435, Seattle7 222, New-York-1 130, New-York-2 23. 40,000: BAMacBook 15,084, Seattle5 9,311, Seattle3B 7,236,
BABox 2,608, Seattle7 2,249, New-York-1 2,085, New-York-2 1,427.

Seen in both builds' 40,000-ticket runs and not explained: registering the tickets stops for about 3 seconds near the
38,000th (0.12: 38,000 at 13.2 s, 38,500 at 16.2 s; 0.13: 37,500 at 14.2 s, 38,000 at 17.8 s).
