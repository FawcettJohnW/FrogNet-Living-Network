# WorldShepherd on FrogNet: the job interface (0.32, 11 December 2026)

This page is the whole contract between a job in FrogNet's shared memory and a provider adapter outside it. It is
written for Brandon Ray Davis's offline provider workbench (v2), and it stands on its own. The code is
`worldshepherd_ram.cpp` (the job) and `ribbit_job.py` (what a worker and an adapter call), on branch
`worldshepherd-ribbit-20261124` of `github.com/FawcettJohnW/FrogNet-Living-Network`, under
`opt/frognet_semantic/ribbit/examples/worldshepherd`.

## Words used here

| word | meaning |
|---|---|
| memory | WorldShepherd's shared memory on FrogNet: one store of tuples, served by one program at a time (`worldshepherd-ram`, the RAM host). Every participant has one permanent session to it. |
| tuple | one value in the memory, named by three words: `(service, variable, instance)`. Its value is a JSON object. Each tuple has one owner, and only the owner writes it. |
| held read | a read of a family of tuples that the memory keeps open until something is written there. It is how a participant is told of a change. It returns the tuples written, or an empty list when its time ends with nothing written. |
| job | one run of one circuit at a provider. In the memory it is an object, found by its identity. |
| holder | any worker that wants the job's value: the one that first asked, or one that replaces it. |
| adapter | the program that talks to the provider. It is the only thing that submits, looks up or reads anything at the provider. |
| manager | `worldshepherd-ram`, the program that serves the memory and holds the job and ticket objects. |

## The model in five sentences

A job is a value named by its own identity. A holder asks the job for its value: the value is there, or it is not.
When it is not there, the job's own tuple says it is to be produced, and the adapter reads that. The adapter writes
what it has seen at the provider in its own tuple, and the job takes its value from that. The job keeps no
submission record, no state and no acknowledgement, so there is nothing for a replacement worker to interpret:
it asks the same job the same question.

## Identity, job ID and tag

The identity is three lines of text.

| field | meaning | rule |
|---|---|---|
| `scope` | where the job runs at the provider (project and backend, as the adapter names them) | text, one line, not empty |
| `circuit` | SHA-256 of the circuit | 64 lowercase hex digits |
| `run` | the asker's name for this run of that circuit there | text, one line, not empty |

Anyone derives the ID and the tag from the identity, before anything runs. The lines are joined by one newline
(`\n`), encoded as UTF-8, and the digests are written in lowercase hex.

    job ID = SHA-256( "worldshepherd.job.v1" \n scope \n circuit \n run )
    tag    = SHA-256( "worldshepherd.tag.v1" \n job ID )

In Python:

    import hashlib
    def job_id(scope, circuit, run):
        return hashlib.sha256("\n".join(["worldshepherd.job.v1", scope, circuit, run]).encode("utf-8")).hexdigest()
    def job_tag(job):
        return hashlib.sha256(("worldshepherd.tag.v1\n" + job).encode("utf-8")).hexdigest()

The tag is what the adapter labels the run with at the provider. The same identity always gives the same tag, so a
replacement worker derives the tag the first worker's submission carried without being told anything.

### One example

| | |
|---|---|
| scope | `fixture-project/fixture-backend` |
| circuit | `8302581bd237ac43b77b1baed44e49e6ad92f91cd36d778969991f49962b3b96` (SHA-256 of `offline-circuit-fixture-v2`, the workbench's fixture circuit) |
| run | `run-1` |
| **job ID** | `ffc9150a3ff1303c31558d6803e8197fb9715cc3f7a77cfb4d858c5cb3adb243` |
| **tag** | `70dd10cc25f9bb92270baeb477a881ed5c4503c8d7ff08cd097b63779d2433b6` |

## The tuples

| tuple | owner | value | there |
|---|---|---|---|
| `(worldshepherd, job, <job ID>)` | the job | `{"job","tag","scope","circuit","run"}` | from when the job is asked for its value and the value is not there, until the value is there |
| `(worldshepherd, provider.<adapter>, <tag>)` | the adapter | `{"provider_id","circuit"}`, and for a complete run also `"result"` and `"result_sha256"` | when the adapter writes it |
| `(jobmanager, <job ID>, value)` | the job | `{"job","tag","scope","circuit","run","provider_id","result","result_sha256","by"}` | once the job has its value; written once |

- `<adapter>` is the adapter's name in the memory. It belongs to the adapter's session, and a write to
  `provider.<adapter>` from any other session is refused.
- `result` is text. `result_sha256` is the SHA-256 of its UTF-8 bytes. A tuple whose `result_sha256` is not the
  digest of its `result` is refused.
- `by` is the adapter whose tuple the job took its value from.
- Nobody but the job writes `(worldshepherd, job, …)` or `(jobmanager, …)`. Such a write is refused.

## Asking the job for its value

One call on the caller's session. The caller needs no name and owns nothing.

    op=job  {"scope","circuit","run"}  ->  {"ok":true, "job": <job ID>, "tag": <tag>, "value": <the value> or null}

`value` is the object in the job's value tuple, or `null` when the value is not there. The first ask that finds no
value writes the job's tuple in `(worldshepherd, job)`. Asking again, by the same holder or another, is the same
question of the same object and writes nothing more.

## The held read

A holder that was answered `null` holds a read on `(jobmanager, <job ID>)`.

**An unknown job** (never asked for, asked for and not produced, or accepted by the provider and not yet seen
complete) reads as an empty list:

    []

An empty list means "not observed". It does not mean the provider has no run, and nothing may be submitted on the
strength of it.

**A completed job** reads as one tuple. This is the example job above, read from a running `worldshepherd-ram`:

    [
     {
      "id": 1,
      "variable": "ffc9150a3ff1303c31558d6803e8197fb9715cc3f7a77cfb4d858c5cb3adb243",
      "instance": "value",
      "bag": {
       "job": "ffc9150a3ff1303c31558d6803e8197fb9715cc3f7a77cfb4d858c5cb3adb243",
       "tag": "70dd10cc25f9bb92270baeb477a881ed5c4503c8d7ff08cd097b63779d2433b6",
       "scope": "fixture-project/fixture-backend",
       "circuit": "8302581bd237ac43b77b1baed44e49e6ad92f91cd36d778969991f49962b3b96",
       "run": "run-1",
       "provider_id": "provider-run-1",
       "result": "fixture-shot-counts:00=32;11=32",
       "result_sha256": "552182dab9aef59e2d1423b84b9ebcc585c6671d5859b230bb24a9a6902f149b",
       "by": "fixture-51d3eb00"
      }
     }
    ]

`id` is the tuple's number in that memory, `variable` is the job ID, `instance` is always `value`, and `bag` is the
value. `by` ends in a random token made when the adapter opened, so it differs from run to run.

## What the adapter does

1. It holds a read on `(worldshepherd, job)`. A tuple there is a job to be produced, with its tag, scope and circuit.
2. It looks the tag up at the provider.
3. When the provider shows a run under that tag, it writes its own tuple with the provider's ID for the run. When the
   run is complete it writes the tuple again with the result.
4. When the provider shows nothing, the adapter writes nothing. Whether it may submit is the adapter's decision and
   depends on the provider: it submits where the provider keys on the tag (the workbench's atomic-dedupe mode), or
   where it has established that no run exists (the fenced-absence mode). It never submits because a lookup was empty
   (the weak-lookup mode holds).

The job takes as its value the first complete run of its own circuit written under its tag. A complete run of
another circuit under the tag is not taken. A later complete run under the same tag with another provider ID changes
nothing in the job; the manager counts it (`other_complete_runs_under_a_tag` in its statistics) and names both
provider IDs in its log. The job's value says which run the job has. It does not say how many runs the provider
accepted. That count comes from the provider's own ledger, which is what the workbench's checker reads.

## When the memory is replaced

The memory can move to another machine, and the new memory starts empty. Each participant then says its own again:

- A holder's held read ends. It asks the same job again in the new memory, which writes the job's tuple there.
- The adapter writes its own tuples again, or looks the tag up at the provider again. Either order works: a complete
  run written before anybody asks is kept, and the job has its value when it is first asked.

Nothing else is restored, and no worker needs to know what another worker did.

## Running it on one machine

Linux, g++ with C++20, `liblz4-dev`, `libssl-dev`, Python 3.10 or later.

    git clone https://github.com/FawcettJohnW/FrogNet-Living-Network.git
    cd FrogNet-Living-Network && git checkout worldshepherd-ribbit-20261124
    cd opt/frognet_semantic/ribbit/examples/worldshepherd && make
    python3 harness/test_a_job_is_its_value.py --workbench DIR --say

`DIR` is the unpacked workbench. The test starts its own `worldshepherd-ram`, runs 13 checks and prints the example
above. Checks 12 and 13 put the workbench's `MockProvider` (atomic-dedupe mode) behind an adapter and replay its
lost-acknowledgement case through the memory, then its duplicate negative control, and give the provider's ledger to
`check_receipts.verify`. Measured on 11 December 2026: 13 of 13 pass; the checker counted
`{"accepted": 1, "completed": 1, "jobs": 1, "verified_claims": 1}`, and rejected the negative control with
`duplicate provider acceptance` while the job showed one value.

From Python, with `worldshepherd-ram --listen 127.0.0.1:PORT --api /FawcettInnovations.RINA.ram_interface.php`
running and `PYTHONPATH` naming this directory and its `lib`:

    import ribbit_job as J
    holder  = J.Jobs("127.0.0.1:PORT")
    adapter = J.Adapter("127.0.0.1:PORT", "fixture")

    asked = holder.ask(scope, circuit, run)          # {"job", "tag", "value": None}
    holder.held(asked["job"], wait_s=1)              # []  -- not observed
    adapter.to_be_produced(wait_s=5)                 # [{"job","tag","scope","circuit","run"}]
    adapter.says(asked["tag"], provider_id, circuit)             # the provider has the run
    adapter.says(asked["tag"], provider_id, circuit, result)     # the run is complete
    holder.value(scope, circuit, run)                # the value; held until it is there

The binding from the workbench's `Observation` to the adapter's tuple is the function `observe` in the test: a
`queued` or `running` observation is written with its provider ID, a `done` observation with its result, and
`unknown` is written as nothing.
