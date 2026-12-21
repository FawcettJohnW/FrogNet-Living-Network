# What WorldShepherd's RAM host holds after a race, by the race's size (1 December 2026)

Measured on one x86_64 machine (the build sandbox), WorldShepherd 0.14: one `worldshepherd-ram`, seven claimants and a
controller on the same machine, store `memory`, the RAM host's resident memory (VmRSS) read after the verdict.

| Tickets | Claims (7 claimants) | RAM host's resident memory |
|---|---|---|
| none | none | 6 MB |
| 20,000 | 140,000 | 340 MB |
| 40,000 | 280,000 | 573 MB |

Between the two races: 233 MB for 20,000 more tickets, about 11.6 kB a ticket with seven claimants (1.7 kB a claim).
By that line a 400,000-ticket race with seven claimants holds about 4.8 GB in the RAM host. That is an estimate from
two points, not a measurement at 400,000.

Why it grows by the claim: every call has its own cell ([A_CALL_HAS_ONE_CELL_V1]), and a losing claim's cell is kept
as long as the memory is.

Context: on John's nodes on 30 November and 1 December 2026, two 400,000-ticket races on 0.13 ended with a claimant's
session closed by the far end while it wrote its wins, with the RAM served at 10.251.251.1; after the second,
`fdf-app status` on another node said the RAM was served at 10.250.250.1 and that address refused the connection.
Whether the RAM host at 10.251.251.1 ran out of memory is not known from those outputs: fdf-app before r59 does not
say why a RAM host ended.
