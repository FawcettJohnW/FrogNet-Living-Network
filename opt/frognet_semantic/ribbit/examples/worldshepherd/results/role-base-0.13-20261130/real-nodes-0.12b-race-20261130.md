# WorldShepherd 0.12 (build 2026-11-30b) on John's real nodes: the race, 30 November 2026

Run by John on his network, 17:52 to 17:58 Pacific, with the r56b tarballs. Seven nodes each ran one claimant:
BABox, BAMacBook, New-York-1, New-York-2, Seattle3B, Seattle5, Seattle7. BAMacBook served WorldShepherd's RAM
(10.188.188.1:38035). New-York-2 reaches the network through New-York-1 (John). The store was `memory`
(`RibbitClaimStore`). Every claimant, the controller and the RAM host said the one build.

| Tickets | Claims | Won once | Won twice | Never won | Store says consumed | Claims a second | Claim p50 | Worst p99 | Slowest claimant |
|---|---|---|---|---|---|---|---|---|---|
| 400 | 2,800 | 400 | 0 | 0 | 400 | 3,933 | 363 ms | 650 ms | 0.71 s |
| 4,000 | 28,000 | 4,000 | 0 | 0 | 4,000 | 3,683 | 456 ms | 5,281 ms | 7.60 s |
| 40,000 | 280,000 | 40,000 | 0 | 0 | 40,000 | 8,329 | 303 ms | 4,135 ms | 33.62 s |

Wins by node:

| Node | 400 tickets | 4,000 tickets | 40,000 tickets |
|---|---|---|---|
| BAMacBook (serves the RAM) | 400 | 1,864 | 13,859 |
| Seattle5 | 0 | 687 | 8,829 |
| Seattle3B | 0 | 556 | 8,980 |
| BABox | 0 | 507 | 2,624 |
| Seattle7 | 0 | 212 | 2,135 |
| New-York-1 | 0 | 115 | 1,694 |
| New-York-2 | 0 | 59 | 1,879 |

The verdict of each run was PASS. This is the race only. The acceptance study's failure cases (the memory replaced,
a link split, two memories) have not been run on these nodes; they are simulator results.

Before these runs the race refused twice, correctly: the RAM host on BAMacBook was still 0.11 (a pasted command had
been read as "no" by the restart question), and New-York-1's claimant was still 0.11.
