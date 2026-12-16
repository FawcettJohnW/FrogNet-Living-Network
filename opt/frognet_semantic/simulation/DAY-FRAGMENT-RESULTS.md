# Fragmentation and retransmission: measured results

16 December 2026. Repository `FawcettJohnW/FrogNet-Living-Network`, branch `worldshepherd-ribbit-20261124`,
directory `opt/frognet_semantic/simulation`. `DAY-FRAGMENT-DRIVING-GUIDE.md` in the same directory says how to run
every number here again and how to change what is compared.

## The questions

John Day raised four points about fragmentation at a border router.

1. Fragmentation at the border works if it is done as CYCLADES TS or TP4 did it, and IP fragmentation does not,
   because IP does not retransmit.
2. Should the minimum packet size be a property of the layer?
3. Byte sequencing is tempting, but the sequence number and the acknowledgement both have to be long, and 32 bits
   was too small in 1975.
4. Retransmissions should be on the same byte boundaries, which TCP does not require.

## What was run

A sender and a receiver are the two ends of one CroakOS channel-frame connection. The sender cuts each message
into source datagrams for a 1,500-byte MTU, and a border cuts those into fragments for a 576-byte MTU. Every
fragment carries its real bytes. The receiver loses each fragment with a fixed probability, drawn independently
from a seed so that a run repeats exactly, and files the fragments that survive using only the numbers on the wire.
It trims whatever overlaps bytes it already holds. After the last message it compares each reassembled message with
the sender's SHA-256. The policy, the numbering and the sizes are changed by a message in the stream, on the same
connection.

Each message is 8,192 bytes. In the loss sweep and the sequence runs there are 1,000 messages per run, and a
message is given up after 16 rounds. The experimental header is 28 bytes. Where the transport's own sequence
number identifies the fragment, the header also carries that number, and 2 more bytes for an offset where the
number counts packets.

| Policy | After a lost fragment |
| --- | --- |
| IP drop | Nothing is sent again. The message fails. |
| Datagram retry | The source datagram that lost a fragment is sent again under a new identification, as a transport above IP does. The receiver cannot combine its fragments with the earlier ones. |
| Datagram retry, kept | The same datagram is sent again, identified by the transport's sequence number, so the receiver keeps what already arrived. |
| Selective repair | Only the missing fragments are sent again, on their original boundaries. |
| Halved repair | Each missing range is divided in two and sent under new offsets. |
| Overlapping repair | One source datagram's worth is sent from the first byte not acknowledged, as TCP without selective acknowledgement does. The boundaries are new and it overlaps bytes already held. |
| Layer size 576 | The layer guarantees that every hop carries 576 bytes. The source builds datagrams of that size and the border divides nothing. Run with IP drop and with datagram retry. |

## 1. Loss without retransmission, and what each kind of retransmission costs

Messages delivered out of 1,000 when nothing is sent again:

| Fragment loss | 0.1% | 0.5% | 1% | 2% | 5% | 10% | 20% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| IP drop, fragmented at the border | 984 | 911 | 823 | 695 | 419 | 152 | 14 |
| IP drop, layer size 576 | 985 | 921 | 840 | 718 | 451 | 190 | 27 |

Every policy that retransmits delivered all 1,000 messages at every loss rate, and the receiver's SHA-256 matched
the sender's for every one of them.

Bytes on the wire for each useful byte delivered:

| Fragment loss | 0.1% | 0.5% | 1% | 2% | 5% | 10% | 20% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| IP drop | 1.075 | 1.162 | 1.286 | 1.523 | 2.525 | 6.961 | 75.579 |
| Datagram retry | 1.061 | 1.075 | 1.093 | 1.127 | 1.233 | 1.436 | 2.020 |
| Datagram retry, kept | 1.069 | 1.083 | 1.101 | 1.132 | 1.224 | 1.380 | 1.721 |
| Overlapping repair | 1.069 | 1.082 | 1.099 | 1.129 | 1.213 | 1.353 | 1.655 |
| Halved repair | 1.067 | 1.072 | 1.079 | 1.092 | 1.127 | 1.193 | 1.365 |
| Selective repair | 1.067 | 1.072 | 1.078 | 1.090 | 1.123 | 1.184 | 1.332 |
| Datagram retry, layer size 576 | 1.052 | 1.057 | 1.063 | 1.075 | 1.109 | 1.169 | 1.318 |

With no loss the figure is 1.058 for the 28-byte header, 1.066 for the 32-byte header and 1.051 at layer size 576.

Without retransmission, fragmentation loses 30% of the messages at 2% fragment loss and 98.6% at 20%. With a
transport above it that resends the datagram, everything arrives; the cost is that a lost fragment sends its whole
datagram again and the fragments the receiver already held are thrown away (341,196 bytes at 2%, 4,339,508 at
20%). Repairing only the missing fragment costs 3% less wire than that at 2% loss and 34% less at 20%.

Identifying the fragments by the transport's sequence number, so the receiver keeps what arrived, saves rounds
of retransmission at high loss (2,632 rounds against 3,771 at 20%) and 15% of the wire there. At 2% loss and
below it costs slightly more than a new identification, because the header is 4 bytes longer and little is lost.

## 2. The size as a property of the layer

The question was run under both of its readings.

**A size the layer guarantees.** Every hop carries 576 bytes, the source sizes its datagrams to that, and the
border never fragments. A message is 15 packets instead of 17 fragments, because no datagram leaves a short tail
at the border. Resending a lost packet is then already the smallest possible repair. This row has the lowest wire
cost at every loss rate in the table above, below selective repair of fragments, and it needs no sequence number
in the fragment header, no fragment acknowledgement and no reassembly across attempts. Without retransmission it
also delivers more (718 of 1,000 against 695 at 2%). Its cost is on a path that could have carried 1,500 bytes
end to end, where it sends 15 headers for a message instead of 6: 1.051 bytes on the wire per useful byte instead
of 1.021, by arithmetic.

**A floor that small packets are padded up to.** In the seven first runs (ten messages, 2% loss, selective
repair), padding every border fragment to 550 bytes added 9,000 bytes to 89,664 without changing the number of
fragments. Padding source datagrams to 1,400 bytes added 5,480 bytes and one fragment to every message, and that
fragment is all padding; losing it forces a retransmission that carries no data.

## 3. The length of the sequence number

All of these runs are selective repair at 2% loss on one flow of 8,192,000 bytes.

| Numbering | Bits | Header bytes | One trip round the space | Most flow outstanding | Trips round | Messages right, of 1,000 | Fragments misplaced |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Byte | 16 | 30 | 65,536 bytes | 8,192 | 125 | 1,000 | 0 |
| Byte | 16 | 30 | 65,536 bytes | 24,576 | 125 | 1,000 | 0 |
| Byte | 16 | 30 | 65,536 bytes | 65,536 | 125 | 4 | 16,906 |
| Byte | 32 | 32 | 4,294,967,296 bytes | 65,536 | 0 | 1,000 | 0 |
| Byte | 64 | 36 | 2^64 bytes | 65,536 | 0 | 1,000 | 0 |
| Packet and offset | 8 | 31 | 256 packets (376,064 bytes) | 65,536 (48 packets) | 21 | 1,000 | 0 |
| Packet and offset | 8 | 31 | 256 packets (376,064 bytes) | 262,144 (192 packets) | 21 | 33 | 16,430 |
| Packet and offset | 16 | 32 | 65,536 packets (96,206,848 bytes) | 262,144 | 0 | 1,000 | 0 |
| Packet and offset | 32 | 34 | 2^32 packets (6.3 × 10^12 bytes) | 262,144 | 0 | 1,000 | 0 |

Going round the sequence space is harmless in itself: the 16-bit byte number went round 125 times with every
message right. What fails is having more flow outstanding than half the space. Then the receiver cannot tell which
trip a number belongs to, files the bytes in the wrong place, and acknowledges them. In the two failing rows the
sender believed all 1,000 messages delivered, and the receiver had 4 and 33 of them right. The rule is the same for
both numberings; it is counted in bytes for one and in packets for the other.

The header cost of the width is small at these sizes. Going from 32 to 64 bits added 4 bytes to every fragment
and 4 to every acknowledgement of 17,371: 138,864 bytes on 9,205,764, which is 1.5%.

How long the space lasts is arithmetic, not a measurement:

| Number | Bytes in the header | Flow covered by one trip | At 10 Gb/s | At 100 Gb/s |
| --- | ---: | ---: | ---: | ---: |
| 32-bit byte number | 4 | 4.3 × 10^9 bytes | 3.4 s | 0.34 s |
| 16-bit packet number and 16-bit offset | 4 | 9.6 × 10^7 bytes | 0.077 s | 0.008 s |
| 48-bit byte number | 6 | 2.8 × 10^14 bytes | 62.5 hours | 6.3 hours |
| 32-bit packet number and 16-bit offset | 6 | 6.3 × 10^12 bytes | 84 minutes | 8.4 minutes |
| 32-bit packet number, no offset (548-byte packets) | 4 | 2.4 × 10^12 bytes | 31 minutes | 3.1 minutes |
| 64-bit byte number | 8 | 1.8 × 10^19 bytes | 468 years | 47 years |

A 32-bit byte number lasts 3.4 seconds at 10 Gb/s, which is the point about 1975 carried forward. Counting packets
does not by itself fix it when the border fragments, because the fragment then needs an offset as well, and for
the same header bytes a packet number with an offset covers less flow than a byte number. Counting packets pays
when there is no offset to carry, which is the case where the layer guarantees the size (section 2): a 32-bit
packet number alone covers 548 times the flow of a 32-bit byte number.

## 4. Retransmitting on the same boundaries

The same sweep, at two loss rates, for the policies in which the receiver combines what arrives:

| At 2% loss | Fragments sent | Rounds | Bytes received twice | Fragments trimmed | Fragments entirely duplicate |
| --- | ---: | ---: | ---: | ---: | ---: |
| Selective repair, same boundaries | 17,371 | 1,309 | 0 | 0 | 0 |
| Halved repair, new boundaries, no overlap | 17,758 | 1,317 | 0 | 0 | 0 |
| Datagram retry kept, same boundaries | 18,038 | 1,309 | 315,744 | 0 | 652 |
| Overlapping repair, new boundaries | 18,002 | 1,352 | 294,836 | 108 | 613 |

| At 20% loss | Fragments sent | Rounds | Bytes received twice | Fragments trimmed | Fragments entirely duplicate |
| --- | ---: | ---: | ---: | ---: | ---: |
| Selective repair, same boundaries | 21,235 | 2,632 | 0 | 0 | 0 |
| Halved repair, new boundaries, no overlap | 28,498 | 3,396 | 0 | 0 | 0 |
| Datagram retry kept, same boundaries | 27,387 | 2,632 | 2,399,760 | 0 | 4,923 |
| Overlapping repair, new boundaries | 26,447 | 4,312 | 1,951,380 | 1,122 | 3,855 |

When retransmissions keep the original boundaries, every fragment that arrives is either wholly new or wholly a
duplicate. The receiver never trims one, so it can reassemble by slot. When the retransmission starts at the
first missing byte with new boundaries, some fragments straddle held and missing bytes and have to be cut: 108 at
2% loss and 1,122 at 20%. That policy also took the most rounds, because it repairs one hole at a time.

Changed boundaries did not corrupt anything in these runs. In all 56 runs of the sweep no overlap carried bytes
that differed from the bytes already held, and every message matched its SHA-256. Bytes that differed appeared
only with the short sequence numbers of section 3 (5,521 and 11,276 conflicting overlaps in the two failing rows).
The most separate ranges held for one message was the same for fixed and changed boundaries, 5 at 2% and 7 at 20%.

## What the numbers rest on

The connection under the channel frame is TCP and is only carriage; no kernel packet is dropped. Loss is applied
to experimental fragments, each drawn independently. The acknowledgement is per fragment, exact and never lost, so
every policy knows at the end of a round exactly what arrived. Nothing arrives out of order or late. The byte
counts are the experimental header, the data and padding. These are not implementations of TS, TP4, TCP or IP;
each policy is the one mechanism named in the table at the top.

## Planned upgrades

- Loss of acknowledgements, and acknowledgements that carry ranges or a cumulative point instead of a verdict per
  fragment.
- Reordering and late duplicates, which is where a number that has gone round its space meets an old fragment.
- Loss in bursts and loss that depends on fragment size.
- Reuse of a datagram identification while fragments of an earlier datagram are still held.
- A time model with queueing, for goodput under each policy.

## Files

- `day_fragment_handler.py`: the receiving handler, the settings, the reassembler and the fragment layout.
- `day_fragment_tier.py`: the channel-frame pair, the sender and its policies, the CSV.
- `day_fragment_runs.json`, `results/day_fragment_results.csv`: the seven first runs.
- `day_fragment_loss_sweep.json`, `results/day_fragment_loss_sweep.csv`: sections 1, 2 and 4.
- `day_fragment_sequence.json`, `results/day_fragment_sequence.csv`: section 3.
- `DAY-FRAGMENT-DRIVING-GUIDE.md`: how to run and change them.
