"""Tests-side stubs and per-test resets for the A17 harness.

The repository-root ``conftest.py`` builds the real-gateway / CI-stub split.
This file only lives under ``tests/`` so it rides with the test suite (and
``scripts/red-check.sh`` can still revert ``src/`` cleanly):

- In CI-stub mode (no Hermes install) it supplies the small slice of
  ``hermes_constants`` and ``gateway.status`` the adapter now calls, and adds
  the base-class fatal-error/profile methods the real ``BasePlatformAdapter``
  already has.  The stubs mirror the real semantics: context-local home
  override -> ``HERMES_HOME`` -> ``~/.hermes``; ``publish_runtime_status``
  writes ``state``/``error_code``/``error_message`` per platform.
- Before each test it clears the A17 process guards (lock registry, fake-RNS
  instance record, CI-stub status state) so one test cannot leak into the next.
"""

from __future__ import annotations

import contextvars
import copy
import os
import sys
import types
from pathlib import Path

import pytest


def _install_hermes_constants_stub() -> None:
    try:
        import hermes_constants  # noqa: F401
    except ImportError:
        pass
    else:
        return

    mod = types.ModuleType("hermes_constants")
    override: contextvars.ContextVar[str | None] = contextvars.ContextVar(
        "hermes_home_override", default=None
    )

    def set_hermes_home_override(path):
        return override.set(None if path is None else str(path))

    def reset_hermes_home_override(token):
        override.reset(token)

    def get_hermes_home() -> Path:
        active = override.get()
        if active:
            return Path(active)
        env_home = os.environ.get("HERMES_HOME", "").strip()
        if env_home:
            return Path(os.path.expanduser(os.path.expandvars(env_home)))
        return Path.home() / ".hermes"

    mod.get_hermes_home = get_hermes_home
    mod.set_hermes_home_override = set_hermes_home_override
    mod.reset_hermes_home_override = reset_hermes_home_override
    sys.modules["hermes_constants"] = mod


def _install_gateway_status_stub() -> None:
    try:
        import gateway.status  # noqa: F401
    except Exception:
        pass
    else:
        return

    mod = types.ModuleType("gateway.status")
    state: dict = {"platforms": {}}

    def publish_runtime_status(**fields) -> int:
        if fields.get("gateway_state") is not None:
            state["gateway_state"] = fields["gateway_state"]
        platform = fields.get("platform")
        if platform is not None:
            entry = state.setdefault("platforms", {}).setdefault(str(platform), {})
            if fields.get("platform_state") is not None:
                entry["state"] = fields["platform_state"]
            if "error_code" in fields:
                entry["error_code"] = fields["error_code"]
            if "error_message" in fields:
                entry["error_message"] = fields["error_message"]
        return 0

    def write_runtime_status(**fields) -> int:
        return publish_runtime_status(**fields)

    def read_runtime_status(path=None):
        snapshot = copy.deepcopy(state)
        if not snapshot.get("platforms") and not snapshot.get("gateway_state"):
            return None
        return snapshot

    def flush_runtime_status(timeout: float = 2.0) -> bool:
        return True

    def runtime_status_is_stale(record) -> bool:
        return False

    def runtime_status_pid_is_live(record) -> bool:
        return True

    def _reset_stub() -> None:
        state.clear()
        state["platforms"] = {}

    mod.publish_runtime_status = publish_runtime_status
    mod.write_runtime_status = write_runtime_status
    mod.read_runtime_status = read_runtime_status
    mod.flush_runtime_status = flush_runtime_status
    mod.runtime_status_is_stale = runtime_status_is_stale
    mod.runtime_status_pid_is_live = runtime_status_pid_is_live
    mod._reset_stub = _reset_stub
    sys.modules["gateway.status"] = mod
    gw = sys.modules.get("gateway")
    if gw is not None:
        gw.status = mod


def _patch_base_stub() -> None:
    base_mod = sys.modules.get("gateway.platforms.base")
    if base_mod is None or getattr(base_mod, "__file__", None) is not None:
        return  # real base has these methods already
    cls = getattr(base_mod, "BasePlatformAdapter", None)
    if cls is None or getattr(cls, "_a17_stubbed", False):
        return
    original_init = cls.__init__

    def _stub_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self._owner_profile = None
        self._fatal_error_code = None
        self._fatal_error_message = None
        self._fatal_error_retryable = True
        self._runtime_status_platform_key = None
        self._running = False

    def set_owner_profile(self, profile_name):
        name = (profile_name or "").strip() or None
        self._owner_profile = None if name == "default" else name

    def _write_runtime_status_safe(self, context, **kwargs):
        try:
            from gateway.status import publish_runtime_status

            platform = getattr(self, "platform", None)
            platform_key = (
                getattr(self, "_runtime_status_platform_key", None)
                or getattr(platform, "value", None)
                or getattr(platform, "name", None)
                or str(platform)
            )
            publish_runtime_status(platform=platform_key, **kwargs)
        except Exception:
            pass

    def _set_fatal_error(self, code, message, *, retryable):
        self._running = False
        self._fatal_error_code = code
        self._fatal_error_message = message
        self._fatal_error_retryable = retryable
        self._write_runtime_status_safe(
            "fatal", platform_state="fatal", error_code=code, error_message=message
        )

    def _mark_connected(self):
        self.is_connected = True
        self._running = True
        self._fatal_error_code = None
        self._fatal_error_message = None
        self._fatal_error_retryable = True

    cls.__init__ = _stub_init
    cls.set_owner_profile = set_owner_profile
    cls._write_runtime_status_safe = _write_runtime_status_safe
    cls._set_fatal_error = _set_fatal_error
    cls._mark_connected = _mark_connected
    cls.has_fatal_error = property(
        lambda self: getattr(self, "_fatal_error_message", None) is not None
    )
    cls.fatal_error_message = property(
        lambda self: getattr(self, "_fatal_error_message", None)
    )
    cls.fatal_error_code = property(
        lambda self: getattr(self, "_fatal_error_code", None)
    )
    cls.fatal_error_retryable = property(
        lambda self: getattr(self, "_fatal_error_retryable", True)
    )
    cls._a17_stubbed = True


_install_hermes_constants_stub()
_install_gateway_status_stub()
_patch_base_stub()


@pytest.fixture(autouse=True)
def _reset_a17_process_state():
    """Clear process-wide A17 state before each test."""
    status_mod = sys.modules.get("gateway.status")
    reset_status = getattr(status_mod, "_reset_stub", None)
    if callable(reset_status):
        reset_status()
    transport_mod = sys.modules.get("hermes_reticulum.plugin.transport")
    if transport_mod is not None:
        guard = getattr(transport_mod, "identity_guard", None)
        reset_guard = getattr(guard, "reset_process_state_for_tests", None)
        if callable(reset_guard):
            reset_guard()
    yield
