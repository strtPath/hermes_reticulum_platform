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
"""

import os
import subprocess
import sys
import textwrap

import pytest

pytest.importorskip("RNS")
pytest.importorskip("LXMF")

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")

SCENARIO = textwrap.dedent(
    """
    import os
    import sys
    import tempfile

    # conftest wires the Hermes-installed gateway modules into sys.modules
    # exactly as the test suite does; the plugin package imports them.
    sys.path.insert(0, os.environ["HERMES_TEST_ROOT"])
    import conftest  # noqa: F401

    import RNS
    import LXMF  # noqa: F401  (import proves the child has the LXMF layer)

    from hermes_reticulum.plugin import transport as tr

    tmp = tempfile.mkdtemp(prefix="hermes-embedded-")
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
    os._exit(0)
    """
)


def test_embedded_reconnect_survives_and_sweeps_stale_registration(tmp_path):
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC_DIR + os.pathsep + env.get("PYTHONPATH", "")
    env["HERMES_TEST_ROOT"] = REPO_ROOT
    # Keep RNS/LXMF away from the developer's real state.
    env["HOME"] = str(tmp_path)
    for key in [k for k in env if k.startswith("RETICULUM_")]:
        env.pop(key)

    result = subprocess.run(
        [sys.executable, "-c", SCENARIO],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, (
        "embedded reconnect scenario failed:\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert "OK" in result.stdout
