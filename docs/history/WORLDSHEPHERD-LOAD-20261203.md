# WorldShepherd under load on the nodes: the record of 2 and 3 December 2026

This is the record of what went wrong on the way to the 2,000,000-ticket run, and what each thing changed in the
architecture. It is kept here and nowhere else. The result is in
`opt/frognet_semantic/ribbit/examples/worldshepherd/RESULTS.md`; the rules that came out of it are in that directory's
`DESIGN.md` (sections 0.21, 0.22 and 0.23) and in `AI_READ_FIRST.md`.

Each entry: what happened, the cause, what changed.

| when | what happened | cause | what changed |
|---|---|---|---|
| 2 Dec | With every ticket taken in the first seconds, the claimants went on working for minutes. | Every claimant was told of every ticket and claimed every one; all but one claim for each was refused. | 0.21: a ticket is in the `unassigned` family until it is assigned. A claimant asks for the next available ticket and gets one or none. Nobody asks for a ticket that is taken. |
| 3 Dec | Calls to a RAM host that was slow were treated as failed. | The timeout stood for "gone". | 0.22: slow is not gone. A call unanswered on a session that is up is made again after a pause; each sender sets how many calls it sends at once from how long its own calls take. |
| 3 Dec | The controller stopped printing registration progress. | The progress line was tied to the old fixed lot size. | The line is printed from the count registered. |
| 3 Dec | Seattle7's claimant did not finish a run after its session ended and came back. | How far it had read its granted tickets was kept by the session, which was new. | It is kept by the memory's number, which a new session to the same memory shares. |
| 3 Dec | A 2,000,000-ticket run stopped at 1,609,997. | Every ticket carried one expiry, 300 s from the start of the run; registering took 322 s. | Each part of 20,000 tickets carries its own expiry. |
| 3 Dec | The RAM-host dropdown in the Admin app could not be used during a run. | The whole page was redrawn on every event. | Admin r4: a panel is redrawn only when it changed, and never while a control in it has focus. |
| 3 Dec | BABox locked up after three large runs, stayed in the list of claimants, and later runs waited for it without end. | Its programs had stopped and its kernel still held its session. Everything that said a machine was there stood on that session. Nothing in the SystemRam was written by a machine on a schedule. Why BABox locked up was not determined. | 0.23 and fdf-app r66: a machine writes its capability tuple again once a minute, and one three writes behind the newest is not up. A claimant on a machine that is not up is not a candidate. A claimant that is present and silent is named and not waited for. A claimant lets go of its copy of a ticket ten minutes after the ticket expires. |
| 3 Dec | The first form of that liveness rule wrote a separate status tuple every 5 s. | It added a second heartbeat beside the capability tuple. | Replaced the same morning by the once-a-minute reassert of the capability tuple. |

Not determined: why Seattle7's session to the RAM host ended three times about 5 s apart at 07:55 on 3 December.
