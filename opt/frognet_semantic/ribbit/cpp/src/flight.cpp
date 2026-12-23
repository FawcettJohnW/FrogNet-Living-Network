/*##############################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
##############################################################*/
// flight.cpp -- [EVERYTHING_IS_RECORDED_V1] the flight record of one native (C++) process: the same record, the same
// line, the same switch and the same directory as core/flight.py writes for a Python process.
//
// Nothing here is chosen by a guess at a fault. It is linked into every FrogNet binary and library (tools/flight_flags.sh
// is the one place the flags are; every build script sources it) and records BY MECHANISM:
//
//   level    what is written                                                              how
//   events   the process starting (build, command line, pid, parent) and ending; every     the linker's --wrap on libc:
//            thread starting and ending; a fatal signal with its backtrace; every socket   every call the program makes
//            made, bound, listening, connected, accepted, shut down and closed, with the   to socket, connect, accept,
//            kernel's own counters (TCP_INFO) and the bytes it carried each way; every     close, send, recv, read, write,
//            read that found the far end gone; every send or receive that failed; every    poll ... goes through here
//            child (fork); once a second what the process is (threads, memory,
//            descriptors, CPU); every time the process did not run when it was due
//   io       events, and every send and receive: bytes, how long it took, and the range    the same wrappers
//            of the connection's stream it was ("tx=[1000..1420)" here is
//            "rx=[1000..1420)" at the far end, however the bytes were cut up); every
//            poll, select and epoll_wait: how long it waited and what was ready; every
//            setsockopt
//   calls    io, and every call and return of every function in FrogNet's own sources,     -finstrument-functions
//            by address (flight_show.py turns addresses into names from the binary),
//            with how long it ran
//
// and whatever the program says itself with flight_ev() (a request taken, a reply sent, a queue's depth).
//
// THE SWITCH is the first word of /etc/frognet/flight (FROGNET_FLIGHT_SWITCH; the environment's FROGNET_FLIGHT wins):
// off | events | io | calls; no file: events. It is looked at once a second, so it is changed on a running node.
// WHERE: /var/lib/frognet/flight/<node>.<program>.<pid>.log (FROGNET_FLIGHT_DIR), FROGNET_FLIGHT_MB (64) then .1 .
// SECRETS: what a socket carries is never written, only how many bytes; the word after --admin, --key, --password ...
// on a command line is written as its length.
//
// It can never end or change the program: every wrapper calls the real function with the same arguments and returns
// what it returned with errno as it left it; a record that cannot be written is not written.
#include <arpa/inet.h>
#include <atomic>
#include <cctype>
#include <cerrno>
#include <csetjmp>
#include <csignal>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <dirent.h>
#include <execinfo.h>
#include <fcntl.h>
#include <initializer_list>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <pthread.h>
#include <sys/epoll.h>
#include <linux/futex.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/times.h>
#include <sys/uio.h>
#include <sys/un.h>
#include <unistd.h>

#include "flight.h"

#define NOI __attribute__((no_instrument_function))
#define FLIGHT_BUILD "flight-cpp-v2-20261202a"

extern "C" {
int __real_socket(int, int, int);
int __real_connect(int, const struct sockaddr*, socklen_t);
int __real_accept(int, struct sockaddr*, socklen_t*);
int __real_accept4(int, struct sockaddr*, socklen_t*, int);
int __real_bind(int, const struct sockaddr*, socklen_t);
int __real_listen(int, int);
int __real_close(int);
int __real_shutdown(int, int);
ssize_t __real_send(int, const void*, size_t, int);
ssize_t __real_recv(int, void*, size_t, int);
ssize_t __real_sendto(int, const void*, size_t, int, const struct sockaddr*, socklen_t);
ssize_t __real_recvfrom(int, void*, size_t, int, struct sockaddr*, socklen_t*);
ssize_t __real_sendmsg(int, const struct msghdr*, int);
ssize_t __real_recvmsg(int, struct msghdr*, int);
ssize_t __real_read(int, void*, size_t);
ssize_t __real_write(int, const void*, size_t);
ssize_t __real_readv(int, const struct iovec*, int);
ssize_t __real_writev(int, const struct iovec*, int);
int __real_poll(struct pollfd*, nfds_t, int);
int __real_epoll_wait(int, struct epoll_event*, int, int);
int __real_select(int, fd_set*, fd_set*, fd_set*, struct timeval*);
int __real_setsockopt(int, int, int, const void*, socklen_t);
int __real_pthread_create(pthread_t*, const pthread_attr_t*, void* (*)(void*), void*);
pid_t __real_fork(void);
[[noreturn]] void __real__exit(int);
[[noreturn]] void __real__Exit(int);
int __real_vfprintf(FILE*, const char*, va_list);
int __real_fputs(const char*, FILE*);
int __real_puts(const char*);
size_t __real_fwrite(const void*, size_t, size_t, FILE*);
void __real_perror(const char*);
int __real___vfprintf_chk(FILE*, int, const char*, va_list);
}

namespace {

enum { NFD = 65536 };
std::atomic<int> g_level{0};
std::atomic<int> g_fd{-1};
long g_size = 0;                                      // the file's size: its writer's (whoever holds q_taker)
long g_cap = 64L * 1024 * 1024;
char g_node[80], g_what[48], g_path[512], g_dir[400], g_switch[400];
bool g_env_level = false;
bool g_service = false;                               // started by systemd: what it writes to stdout is its journal
std::atomic<unsigned char> g_sock[NFD];              // 0 not a socket of ours, 1 stream, 2 other
std::atomic<uint64_t> g_tx[NFD], g_rx[NFD];
thread_local int t_tid = 0;
thread_local int t_busy = 0;
thread_local int t_depth = 0;
thread_local uint64_t t_t0[256];

NOI inline uint64_t mono_us() { timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint64_t)t.tv_sec * 1000000u + t.tv_nsec / 1000; }
NOI inline int tid() { if (!t_tid) t_tid = (int)syscall(SYS_gettid); return t_tid; }

NOI int read_switch() {
  const char* e = getenv("FROGNET_FLIGHT");
  char w[32] = "";
  if (e && *e) { snprintf(w, sizeof w, "%s", e); g_env_level = true; }
  else {
    int fd = open(g_switch, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 1;
    ssize_t n = __real_read(fd, w, sizeof w - 1);
    __real_close(fd);
    if (n <= 0) return 1;
    w[n] = 0;
  }
  char* p = w; while (*p == ' ' || *p == '\n' || *p == '\t') ++p;
  char* q = p; while (*q && *q != ' ' && *q != '\n' && *q != '\t') { *q = (char)tolower(*q); ++q; }
  *q = 0;
  if (!strcmp(p, "off")) return 0;
  if (!strcmp(p, "io")) return 2;
  if (!strcmp(p, "calls") || !strcmp(p, "pedantic")) return 3;
  return 1;
}
NOI const char* level_name(int n) { return n == 0 ? "off" : n == 2 ? "io" : n == 3 ? "calls" : "events"; }

NOI void open_file() {
  snprintf(g_path, sizeof g_path, "%.380s/%.60s.%.47s.%d.log", g_dir, g_node, g_what, (int)getpid());
  mkdir(g_dir, 0755);
  int fd = open(g_path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
  struct stat st;
  g_size = fd >= 0 && fstat(fd, &st) == 0 ? (long)st.st_size : 0;
  g_fd.store(fd);
}

// [A_LINE_IS_PUT_ON_THE_DISK_BY_ONE_THREAD_OF_ITS_OWN_V1] (Seattle3B, 2 Dec 2026; John: "Logging should be done through a
// separate output thread that takes a queue.") Before, the thread a thing happened in wrote its line to the file itself:
// when the disk was busy, a session's reader, its writer, the watch thread -- whichever had something to record -- waited
// for the disk. Now a line is copied into a ring in memory and its thread goes on; one thread, flight-write, takes the
// lines out and writes them, as many as are there in one write(2).
//   the ring   Q_B bytes. A line is a 4-byte length and its bytes, at a multiple of 8. A thread reserves its place by
//              moving q_head (one compare-and-swap), copies its line in, then stores the length: the line is there. No
//              lock, no allocation: a line can be put from a signal handler.
//   full       the thread that has a line waits for room (the disk is a megabyte of lines behind). No line is dropped.
//   at once    a line written with say_always (process.start, process.end, a fatal signal, a level change) is on the
//              disk before the call returns: its thread takes the ring out itself.
//   a child    (fork) writes its own lines itself, as before: the flight-write thread is its parent's.
// What is lost that was not before: the lines of the last moments of a process that is killed outright (SIGKILL) or
// leaves by _exit, if flight-write had not written them yet.
enum : uint64_t { Q_B = 1u << 20 };
char* q_ring = nullptr;                               // Q_B bytes, zero wherever no line is
alignas(64) std::atomic<uint64_t> q_head{0};          // bytes reserved so far
alignas(64) std::atomic<uint64_t> q_tail{0};          // bytes taken out so far (its taker's)
std::atomic<int> q_taker{0};                          // the thread taking lines out now (its tid), 0: nobody
std::atomic<int> q_on{0};                             // 1: lines go through the ring (flight-write runs in this process)
std::atomic<uint32_t> q_lines{0}, q_room{0};          // futex words: a line was put; room was made
std::atomic<int> q_asleep{0}, q_waiting{0};           // flight-write sleeps; threads waiting for room
thread_local int t_open = 0;
NOI inline uint32_t* q_len(uint64_t at) { return reinterpret_cast<uint32_t*>(q_ring + (at & (Q_B - 1))); }
NOI inline long q_futex(std::atomic<uint32_t>* w, int op, uint32_t v, const timespec* t) { return syscall(SYS_futex, reinterpret_cast<uint32_t*>(w), op, v, t, nullptr, 0); }
NOI void q_copy_in(uint64_t at, const char* b, size_t n) {
  size_t o = (size_t)(at & (Q_B - 1)), first = n < Q_B - o ? n : (size_t)(Q_B - o);
  memcpy(q_ring + o, b, first); if (first < n) memcpy(q_ring, b + first, n - first);
}
NOI void q_copy_out(uint64_t at, char* b, size_t n) {
  size_t o = (size_t)(at & (Q_B - 1)), first = n < Q_B - o ? n : (size_t)(Q_B - o);
  memcpy(b, q_ring + o, first); if (first < n) memcpy(b + first, q_ring, n - first);
}
NOI void q_zero(uint64_t at, size_t n) {
  size_t o = (size_t)(at & (Q_B - 1)), first = n < Q_B - o ? n : (size_t)(Q_B - o);
  memset(q_ring + o, 0, first); if (first < n) memset(q_ring, 0, n - first);
}
// the file's writer (whoever holds q_taker; before the ring is on, the one thread there is): these bytes, whole lines
NOI void on_the_disk(const char* b, size_t n) {
  int fd = g_fd.load(std::memory_order_relaxed);
  if (g_size + (long)n > g_cap) {                     // this file is full: it becomes .1 and a new one begins
    char old[540]; snprintf(old, sizeof old, "%s.1", g_path);
    rename(g_path, old);
    open_file();
    if (fd >= 0) __real_close(fd);
    fd = g_fd.load();
  }
  if (fd >= 0) { ssize_t r = __real_write(fd, b, n); (void)r; g_size += (long)n; }
}
// every line that is in the ring now, on the disk, in the order the lines were put. True: it stopped at a place a
// thread has reserved and not yet filled (that thread wakes flight-write when it has).
NOI bool q_take() {
  static char out[128 * 1024];                        // its taker's: one taker at a time
  bool hole = false;
  for (;;) {
    const uint64_t t = q_tail.load(std::memory_order_relaxed); uint64_t p = t; size_t k = 0;
    while (k + 1500 < sizeof out && p != q_head.load(std::memory_order_acquire)) {
      const uint32_t n = __atomic_load_n(q_len(p), __ATOMIC_ACQUIRE);
      if (!n) { hole = true; break; }
      q_copy_out(p + 4, out + k, n); k += n; p += (4 + n + 7) & ~uint64_t(7);
    }
    if (p == t) return hole;
    on_the_disk(out, k);
    q_zero(t, (size_t)(p - t));
    q_tail.store(p, std::memory_order_release);
    if (q_waiting.load(std::memory_order_seq_cst)) { q_room.fetch_add(1, std::memory_order_seq_cst); q_futex(&q_room, FUTEX_WAKE, 1 << 30, nullptr); }
    if (hole) return true;
  }
}
// take the ring out on this thread, now (a line that must be on the disk before its caller goes on)
NOI void q_take_now() {
  const int me = tid();
  if (q_taker.load(std::memory_order_acquire) == me) return;       // a signal inside the taker itself: it is already taking
  for (int idle = 0;;) { int nobody = 0; if (q_taker.compare_exchange_weak(nobody, me, std::memory_order_acq_rel)) break; if (++idle > 64) { sched_yield(); idle = 0; } }
  q_take();
  q_taker.store(0, std::memory_order_release);
}
NOI void* q_writer(void*) {                           // flight-write
  pthread_setname_np(pthread_self(), "flight-write");
  sigset_t all; sigfillset(&all); pthread_sigmask(SIG_BLOCK, &all, nullptr);
  const int me = tid();
  for (;;) {
    const uint32_t seen = q_lines.load(std::memory_order_seq_cst);
    for (int idle = 0;;) { int nobody = 0; if (q_taker.compare_exchange_weak(nobody, me, std::memory_order_acq_rel)) break; if (++idle > 64) { sched_yield(); idle = 0; } }
    q_take();
    q_taker.store(0, std::memory_order_release);
    q_asleep.store(1, std::memory_order_seq_cst);
    const uint64_t t = q_tail.load(std::memory_order_seq_cst);
    const bool more = t != q_head.load(std::memory_order_seq_cst) && __atomic_load_n(q_len(t), __ATOMIC_SEQ_CST) != 0;
    if (!more) q_futex(&q_lines, FUTEX_WAIT, seen, nullptr);         // woken by the next line put (q_lines moved since: it does not sleep)
    q_asleep.store(0, std::memory_order_seq_cst);
  }
  return nullptr;
}
NOI void q_put(const char* b, size_t n) {
  const uint64_t need = (4 + n + 7) & ~uint64_t(7);
  uint64_t h = q_head.load(std::memory_order_relaxed);
  for (;;) {
    if (h + need - q_tail.load(std::memory_order_acquire) > Q_B) {   // full
      if (q_taker.load(std::memory_order_acquire) == tid()) { on_the_disk(b, n); return; }   // a signal inside the taker: it writes this one itself
      q_waiting.fetch_add(1, std::memory_order_seq_cst);
      const uint32_t r = q_room.load(std::memory_order_seq_cst);
      if (h + need - q_tail.load(std::memory_order_seq_cst) > Q_B) { timespec w{0, 200 * 1000 * 1000}; q_futex(&q_room, FUTEX_WAIT, r, &w); }
      q_waiting.fetch_sub(1, std::memory_order_seq_cst);
      h = q_head.load(std::memory_order_relaxed);
      continue;
    }
    t_open = 1;                                       // from here until its length is stored, this thread has a place reserved and not filled
    if (q_head.compare_exchange_weak(h, h + need, std::memory_order_acq_rel)) break;
    t_open = 0;
  }
  q_copy_in(h + 4, b, n);
  __atomic_store_n(q_len(h), (uint32_t)n, __ATOMIC_SEQ_CST);
  t_open = 0;
  q_lines.fetch_add(1, std::memory_order_seq_cst);
  if (q_asleep.load(std::memory_order_seq_cst)) q_futex(&q_lines, FUTEX_WAKE, 1, nullptr);
}
NOI void start_writing() {                            // the ring and its thread, for this process
  if (!q_ring) { void* m = mmap(nullptr, Q_B, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0); if (m == MAP_FAILED) return; q_ring = static_cast<char*>(m); }
  pthread_t t; pthread_attr_t a; pthread_attr_init(&a); pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED); pthread_attr_setstacksize(&a, 512 * 1024);
  if (__real_pthread_create(&t, &a, q_writer, nullptr) == 0) q_on.store(1, std::memory_order_release);
  pthread_attr_destroy(&a);
}

NOI void put(bool force, const char* event, const char* fmt, va_list ap) {
  if (g_fd.load(std::memory_order_relaxed) < 0 || (!force && g_level.load(std::memory_order_relaxed) < 1) || t_busy) return;
  t_busy = 1;
  int keep = errno;
  char b[1400];
  timespec ts; clock_gettime(CLOCK_REALTIME, &ts);
  struct tm tmv; localtime_r(&ts.tv_sec, &tmv);
  size_t n = strftime(b, 32, "%Y-%m-%d %H:%M:%S", &tmv);
  n += (size_t)snprintf(b + n, 16, ".%06ld", ts.tv_nsec / 1000);
  n += strftime(b + n, 8, "%z", &tmv);
  n += (size_t)snprintf(b + n, 200, " %s %s[%d] thr=%d %s ", g_node, g_what, (int)getpid(), tid(), event);
  int m = vsnprintf(b + n, sizeof b - n - 2, fmt, ap);
  if (m > 0) n += (size_t)m < sizeof b - n - 2 ? (size_t)m : sizeof b - n - 3;
  b[n++] = '\n';
  if (!q_on.load(std::memory_order_acquire) || t_open) {             // before flight-write runs; in a child; a signal that landed while this
    const int me = tid(); const bool mine = q_taker.load(std::memory_order_acquire) == me;   // thread was putting a line: this thread writes it
    if (!mine) for (int idle = 0;;) { int nobody = 0; if (q_taker.compare_exchange_weak(nobody, me, std::memory_order_acq_rel)) break; if (++idle > 64) { sched_yield(); idle = 0; } }
    on_the_disk(b, n);
    if (!mine) q_taker.store(0, std::memory_order_release);
  } else { q_put(b, n); if (force) q_take_now(); }
  errno = keep;
  t_busy = 0;
}
NOI void say(const char* event, const char* fmt, ...) __attribute__((format(printf, 2, 3)));
NOI void say(const char* event, const char* fmt, ...) { va_list ap; va_start(ap, fmt); put(false, event, fmt, ap); va_end(ap); }
NOI void say_always(const char* event, const char* fmt, ...) __attribute__((format(printf, 2, 3)));
NOI void say_always(const char* event, const char* fmt, ...) { va_list ap; va_start(ap, fmt); put(true, event, fmt, ap); va_end(ap); }

NOI void addr_text(const struct sockaddr* a, socklen_t len, char* out, size_t cap) {
  if (!a || len < sizeof(sa_family_t)) { snprintf(out, cap, "-"); return; }
  char h[INET6_ADDRSTRLEN] = "";
  if (a->sa_family == AF_INET) { auto* s = (const sockaddr_in*)a; inet_ntop(AF_INET, &s->sin_addr, h, sizeof h); snprintf(out, cap, "%s:%u", h, ntohs(s->sin_port)); }
  else if (a->sa_family == AF_INET6) { auto* s = (const sockaddr_in6*)a; inet_ntop(AF_INET6, &s->sin6_addr, h, sizeof h); snprintf(out, cap, "%s:%u", h, ntohs(s->sin6_port)); }
  else if (a->sa_family == AF_UNIX) { auto* s = (const sockaddr_un*)a; snprintf(out, cap, "unix:%.90s", len > sizeof(sa_family_t) ? (s->sun_path[0] ? s->sun_path : s->sun_path + 1) : ""); }
  else snprintf(out, cap, "family%d", (int)a->sa_family);
}
struct Ends { char t[150]; };
NOI Ends ends(int fd) {
  Ends e; sockaddr_storage a; socklen_t n = sizeof a; char l[70] = "-", p[70] = "-";
  if (getsockname(fd, (sockaddr*)&a, &n) == 0) addr_text((sockaddr*)&a, n, l, sizeof l);
  n = sizeof a;
  if (getpeername(fd, (sockaddr*)&a, &n) == 0) addr_text((sockaddr*)&a, n, p, sizeof p);
  snprintf(e.t, sizeof e.t, "local=%s peer=%s", l, p);
  return e;
}
struct Tcp { char t[330]; };
NOI Tcp tcp(int fd) {                                 // the same names, in the same order, as core/flight.py writes
  Tcp o; o.t[0] = 0; struct tcp_info i; socklen_t n = sizeof i; memset(&i, 0, sizeof i);
  if (fd < 0 || fd >= NFD || g_sock[fd].load(std::memory_order_relaxed) != 1 || getsockopt(fd, IPPROTO_TCP, TCP_INFO, &i, &n) != 0) return o;
  int outq = -1, inq = -1; ioctl(fd, TIOCOUTQ, &outq); ioctl(fd, FIONREAD, &inq);
  snprintf(o.t, sizeof o.t, "tcp[state=%u retransmits=%u backoff=%u rto_us=%u unacked=%u lost=%u retrans=%u last_data_sent_ms=%u last_data_recv_ms=%u last_ack_recv_ms=%u "
           "rtt_us=%u rttvar_us=%u snd_cwnd=%u total_retrans=%u unsent_B=%d unread_B=%d]", i.tcpi_state, i.tcpi_retransmits, i.tcpi_backoff, i.tcpi_rto, i.tcpi_unacked, i.tcpi_lost,
           i.tcpi_retrans, i.tcpi_last_data_sent, i.tcpi_last_data_recv, i.tcpi_last_ack_recv, i.tcpi_rtt, i.tcpi_rttvar, i.tcpi_snd_cwnd, i.tcpi_total_retrans, outq, inq);
  return o;
}
NOI inline bool ours(int fd) { return fd >= 0 && fd < NFD && g_sock[fd].load(std::memory_order_relaxed) != 0; }
NOI void adopt(int fd, int type) { if (fd >= 0 && fd < NFD) { g_tx[fd].store(0); g_rx[fd].store(0); g_sock[fd].store((type & 0xf) == SOCK_STREAM ? 1 : 2); } }

// a send or a receive that has returned: the totals are kept whatever the level; what is written depends on it
NOI void moved(const char* event, int fd, ssize_t r, int err, uint64_t t0, bool tx) {
  int lv = g_level.load(std::memory_order_relaxed);
  uint64_t at = 0;
  if (r > 0) at = (tx ? g_tx : g_rx)[fd].fetch_add((uint64_t)r);
  if (lv < 1) return;
  if (r > 0) {
    if (lv >= 2) say(event, "fd=%d %s ms=%.2f B=%zd %s=[%llu..%llu)", fd, ends(fd).t, (mono_us() - t0) / 1000.0, r, tx ? "tx" : "rx", (unsigned long long)at, (unsigned long long)(at + (uint64_t)r));
  } else if (r == 0 && !tx) {
    if (g_sock[fd].load() == 1) say("sock.eof", "fd=%d %s the far end closed its side (%s returned nothing) tx_B=%llu rx_B=%llu %s", fd, ends(fd).t, event,
                                   (unsigned long long)g_tx[fd].load(), (unsigned long long)g_rx[fd].load(), tcp(fd).t);
  } else if (r < 0 && err != EAGAIN && err != EWOULDBLOCK && err != EINTR) {
    char ev[48]; snprintf(ev, sizeof ev, "%s.error", event);
    say(ev, "fd=%d %s after_ms=%.1f errno=%d (%s) tx_B=%llu rx_B=%llu %s", fd, ends(fd).t, (mono_us() - t0) / 1000.0, err, strerror(err),
        (unsigned long long)g_tx[fd].load(), (unsigned long long)g_rx[fd].load(), tcp(fd).t);
  }
}
NOI size_t iov_len(const struct iovec* v, int n) { size_t s = 0; for (int i = 0; i < n; ++i) s += v[i].iov_len; return s; }

NOI void cmdline(char* out, size_t cap) {             // the command line; the word after an option named for a secret is its length
  static const char* secret[] = {"key", "secret", "pass", "pw", "token", "mac", "seed", "verifier", "admin", "auth", "cred", "priv"};
  char raw[4096]; out[0] = 0;
  int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
  if (fd < 0) return;
  ssize_t n = __real_read(fd, raw, sizeof raw - 1); __real_close(fd);
  if (n <= 0) return;
  raw[n] = 0;
  size_t o = 0; bool hide = false;
  for (char* a = raw; a < raw + n && o + 8 < cap; a += strlen(a) + 1) {
    char low[256]; size_t k = 0; for (; a[k] && k < sizeof low - 1; ++k) low[k] = (char)tolower(a[k]); low[k] = 0;
    bool named = false, looks = false;
    for (auto s : secret) if (a[0] == '-' && strstr(low, s)) named = true;
    if (a[0] != '-' && (strstr(low, "pass") || strstr(low, "secret") || strstr(low, "token"))) looks = true;
    if (hide || looks || (named && strchr(a, '='))) o += (size_t)snprintf(out + o, cap - o, "%s<str %zu>", o ? " " : "", strlen(a));
    else o += (size_t)snprintf(out + o, cap - o, "%s%.200s", o ? " " : "", a);
    if (o >= cap) { o = cap - 1; break; }
    hide = named && !strchr(a, '=');
  }
}

NOI void* watch(void*) {                              // once a second: the switch, what the process is; and any time it did not run
  long page = sysconf(_SC_PAGESIZE), hz = sysconf(_SC_CLK_TCK);
  uint64_t last = mono_us(); int tick = 0; time_t seen = -2;
  pthread_setname_np(pthread_self(), "flight-watch");
  // [THE_WATCH_TAKES_NO_SIGNAL_OF_THE_PROGRAMS_V1] this thread starts before main, so it has none of what main blocks: a
  // signal the program waits for (sigwait) was given to this thread and ended the program. Its own faults it keeps.
  sigset_t theirs; sigfillset(&theirs); for (int s : {SIGSEGV, SIGBUS, SIGABRT, SIGFPE, SIGILL}) sigdelset(&theirs, s);
  pthread_sigmask(SIG_BLOCK, &theirs, nullptr);
  void* warm[2]; backtrace(warm, 2);                  // loads what backtrace needs now, not inside a signal handler (and not before main: the unwinder is not ready then)
  for (;;) {
    timespec d{0, 100 * 1000 * 1000}; nanosleep(&d, nullptr);
    uint64_t now = mono_us(); double late = (now - last) / 1000.0 - 100.0; last = now;
    if (late > 500.0) say("process.STALLED", "ms=%.0f this process's watch thread sleeps 100 ms and woke that late: it was not given the processor for that long", late);
    if (++tick % 10) continue;
    if (!g_env_level) {
      struct stat st; time_t m = stat(g_switch, &st) == 0 ? st.st_mtime : (time_t)-1;
      if (m != seen) {
        seen = m; int nw = read_switch(), was = g_level.load();
        if (nw != was) { g_level.store(nw); say_always("flight.level", "was=%s now=%s switch=%s", level_name(was), level_name(nw), g_switch); }
      }
    }
    if (g_level.load() < 1) continue;
    long rss = 0, threads = 0, fds = 0;
    if (FILE* f = fopen("/proc/self/statm", "re")) {   // "size resident ...": the second number, read by hand (no scanf: a library must load on an older glibc)
      char b[96]; if (fgets(b, sizeof b, f)) { const char* p = b; while (*p && *p != ' ') ++p; while (*p == ' ') ++p; for (; *p >= '0' && *p <= '9'; ++p) rss = rss * 10 + (*p - '0'); }
      fclose(f); }
    if (DIR* dd = opendir("/proc/self/task")) { while (readdir(dd)) ++threads; closedir(dd); threads -= 2; }
    if (DIR* dd = opendir("/proc/self/fd")) { while (readdir(dd)) ++fds; closedir(dd); fds -= 3; }
    struct tms t; times(&t);
    say("process.is", "threads=%ld rss_MB=%ld fds=%ld cpu_user_s=%.2f cpu_sys_s=%.2f level=%s", threads, rss * page / (1024 * 1024), fds, (double)t.tms_utime / hz, (double)t.tms_stime / hz,
        level_name(g_level.load()));
  }
  return nullptr;
}
NOI void start_watch() { pthread_t t; pthread_attr_t a; pthread_attr_init(&a); pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED); pthread_attr_setstacksize(&a, 256 * 1024);
                         __real_pthread_create(&t, &a, watch, nullptr); pthread_attr_destroy(&a); }

struct sigaction g_was[65];
sigjmp_buf g_bt_out; volatile sig_atomic_t g_in_bt = 0;
NOI void abort_in_backtrace(int) { if (g_in_bt) siglongjmp(g_bt_out, 1); }
NOI void fatal(int sig, siginfo_t* si, void* ctx) {
  void* bt[48]; volatile int n = 0; char t[900]; t[0] = 0;
  // the unwinder can itself abort (a frame it cannot describe): that must not become how the program died
  struct sigaction tmp, was_abrt; memset(&tmp, 0, sizeof tmp); tmp.sa_handler = abort_in_backtrace; tmp.sa_flags = SA_NODEFER;
  if (sig != SIGABRT) sigaction(SIGABRT, &tmp, &was_abrt);
  if (sigsetjmp(g_bt_out, 1) == 0) { g_in_bt = 1; n = backtrace(bt, 48); }
  g_in_bt = 0;
  if (sig != SIGABRT) sigaction(SIGABRT, &was_abrt, nullptr);
  size_t o = 0;
  for (int i = 0; i < n && o + 20 < sizeof t; ++i) o += (size_t)snprintf(t + o, sizeof t - o, "%s%p", i ? " <- " : "", bt[i]);
  t_busy = 0;
  say_always("process.SIGNAL", "signal=%d (%s) at_address=%p backtrace: %s", sig, strsignal(sig), si ? si->si_addr : nullptr, n ? t : "(the unwinder could not walk this stack)");
  sigaction(sig, &g_was[sig], nullptr);               // what the program (or the system) does with it, exactly as before
  raise(sig);
  (void)ctx;
}
NOI void at_end() { say_always("process.end", "the process is exiting"); }
NOI void in_child() {
  char was[512]; snprintf(was, sizeof was, "%s", g_path);
  t_tid = 0;
  q_on.store(0); q_taker.store(0); q_asleep.store(0); q_waiting.store(0);   // the ring and its thread are the parent's: this process writes its own lines itself
  open_file();
  char c[1200]; cmdline(c, sizeof c);
  say_always("process.start", "%s FORKED from pid %d, whose record is %s; level=%s argv: %s", FLIGHT_BUILD, (int)getppid(), was, level_name(g_level.load()), c);
  start_watch();
}

__attribute__((constructor(101))) NOI void begin() {   // before every other constructor and static object of the program
  const char* e;
  snprintf(g_dir, sizeof g_dir, "%s", (e = getenv("FROGNET_FLIGHT_DIR")) && *e ? e : "/var/lib/frognet/flight");
  snprintf(g_switch, sizeof g_switch, "%s", (e = getenv("FROGNET_FLIGHT_SWITCH")) && *e ? e : "/etc/frognet/flight");
  if ((e = getenv("FROGNET_FLIGHT_MB")) && strtod(e, nullptr) > 0) g_cap = (long)(strtod(e, nullptr) * 1024 * 1024);
  char h[200] = "node"; gethostname(h, sizeof h - 1);
  snprintf(g_node, sizeof g_node, "%.60s", !strncmp(h, "FrogNetHost.", 12) && h[12] ? h + 12 : h);
  { struct stat me, st;                               // in a named network namespace (a machine of the simulator), that name
    if (stat("/proc/self/ns/net", &me) == 0) if (DIR* d = opendir("/run/netns")) {
      while (struct dirent* e = readdir(d)) { char p[400]; snprintf(p, sizeof p, "/run/netns/%.200s", e->d_name);
        if (e->d_name[0] != '.' && stat(p, &st) == 0 && st.st_dev == me.st_dev && st.st_ino == me.st_ino) {
          size_t k2 = 0; for (const char* q = e->d_name; *q && k2 < 60; ++q) g_node[k2++] = (isalnum((unsigned char)*q) || *q == '-' || *q == '_') ? *q : '-';
          g_node[k2] = 0; break; } }
      closedir(d); } }
  char comm[64] = "native";
  if (FILE* f = fopen("/proc/self/comm", "re")) { if (fgets(comm, sizeof comm, f)) comm[strcspn(comm, "\n")] = 0; fclose(f); }
  size_t k = 0; for (const char* p = comm; *p && k < sizeof g_what - 8; ++p) g_what[k++] = (isalnum((unsigned char)*p) || *p == '-' || *p == '_') ? *p : '-';
  g_what[k] = 0;
#ifdef FLIGHT_IN_A_LIBRARY                            // a library in another program's process (Python's): a record of its own beside that one
  snprintf(g_what + k, sizeof g_what - k, "-%.6s", FLIGHT_IN_A_LIBRARY);
#endif
  g_level.store(read_switch());
  open_file();
  char c[1200], cwd[300] = "?", exe[300] = "?"; cmdline(c, sizeof c);
  if (!getcwd(cwd, sizeof cwd)) snprintf(cwd, sizeof cwd, "?");
  ssize_t n = readlink("/proc/self/exe", exe, sizeof exe - 1); if (n > 0) exe[n] = 0;
  struct stat st; long esize = stat(exe, &st) == 0 ? (long)st.st_size : -1;
  e = getenv("INVOCATION_ID"); g_service = e && *e;
  say_always("process.start", "%s level=%s switch=%s file=%s ppid=%d cwd=%s exe=%s exe_B=%ld exe_mtime=%ld unit=%.8s argv: %s", FLIGHT_BUILD, level_name(g_level.load()), g_switch, g_path,
             (int)getppid(), cwd, exe, esize, esize >= 0 ? (long)st.st_mtime : 0L, e ? e : "-", c);
}
// What this process starts is recorded too: a bash script reads core/flight.sh first (BASH_ENV) and knows who started it.
NOI void family() {
#ifndef FLIGHT_IN_A_LIBRARY
  char me[120]; snprintf(me, sizeof me, "%s[%d]", g_what, (int)getpid());
  setenv("FROGNET_FLIGHT_FAMILY", me, 1);
  const char* sh = getenv("FROGNET_FLIGHT_SH"); if (!sh || !*sh) sh = "/opt/frognet_semantic/core/flight.sh";
  if (access(sh, R_OK) == 0) setenv("BASH_ENV", sh, 0);
#endif
}
// With the program's other constructors (the C runtime's own are done by then): what needs threads and the unwinder.
__attribute__((constructor)) NOI void begin_late() {
#ifndef FLIGHT_IN_A_LIBRARY
  struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_sigaction = fatal; sa.sa_flags = SA_SIGINFO | SA_NODEFER;
  for (int s : {SIGSEGV, SIGBUS, SIGABRT, SIGFPE, SIGILL}) sigaction(s, &sa, &g_was[s]);
  atexit(at_end);
#endif
  pthread_atfork(nullptr, nullptr, in_child);
  family();
  start_writing();
  start_watch();
}

// what the program itself says: every line it writes to stderr, and to stdout when it is a service (its journal), is
// on the record too, at the moment and from the thread it was written, exactly as written. Nothing about the write
// changes: the real function is called first with the same arguments.
NOI inline const char* said_to(FILE* f) { return f == stderr ? "said.err" : (f == stdout && g_service) ? "said.out" : nullptr; }
NOI void said(const char* ev, const char* text, size_t n) {
  if (g_level.load(std::memory_order_relaxed) < 1 || t_busy || !n) return;
  char b[700]; size_t k = 0;
  for (size_t i = 0; i < n && k < sizeof b - 4; ++i) { char c = text[i]; if (c == '\n') { if (i + 1 < n) { b[k++] = ' '; b[k++] = '|'; b[k++] = ' '; } } else b[k++] = ((unsigned char)c < 32) ? ' ' : c; }
  b[k] = 0;
  if (k) say(ev, "%s%s", b, n > sizeof b - 4 ? " ...(cut)" : "");
}
NOI void said_v(const char* ev, const char* fmt, va_list ap) { char t[700]; int n = vsnprintf(t, sizeof t, fmt, ap); if (n > 0) said(ev, t, (size_t)n < sizeof t ? (size_t)n : sizeof t - 1); }

struct Go { void* (*fn)(void*); void* arg; };
NOI void* thread_main(void* p) {
  Go g = *(Go*)p; free(p);
  say("thread.start", "tid=%d routine=%p", tid(), (void*)g.fn);
  void* r = g.fn(g.arg);
  say("thread.end", "tid=%d routine=%p", tid(), (void*)g.fn);
  return r;
}

}  // namespace

extern "C" {

NOI int flight_level(void) { return g_level.load(std::memory_order_relaxed); }
NOI void flight_ev(const char* event, const char* fmt, ...) { if (g_level.load(std::memory_order_relaxed) < 1) return; va_list ap; va_start(ap, fmt); put(false, event, fmt, ap); va_end(ap); }
NOI void flight_io(const char* event, const char* fmt, ...) { if (g_level.load(std::memory_order_relaxed) < 2) return; va_list ap; va_start(ap, fmt); put(false, event, fmt, ap); va_end(ap); }
NOI const char* flight_build(void) { return FLIGHT_BUILD; }

NOI int __wrap_socket(int d, int t, int p) {
  int fd = __real_socket(d, t, p); int e = errno;
  if (fd >= 0) { adopt(fd, t); say("sock.socket", "fd=%d family=%d type=%d", fd, d, t & 0xf); }
  else say("sock.socket.error", "family=%d type=%d errno=%d (%s)", d, t & 0xf, e, strerror(e));
  errno = e; return fd;
}
NOI int __wrap_connect(int fd, const struct sockaddr* a, socklen_t n) {
  if (g_level.load(std::memory_order_relaxed) < 1) return __real_connect(fd, a, n);
  char to[120]; addr_text(a, n, to, sizeof to);
  say("sock.connecting", "fd=%d to=%s", fd, to);
  uint64_t t0 = mono_us(); int r = __real_connect(fd, a, n); int e = errno;
  if (r == 0) say("sock.connected", "fd=%d %s ms=%.2f", fd, ends(fd).t, (mono_us() - t0) / 1000.0);
  else if (e == EINPROGRESS) say("sock.connect.in_progress", "fd=%d to=%s (not blocking: the result comes with the next poll)", fd, to);
  else say("sock.connect.error", "fd=%d to=%s after_ms=%.1f errno=%d (%s)", fd, to, (mono_us() - t0) / 1000.0, e, strerror(e));
  errno = e; return r;
}
NOI static int accepted(int lfd, int fd, int e) {
  if (fd >= 0) { adopt(fd, SOCK_STREAM); say("sock.accepted", "listen_fd=%d fd=%d %s", lfd, fd, ends(fd).t); }
  else if (e != EAGAIN && e != EWOULDBLOCK && e != EINTR) say("sock.accept.error", "listen_fd=%d errno=%d (%s)", lfd, e, strerror(e));
  errno = e; return fd;
}
NOI int __wrap_accept(int fd, struct sockaddr* a, socklen_t* n) { int r = __real_accept(fd, a, n); return accepted(fd, r, errno); }
NOI int __wrap_accept4(int fd, struct sockaddr* a, socklen_t* n, int f) { int r = __real_accept4(fd, a, n, f); return accepted(fd, r, errno); }
NOI int __wrap_bind(int fd, const struct sockaddr* a, socklen_t n) {
  int r = __real_bind(fd, a, n); int e = errno;
  if (g_level.load(std::memory_order_relaxed) >= 1) { char at[120]; addr_text(a, n, at, sizeof at); if (r == 0) say("sock.bound", "fd=%d at=%s", fd, at); else say("sock.bind.error", "fd=%d at=%s errno=%d (%s)", fd, at, e, strerror(e)); }
  errno = e; return r;
}
NOI int __wrap_listen(int fd, int b) { int r = __real_listen(fd, b); int e = errno; say(r == 0 ? "sock.listening" : "sock.listen.error", "fd=%d %s backlog=%d errno=%d", fd, ends(fd).t, b, r ? e : 0); errno = e; return r; }
NOI int __wrap_close(int fd) {
  if (ours(fd)) {
    if (g_level.load(std::memory_order_relaxed) >= 1) say("sock.close", "fd=%d %s this end closes it tx_B=%llu rx_B=%llu %s", fd, ends(fd).t, (unsigned long long)g_tx[fd].load(), (unsigned long long)g_rx[fd].load(), tcp(fd).t);
    g_sock[fd].store(0);
  }
  return __real_close(fd);
}
NOI int __wrap_shutdown(int fd, int how) {
  if (ours(fd) && g_level.load(std::memory_order_relaxed) >= 1) say("sock.shutdown", "fd=%d %s how=%d tx_B=%llu rx_B=%llu %s", fd, ends(fd).t, how, (unsigned long long)g_tx[fd].load(), (unsigned long long)g_rx[fd].load(), tcp(fd).t);
  return __real_shutdown(fd, how);
}
#define MOVE(event, call, tx)                                                                   \
  if (!ours(fd)) return call;                                                                   \
  uint64_t t0 = g_level.load(std::memory_order_relaxed) >= 1 ? mono_us() : 0;                   \
  ssize_t r = call; int e = errno;                                                              \
  moved(event, fd, r, e, t0, tx);                                                               \
  errno = e; return r;
NOI ssize_t __wrap_send(int fd, const void* b, size_t n, int f) { MOVE("sock.send", __real_send(fd, b, n, f), true) }
NOI ssize_t __wrap_recv(int fd, void* b, size_t n, int f) { if (!n || (f & MSG_PEEK)) return __real_recv(fd, b, n, f); MOVE("sock.recv", __real_recv(fd, b, n, f), false) }
NOI ssize_t __wrap_sendto(int fd, const void* b, size_t n, int f, const struct sockaddr* a, socklen_t l) {
  if (!ours(fd)) return __real_sendto(fd, b, n, f, a, l);
  uint64_t t0 = g_level.load(std::memory_order_relaxed) >= 1 ? mono_us() : 0;
  ssize_t r = __real_sendto(fd, b, n, f, a, l); int e = errno;
  if (a && r < 0 && e != EAGAIN && e != EWOULDBLOCK && e != EINTR && g_level.load(std::memory_order_relaxed) >= 1) {   // where it was going: a datagram's socket has no peer to name
    char to[120]; addr_text(a, l, to, sizeof to); say("sock.sendto.to", "fd=%d to=%s (the send that failed, next line)", fd, to); }
  moved("sock.sendto", fd, r, e, t0, true);
  errno = e; return r;
}
NOI ssize_t __wrap_recvfrom(int fd, void* b, size_t n, int f, struct sockaddr* a, socklen_t* l) { if (!n || (f & MSG_PEEK)) return __real_recvfrom(fd, b, n, f, a, l); MOVE("sock.recvfrom", __real_recvfrom(fd, b, n, f, a, l), false) }
NOI ssize_t __wrap_sendmsg(int fd, const struct msghdr* m, int f) { MOVE("sock.sendmsg", __real_sendmsg(fd, m, f), true) }
NOI ssize_t __wrap_recvmsg(int fd, struct msghdr* m, int f) { if ((f & MSG_PEEK) || !iov_len(m->msg_iov, (int)m->msg_iovlen)) return __real_recvmsg(fd, m, f); MOVE("sock.recvmsg", __real_recvmsg(fd, m, f), false) }
NOI ssize_t __wrap_read(int fd, void* b, size_t n) { if (!n) return __real_read(fd, b, n); MOVE("sock.read", __real_read(fd, b, n), false) }
NOI ssize_t __wrap_write(int fd, const void* b, size_t n) { MOVE("sock.write", __real_write(fd, b, n), true) }
NOI ssize_t __wrap_readv(int fd, const struct iovec* v, int c) { if (!iov_len(v, c)) return __real_readv(fd, v, c); MOVE("sock.readv", __real_readv(fd, v, c), false) }
NOI ssize_t __wrap_writev(int fd, const struct iovec* v, int c) { MOVE("sock.writev", __real_writev(fd, v, c), true) }

NOI int __wrap_poll(struct pollfd* f, nfds_t n, int to) {
  if (g_level.load(std::memory_order_relaxed) < 2) return __real_poll(f, n, to);
  uint64_t t0 = mono_us(); int r = __real_poll(f, n, to); int e = errno;
  char t[200]; size_t o = 0; t[0] = 0;
  for (nfds_t i = 0; r > 0 && i < n && o + 24 < sizeof t; ++i) if (f[i].revents) o += (size_t)snprintf(t + o, sizeof t - o, " fd%d=0x%x", f[i].fd, (unsigned)f[i].revents);
  say("wait.poll", "fds=%lu timeout_ms=%d waited_ms=%.2f ready=%d%s%s", (unsigned long)n, to, (mono_us() - t0) / 1000.0, r, t, r < 0 ? " (failed)" : "");
  errno = e; return r;
}
NOI int __wrap_epoll_wait(int ep, struct epoll_event* ev, int max, int to) {
  if (g_level.load(std::memory_order_relaxed) < 2) return __real_epoll_wait(ep, ev, max, to);
  uint64_t t0 = mono_us(); int r = __real_epoll_wait(ep, ev, max, to); int e = errno;
  say("wait.epoll", "epfd=%d timeout_ms=%d waited_ms=%.2f ready=%d", ep, to, (mono_us() - t0) / 1000.0, r);
  errno = e; return r;
}
NOI int __wrap_select(int n, fd_set* r_, fd_set* w, fd_set* x, struct timeval* tv) {
  if (g_level.load(std::memory_order_relaxed) < 2) return __real_select(n, r_, w, x, tv);
  double to = tv ? tv->tv_sec * 1000.0 + tv->tv_usec / 1000.0 : -1;
  uint64_t t0 = mono_us(); int r = __real_select(n, r_, w, x, tv); int e = errno;
  say("wait.select", "nfds=%d timeout_ms=%.0f waited_ms=%.2f ready=%d", n, to, (mono_us() - t0) / 1000.0, r);
  errno = e; return r;
}
NOI int __wrap_setsockopt(int fd, int lv, int name, const void* v, socklen_t n) {
  int r = __real_setsockopt(fd, lv, name, v, n); int e = errno;
  if (g_level.load(std::memory_order_relaxed) >= 2 || (r != 0 && g_level.load(std::memory_order_relaxed) >= 1))
    say(r == 0 ? "sock.option" : "sock.option.error", "fd=%d level=%d option=%d value=%d len=%u errno=%d", fd, lv, name, v && n >= sizeof(int) ? *(const int*)v : 0, (unsigned)n, r ? e : 0);
  errno = e; return r;
}
NOI int __wrap_pthread_create(pthread_t* t, const pthread_attr_t* a, void* (*fn)(void*), void* arg) {
  Go* g = (Go*)malloc(sizeof(Go));
  if (!g) return __real_pthread_create(t, a, fn, arg);
  g->fn = fn; g->arg = arg;
  int r = __real_pthread_create(t, a, thread_main, g);
  if (r) { free(g); say("thread.NOT_STARTED", "routine=%p error=%d (%s)", (void*)fn, r, strerror(r)); }
  return r;
}
// A process that leaves without its exit handlers (_exit, _Exit: what a program does after saying why it cannot go on)
// has its lines on the disk first: the ring is taken out by the thread that is leaving.
[[noreturn]] NOI void __wrap__exit(int code) { if (q_on.load(std::memory_order_acquire)) { say_always("process.end", "the process is leaving by _exit(%d)", code); } __real__exit(code); }
[[noreturn]] NOI void __wrap__Exit(int code) { if (q_on.load(std::memory_order_acquire)) { say_always("process.end", "the process is leaving by _Exit(%d)", code); } __real__Exit(code); }
NOI pid_t __wrap_fork(void) {
  pid_t p = __real_fork(); int e = errno;
  if (p > 0) say("child.start", "pid=%d (fork)", (int)p);
  else if (p < 0) say("child.NOT_STARTED", "fork errno=%d (%s)", e, strerror(e));
  errno = e; return p;
}

NOI int __wrap_vfprintf(FILE* f, const char* fmt, va_list ap) {
  const char* ev = said_to(f); va_list c; if (ev) va_copy(c, ap);
  int r = __real_vfprintf(f, fmt, ap); int e = errno;
  if (ev) { said_v(ev, fmt, c); va_end(c); }
  errno = e; return r;
}
NOI int __wrap_fprintf(FILE* f, const char* fmt, ...) { va_list ap; va_start(ap, fmt); int r = __wrap_vfprintf(f, fmt, ap); va_end(ap); return r; }
NOI int __wrap_printf(const char* fmt, ...) { va_list ap; va_start(ap, fmt); int r = __wrap_vfprintf(stdout, fmt, ap); va_end(ap); return r; }
NOI int __wrap_vprintf(const char* fmt, va_list ap) { return __wrap_vfprintf(stdout, fmt, ap); }
NOI int __wrap___vfprintf_chk(FILE* f, int flag, const char* fmt, va_list ap) {
  const char* ev = said_to(f); va_list c; if (ev) va_copy(c, ap);
  int r = __real___vfprintf_chk(f, flag, fmt, ap); int e = errno;
  if (ev) { said_v(ev, fmt, c); va_end(c); }
  errno = e; return r;
}
NOI int __wrap___fprintf_chk(FILE* f, int flag, const char* fmt, ...) { va_list ap; va_start(ap, fmt); int r = __wrap___vfprintf_chk(f, flag, fmt, ap); va_end(ap); return r; }
NOI int __wrap___printf_chk(int flag, const char* fmt, ...) { va_list ap; va_start(ap, fmt); int r = __wrap___vfprintf_chk(stdout, flag, fmt, ap); va_end(ap); return r; }
NOI int __wrap___vprintf_chk(int flag, const char* fmt, va_list ap) { return __wrap___vfprintf_chk(stdout, flag, fmt, ap); }
NOI int __wrap_fputs(const char* t, FILE* f) { int r = __real_fputs(t, f); int e = errno; if (const char* ev = said_to(f)) said(ev, t, strlen(t)); errno = e; return r; }
NOI int __wrap_puts(const char* t) { int r = __real_puts(t); int e = errno; if (const char* ev = said_to(stdout)) said(ev, t, strlen(t)); errno = e; return r; }
NOI size_t __wrap_fwrite(const void* b, size_t sz, size_t n, FILE* f) { size_t r = __real_fwrite(b, sz, n, f); int e = errno; if (const char* ev = said_to(f)) said(ev, (const char*)b, sz * n); errno = e; return r; }
NOI void __wrap_perror(const char* t) { int e = errno; say("said.err", "%s: %s", t ? t : "", strerror(e)); errno = e; __real_perror(t); }

// -finstrument-functions: every function of FrogNet's own sources, in and out, at "calls"
NOI void __cyg_profile_func_enter(void* fn, void* site) {
  if (g_level.load(std::memory_order_relaxed) < 3 || t_busy) return;
  int d = t_depth++;
  if (d < 256) t_t0[d] = mono_us();
  say("call", "fn=%p from=%p depth=%d", fn, site, d + 1);
}
NOI void __cyg_profile_func_exit(void* fn, void* site) {
  if (g_level.load(std::memory_order_relaxed) < 3 || t_busy) return;
  int d = t_depth > 0 ? --t_depth : 0;
  say("ret", "fn=%p ms=%.3f depth=%d", fn, d < 256 && t_t0[d] ? (mono_us() - t_t0[d]) / 1000.0 : -1.0, d + 1);
  (void)site;
}

}  // extern "C"
