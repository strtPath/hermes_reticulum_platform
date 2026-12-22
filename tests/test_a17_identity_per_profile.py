"""Card A17 — one mesh identity per profile (nine acceptance rows).

Every row runs on the two-profile in-process harness
(``tests/two_profile_harness.py``): two real ``ReticulumPlatformAdapter``
instances (and their real ``ReticulumTransport`` objects) share one process,
one fake RNS singleton and its interface registry, with each profile's home
bound through the same context-local override the gateway uses.
"""

from __future__ import annotations

import contextlib
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

from hermes_reticulum.plugin import transport as transport_module
from tests.two_profile_harness import FakeIdentity, TwoProfileBox

PINNED_NODE = "0badc0de" * 4  # visibly fake 32-hex placeholder (PII rule)


@pytest.fixture
def box(tmp_path, monkeypatch):
    harness = TwoProfileBox(tmp_path, monkeypatch)
    yield harness
    for adapter in list(harness.adapters.values()):
        transport = getattr(adapter, "_transport", None)
        if transport is not None:
            with contextlib.suppress(Exception):
                transport.stop()
    reset = getattr(transport_module, "reset_process_guard_state_for_tests", None)
    if callable(reset):
        reset()


def _profile_storage(box: TwoProfileBox, name: str) -> Path:
    return box.home_for(name) / ".reticulum-gateway" / "storage"


def _warnings(caplog) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.levelno == logging.WARNING
        and "storage path changed" in record.getMessage()
    ]


# ── Row 1 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a17_row01_two_profiles_get_distinct_identities_and_both_connect(box):
    a1 = box.adapter("p1", extra={"display_name": "Mesh One"})
    a2 = box.adapter("p2", extra={"display_name": "Mesh Two"})
    try:
        assert await box.connect("p1") is True
        assert await box.connect("p2") is True
        t1, t2 = a1._transport, a2._transport
        p1_identity = _profile_storage(box, "p1") / "gateway_identity"
        p2_identity = _profile_storage(box, "p2") / "gateway_identity"
        assert Path(t1.storage_path) == _profile_storage(box, "p1")
        assert Path(t2.storage_path) == _profile_storage(box, "p2")
        assert p1_identity.is_file() and p2_identity.is_file()
        assert p1_identity.read_bytes() != p2_identity.read_bytes()
        assert t1.identity.hash != t2.identity.hash
        assert t1.destination.hash != t2.destination.hash
        assert a1.is_connected and a2.is_connected
        # One RNS singleton and its interfaces stay shared (peer ruling).
        assert t1.reticulum is t2.reticulum
        assert t1.destination in box.stack.transport.destinations
        assert t2.destination in box.stack.transport.destinations
    finally:
        await box.disconnect_all()


# ── Row 2 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a17_row02_platform_default_home_keeps_path_and_existing_identity(
    box, monkeypatch
):
    # Platform-default home: HERMES_HOME unset, home is ~/.hermes.
    monkeypatch.delenv("HERMES_HOME", raising=False)
    expected = Path.home() / ".hermes" / ".reticulum-gateway" / "storage"
    seeded_identity = FakeIdentity()
    seeded_bytes = seeded_identity.hash.hex()
    storage = expected
    storage.mkdir(parents=True, exist_ok=True)
    identity_file = storage / "gateway_identity"
    identity_file.write_text(seeded_bytes, encoding="utf-8")

    adapter = box.adapter("default")
    try:
        assert await box.connect("default") is True
        t = adapter._transport
        assert Path(t.storage_path) == expected
        assert t.identity.hash.hex() == seeded_bytes
        assert identity_file.read_text(encoding="utf-8") == seeded_bytes
    finally:
        await box.disconnect_all()


# ── Row 3 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a17_row03_same_path_second_adapter_raises_once_and_publishes_fatal(box):
    from hermes_reticulum.plugin.transport import IdentityInUse

    box.adapter("p1", extra={"display_name": "Mesh One"})
    shared_path = _profile_storage(box, "p1")
    box.write_profile_config(
        "p2", {"display_name": "Mesh Two", "storage_path": str(shared_path)}
    )
    p2 = box.adapter("p2")
    try:
        assert await box.connect("p1") is True
        # The transport-level error carries both profiles, the path and remedies.
        second = box.transport("p2")
        with pytest.raises(IdentityInUse) as excinfo:
            second.start()
        exc = excinfo.value
        message = str(exc)
        shared_key = os.path.realpath(str(shared_path))
        assert exc.code == "identity_in_use"
        assert "p1" in message and "p2" in message
        assert shared_key in message
        assert "own storage path" in message
        assert "Reticulum platform off" in message

        # The adapter publishes the same failure as a non-retryable fatal.
        assert await box.connect("p2") is False
        assert p2.has_fatal_error is True
        assert p2.fatal_error_code == "identity_in_use"
        assert p2.fatal_error_retryable is False
        assert "p1" in p2.fatal_error_message and "p2" in p2.fatal_error_message
        assert shared_key in p2.fatal_error_message
        assert "own storage path" in p2.fatal_error_message
        assert "Reticulum platform off" in p2.fatal_error_message

        box.flush_status()
        record = box.status_record()
        entry = record["platforms"]["p2:reticulum"]
        assert entry["state"] == "fatal"
        assert entry["error_code"] == "identity_in_use"
        assert "configuration conflict" in entry["error_message"]

        # The gateway recovery layer only queues retryable fatals
        # (gateway/run_adapters.py:277); the flag the adapter published is the
        # contract.  Where the real runner is importable, call it directly.
        try:
            from gateway.run_adapters import GatewayRunner
        except ImportError:
            assert p2.fatal_error_retryable is False
        else:
            assert GatewayRunner._queue_retryable_fatal_platform(None, p2) is False
    finally:
        await box.disconnect_all()


# ── Row 4 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a17_row04_gateway_status_lists_configuration_conflict_not_transport(box):
    box.adapter("p1", extra={"display_name": "Mesh One"})
    shared_path = _profile_storage(box, "p1")
    box.write_profile_config(
        "p2", {"display_name": "Mesh Two", "storage_path": str(shared_path)}
    )
    box.adapter("p2")
    try:
        assert await box.connect("p1") is True
        assert await box.connect("p2") is False
        box.flush_status()

        record = box.status_record()
        entry = record["platforms"]["p2:reticulum"]
        assert entry["state"] == "fatal"  # not retrying/transport-error
        assert entry["error_code"] == "identity_in_use"

        lines = [
            line
            for line in box.gateway_status_lines()
            if "p2:reticulum" in line
        ]
        assert len(lines) == 1, box.gateway_status_lines()
        line = lines[0]
        assert "configuration conflict" in line
        assert "identity_in_use" in line
        assert "storage path" in line
        assert "own storage path" in line
        assert "Reticulum platform off" in line
        assert "transport error" not in line.lower()
    finally:
        await box.disconnect_all()


# ── Row 5 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a17_row05_explicit_env_storage_wins_over_per_profile_default(
    box, monkeypatch, tmp_path
):
    default_transport = box.transport("p1")
    assert Path(default_transport.storage_path) == _profile_storage(box, "p1")

    explicit = tmp_path / "explicit-storage"
    monkeypatch.setenv("RETICULUM_STORAGE_PATH", str(explicit))
    explicit_transport = box.transport("p1")
    assert Path(explicit_transport.storage_path) == explicit
    assert Path(explicit_transport.storage_path) != _profile_storage(box, "p1")
    explicit_transport.start()
    try:
        assert (explicit / "gateway_identity").is_file()
        assert not (
            _profile_storage(box, "p1") / "gateway_identity"
        ).exists()
    finally:
        explicit_transport.stop()


# ── Row 6 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a17_row06_propagation_policy_stays_per_adapter(box):
    box.write_profile_config(
        "p1", {"display_name": "Mesh One", "propagation_node": "off"}
    )
    box.write_profile_config(
        "p2", {"display_name": "Mesh Two", "propagation_node": PINNED_NODE}
    )
    a1 = box.adapter("p1")
    a2 = box.adapter("p2")
    try:
        assert await box.connect("p1") is True
        assert await box.connect("p2") is True
        t1, t2 = a1._transport, a2._transport
        # Two profiles are two identities (row 1 precondition); each keeps its
        # own router's outbound propagation policy.
        assert t1.identity.hash != t2.identity.hash
        assert t1.propagation_mode == "off"
        assert t2.propagation_mode == "pinned"
        assert t1.router.autopeer is False
        assert t2.router.autopeer is True
        assert t1.router.outbound_propagation_node is None
        assert t2.router.outbound_propagation_node == bytes.fromhex(PINNED_NODE)
    finally:
        await box.disconnect_all()


# ── Row 7 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("mismatch", ["config", "shared"])
async def test_a17_row07_rns_instance_conflict_is_refused_with_code_and_status(
    box, tmp_path, mismatch
):
    from hermes_reticulum.plugin.transport import RnsInstanceConflict

    cfg_a = tmp_path / "rns-a"
    cfg_b = tmp_path / "rns-b"
    if mismatch == "config":
        p1_extra = {"display_name": "Mesh One", "rns_config_path": str(cfg_a)}
        p2_extra = {"display_name": "Mesh Two", "rns_config_path": str(cfg_b)}
    else:
        p1_extra = {"display_name": "Mesh One", "rns_config_path": str(cfg_a)}
        p2_extra = {
            "display_name": "Mesh Two",
            "rns_config_path": str(cfg_a),
            "require_shared_instance": True,
        }
    box.adapter("p1", extra=p1_extra)
    a2 = box.adapter("p2", extra=p2_extra)
    try:
        assert await box.connect("p1") is True

        second = box.transport(
            "p2",
            rns_config_path=p2_extra.get("rns_config_path"),
            require_shared_instance=p2_extra.get("require_shared_instance"),
        )
        with pytest.raises(RnsInstanceConflict) as excinfo:
            second.start()
        exc = excinfo.value
        message = str(exc)
        assert exc.code == "rns_instance_conflict"
        assert "p1" in message and "p2" in message
        assert "own gateway process" in message
        if mismatch == "config":
            assert str(cfg_a) in message and str(cfg_b) in message
        else:
            assert "rns_config_path" in message
            assert "require_shared_instance=False" in message
            assert "require_shared_instance=True" in message

        assert await box.connect("p2") is False
        assert a2.has_fatal_error is True
        assert a2.fatal_error_code == "rns_instance_conflict"
        assert a2.fatal_error_retryable is False
        assert "p1" in a2.fatal_error_message
        assert "own gateway process" in a2.fatal_error_message

        box.flush_status()
        record = box.status_record()
        entry = record["platforms"]["p2:reticulum"]
        assert entry["state"] == "fatal"
        assert entry["error_code"] == "rns_instance_conflict"
        status_lines = [
            line for line in box.gateway_status_lines() if "p2:reticulum" in line
        ]
        assert status_lines
        assert "configuration conflict" in status_lines[0]
        assert "rns_instance_conflict" in status_lines[0]
        assert "own gateway process" in status_lines[0]
    finally:
        await box.disconnect_all()


# ── Row 8 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a17_row08_single_instance_info_line_names_config_shared_owner(
    box, caplog, tmp_path
):
    cfg = tmp_path / "rns-row8"
    extra = {
        "display_name": "Mesh One",
        "rns_config_path": str(cfg),
        "require_shared_instance": True,
    }
    box.adapter("p1", extra=extra)
    box.adapter("p2", extra={**extra, "display_name": "Mesh Two"})
    try:
        with caplog.at_level(logging.INFO):
            assert await box.connect("p1") is True
            assert await box.connect("p2") is True
        lines = [
            record.getMessage()
            for record in caplog.records
            if record.getMessage().startswith("Reticulum instance:")
        ]
        # One extended line per start, each carrying the explicitly configured
        # config/shared values and the first profile as the instance owner.
        assert len(lines) == 2, lines
        for line in lines:
            assert "(RNS " in line
            assert f"; config {cfg}, " in line
            assert "shared=True," in line
            assert "owner=p1" in line
    finally:
        await box.disconnect_all()


# ── Row 9 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a17_row09_warns_live_owner_in_process_names_that_profile(box, caplog):
    old_identity = box.seed_old_identity()
    original = old_identity.read_bytes()
    holder = box.adapter(
        "p1",
        extra={
            "display_name": "Mesh One",
            "storage_path": str(box.old_storage_path()),
        },
    )
    box.adapter("p2", extra={"display_name": "Mesh Two"})
    try:
        assert await box.connect("p1") is True
        with caplog.at_level(logging.WARNING):
            assert await box.connect("p2") is True
        warnings = _warnings(caplog)
        assert len(warnings) == 1, [r.getMessage() for r in caplog.records]
        message = warnings[0].getMessage()
        assert str(box.old_storage_path()) in message
        assert str(_profile_storage(box, "p2")) in message
        assert "held by live profile p1" in message
        assert "fresh identity" in message
        assert "do not copy" in message
        assert old_identity.read_bytes() == original
        assert (_profile_storage(box, "p2") / "gateway_identity").is_file()
        assert holder._transport.identity is not None
    finally:
        await box.disconnect_all()


@pytest.mark.asyncio
async def test_a17_row09_warns_live_default_owner_label_as_default(box, caplog):
    old_identity = box.seed_old_identity()
    original = old_identity.read_bytes()
    box.adapter("default", extra={"display_name": "Mesh Default"})
    box.adapter("p2", extra={"display_name": "Mesh Two"})
    try:
        assert await box.connect("default") is True
        with caplog.at_level(logging.WARNING):
            assert await box.connect("p2") is True
        warnings = _warnings(caplog)
        assert len(warnings) == 1
        message = warnings[0].getMessage()
        assert str(box.old_storage_path()) in message
        assert str(_profile_storage(box, "p2")) in message
        assert "held by live profile default" in message
        assert "fresh identity" in message
        assert old_identity.read_bytes() == original
    finally:
        await box.disconnect_all()


@pytest.mark.asyncio
async def test_a17_row09_warns_path_in_use_when_another_process_holds_the_lock(
    box, caplog
):
    old_dir = box.old_storage_path()
    old_identity = box.seed_old_identity()
    original = old_identity.read_bytes()
    lock_file = old_dir / "gateway_identity.lock"
    lock_file.touch()
    script = (
        "import fcntl, sys, time\n"
        "fd = open(sys.argv[1], 'r+')\n"
        "fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
        "print('LOCKED', flush=True)\n"
        "time.sleep(30)\n"
    )
    holder = subprocess.Popen(
        [sys.executable, "-c", script, str(lock_file)],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout.readline().strip() == "LOCKED"
        box.adapter("p2", extra={"display_name": "Mesh Two"})
        with caplog.at_level(logging.WARNING):
            assert await box.connect("p2") is True
        warnings = _warnings(caplog)
        assert len(warnings) == 1
        message = warnings[0].getMessage()
        assert str(old_dir) in message
        assert "in use by another process" in message
        assert "fresh identity" in message
        assert "held by live profile" not in message
        assert old_identity.read_bytes() == original
    finally:
        holder.terminate()
        with contextlib.suppress(Exception):
            holder.wait(timeout=5)
        await box.disconnect_all()


@pytest.mark.asyncio
async def test_a17_row09_platform_default_literal_names_default(box, caplog, monkeypatch):
    monkeypatch.delenv("HERMES_HOME", raising=False)
    old_identity = box.seed_old_identity()
    original = old_identity.read_bytes()
    box.adapter("p2", extra={"display_name": "Mesh Two"})
    try:
        with caplog.at_level(logging.WARNING):
            assert await box.connect("p2") is True
        warnings = _warnings(caplog)
        assert len(warnings) == 1
        message = warnings[0].getMessage()
        assert str(box.old_storage_path()) in message
        assert str(_profile_storage(box, "p2")) in message
        assert "profile default" in message
        assert "fresh identity" in message
        assert "no live owner" not in message
        assert old_identity.read_bytes() == original
    finally:
        await box.disconnect_all()


@pytest.mark.asyncio
async def test_a17_row09_no_live_owner_gives_both_conditional_copy_steps(
    box, caplog, monkeypatch, tmp_path
):
    custom_root = tmp_path / "custom-root"
    custom_root.mkdir()
    box.homes["custom"] = custom_root
    box.profile_settings["custom"] = {}
    monkeypatch.setenv("HERMES_HOME", str(custom_root))

    old_identity = box.seed_old_identity()
    original = old_identity.read_bytes()
    old_entries = sorted(p.name for p in box.old_storage_path().iterdir())
    box.adapter("custom", extra={"display_name": "Mesh Custom"})
    try:
        with caplog.at_level(logging.WARNING):
            assert await box.connect("custom") is True
        warnings = _warnings(caplog)
        assert len(warnings) == 1
        message = warnings[0].getMessage()
        new_path = custom_root / ".reticulum-gateway" / "storage"
        assert str(box.old_storage_path()) in message
        assert str(new_path) in message
        assert "no live owner was detected" in message
        assert "copy the whole old directory" in message
        assert "restart" in message
        assert "otherwise take a fresh identity" in message
        assert "Nothing was moved or deleted" in message
        # Nothing moved or deleted: old identity and directory contents intact.
        assert old_identity.read_bytes() == original
        assert sorted(p.name for p in box.old_storage_path().iterdir()) == old_entries
        assert "gateway_identity.lock" not in old_entries  # warning did not write
        assert (new_path / "gateway_identity").is_file()
    finally:
        await box.disconnect_all()


@pytest.mark.asyncio
async def test_a17_row09_no_warning_when_old_identity_missing_or_path_explicit(
    box, caplog, monkeypatch, tmp_path
):
    # No old identity at all -> no migration warning.
    box.adapter("p2", extra={"display_name": "Mesh Two"})
    with caplog.at_level(logging.WARNING):
        assert await box.connect("p2") is True
    assert _warnings(caplog) == []
    await box.disconnect_all()

    # Explicit storage path -> unchanged per the migration contract, even when
    # the old directory holds an identity.
    box.seed_old_identity()
    explicit = tmp_path / "explicit-storage"
    monkeypatch.setenv("RETICULUM_STORAGE_PATH", str(explicit))
    box.adapter("p3", extra={"display_name": "Mesh Three"})
    with caplog.at_level(logging.WARNING):
        assert await box.connect("p3") is True
    assert _warnings(caplog) == []
