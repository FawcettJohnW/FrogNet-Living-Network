# When a machine comes back to a Role

`[A_MACHINE_THAT_COMES_BACK_WAITS_FOR_ITS_ADMIN_V1]`, fdf-app r83, 23 December 2026. This describes the code as it is.

Each Role says what happens to a machine that comes back to it after a restart or a split. It is a setting of the Role,
so one machine can be let into one Role and wait in another.

| `reconnect` | What happens to a machine that comes back |
|---|---|
| `admit` (as installed) | It is let in, as before this release |
| `quarantine` | It is isolated from the Role until the Role's administrator approves it |

## What says who is in

The Role's one configuration, which only its administrator can sign, carries both parts:

    "reconnect": "quarantine"
    "admitted":  {"n": 7, "machines": {guid: FrogNetHost address}}

Approving a machine is a new configuration with a longer list and a higher `n`. There is no other record. Every member
checks the signature, keeps the configuration, and writes it again after a merge, as it always has. No machine, the
SystemRam's included, can write an approval.

Who left since the list was signed is each member's own knowledge, in `/opt/fdf/var/<role>.left`. A machine left when:

- its capability tuple was in the SystemRam and is not;
- its capability tuple says another start of its service (`joined`) than before;
- the SystemRam moved, and it has not said it is here in two of the minutes in which every machine says so;
- it says so itself: a service that starts counts its own machine out and removes its capability tuple first.

A machine takes part when the list names it, with that address, and it has not left since. A list with a higher `n`
starts again with nobody left. Each machine says whom it counts out in its capability tuple (`out`), which is also the
event every election runs on.

## Where it is enforced

| Where | What |
|---|---|
| `core/app_hosts.py` | a machine that waits is no candidate to serve the Role's RAM |
| `ribbit/cpp/src/ram_host.cpp` | a session from an address not in `RIBBIT_ADMITTED` is refused, and one whose machine is taken off is ended (SIGHUP) |
| `core/role_stream.py` | the same at the daemon, for a Role whose traffic shares the framed connection: the RAM host behind sees only this machine's address |

An address stands for its /24: a machine and what is on its LAN. A Role served by a RAM host that is not built on
`ram_host.cpp` and does not share the transport is enforced by the election only.

## Splits and restarts

- **A split.** Each half counts the other's machines out and runs the Role on its own.
- **The merge.** Neither half enters the other's RAM or wins its election. The half with more machines in is the Role;
  the others are shown as waiting. One approval is one list, so every machine then sees the same Role.
- **Every machine restarts.** All wait and the Role has no RAM. The configuration is in the ControlRam, which is not
  this Role's, so the administrator can approve. The first machine approved serves the RAM.
- **The RAM or the SystemRam moves and nobody left.** Nothing changes.

## The administrator

In the Role Admin app: General, "Machines that come back". From a console on any machine that has the Role:

    fdf-app reconnect ROLE quarantine --admin USER:PASSWORD
    fdf-app waiting ROLE
    fdf-app approve ROLE all --admin USER:PASSWORD
    fdf-app approve ROLE MACHINE... --admin USER:PASSWORD

Setting `quarantine` signs a list of the machines that are in the Role at that moment. A machine that installs the
Role later waits like any other. Restarting a machine's Role service, an upgrade included, is a restart.

## Why it is not a tuple for each approval

The first design had the SystemRam write a mark on a waiting machine's tuple and an `approved` tuple for each machine.
After a merge the two halves would hold different approvals: approving b into a's half says nothing to b's half about
a, and each would go on electing its own RAM host. One signed list that names everyone gives every machine the same
answer.

Test: `opt/fdf/src/fdf-source/rinab/tools/test_reconnect.py`, 19 checks on four machines, each with its own election.
