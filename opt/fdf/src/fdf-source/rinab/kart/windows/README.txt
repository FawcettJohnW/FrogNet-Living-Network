FrogNet Kart for Windows (kartdemo-2026-10-23-r3, FrogNetKart.cmd 2026-12-09-r1)

Unzip anywhere and double-click FrogNetKart.cmd. Nothing is installed but the pygame package, and that only after it
asks. It needs Python 3 for Windows, 64-bit.

It asks for your name and for the kart memory: the address of the node that is serving the kart Role, port 8799. On a
node, the hosts file names that node (kartHost.frognet). The address you give is kept in kart-memory.txt beside the
program and offered again next time.

In the lobby: type and Enter to chat; Ready; Start; - and + set the laps you want. Racing: arrows or WASD; P toggles
the autopilot.

Files: kartdemo.py (the game), kartmem.py and ribbit.py (its view of the memory), kartram.dll (the memory's client
library, 64-bit, no other DLLs). Source: opt/fdf/src/fdf-source/rinab/kart in the FrogNet Living Network repository.
GPL-2.0-only; see LICENSE.txt there.
