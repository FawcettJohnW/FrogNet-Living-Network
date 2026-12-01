# What can hold up the rest of a node: an audit of the proxy, the daemon and the other services

1 December 2026, branch `worldshepherd-ribbit-20261124` at `78eb3e77`. John: "You are sure you checked the proxy and
other services and there are no big loops or other sections that are going to block the rest of the system from
doing things". This is what was checked, how, what it found, and what was not checked. Nothing in the tunnel
daemon, discovery or routing was changed.

## 1. Locks held across something that can wait

`docs/results-blocking-audit-20261201/scan_locks.py` reads the syntax tree of every running Python file under `proxy`,
`daemon`, `core`, `internet_tunnels_v3`, `discovery` and `frognet_route` and lists each `with <lock>:` whose body
calls a socket, a subprocess, the database, a sleep, a wait or a join. 20 blocks; each was read.

None holds a lock across a wait in steady state:
- `daemon/engine/data_cache.py:260`, `daemon/cache/semcache_db.py:440` and `:736`, `proxy/cache/semcache_db.py:530`:
  the database is asked under a lock once, the first time (the wiring check, the tables made), and the answer is kept.
- `daemon/engine/session.py:97`, `proxy/transport_semantic.py:236`: `getEth0Address` is run under a lock, with a 5 s
  limit, until it has given a real address once; after that the lock is not taken.
- `internet_tunnels_v3/poll.py:536`: bringing a WireGuard interface up is one at a time, by design.
- the rest are string joins and dictionary reads the scan could not tell from waits.

## 2. What holds the interpreter under load

A Python process runs one thread at a time, so the question for the proxy and the daemon is what holds the
interpreter. `py-spy record --gil` (only the thread that holds it is sampled), 200 samples a second for 170 s, on two
proxies and three daemons while `simulation/wire_between_machines_tier.py --transport chorus --topology
topo_dual_wg_transit_bridge` ran (frames of 1,000 to 3,000,000 characters each way, the door's calls, every pair).

| | Share of the time a thread held the interpreter | Largest single holders, as a share of that |
|---|---|---|
| proxy | 4.4% | starting a thread 8.6%; JSON encode and decode 5.8%; `store_templates` 5.9% |
| daemon | 2.5% | `HttpClient.request` 11.8%; `Condition.notify` 6.4%; JSON decode 4.8% |

Nothing holds the interpreter for a share that matters at this load: it is free more than 95% of the time in both.
What this does not show is the longest single stretch a thread held it, only shares over 170 s, and the load is the
simulator's, not a node's busiest hour.

The proxy starts a thread for every request (`FrogNetProxyServer(ThreadingMixIn, HTTPServer)`), and that is its
largest single holder.

## 3. Programs started and waited for, with no limit on the wait

A service that starts another program and waits for it is stopped for as long as that program runs.

| | Programs started | With no time limit |
|---|---|---|
| `internet_tunnels_v3` (the tunnel daemon) | 39 | 36 |
| `discovery` | 30 | 27 |
| `proxy` | 9 | 2 (both in `proxy_metrics.py`) |
| `daemon` | 2 | 1 (`daemon/util/ip.py:33`) |
| `core` | 5 | 1 (`core/transport_file_watch.py:75`) |
| `frognet_route` | 1 | 1 |

This is the one real exposure found. If `wg`, `ip` or a script the tunnel daemon or discovery starts does not
return, the thread that started it waits for ever, and for the tunnel daemon that is the loop that elects and
applies. It has not been seen to happen; it is what the code allows. The proxy's launches on the request path
(`ip route get`, the local addresses) have a 5 s limit and are cached.

## 4. Not checked

- The tunnel daemon and discovery running: the simulator here does not run them with WireGuard, so they were read,
  not profiled.
- `fdf-ram` and the WorldShepherd RAM host beyond their drain loops (which yield since today), and `fdf-app`.
- Apache and PHP on a node, `frogtorch-ram`, and anything outside this tree.
- The longest single stretch a thread holds the interpreter, on a node under its real load. `py-spy record --gil`
  on a node's proxy and daemon during a 400,000-ticket race would show it.
