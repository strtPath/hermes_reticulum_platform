"""
Tests for the real LXMF-backed transport (plugin/transport.py).

No radio is required: RNS/LXMF are stubbed so the suite passes on a
machine without a mesh. The interval-validation tests exercise the real
module-level validator (no stubs involved) — that is the highest-value
part of the ticket. What is NOT covered here: real packet delivery,
real announces, real shared-instance behaviour — all need a live mesh.
"""

import hashlib
import logging
import math
import os
import sys
import threading
import types
from unittest import mock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from hermes_reticulum.plugin import transport as transport_module

# Obvious placeholder hashes only (PII rule for the public repo).
FAKE_HASH = "0" * 32
FAKE_HASH2 = "1" * 32
# Deterministic placeholder key material for the fake identities (PII rule:
# not derived from any real key).
FAKE_IDENTITY_HASH = bytes.fromhex("11" * 16)
FAKE_PUBLIC_KEY = bytes.fromhex("22" * 32)


# ── Interval validation (real code, no stubs) ─────────────────────────


class TestValidateAnnounceInterval:
    def test_zero_is_legal(self):
        assert transport_module.validate_announce_interval(0) == 0.0
        assert transport_module.validate_announce_interval(0.0) == 0.0

    def test_floor_is_accepted(self):
        assert transport_module.validate_announce_interval(1.0) == 1.0

    def test_default_is_60_minutes(self):
        assert transport_module.DEFAULT_ANNOUNCE_INTERVAL_MIN == 60.0

    def test_typical_values_accepted(self):
        for v in (1, 20, 30, 60, 120.5):
            assert transport_module.validate_announce_interval(v) == float(v)

    def test_below_floor_rejected(self):
        for v in (0.1, 0.5, 0.99):
            with pytest.raises(ValueError):
                transport_module.validate_announce_interval(v)

    def test_negative_rejected(self):
        for v in (-1, -0.5, -60):
            with pytest.raises(ValueError):
                transport_module.validate_announce_interval(v)

    def test_nan_rejected(self):
        with pytest.raises(ValueError):
            transport_module.validate_announce_interval(math.nan)

    def test_inf_rejected(self):
        with pytest.raises(ValueError):
            transport_module.validate_announce_interval(math.inf)

    def test_negative_inf_rejected(self):
        with pytest.raises(ValueError):
            transport_module.validate_announce_interval(-math.inf)

    def test_non_numeric_rejected(self):
        for v in ("abc", None, [60]):
            with pytest.raises(ValueError):
                transport_module.validate_announce_interval(v)

    def test_string_number_accepted(self):
        # env values arrive as strings through the scoped reader
        assert transport_module.validate_announce_interval("45") == 45.0


# ── Construction ──────────────────────────────────────────────────────


@pytest.fixture
def scoped_env(monkeypatch):
    # Default-profile behaviour: the scoped reader falls back to os.environ,
    # and RETICULUM_STORAGE_PATH is cleared so ambient shell state cannot
    # leak into construction tests.
    def fake_get(name, default=None, **kwargs):
        val = os.environ.get(name)
        return default if val is None else val
    monkeypatch.setattr(transport_module, "_get_scoped_secret", fake_get)
    monkeypatch.delenv("RETICULUM_STORAGE_PATH", raising=False)


class TestConstruction:
    def test_default_interval_is_60(self, scoped_env, monkeypatch):
        for var in ("RETICULUM_ANNOUNCE_INTERVAL", "RETICULUM_DISPLAY_NAME",
                    "RETICULUM_RNS_CONFIG_PATH"):
            monkeypatch.delenv(var, raising=False)
        t = transport_module.ReticulumTransport()
        assert t.announce_interval_min == 60.0
        assert t.display_name == ""

    def test_env_wins_over_extra(self, scoped_env, monkeypatch):
        """Gateway contract (spec section 17.5): the YAML bridge seeds the
        raw key into ``extra`` even when the operator already set the env
        var, so the transport must read env first or a YAML key outranks
        the operator's .env and contradicts the documented chain."""
        monkeypatch.setenv("RETICULUM_ANNOUNCE_INTERVAL", "90")
        t = transport_module.ReticulumTransport(extra={"announce_interval": 20})
        assert t.announce_interval_min == 90.0

    def test_mixed_source_pair_resolves_to_env(self, scoped_env, monkeypatch):
        """One logical setting, two carriers: the bridge puts the display
        name in env AND seeds extra. A pair that disagrees — operator env
        plus a stale YAML key — must resolve to the operator's value, not
        split the name across the adapter/transport join."""
        monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "From Env")
        t = transport_module.ReticulumTransport(extra={"display_name": "From YAML"})
        assert t.display_name == "From Env"

    def test_extra_used_when_env_absent(self, scoped_env, monkeypatch):
        monkeypatch.delenv("RETICULUM_ANNOUNCE_INTERVAL", raising=False)
        t = transport_module.ReticulumTransport(extra={"announce_interval": 20})
        assert t.announce_interval_min == 20.0

    def test_named_arguments_honoured_last_in_chain(self, scoped_env, monkeypatch):
        """A7 fix: the named constructor arguments are real inputs, but
        only when no operator source claims the key (env absent, extra
        silent)."""
        for var in ("RETICULUM_ANNOUNCE_INTERVAL", "RETICULUM_DISPLAY_NAME"):
            monkeypatch.delenv(var, raising=False)
        t = transport_module.ReticulumTransport(
            display_name="Arg Name", announce_interval_min=30
        )
        assert t.display_name == "Arg Name"
        assert t.announce_interval_min == 30.0

    def test_env_still_wins_over_named_arguments(self, scoped_env, monkeypatch):
        monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "From Env")
        monkeypatch.setenv("RETICULUM_ANNOUNCE_INTERVAL", "90")
        t = transport_module.ReticulumTransport(
            display_name="Arg Name", announce_interval_min=30
        )
        assert t.display_name == "From Env"
        assert t.announce_interval_min == 90.0

    def test_env_fallback_used(self, scoped_env, monkeypatch):
        monkeypatch.setenv("RETICULUM_ANNOUNCE_INTERVAL", "90")
        t = transport_module.ReticulumTransport()
        assert t.announce_interval_min == 90.0

    def test_invalid_interval_fails_loudly_at_startup(self, scoped_env):
        for v in (math.nan, math.inf, -math.inf, -1, 0.5, "garbage"):
            with pytest.raises(ValueError):
                transport_module.ReticulumTransport(extra={"announce_interval": v})

    def test_zero_interval_legal_via_extra(self, scoped_env):
        t = transport_module.ReticulumTransport(extra={"announce_interval": 0})
        assert t.announce_interval_min == 0.0

    def test_implements_protocol_structurally(self):
        t = transport_module.ReticulumTransport.__new__(
            transport_module.ReticulumTransport
        )
        # Protocol is structural: check the required callables exist. Inbound
        # and outbound are separate slots by design (the collision between them
        # echoed every reply back in as inbound traffic).
        for method in (
            "send_to",
            "register_inbound_callback",
            "register_outbound_callback",
            "register_failed_callback",
            "start",
            "stop",
        ):
            assert callable(getattr(type(t), method))


# ── send_to with a stubbed RNS ────────────────────────────────────────


class _FakeLXMessage:
    # Values mirror the real LXMessage constants (LXMessage.py:14-31). A fake
    # with different numbers silently passes against the wrong comparisons.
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

    @staticmethod
    def state_name(state):
        return {
            0x00: "generating",
            0x01: "outbound",
            0x02: "sending",
            0x04: "sent",
            0x08: "delivered",
            0xFD: "rejected",
            0xFE: "cancelled",
            0xFF: "failed",
        }.get(state, "unknown")

    def __init__(self, dest, source, content="", **kwargs):
        self.dest = dest
        # Real LXMessage stores the peer under .destination; code that
        # reads the message must work against the real name.
        self.destination = dest
        self.source = source
        self.content = content
        # Real LXMessage turns its constructor kwargs into attributes
        # (include_ticket, desired_method, ...); the fake must too, or a
        # test reading them passes vacuously against the wrong call shape.
        for key, value in kwargs.items():
            setattr(self, key, value)
        self.kwargs = kwargs
        # Real LXMessage initialises fields to {} (LXMessage.py:224); the
        # transport stamps FIELD_RENDERER into that dict before dispatch.
        self.fields = {}
        self.delivery_callback = None
        self.failed_callback = None
        # Real messages carry a live state; OUTBOUND is the state a message is
        # in immediately after handle_outbound queues it.
        self.state = _FakeLXMessage.OUTBOUND

    def get_fields(self):
        return self.fields

    def register_delivery_callback(self, cb):
        self.delivery_callback = cb

    def register_failed_callback(self, cb):
        self.failed_callback = cb

    def send(self):
        return True


class _FakeDestination:
    OUT = "OUT"
    IN = "IN"
    SINGLE = "SINGLE"

    def __init__(self, identity=None, direction=None, destination_type=None,
                 app_name=None, *aspects):
        self.identity = identity
        self.direction = direction
        self.type = destination_type
        self.app_name = app_name
        # Destination.__init__ assigns this attribute over the class method of
        # the same name (`self.hash = Destination.hash(...)`), so the class
        # reference is the faithful form and no self-call is involved.
        self.hash = _FakeDestination.hash(identity, app_name, *aspects)  # type: ignore[assignment]
        self.display_name = None
        self.announce_count = 0
        self.announced_display_name = None

    @staticmethod
    def expand_name(identity, app_name, *aspects):
        """Mirror RNS/Destination.expand_name (Destination.py:98-112).

        Components join with "." and a dot in the app name or any aspect
        raises ValueError. The library rejects those names, so a fake that
        silently accepted them would let a test pass against a shape RNS
        never builds.
        """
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
        """Mirror RNS/Destination.py: full_hash(name_hash ‖ identity.hash)[:16].

        The name material is part of the hash input, which is exactly what
        the pre-fix sweep got wrong — it compared against a slice of
        full_hash(public_key) and could never match.
        """
        name = _FakeDestination.expand_name(None, app_name, *aspects)
        name_hash = hashlib.sha256(name.encode()).digest()[:10]
        material = name_hash
        if identity is not None:
            identity_hash = getattr(identity, "hash", None)
            if not isinstance(identity_hash, bytes):
                # The send-path tests recall a bare Mock identity with no key
                # material. The hash value is irrelevant there; keep
                # destination construction total.
                identity_hash = b"\x00" * 16
            material += identity_hash
        return hashlib.sha256(material).digest()[:16]

    def set_default_app_data(self, app_data):
        self.default_app_data = app_data

    def announce(self, app_data=None, **kwargs):
        self.announce_count += 1
        # LXMF's get_announce_app_data callable reads display_name per
        # announce, so record what the name was when it went out.
        self.announced_display_name = self.display_name
        self.announced = (app_data, kwargs)


class _FakeRouter:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.outbound = []
        self.delivery_cb = None
        # Mirror the real router's propagation surface. Without these the
        # policy call would AttributeError and the tests would prove nothing
        # about the branch they mean to cover.
        self.autopeer = True
        self.autopeer_maxdepth = 4
        self.outbound_propagation_node = None

    def register_delivery_identity(self, identity, display_name=None, stamp_cost=None):
        # Mirror the real router: it creates the lxmf/delivery SINGLE
        # destination, registers it with Transport (which raises on a
        # duplicate hash — the collision this PR is about), and sets
        # display_name from the argument (LXMRouter.py:360).
        dest = _FakeDestination(
            identity,
            _FakeDestination.IN,
            _FakeDestination.SINGLE,
            "lxmf",
            "delivery",
        )
        dest.display_name = display_name
        transport = transport_module.RNS.Transport
        if getattr(transport, "_is_fake", False):
            with transport.destinations_lock:
                if any(d.hash == dest.hash for d in transport.destinations):
                    raise KeyError(
                        "Attempt to register an already registered "
                        "destination."
                    )
                transport.destinations.append(dest)
        return dest

    def register_delivery_callback(self, cb):
        self.delivery_cb = cb

    def handle_outbound(self, lxm):
        self.outbound.append(lxm)

    def set_outbound_propagation_node(self, destination_hash):
        self.outbound_propagation_node = destination_hash

    def get_outbound_propagation_node(self):
        return self.outbound_propagation_node


class _FakeTransport:
    """Stands in for RNS.Transport.

    Models the RNS >= 1.6 lifecycle bits the adapter depends on: ``start``
    sets ``owner`` (first start wins) and flips ``ready`` only when it
    completes, ``exit_handler`` kills the loop for good (RNS never re-arms
    it), and ``destinations``/``destinations_lock`` hold the registered
    destinations that duplicate-registration collides with.

    The path methods are per-instance Mocks, not staticmethods, so a test can
    assert whether a path was requested and control what has_path answers. A
    staticmethod here would make ``assert_not_called`` meaningless.
    """

    _is_fake = True
    # RNS keeps the loop flag on the class (Transport.py:423) and
    # exit_handler clears it; the instance attribute set below reads back
    # through the module alias exactly as the adapter's getattr does.
    _should_run = True

    def __init__(self):
        self.started_with = None
        self.start_calls = 0
        self.exit_calls = 0
        self.owner = None
        self.ready = False
        self.destinations = []
        # RNS Transport.py:288 is a plain Lock: the sweep must only hold it to
        # read the registry and deregister outside it. A reentrant lock here
        # would let an edit that deregisters inside the block pass the suite
        # and deadlock against the real library.
        self.destinations_lock = threading.Lock()
        self.has_path = mock.Mock(return_value=False)
        self.hops_to = mock.Mock(return_value=128)
        self.request_path = mock.Mock(return_value=None)

    def start(self, reticulum_instance):
        self.start_calls += 1
        self.owner = reticulum_instance
        self.ready = True
        self.started_with = reticulum_instance
        FakeTransportHolder.started_with = reticulum_instance

    def exit_handler(self):
        self.exit_calls += 1
        # Mirror RNS: exit_handler sets Transport._should_run = False and
        # nothing ever sets it back — the loops stop for the life of the
        # process. That is the zombie stop() must not create, and what start()
        # must refuse to report connected over.
        self._should_run = False
        FakeTransportHolder.exit_calls += 1

    def deregister_destination(self, destination):
        with self.destinations_lock:
            if destination in self.destinations:
                self.destinations.remove(destination)


class FakeTransportHolder:
    started_with = None
    exit_calls = 0


@pytest.fixture(autouse=True)
def _no_real_waits(monkeypatch):
    """Zero the path wait and the outcome grace period for every test.

    Both are genuine behaviour, asserted separately, but sleeping through
    them costs ~60s of suite time and a mocked sleep would spin the loop for
    the full real deadline (time.time does not advance under a mock).
    """
    monkeypatch.setattr(transport_module.ReticulumTransport, "PATH_WAIT_SECONDS", 0.0)
    monkeypatch.setattr(transport_module.ReticulumTransport, "OUTCOME_GRACE_SECONDS", 0.0)


@pytest.fixture
def fake_rns(monkeypatch):
    """Stub RNS/LXMF modules so no real stack is touched."""
    identity = mock.Mock()
    identity.recall = mock.Mock(return_value=None)

    fake_rns_mod = types.ModuleType("RNS")
    fake_rns_mod.__version__ = "1.6.2"

    # Model RNS's strict process singleton: get_instance() returns None until
    # the constructor has run once, then the latest constructed instance.
    # start() consults it, so a stub without it would silently exercise the
    # reuse branch with a throwaway truthy Mock.
    singleton = {}

    def _get_singleton():
        return singleton.get("instance")

    def _make_ret():
        instance = mock.Mock(
            is_shared_instance=True,
            is_connected_to_shared_instance=False,
            is_standalone_instance=False,
            internal_identity=mock.Mock(return_value=None),
        )
        singleton["instance"] = instance
        # RNS 1.6.2 calls Transport.start(self) unconditionally inside
        # Reticulum.__init__ (Reticulum.py:404), for a shared-instance client
        # as much as an embedded one. Model that here so every lifecycle test
        # runs against the pinned shape instead of a hand-pre-set owner.
        fake_rns_mod.Transport.start(instance)
        return instance

    fake_rns_mod.Reticulum = mock.Mock(side_effect=_make_ret)
    fake_rns_mod.Reticulum.get_instance = _get_singleton
    fake_rns_mod.Destination = _FakeDestination
    # An INSTANCE, so the path methods are the per-test Mocks the assertions
    # target. Assigning the class would expose unbound mocks and make
    # assert_not_called on request_path meaningless.
    fake_rns_mod.Transport = _FakeTransport()

    def _new_identity(*args, **kwargs):
        # Identities carry a real 16-byte hash: the delivery destination hash
        # is full_hash(name_hash ‖ identity.hash)[:16] (Destination.py), so a
        # Mock attribute here would make the destination-hash math untestable
        # and hide a broken comparator.
        identity_obj = mock.Mock()
        identity_obj.hash = FAKE_IDENTITY_HASH
        identity_obj.get_public_key=mock.Mock(return_value=FAKE_PUBLIC_KEY)
        return identity_obj

    fake_rns_mod.Identity = mock.Mock(side_effect=_new_identity)
    fake_rns_mod.Identity.recall = mock.Mock(return_value=None)
    fake_rns_mod.Identity.from_file = mock.Mock(return_value=None)
    fake_rns_mod.hexrep = lambda data, delimit=True: (
        data.hex() if isinstance(data, bytes) else str(data)
    )

    fake_lxmf_mod = types.ModuleType("LXMF")
    fake_lxmf_mod.APP_NAME = "lxmf"
    # Renderer constants (real values from LXMF.py:99-102) so the transport's
    # FIELD_RENDERER stamping is exercised against the right numbers.
    fake_lxmf_mod.FIELD_RENDERER = 0x0F
    fake_lxmf_mod.RENDERER_PLAIN = 0x00
    fake_lxmf_mod.RENDERER_MARKDOWN = 0x02
    fake_lxmf_mod.LXMessage = _FakeLXMessage
    fake_lxmf_mod.LXMRouter = _FakeRouter

    monkeypatch.setattr(transport_module, "RNS", fake_rns_mod)
    monkeypatch.setattr(transport_module, "LXMF", fake_lxmf_mod)

    holder = FakeTransportHolder
    holder.started_with = None
    holder.exit_calls = 0
    singleton.clear()

    yield fake_rns_mod

    # identity re-calls for the send path tests:
    fake_rns_mod.Identity.recall = mock.Mock(return_value=None)


class TestStoragePathChannel:
    """A20: the storage_path argument must reach self.storage_path. Before the
    fix the constructor accepted it and dropped it, so every test that passed
    it was really writing to the default storage under the developer's HOME."""

    def test_storage_path_kwarg_reaches_the_attribute(self, scoped_env, tmp_path):
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage")
        )
        # Same helper as the fix, so normalization cannot mask a dropped value.
        assert t.storage_path == transport_module.expand_path(
            str(tmp_path / "storage")
        )

    def test_chain_order_extra_beats_kwarg_beats_env(self, scoped_env, monkeypatch, tmp_path):
        monkeypatch.setenv("RETICULUM_STORAGE_PATH", str(tmp_path / "from-env"))
        both = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "from-kwarg"),
            extra={"storage_path": str(tmp_path / "from-extra")},
        )
        assert both.storage_path == transport_module.expand_path(
            str(tmp_path / "from-extra")
        )
        kwarg_wins_over_env = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "from-kwarg")
        )
        assert kwarg_wins_over_env.storage_path == transport_module.expand_path(
            str(tmp_path / "from-kwarg")
        )

    def test_started_transport_creates_nothing_under_home(
        self, fake_rns, scoped_env, monkeypatch, tmp_path
    ):
        # The acceptance that makes the defect visible: with an isolated
        # storage path, start() must not touch HOME at all. Red before the
        # fix, where makedirs hits the default path expanded from HOME.
        fake_home = tmp_path / "home"
        fake_home.mkdir()
        monkeypatch.setenv("HOME", str(fake_home))
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage")
        )
        t.start()
        try:
            assert list(fake_home.iterdir()) == [], "start() wrote under $HOME"
        finally:
            t.stop()


class TestNamedArgumentChain:
    """Issue #8: display_name, announce_interval_min and rns_config_path
    were accepted and dropped — the same defect class A20 fixed for
    storage_path. Fold each into the chain: scoped env > extra > kwarg >
    default (the gateway contract resolves .env above config.yaml, so the
    reader keeps that precedence)."""

    def test_display_name_kwarg_reaches_the_attribute(self, scoped_env, monkeypatch):
        monkeypatch.delenv("RETICULUM_DISPLAY_NAME", raising=False)
        t = transport_module.ReticulumTransport(display_name="Radio Relay")
        assert t.display_name == "Radio Relay"

    def test_display_name_chain_env_beats_extra_beats_kwarg(
        self, scoped_env, monkeypatch
    ):
        monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "from-env")
        both = transport_module.ReticulumTransport(
            display_name="from-kwarg",
            extra={"display_name": "from-extra"},
        )
        assert both.display_name == "from-env"
        monkeypatch.delenv("RETICULUM_DISPLAY_NAME", raising=False)
        extra_beats_kwarg = transport_module.ReticulumTransport(
            display_name="from-kwarg", extra={"display_name": "from-extra"}
        )
        assert extra_beats_kwarg.display_name == "from-extra"
        kwarg_beats_default = transport_module.ReticulumTransport(
            display_name="from-kwarg"
        )
        assert kwarg_beats_default.display_name == "from-kwarg"
        assert transport_module.ReticulumTransport().display_name == ""

    def test_announce_interval_kwarg_reaches_and_orders_in_chain(
        self, scoped_env, monkeypatch
    ):
        monkeypatch.setenv("RETICULUM_ANNOUNCE_INTERVAL", "90")
        both = transport_module.ReticulumTransport(
            announce_interval_min=15, extra={"announce_interval": 30}
        )
        assert both.announce_interval_min == 90.0
        monkeypatch.delenv("RETICULUM_ANNOUNCE_INTERVAL", raising=False)
        extra_beats_kwarg = transport_module.ReticulumTransport(
            announce_interval_min=15, extra={"announce_interval": 30}
        )
        assert extra_beats_kwarg.announce_interval_min == 30.0
        kwarg_beats_default = transport_module.ReticulumTransport(
            announce_interval_min=15
        )
        assert kwarg_beats_default.announce_interval_min == 15.0
        assert (
            transport_module.ReticulumTransport().announce_interval_min
            == transport_module.DEFAULT_ANNOUNCE_INTERVAL_MIN
        )

    def test_announce_interval_kwarg_is_still_validated(self, scoped_env):
        # Folding the kwarg in must not bypass the startup validation that
        # rejects cadences below the floor — and the error must name the
        # argument the value actually came from, not the env var and not a
        # source-less generic label.
        with pytest.raises(ValueError, match="announce_interval_min"):
            transport_module.ReticulumTransport(announce_interval_min=0.5)

    def test_env_sourced_invalid_interval_names_the_env_var(
        self, scoped_env, monkeypatch
    ):
        monkeypatch.setenv("RETICULUM_ANNOUNCE_INTERVAL", "abc")
        with pytest.raises(ValueError, match="RETICULUM_ANNOUNCE_INTERVAL"):
            transport_module.ReticulumTransport()

    def test_explicit_none_display_name_falls_through_to_env(
        self, scoped_env, monkeypatch
    ):
        # None-defaulting means a passed None must not mask the env chain.
        monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "from-env")
        t = transport_module.ReticulumTransport(display_name=None)
        assert t.display_name == "from-env"

    def test_zero_interval_via_kwarg_stays_zero(self, scoped_env, monkeypatch):
        # 0 disables announces; a falsy-collapse refactor would silently
        # re-enable the 60-minute cadence on a receive-only node.
        monkeypatch.delenv("RETICULUM_ANNOUNCE_INTERVAL", raising=False)
        t = transport_module.ReticulumTransport(announce_interval_min=0)
        assert t.announce_interval_min == 0.0

    def test_rns_config_path_kwarg_reaches_and_orders_in_chain(
        self, scoped_env, monkeypatch, tmp_path
    ):
        monkeypatch.setenv(
            "RETICULUM_RNS_CONFIG_PATH", str(tmp_path / "from-env.conf")
        )
        both = transport_module.ReticulumTransport(
            rns_config_path=str(tmp_path / "from-kwarg.conf"),
            extra={"rns_config_path": str(tmp_path / "from-extra.conf")},
        )
        assert both.rns_config_path == str(tmp_path / "from-extra.conf")
        kwarg_beats_env = transport_module.ReticulumTransport(
            rns_config_path=str(tmp_path / "from-kwarg.conf")
        )
        assert kwarg_beats_env.rns_config_path == str(tmp_path / "from-kwarg.conf")
        monkeypatch.delenv("RETICULUM_RNS_CONFIG_PATH", raising=False)
        assert transport_module.ReticulumTransport().rns_config_path is None

    def test_require_shared_instance_policy_unchanged(self, scoped_env):
        # Operator policy, deliberately NOT in the env chain: the explicit
        # argument beats extra. Pinned so this fold cannot sweep it up.
        t = transport_module.ReticulumTransport(
            require_shared_instance=False,
            extra={"require_shared_instance": True},
        )
        assert t.require_shared_instance is False


class TestSendTo:
    def _started_transport(self, fake_rns, tmp_path):
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage")
        )
        t.start()
        return t

    def test_send_to_returns_false_when_not_started(self, fake_rns):
        t = transport_module.ReticulumTransport()
        assert t.send_to(FAKE_HASH, "hello") is False

    def test_send_to_unknown_identity_returns_false(self, fake_rns, tmp_path):
        fake_rns.Identity.recall.return_value = None
        t = self._started_transport(fake_rns, tmp_path)
        # Avoid the 8x1s identity-recall poll in the test.
        with mock.patch.object(transport_module, "time") as fake_time:
            fake_time.sleep = mock.Mock()
            assert t.send_to(FAKE_HASH, "hello") is False
        # No message was handed to the router.
        assert t.router.outbound == []

    def test_send_to_builds_message_and_hands_to_router(self, fake_rns, tmp_path):
        fake_identity = mock.Mock()
        fake_rns.Identity.recall.return_value = fake_identity
        t = self._started_transport(fake_rns, tmp_path)

        inbound = []
        outbound = []
        failed = []
        t.register_inbound_callback(
            lambda source, payload: inbound.append((source, payload))
        )
        t.register_outbound_callback(
            lambda payload, state: outbound.append((payload, state))
        )
        t.register_failed_callback(
            lambda payload, reason: failed.append((payload, reason))
        )

        assert t.send_to(FAKE_HASH, "hello mesh") is True
        router = t.router
        assert len(router.outbound) == 1
        msg = router.outbound[0]
        assert msg.content == "hello mesh"
        assert msg.include_ticket is True
        assert callable(msg.delivery_callback)
        assert callable(msg.failed_callback)

        # Outbound replies must declare the markdown renderer so NomadNet /
        # Columba / MeshChat format the text instead of showing markup raw.
        assert msg.fields.get(0x0F) == 0x02

        # The per-message callback reports OUR OWN message's fate, so it must
        # land in the outbound slot. Routing it to the inbound handler is the
        # defect that echoed every reply back in as peer traffic.
        msg.state = _FakeLXMessage.DELIVERED
        msg.delivery_callback(msg)
        assert outbound == [("hello mesh", _FakeLXMessage.DELIVERED)]
        assert inbound == [], (
            "an outgoing message must never reach the inbound slot; that is "
            "the echo defect (2026-09-25 findings)"
        )

        # A genuine inbound message arrives on the ROUTER callback instead.
        class _FakeInbound:
            source_hash = bytes.fromhex(FAKE_HASH2)
            signature_validated = True

            def content_as_string(self):
                return "ping"

        t._on_router_delivery(_FakeInbound())
        assert inbound == [(FAKE_HASH2, "ping")]
        assert len(outbound) == 1, "inbound must not add an outbound outcome"

        msg.failed_callback(mock.Mock(state=3, content=b"hello mesh"))
        assert len(failed) == 1
        payload, reason = failed[0]
        assert payload == "hello mesh"
        assert isinstance(reason, str)

    def test_multipart_part_declares_plain_renderer(self, fake_rns, tmp_path):
        """A chunk carrying a ``[pN i/N]`` part label must declare RENDERER_PLAIN.

        NomadNet only parses the part labels on plain-renderer messages, and a
        fence broken by the label or split across parts cannot render as
        markdown — declaring MARKDOWN there turns code into mangled headings
        (greptile P2 on PR #38)."""
        fake_rns.Identity.recall.return_value = mock.Mock()
        t = self._started_transport(fake_rns, tmp_path)

        part = "[p1 1/2] some split content\nwith a ``` fence"
        assert t.send_to(FAKE_HASH, part) is True
        msg = t.router.outbound[0]
        assert msg.fields.get(0x0F) == 0x00

    def test_unlabeled_text_that_mentions_a_tag_stays_markdown(self, fake_rns, tmp_path):
        """Only the actual prefix demotes: text merely containing [p1 1/2] is
        still a whole reply and keeps the markdown declaration."""
        fake_rns.Identity.recall.return_value = mock.Mock()
        t = self._started_transport(fake_rns, tmp_path)

        payload = "see the note about [p1 1/2] formatting"
        assert t.send_to(FAKE_HASH, payload) is True
        msg = t.router.outbound[0]
        assert msg.fields.get(0x0F) == 0x02

    def test_send_to_malformed_hash_returns_false(self, fake_rns, tmp_path):
        t = self._started_transport(fake_rns, tmp_path)
        assert t.send_to("xyz", "nope") is False
        assert t.send_to("", "nope") is False

    def test_send_to_exception_returns_false(self, fake_rns, tmp_path):
        """A raising dispatch is reported as a failed send, not an exception.

        handle_outbound is the real entry point (LXMF has no
        message_for_destination), so that is the seam to break.
        """
        fake_rns.Identity.recall.return_value = mock.Mock()
        t = self._started_transport(fake_rns, tmp_path)
        t.router.handle_outbound = mock.Mock(side_effect=RuntimeError("boom"))
        assert t.send_to(FAKE_HASH, "hello") is False


# ── Path-aware method selection ───────────────────────────────────────────
# A reply to an offline phone has no path. DIRECT cancels in about a second
# (MAX_PATHLESS_TRIES = 1), so a reply must go via a propagation node when one
# is configured, and must be reported as FAILED when it does not leave. Before
# this, send_to returned True for a message the router had cancelled, so every
# dropped reply looked delivered.


class TestPathAwareSend:
    def _started_transport(self, fake_rns, tmp_path, extra=None):
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"), extra=extra or {}
        )
        t.start()
        return t

    def test_warm_path_sends_direct(self, fake_rns, tmp_path):
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = True
        fake_rns.Transport.hops_to.return_value = 2
        t = self._started_transport(fake_rns, tmp_path)
        assert t.send_to(FAKE_HASH, "hello") is True
        assert t.router.outbound[0].desired_method == _FakeLXMessage.DIRECT
        # A warm path must not pay the path-request wait.
        fake_rns.Transport.request_path.assert_not_called()

    def test_over_budget_body_stays_whole_and_marked(self, fake_rns, tmp_path):
        """One over-budget body, one outbound message, RENDERER_MARKDOWN
        stamp intact and no part label: LXMF sequences it as a link resource
        and the peer's router reassembles it whole. The stamp is the product
        claim; desired_method is LXMF's business (LXMessage rewrites it)."""
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = True
        fake_rns.Transport.hops_to.return_value = 2
        t = self._started_transport(fake_rns, tmp_path)
        assert t.send_to(FAKE_HASH, "x" * 400) is True  # budget is 368 bytes
        msg = t.router.outbound[0]
        assert msg.fields.get(0x0F) == 0x02  # FIELD_RENDERER: MARKDOWN
        assert msg.content == "x" * 400  # one whole body, no part label

    def test_cold_path_is_requested_before_giving_up(self, fake_rns, tmp_path):
        """DIRECT does not request paths; we must, or it cancels instantly."""
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = False
        t = self._started_transport(fake_rns, tmp_path)
        t.PATH_WAIT_SECONDS = 0.0
        t.send_to(FAKE_HASH, "hello")
        fake_rns.Transport.request_path.assert_called()

    def test_cold_path_re_requests_on_the_routers_cadence(
        self, fake_rns, tmp_path, monkeypatch
    ):
        """One PATH_REQUEST can be lost on LoRa; the probe keeps asking up
        to five times, matching LXMRouter's five-attempt delivery cycle,
        instead of giving up on a single request."""

        class FakeClock:
            def __init__(self):
                self.now = 0.0

            def time(self):
                return self.now

            def sleep(self, seconds):
                self.now += seconds

        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = False
        t = self._started_transport(fake_rns, tmp_path)
        # A destination we have delivered to before: full five-request
        # budget (the proven-delivery gate is its own test below).
        t._delivery_proven.add(bytes.fromhex(FAKE_HASH))
        t.PATH_WAIT_SECONDS = 55.0
        t.PATH_POLL_SECONDS = 0.5
        t.PATH_REREQUEST_SECONDS = 10.0
        clock = FakeClock()
        monkeypatch.setattr(
            transport_module.ReticulumTransport, "TIME_SOURCE", clock
        )
        request_times = []
        fake_rns.Transport.request_path.side_effect = (
            lambda _h: request_times.append(clock.now)
        )
        t.send_to(FAKE_HASH, "hello")
        # Spacing is part of the contract: a tighter interval would burn
        # the same mesh airtime the window exists to space out.
        assert request_times == [0.0, 10.0, 20.0, 30.0, 40.0]

    def test_path_appearing_mid_window_stops_the_re_requests(
        self, fake_rns, tmp_path, monkeypatch
    ):
        """A late PATH_REPLY still wins: the probe returns DIRECT, and no
        further requests fire once the path exists."""

        class FakeClock:
            def __init__(self):
                self.now = 0.0

            def time(self):
                return self.now

            def sleep(self, seconds):
                self.now += seconds

        fake_rns.Identity.recall.return_value = mock.Mock()
        answers = {"n": 0}

        def has_path(_hash):
            answers["n"] += 1
            # False for the initial probe plus ~12s of polls, then True.
            return answers["n"] > 26

        fake_rns.Transport.has_path.side_effect = has_path
        fake_rns.Transport.hops_to.return_value = 3
        t = self._started_transport(fake_rns, tmp_path)
        t._delivery_proven.add(bytes.fromhex(FAKE_HASH))  # proven peer
        t.PATH_WAIT_SECONDS = 55.0
        t.PATH_POLL_SECONDS = 0.5
        t.PATH_REREQUEST_SECONDS = 10.0
        clock = FakeClock()
        monkeypatch.setattr(
            transport_module.ReticulumTransport, "TIME_SOURCE", clock
        )
        request_times = []
        fake_rns.Transport.request_path.side_effect = (
            lambda _h: request_times.append(clock.now)
        )
        assert t.send_to(FAKE_HASH, "hello") is True
        assert t.router.outbound[0].desired_method == _FakeLXMessage.DIRECT
        # Path appeared around t=13s: only the t=0 and t=10 requests flew.
        assert request_times == [0.0, 10.0]

    def test_never_delivered_destination_gets_one_request_not_five(
        self, fake_rns, tmp_path, monkeypatch
    ):
        """Path-request floods are budgeted by proven delivery, not by
        announces: a rotating-identity stranger can mint an announce, but
        cannot mint having received our traffic, so it gets a single
        request even with a full window open."""

        class FakeClock:
            def __init__(self):
                self.now = 0.0

            def time(self):
                return self.now

            def sleep(self, seconds):
                self.now += seconds

        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = False
        t = self._started_transport(fake_rns, tmp_path)
        t.PATH_WAIT_SECONDS = 55.0
        t.PATH_POLL_SECONDS = 0.5
        t.PATH_REREQUEST_SECONDS = 10.0
        monkeypatch.setattr(
            transport_module.ReticulumTransport, "TIME_SOURCE", FakeClock()
        )
        t.send_to(FAKE_HASH, "hello")
        assert fake_rns.Transport.request_path.call_count == 1

    def test_abort_probes_ends_the_wait(self, fake_rns, tmp_path, monkeypatch):
        """Teardown calls abort_probes() before waiting for sends to quiesce;
        an in-flight probe must exit inside its poll interval, not sit out
        the window and stall executor shutdown."""

        class FakeClock:
            def __init__(self):
                self.now = 0.0

            def time(self):
                return self.now

            def sleep(self, seconds):
                self.now += seconds

        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = False
        t = self._started_transport(fake_rns, tmp_path)
        t._delivery_proven.add(bytes.fromhex(FAKE_HASH))  # full budget armed
        t.PATH_WAIT_SECONDS = 55.0
        t.PATH_POLL_SECONDS = 0.5
        t.PATH_REREQUEST_SECONDS = 10.0

        class AbortingClock(FakeClock):
            """Disconnect lands at t=20 — exactly a re-request tick. An
            abort arriving inside a poll step must not still buy one more
            broadcast, which is what the stop-flag re-check after the
            sleep pins down."""

            def sleep(self, seconds):
                super().sleep(seconds)
                if self.now >= 20.0:
                    t.abort_probes()

        clock = AbortingClock()
        monkeypatch.setattr(
            transport_module.ReticulumTransport, "TIME_SOURCE", clock
        )
        request_times = []
        fake_rns.Transport.request_path.side_effect = (
            lambda _h: request_times.append(clock.now)
        )
        t.send_to(FAKE_HASH, "hello")
        # Requests at t=0 and t=10; the abort at t=20 lands during the
        # sleep before the third request would fire, and the post-sleep
        # check ends the probe there. Without that check, request_times
        # would carry a third broadcast at t=20.
        assert request_times == [0.0, 10.0]
        assert 20.0 <= clock.now < 21.0

    def test_aborted_transport_requests_nothing(self, fake_rns, tmp_path):
        """A probe that starts after teardown began must not touch the wire."""
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = False
        t = self._started_transport(fake_rns, tmp_path)
        t.abort_probes()
        t.send_to(FAKE_HASH, "hello")
        fake_rns.Transport.request_path.assert_not_called()

    def test_start_after_stop_re_arms_the_probe(self, fake_rns, tmp_path):
        """stop() arms the probe-abort flag; start() after stop() is a
        supported sequence and must clear it, or every later cold send
        silently skips its path request and wait."""
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = False
        t = self._started_transport(fake_rns, tmp_path)
        t.stop()
        t.start()
        t.PATH_WAIT_SECONDS = 0.0
        t.send_to(FAKE_HASH, "hello")
        fake_rns.Transport.request_path.assert_called()

    def test_no_path_with_node_sends_propagated(self, fake_rns, tmp_path):
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = False
        t = self._started_transport(fake_rns, tmp_path)
        t.router.outbound_propagation_node = bytes.fromhex("ab" * 16)
        t.PATH_WAIT_SECONDS = 0.0
        assert t.send_to(FAKE_HASH, "hello") is True
        assert t.router.outbound[0].desired_method == _FakeLXMessage.PROPAGATED

    def test_no_path_and_no_node_sends_direct_and_warns(self, fake_rns, tmp_path, caplog):
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = False
        t = self._started_transport(fake_rns, tmp_path)
        t.router.outbound_propagation_node = None
        t.PATH_WAIT_SECONDS = 0.0
        t.send_to(FAKE_HASH, "hello")
        assert t.router.outbound[0].desired_method == _FakeLXMessage.DIRECT

    def test_propagation_off_never_propagates(self, fake_rns, tmp_path):
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = False
        t = self._started_transport(
            fake_rns, tmp_path, extra={"propagation_node": "off"}
        )
        t.router.outbound_propagation_node = bytes.fromhex("ab" * 16)
        t.PATH_WAIT_SECONDS = 0.0
        t.send_to(FAKE_HASH, "hello")
        assert t.router.outbound[0].desired_method == _FakeLXMessage.DIRECT

    def test_cancelled_message_reports_false(self, fake_rns, tmp_path):
        """The whole point: a cancelled reply must not look delivered."""
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = True
        fake_rns.Transport.hops_to.return_value = 2
        t = self._started_transport(fake_rns, tmp_path)

        def cancel(lxm):
            t.router.outbound.append(lxm)
            lxm.state = _FakeLXMessage.CANCELLED

        t.router.handle_outbound = mock.Mock(side_effect=cancel)
        assert t.send_to(FAKE_HASH, "hello") is False

    def test_failed_message_reports_false(self, fake_rns, tmp_path):
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = True
        t = self._started_transport(fake_rns, tmp_path)

        def fail(lxm):
            t.router.outbound.append(lxm)
            lxm.state = _FakeLXMessage.FAILED

        t.router.handle_outbound = mock.Mock(side_effect=fail)
        assert t.send_to(FAKE_HASH, "hello") is False

    def test_propagated_sent_state_counts_as_success(self, fake_rns, tmp_path):
        """SENT is terminal success: a propagation node accepted the message."""
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = True
        t = self._started_transport(fake_rns, tmp_path)

        def sent(lxm):
            t.router.outbound.append(lxm)
            lxm.state = _FakeLXMessage.SENT

        t.router.handle_outbound = mock.Mock(side_effect=sent)
        assert t.send_to(FAKE_HASH, "hello") is True

    def test_delivered_send_makes_the_destination_proven(
        self, fake_rns, tmp_path, monkeypatch
    ):
        """Budget wiring: a terminal DELIVERED marks the destination
        proven — proven delivery, not announces, is what later unlocks the
        full re-request cycle. SENT must not: for a propagated message it
        only means a relay accepted it, which the peer controls."""

        class HashedDestination(_FakeDestination):
            def __init__(self, *args):
                super().__init__(*args)
                self.hash = bytes.fromhex(FAKE_HASH)

        monkeypatch.setattr(fake_rns, "Destination", HashedDestination)
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = True
        t = self._started_transport(fake_rns, tmp_path)

        def delivered(lxm):
            t.router.outbound.append(lxm)
            lxm.state = _FakeLXMessage.DELIVERED

        t.router.handle_outbound = mock.Mock(side_effect=delivered)
        assert t.send_to(FAKE_HASH, "hello") is True
        assert bytes.fromhex(FAKE_HASH) in t._delivery_proven

    def test_sent_alone_does_not_make_the_destination_proven(
        self, fake_rns, tmp_path, monkeypatch
    ):
        """A propagated send the relay accepted but the peer never got
        (SENT) is delivery success yet must not mint the proven flag —
        otherwise a stranger running the relay mints the five-request
        budget for free (Greptile round 3 on PR #10)."""

        class HashedDestination(_FakeDestination):
            def __init__(self, *args):
                super().__init__(*args)
                self.hash = bytes.fromhex(FAKE_HASH)

        monkeypatch.setattr(fake_rns, "Destination", HashedDestination)
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = True
        t = self._started_transport(fake_rns, tmp_path)

        def sent(lxm):
            t.router.outbound.append(lxm)
            lxm.state = _FakeLXMessage.SENT

        t.router.handle_outbound = mock.Mock(side_effect=sent)
        assert t.send_to(FAKE_HASH, "hello") is True
        assert bytes.fromhex(FAKE_HASH) not in t._delivery_proven

    def test_rejection_note_proven_false_delivers_without_proven(
        self, fake_rns, tmp_path, monkeypatch
    ):
        """note_proven=False (the rejection reply path) must deliver cleanly
        yet leave the destination unproven — a denied peer receiving its
        rejection cannot buy the full probe budget with it (Greptile
        round 4 on PR #10)."""

        class HashedDestination(_FakeDestination):
            def __init__(self, *args):
                super().__init__(*args)
                self.hash = bytes.fromhex(FAKE_HASH)

        monkeypatch.setattr(fake_rns, "Destination", HashedDestination)
        fake_rns.Identity.recall.return_value = mock.Mock()
        fake_rns.Transport.has_path.return_value = True
        t = self._started_transport(fake_rns, tmp_path)

        def delivered(lxm):
            t.router.outbound.append(lxm)
            lxm.state = _FakeLXMessage.DELIVERED

        t.router.handle_outbound = mock.Mock(side_effect=delivered)
        assert t.send_to(FAKE_HASH, "denied", note_proven=False) is True
        assert bytes.fromhex(FAKE_HASH) not in t._delivery_proven

    def test_no_identity_and_no_path_returns_false(self, fake_rns, tmp_path):
        fake_rns.Identity.recall.return_value = None
        fake_rns.Transport.has_path.return_value = False
        t = self._started_transport(fake_rns, tmp_path)
        t.PATH_WAIT_SECONDS = 0.0
        assert t.send_to(FAKE_HASH, "hello") is False
        assert t.router.outbound == []


# ── Propagation policy ────────────────────────────────────────────────────


class TestPropagationPolicy:
    def _started_transport(self, fake_rns, tmp_path, extra=None):
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"), extra=extra or {}
        )
        t.start()
        return t

    def test_pinned_node_is_set_on_the_router(self, fake_rns, tmp_path):
        node = "0badc0de0badc0de0badc0de0badc0de"
        t = self._started_transport(fake_rns, tmp_path, extra={"propagation_node": node})
        assert t.router.outbound_propagation_node == bytes.fromhex(node)
        assert t.propagation_mode == "pinned"

    def test_off_disables_autopeer(self, fake_rns, tmp_path):
        t = self._started_transport(fake_rns, tmp_path, extra={"propagation_node": "off"})
        assert t.router.autopeer is False
        assert t.router.outbound_propagation_node is None

    def test_auto_leaves_autopeer_alone(self, fake_rns, tmp_path):
        t = self._started_transport(fake_rns, tmp_path, extra={"propagation_node": "auto"})
        assert t.router.autopeer is True
        assert t.router.outbound_propagation_node is None

    def test_unset_defaults_to_auto(self, fake_rns, tmp_path, monkeypatch):
        # Isolate the env: a real machine running the bridge has this set in
        # .env, and a config reader that falls through to the live environment
        # would flip this test's answer without any code change.
        monkeypatch.delenv("RETICULUM_PROPAGATION_NODE", raising=False)
        t = self._started_transport(fake_rns, tmp_path)
        assert t.propagation_mode == "auto"

    @pytest.mark.parametrize(
        "bad",
        [
            "not-a-hash",
            "0badc0de0badc0de0badc0de0badc0d",  # one char short
            "gggggggggggggggggggggggggggggggg",  # right length, not hex
            "yes",
        ],
    )
    def test_invalid_value_fails_loudly(self, bad):
        """A typo must not silently change delivery policy."""
        with pytest.raises(ValueError):
            transport_module.validate_propagation_node(bad)

    def test_hash_is_case_insensitive(self):
        mode, h = transport_module.validate_propagation_node("0BADC0DE0BADC0DE0BADC0DE0BADC0DE")
        assert mode == "pinned"
        assert h == "0badc0de0badc0de0badc0de0badc0de"


# ── start/stop lifecycle with stubs ───────────────────────────────────


class TestFakeFidelity:
    """A23 row 3: the fakes carry the pinned RNS 1.6.2 shapes.

    These assert the *fakes*, not the adapter. A fake that is easier to drive
    than the library (a reentrant lock, "/"-joined names, a constructor that
    leaves the daemon unstarted) lets every lifecycle test pass against a
    shape the pinned install never produces.
    """

    def test_destinations_lock_is_not_reentrant(self):
        fake = _FakeTransport()
        # RNS Transport.py:288 is `destinations_lock = Lock()`; a reentrant
        # lock would let a deregistration moved inside the block pass here and
        # deadlock in RNS.
        assert type(fake.destinations_lock) is type(threading.Lock())
        assert not isinstance(fake.destinations_lock, type(threading.RLock()))

    def test_expand_name_joins_with_dots(self):
        assert (
            _FakeDestination.expand_name(None, "lxmf", "delivery")
            == "lxmf.delivery"
        )
        assert (
            _FakeDestination.expand_name(None, "lxmf", "delivery", "path")
            == "lxmf.delivery.path"
        )

    def test_expand_name_rejects_a_dot_in_the_app_name(self):
        with pytest.raises(ValueError, match="app names"):
            _FakeDestination.expand_name(None, "lx.mf", "delivery")

    def test_expand_name_rejects_a_dot_in_an_aspect(self):
        with pytest.raises(ValueError, match="aspects"):
            _FakeDestination.expand_name(None, "lxmf", "del.ivery")

    def test_reticulum_constructor_starts_the_transport(self, fake_rns):
        # RNS 1.6.2 Reticulum.py calls RNS.Transport.start(self) inside the
        # constructor, unconditionally — including for a shared-instance
        # client. The fake must produce that shape, not leave owner unset for
        # a test to pre-set.
        instance = fake_rns.Reticulum()
        assert fake_rns.Transport.start_calls == 1
        assert fake_rns.Transport.owner is instance
        assert fake_rns.Transport.ready is True


class TestLifecycle:
    def _make(self, tmp_path):
        return transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage")
        )

    def test_start_is_idempotent(self, fake_rns, tmp_path):
        holder = FakeTransportHolder
        t = self._make(tmp_path)
        t.start()
        assert holder.started_with is not None
        first = holder.started_with
        t.start()  # second start: no-op
        assert holder.started_with is first
        assert t.is_running is True

    def test_start_after_stop_rebuilds_lxmf_but_reuses_rns(self, fake_rns, tmp_path):
        holder = FakeTransportHolder
        t = self._make(tmp_path)
        t.start()
        first_router = t.router
        first_ret = holder.started_with
        first_destination = t.destination
        t.stop()
        assert t.is_running is False
        # stop() must NOT fire the transport exit handler on an embedded
        # host: that kills the in-process daemon for good (RNS never re-arms
        # Transport._should_run), and the next connect would report
        # "connected" over a stack with no jobloop or inbound workers. RNS
        # registers its own exit handler with atexit for persistence.
        assert holder.exit_calls == 0
        assert fake_rns.Transport.owner is first_ret  # daemon still owned
        assert first_destination not in fake_rns.Transport.destinations
        t.start()
        assert t.is_running is True
        # RNS cannot be re-constructed in-process (strict singleton; even
        # RNS.exit() hard-exits the process), so the restart reuses the live
        # instance but rebuilds the LXMF layer from a clean slate.
        assert holder.started_with is first_ret
        assert t.router is not first_router
        # The rebuilt destination is the same hash and is registered again —
        # without the deregistration above this would be a KeyError.
        assert t.destination.hash == first_destination.hash
        assert t.destination in fake_rns.Transport.destinations

    def test_start_reuses_an_already_running_rns_instance(self, fake_rns, tmp_path):
        # A connect that failed after RNS init (e.g. the LXMF router died on
        # a corrupt ratchet) leaves the singleton running; a reconnect must
        # not dead-end on the constructor's "already running" guard.
        t = self._make(tmp_path)
        preexisting = mock.Mock(
            is_shared_instance=True,
            is_connected_to_shared_instance=False,
            is_standalone_instance=False,
            internal_identity=mock.Mock(return_value=None),
        )
        fake_rns.Reticulum.get_instance = lambda: preexisting
        t.start()
        assert t.reticulum is preexisting
        assert fake_rns.Reticulum.call_count == 0  # never re-constructed
        assert t.is_running is True

    def test_stop_without_start_is_safe(self, fake_rns, tmp_path):
        holder = FakeTransportHolder
        t = self._make(tmp_path)
        t.stop()
        assert holder.exit_calls == 0
        assert t.is_running is False

    def test_double_stop_is_safe(self, fake_rns, tmp_path):
        holder = FakeTransportHolder
        t = self._make(tmp_path)
        t.start()
        t.stop()
        t.stop()
        assert holder.exit_calls == 0  # stop() never fires the exit handler

    def test_constructor_started_transport_is_not_started_again(
        self, fake_rns, tmp_path
    ):
        # RNS >= 1.6 runs Transport.start(self) inside RNS.Reticulum()'s
        # constructor, which sets Transport.owner and Transport.ready.
        # Calling start() a second time re-creates the daemon's internal
        # path/tunnel destinations and raises KeyError('Attempt to register
        # an already registered destination.') — the symptom that killed
        # embedded (no shared rnsd) deployments on first connect. The
        # constructor's start happens BEFORE ours; model that real sequence.
        t = self._make(tmp_path)
        constructor_instance = mock.Mock(
            is_shared_instance=True,
            is_connected_to_shared_instance=False,
            is_standalone_instance=False,
            internal_identity=mock.Mock(return_value=None),
        )
        fake_rns.Reticulum.get_instance = lambda: constructor_instance
        fake_rns.Transport.start(constructor_instance)  # the constructor did it
        starts_before = fake_rns.Transport.start_calls
        t.start()
        assert fake_rns.Transport.start_calls == starts_before  # not restarted
        assert t.reticulum is constructor_instance
        assert t.is_running is True

    def test_unstarted_transport_is_started(self, fake_rns, tmp_path):
        # Defensive branch: no released RNS leaves the daemon unstarted after
        # Reticulum.__init__ (0.9.x through 1.6.2 all call Transport.start
        # there), so this shape is built explicitly to cover a future RNS
        # that moves that call out of the constructor. start() must bring the
        # transport up and only report running once it is ready.
        def older_reticulum(**kwargs):
            return mock.Mock(
                is_shared_instance=True,
                is_connected_to_shared_instance=False,
                is_standalone_instance=False,
                internal_identity=mock.Mock(return_value=None),
            )

        fake_rns.Reticulum = mock.Mock(side_effect=older_reticulum)
        fake_rns.Reticulum.get_instance = lambda: None
        t = self._make(tmp_path)
        t.start()
        assert fake_rns.Transport.start_calls == 1
        assert fake_rns.Transport.owner is t.reticulum
        assert fake_rns.Transport.ready is True
        assert t.is_running is True

    def test_transport_owned_by_another_instance_is_refused(
        self, fake_rns, tmp_path
    ):
        # Transport.start() is not idempotent — it re-creates control
        # destinations against the live registry. Starting it on a foreign
        # owner would re-run the exact KeyError this guard exists to
        # prevent, so start() must refuse instead of guessing.
        t = self._make(tmp_path)
        instance = mock.Mock(
            is_shared_instance=True,
            is_connected_to_shared_instance=False,
            is_standalone_instance=False,
            internal_identity=mock.Mock(return_value=None),
        )
        fake_rns.Reticulum.get_instance = lambda: instance
        fake_rns.Transport.owner = mock.Mock()  # somebody else started it
        fake_rns.Transport.ready = True
        with pytest.raises(RuntimeError, match="owned by another instance"):
            t.start()
        assert fake_rns.Transport.start_calls == 0

    def test_half_started_transport_is_reported_not_hidden(
        self, fake_rns, tmp_path
    ):
        # owner set but ready never flipped: an earlier start died partway.
        # RNS has no re-arm path, so skipping start and reporting
        # "connected" would hand the gateway a stack with no jobloop and no
        # inbound workers — the silent zombie. Refuse loudly instead.
        t = self._make(tmp_path)
        instance = mock.Mock(
            is_shared_instance=True,
            is_connected_to_shared_instance=False,
            is_standalone_instance=False,
            internal_identity=mock.Mock(return_value=None),
        )
        fake_rns.Reticulum.get_instance = lambda: instance
        fake_rns.Transport.owner = instance
        fake_rns.Transport.ready = False
        with pytest.raises(RuntimeError, match="not ready"):
            t.start()

    def test_stale_delivery_destination_from_a_crashed_attempt_is_swept(
        self, fake_rns, tmp_path
    ):
        # A connect that died after register_delivery_identity leaves the
        # destination registered on the process-wide transport. The next
        # start() must deregister it before re-registering, or
        # register_delivery_identity raises KeyError and the reconnect loop
        # never recovers. The fake raises on a duplicate hash (like RNS), so
        # a green start() here proves the sweep matched the real destination
        # hash — Destination.hash(identity, "lxmf", "delivery") — and not a
        # truncation of full_hash(public_key), which can never match.
        t = self._make(tmp_path)
        t.start()
        stale = t.destination
        assert stale in fake_rns.Transport.destinations

        # Simulate the crashed attempt: its lock/claim is gone with the dead
        # process, but the registered destination survives on the live RNS
        # singleton. A fresh transport on the same storage must then reacquire
        # the path, sweep the stale destination, and rebuild the same identity.
        t._release_identity_lock()
        rebuilt = self._make(tmp_path)
        rebuilt.start()
        assert stale not in fake_rns.Transport.destinations
        assert rebuilt.is_running is True
        assert rebuilt.destination.hash == stale.hash
        assert rebuilt.destination in fake_rns.Transport.destinations

    def test_start_after_an_exit_handler_ran_is_refused(self, fake_rns, tmp_path):
        # RNS.Transport.exit_handler() (Transport.py:4978-4984) sets
        # _should_run False, and nothing in RNS ever sets it back. It leaves
        # owner and ready set, so a later start() passes both pre-existing
        # guards and reports "connected" over a stack whose loops are dead.
        # The remedy is a process restart, and the message must say so.
        t = self._make(tmp_path)
        fake_rns.Transport.exit_handler()
        with pytest.raises(RuntimeError, match="restart the gateway"):
            t.start()
        assert t.is_running is False

    def test_start_after_an_exit_handler_on_a_started_transport_is_refused(
        self, fake_rns, tmp_path
    ):
        # The gate has to fire on a repeat start too: the adapter is still
        # _started, so the idempotent early return would otherwise answer
        # "already started" over dead loops.
        t = self._make(tmp_path)
        t.start()
        assert t.is_running is True
        fake_rns.Transport.exit_handler()
        with pytest.raises(RuntimeError, match="restart the gateway"):
            t.start()

    def test_shared_instance_stop_leaves_the_daemon_alone(self, fake_rns, tmp_path):
        # The desktop deployment shape: a client attached to a shared rnsd.
        # stop() may deregister our own delivery destination and nothing else —
        # it must never fire the exit handler (which would kill this process's
        # transport loops for good) and must leave owner/ready untouched.
        shared = mock.Mock(
            is_shared_instance=True,
            is_connected_to_shared_instance=True,
            is_standalone_instance=False,
            internal_identity=mock.Mock(return_value=None),
        )
        fake_rns.Reticulum.get_instance = lambda: shared
        # RNS 1.6.2 runs Transport.start(self) inside Reticulum.__init__ even
        # for a shared-instance client, so the local transport is already
        # owned and ready before the adapter starts.
        fake_rns.Transport.start(shared)
        owner_before = fake_rns.Transport.owner
        foreign = mock.Mock(hash=b"\x99" * 16)
        fake_rns.Transport.destinations.append(foreign)

        t = self._make(tmp_path)
        t.start()
        own = t.destination
        assert own in fake_rns.Transport.destinations

        t.stop()
        assert fake_rns.Transport.exit_calls == 0
        assert own not in fake_rns.Transport.destinations
        assert foreign in fake_rns.Transport.destinations
        assert fake_rns.Transport.owner is owner_before
        assert fake_rns.Transport.ready is True

        t.start()
        assert t.is_running is True
        assert t.destination in fake_rns.Transport.destinations
        assert fake_rns.Transport.start_calls == 1  # daemon never restarted
        assert fake_rns.Transport.owner is owner_before
        assert fake_rns.Transport.exit_calls == 0

    def test_stale_destination_warning_names_the_storage_path(
        self, fake_rns, tmp_path, caplog
    ):
        # On a multi-profile host every profile's sweep lands in one gateway
        # log; without the storage path the swept registration cannot be
        # attributed to a profile.
        first = self._make(tmp_path)
        first.start()
        # A crashed adapter's lock is gone; release the claim the way process
        # death would, leaving the stale destination registered for the sweep.
        first._release_identity_lock()
        rebuilt = self._make(tmp_path)
        with caplog.at_level(logging.WARNING):
            rebuilt.start()
        swept = [
            record
            for record in caplog.records
            if "Deregistering stale delivery destination"
            in record.getMessage()
        ]
        assert len(swept) == 1
        assert str(rebuilt.storage_path) in swept[0].getMessage()


# ── Corrupt ratchet quarantine ────────────────────────────────────────


class TestRatchetQuarantine:
    def _make(self, tmp_path):
        # Exercises the extra channel for the storage path; the kwarg
        # channel is pinned in TestStoragePathChannel.
        return transport_module.ReticulumTransport(
            extra={"storage_path": str(tmp_path / "storage")}
        )

    def test_zero_byte_ratchets_are_moved_aside_at_start(self, fake_rns, tmp_path):
        ratchet_dir = tmp_path / "storage" / "lxmf" / "ratchets"
        ratchet_dir.mkdir(parents=True)
        bad_name = "0" * 32            # placeholder peer hash (PII rule)
        good_name = "1" * 32
        bad = ratchet_dir / f"{bad_name}.ratchets"
        bad.write_bytes(b"")           # the unclean-shutdown artifact
        good = ratchet_dir / f"{good_name}.ratchets"
        good.write_bytes(b"valid ratchet bytes")
        t = self._make(tmp_path)
        t.start()
        leftovers = sorted(p.name for p in ratchet_dir.iterdir())
        assert bad_name + ".ratchets" not in leftovers
        assert any(
            name.startswith(bad_name + ".ratchets.corrupt-")
            for name in leftovers
        )
        assert f"{good_name}.ratchets" in leftovers
        assert good.read_bytes() == b"valid ratchet bytes"
        assert t.is_running is True

    def test_missing_ratchet_dir_is_not_an_error(self, fake_rns, tmp_path):
        t = self._make(tmp_path)
        t.start()
        assert t.is_running is True


# ── Display name runtime change ───────────────────────────────────────


class TestDisplayName:
    def _stub_env(self, monkeypatch):
        # Same isolation the construction tests use: read through the real
        # reader but pin the env empty, so an operator who has configured
        # RETICULUM_DISPLAY_NAME on their machine does not change the verdict.
        def fake_get(name, default=None, **kwargs):
            val = os.environ.get(name)
            return default if val is None else val
        monkeypatch.setattr(transport_module, "_get_scoped_secret", fake_get)
        for var in ("RETICULUM_DISPLAY_NAME",):
            monkeypatch.delenv(var, raising=False)

    def test_set_display_name_mutates_dest_and_announces(self, fake_rns, tmp_path, monkeypatch):
        self._stub_env(monkeypatch)
        t = self._make_tested(fake_rns, tmp_path)
        assert t.display_name == "Start Name"
        # Before the rename the announce fired once (the startup announce).
        before = t.destination.announce_count
        t.set_display_name("Mesh Hermes")
        assert t.display_name == "Mesh Hermes"
        # The destination's display_name (which LXMF's get_announce_app_data
        # reads to build the versioned blob) is updated, NOT a bare UTF-8
        # default_app_data override.
        assert t.destination.display_name == "Mesh Hermes"
        # And a one-off announce fires so peers see the new name immediately.
        assert t.destination.announced is not None
        assert t.destination.announce_count == before + 1
        assert t.destination.announced_display_name == "Mesh Hermes"

    def test_set_display_name_before_start_only_updates_state(self, tmp_path):
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage")
        )
        t.set_display_name("Early Name")
        assert t.display_name == "Early Name"
        assert t._announce_timer is None
        assert t._announce_timer_interval is None
        assert t.destination is None

    def test_announce_unfit_names_are_rejected_at_construction(self):
        """A display name is msgpacked into every announce and interpolated
        into log lines; newlines forge log output and an unbounded name
        buys open-ended airtime. Both must raise at startup, not surface
        mid-announce."""
        with pytest.raises(ValueError, match="control characters"):
            transport_module.ReticulumTransport(
                extra={"display_name": "Hermes\n[INFO] forged log line"}
            )
        with pytest.raises(ValueError, match="UTF-8 bytes"):
            transport_module.ReticulumTransport(
                extra={"display_name": "x" * 65}
            )

    def test_control_rejects_the_w3c_not_the_ascii_set(self):
        """The ASCII-only check left every other C0/C1 control open: C1
        (0x85 is a *newline class* in W3C space stripping), U+2028/9 line
        and paragraph separators (forge log lines and are raw-valid in
        JSON), DEL, and the bidi overrides that scramble a name's visual
        order on every client. Unicode general categories Cc/Zl/Zp plus
        the two explicit bidi ranges cover all of it in one rule."""
        for bad in ("\x00", "\x7f", "\x85", "\u2028", "\u2029",
                    "\u202e", "\u2066", "Hermes\u202e"):
            with pytest.raises(ValueError, match="control characters"):
                transport_module.ReticulumTransport(extra={"display_name": bad})

    def test_format_chars_stay_allowed(self):
        """Cf stays allowed on purpose: zero-width joiners are part of
        emoji sequences, and an emoji name is legitimate mesh airtime."""
        t = transport_module.ReticulumTransport(
            extra={"display_name": "Z\u200dH \U0001f310"}
        )
        assert t.display_name == "Z\u200dH \U0001f310"

    def test_byte_cap_discriminates_bytes_not_codepoints(self):
        """The cap must be measured in UTF-8 bytes, and the test must be
        able to tell that apart from a codepoint count: 32 u-umlauts are
        exactly at the cap (64 bytes, 32 codepoints) and 40 u-umlauts are
        over it (80 bytes, 40 codepoints). ASCII alone cannot tell the
        two rules apart; the multibyte pair can."""
        at_cap = transport_module.ReticulumTransport(
            extra={"display_name": "\u00fc" * 32}
        )
        assert at_cap.display_name == "\u00fc" * 32
        with pytest.raises(ValueError, match="80 UTF-8 bytes"):
            transport_module.ReticulumTransport(
                extra={"display_name": "\u00fc" * 40}
            )

    def test_bool_display_name_rejected_before_coercion(self):
        """An unquoted ``display_name: true`` is a Python bool; str() would
        air 'True' mesh-wide — plausible-looking, silently wrong, exactly
        the ruling already made for cadences."""
        for bad in (True, False):
            with pytest.raises(ValueError, match="booleans"):
                transport_module.ReticulumTransport(extra={"display_name": bad})

    def test_zero_display_name_shows_its_value_not_the_default(self):
        """``display_name: 0`` coerces like every other number — the
        operator's (odd) value must be visible, not silently replaced by
        the product default."""
        t = transport_module.ReticulumTransport(extra={"display_name": 0})
        assert t.display_name == "0"

    def test_clearing_display_name_stops_timer_and_announces_nothing(
        self, fake_rns, tmp_path, monkeypatch
    ):
        """D5: an empty name is a clear, not a no-op. The node keeps its
        destination, stops re-announcing, and makes no announce of its own."""
        self._stub_env(monkeypatch)
        t = self._make_tested(fake_rns, tmp_path)
        assert t.display_name == "Start Name"
        assert t._announce_timer is not None
        before = t.destination.announce_count
        t.set_display_name("")
        assert t.display_name == ""
        assert t.destination.display_name == ""
        assert t._announce_timer is None
        assert t._announce_timer_interval is None
        assert t.destination.announce_count == before
        # A later explicit announce reads destination.display_name, so it
        # carries no name (the versioned blob keeps a zero-length name).
        t.destination.announce()
        assert t.destination.announced_display_name == ""

    def test_names_at_the_cap_survive_including_multibyte(self):
        cap = transport_module.ReticulumTransport(extra={"display_name": "x" * 64})
        assert cap.display_name == "x" * 64
        mb = transport_module.ReticulumTransport(
            extra={"display_name": "ünïcode 🛜 name"}
        )
        assert mb.display_name == "ünïcode 🛜 name"

    def test_runtime_rename_gets_the_same_hygiene(self, monkeypatch):
        """set_display_name announces immediately — the same policy applies
        at runtime, and a rejected rename leaves the old name standing."""
        monkeypatch.delenv("RETICULUM_DISPLAY_NAME", raising=False)
        t = transport_module.ReticulumTransport(display_name="Old Name")
        with pytest.raises(ValueError, match="control characters"):
            t.set_display_name("fine\nnot fine")
        assert t.display_name == "Old Name"

    def _make_tested(self, fake_rns, tmp_path):
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"),
            display_name="Start Name",
        )
        t.start()
        return t


class TestAnnounceOnStart:
    """A named delivery identity announces on start and re-announces on a
    timer. LXMF does not announce the destination itself; on a shared
    instance RNS answers path requests and emits path-response announces,
    but only the adapter's explicit announce broadcasts the name to
    strangers (regression for the "hasn't announced in 20 hours" symptom)."""

    def test_start_announces_destination_immediately(self, fake_rns, tmp_path):
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"),
            display_name="mesh-test",
        )
        t.start()
        # The destination is the _FakeDestination from register_delivery_identity;
        # announce() records into .announced and .announce_count.
        assert t.destination.announced is not None
        assert t.destination.announce_count == 1
        assert t.destination.announced_display_name == "mesh-test"
        assert t._announce_timer is not None  # periodic timer armed
        assert t._announce_timer.is_alive()
        assert t._announce_timer_interval == 60.0
        t.stop()
        assert t._announce_timer is None  # torn down on stop

    def test_interval_zero_disables_periodic_timer(self, fake_rns, tmp_path):
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"),
            display_name="mesh-test",
            extra={"announce_interval": 0},
        )
        t.start()
        assert t.destination is not None
        assert t.destination.announce_count == 1  # still announces once
        assert t.destination.announced_display_name == "mesh-test"
        assert t._announce_timer is None  # but no periodic re-announce
        assert t._announce_timer_interval is None
        t.stop()


class TestNoDisplayName:
    """A32: no name means no name. The destination still registers, so a
    peer holding the hash reaches the node, but the node neither broadcasts
    a name nor tells strangers which software it runs."""

    def test_start_without_name_registers_but_announces_nothing(
        self, fake_rns, tmp_path, monkeypatch, caplog
    ):
        monkeypatch.delenv("RETICULUM_DISPLAY_NAME", raising=False)
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"),
        )
        assert t.display_name == ""
        with caplog.at_level(logging.INFO):
            t.start()
        try:
            assert t.destination is not None
            assert t.destination.announce_count == 0
            assert t._announce_timer is None
            assert "Announced delivery identity" not in caplog.text
            assert "Periodic re-announce" not in caplog.text
            warnings = [
                r.getMessage() for r in caplog.records
                if r.levelno == logging.WARNING
            ]
            matches = [
                line for line in warnings
                if "RETICULUM_DISPLAY_NAME" in line
                and "display_name" in line
                and t.storage_path in line
            ]
            assert len(matches) == 1, warnings
        finally:
            t.stop()

    def test_name_from_env_announces_once_and_arms_the_timer(
        self, fake_rns, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "MeshGateway")
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"),
        )
        t.start()
        try:
            assert t.display_name == "MeshGateway"
            assert t.destination.announce_count == 1
            assert t.destination.announced_display_name == "MeshGateway"
            assert t._announce_timer is not None
            assert t._announce_timer.is_alive()
            assert t._announce_timer_interval == 60.0
        finally:
            t.stop()

    def test_whitespace_only_name_is_empty_and_silent(
        self, fake_rns, tmp_path, monkeypatch, caplog
    ):
        monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "   ")
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"),
        )
        assert t.display_name == ""
        with caplog.at_level(logging.INFO):
            t.start()
        try:
            assert t.destination.announce_count == 0
            assert t._announce_timer is None
            assert "RETICULUM_DISPLAY_NAME" in caplog.text
        finally:
            t.stop()

    def test_runtime_name_on_a_silent_node_announces_and_arms_the_timer(
        self, fake_rns, tmp_path, monkeypatch
    ):
        monkeypatch.delenv("RETICULUM_DISPLAY_NAME", raising=False)
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"),
        )
        t.start()
        try:
            assert t._announce_timer is None
            t.set_display_name("MeshGateway")
            assert t.display_name == "MeshGateway"
            assert t.destination.display_name == "MeshGateway"
            assert t.destination.announce_count == 1
            assert t.destination.announced_display_name == "MeshGateway"
            assert t._announce_timer is not None
            assert t._announce_timer.is_alive()
            assert t._announce_timer_interval == 60.0
        finally:
            t.stop()

    def test_runtime_name_with_interval_zero_announces_once_no_timer(
        self, fake_rns, tmp_path
    ):
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"),
            display_name="MeshGateway",
            extra={"announce_interval": 0},
        )
        t.start()
        try:
            assert t.destination.announce_count == 1
            assert t._announce_timer is None
            assert t._announce_timer_interval is None
            t.set_display_name("MeshGateway2")
            assert t.destination.announce_count == 2
            assert t.destination.announced_display_name == "MeshGateway2"
            assert t._announce_timer is None
            assert t._announce_timer_interval is None
        finally:
            t.stop()

    def test_stop_clears_reannounce_thread(self, fake_rns, tmp_path):
        t = transport_module.ReticulumTransport(
            storage_path=str(tmp_path / "storage"),
        )
        t.start()
        t.stop()
        assert t._announce_timer is None
        assert t._announce_timer_stop is None
