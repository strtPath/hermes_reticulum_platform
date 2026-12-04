"""Real-RNS regression for the embedded (no shared rnsd) reconnect path.

The scenario runs in a child process: RNS is a strict process singleton, so
constructing a real Reticulum + transport daemon inside the test process
would leak into every later test. The child gets its own config dir with
``share_instance = No``, so it never touches a running rnsd and models
exactly the deployment that broke: an embedded host.

What it pins (the parts a fake cannot honestly model):
  * the delivery destination hash is Destination.hash(identity, "lxmf",
    "delivery"), not a slice of the identity's full_hash;
  * stop() leaves the in-process transport daemon running (ready and
    _should_run intact) and deregisters the adapter's own destination;
  * a reconnect on the same daemon does not raise KeyError;
  * a registration left behind by a crashed attempt is swept before
    re-registration (real RNS raises on the duplicate otherwise).

Card A33 adds a second contract: the scenario child must not outlive the
process that spawned it. The fixed child starts a parent-pid watch and a
wall-clock deadline before the first RNS import, installs its own SIGTERM and
SIGINT handlers after the RNS constructor replaces them, and removes its temp
tree before every exit. The frozen base copy below is the mechanism-absent
control: it stalls on the same hook and survives a SIGKILLed parent, which is
the failure issue #30 recorded.
"""

import os
import re
import shutil
import signal
import subprocess
import sys
import textwrap
import time
import uuid

import pytest

pytest.importorskip("RNS")
pytest.importorskip("LXMF")

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")

SCENARIO = textwrap.dedent(
    """
    import atexit
    import os
    import shutil
    import signal
    import sys
    import tempfile
    import threading
    import time

    _TAG = sys.argv[1] if len(sys.argv) > 1 else ""
    _TREE = None
    _CAUSE = os.environ.get("EMBEDDED_SCENARIO_CAUSE_FILE")
    _START = time.monotonic()
    _DEADLINE = float(os.environ.get("EMBEDDED_SCENARIO_DEADLINE_S", "110"))
    _PARENT_PID = int(os.environ.get("EMBEDDED_SCENARIO_PARENT_PID", "0") or 0)
    _ORIGINAL_PPID = os.getppid()

    def _write_cause(cause):
        if not _CAUSE:
            return
        try:
            with open(_CAUSE, "w", encoding="utf-8") as fh:
                fh.write(cause)
                fh.flush()
                os.fsync(fh.fileno())
        except Exception:
            pass

    def _cleanup():
        if _TREE is not None:
            shutil.rmtree(_TREE, ignore_errors=True)

    def _exit(code, cause):
        _write_cause(cause)
        _cleanup()
        os._exit(code)

    def _stall(point):
        if os.environ.get("EMBEDDED_SCENARIO_STALL_AT") != point:
            return
        time.sleep(float(os.environ.get("EMBEDDED_SCENARIO_STALL_S", "30")))

    def _watch():
        while True:
            time.sleep(0.5)
            if os.getppid() != _ORIGINAL_PPID:
                _exit(2, "parent-death")
            if _PARENT_PID and os.getppid() != _PARENT_PID:
                _exit(2, "parent-death")
            if time.monotonic() - _START >= _DEADLINE:
                _exit(3, "deadline")

    threading.Thread(target=_watch, name="embedded-watchdog", daemon=True).start()

    # The watch and the clock start before conftest, RNS or LXMF is imported.
    # The RNS constructor is where the signal handlers get installed, and a
    # child can sit before that point indefinitely.
    _stall("preimport")

    # conftest wires the Hermes-installed gateway modules into sys.modules
    # exactly as the test suite does; the plugin package imports them.
    sys.path.insert(0, os.environ["HERMES_TEST_ROOT"])
    import conftest  # noqa: F401

    import RNS
    import LXMF  # noqa: F401  (import proves the child has the LXMF layer)

    from hermes_reticulum.plugin import transport as tr

    tmp = tempfile.mkdtemp(prefix="hermes-embedded-")
    _TREE = tmp
    # Register as soon as the tree exists: a live-parent traceback between
    # here and the RNS constructor must not leave it behind. The later
    # registration after the constructor keeps the card's ordering; this one
    # closes the window before it.
    atexit.register(_cleanup)
    configdir = os.path.join(tmp, "config")
    storage = os.path.join(tmp, "storage")
    os.makedirs(configdir)

    # Embedded host: no shared rnsd to attach to.
    with open(os.path.join(configdir, "config"), "w", encoding="utf-8") as fh:
        fh.write(
            "[reticulum]\\n"
            "  enable_transport = Yes\\n"
            "  share_instance = No\\n"
            "  shared_instance_port = 0\\n"
            "  instance_control_port = 0\\n"
            "  panic_on_interface_error = No\\n"
            "\\n[logging]\\n"
            "  loglevel = 2\\n"
            "\\n[interfaces]\\n"
        )

    reticulum = RNS.Reticulum(configdir=configdir, loglevel=RNS.LOG_ERROR)
    assert not reticulum.is_connected_to_shared_instance
    # RNS >= 1.6 started the transport daemon inside the constructor.
    assert getattr(RNS.Transport, "owner", None) is reticulum
    assert getattr(RNS.Transport, "ready", False) is True

    # Register after RNS's constructor did: atexit runs LIFO, so this cleanup
    # runs before RNS's exit handler. On the traceback route that is what
    # removes the tree; RNS's handler then fails to persist into a gone path
    # rather than recreating it.
    atexit.register(_cleanup)

    def _sigexit(signum, frame):
        _exit(4, "sigterm" if signum == signal.SIGTERM else "sigint")

    # RNS installed its own handlers in the constructor. Replace them: RNS.exit()
    # sets its one-shot guard before the exit handler runs, so a handler that
    # blocks makes every later SIGTERM a no-op. This handler does not use it.
    signal.signal(signal.SIGTERM, _sigexit)
    signal.signal(signal.SIGINT, _sigexit)

    mode = os.environ.get("EMBEDDED_SCENARIO_MODE")
    if mode == "guard-set":
        RNS.exit_called = True

        def _blocked_teardown(*args, **kwargs):
            marker = os.environ.get("EMBEDDED_SCENARIO_TEARDOWN_MARKER")
            if marker:
                with open(marker, "w", encoding="utf-8") as fh:
                    fh.write("blocked")
            time.sleep(30)

        RNS.Reticulum.exit_handler = staticmethod(_blocked_teardown)
    elif mode == "assert":
        raise AssertionError("A33 assertion-failure route")

    ready = os.environ.get("EMBEDDED_SCENARIO_READY_FILE")
    if ready:
        with open(ready, "w", encoding="utf-8") as fh:
            fh.write(str(os.getpid()))
    _stall("ready")

    first = tr.ReticulumTransport(storage_path=storage, rns_config_path=configdir)
    first.start()
    assert first.is_running
    destination = first.destination
    identity = first.identity

    # The hash the sweep must compare against: name material ‖ identity.hash.
    assert destination.hash == RNS.Destination.hash(identity, "lxmf", "delivery")
    assert destination.hash != RNS.Identity.full_hash(
        identity.get_public_key()
    )[: len(destination.hash)]
    assert destination in RNS.Transport.destinations

    # stop() must not kill the process-wide daemon: RNS has no re-arm path,
    # so the next start() would come back as a silent zombie.
    first.stop()
    assert RNS.Transport.ready is True, "stop() killed the transport daemon"
    assert getattr(RNS.Transport, "_should_run", True) is True
    assert destination not in RNS.Transport.destinations

    # Reconnect on the same live daemon: no KeyError, same identity.
    first.start()
    assert first.is_running
    assert first.destination.hash == destination.hash
    first.stop()

    # A crashed attempt leaves the destination registered with no adapter
    # state behind it. Real RNS raises KeyError on the duplicate, so this
    # start() only survives if the sweep deregisters it first.
    with RNS.Transport.destinations_lock:
        RNS.Transport.destinations.append(destination)
    second = tr.ReticulumTransport(storage_path=storage, rns_config_path=configdir)
    second.start()
    assert second.is_running
    assert destination not in RNS.Transport.destinations, (
        "stale delivery destination survived into the new registration"
    )
    assert second.destination.hash == destination.hash
    assert second.destination in RNS.Transport.destinations

    second.stop()
    print("OK", flush=True)
    # RNS/LXMF leave non-daemon machinery behind; the child is done.
    _exit(0, "success")
    """
)

# The pre-A33 scenario plus only the test hooks the parent-kill and SIGTERM
# arms need. No parent watch, no deadline, no signal replacement, no cleanup:
# this copy must reproduce the orphan, not quietly acquire the fix.
BASE_SCENARIO = textwrap.dedent(
    """
    import os
    import sys
    import tempfile
    import time

    def _stall(point):
        if os.environ.get("EMBEDDED_SCENARIO_STALL_AT") != point:
            return
        time.sleep(float(os.environ.get("EMBEDDED_SCENARIO_STALL_S", "30")))

    _stall("preimport")

    sys.path.insert(0, os.environ["HERMES_TEST_ROOT"])
    import conftest  # noqa: F401

    import RNS
    import LXMF  # noqa: F401

    from hermes_reticulum.plugin import transport as tr

    tmp = tempfile.mkdtemp(prefix="hermes-embedded-")
    configdir = os.path.join(tmp, "config")
    storage = os.path.join(tmp, "storage")
    os.makedirs(configdir)

    with open(os.path.join(configdir, "config"), "w", encoding="utf-8") as fh:
        fh.write(
            "[reticulum]\\n"
            "  enable_transport = Yes\\n"
            "  share_instance = No\\n"
            "  shared_instance_port = 0\\n"
            "  instance_control_port = 0\\n"
            "  panic_on_interface_error = No\\n"
            "\\n[logging]\\n"
            "  loglevel = 2\\n"
            "\\n[interfaces]\\n"
        )

    reticulum = RNS.Reticulum(configdir=configdir, loglevel=RNS.LOG_ERROR)
    assert not reticulum.is_connected_to_shared_instance

    if os.environ.get("EMBEDDED_SCENARIO_MODE") == "guard-set":
        RNS.exit_called = True

        def _blocked_teardown(*args, **kwargs):
            marker = os.environ.get("EMBEDDED_SCENARIO_TEARDOWN_MARKER")
            if marker:
                with open(marker, "w", encoding="utf-8") as fh:
                    fh.write("blocked")
            time.sleep(30)

        RNS.Reticulum.exit_handler = staticmethod(_blocked_teardown)

    ready = os.environ.get("EMBEDDED_SCENARIO_READY_FILE")
    if ready:
        with open(ready, "w", encoding="utf-8") as fh:
            fh.write(str(os.getpid()))
    _stall("ready")

    first = tr.ReticulumTransport(storage_path=storage, rns_config_path=configdir)
    first.start()
    assert first.is_running
    destination = first.destination
    identity = first.identity
    assert destination.hash == RNS.Destination.hash(identity, "lxmf", "delivery")
    assert destination in RNS.Transport.destinations

    first.stop()
    first.start()
    assert first.is_running
    first.stop()

    with RNS.Transport.destinations_lock:
        RNS.Transport.destinations.append(destination)
    second = tr.ReticulumTransport(storage_path=storage, rns_config_path=configdir)
    second.start()
    assert second.is_running
    assert destination not in RNS.Transport.destinations
    second.stop()
    print("OK", flush=True)
    os._exit(0)
    """
)

# Spawns the scenario as a grandchild, then blocks. The test SIGKILLs this
# runner, which is the same shape as a harness timeout killing pytest: the
# scenario child reparents and has no live parent.
RUNNER = textwrap.dedent(
    """
    import os
    import subprocess
    import sys
    import time

    source = sys.argv[1]
    tag = os.environ["A33_TAG"]
    env = dict(os.environ)
    env["EMBEDDED_SCENARIO_PARENT_PID"] = str(os.getpid())
    log = open(env["A33_RUNNER_LOG"], "wb")
    child = subprocess.Popen(
        [sys.executable, source, tag],
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    with open(env["A33_CHILD_PID_FILE"], "w", encoding="utf-8") as fh:
        fh.write(str(child.pid))
    while True:
        time.sleep(60)
    """
)


def _write_scenario(tmp_path, source, tag):
    path = tmp_path / f"scenario-{tag}.py"
    path.write_text(source, encoding="utf-8")
    return path


def _scenario_env(
    tmp_path,
    private_tmp,
    *,
    deadline,
    stall_at=None,
    stall_s=30,
    mode=None,
    cause=None,
    ready=None,
    marker=None,
):
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC_DIR + os.pathsep + env.get("PYTHONPATH", "")
    env["HERMES_TEST_ROOT"] = REPO_ROOT
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env["HOME"] = str(home)
    private_tmp.mkdir(parents=True, exist_ok=True)
    env["TMPDIR"] = str(private_tmp)
    # The test's own pid is the parent for a direct child; the runner
    # overwrites this with its pid before spawning the grandchild.
    env["EMBEDDED_SCENARIO_PARENT_PID"] = str(os.getpid())
    env["EMBEDDED_SCENARIO_DEADLINE_S"] = str(deadline)
    for key in [k for k in env if k.startswith("RETICULUM_")]:
        env.pop(key)
    if stall_at is not None:
        env["EMBEDDED_SCENARIO_STALL_AT"] = stall_at
        env["EMBEDDED_SCENARIO_STALL_S"] = str(stall_s)
    if mode is not None:
        env["EMBEDDED_SCENARIO_MODE"] = mode
    if cause is not None:
        env["EMBEDDED_SCENARIO_CAUSE_FILE"] = str(cause)
    if ready is not None:
        env["EMBEDDED_SCENARIO_READY_FILE"] = str(ready)
    if marker is not None:
        env["EMBEDDED_SCENARIO_TEARDOWN_MARKER"] = str(marker)
    return env


def _spawn_runner(tmp_path, source_path, tag, env):
    env = dict(env)
    env["A33_TAG"] = tag
    env["A33_CHILD_PID_FILE"] = str(tmp_path / f"child-{tag}.pid")
    log_path = tmp_path / f"runner-{tag}.log"
    env["A33_RUNNER_LOG"] = str(log_path)
    runner = subprocess.Popen(
        [sys.executable, "-c", RUNNER, str(source_path)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return runner, log_path


def _scenario_pids(tag):
    """Pids whose argv contains the unique tag, pinned to /proc then ps."""
    if os.path.isdir("/proc"):
        pids = []
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                with open(f"/proc/{entry}/cmdline", "rb") as fh:
                    argv = fh.read().split(b"\0")
            except OSError:
                continue
            if tag.encode() in argv:
                pids.append(int(entry))
        return sorted(pids)
    out = subprocess.run(
        ["ps", "-ww", "-eo", "pid=,args="],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    # Exact whole-argument match: the runner's args contain the scenario
    # source path, whose filename also contains the tag. A substring test
    # would return the runner and make the SIGTERM tests signal the wrong pid.
    pattern = re.compile(rf"(?:^|\s){re.escape(tag)}(?=\s|$)")
    return sorted(
        int(line.split(None, 1)[0])
        for line in out.splitlines()
        if line.split(None, 1)[0].isdigit() and pattern.search(line)
    )


def _wait_for_scenario(tag, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pids = _scenario_pids(tag)
        if pids:
            return pids
        time.sleep(0.05)
    return []


def _wait_gone(tag, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _scenario_pids(tag):
            return True
        time.sleep(0.05)
    return False


def _wait_for_file(path, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return True
        time.sleep(0.05)
    return False


def _kill_pids(pids):
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _reap(proc, timeout=5):
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def _cause(path):
    return path.read_text(encoding="utf-8").strip() if path.exists() else ""


def _embedded_dirs(private_tmp):
    if not private_tmp.exists():
        return []
    return sorted(
        p.name
        for p in private_tmp.iterdir()
        if p.is_dir() and p.name.startswith("hermes-embedded-")
    )


def _assert_clean(private_tmp):
    left = _embedded_dirs(private_tmp)
    assert not left, f"embedded child left temp trees behind: {left}"


def _runner_log(path):
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[-3000:]


def _runner_child_pid(tmp_path, tag, timeout=10):
    path = tmp_path / f"child-{tag}.pid"
    assert _wait_for_file(path, timeout=timeout), f"runner never wrote {path}"
    return int(path.read_text(encoding="utf-8").strip())


def test_embedded_reconnect_survives_and_sweeps_stale_registration(tmp_path):
    tag = f"a33-ordinary-{uuid.uuid4().hex}"
    private_tmp = tmp_path / "tmp"
    source_path = _write_scenario(tmp_path, SCENARIO, tag)
    env = _scenario_env(tmp_path, private_tmp, deadline=110)
    result = subprocess.run(
        [sys.executable, str(source_path), tag],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    try:
        assert result.returncode == 0, (
            "embedded reconnect scenario failed:\\n"
            f"stdout:\\n{result.stdout}\\nstderr:\\n{result.stderr}"
        )
        assert "OK" in result.stdout
        _assert_clean(private_tmp)
    finally:
        shutil.rmtree(private_tmp, ignore_errors=True)


@pytest.mark.parametrize("point", ["preimport", "ready"])
def test_fixed_child_exits_when_its_parent_is_killed(tmp_path, point):
    tag = f"a33-fixed-{point}-{uuid.uuid4().hex}"
    private_tmp = tmp_path / "tmp"
    cause = tmp_path / f"cause-{tag}.txt"
    ready = tmp_path / f"ready-{tag}.txt"
    source_path = _write_scenario(tmp_path, SCENARIO, tag)
    env = _scenario_env(
        tmp_path,
        private_tmp,
        deadline=110,
        stall_at=point,
        stall_s=30,
        cause=cause,
        ready=ready,
    )
    runner, log_path = _spawn_runner(tmp_path, source_path, tag, env)
    try:
        pids = _wait_for_scenario(tag, timeout=10)
        assert pids, f"fixed child never became visible; runner log:\n{_runner_log(log_path)}"
        assert _runner_child_pid(tmp_path, tag) in pids
        if point == "ready":
            assert _wait_for_file(ready, timeout=10), _runner_log(log_path)
        runner.kill()
        _reap(runner)
        assert _wait_gone(tag, timeout=10), (
            f"fixed child outlived its killed parent; runner log:\\n{_runner_log(log_path)}"
        )
        got = _cause(cause)
        assert got.startswith("parent-death"), f"exit cause was {got!r}"
        assert "deadline" not in got
        _assert_clean(private_tmp)
    finally:
        _kill_pids(_scenario_pids(tag))
        _reap(runner)
        shutil.rmtree(private_tmp, ignore_errors=True)


@pytest.mark.parametrize("point", ["preimport", "ready"])
def test_base_child_survives_a_killed_parent(tmp_path, point):
    tag = f"a33-base-{point}-{uuid.uuid4().hex}"
    private_tmp = tmp_path / "tmp"
    ready = tmp_path / f"ready-{tag}.txt"
    source_path = _write_scenario(tmp_path, BASE_SCENARIO, tag)
    env = _scenario_env(
        tmp_path,
        private_tmp,
        deadline=110,
        stall_at=point,
        stall_s=30,
        ready=ready,
    )
    runner, log_path = _spawn_runner(tmp_path, source_path, tag, env)
    try:
        pids = _wait_for_scenario(tag, timeout=10)
        assert pids, f"base child never became visible; runner log:\n{_runner_log(log_path)}"
        assert _runner_child_pid(tmp_path, tag) in pids
        if point == "ready":
            assert _wait_for_file(ready, timeout=10), _runner_log(log_path)
        runner.kill()
        _reap(runner)
        # The fixed arm's polling deadline is 10 s. The base must still be
        # alive after that window, not merely after the kill returns.
        time.sleep(10)
        survivors = _scenario_pids(tag)
        assert survivors, (
            "base child did not survive its killed parent; the mechanism-absent "
            f"control proves nothing. Runner log:\\n{_runner_log(log_path)}"
        )
        _kill_pids(survivors)
        assert _wait_gone(tag, timeout=10)
    finally:
        _kill_pids(_scenario_pids(tag))
        _reap(runner)
        shutil.rmtree(private_tmp, ignore_errors=True)


@pytest.mark.parametrize(
    "point,ready_required",
    [("preimport", False), ("ready", True)],
)
def test_deadline_fires_before_a_wedged_child_can_outlive_it(
    tmp_path, point, ready_required
):
    tag = f"a33-deadline-{point}-{uuid.uuid4().hex}"
    private_tmp = tmp_path / "tmp"
    cause = tmp_path / f"cause-{tag}.txt"
    ready = tmp_path / f"ready-{tag}.txt"
    source_path = _write_scenario(tmp_path, SCENARIO, tag)
    env = _scenario_env(
        tmp_path,
        private_tmp,
        deadline=2,
        stall_at=point,
        stall_s=30,
        cause=cause,
        ready=ready,
    )
    started = time.monotonic()
    result = subprocess.run(
        [sys.executable, str(source_path), tag],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    elapsed = time.monotonic() - started
    try:
        assert result.returncode != 0
        assert elapsed < 10, f"deadline took {elapsed:.1f}s"
        assert _cause(cause) == "deadline"
        if ready_required:
            assert ready.exists(), "child never reached the post-import wedge"
        _assert_clean(private_tmp)
    finally:
        shutil.rmtree(private_tmp, ignore_errors=True)


def test_sigterm_with_rns_guard_set_exits_the_fixed_child(tmp_path):
    tag = f"a33-sigterm-fixed-{uuid.uuid4().hex}"
    private_tmp = tmp_path / "tmp"
    cause = tmp_path / f"cause-{tag}.txt"
    ready = tmp_path / f"ready-{tag}.txt"
    marker = tmp_path / f"teardown-{tag}.txt"
    source_path = _write_scenario(tmp_path, SCENARIO, tag)
    env = _scenario_env(
        tmp_path,
        private_tmp,
        deadline=110,
        stall_at="ready",
        stall_s=30,
        mode="guard-set",
        cause=cause,
        ready=ready,
        marker=marker,
    )
    proc = subprocess.Popen(
        [sys.executable, str(source_path), tag],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        pids = _wait_for_scenario(tag, timeout=10)
        assert pids, "fixed child never became visible"
        assert _wait_for_file(ready, timeout=10), "fixed child never reported ready"
        os.kill(pids[0], signal.SIGTERM)
        assert _wait_gone(tag, timeout=2), "fixed child survived SIGTERM"
        _reap(proc)
        assert proc.returncode != 0
        assert _cause(cause) == "sigterm"
        assert not marker.exists(), "fixed child fell into RNS's blocked teardown"
        _assert_clean(private_tmp)
    finally:
        _kill_pids(_scenario_pids(tag))
        _reap(proc)
        shutil.rmtree(private_tmp, ignore_errors=True)


def test_base_child_survives_sigterm_with_the_rns_guard_set(tmp_path):
    tag = f"a33-sigterm-base-{uuid.uuid4().hex}"
    private_tmp = tmp_path / "tmp"
    ready = tmp_path / f"ready-{tag}.txt"
    marker = tmp_path / f"teardown-{tag}.txt"
    source_path = _write_scenario(tmp_path, BASE_SCENARIO, tag)
    env = _scenario_env(
        tmp_path,
        private_tmp,
        deadline=110,
        stall_at="ready",
        stall_s=30,
        mode="guard-set",
        ready=ready,
        marker=marker,
    )
    proc = subprocess.Popen(
        [sys.executable, str(source_path), tag],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        pids = _wait_for_scenario(tag, timeout=10)
        assert pids, "base child never became visible"
        assert _wait_for_file(ready, timeout=10), "base child never reported ready"
        os.kill(pids[0], signal.SIGTERM)
        time.sleep(1.5)
        assert _scenario_pids(tag), (
            "base child did not survive SIGTERM with RNS's guard set; the "
            "mechanism-absent control proves nothing"
        )
        assert not marker.exists(), "base child reached the blocked teardown"
        _kill_pids(_scenario_pids(tag))
        _reap(proc)
    finally:
        _kill_pids(_scenario_pids(tag))
        _reap(proc)
        shutil.rmtree(private_tmp, ignore_errors=True)


def test_healthy_fixed_child_still_exits_on_sigterm(tmp_path):
    tag = f"a33-sigterm-healthy-{uuid.uuid4().hex}"
    private_tmp = tmp_path / "tmp"
    cause = tmp_path / f"cause-{tag}.txt"
    ready = tmp_path / f"ready-{tag}.txt"
    source_path = _write_scenario(tmp_path, SCENARIO, tag)
    env = _scenario_env(
        tmp_path,
        private_tmp,
        deadline=110,
        stall_at="ready",
        stall_s=30,
        cause=cause,
        ready=ready,
    )
    proc = subprocess.Popen(
        [sys.executable, str(source_path), tag],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        pids = _wait_for_scenario(tag, timeout=10)
        assert pids, "healthy child never became visible"
        assert _wait_for_file(ready, timeout=10), "healthy child never reported ready"
        os.kill(pids[0], signal.SIGTERM)
        assert _wait_gone(tag, timeout=2), "healthy child survived SIGTERM"
        _reap(proc)
        assert _cause(cause) == "sigterm"
        _assert_clean(private_tmp)
    finally:
        _kill_pids(_scenario_pids(tag))
        _reap(proc)
        shutil.rmtree(private_tmp, ignore_errors=True)


def test_cleanup_runs_on_the_assertion_failure_route(tmp_path):
    tag = f"a33-assert-{uuid.uuid4().hex}"
    private_tmp = tmp_path / "tmp"
    source_path = _write_scenario(tmp_path, SCENARIO, tag)
    env = _scenario_env(tmp_path, private_tmp, deadline=110, mode="assert")
    result = subprocess.run(
        [sys.executable, str(source_path), tag],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    try:
        assert result.returncode != 0
        assert "A33 assertion-failure route" in result.stderr
        _assert_clean(private_tmp)
    finally:
        shutil.rmtree(private_tmp, ignore_errors=True)
