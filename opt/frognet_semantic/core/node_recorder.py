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

The file: /var/lib/frognet/recorder/recorder.log (FROGNET_RECORDER_DIR), 20 MB, then recorder.log.1; the boot before's last
lines are also kept whole in recorder.before-this-boot.log.
"""
import os
import subprocess
import sys
import time

BUILD = "node-recorder-v2-20261201c [A_NODE_RECORDS_WHAT_IT_WAS_DOING_V1]"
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
        self.before()
        self.f = open(LOG, "a")
        try:
            self.kmsg = os.open("/dev/kmsg", os.O_RDONLY | os.O_NONBLOCK); os.lseek(self.kmsg, 0, os.SEEK_END)
        except OSError:
            self.kmsg = None
        mount, kind = filesystem(DIR)
        kept = kind not in ("tmpfs", "ramfs", "overlay", "zram")
        self.say("START %s on %s, boot %s; a line a second, each on the disk before the next; %s is on %s (%s)%s"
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

    def say(self, text):
        self.f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
        self.f.flush(); os.fsync(self.f.fileno())
        if self.f.tell() > MOST:
            self.f.close(); os.replace(LOG, LOG + ".1"); self.f = open(LOG, "a")
            self.say("START %s (the file before is %s.1), boot %s" % (BUILD, LOG, read("/proc/sys/kernel/random/boot_id").strip()[:8]))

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
            self.say("kmsg: " + text[:400])

    def run(self):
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
                self.say("tcp-by-peer " + tcp_by_peer())
            if tick % 10 == 0:
                thr = throttled()
                self.say("wg %s%s" % (wireguard(), (" | thr " + thr) if thr else ""))
            c0, n0, t0, s0, q0, p0 = c1, n1, t1, s1, q1, p1


if __name__ == "__main__":
    print("[RECORDER] %s writing %s" % (BUILD, LOG), flush=True)
    try:
        Recorder().run()
    except KeyboardInterrupt:
        sys.exit(0)
