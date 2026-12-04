# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""core/pace.py -- [THE_SENDER_PACES_ITSELF_V1] how much one machine has in flight to another at once.

John, 3 Dec 2026: "the timeout to the RAM host is probably way too short, but also too long. If it goes past a few
seconds, that means we have to back off the requests to that machine, which means slowing down how quickly we throw
things onto the wire. ... it needs to be done deterministically and from the reference of the machine making the
requests, not the one running them." And: "We throttle our side based on measured performance of the other side."
4 Dec 2026: this was in one Role's store (WorldShepherd, where it carried 2,000,000 tickets across Seattle and New
York); it is the core's, and the proxy, the daemon and every Role use the one here.

The sender times its own calls with its own clock. Nothing the far end says enters into it, and nothing is drawn at
random: the same times give the same windows.

  Pace    for a sender that sends a lot at a time (a Role's store): how many calls are in a lot.
            a full lot answered within FAST_S: the window doubles, to MOST at most
            a lot that took longer than SLOW_S: the window halves, to LEAST at least
  Window  for a sender whose calls each come from its own thread (the proxy to a peer's daemon, the daemon to its
          upstream): how many calls may be in flight to that far end. A call enters, is made, and leaves with how
          long it took.
            a call that took longer than the slow mark: the window halves, to LEAST at least
            a window's worth of calls in a row within the fast mark, with the window full at some point among them
            (the sender wanted more than it was allowed): the window doubles, to MOST at most
          Only calls that entered after the window last changed are counted: the others were timed under the old
          window. The marks are FAST_S and SLOW_S for every far end ("If it goes past a few seconds ... we have to
          back off"): a far end that is slow from its first answer is sent to at its LEAST.

A call is never failed here for being slow. What a sender does when its window is full is the sender's.

Every change is one line, as JSON after [PACE-RECORD], in the program's record ([RECORDS_ARE_THEIR_OWN_LEVEL_V1],
below): when (this machine's clock), who, the far end, the window before and after, and the time that caused it.
"""
import json
import os
import sys
import threading
import time

BUILD = "pace-v2-20261204b"
FAST_S, SLOW_S = 0.5, 2.0


# [RECORDS_ARE_THEIR_OWN_LEVEL_V1] (John, 4 Dec 2026: "put the heavy logging on a separate level. The output of the test
# program is very difficult to read.") What a program says for a person is on its terminal or in its journal. The
# record -- one JSON line for each thing it was told or did, with every number, for running a scenario again -- is a
# level of its own and goes to the program's own file: <FROGNET_RECORDS>/<program>.<pid>.log, by default under
# /var/log/frognet/records. The program says once where that is. FROGNET_RECORDS=- puts the record on the terminal
# with the rest (the level turned up). A directory that cannot be written is said once, and nothing is recorded.
RECORDS = os.environ.get("FROGNET_RECORDS") or "/var/log/frognet/records"
_records = {"file": None, "said": False, "lock": threading.Lock()}


def write_record(tag, obj):
    """one line of the record: [TAG] {json}"""
    line = "[%s] %s\n" % (tag, json.dumps(obj, sort_keys=True, default=str))
    if RECORDS == "-":
        sys.stderr.write(line); sys.stderr.flush()
        return
    with _records["lock"]:
        if _records["file"] is None and not _records["said"]:
            _records["said"] = True
            path = os.path.join(RECORDS, "%s.%d.log" % (os.path.basename(sys.argv[0] or "python") or "python", os.getpid()))
            try:
                os.makedirs(RECORDS, exist_ok=True)
                old = time.time() - 14 * 86400                # a record is kept two weeks
                for f in os.listdir(RECORDS):
                    q = os.path.join(RECORDS, f)
                    if f.endswith(".log") and os.path.getmtime(q) < old:
                        os.remove(q)
                _records["file"] = open(path, "a", buffering=1)
                print("[RECORDS] what this program is told and does is recorded in %s (FROGNET_RECORDS=- shows it here)" % path, file=sys.stderr, flush=True)
            except OSError as e:
                print("[RECORDS] NOT recorded: %s cannot be written (%s). FROGNET_RECORDS names another directory, or - for here" % (path, e), file=sys.stderr, flush=True)
        if _records["file"] is not None:
            _records["file"].write(line)


def record(who, far, what, **said):
    write_record("PACE-RECORD", dict({"t": round(time.time(), 3), "who": who, "far": far, "what": what}, **said))


class Pace:
    """A lot at a time. took(calls, seconds) after each lot gives the window for the next."""
    FAST_S, SLOW_S, BEGINS, MOST, LEAST = FAST_S, SLOW_S, 32, 1000, 1

    def __init__(self, who, far="", said=None):
        self.who, self.far, self.window, self.grew, self.shrank, self.slowest = who, far, self.BEGINS, 0, 0, 0.0
        self._said = said                                     # said(was, now, calls, seconds): the owner's own line for a change

    def took(self, calls, seconds):
        """a lot of `calls` took `seconds`: the window for the next one"""
        self.slowest = max(self.slowest, seconds)
        was = self.window
        if seconds > self.SLOW_S and self.window > self.LEAST:
            self.window, self.shrank = max(self.LEAST, self.window // 2), self.shrank + 1
        elif seconds < self.FAST_S and calls >= self.window and self.window < self.MOST:
            self.window, self.grew = min(self.MOST, self.window * 2), self.grew + 1
        if self.window != was:
            record(self.who, self.far, "window", was=was, now=self.window, calls=calls, took_s=round(seconds, 3))
            if self._said:
                self._said(was, self.window, calls, seconds)

    def lots(self, items):
        """`items` a window at a time: yields each lot, and times it from when it is handed over to when the next is asked for"""
        k = 0
        while k < len(items):
            lot = items[k:k + self.window]
            k += len(lot)
            began = time.monotonic()
            yield lot
            self.took(len(lot), time.monotonic() - began)


class Window:
    """How many calls may be in flight to one far end.

        t = w.enter(wait_s)      None when the window stayed full for wait_s (what then is the caller's)
        ... the call ...
        w.leave(t)               it was answered, or it ended: how long it took is a measure
        w.leave(t, False)        it measured nothing (it never reached the far end)
        w.failed(t)              it ended without an answer: a measure when it took longer than the slow mark (the far
                                 end did not answer in its time), and nothing when it ended at once (nothing there)
    """

    def __init__(self, who, far, begins=32, most=1000, least=1):
        self.who, self.far, self.window, self.most, self.least = who, far, max(least, begins), most, least
        self.in_flight = self.grew = self.shrank = self.waited = 0
        self.quickest = None                                  # the quickest answer this sender has had from this far end
        self.slowest = 0.0
        self._epoch = 0                                       # which window: a call counts for the window it entered under
        self._run, self._was_full = 0, False                  # calls in a row within the fast mark; was the window full among them
        self._cv = threading.Condition()

    def marks(self):
        return FAST_S, SLOW_S

    def enter(self, wait_s=None):
        ends = None if wait_s is None else time.monotonic() + wait_s
        with self._cv:
            while self.in_flight >= self.window:
                self._was_full = True
                left = None if ends is None else ends - time.monotonic()
                if left is not None and left <= 0:
                    self.waited += 1
                    return None
                self._cv.wait(left)
            self.in_flight += 1
            if self.in_flight >= self.window:
                self._was_full = True
            return (self._epoch, time.monotonic())

    def leave(self, entered, measured=True):
        epoch, began = entered
        took = time.monotonic() - began
        with self._cv:
            self.in_flight -= 1
            if measured:
                self.slowest = max(self.slowest, took)
                if self.quickest is None or took < self.quickest:
                    self.quickest = took
                fast, slow = self.marks()
                if epoch == self._epoch:
                    if took > slow:
                        self._change(max(self.least, self.window // 2), took, slow)
                    elif took < fast:
                        self._run += 1
                        if self._run >= self.window and self._was_full:
                            self._change(min(self.most, self.window * 2), took, fast)
                    else:
                        self._run = 0
            self._cv.notify_all()

    def failed(self, entered):
        self.leave(entered, time.monotonic() - entered[1] > self.marks()[1])

    def _change(self, now, took, mark):
        was = self.window
        self._run, self._was_full = 0, False
        if now == was:
            return
        self.window, self._epoch = now, self._epoch + 1
        if now > was:
            self.grew += 1
        else:
            self.shrank += 1
        record(self.who, self.far, "window", was=was, now=now, took_s=round(took, 3), mark_s=round(mark, 3), in_flight=self.in_flight,
               quickest_s=round(self.quickest, 4) if self.quickest is not None else None)

    def stands(self):
        with self._cv:
            return {"window": self.window, "in_flight": self.in_flight, "grew": self.grew, "shrank": self.shrank, "waited_out": self.waited,
                    "quickest_s": self.quickest, "slowest_s": self.slowest}
