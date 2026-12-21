# WorldShepherd on FrogNet: the job interface (0.38, 12 December 2026)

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
| identity | the JSON data the job's tuple points to. It is the whole of what the job is. |
| holder | any worker that wants the job's value: the one that first asked, or one that replaces it. |
| adapter | the program that talks to the provider. It is the only thing that submits, looks up or reads anything at the provider. |
| manager | `worldshepherd-ram`, the program that serves the memory and holds the job and ticket objects. |

## The model in five sentences

A job is a value named by its own identity. A holder asks the job for its value: the value is there, or it is not.
When it is not there, the job's own tuple says it is to be produced, and the adapter reads that. The adapter writes
what it has seen at the provider in its own tuple. The jobs hold one read on all the adapters' tuples; each tuple
carries its job's tag, so the job is told directly and takes the first complete run as its value. The job keeps no
submission record, no state and no acknowledgement, so there is nothing for a replacement worker to interpret:
it asks the same job the same question.

## Identity, job ID and tag

The identity of a job is the JSON data its job tuple points to. It is one JSON object, and whoever asks for the job
says what is in it. WorldShepherd names no field of it and reads none. Two askers that give the same data are asking
for the same job. One more field, or one different value, is another job.

Anyone derives the ID and the tag from the identity, before anything runs.

    canonical = the identity as JSON text: keys in order, no spaces, ASCII
    job ID    = SHA-256( "worldshepherd.job.v1" \n canonical )
    tag       = SHA-256( "worldshepherd.tag.v1" \n job ID )

The digests are written in lowercase hex. In Python:

    import hashlib, json
    def canonical(identity):
        return json.dumps(identity, sort_keys=True, separators=(",", ":"))
    def job_id(identity):
        return hashlib.sha256(("worldshepherd.job.v1\n" + canonical(identity)).encode("ascii")).hexdigest()
    def job_tag(job):
        return hashlib.sha256(("worldshepherd.tag.v1\n" + job).encode("ascii")).hexdigest()

Three rules keep the text the same from every program:

- A number in the identity is a whole number. Any other number is refused.
- A key appears once in its object.
- The identity's top-level keys are ASCII. Keys below the top level, and all values, may be any text.

The tag is what the adapter labels the run with at the provider. The same identity always gives the same tag, so a
replacement worker derives the tag the first worker's submission carried without being told anything.

### One example

The identity, with the workbench's fixture circuit (the SHA-256 of `offline-circuit-fixture-v2`). The field names are
the asker's choice; these follow the workbench's `Job`.

    {"scope": "fixture-project/fixture-backend",
     "circuit_sha256": "8302581bd237ac43b77b1baed44e49e6ad92f91cd36d778969991f49962b3b96",
     "run": "run-1"}

Its canonical text, on one line:

    {"circuit_sha256":"8302581bd237ac43b77b1baed44e49e6ad92f91cd36d778969991f49962b3b96","run":"run-1","scope":"fixture-project/fixture-backend"}

| | |
|---|---|
| **job ID** | `0e02a15eb70968d0748fbc317e3bfa18a5def982c2e7e369df29548364a5a96b` |
| **tag** | `e6360fa76451b76df34cf2af7f4d7864421eaa16bf05fe8898e0f8027886c50a` |

## The tuples

| tuple | owner | value | there |
|---|---|---|---|
| `(worldshepherd, job, <job ID>)` | the job | the identity, and nothing else | from when the job is asked for its value and the value is not there, until the value is there |
| `(provider, <adapter>, <tag>)` | the adapter | `{"provider_id"}`, and for a complete run also `"result"` and `"result_sha256"` | when the adapter writes it |
| `(jobmanager, value, <job ID>)` | the job | `{"job","tag","identity","provider_id","result","result_sha256","by"}` | once the job has its value; written once |

- `<adapter>` is the adapter's name in the memory. It belongs to the adapter's session, and a write under that name
  from any other session is refused.
- `(provider)` is one family: everything every adapter has said about every job. The jobs hold one read on it, from
  the moment the memory starts. A write there carries its tag, and the job of that tag is told, whether or not
  anybody has asked for that job yet. A waiting job holds nothing of its own.
- `(jobmanager, value)` is one family: every job's value. A holder reads one job by naming its ID, or all its jobs
  with one read on the family, where each tuple carries its job's ID.
- `result` is text. `result_sha256` is the SHA-256 of its UTF-8 bytes. A tuple whose `result_sha256` is not the
  digest of its `result` is refused.
- `by` is the adapter whose tuple the job took its value from.
- Nobody but the job writes `(worldshepherd, job, …)` or `(jobmanager, …)`. Such a write is refused.

## Asking the job for its value

One call on the caller's session. The caller needs no name and owns nothing.

    op=job  <the identity>  ->  {"ok":true, "job": <job ID>, "tag": <tag>, "value": <the value> or null}

The body of the call is the identity itself.

`value` is the object in the job's value tuple, or `null` when the value is not there. The first ask that finds no
value writes the job's tuple in `(worldshepherd, job)`. Asking again, by the same holder or another, is the same
question of the same object and writes nothing more.

## The held read

A holder that was answered `null` holds a read on `(jobmanager, value, <job ID>)`.

**An unknown job** (never asked for, asked for and not produced, or accepted by the provider and not yet seen
complete) reads as an empty list:

    []

An empty list means "not observed". It does not mean the provider has no run, and nothing may be submitted on the
strength of it.

**A completed job** reads as one tuple. This is the example job above, read from a running `worldshepherd-ram`:

    [
     {
      "id": 1,
      "variable": "value",
      "instance": "0e02a15eb70968d0748fbc317e3bfa18a5def982c2e7e369df29548364a5a96b",
      "bag": {
       "job": "0e02a15eb70968d0748fbc317e3bfa18a5def982c2e7e369df29548364a5a96b",
       "tag": "e6360fa76451b76df34cf2af7f4d7864421eaa16bf05fe8898e0f8027886c50a",
       "identity": {
        "circuit_sha256": "8302581bd237ac43b77b1baed44e49e6ad92f91cd36d778969991f49962b3b96",
        "run": "run-1",
        "scope": "fixture-project/fixture-backend"
       },
       "provider_id": "provider-run-1",
       "result": "fixture-shot-counts:00=32;11=32",
       "result_sha256": "552182dab9aef59e2d1423b84b9ebcc585c6671d5859b230bb24a9a6902f149b",
       "by": "fixture-1c0c5e0d"
      }
     }
    ]

`id` is the tuple's number in that memory, `variable` is always `value`, `instance` is the job ID, and `bag` is the
value. `by` ends in a random token made when the adapter opened, so it differs from run to run.

## What the adapter does

1. It holds a read on `(worldshepherd, job)`. A tuple there is a job to be produced: the tuple's name gives the job ID,
   the tag is derived from that, and the tuple's value is the identity, which says what to run.
2. It looks the tag up at the provider.
3. When the provider shows a run under that tag, it writes its own tuple with the provider's ID for the run. When the
   run is complete it writes the tuple again with the result. It writes a run once. It may also write a run it
   already knows before any job tuple asks for it: the job keeps the first complete run said under its tag and has
   its value as soon as a holder asks.
4. When the provider shows nothing, the adapter writes nothing. Whether it may submit is the adapter's decision and
   depends on the provider: it submits where the provider keys on the tag (the workbench's atomic-dedupe mode), or
   where it has established that no run exists (the fenced-absence mode). It never submits because a lookup was empty
   (the weak-lookup mode holds).

The job takes as its value the first complete run it is told of under its tag. The tag is derived from the whole
identity, so a run under the tag is a run of that job. A later complete run under the same tag changes nothing in
the job. Every adapter's tuple stays in the memory, so anyone can read all of them. The job's value says
which run the job has. It does not say how many runs the provider
accepted. That count comes from the provider's own ledger, which is what the workbench's checker reads.

## When the memory is replaced

The memory can move to another machine, and the new memory starts empty. A call made when the RAM is not available
fails at once with `ribbit.RamNotAvailable` (0.40): `Job.value()`, `Jobs.all()` and an adapter's calls do not wait
for a RAM. The caller chooses what to do. To go on, it calls `ram.held_until_served()`, which holds a read on where
the RAM is served and returns when it is served somewhere, and then makes its call again. Each participant then
says its own again:

- A holder's held read ends with `RamNotAvailable`. It asks the same job again in the new memory, which writes the
  job's tuple there.
- The adapter writes the tuples it wrote before, first, from its own copy of them (`ribbit_job.Adapter` does this).
  A job whose run it had already written has its value as soon as a holder asks, and is never listed to be produced.
- For a job it had not written about, the adapter reads the job's tuple there, looks the tag up at the provider, and
  writes what the provider shows.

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
    ram     = J.Ram("127.0.0.1:PORT")
    job     = J.Job(ram, identity)                   # job.id, job.tag
    adapter = J.Adapter("127.0.0.1:PORT", "fixture")

    job.ask()                                        # None: its value is not there
    job.held(wait_s=1)                               # []  -- not observed
    ram.values(wait_s=1)                             # every job's value, one read; each tuple carries its job ID
    adapter.to_be_produced(wait_s=5)                 # [{"job", "tag", "identity"}]
    adapter.says(job.tag, provider_id)               # the provider has the run
    adapter.says(job.tag, provider_id, result)       # the run is complete
    job.value()                                      # the value; held until it is there

The binding from the workbench's `Observation` to the adapter's tuple is the function `observe` in the test: a
`queued` or `running` observation is written with its provider ID, a `done` observation with its result, and
`unknown` is written as nothing.
