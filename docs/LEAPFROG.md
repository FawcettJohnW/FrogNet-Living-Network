# Design Overview: LeapFrog, scripts that run across a network

John Fawcett, 23 December 2026. A design; the detail is in section 11 of the
[architecture](CroakOS-End-to-End-Architecture-2026-12-30s.md).

LeapFrog runs one script across many machines and sites, and the script carries on when machines are lost and when the network splits and comes back together.

## What a script is

A script is a list of steps in order. Each step asks for one thing to be done, such as closing a valve or starting a program. The next step begins when the result of the one before it appears in shared memory. One running of a script is called a chain.

A flood warning, as one script across four sites:

| | the site | the step |
| --- | --- | --- |
| 1 | River gauge | the level passes its limit |
| 2 | Pump house | closes the flood gate |
| 3 | Town | sounds the warning horn |
| 4 | Command center | shows the gate is closed |

The source owns the chain. It asks for each step, records each result, and knows how far the chain has come.

Four terms are used throughout:

- **Role:** a service with its own shared memory, its own members and its own secret. The pumps, the horns and the command center here could each be a Role.
- **Shared memory:** the current values of a Role, held on one member machine at a time and reached by all the others. If that machine is lost, another takes over.
- **Source:** the owner of a chain. It is a machine, or a Role.
- **Runner:** a machine that carries out a step.

## How a chain moves

1. The source writes a request into its own shared memory. It names the Role the step needs, and carries what the step needs to run and where its progress is to be written.
2. The machines that serve that Role hold reads on such requests. One of them takes the step in a single operation that only one can win.
3. That machine says that it is executing, does the work, and says that it is complete.
4. The source holds a read on that progress. It wakes, records the result and asks for the next step, which may be another Role’s. This is how one Role calls another.

No program stays running to hold the chain together, and no machine sends another a message. A chain that waits a week for a value uses nothing while it waits. Steps that do not depend on each other run at the same time.

CroakOS already hands out work this way. It has given out 2,000,000 tickets to seven machines in two cities, each to exactly one of them.

## Where a step runs

The script says what is needed, and the network finds the machine. There are three ways to place a step:

- **The best machine:** the one that ranks highest on what the step needs, such as memory, a processor or an attached device. Every machine works out the same answer for itself.
- **Any qualified machine:** the next one that is free. This suits large amounts of work.
- **A named machine:** the one wired to the valve, for example.

The choice is made when the step is offered, from the machines that are there. A chain started on ten machines can finish on one.

## When something fails

Every step has an identity, computed from the chain, the step and its inputs. The same step always has the same identity, so running it twice gives one result and not two.

| What is lost | What the chain does |
| --- | --- |
| The machine running a step | The source offers the step again and another machine takes it |
| The machine holding the shared memory | Another machine takes over. The source and the runners write what they own again, and the chain goes on |
| The source machine | The chain stops where it is. Started again, it reads the results already there and does not repeat them. If a Role owns the chain, another of its machines carries on |
| The connection between two sites | A chain owned by one machine goes on with the machines on its side. A chain owned by a Role goes on at both |
| Nothing, because the network came back together | A step that both sides ran has one identity and becomes one result |

**Some work must not happen twice.** Dispensing a dose or firing a flare is different from closing a valve that is already closed. The Role marks such an action as once only. If its outcome is unknown, the chain stops and asks the administrator. It never guesses.

## Who may run what

A script carries no program of its own. It can only ask for actions that a Role has defined, with inputs inside the limits that Role sets. Everything else is refused before any machine sees it.

- The administrator of each Role signs the list of scripts that may use its actions.
- The source must be a member of every Role its script touches.
- A machine that has been isolated is given no steps, and its own steps go to other machines.
- Every chain can be seen while it runs, and stopped. Stopping it prevents every step that has not started.

## What it is for

- **Emergency response:** a reading at one site sets off actions at others, and local sites carry on if the network is cut.
- **Water, power and other plants:** start-up, shutdown and changeover in a fixed order, each step confirmed by its result.
- **Network upkeep:** updating machines one at a time, with a check after each.
- **Large computations:** a task divides itself into smaller ones, which divide again. The parts run wherever there is a machine, and the results come back up.
