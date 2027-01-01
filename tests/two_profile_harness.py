"""Two-profile in-process harness for Card A17.

Before A17 no multiplex fixture existed (A11 handoff bullet 3): every
acceptance check needing two profiles in one process had to be proven on a
live box.  This module supplies that fixture:

- ``TwoProfileBox`` creates a temp Hermes root with two profile homes
  (``<root>/profiles/p1``, ``<root>/profiles/p2``), binds each profile's home
  with the same context-local override the gateway uses
  (``hermes_constants.set_hermes_home_override``), and builds each profile's
  real ``ReticulumPlatformAdapter`` with its own ``PlatformConfig.extra``.
- ``FakeMeshStack`` installs a file-backed fake RNS/LXMF on
  ``hermes_reticulum.plugin.transport``: one strict process-wide
  ``Reticulum`` singleton (like the real library), a shared
  ``RNS.Transport.destinations`` registry that rejects duplicate delivery
  hashes, and identities whose hashes round-trip through
  ``<storage>/gateway_identity`` so two profiles get genuinely distinct
  identities and destination hashes without touching a radio or protocol
  stack.

The fake mesh is deliberately process-wide, not per adapter: the card's
premise is two adapters sharing one RNS instance and its interfaces.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import threading
import types
from pathlib import Path

from hermes_reticulum.plugin import transport as transport_module
from hermes_reticulum.plugin.adapter import ReticulumPlatformAdapter
from hermes_reticulum.plugin.transport import ReticulumTransport


class PlatformConfig:
    """Minimal stand-in for the gateway's PlatformConfig dataclass."""

    def __init__(self, extra=None):
        self.extra = dict(extra or {})
        self.enabled = True
        self.token = None
        self.api_key = None
        self.home_channel = None


class FakeIdentity:
    """File-backed identity double with a real 16-byte hash per instance."""

    _serial = 0
    _serial_lock = threading.Lock()

    def __init__(self, hash_bytes: bytes | None = None):
        if hash_bytes is None:
            with FakeIdentity._serial_lock:
                FakeIdentity._serial += 1
                serial = FakeIdentity._serial
            seed = f"a17-fake-identity-{os.getpid()}-{serial}".encode()
            hash_bytes = hashlib.sha256(seed).digest()[:16]
        self.hash = hash_bytes
        self.hexhash = hash_bytes.hex()

    def get_public_key(self):
        return b"\x22" * 32

    def to_file(self, path) -> None:
        Path(path).write_text(self.hash.hex(), encoding="utf-8")

    @staticmethod
    def from_file(path):
        try:
            raw = Path(path).read_text(encoding="utf-8").strip()
            return FakeIdentity(bytes.fromhex(raw))
        except Exception:
            return None

    @staticmethod
    def recall(dest_hash):
        return None


class FakeDestination:
    OUT = "OUT"
    IN = "IN"
    SINGLE = "SINGLE"

    def __init__(
        self,
        identity=None,
        direction=None,
        destination_type=None,
        app_name=None,
        *aspects,
    ):
        self.identity = identity
        self.direction = direction
        self.type = destination_type
        self.app_name = app_name
        self.hash = FakeDestination.hash(identity, app_name, *aspects)
        self.display_name = None
        self.announce_count = 0
        self.announced_display_name = None

    @staticmethod
    def expand_name(identity, app_name, *aspects):
        if "." in app_name:
            raise ValueError("Dots can't be used in app names")
        name = app_name
        for aspect in aspects:
            if "." in aspect:
                raise ValueError("Dots can't be used in aspects")
            name = name + "." + aspect
        if identity is not None:
            name += "." + identity.hexhash
        return name

    @staticmethod
    def hash(identity, app_name, *aspects):
        name = FakeDestination.expand_name(None, app_name, *aspects)
        name_hash = hashlib.sha256(name.encode()).digest()[:10]
        material = name_hash
        if identity is not None:
            identity_hash = getattr(identity, "hash", None)
            if not isinstance(identity_hash, bytes):
                identity_hash = b"\x00" * 16
            material += identity_hash
        return hashlib.sha256(material).digest()[:16]

    def set_default_app_data(self, app_data):
        self.default_app_data = app_data

    def announce(self, app_data=None, **kwargs):
        self.announce_count += 1
        self.announced_display_name = self.display_name


class FakeRNSTransport:
    """Models RNS.Transport's destination registry and lifecycle bits."""

    _should_run = True

    def __init__(self):
        self.owner = None
        self.ready = False
        self.start_calls = 0
        self.destinations = []
        self.destinations_lock = threading.Lock()

    def start(self, reticulum_instance):
        self.start_calls += 1
        self.owner = reticulum_instance
        self.ready = True

    def deregister_destination(self, destination):
        with self.destinations_lock:
            if destination in self.destinations:
                self.destinations.remove(destination)


class FakeMeshStack:
    """Install a process-wide fake RNS/LXMF stack onto the transport module."""

    def __init__(self, monkeypatch):
        reset = getattr(
            transport_module, "reset_process_guard_state_for_tests", None
        )
        if callable(reset):
            reset()
        self.monkeypatch = monkeypatch
        self.transport = FakeRNSTransport()
        self.identities = []

        outer = self

        class FakeReticulum:
            _instance = None

            def __init__(self, configdir=None, require_shared_instance=False, **kwargs):
                if FakeReticulum._instance is not None:
                    raise OSError(
                        "Attempt to reinitialise Reticulum, when it was already running"
                    )
                self.configdir = configdir
                self.require_shared = require_shared_instance
                self.is_shared_instance = True
                self.is_connected_to_shared_instance = False
                self.is_standalone_instance = False
                FakeReticulum._instance = self
                outer.transport.start(self)

            @classmethod
            def get_instance(cls):
                return cls._instance

        class FakeRouter:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.storagepath = kwargs.get("storagepath")
                self.delivery_cb = None
                self.autopeer = True
                self.autopeer_maxdepth = 4
                self.outbound_propagation_node = None

            def register_delivery_identity(
                self, identity, display_name=None, stamp_cost=None
            ):
                dest = FakeDestination(
                    identity, FakeDestination.IN, FakeDestination.SINGLE,
                    "lxmf", "delivery",
                )
                dest.display_name = display_name
                with outer.transport.destinations_lock:
                    if any(d.hash == dest.hash for d in outer.transport.destinations):
                        raise KeyError(
                            "Attempt to register an already registered destination."
                        )
                    outer.transport.destinations.append(dest)
                return dest

            def register_delivery_callback(self, cb):
                self.delivery_cb = cb

            def handle_outbound(self, lxm):
                return None

            def set_outbound_propagation_node(self, destination_hash):
                self.outbound_propagation_node = destination_hash

            def get_outbound_propagation_node(self):
                return self.outbound_propagation_node

        class FakeLXMessage:
            GENERATING = 0x00
            OUTBOUND = 0x01
            SENDING = 0x02
            SENT = 0x04
            DELIVERED = 0x08
            REJECTED = 0xFD
            CANCELLED = 0xFE
            FAILED = 0xFF
            OPPORTUNISTIC = 0x01
            DIRECT = 0x02
            PROPAGATED = 0x03

            def __init__(self, dest, source, content="", **kwargs):
                self.destination = dest
                self.source = source
                self.content = content
                self.fields = {}
                self.state = FakeLXMessage.OUTBOUND
                for key, value in kwargs.items():
                    setattr(self, key, value)

            def get_fields(self):
                return self.fields

            def register_delivery_callback(self, cb):
                self.delivery_callback = cb

            def register_failed_callback(self, cb):
                self.failed_callback = cb

        rns = types.ModuleType("RNS")
        rns.__version__ = "1.6.2"
        rns.Reticulum = FakeReticulum
        rns.Transport = self.transport
        rns.Identity = FakeIdentity
        rns.Destination = FakeDestination
        rns.hexrep = lambda data, delimit=True: (
            data.hex() if isinstance(data, bytes) else str(data)
        )
        lxmf = types.ModuleType("LXMF")
        lxmf.APP_NAME = "lxmf"
        lxmf.FIELD_RENDERER = 0x0F
        lxmf.RENDERER_PLAIN = 0x00
        lxmf.RENDERER_MARKDOWN = 0x02
        lxmf.LXMessage = FakeLXMessage
        lxmf.LXMRouter = FakeRouter

        monkeypatch.setattr(transport_module, "RNS", rns)
        monkeypatch.setattr(transport_module, "LXMF", lxmf)
        self.rns = rns
        self.lxmf = lxmf


class TwoProfileBox:
    """Two profiles, one Hermes root, one process, one fake RNS stack."""

    def __init__(self, tmp_path, monkeypatch, profiles=("p1", "p2")):
        self.tmp_path = Path(tmp_path)
        self.monkeypatch = monkeypatch
        # Make the temp dir the OS home so ``~/.hermes`` is this box's root
        # and the old A17 literal lives under the test tree, never the
        # operator's real home.
        monkeypatch.setenv("HOME", str(self.tmp_path))
        self.root = self.tmp_path / ".hermes"
        self.root.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("HERMES_HOME", str(self.root))
        self.homes = {}
        self.profile_settings = {}
        self.adapters = {}
        for name in profiles:
            self.ensure_profile(name)
        self.stack = FakeMeshStack(monkeypatch)

    def ensure_profile(self, name: str) -> Path:
        if name in self.homes:
            return self.homes[name]
        home = self.root / "profiles" / name
        home.mkdir(parents=True, exist_ok=True)
        self.homes[name] = home
        self.profile_settings.setdefault(name, {})
        return home

    def default_home(self) -> Path:
        return self.root

    def home_for(self, name: str) -> Path:
        if name in ("default", "root"):
            return self.root
        return self.ensure_profile(name)

    def write_profile_config(self, name: str, reticulum: dict) -> None:
        """Write ``platforms.reticulum`` for a profile (read back by adapter())."""
        self.profile_settings[name] = dict(reticulum)
        home = self.home_for(name)
        lines = ["platforms:", "  reticulum:"]
        for key, value in reticulum.items():
            if isinstance(value, bool):
                lines.append(f"    {key}: {'true' if value else 'false'}")
            else:
                lines.append(f"    {key}: {value}")
        (home / "config.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    @contextlib.contextmanager
    def profile_scope(self, name_or_home):
        import hermes_constants

        home = (
            name_or_home
            if isinstance(name_or_home, (str, Path))
            and os.sep in str(name_or_home)
            else self.home_for(str(name_or_home))
        )
        token = hermes_constants.set_hermes_home_override(str(home))
        try:
            yield
        finally:
            hermes_constants.reset_hermes_home_override(token)

    def adapter(
        self,
        name: str,
        *,
        extra: dict | None = None,
        transport_factory=None,
        owner: str | None = None,
    ) -> ReticulumPlatformAdapter:
        home = self.home_for(name)
        settings = dict(self.profile_settings.get(name, {}))
        settings.update(extra or {})
        if "display_name" not in settings:
            settings["display_name"] = f"Mesh-{name}"
        cfg = PlatformConfig(extra=settings)
        with self.profile_scope(home):
            adapter = ReticulumPlatformAdapter(
                cfg, transport_factory=transport_factory
            )
            adapter.set_owner_profile(name if owner is None else owner)
            adapter._runtime_status_platform_key = f"{name}:reticulum"
        self.adapters[name] = adapter
        return adapter

    async def connect(self, name: str) -> bool:
        adapter = self.adapters[name]
        with self.profile_scope(self.home_for(name)):
            return await adapter.connect()

    async def disconnect_all(self) -> None:
        for adapter in list(self.adapters.values()):
            with contextlib.suppress(Exception):
                await adapter.disconnect()

    def transport(self, name: str, **kwargs) -> ReticulumTransport:
        """Build a bare transport under a profile's home scope."""
        home = self.home_for(name)
        with self.profile_scope(home):
            return ReticulumTransport(owner_profile=name, **kwargs)

    def old_storage_path(self) -> Path:
        return self.root / ".reticulum-gateway" / "storage"

    def seed_old_identity(self, content: str | None = None) -> Path:
        old_dir = self.old_storage_path()
        old_dir.mkdir(parents=True, exist_ok=True)
        identity = old_dir / "gateway_identity"
        if content is None:
            content = FakeIdentity().hash.hex()
        identity.write_text(content, encoding="utf-8")
        return identity

    def status_record(self) -> dict | None:
        from gateway.status import read_runtime_status

        return read_runtime_status()

    def flush_status(self) -> None:
        try:
            from gateway.status import flush_runtime_status
        except ImportError:
            return
        flush_runtime_status()

    def gateway_status_lines(self) -> list[str]:
        """The health lines ``hermes gateway status`` prints for fatal platforms."""
        try:
            from hermes_cli.gateway import _runtime_health_lines
        except ImportError:
            # CI-stub mode has no hermes_cli; mirror the real function's fatal
            # platform projection (gateway.py:4525-4529).
            state = self.status_record() or {}
            return [
                f"⚠ {platform}: {pdata.get('error_message') or 'unknown error'}"
                for platform, pdata in (state.get("platforms", {}) or {}).items()
                if pdata.get("state") == "fatal"
            ]
        return _runtime_health_lines()
