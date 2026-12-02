#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""core/flight_show.py -- [EVERYTHING_IS_RECORDED_V1] reads the flight records (core/flight.py, flight.sh, flight.php,
ribbit/cpp/src/flight.cpp) of one node or of many as ONE record in time order, and answers the questions a record is
kept for.

    flight_show.py [options] FILE_OR_DIRECTORY ...        (a node's records are /var/lib/frognet/flight)

    (no option)          every line of every file, merged in true time order (each line's own UTC offset is used:
                         nodes are in different time zones), shown in this machine's zone
    --from T --to T      only that span; T is HH:MM[:SS[.ffffff]] today, or YYYY-MM-DD HH:MM:SS, in this machine's zone
    --only RE            only lines whose event or text matches the regular expression
    --node N --what W    only that node / that program (substring)
    --trouble            only what went wrong: every exception, fatal signal, stall, failed call, failed or reset
                         connection, non-zero exit status, refused or failed request, level change (a far end closing
                         its side, sock.eof, is how most connections end and is not listed: --only sock.eof)
    --counts             how many of each event each program of each node wrote, and the span each file covers
    --pair               every TCP connection seen at BOTH ends: the bytes one end sent against the bytes the other
                         received, range by range of the stream, with how long each took to arrive, what was sent and
                         never received, and where each end stood when it closed (needs level io at both ends)
    --slow MS            with --pair: list each range that took longer than this to arrive (default 200)
    --names BINARY       turn native fn=0x... addresses into function names with the binary's symbols (nm); give the
                         unstripped binary the node runs (the record's process.start line names exe, size and mtime)

Nothing here guesses: a connection whose far end is not in the files given is listed as "far end not in these records".
"""
from __future__ import annotations

import argparse
import bisect
import calendar
import collections
import os
import re
import subprocess
import sys
import time

LINE = re.compile(r"^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)\.(\d{6})([+-])(\d\d)(\d\d) (\S+) (\S+)\[(\d+)\] thr=(\S+) (\S+) ?(.*)$")
TROUBLE = re.compile(r"EXCEPTION|SIGNAL|STALLED|FAILED|NOT_STARTED|NOT RECORDED|\.error$|\.timeout$|^cmd\.status$|^php\.(ERROR|refused|slow)$|^flight\.level$|^client\.session\.dead$|^thread\.NOT")
RANGE = re.compile(r"\b(tx|rx)=\[(\d+)\.\.(\d+)\)")
ENDS = re.compile(r"\blocal=(\S+) peer=(\S+)")
TOTALS = re.compile(r"\btx_B=(\d+) rx_B=(\d+)")


class Rec:
    __slots__ = ("t", "node", "what", "pid", "thr", "event", "text", "src")

    def __init__(self, t, node, what, pid, thr, event, text, src):
        self.t, self.node, self.what, self.pid, self.thr, self.event, self.text, self.src = t, node, what, pid, thr, event, text, src


def parse(path, keep=None):
    """every line of one file, as a list (flight_feed and the tests use this)"""
    return list(lines_of(path, keep))


def lines_of(path, keep=None):
    """the lines of one file in time order, one at a time: a record of any size is read without being held in memory.
    Threads of one process write within microseconds of each other, so a file is in order to within a few lines; a
    window of 4,000 lines puts it exactly in order."""
    import heapq
    window, n = [], 0
    for rec in _raw(path):
        if keep is not None and not keep(rec):
            continue
        n += 1
        heapq.heappush(window, (rec.t, n, rec))
        if len(window) > 4000:
            yield heapq.heappop(window)[2]
    while window:
        yield heapq.heappop(window)[2]


def _raw(path):
    try:
        if path.endswith(".gz"):          # a record sent in, or kept, compressed
            import gzip
            f = gzip.open(path, "rt", errors="replace")
        else:
            f = open(path, "r", errors="replace")
    except OSError as e:
        print("flight_show: %s: %s" % (path, e), file=sys.stderr)
        return
    with f:
        for ln in f:
            m = LINE.match(ln.rstrip("\n"))
            if not m:
                continue
            y, mo, d, h, mi, s, us, sign, oh, om = m.group(1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
            off = (int(oh) * 3600 + int(om) * 60) * (1 if sign == "+" else -1)
            t = calendar.timegm((int(y), int(mo), int(d), int(h), int(mi), int(s))) - off + int(us) / 1e6
            yield Rec(t, m.group(11), m.group(12), int(m.group(13)), m.group(14), m.group(15), m.group(16), path)


def files_of(paths):
    for p in paths:
        if os.path.isdir(p):
            for root, _, names in os.walk(p):
                for n in sorted(names):
                    if ".log" in n:
                        yield os.path.join(root, n)
        else:
            yield p


def when(text):
    if not text:
        return None
    m = re.match(r"^(?:(\d{4})-(\d\d)-(\d\d)[ T])?(\d\d):(\d\d)(?::(\d\d)(\.\d+)?)?$", text)
    if not m:
        sys.exit("flight_show: a time is HH:MM[:SS[.ffffff]] or YYYY-MM-DD HH:MM:SS, not %r" % text)
    now = time.localtime()
    y, mo, d = (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m.group(1) else (now.tm_year, now.tm_mon, now.tm_mday)
    return time.mktime((y, mo, d, int(m.group(4)), int(m.group(5)), int(m.group(6) or 0), 0, 0, -1)) + float(m.group(7) or 0)


def stamp(t):
    lt = time.localtime(t)
    return time.strftime("%Y-%m-%d %H:%M:%S", lt) + ".%06d" % int(round((t % 1) * 1e6) % 1000000) + time.strftime("%z", lt)


def show(r, names=None):
    text = r.text
    if names:
        text = re.sub(r"\b(fn|from|routine)=(0x[0-9a-f]+)", lambda m: "%s=%s" % (m.group(1), names(int(m.group(2), 16))), text)
    return "%s %s %s[%d] thr=%s %s %s" % (stamp(r.t), r.node, r.what, r.pid, r.thr, r.event, text)


def symbols(binary):
    """address -> "name+0xoff", from nm on the binary (sorted function starts)"""
    try:
        out = subprocess.run(["nm", "-C", "--defined-only", binary], capture_output=True, text=True).stdout
    except OSError as e:
        sys.exit("flight_show: nm %s: %s" % (binary, e))
    syms = sorted((int(a, 16), n) for a, k, n in (ln.split(None, 2) for ln in out.splitlines() if len(ln.split(None, 2)) == 3) if k in "TtWw")
    if not syms:
        sys.exit("flight_show: %s has no symbols (give the unstripped binary)" % binary)
    starts = [a for a, _ in syms]

    def name(addr):
        i = bisect.bisect_right(starts, addr) - 1
        if i < 0:
            return hex(addr)
        off = addr - syms[i][0]
        return syms[i][1].strip() if off == 0 else "%s+0x%x" % (syms[i][1].strip(), off)
    return name


def pair(recs, slow_ms):
    """Each connection is (node, local address, peer address). Its far end is the connection whose local is this
    one's peer and whose peer is this one's local, on another process."""
    conns = collections.OrderedDict()
    for r in recs:
        if not r.event.startswith("sock."):
            continue
        e = ENDS.search(r.text)
        if not e or e.group(2) == "-" or e.group(1) == "-":
            continue
        k = (r.node, r.what, r.pid, e.group(1), e.group(2))
        c = conns.setdefault(k, {"tx": [], "rx": [], "close": None, "first": r.t, "last": r.t, "trouble": []})
        c["last"] = r.t
        m = RANGE.search(r.text)
        if m:
            c[m.group(1)].append((int(m.group(2)), int(m.group(3)), r.t))
        if r.event in ("sock.close", "sock.eof", "sock.shutdown") or r.event.endswith(".error") or r.event.endswith(".timeout"):
            t = TOTALS.search(r.text)
            c["trouble" if r.event != "sock.close" else "trouble"].append((r.t, r.event, r.text))
            if t:
                c["close"] = (int(t.group(1)), int(t.group(2)), r.event, r.t)
    seen = set()
    n_pairs = 0
    for k, c in conns.items():
        if k in seen:
            continue
        far = [k2 for k2 in conns if k2[3] == k[4] and k2[4] == k[3] and k2[:3] != k[:3] and abs(conns[k2]["first"] - c["first"]) < 3600]
        print("\nCONNECTION %s %s[%d] %s -> %s   %s .. %s" % (k[0], k[1], k[2], k[3], k[4], stamp(c["first"]), stamp(c["last"])))
        if not far:
            print("  far end not in these records (%d send range(s), %d receive range(s) recorded at this end)" % (len(c["tx"]), len(c["rx"])))
            for t, ev, text in c["trouble"][-3:]:
                print("  %s %s %s" % (stamp(t), ev, text[:260]))
            continue
        k2 = far[0]
        seen.add(k2)
        n_pairs += 1
        d = conns[k2]
        print("  FAR END  %s %s[%d] %s -> %s" % (k2[0], k2[1], k2[2], k2[3], k2[4]))
        for a, b, na, nb in ((c, d, k, k2), (d, c, k2, k)):
            sent = sum(y - x for x, y, _ in a["tx"])
            got = sum(y - x for x, y, _ in b["rx"])
            hi_tx = max([y for _, y, _ in a["tx"]] or [0])
            hi_rx = max([y for _, y, _ in b["rx"]] or [0])
            line = "  %s -> %s: %d B in %d send(s) recorded; %d B in %d receive(s) recorded" % (na[0], nb[0], sent, len(a["tx"]), got, len(b["rx"]))
            if a["close"]:
                line += "; the sender's own total at its %s: %d B" % (a["close"][2], a["close"][0])
            if b["close"]:
                line += "; the receiver's own total at its %s: %d B" % (b["close"][2], b["close"][1])
            print(line)
            if not a["tx"] or not b["rx"]:
                if sent or got:
                    print("     (ranges are recorded at level io; one end has none, so arrival times cannot be worked out)")
                continue
            ends = sorted((y, t) for _, y, t in b["rx"])
            ends_y = [y for y, _ in ends]
            worst, late, missing = (0.0, None), [], []
            for x, y, t in a["tx"]:
                i = bisect.bisect_left(ends_y, y)
                if i >= len(ends):
                    missing.append((x, y, t))
                    continue
                ms = (ends[i][1] - t) * 1000
                if ms > worst[0]:
                    worst = (ms, (x, y, t))
                if ms > slow_ms:
                    late.append((ms, x, y, t))
            print("     longest from send to received: %.1f ms%s; %d range(s) took over %g ms; sent up to byte %d, received up to byte %d" % (
                worst[0], " (bytes [%d..%d) sent %s)" % (worst[1][0], worst[1][1], stamp(worst[1][2])) if worst[1] else "", len(late), slow_ms, hi_tx, hi_rx))
            for ms, x, y, t in late[:20]:
                print("     SLOW %.1f ms: bytes [%d..%d) sent %s" % (ms, x, y, stamp(t)))
            if missing:
                print("     SENT AND NEVER RECEIVED in these records: %d range(s), bytes [%d..%d), the first sent %s" % (len(missing), missing[0][0], missing[-1][1], stamp(missing[0][2])))
        for cc, kk in ((c, k), (d, k2)):
            for t, ev, text in cc["trouble"][-2:]:
                print("  %s %s %s %s" % (stamp(t), kk[0], ev, text[:240]))
    print("\n%d connection(s) seen at both ends; %d seen at one end only" % (n_pairs, len(conns) - 2 * n_pairs))


def main():
    ap = argparse.ArgumentParser(description="FrogNet flight records, merged in time order", add_help=True)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--from", dest="t0"); ap.add_argument("--to", dest="t1")
    ap.add_argument("--only"); ap.add_argument("--node"); ap.add_argument("--what")
    ap.add_argument("--trouble", action="store_true"); ap.add_argument("--counts", action="store_true"); ap.add_argument("--pair", action="store_true")
    ap.add_argument("--slow", type=float, default=200.0); ap.add_argument("--names")
    a = ap.parse_args()
    import heapq
    t0, t1 = when(a.t0), when(a.t1)
    only = re.compile(a.only) if a.only else None

    def keep(r):
        return ((t0 is None or r.t >= t0) and (t1 is None or r.t <= t1) and (not a.node or a.node in r.node) and (not a.what or a.what in r.what)
                and (only is None or only.search(r.event) or only.search(r.text)) and (not a.pair or r.event.startswith("sock.")))
    paths = list(files_of(a.paths))
    read = collections.OrderedDict()                           # file -> [lines read, its first time, its last time, lines kept]
    def unordered():                                           # one file after another: only one is open at a time
        for p in paths:
            st = read.setdefault(p, [0, None, None, 0])
            try:
                for r in _raw(p):
                    st[0] += 1; st[1] = r.t if st[1] is None else min(st[1], r.t); st[2] = r.t if st[2] is None else max(st[2], r.t)
                    if keep(r):
                        st[3] += 1
                        yield r
            except OSError as e:
                st.append(str(e))
    if a.counts:
        c, spans, total = collections.Counter(), collections.OrderedDict(), 0
        for r in unordered():
            c[(r.node, r.what, r.event)] += 1
            sp = spans.setdefault(r.src, [0, r.t, r.t])
            sp[0] += 1; sp[1] = min(sp[1], r.t); sp[2] = max(sp[2], r.t)
            total += 1
        for (node, what, ev), n in sorted(c.items()):
            print("%8d  %s %s %s" % (n, node, what, ev))
        for p, (n, x, y) in spans.items():
            print("%s: %d line(s), %s .. %s" % (p, n, stamp(x), stamp(y)))
        print("%d line(s) from %d file(s)" % (total, len(spans)))
        return 0
    if a.pair:
        pair(sorted(unordered(), key=lambda r: r.t), a.slow)       # the socket lines only
        return 0
    names = symbols(a.names) if a.names else None
    # Time order over any number of files of any size, in bounded memory: each kept line goes, with its true time as
    # the key, through sort(1), which spills to disk past 256 MB.
    srt = subprocess.Popen(["sort", "-t", "\t", "-k1,1n", "-S", "256M", "-s"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, errors="replace", env=dict(os.environ, LC_ALL="C"))

    def feed():
        try:
            for r in unordered():
                if a.trouble and not TROUBLE.search(r.event) and not (r.event in ("child.end", "script.end", "php.end") and not re.search(r"\bstatus=(0|200|204|30\d)\b", r.text)):
                    continue
                srt.stdin.write("%d\t%s\n" % (int(r.t * 1e6), show(r, names)))
        except BrokenPipeError:
            pass
        finally:
            try:
                srt.stdin.close()
            except OSError:
                pass
    import threading
    th = threading.Thread(target=feed, daemon=True)
    th.start()
    try:
        for ln in srt.stdout:
            sys.stdout.write(ln.split("\t", 1)[1])
    except BrokenPipeError:
        srt.kill()
    th.join(timeout=5)
    nothing_says_why(a, paths, read)
    return 0


def nothing_says_why(a, paths, read):
    """[NOTHING_SHOWN_SAYS_WHY_V1] (John's nodes, 2 Dec 2026: this printed nothing, twice, and nothing said whether the
    recorder was not running, the file was not there, or the time asked for was not in it.) When no line was shown, say
    on stderr, for every file named: whether it is there, how many lines it has and from when to when, and -- for the
    node recorder's own file -- how old its last line is, which says whether the recorder is writing."""
    if any(st[3] for st in read.values()):
        return
    now = time.time()
    say = lambda t: sys.stderr.write("flight_show: " + t + "\n")
    say("nothing to show%s. This machine's time now: %s" % (" between %s and %s" % (a.t0 or "the start", a.t1 or "the end") if a.t0 or a.t1 else "", stamp(now)))
    if not paths:
        say("no file: %s holds no .log file" % " ".join(a.paths))
    for p in paths:
        st = read.get(p)
        if st is None or len(st) > 4 or not os.path.exists(p):
            say("  %s: %s" % (p, st[4] if st and len(st) > 4 else "there is no such file"))
        elif not st[0]:
            say("  %s: is there, with no line in it" % p)
        else:
            more = ""
            if os.path.basename(p).startswith("recorder.log") and not p.endswith(".1"):
                age = now - st[2]
                more = "; its last line is %.0f s old: the recorder %s" % (age, "is writing" if age < 15 else "is NOT writing (systemctl status frognet-recorder says why)")
            say("  %s: %d line(s), from %s to %s; none of them %s%s"
                % (p, st[0], stamp(st[1]), stamp(st[2]), "in that time" if (a.t0 or a.t1) and not (a.only or a.node or a.what or a.trouble) else "in that time and matching what was asked for", more))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:               # the reader (head, less) has seen enough
        sys.exit(0)
