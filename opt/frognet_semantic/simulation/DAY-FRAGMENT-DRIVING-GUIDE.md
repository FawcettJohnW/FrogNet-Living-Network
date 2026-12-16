# Fragmentation experiment — driving guide

Run this from `opt/frognet_semantic`:

```sh
python3 simulation/day_fragment_tier.py simulation/day_fragment_runs.json \
  -o simulation/results/day_fragment_results.csv
```

Edit the JSON **before** a run. Each named run changes the handler's settings
in-band on the same CroakOS channel-frame connection; it waits for a configured
reply before sending data. The handler runs at the receiving end of that Role.
The next run can use a different policy, minimum size, sequence width, MTU or
loss rate without replacing the carrier or restarting either endpoint.

| Input | Meaning |
| --- | --- |
| `policy` | `ip-drop` loses the whole message on a missing fragment; `whole-retry` resends all fragments; `selective-repair` resends missing fixed-boundary fragments; `reslice-repair` splits missing byte ranges and sends the halves under new offsets. |
| `source_mtu`, `border_mtu` | Source packets are divided to fit the border. Keep border at or below source. |
| `minimum_layer`, `minimum_size` | Pad source datagrams before border fragmentation, or pad each border fragment afterward. `none` ignores minimum size. |
| `sequence_bits` | Adds ceil(bits/8) bytes to the selective repair fragment header; reports if an outstanding message spans its sequence space. |
| `loss`, `seed` | Deterministic fragment loss keyed by seed, message, fragment index and attempt number. Keep both fixed across policy comparisons. |
| `payload_bytes`, `messages`, `retry_limit` | Workload and maximum rounds per message. Keep fixed for a comparison. |
| `rtt_ms`, `bandwidth_kbps` | Optional modeled path, default 100 ms and 512 kb/s. The same values belong in compared runs. |

Compare `delivered`, `failed`, `fragment_attempts`, `simulated_wire_bytes`,
`rounds`, `boundary_changes`, `modeled_goodput_kbps`, and `sequence_wrap_within_message` in the CSV. First compare the
four policies with all other settings fixed. Next vary the minimum at the
source or border; then vary sequence width; finally repeat under several loss
rates and border MTUs. Save one CSV per parameter sweep.

This is an **experimental protocol inside the CroakOS channel frame**. The
TCP socket is carriage, so physical packet loss is not measured. The receiver
handler applies deterministic loss to experimental fragments; the sender's
repair decisions follow the ACKs returned through the same channel. The CSV's
wire byte count describes experimental fragment headers and padding, not TCP,
WireGuard or channel-frame overhead. Modeled time adds fragment/ACK serialization
and one RTT per feedback round; it does not model queuing, pipelining or real
TCP behavior. `carrier_seconds` is diagnostic wall time. The reslicing policy changes byte boundaries
on retransmission. The handler's acknowledgements identify experimental
fragments; extending it to independently reassemble ranges and to test sequence
wrap under sustained flight is the next experiment, not a result of this one.
