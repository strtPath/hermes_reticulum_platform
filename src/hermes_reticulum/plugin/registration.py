"""
Plugin Registration — registers Reticulum/LXMF with the Hermes gateway.

This module is the entry point called by the Hermes plugin system.
It registers a platform so the gateway discovers and instantiates
the Reticulum adapter automatically.

``check_reticulum_requirements`` remains exported because the installed
``~/.hermes/plugins/reticulum`` shim's ``register(ctx)`` wraps it (it is
the ``check_fn`` that gates platform enablement); do not delete it without
updating that shim.
"""

import inspect
import logging

from gateway.platforms._shared import (
    get_scoped_secret as _get_scoped_secret,
)
from gateway.platforms._shared import (
    seed_extra_from_env as _seed_extra_from_env,
)

# apply_yaml_bridge ships only with newer gateways (the YAML-bridge helper
# set). A hard import would take down ALL platform registration on an older
# Hermes with an ImportError, not just the YAML keys, so degrade softly:
# without the helper the YAML bridge is simply inert and the .env path —
# which predates and works without it — keeps the platform running.
try:
    from gateway.platforms._shared import apply_yaml_bridge as _apply_yaml_bridge
except ImportError:  # older gateway without the bridge helper
    _apply_yaml_bridge = None

logger = logging.getLogger("hermes_reticulum.registration")

# (ENV_VAR, extra_key, converter) table consumed by seed_extra_from_env.
# This must list every var the transport reads, or the README and the install
# scripts document a shorter list than the code honours.
#
# display_name is deliberately NOT in the table: env_enablement requires it
# and returns None when it is absent (the platform is then not minimally
# configured and never registers).
def _bool_conv(raw: str) -> bool:
    return raw.lower() in ("1", "true", "yes", "on")


_ENV_TABLE = (
    ("RETICULUM_ANNOUNCE_INTERVAL", "announce_interval", float),
    ("RETICULUM_STORAGE_PATH", "storage_path", None),
    ("RETICULUM_RNS_CONFIG_PATH", "rns_config_path", None),
    ("RETICULUM_REQUIRE_SHARED_INSTANCE", "require_shared_instance", _bool_conv),
)

# The bridge's name for the storage path. Kept as a fallback so an operator
# migrating an existing bridge .env does not silently get the plugin default
# because the variable was spelled differently. RETICULUM_STORAGE_PATH wins
# when both are set.
_LEGACY_STORAGE_ENV = "RETICULUM_STORAGE"

# (yaml_key, ENV_VAR, kind) table for the apply_yaml_config_fn hook (card
# A7, closing spec sections 12 and 17.5). A platforms.reticulum key from
# config.yaml bridges to the env name the transport already reads AND seeds
# the raw YAML value into PlatformConfig.extra, which the transport's
# resolution chain reads first. Precedence belongs to
# ``_shared.yaml_env_setter``: a value the operator put in .env or a secret
# source wins over the YAML key; the hook never writes env under a
# multiplexed secondary profile's scope (that profile still gets its own
# seeded extra). display_name bridges RETICULUM_DISPLAY_NAME, so a YAML-only
# setup satisfies the enablement gate; announce_interval alone never enables
# the platform.
_YAML_BRIDGE = (
    ("display_name", "RETICULUM_DISPLAY_NAME", "str"),
    ("announce_interval", "RETICULUM_ANNOUNCE_INTERVAL", "str"),
)


def _apply_yaml_config(yaml_cfg: dict, reticulum_cfg: dict) -> dict | None:
    """``apply_yaml_config_fn`` body for ``platforms.reticulum``: table-
    driven through ``_shared.apply_yaml_bridge``. Returns the seeded extra
    (None when the config block carried none of the keys)."""
    if _apply_yaml_bridge is None:  # older gateway; bridge stays inert
        return None
    return _apply_yaml_bridge(reticulum_cfg, _YAML_BRIDGE)


def _seed_extra() -> dict:
    """``PlatformConfig.extra`` seeded from env, including the legacy key and
    the home channel used for cron delivery to the mesh."""
    seed = _seed_extra_from_env(_ENV_TABLE, home_env="RETICULUM_HOME_CHANNEL")
    if "storage_path" not in seed:
        legacy = (_get_scoped_secret(_LEGACY_STORAGE_ENV, "") or "").strip()
        if legacy:
            seed["storage_path"] = legacy
    return seed


def check_reticulum_requirements() -> bool:
    """Check if RNS and LXMF Python packages are available.

    Kept because the installed plugin shim's ``register(ctx)`` wraps this
    module's ``register`` as the platform ``check_fn``.
    """
    try:
        import LXMF  # noqa: F401
        import RNS  # noqa: F401
        return True
    except ImportError:
        return False


def _validate_config(config) -> bool:
    """Config is always usable — every field has a default."""
    return True


def _is_connected(config) -> bool:
    """Whether Reticulum is CONFIGURED — the gateway's enable gate.

    The gateway calls this to decide whether to instantiate the adapter
    (``gateway/config_env.py::_enable_plugin_platform``: a False return
    skips the platform entirely, at debug level, so a wrong answer here is
    silent). It asks "is this platform set up", NOT "is a socket open right
    now" — the IRC reference plugin returns ``validate_config(config)`` for
    the same reason.

    Docking the answer to a runtime state flag (an earlier version read
    RETICULUM_CONNECTED, which nothing ever sets) makes the gate permanently
    False, so the adapter is never constructed and the node never announces.
    """
    return _validate_config(config)


def _env_enablement() -> dict | None:
    """Seed ``PlatformConfig.extra`` and the home channel from env before
    construction, so env-only setups appear in ``hermes gateway status``.
    Build from the (ENV_VAR, extra_key, conv) table via
    ``_shared.seed_extra_from_env`` (spec section 2)."""
    display = (_get_scoped_secret("RETICULUM_DISPLAY_NAME", "") or "").strip()
    if not display:
        # No display name configured: the platform is not minimally set up,
        # matching the IRC example's env_enablement contract.
        return None
    seed = _seed_extra()
    return {"display_name": display, **seed}


# Platform hint injected into the agent's system prompt for mesh turns.
#
# Card A13: this used to read "Messages are plain text only — no markdown
# formatting", which suppressed fenced code and lists that most LXMF clients
# (Sideband and friends) do render. The peer ruled 2026-11-04 to keep the
# Hermes default confirm text because clients render markdown, so the hint must
# not tell the model the opposite. The bandwidth caveat stays: every byte here
# is airtime, so formatting has to earn its place, and a client that shows raw
# text must still get a legible message.
_PLATFORM_HINT = (
    "You are on Reticulum/LXMF (RNode, Sideband, or other mesh client). "
    "Single-message replies carry the LXMF markdown renderer hint: most clients "
    "(NomadNet, Columba, MeshChat) render markdown, including fenced code "
    "blocks, so use formatting where it helps; raw or older clients show the "
    "markup as raw text, so keep the message readable without formatting. "
    "Replies too long for one packet are split and re-sent as plain text with "
    "[pN i/N] part labels, so formatting cannot survive a split. "
    "Keep responses concise due to bandwidth constraints (especially over LoRa). "
    "The client may be off-grid; route replies efficiently."
)


def register(ctx):
    """
    Called by the Hermes plugin system to register the Reticulum platform.

    Args:
        ctx: PluginContext with register_platform() method.
    """
    from hermes_reticulum.plugin.adapter import ReticulumPlatformAdapter

    # Build the platform entry. The plugin context OWNS PlatformEntry
    # construction: ctx.register_platform(name, label, adapter_factory,
    # check_fn, **entry_kwargs) builds the dataclass itself and sets
    # source="plugin" / plugin_name for us. So pass plain kwargs — do NOT
    # construct a PlatformEntry here (that raises TypeError: the first
    # positional arg is `name: str`, and unknown keys such as optional_env
    # are not PlatformEntry fields).
    try:
        from gateway.platform_registry import PlatformEntry
    except ImportError:
        # If running standalone (not inside gateway), skip registration
        logger.debug("Not running inside Hermes gateway — skipping platform registration")
        return

    # The apply_yaml_config_fn keyword is gateway-version dependent in
    # two separate ways: the helper it delegates to must have imported
    # at module load (a gateway predating the YAML bridge lacks it),
    # AND the entry the context builds must actually carry the field —
    # a gateway can ship apply_yaml_bridge before extending its entry
    # dataclass, and the unknown kwarg would then raise TypeError inside
    # entry construction, taking registration down with it. Ask the
    # entry itself; an entry built with **kwargs also accepts it.
    yaml_hook: dict = {}
    if _apply_yaml_bridge is not None:
        entry_params = inspect.signature(PlatformEntry).parameters
        if "apply_yaml_config_fn" in entry_params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD
            for p in entry_params.values()
        ):
            yaml_hook = {"apply_yaml_config_fn": _apply_yaml_config}
    ctx.register_platform(
        name="reticulum",
        label="Reticulum (LXMF)",
        adapter_factory=lambda cfg: ReticulumPlatformAdapter(cfg),
        check_fn=check_reticulum_requirements,
        validate_config=_validate_config,
        is_connected=_is_connected,
        env_enablement_fn=_env_enablement,
        **yaml_hook,
        required_env=[],
        install_hint="pip install hermes-reticulum",
        emoji="🛜",
        max_message_length=1024,
        pii_safe=True,
        platform_hint=_PLATFORM_HINT,
        cron_deliver_env_var="RETICULUM_HOME_CHANNEL",
        allowed_users_env="HERMES_RETICULUM_ALLOWED_USERS",
        allow_all_env="HERMES_RETICULUM_ALLOW_ALL",
    )

    logger.info("Reticulum/LXMF platform registered")
