# One write by a Role's Admin, kept by each machine that hosts the Role's memory

28 November 2026. Branch `communicator-keys-20261124`, the one branch for every thread (AI_READ_FIRST 10c.2), on top of
r56 (35f3f82). The work was built on ca71796 and merged into the branch; the merge changed no node file of either.
Build `channel-setting-kept-by-each-memory-host-v12-20261128e`.

## What was asked

John Fawcett's statement of work "Opportunistic Admin State Propagation", 28 November 2026: an authorized admin app
writes an admin tuple; each machine maintains its own local admin tuple from the latest value in the admin tuple
family, by a scan and a held read; nothing is sent to individual machines; a change is not missed between the scan
and the held read; when the RAM is unavailable or moves, the machine scans again and holds again; the handler does
nothing but maintain the local tuple.

His answers the same day, to what the statement left open:

- The family is a Role's channel setting, the tuple (channel, setting, `<Role>`): what `channel_admin.py` and the
  Security tab write.
- After a move: "It writes its own first, then checks for more recent versions."
- The stamp: "The tuple has an envelope and in that is the database timestamp."
- Which machines keep a local tuple: "Local tuple means you write it to the ram you own."

## The words used here

- A **Role** is a service. A **memory of a Role** is an application memory named `<team>Host.<app>` or
  `<app>Host.frognet`; the machine its name is at in the hosts file **hosts** it, in that machine's own store.
  A Role can have several memories on several machines.
- A Role's **setting** is how its traffic is carried: protocol, key number, algorithm. It is one tuple in each memory
  of the Role. A tuple is one **cell** for each machine that wrote it.
- An **end** is a daemon or a proxy on a node. Every end already holds a read on each memory of each Role its hosts
  file names, and takes the newest setting among them.
- A **stamp** orders settings: (the envelope's database timestamp, the cell's id in that store, the memory's name).

## What was built

Until this build the Admin's tool wrote the setting into every memory of the Role, one write to each machine.

1. **The Admin makes one write**, into one memory of the Role (`core/channel_setting.py` `write`).
2. **Each machine that hosts a memory of the Role keeps its own cell there** at the newest setting among the Role's
   memories (`_keep_local`), when a read its ends already hold returns. Nothing else is done there. The same
   setting with the same stamp is not written again.
3. **A host's copy carries the stamp of the Admin's write** in its value (`"stamp"`). Its own envelope says when the
   copy was made; without the carried stamp, a machine that had been away and wrote the old setting it held would
   be the newest cell there is. Equal timestamps are settled by the cell's id, then the memory's name.
4. **Its own first.** A machine that comes to host a memory reads its own memory first and writes what it holds, with
   the stamp it had; then the reads on the Role's other memories return and a newer one replaces it.
5. **A store whose clock is behind.** The Admin's machine reads the newest stamp among the Role's memories before it
   writes. If the store stamps the write no later than that, the write carries a stamp one second past it. This goes
   beyond "the database timestamp": by the stores' clocks alone, an Admin's write into a store with an old clock (a
   node that started with no network) loses to the setting it replaces, on every machine.

The scan and the held read are one call that already existed: `frognet_held.wait_change(service, memory, seen)`
answers with the rows as they are whenever they are not the rows the caller last saw. So a write made after a
machine's read and before its next hold is answered at once by that hold (run flat, step 2: 0.01 s).

## What the runs found and what was changed for it

1. **Removing "the older cell" lost a write.** The Admin's write removed the cells other machines had written before
   it. The Admin read the memory, the host rewrote its own cell with the new setting, and the Admin then removed
   that cell by its id. No machine removes another machine's cell now; the setting is the cell with the newest
   stamp.
2. **A hold on a memory whose machine was away was retried 40 times a second**, by its own attempt: the event for
   trying again was "this process next using the channel", and in a node's proxy the hold's own request is that.
   With the reads and reports made beside it, C dialled A 1,513 times in the 15 s they were apart, and
   `core/not_frognet`, counting the failures, marked A not FrogNet just after the merge had flushed its marks. C
   never dialled A again. Now such a hold waits for the merge or for a connection with that machine to open, a
   memory whose hold is waiting is left out of reads and reports (`[A_HOLD_NOT_TAKEN_IS_HELD_WHEN_ITS_MACHINE_ANSWERS_V1]`).
   Which failure waits for what: a hold the machine did not answer (connection refused, no route, timed out, a
   `not_frognet` mark, no connection) is tried once more at this process's next use of the channel and after that
   only at the merge or at a connection opening with that machine. A hold the machine answered and refused (an
   HTTP 4xx or 5xx) is tried at every next use of the channel, as before: two HTTP 502 in a row at a node's start
   must not leave the hold waiting for a merge that is not coming.
3. **After ten seconds apart, two machines could not read each other's Role memory at all.** The frame connection
   had ended at one end; the TCP session under it had not. The new frame connection on the same session started
   its sequences again and the far end kept its old ones: "a frame on sequence 255, which nothing has named", on
   every request, until a process was restarted. Now the session ends with the frame connection it carried
   (`[A_FRAME_CONNECTION_THAT_ENDED_ENDS_ITS_SESSION_V1]`, `proxy/transport_semantic.py`).
4. **The simulator's merge.** After a merge the harness rewrites each machine's hosts file once more, "as by its own
   merge", and that merge did not begin with the flush of `not_frognet` a real merge begins with. It does now
   (`simulation/wire_between_machines_tier.py`).
5. **The Roles tier could not read a program's answer** when another thread of that program printed a line at the
   same moment: the two arrived as one line and the tier's json reading stopped with "Extra data" (the chat step,
   "the client that answers ended by itself", failed for it). The tier reads the answer and prints what followed
   it (`simulation/roles_exercise_tier.py`).
6. **An end's report refused because the Role had just been sealed was never written again.** About one run of the
   Roles exercise in ten: the Admin sealed a Role; an end held the new setting, and its node's proxy held it too
   but was 57 ms from sealing with it. The end's report went out unsealed, the memory's daemon refused it (403
   `[SEALED_AT_NUMBER n]`), and the report was owed to "a held read of this end next returning". None did, and the
   Admin's command waited its 60 s and counted the end behind. The hold already treats that refusal as its event
   and holds again at once; the report now does the same, three times at most
   (`[A_REPORT_REFUSED_FOR_THE_SEAL_IS_WRITTEN_AGAIN_V1]`, `core/channel_setting.py`). For it, `core/frognet_tuples.py`
   keeps the text of a thread's last refused write (`last_put_failure()`); `put()` itself is unchanged.
7. **The simulator's hosts file could be read empty.** The harness and its elector wrote a machine's hosts file with
   `open(..., "w")`, which empties the file before writing. The ControlRam's php read it in between, answered a
   hold HTTP 503 "contains no host entries", and the full test waited for good on a change that was never made.
   The file is now written over and then cut to length (`[A_HOSTS_FILE_IS_NEVER_SEEN_EMPTY_V1]`).
8. **The gate threw away what a failing tier said.** Found here and, the same day, in the thread that made r56;
   the branch has that thread's change (`[A_FAILED_STEP_KEEPS_WHAT_IT_SAID_V1]`: `/tmp/run_all.<step>.last.txt`, and
   a FAIL line names the file). Items 6 and 7 were found from kept output.

## The run report: each machine's own cell and its stamp

`simulation/admin_state_tier.py --run all`, 28 checks, all pass. Machines are network namespaces, each with a node's
own daemon, proxy, api.php and store; the Admin's command is `channel_admin.py set`, as typed on a node. Every
machine is told `auto`, as the nodes are. The whole output: `logs/admin-state-run-report.txt`.

The tables below are from the run made before the merge into the branch. `logs/admin-state-run-report.txt` is the
run on the merged code: the same 28 checks, the same settings in the same cells, later database times.

**Run flat.** One segment: Seattle5, Seattle3B, New-York-1. The Role units has unitsHost.alpha on Seattle5 and
unitsHost.bravo on Seattle3B.

    0. before any write
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    Seattle5     unitsHost.alpha      (no cell)
    Seattle3B    unitsHost.bravo      (no cell)

    1. after one write by the Admin on New-York-1 (set units --protocol chorus)
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    Seattle5     unitsHost.alpha      {"driver": "chorus"}                                             [1795895244, 7, 'unitshost.alpha']
    Seattle3B    unitsHost.bravo      {"driver": "chorus"}                                             [1795895244, 7, 'unitshost.alpha']

    2. after the Admin on Seattle5 wrote tcp
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    Seattle5     unitsHost.alpha      {"driver": "tcp"}                                                [1795895245, 8, 'unitshost.alpha']
    Seattle3B    unitsHost.bravo      {"driver": "tcp"}                                                [1795895245, 8, 'unitshost.alpha']

    3a. Seattle3B away, after three writes (its store still holds what it had)
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    Seattle5     unitsHost.alpha      {"driver": "openqasm", "number": 3523065878649482877, "protection": "aes-256-gcm", "step": 1} [1795895250, 8, 'unitshost.alpha']
    Seattle3B    unitsHost.bravo      {"driver": "tcp"}                                                [1795895245, 8, 'unitshost.alpha']

    3b. after Seattle3B reconnected
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    Seattle5     unitsHost.alpha      {"driver": "openqasm", "number": 3523065878649482877, "protection": "aes-256-gcm", "step": 1} [1795895250, 8, 'unitshost.alpha']
    Seattle3B    unitsHost.bravo      {"driver": "openqasm", "number": 3523065878649482877, "protection": "aes-256-gcm", "step": 1} [1795895250, 8, 'unitshost.alpha']

    4. after an OLD setting (tcp, stamped [1, 1, unitshost.alpha]) was written late into unitsHost.bravo, as from New-York-1
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    Seattle5     unitsHost.alpha      {"driver": "openqasm", "number": 3523065878649482877, "protection": "aes-256-gcm", "step": 1} [1795895250, 8, 'unitshost.alpha']
    Seattle3B    unitsHost.bravo      {"driver": "openqasm", "number": 3523065878649482877, "protection": "aes-256-gcm", "step": 1} [1795895250, 8, 'unitshost.alpha']

    5a. after unitsHost.bravo moved to New-York-1 (no Admin wrote)
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    Seattle5     unitsHost.alpha      {"driver": "openqasm", "number": 3523065878649482877, "protection": "aes-256-gcm", "step": 1} [1795895250, 8, 'unitshost.alpha']
    New-York-1   unitsHost.bravo      {"driver": "openqasm", "number": 3523065878649482877, "protection": "aes-256-gcm", "step": 1} [1795895250, 8, 'unitshost.alpha']

    5b. after one more write by the Admin, on Seattle3B (set units --new-key)
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    Seattle5     unitsHost.alpha      {"driver": "openqasm", "number": 220674600505267041, "protection": "aes-256-gcm", "step": 2} [1795895257, 101, 'unitshost.alpha']
    New-York-1   unitsHost.bravo      {"driver": "openqasm", "number": 220674600505267041, "protection": "aes-256-gcm", "step": 2} [1795895257, 101, 'unitshost.alpha']

What each step shows:

- 1: one write, made on New-York-1, which hosts no memory. Both hosts hold it 1.0 s after the command began, with one
  stamp. Seattle3B, which was not written to, wrote its own cell itself.
- 2: a program on Seattle3B read the setting; the Admin wrote; the program's held read, taken after the write with
  what it had read, returned in 0.01 s with the new setting.
- 3a, 3b: Seattle3B was killed and three settings were written without it. Back, it took the last of the three 0.3 s
  after the merge, with that write's stamp. Seattle5 did not go back to what Seattle3B returned with.
- 4: an old setting written late into unitsHost.bravo replaced nothing and caused no write.
- 5a: the memory unitsHost.bravo moved to New-York-1 and no Admin wrote. New-York-1 wrote its own cell from what it
  held, with the setting's own stamp, 0.2 s after the merge.
- 5b: one more write by the Admin, made on Seattle3B, reached both hosts.

**Run split.** The chain A - B - C. units has unitsHost.alpha on A and unitsHost.charlie on C. B is killed: A and C
are apart, each with its own ControlRam, both still running.

    0. whole: after the Admin on B wrote (set units --protocol chorus)
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    A            unitsHost.alpha      {"driver": "chorus"}                                             [1795895268, 5, 'unitshost.alpha']
    C            unitsHost.charlie    {"driver": "chorus"}                                             [1795895268, 5, 'unitshost.alpha']

    1. apart: each side after its own Admin's write
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    A            unitsHost.alpha      {"driver": "tcp"}                                                [1795895271, 6, 'unitshost.alpha']
    C            unitsHost.charlie    {"driver": "openqasm"}                                           [1795895273, 18, 'unitshost.charlie']

    2. merged
    machine      its memory           its own cell: the setting                                        stamp (database time, cell id, memory)
    A            unitsHost.alpha      {"driver": "openqasm"}                                           [1795895273, 18, 'unitshost.charlie']
    C            unitsHost.charlie    {"driver": "openqasm"}                                           [1795895273, 18, 'unitshost.charlie']

Apart, an Admin on A's side wrote tcp and, two seconds later, an Admin on C's side wrote openqasm. B returned, the
merge ran, and 0.3 s later A held C's side's setting, with its stamp. The same run with each side sealing the Role
under a key of its own (`--side-a=--seal --side-c=--seal`) ends the same way.

## The rules alone

`core/test_memory_host_keeps_newest_setting_oracle.py`, 25 checks: three machines over stand-in stores whose clocks the
oracle sets. One write; nothing rewritten on a second read; a machine away for three writes; its own first with the
old stamp, and the others not going back; an older and a duplicate cell; equal timestamp and id in two memories
(every machine picks the memory whose name sorts last, whichever is read first); a store whose clock is behind; a
split with an Admin on each side; no cell removed by anyone. A report refused for the seal: written again at once,
three times at most; refused for another reason: once, and owed.

## What was run

| What | Result |
|---|---|
| the rules, `core/test_memory_host_keeps_newest_setting_oracle.py` | 25 of 25 |
| between machines, `simulation/admin_state_tier.py --run all` (`logs/admin_state_tier-run-all.txt`; the tables are `logs/admin-state-run-report.txt`) | 28 of 28 |
| the Roles exercise, machines told `auto`, twelve times after item 6 (`logs/roles-exercise-told-auto-twelve-runs-after.txt`) | twelve passes; before it, one run in about ten failed |
| the full test for a real network, three times after item 7 | three passes |
| the whole gate on the merged tree, `simulation/run_all.py` (`logs/run_all-merged-admin-state-20261128.txt`) | 37 steps pass, 2 do not: Ribbit-LISP (it needs lispers.net, which is not in the tree) and the door tier, which could not read its starting commit in a shallow clone |
| the door tier alone, with the commit fetched (`logs/door_semantic_tier-alone.txt`) | pass |

Before the merge the gate was run three times on this work alone. The step with every hardware topology (now out of
the gate with Homa) failed in two of them, in one topology, on "Lost connection to MySQL server during query" in the
door's calls, and passed 20 of 20 alone; nothing of the Role's setting is in that failure.

## What is handed over

Four text files of a node changed against r56 and no binary, so the node's file is one plain script, the same for
every machine type: `frognet-update-admin-state-on-r56-20261128e.sh`, run as `sudo bash /tmp/<that file>` on every
node of the network. It changes the four or none (a file that is not r56's stops it, and it says which), saves the
old ones under `/var/backups/frognet/`, and restarts `frognet-daemon` and `frognet-proxy`. Until every node has it,
an end still on r56 ignores the copy of a setting that a changed node keeps (the copy carries the stamp, which
r56 counts into the check). The next r-build of the installer from this branch carries the same files.

## Not in this build

- The Communicator's own memory (comms-ram) and the Android and Windows apps' copy of the channel code
  (`Channel.java`, `channel.hpp`) read and write the setting as before.
- Not run on a real node.
