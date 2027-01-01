"""
Shared pytest fixtures for the Reticulum plugin tests.

The ``gateway`` package ships with the Hermes installation, not with this
repository. Tests run from the repo venv, so find the Hermes gateway site
package on disk and add it to ``sys.path`` before the test modules are
imported. If it is genuinely absent (CI without a Hermes install), fall
back to stubbing the few gateway modules the plugin drags in — the scoped
secret reader in a default-profile environment behaves like a plain env
read, which the stub reproduces.
"""
import inspect
import json
import os
import sys
import types

import pytest

_ROOT = os.path.dirname(os.path.abspath(__file__))
if os.path.join(_ROOT, "src") not in sys.path:
    sys.path.insert(0, os.path.join(_ROOT, "src"))


@pytest.fixture(autouse=True)
def _clean_operator_env(monkeypatch):
    """Hermetic test env: strip operator-scoped mesh variables.

    A live Hermes agent shell exports RETICULUM_DISPLAY_NAME (and its
    neighbours) for the running plugin, and they leak into every pytest
    started from that shell. Since settings resolve env-first, a leaked
    operator value silently outranks the extra/ctor inputs a test hands
    in — precedence assertions then fail, or worse, pass for the wrong
    reason. Tests that want an env var set it explicitly with
    monkeypatch; everything inherited gets deleted here.
    """
    for _var in list(os.environ):
        if _var.startswith("RETICULUM_") or _var.startswith("HERMES_RETICULUM_"):
            monkeypatch.delenv(_var, raising=False)

def _find_gateway_root():
    """Locate a directory that directly contains the gateway package
    (the Hermes install tree ships it at the repo root, e.g.
    ~/.hermes/hermes-agent). Returns the path or None."""
    candidates = [
        os.path.expanduser(os.environ.get("HERMES_GATEWAY_ROOT", "")),
        os.path.expanduser("~/.hermes/hermes-agent"),
    ]
    for _root in candidates:
        if _root and os.path.isdir(os.path.join(_root, "gateway", "platforms")):
            return _root
    # Fallback: a gateway package installed in a venv site-packages.
    for _root in (
        os.path.expanduser(os.environ.get("HERMES_VENV_PATH", "")),
        os.path.expanduser("~/.hermes/hermes-agent/venv"),
    ):
        if not _root:
            continue
        _lib = os.path.join(_root, "lib")
        if not os.path.isdir(_lib):
            continue
        for _sp in sorted(os.listdir(_lib)):
            _candidate = os.path.join(_lib, _sp, "site-packages")
            if os.path.isdir(os.path.join(_candidate, "gateway")):
                return _candidate
    return None

_GATEWAY_SITE = _find_gateway_root()
for _root in (
    os.path.expanduser(os.environ.get("HERMES_VENV_PATH", "")),
    os.path.expanduser("~/.hermes/hermes-agent/venv"),
):
    if not _root:
        continue
    _lib = os.path.join(_root, "lib")
    if not os.path.isdir(_lib):
        continue
    for _sp in os.listdir(_lib):
        _candidate = os.path.join(_lib, _sp, "site-packages")
        if os.path.isdir(os.path.join(_candidate, "gateway")):
            _GATEWAY_SITE = _candidate
            break
    if _GATEWAY_SITE:
        break

if _GATEWAY_SITE:
    # The Hermes install tree ships the gateway package at its root, but
    # importing the top-level gateway/__init__ drags in the full agent
    # runtime. The tests only need gateway.platforms.{base,_shared,event}
    # and gateway.config, so load those files directly and register the
    # packages manually.
    import importlib.util

    def _load(name, path):
        existing = sys.modules.get(name)
        if existing is not None:
            return existing
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    _pkg = types.ModuleType("gateway")
    _pkg.__path__ = [os.path.join(_GATEWAY_SITE, "gateway")]
    sys.modules["gateway"] = _pkg
    # Pre-register the platforms package shell (without executing its
    # __init__, which would re-import .base while it is still loading)
    # so that "from gateway.platforms.helpers import ..." during
    # base.py's own execution finds the sibling module.
    _platforms_pkg = types.ModuleType("gateway.platforms")
    _platforms_pkg.__path__ = [os.path.join(_GATEWAY_SITE, "gateway", "platforms")]
    sys.modules["gateway.platforms"] = _platforms_pkg
    # The gateway modules resolve their sibling runtime packages
    # (agent/, utils.py, ...) against the install root, not against
    # the gateway package dir.
    _agent_pkg = types.ModuleType("agent")
    _agent_pkg.__path__ = [os.path.join(_GATEWAY_SITE, "agent")]
    sys.modules["agent"] = _agent_pkg
    # utils.py is a top-level module of the install tree, not a
    # subpackage: the install root itself provides it.
    if _GATEWAY_SITE not in sys.path:
        sys.path.insert(1, _GATEWAY_SITE)

    _platforms_pkg = sys.modules["gateway.platforms"]
    _platforms_pkg._shared = _load(
        "gateway.platforms._shared",
        os.path.join(_GATEWAY_SITE, "gateway", "platforms", "_shared.py"),
    )
    # A15: load event and config ONCE before base. base's own module-level
    # imports reach them first (base.py:25 via base_media_flags.py:4,
    # base.py:429 imports Platform, base.py:431 via helpers.py:23, and
    # base.py:444 binds the event names); pre-loading through the idempotent
    # _load makes those imports reuse one module object per name instead of
    # conftest re-executing event.py/config.py into a second one.
    _event = _load(
        "gateway.platforms.event",
        os.path.join(_GATEWAY_SITE, "gateway", "platforms", "event.py"),
    )
    _platforms_pkg.event = _event
    _config = _load(
        "gateway.config",
        os.path.join(_GATEWAY_SITE, "gateway", "config.py"),
    )
    _pkg.config = _config
    _platforms_pkg.base = _load(
        "gateway.platforms.base",
        os.path.join(_GATEWAY_SITE, "gateway", "platforms", "base.py"),
    )
    # Identity pins (A15 acceptance row 1): base holds the class objects from
    # the same module objects the adapter and tests import. Not a module
    # count — a count is 1 on the broken and fixed trees alike.
    _event = sys.modules["gateway.platforms.event"]
    _config = sys.modules["gateway.config"]
    assert _platforms_pkg.base.MessageEvent is _event.MessageEvent
    assert _platforms_pkg.base.MessageType is _event.MessageType
    assert _platforms_pkg.base.ProcessingOutcome is _event.ProcessingOutcome
    assert _platforms_pkg.base.Platform is _config.Platform
    _pkg.platforms = _platforms_pkg
else:
    # No gateway package available (CI without a Hermes install): stub the
    # modules the plugin imports. The scoped reader in a default-profile
    # environment behaves like a plain env read, which the stub reproduces.
    _shared_stub = types.ModuleType("gateway.platforms._shared")
    _shared_stub.get_scoped_secret = (
        lambda name, default=None, **kw: os.environ.get(name, default)
    )

    def _stub_seed_extra_from_env(spec, *, home_env=None, home_default=""):
        """Mirror the real ``seed_extra_from_env`` closely enough to test.

        The real one walks the (ENV_VAR, extra_key, conv) table, skips blank
        or unconvertible values, and seeds ``home_channel`` from ``home_env``.
        Returning a bare ``{}`` (the previous stub) made every env-seeding
        assertion untestable on CI: the values were read by the test but never
        seeded, so the suite was green locally and red in CI for reasons that
        had nothing to do with the code under test.
        """
        seed = {}
        for env_var, key, conv in spec:
            raw = str(os.environ.get(env_var, "") or "").strip()
            if not raw:
                continue
            try:
                seed[key] = conv(raw) if conv else raw
            except ValueError:
                continue
        if home_env:
            home = str(os.environ.get(home_env, "") or "").strip() or home_default
            if home:
                seed["home_channel"] = {
                    "chat_id": home,
                    "name": os.environ.get(f"{home_env}_NAME", "Home"),
                }
        return seed

    _shared_stub.seed_extra_from_env = _stub_seed_extra_from_env

    # The adapter reads its allowlist through platform_gate_env, not
    # get_scoped_secret. Without this the import fails, _allowlist() returns
    # None, and the allowlist silently stops gating — a stub gap that makes
    # the suite green in CI while the gate is not exercised at all.
    _shared_stub.platform_gate_env = (
        lambda name, default="": str(os.environ.get(name, default) or "").strip()
    )

    def _stub_apply_yaml_bridge(cfg, spec):
        """Mirror the real ``apply_yaml_bridge`` closely enough to test.

        Same ``(yaml_key, ENV_VAR, kind)`` table walk: seed the original YAML
        value into the returned extra and bridge the encoded value to env.
        The real setter also handles operator-sourced values, bridge markers
        and multiplexed secondary scopes (no scoped loads happen under the
        stub); the bridge-to-unset-env and raw-seed behaviours asserted by
        the tests are identical in both.
        """
        kinds = {
            "lower": (lambda cfg, key: key in cfg, lambda v: str(v).lower()),
            "str": (lambda cfg, key: cfg.get(key) not in (None, ""), str),
            "csv": (lambda cfg, key: cfg.get(key) is not None, lambda v: v),
            "json": (lambda cfg, key: key in cfg, json.dumps),
        }
        seeded = {}
        for key, env, kind in spec:
            applies, encode = kinds[kind]
            if applies(cfg, key):
                seeded[key] = cfg[key]
                if not str(os.environ.get(env, "") or "").strip():
                    os.environ[env] = str(encode(cfg[key]))
        return seeded or None

    _shared_stub.apply_yaml_bridge = _stub_apply_yaml_bridge

    class _SendResult:
        def __init__(self, success, error=None, retryable=False, error_kind=None):
            self.success = success
            self.error = error
            self.retryable = retryable
            self.error_kind = error_kind

    class _SessionSource:
        """Attribute-accessible stand-in for the gateway's SessionSource.

        The real ``build_source`` returns a ``SessionSource`` dataclass, not a
        dict: tests read ``event.source.chat_id``. A dict-returning stub fails
        those tests, which is what makes an unfaithful stub dangerous — the
        suite goes green against the real gateway and red in CI, or vice versa.
        """

        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class _BasePlatformAdapter:
        def __init__(self, config=None, platform=None, **kwargs):
            self.config = config
            self.platform = platform
            self.is_connected = False

        def _mark_connected(self):
            self.is_connected = True

        def _mark_disconnected(self):
            self.is_connected = False

        def build_source(self, **kwargs):
            return _SessionSource(**kwargs)

        async def handle_message(self, event):
            # Faithful to the real base's inbound pipeline: the event enters
            # ``handle_message`` unclaimed (``_gateway_accepted`` False); a
            # fresh inbound is claimed before the handler runs. A busy
            # session instead dispatches the event INLINE and returns without
            # claiming it — the inline path sends its own ack through the
            # platform adapter's ``send()`` and leaves the flag False
            # (card A12 / findings 2026-11-01). A no-op here made admitted
            # messages vanish in CI, where this stub replaces the gateway —
            # green locally against the real base, red in CI.
            event._gateway_accepted = False
            handler = getattr(self, "_message_handler", None)
            if getattr(self, "_stub_busy_session", False):
                # A12: the busy-session inline dispatch — no claim, the flag
                # is never set, the handler (the gateway's inline reply) does
                # its own send. Set only by the A12 stub tests.
                if handler is None:
                    return None
                result = handler(event)
                if inspect.isawaitable(result):
                    result = await result
                return result
            event._gateway_accepted = True
            if handler is None:
                return None
            result = handler(event)
            if inspect.isawaitable(result):
                result = await result
            return result

    _base_stub = types.ModuleType("gateway.platforms.base")
    _base_stub.BasePlatformAdapter = _BasePlatformAdapter
    _base_stub.SendResult = _SendResult

    class _MessageEvent:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class _MessageType:
        TEXT = "text"

    class _Source:
        pass

    _event_stub = types.ModuleType("gateway.platforms.event")
    _event_stub.MessageEvent = _MessageEvent
    _event_stub.MessageType = _MessageType

    _config_stub = types.ModuleType("gateway.config")

    class _Platform:
        LOCAL = "local"

        def __init__(self, name):
            self.name = name

    _config_stub.Platform = _Platform

    _platforms_stub = types.ModuleType("gateway.platforms")
    _platforms_stub.__path__ = []
    _platforms_stub._shared = _shared_stub
    _platforms_stub.base = _base_stub
    _platforms_stub.event = _event_stub
    _gateway_stub = types.ModuleType("gateway")
    _gateway_stub.__path__ = []
    _gateway_stub.platforms = _platforms_stub
    _gateway_stub.config = _config_stub
    for _name, _mod in (
        ("gateway", _gateway_stub),
        ("gateway.platforms", _platforms_stub),
        ("gateway.platforms._shared", _shared_stub),
        ("gateway.platforms.base", _base_stub),
        ("gateway.platforms.event", _event_stub),
        ("gateway.config", _config_stub),
    ):
        sys.modules.setdefault(_name, _mod)
