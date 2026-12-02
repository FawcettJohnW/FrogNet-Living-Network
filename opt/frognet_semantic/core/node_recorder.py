#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
################################################################
"""core/node_recorder.py -- [A_NODE_RECORDS_WHAT_IT_WAS_DOING_V1] what this machine was doing, second by second, kept on
its disk so that it is still there after the machine has locked up and been restarted.

John, 1 Dec 2026, of 400,000-ticket races on his seven nodes: "there's something in the gathering of data from the
machines in NYC that is causing the other machines to lock up for a while. In particular, it looks like the gateway
machine Seattle5 is locking up hard. I have to reboot it to get it back. Make sure there is plenty of instrumentation
to tell what is going on in here and why." A machine that locks says nothing after it locks, and its journal may not
be on disk; so what it was doing BEFORE is written, one line a second, each line on the disk before the next is begun.

What a line holds (the numbers are for that second unless they are levels):
  cpu      the processors' time: user, system, irq, softirq, iowait, idle (percent of all cores)
  load     the 1-minute load, tasks running / tasks in all
  mem      MB available, free, in the page cache waiting to be written, in the kernel's slabs; swap used
  net      for each interface: bytes and packets in and out, dropped in and out, errors
  softnet  packets the kernel dropped at its own queue, and times it ran out of its budget
  softirq  NET_RX and NET_TX interrupts taken
  tcp      segments in, out, retransmitted; timeouts; connections opened, reset; sockets in use, orphans, MB of buffers
  ct       connections the firewall is tracking, and the most it will track
  wifi     each wireless interface's link quality and signal
  temp     the processor's temperature; thr: the Pi firmware's under-voltage / throttling word, when it gives one
  procs    processes and threads in all; the five that took the most processor time, with their threads and MB
  wg       each WireGuard peer: seconds since its last handshake, bytes in and out (every 10 s)
  tcp-by-peer  this machine's own TCP connections, by the address at the far end (every 5 s): how many, bytes waiting
           to be sent and to be read, bytes sent and not yet acknowledged, segments retransmitted in all, the smallest
           congestion window and the longest retransmission timer. A peer whose connections back up shows here.
and, as they are said, the kernel's own messages (kmsg:). A line "DID NOT RUN" says the recorder itself was kept from
running for more than 3 s: the machine was stopped, not only its network.

At its start it says, in the journal and in the file, the last lines the boot before left: what the machine was doing
when it stopped. Nobody has to run a command to learn that.

[EVERYTHING_IS_RECORDED_V1] (v3) Each line is a line of the flight record (core/flight.py): the node's clock to the
microsecond with its offset from UTC, the node's name, "recorder[pid]", an event, the text; core/flight_show.py reads
this file with every program's own record as one record in time order. And these are recorded as well:
  net.change    every link, address and route the kernel adds, removes or changes, as it happens (`ip monitor`); at the
                switch's "io" and "calls" every neighbour (ARP) change too
  hosts.changed /etc/hosts rewritten: which lines went and which came
  ping          every machine named in /etc/hosts is sent one ICMP echo a second from one raw socket (the 10 s line
                names the interface and next hop this machine reaches it through). As it happens:
                ping.lost (a machine that had been answering did not answer), ping.back (it answers again, and for how
                long it had not); every 10 s the worst and mean round trip and how many went unanswered, per machine;
                at "io" every single echo
  addr.is, route.is, link.is, hosts.is   at the start, every 10 minutes and (hosts.is) at every rewrite: this machine's
                addresses, routes, links and the lines of /etc/hosts, whole. With net.change and hosts.changed between
                them these are enough to stand the machine's network up again in the simulator (simulation/flight_feed.py)
  clock         once a minute, whether this machine's clock is synchronised and how far off it says it is (the
                records of two machines are put side by side by their clocks)
  ours          every 10 s, every FrogNet process: pid, threads, MB, descriptors, percent of a processor
  capture       at "io" and "calls" the first 96 bytes of every packet on every interface are kept by tcpdump in
                /var/lib/frognet/flight/packets.pcap* (5 files of 20 MB, the oldest overwritten); stopped at "events"
The switch (/etc/frognet/flight) does not turn the once-a-second line off: that line is what a locked machine leaves.

The file: /var/lib/frognet/recorder/recorder.log (FROGNET_RECORDER_DIR), 20 MB, then recorder.log.1; the boot before's last
lines are also kept whole in recorder.before-this-boot.log.
"""
import atexit
import collections
import os
import signal
import select
import socket
import struct
import subprocess
import sys
import threading
import time

SWITCH = os.environ.get("FROGNET_FLIGHT_SWITCH", "/etc/frognet/flight")
FLIGHT_DIR = os.environ.get("FROGNET_FLIGHT_DIR", "/var/lib/frognet/flight")
HOSTS = os.environ.get("FROGNET_RECORDER_HOSTS", "/etc/hosts")
OURS = ("frognet", "fdf", "ribbit", "worldshepherd", "comms-", "rlite", "wg-quick", "dnsmasq", "hostapd", "wpa_supplicant", "apache2", "mariadbd", "mysqld")


def node_name():
    h = socket.gethostname()
    return h.split(".", 1)[1] if h.startswith("FrogNetHost.") and "." in h else h


def level():
    """the flight record's switch: 0 off, 1 events, 2 io, 3 calls"""
    w = os.environ.get("FROGNET_FLIGHT") or (read(SWITCH).split() or ["events"])[0]
    return {"off": 0, "events": 1, "io": 2, "calls": 3, "pedantic": 3}.get(w.lower(), 1)


def hosts_lines():
    return [" ".join(l.split()) for l in read(HOSTS).split("\n") if l.strip() and not l.lstrip().startswith("#")]


def my_addresses():
    out = set()
    try:
        for l in subprocess.run(["ip", "-4", "-o", "addr"], capture_output=True, text=True, timeout=5).stdout.split("\n"):
            f = l.split()
            if "inet" in f:
                out.add(f[f.index("inet") + 1].split("/")[0])
    except (OSError, subprocess.SubprocessError):
        pass
    return out


def route_dev(address):
    """the interface this machine sends to that address through, and the next hop if there is one ("wg0", "wlan1 via 10.250.250.1")"""
    try:
        f = subprocess.run(["ip", "-o", "route", "get", address], capture_output=True, text=True, timeout=5).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return "?"
    dev = f[f.index("dev") + 1] if "dev" in f else "?"
    return dev + (" via " + f[f.index("via") + 1] if "via" in f else "")


def checksum(b):
    if len(b) % 2:
        b += b"\0"
    s = sum(struct.unpack("!%dH" % (len(b) // 2), b))
    s = (s >> 16) + (s & 0xffff)
    s += s >> 16
    return ~s & 0xffff

BUILD = "node-recorder-v4-20261202a [A_LINE_IS_PUT_ON_THE_DISK_BY_ONE_THREAD_OF_ITS_OWN_V1] [A_NODE_RECORDS_WHAT_IT_WAS_DOING_V1] [EVERYTHING_IS_RECORDED_V1]"
# (Seattle5, 1 Dec 2026: the first lock-up the recorder ran through left nothing after the restart. That node keeps no
# journal across a restart either: its /var/log does not outlive one.) The record is kept under /var/lib, which does,
# and the recorder says at its start what kind of filesystem it is writing to.
DIR = os.environ.get("FROGNET_RECORDER_DIR", "/var/lib/frognet/recorder")
LOG, MOST = os.path.join(DIR, "recorder.log"), 20 * 1024 * 1024
HZ = os.sysconf("SC_CLK_TCK")
PAGE_MB = os.sysconf("SC_PAGE_SIZE") / 1048576.0


def read(path, default=""):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return default


def filesystem(path):
    """(mount point, type) of the filesystem `path` is on"""
    best = ("/", "?")
    real = os.path.realpath(path)
    for line in read("/proc/mounts").split("\n"):
        v = line.split()
        if len(v) >= 3 and (real == v[1] or real.startswith(v[1].rstrip("/") + "/")) and len(v[1]) >= len(best[0]):
            best = (v[1], v[2])
    return best


def cpu():
    p = read("/proc/stat").split("\n", 1)[0].split()[1:9]
    return [int(x) for x in p] if len(p) == 8 else [0] * 8      # user nice system idle iowait irq softirq steal


def interfaces():
    out = {}
    for line in read("/proc/net/dev").split("\n")[2:]:
        if ":" not in line:
            continue
        name, rest = line.split(":", 1); v = rest.split(); name = name.strip()
        if name == "lo" or len(v) < 16:
            continue
        out[name] = (int(v[0]), int(v[1]), int(v[2]), int(v[3]), int(v[8]), int(v[9]), int(v[10]), int(v[11]))
    return out                                                  # rxB rxP rxErr rxDrop txB txP txErr txDrop


def table(path, want):
    """a /proc/net/snmp or netstat file: {name: value} for the rows in `want` ({"Tcp": [...], "TcpExt": [...]})"""
    out, lines = {}, read(path).split("\n")
    for i in range(0, len(lines) - 1, 2):
        head, vals = lines[i].split(), lines[i + 1].split()
        if not head or head[0].rstrip(":") not in want:
            continue
        for k, v in zip(head[1:], vals[1:]):
            if k in want[head[0].rstrip(":")]:
                out[k] = int(v)
    return out


def tcp():
    t = table("/proc/net/snmp", {"Tcp": ["InSegs", "OutSegs", "RetransSegs", "ActiveOpens", "PassiveOpens", "EstabResets", "OutRsts"]})
    t.update(table("/proc/net/netstat", {"TcpExt": ["TCPTimeouts", "ListenDrops", "TCPAbortOnTimeout", "TCPBacklogDrop", "TCPRcvQDrop"]}))
    return t


def softnet():
    drop = squeeze = 0
    for line in read("/proc/net/softnet_stat").split("\n"):
        v = line.split()
        if len(v) >= 3:
            drop += int(v[1], 16); squeeze += int(v[2], 16)
    return drop, squeeze


def softirq():
    rx = tx = 0
    for line in read("/proc/softirqs").split("\n"):
        v = line.split()
        if v and v[0] == "NET_RX:": rx = sum(int(x) for x in v[1:])
        if v and v[0] == "NET_TX:": tx = sum(int(x) for x in v[1:])
    return rx, tx


def processes():
    """{pid: (name, cpu ticks, threads, MB)}"""
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        s = read("/proc/%s/stat" % d)
        r = s.rfind(")")
        if r < 0:
            continue
        f = s[r + 2:].split()
        if len(f) < 22:
            continue
        out[d] = (s[s.find("(") + 1:r], int(f[11]) + int(f[12]), int(f[17]), int(f[21]) * PAGE_MB)
    return out


def named(pid, name):
    """a python3 is named by what it runs"""
    if not name.startswith("python"):
        return name
    a = [x for x in read("/proc/%s/cmdline" % pid).split("\0") if x]
    return ("py:" + os.path.basename(next((x for x in a[1:] if not x.startswith("-")), name)))[:28]


def mem():
    m = {}
    for line in read("/proc/meminfo").split("\n"):
        k, _, v = line.partition(":")
        if v:
            m[k] = int(v.split()[0]) // 1024
    return m


def wifi():
    out = []
    for line in read("/proc/net/wireless").split("\n")[2:]:
        v = line.split()
        if len(v) >= 4:
            out.append("%s q%s s%s" % (v[0].rstrip(":"), v[2].rstrip("."), v[3].rstrip(".")))
    return " ".join(out)


def wireguard():
    try:
        r = subprocess.run(["wg", "show", "all", "dump"], capture_output=True, text=True, timeout=3).stdout
    except Exception as e:
        return "not read (%s)" % e
    now, out = time.time(), []
    for line in r.split("\n"):
        v = line.split("\t")
        if len(v) == 9:                                         # a peer: iface pub psk endpoint allowed handshake rx tx keepalive
            out.append("%s>%s hs%s rx%s tx%s" % (v[0], v[4].split("/")[0], int(now - int(v[5])) if v[5] != "0" else "never", v[6], v[7]))
    return " ".join(out) or "no peers"


def tcp_by_peer():
    """ss -tinHO: one line a connection, with the kernel's own counters; summed by the far end's address"""
    import re
    try:
        r = subprocess.run(["ss", "-tinHO"], capture_output=True, text=True, timeout=4).stdout
    except Exception as e:
        return "not read (%s)" % e
    by = {}
    for line in r.split("\n"):
        v = line.split()
        if len(v) < 5 or v[0] != "ESTAB":
            continue
        peer = v[4].rsplit(":", 1)[0].strip("[]")
        if peer.startswith("127.") or peer == "::1":
            continue
        g = lambda name, d=0: (lambda m: float(m.group(1)) if m else d)(re.search(r"\b%s:([0-9.]+)" % name, line))
        b = by.setdefault(peer, [0, 0, 0, 0, 0, 1 << 30, 0.0])
        b[0] += 1; b[1] += int(v[2]); b[2] += int(v[1]); b[3] += int(g("unacked")); b[4] += int(g("bytes_retrans"))
        b[5] = min(b[5], int(g("cwnd", 1 << 30))); b[6] = max(b[6], g("rto"))
    return " ".join("%s[%d conn sendq %d recvq %d unacked %d retransB %d cwnd>=%s rto<=%.0f]" % (k, b[0], b[1], b[2], b[3], b[4], b[5] if b[5] < (1 << 30) else "-", b[6])
                    for k, b in sorted(by.items())) or "no connections"


def throttled():
    try:
        return subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=2).stdout.strip().replace("throttled=", "")
    except Exception:
        return ""


class Recorder:
    def __init__(self):
        os.makedirs(DIR, exist_ok=True)
        self.node, self.lock = node_name(), threading.Lock()
        self.before()
        self.f = open(LOG, "a")
        # [A_LINE_IS_PUT_ON_THE_DISK_BY_ONE_THREAD_OF_ITS_OWN_V1] (Seattle3B, 2 Dec 2026: "DID NOT RUN for 7.0 s" with 4.9 GB
        # free and the disk busy -- the loop that samples the machine wrote each line and waited for fsync itself, so a
        # busy disk read as a stopped machine. John: "Logging should be done through a separate output thread that takes a
        # queue.") say() puts a line, with the time it was said, on self.q; the recorder-write thread writes what is there
        # and fsyncs. The sampling loop never waits for the disk: DID NOT RUN now says the machine, and a disk that kept
        # the lines waiting is said in a line of its own (DISK WAITED).
        self.q, self.q_have, self.wlock = collections.deque(), threading.Event(), threading.Lock()
        threading.Thread(target=self._write_lines, name="recorder-write", daemon=True).start()
        atexit.register(self._drain)
        try:
            self.kmsg = os.open("/dev/kmsg", os.O_RDONLY | os.O_NONBLOCK); os.lseek(self.kmsg, 0, os.SEEK_END)
        except OSError:
            self.kmsg = None
        mount, kind = filesystem(DIR)
        kept = kind not in ("tmpfs", "ramfs", "overlay", "zram")
        self.say("START %s on %s, boot %s; a line a second, put on the disk (fsync) by a thread of its own; %s is on %s (%s)%s"
                 % (BUILD, os.uname().nodename, read("/proc/sys/kernel/random/boot_id").strip()[:8], DIR, mount, kind,
                    "" if kept else ": THAT DOES NOT OUTLIVE A RESTART -- this record will be gone after one"))
        print("[RECORDER] %s is on %s (%s)%s" % (DIR, mount, kind, ": kept across a restart" if kept else
              ": THAT DOES NOT OUTLIVE A RESTART; set FROGNET_RECORDER_DIR to a folder that does"), flush=True)

    def before(self):
        """what the boot before left: its last lines, said in the journal and kept whole"""
        lines = read(LOG).split("\n")
        boot = read("/proc/sys/kernel/random/boot_id").strip()[:8]
        starts = [i for i, l in enumerate(lines) if " START " in l]
        if not starts or ("boot %s" % boot) in lines[starts[-1]]:
            return                                              # nothing from a boot before this one
        last = [l for l in lines[starts[-1]:] if l][-40:]
        with open(os.path.join(DIR, "recorder.before-this-boot.log"), "w") as f:
            f.write("\n".join(l for l in lines[starts[-1]:] if l) + "\n")
        print("[RECORDER] %s: this machine was restarted. The last %d lines it recorded before (all of that boot: %s):"
              % (BUILD, len(last), os.path.join(DIR, "recorder.before-this-boot.log")), flush=True)
        for l in last:
            print("[RECORDER] before: " + l, flush=True)

    def say(self, text, event="sys"):
        t = time.time(); lt = time.localtime(t)
        self.q.append("%s.%06d%s %s recorder[%d] thr=%s %s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", lt), int((t % 1) * 1e6), time.strftime("%z", lt), self.node, os.getpid(),
                                                                    threading.current_thread().name.replace(" ", "_"), event, text))
        self.q_have.set()

    def _write_lines(self):                                     # the recorder-write thread
        while True:
            self.q_have.wait()
            self.q_have.clear()
            self._drain()

    def _drain(self):
        """every line said so far, on the disk (written and fsynced), in the order it was said"""
        with self.wlock:
            lines = []
            try:
                while True:
                    lines.append(self.q.popleft())
            except IndexError:
                pass
            if not lines:
                return
            t0 = time.monotonic()
            self.f.write("".join(lines)); self.f.flush(); os.fsync(self.f.fileno())
            took = time.monotonic() - t0
            if took > 1.0:
                t = time.time(); lt = time.localtime(t)
                self.f.write("%s.%06d%s %s recorder[%d] thr=recorder-write sys DISK WAITED %.1f s: the %d line(s) before this one took that long to be put on the disk (write and fsync). "
                             "They were said at the times they carry; the recorder itself went on running\n"
                             % (time.strftime("%Y-%m-%d %H:%M:%S", lt), int((t % 1) * 1e6), time.strftime("%z", lt), self.node, os.getpid(), took, len(lines)))
                self.f.flush(); os.fsync(self.f.fileno())
            self._rolled()

    def _rolled(self):
        if self.f.tell() > MOST:
            self.f.close(); os.replace(LOG, LOG + ".1"); self.f = open(LOG, "a")
            self.f.write("%s %s recorder[%d] thr=MainThread sys START %s (the file before is %s.1), boot %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S.000000%z"), self.node, os.getpid(), BUILD, LOG,
                                                                                                                  read("/proc/sys/kernel/random/boot_id").strip()[:8]))

    def kernel(self):
        while self.kmsg is not None:
            try:
                raw = os.read(self.kmsg, 8192)
            except BlockingIOError:
                return
            except OSError:
                continue                                        # a message overwritten before it was read: the next
            if not raw:
                return
            text = raw.decode("utf-8", "replace").split(";", 1)[-1].split("\n", 1)[0]
            self.say("kmsg: " + text[:400], "kmsg")

    # ---------------------------------------------------------------- [EVERYTHING_IS_RECORDED_V1] v3
    def is_now(self):
        """what the simulator needs to stand this machine up again: its addresses, its routes, what its hosts file names"""
        for event, cmd in (("addr.is", ["ip", "-o", "-4", "addr"]), ("route.is", ["ip", "-o", "-4", "route"]), ("link.is", ["ip", "-o", "link"])):
            try:
                out = subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
            except (OSError, subprocess.SubprocessError):
                continue
            self.say(" ; ".join(" ".join(l.replace("\\", " ").split()) for l in out.split("\n") if l.strip())[:6000], event)
        self.say(" ; ".join(hosts_lines())[:6000] or "-", "hosts.is")

    def watchers(self):
        self.is_now()
        self.hosts_was = hosts_lines()
        self.pings, self.devs, self.cap, self.cap_said = {}, {}, None, False
        for name, fn in (("net-changes", self.net_changes), ("ping", self.ping)):
            threading.Thread(target=self.guarded, args=(name, fn), name=name, daemon=True).start()

    def guarded(self, name, fn):
        try:
            fn()
        except Exception as e:                                  # a watcher that cannot run says so; the once-a-second line goes on
            self.say("the %s watcher ended: %s: %r" % (name, type(e).__name__, e), "recorder.WATCHER_ENDED")

    def net_changes(self):
        """every link, address and route change as the kernel makes it; neighbours too at io"""
        try:
            p = subprocess.Popen(["ip", "-o", "monitor", "all"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        except OSError as e:
            self.say("`ip monitor` could not be started (%s): link, address and route changes are not recorded" % e, "recorder.WATCHER_ENDED")
            return
        for ln in p.stdout:
            ln = " ".join(ln.split())
            if not ln:
                continue
            kind = ln.split("]", 1)[0].lstrip("[").lower() if ln.startswith("[") else "?"
            if kind.startswith("neigh") and level() < 2:
                continue
            self.say(ln[:400], "net.change")
        self.say("`ip monitor` ended (status %s): link, address and route changes are no longer recorded" % p.wait(), "recorder.WATCHER_ENDED")

    def hosts(self):
        now = hosts_lines()
        if now != self.hosts_was:
            gone, came = [l for l in self.hosts_was if l not in now], [l for l in now if l not in self.hosts_was]
            self.say("%s rewritten: %d line(s) now; gone: %s; came: %s" % (HOSTS, len(now), " ; ".join(gone)[:900] or "-", " ; ".join(came)[:900] or "-"), "hosts.changed")
            self.hosts_was = now
            self.say(" ; ".join(now)[:6000] or "-", "hosts.is")

    def ping(self):
        """one ICMP echo a second to every machine /etc/hosts names, from one raw socket"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
        except OSError as e:
            self.say("no raw ICMP socket (%s): the machines in %s are not pinged" % (e, HOSTS), "recorder.WATCHER_ENDED")
            return
        s.setblocking(False)
        ident, seq, mine, mine_at = os.getpid() & 0xffff, 0, set(), 0.0
        while True:
            t0 = time.monotonic()
            if t0 - mine_at > 30:
                mine, mine_at = my_addresses(), t0
                self.devs = {a: route_dev(a) for a in list(self.pings)}
            peers = []
            for l in hosts_lines():
                a = l.split()[0]
                if a.count(".") == 3 and not a.startswith("127.") and a not in mine and a not in peers:
                    peers.append(a)
            peers = peers[:64]
            seq = (seq + 1) & 0xffff
            sent = {}
            for a in peers:
                body = struct.pack("!d", time.monotonic())
                pkt = struct.pack("!BBHHH", 8, 0, 0, ident, seq) + body
                pkt = struct.pack("!BBHHH", 8, 0, checksum(pkt), ident, seq) + body
                try:
                    s.sendto(pkt, (a, 0)); sent[a] = None
                except OSError as e:
                    sent[a] = "send: %s" % e.strerror
            end = t0 + 0.9
            while time.monotonic() < end and any(v is None for v in sent.values()):
                if not select.select([s], [], [], max(0.0, end - time.monotonic()))[0]:
                    break
                try:
                    data, (frm, _) = s.recvfrom(256)
                except OSError:
                    continue
                ihl = (data[0] & 0xf) * 4
                if len(data) >= ihl + 16 and data[ihl] == 0 and struct.unpack("!HH", data[ihl + 4:ihl + 8]) == (ident, seq) and sent.get(frm, 0) is None:
                    sent[frm] = (time.monotonic() - struct.unpack("!d", data[ihl + 8:ihl + 16])[0]) * 1000.0
            lv = level()
            with self.lock:
                for a in peers:
                    st = self.pings.setdefault(a, {"n": 0, "lost": 0, "sum": 0.0, "max": 0.0, "since": None, "ever": False})
                    v = sent.get(a)
                    st["n"] += 1
                    if isinstance(v, float):
                        st["sum"] += v; st["max"] = max(st["max"], v)
                    else:
                        st["lost"] += 1
                for a in [a for a in self.pings if a not in peers]:
                    del self.pings[a]
            for a in peers:
                st, v = self.pings[a], sent.get(a)
                if isinstance(v, float):
                    if st["since"] is not None:
                        self.say("peer=%s answers again after %.0f s of not answering (rtt %.1f ms)" % (a, time.monotonic() - st["since"], v), "ping.back")
                    st["since"], st["ever"] = None, True
                    if lv >= 2:
                        self.say("peer=%s rtt_ms=%.2f" % (a, v), "ping")
                else:
                    if st["since"] is None:
                        st["since"] = time.monotonic()
                        if st["ever"]:
                            self.say("peer=%s did not answer an echo it had been answering (%s)" % (a, v or "no reply in 0.9 s"), "ping.lost")
                    if lv >= 2:
                        self.say("peer=%s %s" % (a, v or "no reply in 0.9 s"), "ping")
            time.sleep(max(0.0, 1.0 - (time.monotonic() - t0)))

    def ping_summary(self):
        with self.lock:
            parts = ["%s dev=%s %d/%d lost, mean %.1f max %.1f ms%s" % (a, self.devs.get(a, "?").replace(" ", "_"), st["lost"], st["n"], st["sum"] / max(1, st["n"] - st["lost"]), st["max"], "" if st["ever"] else " (never answered)")
                     for a, st in sorted(self.pings.items()) if st["n"]]
            for st in self.pings.values():
                st.update(n=0, lost=0, sum=0.0, max=0.0)
        if parts:
            self.say("; ".join(parts), "ping.10s")

    def clock(self):
        for cmd in (["chronyc", "-n", "tracking"], ["timedatectl", "show", "-p", "NTPSynchronized", "-p", "TimeUSec", "-p", "Timezone"]):
            try:
                out = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            except (OSError, subprocess.SubprocessError):
                continue
            if out.returncode == 0 and out.stdout.strip():
                keep = [l for l in out.stdout.split("\n") if l.split(":")[0].strip() in ("Reference ID", "Stratum", "System time", "Last offset", "RMS offset", "Leap status") or "=" in l]
                self.say("%s: %s" % (cmd[0], " | ".join(" ".join(l.split()) for l in keep)[:500]), "clock")
                return
        self.say("neither chronyc nor timedatectl answered: how far this clock is from true time is not known", "clock")

    def ours(self, p0, p1, dt):
        parts = []
        for pid, (name, ticks, threads, mb) in p1.items():
            cmd = read("/proc/%s/cmdline" % pid).replace("\0", " ")
            if not any(o in cmd or o in name for o in OURS):
                continue
            try:
                fds = len(os.listdir("/proc/%s/fd" % pid))
            except OSError:
                fds = -1
            parts.append("%s/%s %dthr %dMB %dfd %.0f%%" % (named(pid, name), pid, threads, mb, fds, 100.0 * (ticks - p0.get(pid, (0, ticks))[1]) / HZ / dt))
        self.say(" ".join(sorted(parts))[:3000] or "-", "ours")

    def capture(self):
        """packet headers at io and calls; nothing at events and off"""
        want = level() >= 2
        if want and self.cap is None:
            try:
                os.makedirs(FLIGHT_DIR, exist_ok=True)
                self.cap = subprocess.Popen(["tcpdump", "-i", "any", "-n", "-s", "96", "-C", "20", "-W", "5", "-Z", "root", "-w", os.path.join(FLIGHT_DIR, "packets.pcap")],
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.say("packet headers are being kept in %s/packets.pcap* (tcpdump pid %d, 96 bytes a packet, 5 files of 20 MB)" % (FLIGHT_DIR, self.cap.pid), "capture.start")
            except OSError as e:
                if not self.cap_said:
                    self.cap_said = True
                    self.say("tcpdump could not be started (%s): packets are not kept (apt install tcpdump)" % e, "capture.NOT_STARTED")
        elif self.cap is not None and (not want or self.cap.poll() is not None):
            if self.cap.poll() is None:
                self.cap.terminate()
            self.say("packet capture ended (status %s)" % self.cap.wait(), "capture.end")
            self.cap = None

    def run(self):
        self.watchers()
        c0, n0, t0, s0, q0, p0, at, tick = cpu(), interfaces(), tcp(), softnet(), softirq(), processes(), time.monotonic(), 0
        while True:
            time.sleep(max(0.0, 1.0 - (time.monotonic() - at) % 1.0))
            now = time.monotonic(); dt = now - at; at = now; tick += 1
            if dt > 3.0:
                self.say("DID NOT RUN for %.1f s: this recorder was kept from running (the machine was stopped, or had no processor or memory for it)" % dt)
            self.kernel()
            c1, n1, t1, s1, q1, p1 = cpu(), interfaces(), tcp(), softnet(), softirq(), processes()
            d = [b - a for a, b in zip(c0, c1)]; tot = float(sum(d)) or 1.0
            m = mem()
            load = read("/proc/loadavg").split()
            net = " ".join("%s[in %dB %dp drop %d err %d | out %dB %dp drop %d err %d]" % ((k,) + tuple(
                  n1[k][i] - n0.get(k, n1[k])[i] for i in (0, 1, 3, 2, 4, 5, 7, 6))) for k in sorted(n1)
                  if any(n1[k][i] != n0.get(k, n1[k])[i] for i in range(8)))
            top = sorted(((p1[k][1] - p0.get(k, p1[k])[1], k) for k in p1), reverse=True)[:5]
            procs = " ".join("%s/%s %.0f%% %dthr %dMB" % (named(k, p1[k][0]), k, 100.0 * used / HZ / dt, p1[k][2], p1[k][3]) for used, k in top if used > 0)
            sock = {}
            for line in read("/proc/net/sockstat").split("\n"):
                if line.startswith("TCP:"):
                    v = line.split(); sock = dict(zip(v[1::2], v[2::2]))
            ct = "%s/%s" % (read("/proc/sys/net/netfilter/nf_conntrack_count").strip() or "-", read("/proc/sys/net/netfilter/nf_conntrack_max").strip() or "-")
            temp = read("/sys/class/thermal/thermal_zone0/temp").strip()
            line = ("cpu us %.0f sy %.0f irq %.0f sirq %.0f iow %.0f idle %.0f | load %s %s | mem avail %d free %d dirty %d slab %d swap %d | "
                    "softnet drop %d squeeze %d | softirq rx %d tx %d | tcp in %d out %d retrans %d timeouts %d opened %d resets %d sockets %s orphans %s bufMB %.0f | "
                    "ct %s | wifi %s | temp %s | procs %d threads %d | top %s | net %s"
                    % (100 * (d[0] + d[1]) / tot, 100 * d[2] / tot, 100 * d[5] / tot, 100 * d[6] / tot, 100 * d[4] / tot, 100 * d[3] / tot,
                       load[0] if load else "-", load[3] if len(load) > 3 else "-",
                       m.get("MemAvailable", 0), m.get("MemFree", 0), m.get("Dirty", 0) + m.get("Writeback", 0), m.get("Slab", 0), m.get("SwapTotal", 0) - m.get("SwapFree", 0),
                       s1[0] - s0[0], s1[1] - s0[1], q1[0] - q0[0], q1[1] - q0[1],
                       t1.get("InSegs", 0) - t0.get("InSegs", 0), t1.get("OutSegs", 0) - t0.get("OutSegs", 0), t1.get("RetransSegs", 0) - t0.get("RetransSegs", 0),
                       t1.get("TCPTimeouts", 0) - t0.get("TCPTimeouts", 0),
                       t1.get("ActiveOpens", 0) + t1.get("PassiveOpens", 0) - t0.get("ActiveOpens", 0) - t0.get("PassiveOpens", 0),
                       t1.get("EstabResets", 0) + t1.get("OutRsts", 0) - t0.get("EstabResets", 0) - t0.get("OutRsts", 0),
                       sock.get("inuse", "-"), sock.get("orphan", "-"), int(sock.get("mem", 0)) * PAGE_MB,
                       ct, wifi() or "-", ("%.1fC" % (int(temp) / 1000.0)) if temp.isdigit() else "-",
                       len(p1), sum(v[2] for v in p1.values()), procs or "-", net or "-"))
            self.say(line)
            if tick % 5 == 0:
                self.say("tcp-by-peer " + tcp_by_peer(), "tcp-by-peer")
            if tick % 10 == 0:
                thr = throttled()
                self.say("wg %s%s" % (wireguard(), (" | thr " + thr) if thr else ""), "wg")
                self.ours(p0, p1, dt)
                self.ping_summary()
            if tick % 60 == 1:
                self.clock()
            if tick % 600 == 0:
                self.is_now()
            self.hosts()
            self.capture()
            c0, n0, t0, s0, q0, p0 = c1, n1, t1, s1, q1, p1


if __name__ == "__main__":
    print("[RECORDER] %s writing %s" % (BUILD, LOG), flush=True)
    try:
        r = Recorder()
        signal.signal(signal.SIGTERM, lambda *_: (r._drain(), os._exit(0)))   # stopped: what was said is on the disk first
        r.run()
    except KeyboardInterrupt:
        sys.exit(0)
