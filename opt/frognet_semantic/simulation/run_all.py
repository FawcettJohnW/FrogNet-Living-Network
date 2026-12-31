#!/usr/bin/env python3
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#                                                              #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#                                                              #
#  This program is free software; you can redistribute it      #
#  and/or modify it under the terms of the GNU General Public  #
#  License as published by the Free Software Foundation;       #
#  version 2 of the License, and no other version.             #
#                                                              #
#  This program is distributed in the hope that it will be     #
#  useful, but WITHOUT ANY WARRANTY; without even the implied  #
#  warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR     #
#  PURPOSE.  See the GNU General Public License for details.   #
#                                                              #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
"""
run_all.py (M6) - one orchestrator, the whole comprehensive simulator.

Runs every tier and gates on all-green. Tiers, in order of increasing fidelity:

  TIER 1  model         frognet_sim.main()      - algorithm + 23 topologies +
                        bug regressions + live merge-cycle orchestration +
                        reboot/poll/teardown/churn/invariants (M5 lifecycle,
                        modeled). Pure model; fastest pre-flight.
  TIER 2  real-engine   live_engine.main()      - M1: REAL planner.plan() +
                        committer.commit_final() over the 23 topologies.
  TIER 4  real-kernel   live_engine (real)      - M2: same converge over real
                        `ip`/`wg` in netns. BOX-ONLY (Linux + root). Skipped in
                        the container; enable with FROGNET_SIM_BACKEND=real.
  TIER 5  data-plane    proxy/daemon over the    - M4: REAL proxy_main/daemon
                        netns mesh.                pushing real traffic. BOX-ONLY;
                        not yet wired (needs the proxy/daemon tree on the box).

Container runs TIERS 1-2 (fully validated) plus TIER 4 as a dry-run plan.
A box run flips TIER 4 to execute and adds TIER 5.

Feedback: TIER 4/5 emit measured RTTs and any failures; capture them to
calibrate frognet_sim.EDGE_RTT_BY_KIND and to add real failure scenarios, so the
offline model converges toward hardware behavior over time.
"""
import sim_env  # noqa: F401  [SIM_OWNS_ITS_ENV_V1] first: the checkout's paths, a scratch blob store
import io
import os
import sys

# [SENTINEL_ISOLATION_V1] The suite must never share not_frognet marks with the
# real box or with a previous run - cross-run leakage through
# /etc/sentinels/not_frognet.tsv silently poisoned discovery oracles (proven
# 2026-07-05). Fail hard if isolation can't be established.
import tempfile as _tmpf
# [SIM_TMP_MUST_NOT_MATCH_THE_MERGE_GLOB_V1] prefix was "frognet_sim_sentinels_",
# which sits under runMerge.bash's `rm -rf /tmp/frognet*`. A merge firing mid-run
# deletes the harness's own sentinel isolation directory.
_SENT_DIR = _tmpf.mkdtemp(prefix="frogsim_sentinels_")
os.environ["FROGNET_SENTINEL_DIR"] = _SENT_DIR
if not os.path.isdir(_SENT_DIR):
    raise RuntimeError(f"sentinel isolation dir not created: {_SENT_DIR}")
print(f"[ISOLATION] FROGNET_SENTINEL_DIR={_SENT_DIR}")
import contextlib

_HERE = os.path.dirname(os.path.abspath(__file__))
_PARENT = os.path.dirname(_HERE)
for p in (_PARENT, _HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("FROGNET_LOG_LEVEL", "ERROR")

# [PYCACHE_PURGE_V1] Purge project __pycache__ (never venv) and disable bytecode
# writing BEFORE importing any project module, so a freshly-applied overlay can't
# be shadowed by stale .pyc. See live_engine for the full note.
def _purge_pycache(root):
    import shutil
    for dp, dns, _fn in os.walk(root):
        parts = dp.split(os.sep)
        if "venv" in parts or "site-packages" in parts:
            dns[:] = []
            continue
        if "__pycache__" in dns:
            shutil.rmtree(os.path.join(dp, "__pycache__"), ignore_errors=True)
            dns.remove("__pycache__")
sys.dont_write_bytecode = True
_purge_pycache(_PARENT)

from frognet_log import get_logger
log = get_logger("simulation.run_all")


def _run_tier(label, fn, quiet=True):
    """Run a tier's main(); return (label, rc). Captures its chatty stdout unless
    quiet=False, so the orchestrator summary stays readable."""
    buf = io.StringIO()
    try:
        if quiet:
            with contextlib.redirect_stdout(buf):
                rc = fn()
        else:
            rc = fn()
    except SystemExit as e:
        rc = int(e.code) if e.code is not None else 0
    except Exception as e:
        print(f"  [ERROR] {label}: {type(e).__name__}: {e}")
        return (label, 1)
    if rc is None:
        rc = 0  # main() that returns nothing on success (sys.exit only on fail)
    out = buf.getvalue()
    npass = out.count("[PASS]") + out.count("[OK")
    nfail = out.count("[FAIL]") + out.count("FAILED")
    status = "PASS" if rc == 0 else "FAIL"
    print(f"  [{status}] {label}  (rc={rc}, ~{npass} checks ok"
          + (f", {nfail} fail markers" if nfail else "") + ")")
    return (label, rc)


def _run_proc(label, argv, optional_tool=None, retry=True):
    """Run a check in its OWN process and return (label, rc). The transport /
    channel-set test files sys.exit() on completion, so they must be subprocesses
    (importing them would terminate this orchestrator). If `optional_tool` is
    named and absent (e.g. ffmpeg on a box), SKIP rather than fail the gate.

    Some loopback tiers carry timing-sensitive assertions (RTT bounds, pipeline
    timeouts) that can flake under gate-wide CPU contention. We retry ONCE: a
    genuine break fails twice and reports FAIL; a contention flake passes on the
    2nd try and is reported PASS but FLAGGED, so flake is surfaced, not hidden."""
    import shutil
    import subprocess
    if optional_tool and not shutil.which(optional_tool):
        print(f"  [SKIP] {label}  ({optional_tool} not present)")
        return (label, 0)

    # [A_FAILED_STEP_KEEPS_WHAT_IT_SAID_V1] 28 Nov 2026: a step that failed once in the gate and passed seven times alone
    # had left nothing to read, because its output went to /dev/null. Every step's output is kept, one file a step and
    # a second for its second try; a FAIL line names the file.
    import re
    kept = "/tmp/run_all.%s" % re.sub(r"[^A-Za-z0-9]+", "_", " ".join(argv))[:150].strip("_")

    def _once(path):
        try:
            with open(path, "w") as out:
                return subprocess.run([sys.executable] + argv, cwd=_PARENT, stdout=out, stderr=subprocess.STDOUT).returncode
        except Exception as e:  # noqa: BLE001
            print(f"  [ERROR] {label}: {type(e).__name__}: {e}")
            return 1

    rc = _once(kept + ".last.txt")
    if rc == 0:
        print(f"  [PASS] {label}  (rc=0)")
        return (label, 0)
    if not retry:
        print(f"  [FAIL] {label}  (rc={rc}; what it said: {kept}.last.txt)")
        return (label, rc)
    rc2 = _once(kept + ".second.last.txt")
    if rc2 == 0:
        print(f"  [PASS] {label}  (rc=0 on 2nd try - 1st flaked under load, not a break; what the 1st said: {kept}.last.txt)")
        return (label, 0)
    print(f"  [FAIL] {label}  (rc={rc2}, failed twice - genuine; what it said: {kept}.last.txt and {kept}.second.last.txt)")
    return (label, rc2)


def _argval(names):
    """Value for any of `names`, supporting '--flag val' and '--flag=val'."""
    a = sys.argv
    for name in names:
        for i, tok in enumerate(a):
            if tok == name and i + 1 < len(a):
                return a[i + 1]
            if tok.startswith(name + "="):
                return tok.split("=", 1)[1]
    return None


def _remote_daemon_target():
    """(addr, port) for the real mode-2 leg. CLI --remote-daemon[-port] override
    FROGNET_TEST_REMOTE_ADDR[/PORT]. Tolerates the --remote-deamon misspelling."""
    addr = (_argval(["--remote-daemon", "--remote-deamon"])
            or os.environ.get("FROGNET_TEST_REMOTE_ADDR"))
    port = (_argval(["--remote-daemon-port", "--remote-deamon-port"])
            or os.environ.get("FROGNET_TEST_REMOTE_PORT", "19009"))
    return addr, port


def _wants_real():
    """TIER T 'real' transport switch. Honors `--transport real`,
    `--transport=real`, `--remote-daemon <addr>` (implies real), or
    FROGNET_SIM_BACKEND=real (same env that flips TIER 4)."""
    a = sys.argv
    if "--transport=real" in a:
        return True
    if "--transport" in a:
        i = a.index("--transport")
        if i + 1 < len(a) and a[i + 1] == "real":
            return True
    if _argval(["--remote-daemon", "--remote-deamon"]):
        return True
    if _shape_iface_arg() is not None:
        return True
    return os.environ.get("FROGNET_SIM_BACKEND") == "real"


def _shape_iface_arg():
    """--shape-iface request. Returns None (not asked), 'auto' (bare flag or no
    name), or an explicit scratch name. A bare trailing flag means auto."""
    a = sys.argv
    for i, tok in enumerate(a):
        if tok == "--shape-iface":
            nxt = a[i + 1] if i + 1 < len(a) else None
            return "auto" if (nxt is None or nxt.startswith("-")) else nxt
        if tok.startswith("--shape-iface="):
            v = tok.split("=", 1)[1]
            return v or "auto"
    return None


def _shape_iface_ok(name):
    """Whitelist guard: only the scratch veth we create. NEVER a production
    interface - shaping wg0/eth0/lo would degrade the live mesh."""
    return name == "auto" or name.startswith(("frsh", "frog"))


def _run_mode2_shaped(iface_arg):
    """Real NETEM-shaped mode-2 echo. Builds a scratch netns + veth pair, puts
    remote_test_daemon in the netns, applies tc-netem on the root-side veth
    (forced through the netns so the qdisc actually bites - a same-host pair
    without a netns gets short-circuited by the loopback fast path), runs the
    REQ_RAW echo across it, and ASSERTS the measured RTT reflects the applied
    delay. Container (DryRunner) prints the plan and SKIPs; box (root +
    FROGNET_SIM_EXECUTE=1) executes for real. Everything is torn down in finally."""
    import re
    import socket
    import subprocess
    import threading
    from transport_factories import NetemShaper, NetworkParams, default_runner

    label = "transport mode 2 echo (real-TCP, NETEM-shaped veth in netns)"
    if not _shape_iface_ok(iface_arg):
        print(f"  [FAIL] {label}  - refusing to shape '{iface_arg}': only the scratch "
              f"veth (auto / frsh*) is allowed, never wg/eth/wlan/lo")
        return (label, 1)

    NS, A, B, DADDR = "frogshape", "frsh-a", "frsh-b", "10.123.0.2"
    params = NetworkParams(latency_ms=50.0, jitter_ms=5.0, bandwidth_bps=1e9)
    runner = default_runner()
    setup = [
        ["ip", "netns", "add", NS],
        ["ip", "link", "add", A, "type", "veth", "peer", "name", B],
        ["ip", "link", "set", B, "netns", NS],
        ["ip", "addr", "add", "10.123.0.1/30", "dev", A],
        ["ip", "link", "set", A, "up"],
        ["ip", "netns", "exec", NS, "ip", "addr", "add", "10.123.0.2/30", "dev", B],
        ["ip", "netns", "exec", NS, "ip", "link", "set", B, "up"],
        ["ip", "netns", "exec", NS, "ip", "link", "set", "lo", "up"],
    ]
    shaper = NetemShaper(A, params, runner=runner)

    if not runner.is_real():
        for c in setup:
            runner.run(c)
        shaper.apply(); shaper.remove()
        print(f"  [SKIP] {label}  (plan only - needs root + FROGNET_SIM_EXECUTE=1)")
        for c in runner.commands:
            print("           plan: " + " ".join(c))
        return (label, 0)

    sk = socket.socket(); sk.bind(("127.0.0.1", 0)); port = sk.getsockname()[1]; sk.close()
    runner.run(["ip", "netns", "del", NS])  # stale cleanup; ignore rc
    for c in setup:
        rc, out, err = runner.run(c)
        if rc != 0:
            print(f"  [FAIL] {label}  (setup failed: {' '.join(c)} -> {err.strip()})")
            runner.run(["ip", "netns", "del", NS])
            return (label, 1)
    daemon = None
    try:
        shaper.apply()
        daemon = subprocess.Popen(
            ["ip", "netns", "exec", NS, sys.executable,
             "simulation/remote_test_daemon.py", "--listen", f"{DADDR}:{port}"],
            cwd=_PARENT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        ready = threading.Event()
        def _w():
            for line in daemon.stdout:
                if "listening on" in line:
                    ready.set()
        threading.Thread(target=_w, daemon=True).start()
        if not ready.wait(10.0):
            print(f"  [FAIL] {label}  (netns daemon did not come up)")
            return (label, 1)
        proc = subprocess.run(
            [sys.executable, "simulation/sotf_video_stream_test.py", "--mode", "2",
             "--remote-addr", DADDR, "--remote-port", str(port),
             "--echo-bytes", "60000", "--echo-count", "10"],
            cwd=_PARENT, capture_output=True, text=True)
        m = re.search(r"p50=([0-9.]+)", proc.stdout)
        p50 = float(m.group(1)) if m else float("nan")
        # Shaped one-way delay is 50ms; lo baseline is <1ms. Require the measured
        # p50 to have clearly risen, proving the qdisc actually took effect.
        ok = proc.returncode == 0 and p50 >= params.latency_ms * 0.7
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}  "
              f"(applied {params.latency_ms:g}ms delay, measured p50={p50:.1f}ms, "
              f"rc={proc.returncode})")
        return (label, 0 if ok else 1)
    finally:
        try:
            shaper.remove()
        except Exception:
            pass
        if daemon:
            daemon.terminate()
            try:
                daemon.wait(timeout=3)
            except Exception:
                daemon.kill()
        runner.run(["ip", "netns", "del", NS])


def _run_mode2_real():
    """Real-kernel-TCP mode-2 REQ_RAW echo through remote_test_daemon.
    Target --remote-daemon / FROGNET_TEST_REMOTE_ADDR if given (true remote /
    cross-box); else self-host a daemon on 127.0.0.1 over lo. Returns (label, rc)."""
    import socket
    import subprocess
    import threading
    remote, port = _remote_daemon_target()
    if remote:
        label = f"transport mode 2 echo (REAL remote {remote}:{port})"
        rc = subprocess.run(
            [sys.executable, "simulation/sotf_video_stream_test.py", "--mode", "2",
             "--remote-addr", remote, "--remote-port", str(port),
             "--echo-bytes", "60000", "--echo-count", "10"],
            cwd=_PARENT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        print(f"  [{'PASS' if rc == 0 else 'FAIL'}] {label}  (rc={rc})")
        return (label, rc)

    label = "transport mode 2 echo (real-TCP, self-hosted daemon on lo)"
    sk = socket.socket(); sk.bind(("127.0.0.1", 0)); port = sk.getsockname()[1]; sk.close()
    d = subprocess.Popen(
        [sys.executable, "simulation/remote_test_daemon.py", "--listen", f"127.0.0.1:{port}"],
        cwd=_PARENT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    ready = threading.Event()
    def _watch():
        for line in d.stdout:        # drains the pipe so the daemon never blocks
            if "listening on" in line:
                ready.set()
    threading.Thread(target=_watch, daemon=True).start()
    try:
        if not ready.wait(8.0):
            print(f"  [FAIL] {label}  (daemon did not report listening)")
            return (label, 1)
        rc = subprocess.run(
            [sys.executable, "simulation/sotf_video_stream_test.py", "--mode", "2",
             "--remote-addr", "127.0.0.1", "--remote-port", str(port),
             "--echo-bytes", "60000", "--echo-count", "10"],
            cwd=_PARENT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        print(f"  [{'PASS' if rc == 0 else 'FAIL'}] {label}  (rc={rc}, lo:{port})")
        return (label, rc)
    finally:
        d.terminate()
        try:
            d.wait(timeout=3)
        except Exception:
            d.kill()


def _preflight():
    """Check box prerequisites for the real (TIER 4/5) backends BEFORE running,
    so a hardware run fails fast and legibly. Reports each prereq; returns 0 if
    the real tiers can run, 1 otherwise (container will fail most - expected)."""
    import shutil, platform
    print("=== preflight: real-backend prerequisites ===")
    ok = True
    def chk(name, cond, why=""):
        nonlocal ok
        print(f"  [{'OK ' if cond else 'MISS'}] {name}" + ("" if cond else f"  - {why}"))
        ok = ok and cond
        return cond
    chk("Linux", platform.system() == "Linux", "netns/wg need Linux")
    chk("root (euid 0)", hasattr(os, "geteuid") and os.geteuid() == 0,
        "ip netns / wg need root")
    chk("ip binary", shutil.which("ip") is not None, "install iproute2")
    chk("wg binary", shutil.which("wg") is not None, "install wireguard-tools")
    try:
        import mysql.connector  # noqa
        chk("mysql.connector (venv)", True)
    except Exception:
        chk("mysql.connector (venv)", False, "template store needs the venv - DO NOT delete it")
    chk("proxy/ tree", os.path.isdir(os.path.join(_PARENT, "proxy")))
    chk("daemon/ tree", os.path.isdir(os.path.join(_PARENT, "daemon")))
    print(f"\nPREFLIGHT: {'PASS - real tiers can run' if ok else 'INCOMPLETE - fix MISS items before real run'}")
    return 0 if ok else 1


def main():
    if "--preflight" in sys.argv:
        return _preflight()
    if "--record-baselines" in sys.argv:
        import regression_baselines as RB
        keys = RB.record_all(source="offline")
        scns = RB.seed_scenarios()
        print(f"blessed {len(keys)} OFFLINE baselines -> {RB.BASELINE_DIR}")
        print(f"seeded {len(scns)} new failure scenarios -> {RB.SCENARIO_DIR}")
        print("For HARDWARE baselines (kernel readback), on the box as root:\n"
              "  FROGNET_SIM_BACKEND=real FROGNET_SIM_EXECUTE=1 "
              "FROGNET_SIM_RECORD_BASELINES=1 python3 live_engine.py")
        return 0
    print("================== FrogNet comprehensive simulator - M6 gate ==================\n")
    import regression_baselines as _RB
    print(f"sim_build {_RB.SIM_BUILD}")
    results = []

    import frognet_sim
    import live_engine

    # [FEEDBACK_LOOP_V1] Fold any hardware-measured RTTs into the model BEFORE the
    # model tier runs, so timing-dependent decisions reflect the real network.
    import model_feedback
    edge, _cf = model_feedback.apply_calibration()
    if edge:
        print(f"calibration: measured RTTs applied to model EDGE_RTT_BY_KIND -> {edge}\n")
    else:
        print("calibration: none on disk (model uses guessed RTTs; a hardware run "
              "produces model_calibration.json)\n")

    print("TIER 1 - model (algorithm + topologies + lifecycle/churn/invariants)")
    results.append(_run_tier("model suite (frognet_sim)", frognet_sim.main))

    print("\nTIER 2 - real planner + committer (M1)")
    results.append(_run_tier("real-engine 23 topologies", live_engine.main))

    print("\nTIER 2b - failure modes through real planner+committer")
    import live_failures
    results.append(_run_tier("failure modes (reroute/black-hole/partition)", live_failures.main))

    print("\nTIER R - regression vs learned baselines + failure-scenario replay")
    import regression_baselines as RB
    def _regress():
        rc1, _regr = RB.check_all()
        rc2 = RB.replay_scenarios()
        return 1 if (rc1 or rc2) else 0
    results.append(_run_tier("regression (learned baselines + scenario replay)", _regress))
    # [A_RECORDED_RUN_FEEDS_THE_SIMULATOR_V1] 1 Dec 2026: every real run saved from its flight records
    # (simulation/flight_feed.py extract) is stood up here from the record alone, its recorded faults applied, and the
    # simulator's outcome put against the recorded one. A recorded run the simulator does not reproduce fails the gate:
    # that is what lets a simulated campaign stand for the real machines.
    import flight_feed as _FF
    results.append(_run_tier("recorded real runs reproduced by the simulator (flight_feed replay)", _FF.replay_all))
    results.append(_run_proc("the recorded-run feeder, closed on itself (test_flight_feed_oracle)", ["simulation/test_flight_feed_oracle.py"], retry=False))

    # [S_SCALE_TIER_V1] TIER 3: a complex topology belongs here, not in TIER 4 (TIER 4 validates TIER 3's inputs against
    # the kernel). FD&F discovery from memory -- a real fdf-ram, a real fdf-client per node, fdf_graph's plans -- and
    # the complete verification plan as the output. The gate runs it small; `day-claims scale` runs S=200 x E=1..100.
    # Needs fdf-ram, fdf-client, fdf-events: FDF_SIM_BIN, else the day-claims package's, else rinab's build/static.
    # Without them it FAILS (it does not skip).
    print("\nTIER 3 - complex topologies, FD&F discovery from memory (S=200, E=1 5 20)")
    _arch = os.uname().machine
    _sbin = next((d for d in (os.environ.get("FDF_SIM_BIN", ""),
                               f"/opt/fdf/experiments/day-claims/scale/bin/{_arch}",
                               os.path.join(_PARENT, "../fdf/src/fdf-source/rinab/build/static"))
                  if d and all(os.path.isfile(os.path.join(d, b)) for b in ("fdf-ram", "fdf-client", "fdf-events"))), "")
    _sout = _tmpf.mkdtemp(prefix="frogsim_s3_")
    results.append(_run_proc("S scale: memory discovery + complete verification plan",
                             ["simulation/s_scale_tier.py", "--bin", _sbin or "(fdf-ram/fdf-client/fdf-events not found)",
                              "--S", "200", "--E", "1", "5", "20", "--out", _sout, "--work", _sout], retry=False))
    # [S_TOPO_TIER_V1] the rest of tier 3: the 20 hardware topologies, generated trees and meshes with every path stated,
    # their events (link down, egress lost and back, a child moving, churn, a member's RAM link cut), every member on a
    # slow link ([SLOW_LINKS_V1]), and which bearers a member's session can be held over
    _tout = _tmpf.mkdtemp(prefix="frogsim_st_")
    results.append(_run_proc("topologies: 20 hardware + generated, events, slow links, bearers",
                             ["simulation/s_topo_tier.py", "--bin", _sbin or "(fdf-ram/fdf-client/fdf-events not found)",
                              "--links", "mixed", "--out", _tout, "--work", _tout], retry=False))
    # [RIBBIT_LISP_IS_OUT_OF_THE_GATE_V1] John, 30 Nov 2026: "Either take the fucking test out or fix it. I don't care
    # which." simulation/lisp_slow_tier.py compares Ribbit-LISP with lispers.net, which is not in this tree, so on a
    # checkout it could only fail naming what was missing. It is no longer run here. The file stays; where lispers.net
    # 0.643 is unpacked and the Ribbit-LISP package is built (setup.sh --lisp) it is run by hand:
    #   python3 simulation/lisp_slow_tier.py --pkg ribbit/examples/lispers.net --lispers /opt/lispers.net-0.643 \
    #       --clients 1 16 64 256 --duration 6 --out /tmp/lisp

    print("\nTIER 4 - real kernel in netns (M2)")
    if os.environ.get("FROGNET_SIM_BACKEND") == "real":
        results.append(_run_tier("real-kernel converge", live_engine.main, quiet=False))
    else:
        # container: show the provisioning plan is buildable, mark tier deferred
        try:
            import netns_backend
            results.append(_run_tier("netns provisioning plan (dry-run)", netns_backend.main))
            print("        (execute on a Linux box: FROGNET_SIM_BACKEND=real "
                  "FROGNET_SIM_EXECUTE=1)")
        except Exception as e:
            print(f"  [ERROR] netns plan: {e}")
            results.append(("netns provisioning plan", 1))
    # [S4_PERSIST_GATE_V1] Day's loop-persistence question (2026-10-30). The detectors are gated everywhere: the tier 4
    # loop finder's selftest (injected loops MUST be found, dead links MUST not count) and the model's incremental
    # detector MUST agree with it on the same timelines. The FRR runs themselves need root, FRR and netns: run under
    # FROGNET_SIM_BACKEND=real, where one small real case is run; the size sweeps are `s4_persist.py run` by hand.
    results.append(_run_proc("IS-IS loop persistence: tier 4 detector selftest", ["simulation/s4_persist.py", "selftest"], retry=False))
    results.append(_run_proc("IS-IS loop persistence: model detector == tier 4 detector", ["simulation/s4_persist_model.py", "check"], retry=False))
    if os.environ.get("FROGNET_SIM_BACKEND") == "real" and os.geteuid() == 0:
        _pout = _tmpf.mkdtemp(prefix="frogsim_s4p_")
        results.append(_run_proc("IS-IS loop persistence: real FRR, ring 8, link silent",
                                 ["simulation/s4_persist.py", "run", "--topo", "ring", "--n", "8", "--event", "silent",
                                  "--profile", "tuned", "--settle", "12", "--out", _pout], retry=False))

    print("\nTIER 5 - proxy semantic data plane (M4)")
    import proxy_dataplane
    # [COLLECTIVE_TIER_V1 - John 2026-09-14] agent_workload/ had no coverage
    # in this suite at all -- not the DDP comm hooks, not the psychedelic
    # collectives, not the c10d store. Every defect in it was found by running
    # a four-node benchmark across a continent and reading py-spy by hand.
    # [PYTORCH_TIERS_PULLED_V1 - John 2026-10-16] pulled from this suite: agent_workload/ is not in this tree
    # (.gitignore), so the tier could not run here. simulation/collective_tier.py is kept; run it where agent_workload is.

    results.append(_run_tier("proxy decision/keying/origin", proxy_dataplane.main))
    # [RETURN_ONLY_V1] The reply path for every semantic RPC, against a real
    # socket playing a real daemon. It had no coverage at all, which is why
    # four benchmark campaigns died in their second arm discovering that a
    # daemon had not completed a two-connection handshake.
    import return_channel_tier
    results.append(_run_tier("proxy RETURN channel handshake",
                             return_channel_tier.main))
    # [THE_TREE_IS_NOT_WHAT_RUNS_V1] Every other tier here asserts over the
    # source tree on THIS machine. The store is served by another one, and a
    # green tier over the wrong copy of api.php is what let a campaign run all
    # night with pub_n still arriving as a list. This asks the real store.
    # SKIPs when there is no store to ask, which is the normal case in a
    # netns or a container.
    # [A_THREAD_THAT_DIES_MUST_TAKE_ITS_CONNECTION_WITH_IT_V1] One connection
    # per thread, parked in a threading.local and never closed, took the
    # databasehost to 298 of 300 and presented as three different transport
    # faults. This watches the count against thread churn.
    import db_conn_lifetime_tier
    results.append(_run_tier("DB connection lifetime vs thread churn",
                             db_conn_lifetime_tier.main))
    import store_preflight
    results.append(_run_tier(
        "live store round-trip (skips if unreachable)",
        lambda: store_preflight.main(["--strict"])))
    print("        (transport on :9009 + daemon + DB store are box-tier)")
    import transport_tier
    results.append(_run_tier("transport calibration-capture (loopback mechanism)", transport_tier.main))
    print("        (real proxy/daemon round trip is the box fill-in)")

    print("\nTIER C - codex language compliance (PRIMER 2: JSON/XML/HTML/text)")
    from simulation.spec_compliance.run_compliance import main as _compliance_main
    results.append(_run_tier("codex spec-compliance (round-trip + security)", _compliance_main))

    print("\nTIER T - physical transport + socket sets (this feature)")
    results.append(_run_proc("faithful transport sim (transport_sim_tier, 24 checks)",
                             ["simulation/transport_sim_tier.py"]))
    # [DOOR_THROUGH_THE_SEMANTIC_PATH_V1] 2026-11-02: an app's calls to a door (OpenEOC's /dc/ram.php) through the real
    # proxy and daemon, each node on its own template store, in the orders the nodes saw. Every answer must equal the
    # door's and the door must be given what the app sent. It also runs the tree before eebacd6/68bb965 and must see
    # it fail. Needs MariaDB with /opt/frognet_semantic/DB_CONFIG.json's database and that name + "7"; without them it FAILS.
    results.append(_run_proc("a door through the semantic path, two template stores (door_semantic_tier)",
                             ["simulation/door_semantic_tier.py"], retry=False))
    # [HOMA_DRIVER_TIERS_V1] John 2026-11-17: "Be sure to run this through the real simulator. It should work properly."
    # The Homa driver for the semantic wire (proxy/transport_homa.py, daemon/engine/server_homa.py, core/homa_*.py).
    #   1. The door tier above with its one substitution, the socket hop, replaced by the real Homa driver on soft
    #      Homa: every answer must still equal the door's, and every scenario must have run on chorus with no TCP
    #      worker. Needs chorus built (make -C ribbit/examples/homa HOMA=<HomaModule checkout>); without it it FAILS
    #      and says so.
    #   2. The driver's own oracles on the real engine at both ends: the bus contract on a carrier that reorders, on
    #      pieces, on the Homa simulator with loss, and on chorus, including chorus's memory moving in the middle
    #      of a run (the role moves); carrier per hop; liveness from the capability tuple.
    results.append(_run_proc("the door through the Homa driver on chorus (homa_door_tier)",
                             ["simulation/homa_door_tier.py"], retry=False))
    # [HOMA_ITSELF_IS_OUT_OF_THE_GATE_V1] John, 28 Nov 2026: "Remove homa from run_all." The two tiers that test Homa's own
    # protocol are no longer run here: proxy/test_homa_ordering_oracle.py (15 of the gate's 62 minutes, 14 of them
    # idle, failing before and after the change being gated) and core/test_homa_sim_oracle.py. Both files stay in the
    # tree and run by hand. What stays below runs chorus and tcp on the driver the nodes use, which the Roles
    # exercise and the protocol layer stand on.
    results.append(_run_proc("Homa driver: carrier per hop (auto, tcp, homa, chorus)",
                             ["core/test_homa_carrier_oracle.py"], retry=False))
    results.append(_run_proc("Homa driver: a peer leaving is learned from its capability tuple and the hosts block",
                             ["core/test_homa_liveness_oracle.py"], retry=False))
    # [THE_SENDER_PACES_ITSELF_V1] John 2026-12-04: the proxy and the daemon do the adaptive rate limiting. The rule
    # (core/pace.py), and the proxy's own dispatch against a fast peer and a slow one at once.
    results.append(_run_proc("the sender paces itself: a window from the times of its own calls (core/pace.py)",
                             ["core/test_pace_oracle.py"], retry=False))
    results.append(_run_proc("the sender paces itself: the proxy's window to each peer's daemon",
                             ["proxy/test_per_peer_window_oracle.py"], retry=False))
    # [THE_WHOLE_RANGE_OF_TOPOLOGIES_V1] John 2026-11-17: "The Homa tests in the simulator need to activate the driver
    # between machines on the topology and use that as the transport for a full battery of tests. That is passing";
    # "The simulator should be able to run it across the entire range of topologies." Every topology with a hardware
    # baseline, each machine a namespace built as a node (its api.php, the real proxy_main and daemon_main, the node's
    # port-80 rule), the topology's own devices, segments and recorded routes, the Homa driver on chorus as the
    # wire between them. About 19 minutes. Needs root, network namespaces, php, socat and chorus built; without
    # them it FAILS and says which. The TCP control is the same command with --transport tcp.
    results.append(_run_proc("Homa driver between machines, every hardware topology (wire_between_machines_tier --topology all)",
                             ["simulation/wire_between_machines_tier.py", "--transport", "chorus", "--topology", "all"], retry=False))
    # [ROLES_EXERCISE_V1] a Role's protocol, key and algorithm switched under a running exercise between three
    # machines: seven Roles, three protocols on one connection per destination, seven changes each by one write of its
    # owner's, the exercise's record byte for byte that of the run made all on TCP. (It replaces channel_swap_tier,
    # whose mechanism, a key change in three writes and a connection for each driver, the 0.2 design removed.) About
    # six minutes. Needs what the tier above needs.
    results.append(_run_proc("the four runs of the Roles exercise between machines (roles_exercise_tier --run all)",
                             ["simulation/roles_exercise_tier.py", "--run", "all"], retry=False))
    # [HELD_SOCKETS_SURVIVE_THE_WIPE_V1] the merge's own wipe loop, taken from runMerge.bash and run on a directory
    # made for it: the held-read sockets are left, and a fire reaches a process that was running before the merge.
    results.append(_run_proc("the merge's wipe of /run/frognet leaves the held-read sockets (test_held_sockets_survive_the_merge_oracle)",
                             ["core/test_held_sockets_survive_the_merge_oracle.py"], retry=False))
    # [A_SETTING_IS_NOT_WRITTEN_FROM_BEHIND_V1] the owner's write from a node whose secret file is behind an end's
    # reported step writes nothing and names the nodes ahead; `channel_admin.py show` says each node's step and what
    # each end ignored. The numbers are the ones John's network printed on 25 Nov 2026.
    results.append(_run_proc("a setting is not written from a node that is behind, and show says each node's step (test_setting_not_written_from_behind_oracle)",
                             ["core/test_setting_not_written_from_behind_oracle.py"], retry=False))
    # [THE_FULL_TEST_FOR_A_REAL_NETWORK_V1] core/channel_test.py, the test John runs on his real network, between
    # machines: a memory for the Role on each other machine, traffic throughout, the settings, the three refusals,
    # the keys of its part L, one change made from another machine; then with one machine holding another secret,
    # where it must say FAIL and name that machine. About four minutes.
    results.append(_run_proc("a switch of key or algorithm is completed where it is read: nothing lost, nothing ended, whichever end is ahead (test_a_switch_is_completed_where_it_is_read_oracle)",
                             ["core/test_a_switch_is_completed_where_it_is_read_oracle.py"], retry=False))
    # [A_KEY_IS_ONE_CONNECTIONS_V1] (30 Dec 2026) what somebody recorded opens nothing on another connection, and nothing sent
    # back at the end it came from: the Python frame, the library, and fdf's client.
    results.append(_run_proc("a recording of a sealed connection opens nothing anywhere else (core/test_a_recording_opens_nothing.py)",
                             ["core/test_a_recording_opens_nothing.py"], retry=False))
    # The phone's own copy of the frame, in Java, against the library. It stood at an older version for a month because
    # nothing here asked. It fails, and does not skip, on a machine without javac.
    results.append(_run_proc("the phone's frame and the library open each other's, and refuse the same things (test_android_frame.py)",
                             ["../fdf/src/frognet-android/communicator-test/test_android_frame.py"], retry=False))
    # [A_COPIED_DISK_IS_A_NEW_NODE_V1] (31 Dec 2026) Seattle7's disk on three machines: one FNID, and the region let one of
    # them in at a time. setup_lillypad_v4.bash gives a copy an identity of its own.
    results.append(_run_proc("a disk copied from another node becomes a node of its own (oracles/oracle_copied_disk.sh)",
                             ["-c", "import subprocess, sys; sys.exit(subprocess.call(['bash', 'oracles/oracle_copied_disk.sh']))"], retry=False))
    # [THE_SYSTEMS_OWN_CHANNEL_IS_SEALED_V1] John, 5 Dec 2026: the SystemRam and the ControlRam sealed. The network's secret made
    # on one node, shown as its FrogNet secret line, taken on the others; the system's own traffic sealed, a new key,
    # another cipher, unsealed, from one site; after each a tuple written to each at one site is read at another.
    # [A_ROLES_PORT_RIDES_THE_WIRE_V1] John, 6 Dec 2026: "Each RAM client is a library on the client machines. Its job is to
    # make the connection to the RAM manager it is using. That happens on both sides of the wire, but the wire itself
    # is set up between the proxy and daemon."
    results.append(_run_proc("a Role's own RAM manager reached over the wire between machines: a session, a held read, sealed by its Admin, a machine without the Role, a WorldShepherd race, the manager gone (role_port_tier)",
                             ["simulation/role_port_tier.py"], retry=False))
    # [TWO_ROLES_ON_ONE_WIRE_V1] John, 6 Dec 2026: "Do the Communicator alongside WorldShepherd so we see two coming
    # together." (the race in it needs SARA=<Sara_pro checkout>; the Communicator's build is ribbit/examples/communicator/build)
    results.append(_run_proc("two Roles on one connection between machines: WorldShepherd's ticket manager and the Communicator's servers, each under its own cipher, a call during a race, a new key during a call (two_roles_one_wire_tier)",
                             ["simulation/two_roles_one_wire_tier.py"], retry=False))
    # [A_SITE_ACCEPTS_ONLY_ITS_OWN_MESSAGES_V1] (30 Dec 2026)
    results.append(_run_proc("a site's own protocol: what is not one of its messages reaches nothing (core/test_site_protocol.py)",
                             ["core/test_site_protocol.py"], retry=False))
    results.append(_run_proc("two ordinary subnets behind two nodes, every TCP port, and the second site under a protocol of its own (brownfield_insertion_tier)",
                             ["simulation/brownfield_insertion_tier.py"], retry=False))
    results.append(_run_proc("the system's own channel sealed between machines: the SystemRam's and the ControlRam's traffic (roles_exercise_tier --step system)",
                             ["simulation/roles_exercise_tier.py", "--step", "system"], retry=False))
    results.append(_run_proc("the full test for a real network, between machines, passing and failing (roles_exercise_tier --step test)",
                             ["simulation/roles_exercise_tier.py", "--step", "test"], retry=False))
    # [A_ROLE_WITH_A_SETTING_TRAVELS_IN_THE_FRAME_V1] the same with every machine's transport file saying only `auto`,
    # as John's nodes say. With the machines told chorus (above) this defect could not show: on 23 Nov 2026 his network
    # sent a sealed Role's traffic unsealed and failed every request of a Role on chorus, and every tier here passed.
    results.append(_run_proc("the full test for a real network, machines told only auto as John's nodes are (roles_exercise_tier --step test --told auto)",
                             ["simulation/roles_exercise_tier.py", "--step", "test", "--told", "auto"], retry=False))
    # [A_HOLD_THAT_ENDED_IS_HELD_AGAIN_V1] a node's daemon and proxy restarted, then a setting written from it: told
    # chorus this passed; told auto every other machine stayed deaf until its hold's own bound (found 23 Nov 2026)
    results.append(_run_proc("a setting written after a node's daemon and proxy restart, machines told only auto (roles_exercise_tier --step admin-restart --told auto)",
                             ["simulation/roles_exercise_tier.py", "--step", "admin-restart", "--told", "auto"], retry=False))
    # [THE_CONVERSATION_IS_STARTED_AGAIN_V1] core/channel_chat.py run eight times on the same machines, in both orders
    # [A_MEMORY_HOST_KEEPS_THE_NEWEST_SETTING_V1] John's statement of work "Opportunistic Admin State Propagation", 28 Nov
    # 2026: the Admin makes one write; each machine that hosts a memory of the Role keeps its own cell at the newest
    # setting among the Role's memories. The rules on stand-in stores, then between machines: one write, a write
    # between a read and the held read, a machine away for three writes, a memory that moves, a split with an Admin
    # on each side, the merge.
    results.append(_run_proc("each memory host keeps its own cell at the newest setting: the rules (test_memory_host_keeps_newest_setting_oracle)",
                             ["core/test_memory_host_keeps_newest_setting_oracle.py"], retry=False))
    results.append(_run_proc("one write by the Admin reaches every memory host; away and back; a memory moves; split and merge (admin_state_tier --run all)",
                             ["simulation/admin_state_tier.py", "--run", "all"], retry=False))
    results.append(_run_proc("the chat between machines, started again and again as John runs it (roles_exercise_tier --step chat-again)",
                             ["simulation/roles_exercise_tier.py", "--step", "chat-again"], retry=False))
    results.append(_run_proc("the four runs of the Roles exercise, machines told only auto (roles_exercise_tier --run all --told auto)",
                             ["simulation/roles_exercise_tier.py", "--run", "all", "--told", "auto"], retry=False))
    results.append(_run_proc("transport factory self-test (sim+loopback+netem, 12)",
                             ["simulation/transport_factories.py"]))
    # [AICONNECT_RAMP_IS_GATED_V1] The AIConnect workload had no tier at all --
    # simulation/ai_workload_tier.py was deprecated and nothing replaced it, so
    # producer.py and the bulk receiver were the only code in the tree changed
    # without a gate. This runs the ramp oracle in its own process, as the
    # transport tiers do.
    # [PYTORCH_TIERS_PULLED_V1 - John 2026-10-16] pulled with the collectives tier: it imports agent_workload.aiconnect.
    # simulation/test_aiconnect_ramp_oracle.py is kept; run it where agent_workload is.
    results.append(_run_proc("channel_sets UNIT (alloc/registry/threads)",
                             ["proxy/test_channel_sets.py"]))
    results.append(_run_proc("channel_sets INTEGRATION (HOL isolation via sim)",
                             ["simulation/test_channel_sets_transport.py"]))
    results.append(_run_proc("SotF stream mode 0 (sim)",
                             ["simulation/sotf_video_stream_test.py", "--mode", "0",
                              "--gen-duration", "1.0", "--gen-fps", "8"],
                             optional_tool="ffmpeg"))
    results.append(_run_proc("SotF stream mode 1 (loopback real-TCP)",
                             ["simulation/sotf_video_stream_test.py", "--mode", "1",
                              "--gen-duration", "1.0", "--gen-fps", "8"],
                             optional_tool="ffmpeg"))
    if _wants_real():
        results.append(_run_mode2_real())
        _si = _shape_iface_arg()
        if _si is not None:
            results.append(_run_mode2_shaped(_si))
            print("        (the genuine cross-box hop still needs a 2nd box -")
            print("         --remote-daemon <ip>; see RUNBOOK_physical_transport.md)")
        else:
            print("        (shaped netem: add --shape-iface to apply tc-netem on a")
            print("         scratch veth; cross-box hop needs --remote-daemon <ip>)")
    else:
        print("        (mode 2 remote echo, shaped netem execute, and the cross-box")
        print("         physical hop are box-tier - enable the real-TCP mode-2 leg with")
        print("         --transport real ; add --shape-iface for tc-netem)")

    print("\nTIER D - discovery pathway (runMerge: discovery.py + routes.py)")
    def _discovery_gate():
        import subprocess
        return subprocess.run([sys.executable, "-m", "discovery.run_discovery_oracles"],
                              cwd=_PARENT).returncode
    results.append(_run_tier("discovery oracle suite (incl. Seattle6 identity-down)", _discovery_gate))
    print("        (real LAN/gateway route engine; runMerge ip r as hardware truth)")

    # [DAF_DISCOVERY_SIM_V1] discovery's "who exists" answered by John Day's DAF model (op=daf on a real fdf-ram,
    # every node its own session) instead of peer gossip; the real planner and committer; hardware baselines as the
    # oracle. Needs rinab built (tools/build.sh: build/fdf-ram, build/bin/daf-agent): without them it FAILS, it does
    # not skip -- a tier that passes when it cannot run is a hole with a green tick on it.
    print("\nTIER DAF - discovery by the DAF model (20 topologies + failure scenarios)")
    results.append(_run_proc("DAF discovery (op=daf, hardware baselines)", ["simulation/daf_discovery_tier.py"], retry=False))

    print("\n================== SUMMARY ==================")
    failed = [l for (l, rc) in results if rc != 0]
    for (l, rc) in results:
        print(f"  {'PASS' if rc == 0 else 'FAIL'}  {l}")
    if failed:
        print(f"\nGATE: FAIL ({len(failed)} tier(s) failed)")
        return 1
    print("\nGATE: PASS - all in-container tiers green "
          "(TIER 4 execute + TIER 5 transport are box-tier)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
