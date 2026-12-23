################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
# ribbit.py -- WorldShepherd's session client: one permanent FNW1 session per region, through libworldshepherd
# (worldshepherd.cpp, a C interface over this tree's frogram::Session). [WORLDSHEPHERD_ON_THE_SESSION_V1]
#
#   m = Memory(host, port)                       one session to the region (api /ram.php)
#   m.write(s, v, i, bag, own=True)              posted: it goes out and this returns; nothing is waited for.
#                                                own=True: the region writes the tuple {} when this session ends
#   m.write(s, v, i, bag, permanent=True)        filed by the region: back in the memory after the region restarts
#   m.read(s, v, i, after=-1, wait_s=0)          a family read (i "" = any); after>=0 with wait_s>0 is the trigger,
#                                                held by the region until something is written past `after`
#   for changed in m.follow(s, v): ...           the family once, then only what is written to it, as it is written
#
# [RIBBIT_PY_SAYS_WHY_V1] A failure raises RibbitError naming the region, the call and the cause. There is no second
# way to reach the memory: no library, no game.
import ctypes, json, os, sys


NOT_RUN = "the RAM host left before it ran this request"   # [A_RAM_HOST_SAYS_WHAT_IT_RAN_V1] (frogram.hpp): the call had no effect there


class RibbitError(Exception):
    pass


class RamNotAvailable(RibbitError):
    """[A_CALL_FAILS_WHEN_THE_RAM_IS_NOT_AVAILABLE_V1] (John Fawcett, 12 Dec 2026: "If the ram is not available the service
    fails. It does not wait. This is not messaging.") A call made when its RAM is not there -- the session ended, or
    the RAM is served nowhere now -- fails with this, at once. Nothing in a call waits for a RAM. What the program
    does next is the program's: it holds a read for the event that says the RAM is there, and makes its call then."""


_ELF_MACHINES = {0x3e: "x86_64", 0xb7: "aarch64", 0x28: "arm", 0x03: "i386"}
def elf_arch(path):
    """[KART_SAYS_THE_ARCH_V1] the machine a Linux binary or library was built for (None if it is not ELF)."""
    with open(path, "rb") as f: h = f.read(20)
    if h[:4] != b"\x7fELF": return None
    return _ELF_MACHINES.get(int.from_bytes(h[18:20], "little"), hex(int.from_bytes(h[18:20], "little")))
def this_arch():
    import platform; m = platform.machine().lower()
    return {"amd64": "x86_64", "arm64": "aarch64"}.get(m, m)

def _load():
    here = os.path.dirname(os.path.abspath(__file__))
    name = "worldshepherd.dll" if os.name == "nt" else "libworldshepherd.so"
    path = os.path.join(os.environ.get("WORLDSHEPHERD_LIB") or here, name)
    if not os.path.exists(path):
        raise RibbitError(f"{path} is not there: it belongs beside ribbit.py (or WORLDSHEPHERD_LIB=<its directory>)")
    if os.name != "nt":
        built = elf_arch(path)
        if built and built != this_arch():
            raise RibbitError(f"{path} is built for {built}; this machine is {this_arch()}: use the {this_arch()} worldshepherd tarball")
    lib = ctypes.CDLL(path)
    c, p, e = ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
    lib.kr_open.restype = p;  lib.kr_open.argtypes = [c, ctypes.c_int, c, e]
    lib.kr_close.argtypes = [p]
    lib.kr_end.argtypes = [p]
    lib.kr_free.argtypes = [p]
    lib.kr_write.restype = ctypes.c_int; lib.kr_write.argtypes = [p, c, c, c, c, ctypes.c_int, e]
    lib.kr_read.restype = p;  lib.kr_read.argtypes = [p, c, c, c, ctypes.c_longlong, ctypes.c_double, e]
    lib.kr_call.restype = p;  lib.kr_call.argtypes = [p, c, c, c, e]
    lib.kr_call_many.restype = p; lib.kr_call_many.argtypes = [p, c, c, c, e]
    lib.kr_call_text.restype = p; lib.kr_call_text.argtypes = [p, c, c, c, ctypes.c_double, e]
    lib.kr_refused.restype = ctypes.c_longlong; lib.kr_refused.argtypes = [p]
    lib.kr_newest.restype = ctypes.c_longlong; lib.kr_newest.argtypes = [p, c, c, e]
    lib.kr_follow.restype = p; lib.kr_follow.argtypes = [p, c, c, ctypes.c_longlong, e]
    lib.kr_follow_next.restype = p; lib.kr_follow_next.argtypes = [p, ctypes.c_double, e]
    lib.kr_follow_hold.restype = ctypes.c_int; lib.kr_follow_hold.argtypes = [p, ctypes.c_int, e]
    lib.kr_follow_free.argtypes = [p]
    return lib


_lib = None
HOLD_S = 30.0          # the region holds a read at most 30 s; a hold that ends with nothing written is simply held again


def _text(lib, ptr):
    s = ctypes.cast(ptr, ctypes.c_char_p).value.decode("utf-8", "replace"); lib.kr_free(ptr); return s


class Standing:
    """A standing read (Memory.standing). cells(): the cells written since the last call, waiting for some. suspend():
    the memory gives this reader nothing and does not count it a reader of the family, until resume(), when it reads on
    from where it stopped; nothing written meanwhile is missed."""
    def __init__(self, memory, service, variable, after):
        self.memory, self.suspended = memory, False
        err = ctypes.c_void_p()
        self.f = _lib.kr_follow(memory.h, service.encode(), variable.encode(), int(after), ctypes.byref(err))
        if not self.f:
            raise memory._err(f"standing read on {service}.{variable or '*'}", err)
        self.what = f"{service}.{variable or '*'}"

    def cells(self, wait_s=None):
        """the cells written since the last call; waits for some (wait_s: at most that long, then [])"""
        while True:
            err = ctypes.c_void_p()
            r = _lib.kr_follow_next(self.f, float(HOLD_S if wait_s is None else wait_s), ctypes.byref(err))
            if not r:
                raise self.memory._err(f"standing read on {self.what}", err)
            cells = json.loads(_text(_lib, r))
            if cells or wait_s is not None:
                return cells

    def _hold(self, on):
        err = ctypes.c_void_p()
        if _lib.kr_follow_hold(self.f, 1 if on else 0, ctypes.byref(err)) != 0:
            raise self.memory._err(f"{'resume' if on else 'suspend'} the standing read on {self.what}", err)
        self.suspended = not on

    def suspend(self):
        if not self.suspended: self._hold(False)

    def resume(self):
        if self.suspended: self._hold(True)


class Memory:
    def __init__(self, host, port, api="/ram.php"):
        global _lib
        if _lib is None: _lib = _load()
        self.where = f"{host}:{port}{api}"; self.api = api
        err = ctypes.c_void_p()
        self.h = _lib.kr_open(host.encode(), int(port), api.encode(), ctypes.byref(err))
        if not self.h:
            raise RibbitError(f"{self.where}: cannot open the session: {_text(_lib, err) if err.value else '?'}")

    def _err(self, what, err):
        return RibbitError(f"{self.where} {what}: {_text(_lib, err) if err.value else '?'}")

    def write(self, service, variable, instance, bag, own=False, permanent=False):
        err = ctypes.c_void_p()
        if _lib.kr_write(self.h, service.encode(), variable.encode(), instance.encode(), json.dumps(bag).encode(),
                         (1 if own else 0) | (2 if permanent else 0), ctypes.byref(err)) != 0:
            raise self._err(f"write {service}.{variable}.{instance}", err)

    def write_landed(self, service, variable, instance, bag, permanent=False):
        """The same write, returning once the memory has it (its id). Only for a program about to end its session,
        which must know its last truths are in the memory before it goes; everything else posts."""
        body = {"service": service, "variable": variable, "instance": instance, "bag": bag}
        if permanent: body["permanent"] = True
        r = self.call("POST", self.api + "?op=write", json.dumps(body))
        if not r.get("ok"): raise RibbitError(f"{self.where} write {service}.{variable}.{instance} refused: {r}")
        return r["id"]

    def read(self, service, variable="", instance="", after=-1, wait_s=0.0):
        err = ctypes.c_void_p()
        r = _lib.kr_read(self.h, service.encode(), variable.encode(), instance.encode(), int(after), float(wait_s),
                         ctypes.byref(err))
        if not r:
            raise self._err(f"read {service}.{variable or '*'}.{instance or '*'}", err)
        return json.loads(_text(_lib, r))

    def call(self, method, path, body=""):
        err = ctypes.c_void_p()
        r = _lib.kr_call(self.h, method.encode(), path.encode(), body.encode(), ctypes.byref(err))
        if not r:
            raise self._err(f"{method} {path}", err)
        return json.loads(_text(_lib, r))

    def call_many(self, method, path, bodies):
        """[MANY_CALLS_ARE_IN_FLIGHT_AT_ONCE_V1] every body sent at once on this session, returned when each is answered:
        [(milliseconds it took, the reply)] in the bodies' order. No thread waits on any one of them."""
        if not bodies:
            return []
        err = ctypes.c_void_p()
        r = _lib.kr_call_many(self.h, method.encode(), path.encode(), "\n".join(b.replace("\n", " ") for b in bodies).encode(), ctypes.byref(err))
        if not r:
            raise self._err(f"{method} {path} ({len(bodies)} at once)", err)
        out, why = [], {}
        for line in _text(_lib, r).split("\n"):
            if line:
                ms, _, body = line.partition("\t")
                if ms == "-": why[len(out)] = json.loads(body); out.append(None)
                else: out.append((float(ms), json.loads(body)))
        if why:                                               # [WHAT_WAS_ANSWERED_IS_KEPT_V1] the ones that were answered go with the error
            e = RibbitError(f"{self.where} {method} {path} ({len(bodies)} at once): {next(iter(why.values()))}")
            e.answered = {k: x for k, x in enumerate(out) if x is not None}
            e.not_run = {k for k, w in why.items() if NOT_RUN in w}
            raise e
        return out

    def call_text(self, method, path, body="", timeout_s=15.0):
        """a request whose answer is text, not JSON (FD&F's held op=rina_block wait)"""
        err = ctypes.c_void_p()
        r = _lib.kr_call_text(self.h, method.encode(), path.encode(), body.encode(), float(timeout_s), ctypes.byref(err))
        if not r:
            raise self._err(f"{method} {path}", err)
        return _text(_lib, r)

    def newest(self, service, variable=""):
        """the newest id written to a family now (variable "": the whole service): a read after it is given only what
        is written from now on"""
        err = ctypes.c_void_p()
        n = _lib.kr_newest(self.h, service.encode(), variable.encode(), ctypes.byref(err))
        if n < 0:
            raise self._err(f"newest {service}.{variable}", err)
        return int(n)

    def standing(self, service, variable="", after=-1):
        """[A_STANDING_READ_IS_SUSPENDED_BY_ITS_READER_V1] a standing read on a family (variable "": the whole service): one
        request, and the memory gives what is written to the family as it is written. after < 0: what is written from
        now on; after >= 0: first every cell past it. While it stands, this participant is a reader of the family
        ([WHEN_NO_READER_V1]: the family's writes are held, dropped or refused by whether it has one)."""
        return Standing(self, service, variable, after)

    def refused(self):
        """how many posted writes the region has refused on this session so far"""
        return _lib.kr_refused(self.h)

    def follow(self, service, variable):
        """Yields the family's cells once, then each batch of cells written to it after that, as they are written.
        A cell whose bag is {} is gone (its writer's session ended)."""
        cells = self.read(service, variable)
        last = max([c["id"] for c in cells] + [0])
        yield cells
        while True:
            cells = self.read(service, variable, "", after=last, wait_s=HOLD_S)
            if cells:
                last = max([c["id"] for c in cells] + [last]); yield cells

    def end(self):
        """[A_MACHINE_GONE_IS_SAID_BY_THE_PLATFORM_V1] end this session where it stands: every call on it, on any thread, fails
        as it does when the far end closes. It is still freed by close()."""
        if self.h: _lib.kr_end(self.h)

    def close(self):
        if self.h: _lib.kr_close(self.h); self.h = None
