# Fragmentation experiment — driving guide

Run these from `opt/frognet_semantic`. Each plan writes one CSV.

```sh
python3 simulation/day_fragment_tier.py simulation/day_fragment_runs.json \
  -o simulation/results/day_fragment_results.csv
python3 simulation/day_fragment_tier.py simulation/day_fragment_loss_sweep.json \
  -o simulation/results/day_fragment_loss_sweep.csv
python3 simulation/day_fragment_tier.py simulation/day_fragment_sequence.json \
  -o simulation/results/day_fragment_sequence.csv
```

The first is the seven first runs (seconds). The loss sweep is eight variants at seven loss rates, 1,000 messages
each (about five minutes on two x86 cores). The sequence plan is nine runs of 1,000 messages (under a minute).
The results and what they show are in `DAY-FRAGMENT-RESULTS.md`.

## How a run works

The sender and the receiving handler are the two ends of one `core.channel_frame.Link`; they exchange messages of
one Role on it. Each named run starts with a `configure` message in the stream, which gives the handler its
settings and starts a new flow; the sender waits for the reply and then sends fragments. The next run can use a
different policy, numbering, size or loss rate without replacing the carrier or restarting either end.

A message of `payload_bytes` is cut into source datagrams, and the border cuts those into fragments. Every fragment
carries its real bytes. The handler draws loss for each fragment (keyed by seed, message, fragment and attempt, so a
run repeats exactly), files what survives from the numbers on the wire alone, and answers each fragment with an
acknowledgement saying whether it was accepted. After the last message the sender sends the SHA-256 of every message
and the handler compares it with what it reassembled.

## Plan file

A plan has `runs` (a list of named runs), or a `sweep`, or both. A sweep has a `base` run, a list of `variants`
(each a `name` and the settings it changes) and `vary` (settings and the values to take); every variant runs at
every combination, named `<variant>-<setting><value>`.

| Setting | Meaning |
| --- | --- |
| `policy` | What happens after a lost fragment. See the table below. |
| `numbering` | `byte`: the fragment carries the flow's byte offset modulo 2^`sequence_bits`. `packet-offset`: it carries the source datagram's number modulo 2^`sequence_bits` and a 16-bit offset inside it. Used by the policies in which the transport's number identifies the fragment. |
| `sequence_bits` | Width of that number. It is added to the fragment header and to the acknowledgement. |
| `source_mtu`, `border_mtu` | Source datagrams are divided to fit the border. Keep border at or below source. |
| `layer_size` | A size every hop of the layer carries. The source builds datagrams no larger than it, so the border has nothing to divide. 0 means the layer promises none. It cannot exceed `border_mtu`. |
| `minimum_layer`, `minimum_size` | A padding floor: pad source datagrams before border fragmentation, or pad each border fragment afterward. `none` ignores it. |
| `loss`, `seed` | Probability that a fragment is lost, and the seed of the draw. Keep both fixed across a comparison. |

| Run field | Meaning |
| --- | --- |
| `payload_bytes`, `messages` | The workload. The messages are one flow, numbered continuously. |
| `retry_limit` | Rounds a message may take before the sender gives it up. |
| `window` | Messages outstanding at once, counted from the oldest one not yet through. 1 sends one message at a time. |
| `rtt_ms`, `bandwidth_kbps` | The modeled path, default 100 ms and 512 kb/s. |

| Policy | After a lost fragment |
| --- | --- |
| `ip-drop` | Nothing is sent again. The message fails. |
| `whole-retry` | The whole message is sent again under new identifications until one round arrives complete. |
| `datagram-retry` | The source datagram that lost a fragment is sent again under a new identification. The receiver cannot combine its fragments with the earlier ones. |
| `datagram-retry-keep` | The same datagram is sent again, identified by the transport's sequence number, so the receiver keeps what already arrived. |
| `selective-repair` | Only the missing fragments are sent again, on their original boundaries. |
| `reslice-repair` | Each missing range is divided in two and sent under new offsets. The halves do not overlap anything held. |
| `overlap-repair` | One source datagram's worth is sent starting at the first byte not acknowledged, as TCP without selective acknowledgement does. Its boundaries are not the original ones and it overlaps bytes already held. Byte numbering only. |

## Columns

`delivered` and `failed` are what the sender concluded from the acknowledgements. `receiver_verified` is how many
messages the receiver reassembled with the right SHA-256, and `delivered_wrong` how many the sender believed
delivered that the receiver did not have right. `fragment_attempts`, `simulated_wire_bytes`, `modeled_ack_bytes`,
`rounds`, `wire_bytes_per_useful_byte` and `sends_per_delivered_message` are the cost.

At the receiver: `duplicate_bytes` arrived for ranges already held; `exact_duplicates` are fragments that were
entirely already held; `partial_overlaps` are fragments that had to be trimmed (part held, part new);
`conflicting_overlaps` are overlaps whose bytes differed from the bytes held; `max_ranges_held` is the most separate
ranges held for one message; `orphan_bytes` were held under an identification whose datagram never completed;
`misplaced_fragments` were filed somewhere other than where the sender cut them.

`sequence_space_bytes` is how much flow one trip round the sequence space covers, `flow_wraps` how many times this
flow went round it, and `outstanding_bytes` the most flow the window lets be outstanding.

`boundary_changes` counts retransmissions that redrew boundaries: splits under `reslice-repair`, repair datagrams
under `overlap-repair`. `modeled_goodput_kbps` adds the serialization of fragment and acknowledgement bytes at
`bandwidth_kbps` to one `rtt_ms` per round. `carrier_seconds` is wall time on the channel frame and is diagnostic.

## What the numbers describe

The TCP socket under the channel frame is carriage. Loss is applied by the handler to experimental fragments, each
drawn independently. The byte counts are the experimental header (28 bytes, plus the sequence number where the
transport's number identifies the fragment, plus 2 for the offset under `packet-offset`), the data and any padding;
they do not include TCP, WireGuard or channel-frame overhead. Acknowledgements are per fragment, exact and never
lost, and their bytes are modeled (12 plus the sequence number, plus 2 under `packet-offset`).
