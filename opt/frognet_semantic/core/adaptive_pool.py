# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""core/adaptive_pool.py -- [ADAPTIVE_POOL_V1] [WAIT_TIME_TRIGGER_V1] the threads a process hands its work to.

John, 17 Oct 2026: "Up when you need one then down when idle for 1M." "Capping at cores-1 is an antiquated and outmoded
model." "Wait time trigger." 30 Nov 2026: "If it can't start a new thread, it should wait until it can. The other threads
will exit sooner or later." 1 Dec 2026: "We do not dominate cores any more than we do the wire."

  * The pool starts empty. The first piece of work starts the first thread. There is no fixed size and no most.
  * Need is starvation, not queue length: a thread is started when the oldest piece of work has waited longer than
    `starve_s` and no thread is free. So work that only computes stays near the number of cores, and work that waits
    (a database, a far end) gets a thread each.
  * A thread that has had no work for `idle_s` ends.
  * A thread the machine will not start now is not an error: the work stays queued and a thread already running takes
    it; the next starved check tries again.

This is agent_workload/tuplespace/tensor_plane.py's AdaptivePool (r11, 15 Nov 2026) with one watcher for the pool in
place of a timer thread for every piece of work handed in, and with the thread that cannot be started waited for.
submit() returns a concurrent.futures.Future, as ThreadPoolExecutor's does.
"""
import collections
import threading
import time
from concurrent.futures import Future
from typing import Callable, Optional

BUILD = "adaptive-pool-v1-20261201a"


class AdaptivePool:
    def __init__(self, name: str, idle_s: float = 60.0, starve_s: float = 0.002, say: Optional[Callable] = None):
        self.name, self.idle_s, self.starve_s = name, idle_s, starve_s
        self._say = say or (lambda text: print(text, flush=True))
        self._cv = threading.Condition()
        self._q: "collections.deque" = collections.deque()     # (future, fn, args, kwargs, when it was handed in)
        self._threads = self._idle = self._n = 0
        self._watching = False                                  # the one watcher is running
        self._closed = False
        self.started = self.retired = self.peak = self.not_started = 0

    def submit(self, fn, *a, **k) -> Future:
        f = Future()
        with self._cv:
            if self._closed:
                raise RuntimeError("%s: the pool is shut down" % self.name)
            self._q.append((f, fn, a, k, time.monotonic()))
            if self._idle >= len(self._q):
                self._cv.notify()                               # a thread is free for it
            elif self._threads == 0:
                self._start()                                   # the first work never waits
            elif not self._watching:
                self._watching = True
                threading.Thread(target=self._watch, daemon=True, name="%s-watch" % self.name).start()
        return f

    def _watch(self) -> None:
        """While work is queued: start one thread whenever the oldest has waited `starve_s` and no thread is free."""
        while True:
            time.sleep(self.starve_s)
            with self._cv:
                if not self._q or self._closed:
                    self._watching = False
                    return
                if self._idle == 0 and time.monotonic() - self._q[0][4] >= self.starve_s:
                    self._start()

    def _start(self) -> None:
        """Called with the pool's lock held."""
        try:
            t = threading.Thread(target=self._work, daemon=True, name="%s_%d" % (self.name, self._n + 1))
            t.start()
        except RuntimeError as e:                               # the machine will not start a thread now
            self.not_started += 1
            if self.not_started == 1 or self.not_started % 1000 == 0:
                self._say("[ADAPTIVE_POOL_V1] %s %s: a thread could not be started (%s; %d time(s)); the work waits for a "
                          "thread that is running, %d now" % (BUILD, self.name, e, self.not_started, self._threads))
            return
        self._threads += 1
        self._n += 1
        self.started += 1
        if self._threads > self.peak:
            self.peak = self._threads
            if self.peak in (1, 8, 32, 128, 512, 2048, 8192):
                self._say("[ADAPTIVE_POOL_V1] %s %s: %d thread(s) (started %d, ended after %.0f s idle %d)"
                          % (BUILD, self.name, self._threads, self.started, self.idle_s, self.retired))

    def _work(self) -> None:
        while True:
            with self._cv:
                self._idle += 1
                until = time.monotonic() + self.idle_s
                while not self._q and not self._closed:
                    left = until - time.monotonic()
                    if left <= 0:
                        break
                    self._cv.wait(left)
                self._idle -= 1
                if not self._q:
                    self._threads -= 1
                    self.retired += 1
                    return
                f, fn, a, k, _when = self._q.popleft()
            if not f.set_running_or_notify_cancel():
                continue
            try:
                f.set_result(fn(*a, **k))
            except BaseException as e:
                f.set_exception(e)

    def counts(self) -> dict:
        with self._cv:
            return {"threads": self._threads, "idle": self._idle, "queued": len(self._q), "started": self.started,
                    "retired": self.retired, "peak": self.peak, "not_started": self.not_started}

    def shutdown(self, wait: bool = False, cancel_futures: bool = False) -> None:
        with self._cv:
            self._closed = True
            if cancel_futures:
                while self._q:
                    self._q.popleft()[0].cancel()
            self._cv.notify_all()
