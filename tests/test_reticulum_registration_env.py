"""Env seeding for the Reticulum platform registration.

These pin the contract the README and install scripts document: which vars
seed which ``PlatformConfig.extra`` keys, what happens when the old bridge's
variable names are used instead, and that a missing display name disables the
platform entirely.
"""


import os

import pytest

from hermes_reticulum.plugin import registration


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for var in (
        "RETICULUM_DISPLAY_NAME",
        "RETICULUM_ANNOUNCE_INTERVAL",
        "RETICULUM_STORAGE_PATH",
        "RETICULUM_STORAGE",
        "RETICULUM_RNS_CONFIG_PATH",
        "RETICULUM_HOME_CHANNEL",
        "RETICULUM_HOME_CHANNEL_NAME",
        # The real bridge writes an ownership marker per bridged name; a
        # leftover from another test would make a later bridge skip.
        "HERMES_BRIDGED_RETICULUM_DISPLAY_NAME",
        "HERMES_BRIDGED_RETICULUM_ANNOUNCE_INTERVAL",
    ):
        monkeypatch.delenv(var, raising=False)


def test_env_table_covers_every_var_the_transport_reads():
    """The seed table must not be shorter than the transport's readers.

    A var absent here still works through the scoped-secret fallback, but it
    would be missing from the documented list, so operators would not know it
    exists. Keep the two in step.
    """
    declared = {row[0] for row in registration._ENV_TABLE}
    for var in (
        "RETICULUM_ANNOUNCE_INTERVAL",
        "RETICULUM_STORAGE_PATH",
        "RETICULUM_RNS_CONFIG_PATH",
    ):
        assert var in declared, f"{var} is read by the transport but not seeded"


def test_no_display_name_disables_the_platform(monkeypatch):
    """No display name => env_enablement returns None => never registers."""
    monkeypatch.setenv("RETICULUM_STORAGE_PATH", "/tmp/whatever")
    assert registration._env_enablement() is None


def test_display_name_yields_extra(monkeypatch):
    monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "test-node")
    extra = registration._env_enablement()
    assert extra["display_name"] == "test-node"


def test_announce_interval_is_seeded_as_float(monkeypatch):
    monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "test-node")
    monkeypatch.setenv("RETICULUM_ANNOUNCE_INTERVAL", "90")
    extra = registration._env_enablement()
    assert extra["announce_interval"] == 90.0
    assert isinstance(extra["announce_interval"], float)


def test_storage_and_rns_config_are_seeded(monkeypatch):
    monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "test-node")
    monkeypatch.setenv("RETICULUM_STORAGE_PATH", "/tmp/storage")
    monkeypatch.setenv("RETICULUM_RNS_CONFIG_PATH", "/tmp/rns")
    extra = registration._env_enablement()
    assert extra["storage_path"] == "/tmp/storage"
    assert extra["rns_config_path"] == "/tmp/rns"


def test_legacy_storage_var_is_accepted(monkeypatch):
    """An operator migrating the bridge .env keeps their storage path.

    The bridge spells it RETICULUM_STORAGE; the plugin reads
    RETICULUM_STORAGE_PATH. Without this fallback the plugin would silently
    use its default and the operator would not know why.
    """
    monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "test-node")
    monkeypatch.setenv("RETICULUM_STORAGE", "/tmp/legacy")
    extra = registration._env_enablement()
    assert extra["storage_path"] == "/tmp/legacy"


def test_new_storage_var_wins_over_legacy(monkeypatch):
    monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "test-node")
    monkeypatch.setenv("RETICULUM_STORAGE_PATH", "/tmp/new")
    monkeypatch.setenv("RETICULUM_STORAGE", "/tmp/legacy")
    extra = registration._env_enablement()
    assert extra["storage_path"] == "/tmp/new"


def test_blank_values_do_not_seed(monkeypatch):
    monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "test-node")
    monkeypatch.setenv("RETICULUM_STORAGE_PATH", "   ")
    extra = registration._env_enablement()
    assert "storage_path" not in extra


def test_home_channel_is_seeded(monkeypatch):
    """Cron delivery target survives the refactor into _seed_extra()."""
    monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "test-node")
    monkeypatch.setenv("RETICULUM_HOME_CHANNEL", "0" * 32)
    extra = registration._env_enablement()
    assert extra["home_channel"]["chat_id"] == "0" * 32


def test_invalid_interval_is_skipped_not_fatal(monkeypatch):
    """A bad float is dropped by the seeder; the transport then validates.

    seed_extra_from_env suppresses ValueError, so a typo here must not stop
    the platform registering - the transport's own validation is the gate.
    """
    monkeypatch.setenv("RETICULUM_DISPLAY_NAME", "test-node")
    monkeypatch.setenv("RETICULUM_ANNOUNCE_INTERVAL", "not-a-number")
    extra = registration._env_enablement()
    assert extra is not None
    assert "announce_interval" not in extra


# ── The gateway's enable gate (is_connected) ──────────────────────────────
# gateway/config_env.py::_enable_plugin_platform skips a platform whose
# is_connected returns False, at DEBUG level. A wrong answer here is silent:
# the plugin registers, then no adapter is ever built.


def test_is_connected_is_true_when_unconfigured():
    """The gate asks "is this platform set up", not "is a socket open".

    An earlier version read RETICULUM_CONNECTED, which nothing sets, so the
    answer was permanently False and the adapter was never constructed.
    """
    assert registration._is_connected(None) is True


def test_is_connected_ignores_a_runtime_state_var(monkeypatch):
    """The old runtime flag must not change the verdict either way."""
    monkeypatch.setenv("RETICULUM_CONNECTED", "false")
    assert registration._is_connected(None) is True
    monkeypatch.setenv("RETICULUM_CONNECTED", "true")
    assert registration._is_connected(None) is True


# ── The platform hint (card A13) ──────────────────────────────────────────
# The hint is the only place the platform tells the model how to format its
# replies. It used to forbid markdown, which contradicted what the clients
# actually render, so card A13 pins the corrected contract here.


def test_platform_hint_no_longer_forbids_markdown():
    """Red-before: the hint read "Messages are plain text only — no markdown".

    Most LXMF clients render markdown and fenced code, so that sentence
    suppressed formatting the peer could actually read.
    """
    hint = registration._PLATFORM_HINT.lower()
    assert "plain text only" not in hint
    assert "no markdown" not in hint


def test_platform_hint_states_that_clients_render_markdown():
    """The replacement has to say so, not merely drop the prohibition."""
    hint = registration._PLATFORM_HINT.lower()
    assert "markdown" in hint
    assert "code block" in hint


def test_platform_hint_keeps_the_bandwidth_caveat():
    """Markdown is allowed, but every byte is still airtime on LoRa."""
    hint = registration._PLATFORM_HINT.lower()
    assert "concise" in hint
    assert "bandwidth" in hint


def test_platform_hint_covers_clients_without_markdown_rendering():
    """A client showing raw text must still get a legible message."""
    hint = registration._PLATFORM_HINT.lower()
    assert "raw text" in hint
    assert "without formatting" in hint


class TestYamlConfigBridge:
    """Card A7: ``config.yaml`` keys under ``platforms.reticulum`` reach the
    adapter through the ``apply_yaml_config_fn`` hook (spec sections 12
    and 17.5 closed the env-only gap)."""

    def test_yaml_table_covers_the_carded_keys(self):
        keys = {row[0] for row in registration._YAML_BRIDGE}
        assert keys == {"display_name", "announce_interval"}

    def test_hook_seeds_extra_and_bridges_env(self):
        seeded = registration._apply_yaml_config(
            {}, {"display_name": "Mesh Relay", "announce_interval": 20}
        )
        assert seeded == {"display_name": "Mesh Relay", "announce_interval": 20}
        assert os.environ["RETICULUM_DISPLAY_NAME"] == "Mesh Relay"
        assert os.environ["RETICULUM_ANNOUNCE_INTERVAL"] == "20"

    def test_no_yaml_keys_yields_nothing(self):
        assert registration._apply_yaml_config({}, {}) is None
        assert "RETICULUM_DISPLAY_NAME" not in os.environ

    def test_seeded_extra_reaches_the_transport(self):
        """The acceptance shape: config.yaml values, no env, land on the
        transport that announces."""
        from hermes_reticulum.plugin import transport as transport_module

        seeded = registration._apply_yaml_config(
            {}, {"display_name": "Mesh Relay", "announce_interval": 20}
        )
        t = transport_module.ReticulumTransport(extra=seeded)
        assert t.display_name == "Mesh Relay"
        assert t.announce_interval_min == 20.0

    def test_yaml_typo_types_are_coerced_not_fatal(self):
        """The bridge seeds the RAW YAML value (gateway contract), so an
        unquoted ``display_name: 123`` lands as an int. The transport must
        coerce it, not carry the int into ``display_name.encode()`` during
        the LXMF announce (that AttributeError once killed the transport
        at startup)."""
        from hermes_reticulum.plugin import transport as transport_module

        seeded = registration._apply_yaml_config({}, {"display_name": 123})
        assert seeded is not None
        assert seeded["display_name"] == 123  # extra is raw, per contract
        t = transport_module.ReticulumTransport(extra=seeded)
        assert t.display_name == "123"

    def test_yaml_bool_cadence_is_rejected_loudly(self):
        """``announce_interval: true`` would ``float(True) == 1.0`` into a
        legitimate-looking 1-minute cadence, while the env copy "True"
        dies loudly. The asymmetry is the bug: reject the bool too."""
        from hermes_reticulum.plugin import transport as transport_module

        seeded = registration._apply_yaml_config({}, {"announce_interval": True})
        with pytest.raises(ValueError, match="boolean"):
            transport_module.ReticulumTransport(extra=seeded)

    def test_yaml_name_is_stripped_before_announce(self):
        """The env path strips; the YAML path must not skip it."""
        from hermes_reticulum.plugin import transport as transport_module

        seeded = registration._apply_yaml_config({}, {"display_name": "  Mesh Relay  "})
        t = transport_module.ReticulumTransport(extra=seeded)
        assert t.display_name == "Mesh Relay"

    def test_yaml_display_name_satisfies_the_enablement_gate(self):
        """The bridged name opens the D1 gate: the YAML key enables the
        platform precisely because it bridges RETICULUM_DISPLAY_NAME."""
        assert registration._env_enablement() is None
        registration._apply_yaml_config({}, {"display_name": "Mesh Relay"})
        extra = registration._env_enablement()
        assert extra is not None
        assert extra["display_name"] == "Mesh Relay"

    def test_announce_interval_alone_does_not_enable_the_platform(self):
        """D1 stays ruled: the display name is the enable switch. A cadence
        key without a name bridges its env but never registers the node."""
        seeded = registration._apply_yaml_config({}, {"announce_interval": 20})
        assert seeded == {"announce_interval": 20}
        assert os.environ["RETICULUM_ANNOUNCE_INTERVAL"] == "20"
        assert registration._env_enablement() is None


def _fake_registry(monkeypatch):
    """Make registration.register proceed without the real gateway.

    registration guards its PlatformEntry import and returns silently when
    it fails — under the CI stubs that would silently skip the very
    regression this test exists for (the hook never reaching the entry).
    Inject a module shell so the guard passes on every base, real or stub.
    """
    import sys
    import types

    mod = types.ModuleType("gateway.platform_registry")
    setattr(mod, "PlatformEntry", type("PlatformEntry", (), {}))
    monkeypatch.setitem(sys.modules, "gateway.platform_registry", mod)


def test_register_passes_the_yaml_hook(monkeypatch):
    """The entry must actually carry the hook, not just define it.

    No importorskip: a skipped test here means CI never proves the hook is
    wired — the exact regression card A7 exists to prevent. The injected
    entry is bridge-aware (declares the field) because the honest gate
    asks the real signature; the field-less shape is pinned separately in
    test_register_withholds_hook_when_entry_lacks_the_field.
    """
    _fake_registry_entry(monkeypatch, _BridgeAwareEntry)

    class _CapturingCtx:
        def __init__(self):
            self.kwargs = None

        def register_platform(self, **kwargs):
            self.kwargs = kwargs

    ctx = _CapturingCtx()
    registration.register(ctx)
    assert ctx.kwargs is not None
    assert ctx.kwargs.get("apply_yaml_config_fn") is registration._apply_yaml_config


def test_register_omits_the_hook_for_an_older_gateway(monkeypatch):
    """A gateway predating the bridge helper rejects the unknown kwarg
    with TypeError, which would take down ALL registration. When the
    helper import failed, the keyword must be withheld — the platform
    still registers, it just keeps the env-only path."""
    _fake_registry(monkeypatch)
    monkeypatch.setattr(registration, "_apply_yaml_bridge", None)

    class _CapturingCtx:
        def __init__(self):
            self.kwargs = None

        def register_platform(self, **kwargs):
            self.kwargs = kwargs

    ctx = _CapturingCtx()
    registration.register(ctx)
    assert ctx.kwargs is not None
    assert "apply_yaml_config_fn" not in ctx.kwargs


def _fake_registry_entry(monkeypatch, entry_cls):
    """Same injection as _fake_registry, but the entry type is the caller's
    so the signature gate can be pinned per shape."""
    import sys
    import types

    mod = types.ModuleType("gateway.platform_registry")
    setattr(mod, "PlatformEntry", entry_cls)
    monkeypatch.setitem(sys.modules, "gateway.platform_registry", mod)


class _StrictEntry:
    """A gateway that ships the bridge HELPER but has not extended its
    entry dataclass — the field is unknown and there is no **kwargs."""

    def __init__(self, name, enabled=None):
        self.name = name


class _BridgeAwareEntry:
    def __init__(self, name, enabled=None, apply_yaml_config_fn=None):
        self.name = name


def test_register_withholds_hook_when_entry_lacks_the_field(monkeypatch):
    """The honest gate: the entry the context will build is asked, not
    assumed. Helper present + entry without the field and without
    **kwargs = the unknown kwarg would raise TypeError in entry
    construction; withhold it and register anyway."""
    _fake_registry_entry(monkeypatch, _StrictEntry)

    class _CapturingCtx:
        def __init__(self):
            self.kwargs = None

        def register_platform(self, **kwargs):
            self.kwargs = kwargs

    ctx = _CapturingCtx()
    registration.register(ctx)
    assert ctx.kwargs is not None
    assert "apply_yaml_config_fn" not in ctx.kwargs


def test_register_passes_hook_when_entry_declares_the_field(monkeypatch):
    _fake_registry_entry(monkeypatch, _BridgeAwareEntry)

    class _CapturingCtx:
        def __init__(self):
            self.kwargs = None

        def register_platform(self, **kwargs):
            self.kwargs = kwargs

    ctx = _CapturingCtx()
    registration.register(ctx)
    assert ctx.kwargs.get("apply_yaml_config_fn") is registration._apply_yaml_config


def test_config_hook_returns_none_without_the_helper(monkeypatch):
    """The guard the hook itself keeps: called directly on a base without
    the bridge helper, it returns None (no partial env write, no
    half-seeded extra)."""
    monkeypatch.setattr(registration, "_apply_yaml_bridge", None)
    assert registration._apply_yaml_config({}, {"display_name": "Mesh Relay"}) is None
