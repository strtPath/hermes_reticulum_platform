"""Inbound authenticity: an unverified LXMF signature must never reach the ACL.

The ACL matches a message's ``source_hash`` against the allowlist. That hash
is a plain header field (bytes 16..32 of the LXMF payload) and LXMF's router
delivers messages whose signature did not validate anyway, setting only
``signature_validated = False`` / ``unverified_reason``. A sender who packs a
victim's hash into the header would therefore authenticate as that peer, so
both inbound entry points drop unverified messages themselves.

The tests exist at two levels on purpose:

* hand-built objects drive the gate on both code paths (fast, and they can
  assert the payload was never read), and
* real packets are unpacked by the pinned ``lxmf`` library itself, so a future
  LXMF bump that renames or repurposes the flag goes red here instead of
  quietly reopening the hole. Those need no Reticulum instance and no network:
  the packet is ``destination_hash | source_hash | signature |
  msgpack(timestamp, title, content, fields)``, signed over everything but the
  signature.

Run with: venv/bin/python -m pytest tests/test_inbound_authenticity.py -q
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import RNS
import RNS.vendor.umsgpack as umsgpack
from LXMF import LXMessage

from hermes_reticulum.core.drop_log import DropLogger

# Placeholder 32-hex hashes — never real identities.
ALLOWED = "a" * 32
SIGNATURE_INVALID = LXMessage.SIGNATURE_INVALID
SOURCE_UNKNOWN = LXMessage.SOURCE_UNKNOWN


class _ForgedMessage:
    """What LXMF hands over when the signature check failed."""

    def __init__(self, source_hash=ALLOWED, reason=SIGNATURE_INVALID, **attrs):
        self.source_hash = bytes.fromhex(source_hash)
        self.signature_validated = False
        self.unverified_reason = reason
        self.content_reads = 0
        for key, value in attrs.items():
            setattr(self, key, value)

    def content_as_string(self):
        self.content_reads += 1
        return "delete the log files"


class _VerifiedMessage:
    def __init__(self, source_hash=ALLOWED):
        self.source_hash = bytes.fromhex(source_hash)
        self.signature_validated = True
        self.unverified_reason = None
        self.content_reads = 0

    def content_as_string(self):
        self.content_reads += 1
        return "hello"


# ── plugin transport (the gateway adapter path) ─────────────────────────


class _DropRecorder:
    def __init__(self):
        self.lines = []

    def warning(self, fmt, *args):
        self.lines.append(fmt % args)


@pytest.fixture(autouse=True)
def drops(monkeypatch):
    """Keep the plugin path's module-level DropLogger out of every test.

    It remembers sources for 60 s, so without this any test that drops the
    same hash would inherit the state of the test before it (the trap that
    made the bridge test a hostage in the previous round), and the suite would
    litter the real singleton.
    """
    from hermes_reticulum.plugin import transport as transport_module

    recorder = _DropRecorder()
    monkeypatch.setattr(
        transport_module, "_drop_log", DropLogger(recorder, clock=lambda: 0.0)
    )
    return recorder


def test_forged_source_hash_is_dropped_before_the_acl():
    from hermes_reticulum.plugin.transport import ReticulumTransport

    msg = _ForgedMessage()
    assert ReticulumTransport._extract_inbound(msg) == (None, None)
    assert msg.content_reads == 0, "the payload was parsed before the gate"


def test_unknown_source_identity_is_dropped_too():
    """SOURCE_UNKNOWN means the signature could not be checked at all.

    An identity the node has never seen (no announce cached) lands here. It
    is not evidence of authenticity either way, so it fails closed.
    """
    from hermes_reticulum.plugin.transport import ReticulumTransport

    msg = _ForgedMessage(reason=SOURCE_UNKNOWN)
    assert ReticulumTransport._extract_inbound(msg) == (None, None)
    assert msg.content_reads == 0


def test_message_without_the_flag_fails_closed():
    """Whatever is not explicitly validated must not be admitted."""

    class _Bare:
        source_hash = bytes.fromhex(ALLOWED)

        def content_as_string(self):
            return "hi"

    from hermes_reticulum.plugin.transport import ReticulumTransport

    assert ReticulumTransport._extract_inbound(_Bare()) == (None, None)


def test_verified_message_still_passes_with_its_source_hash():
    from hermes_reticulum.plugin.transport import ReticulumTransport

    assert ReticulumTransport._extract_inbound(_VerifiedMessage()) == (ALLOWED, "hello")


def test_forged_message_never_reaches_the_agent():
    """The router callback is what the adapter actually runs; (None, None) is
    the documented drop signal and the adapter's drain loop normalizes it to
    ``None`` before the ACL or a turn is ever reached."""
    from hermes_reticulum.plugin.adapter import ReticulumPlatformAdapter
    from hermes_reticulum.plugin.transport import ReticulumTransport

    t = ReticulumTransport.__new__(ReticulumTransport)
    seen = []
    t.register_inbound_callback(lambda source, payload: seen.append((source, payload)))

    t._on_router_delivery(_ForgedMessage())
    assert [ReticulumPlatformAdapter._normalize_inbound(e) for e in seen] == [
        (None, None)
    ]

    seen.clear()
    t._on_router_delivery(_VerifiedMessage())
    assert [ReticulumPlatformAdapter._normalize_inbound(e) for e in seen] == [
        (ALLOWED, "hello")
    ]


def test_drop_is_logged_with_the_reason(drops):
    """An operator must be able to see the drop and why it happened."""
    from hermes_reticulum.plugin.transport import ReticulumTransport

    ReticulumTransport._extract_inbound(_ForgedMessage())

    assert len(drops.lines) == 1
    assert ALLOWED in drops.lines[0]
    assert "SIGNATURE_INVALID" in drops.lines[0]


# ── the real library: the packet format and the flag it sets ────────────

class _Peer:
    """A throwaway identity plus its LXMF delivery address."""

    def __init__(self):
        self.identity = RNS.Identity()
        self.hash = RNS.Destination.hash_from_name_and_identity(
            "lxmf.delivery", self.identity
        )

    def payload(self, text="hello"):
        return umsgpack.packb([time.time(), b"", text.encode(), {}])

    def forged_packet(self, destination_hash, signature=None, source_hash=None):
        return (
            destination_hash
            + (source_hash or self.hash)
            + (
                signature
                if signature is not None
                else bytes(LXMessage.SIGNATURE_LENGTH)
            )
            + self.payload()
        )

    def signed_packet(self, destination_hash, signer, text="hello"):
        payload = self.payload(text)
        header = destination_hash + self.hash
        hashed = header + payload
        signature = signer.sign(hashed + RNS.Identity.full_hash(hashed))
        return header + signature + payload


@pytest.fixture
def peers():
    """A peer this node knows, and one it does not; forgotten afterwards.

    ``Identity.remember`` fills the module-level known-destinations store that
    ``unpack_from_bytes`` recalls from — the same store a real announce fills —
    so the entry is removed again to keep the test hermetic.
    """
    victim = _Peer()
    stranger = _Peer()
    RNS.Identity.remember(bytes(32), victim.hash, victim.identity.get_public_key())
    try:
        yield victim, stranger
    finally:
        # The store is shared module state; take its lock so this fixture stays
        # safe to copy into a test that ever has a live Reticulum instance.
        with RNS.Identity.known_destinations_lock:
            RNS.Identity.known_destinations.pop(victim.hash, None)


def test_real_forged_packet_carries_the_victims_hash_and_is_dropped(peers):
    """The premise of the fix, measured on a real LXMessage.

    A packet with the victim's hash and no valid signature still parses, its
    content is readable, and ``source_hash`` is the victim's — i.e. the ACL
    alone would have admitted it. The gate is what refuses it.
    """
    from hermes_reticulum.plugin.transport import ReticulumTransport

    victim, _ = peers
    ours = _Peer()

    msg = LXMessage.unpack_from_bytes(victim.forged_packet(ours.hash))

    assert msg.source_hash == victim.hash
    assert msg.content_as_string() == "hello"
    assert msg.signature_validated is False
    assert msg.unverified_reason == SIGNATURE_INVALID
    assert ReticulumTransport._extract_inbound(msg) == (None, None)


def test_real_packet_signed_by_another_key_is_dropped(peers):
    """A signature over the victim's hash made by a different key is invalid."""
    from hermes_reticulum.plugin.transport import ReticulumTransport

    victim, stranger = peers
    ours = _Peer()

    msg = LXMessage.unpack_from_bytes(
        victim.forged_packet(
            ours.hash, signature=stranger.identity.sign(b"anything")
        )
    )

    assert msg.source_hash == victim.hash
    assert msg.signature_validated is False
    assert msg.unverified_reason == SIGNATURE_INVALID
    assert ReticulumTransport._extract_inbound(msg) == (None, None)


def test_real_properly_signed_packet_passes(peers):
    """The gate is not a blanket deny: a genuine packet still gets through."""
    from hermes_reticulum.plugin.transport import ReticulumTransport

    victim, _ = peers
    ours = _Peer()

    msg = LXMessage.unpack_from_bytes(victim.signed_packet(ours.hash, victim.identity))

    assert msg.source_hash == victim.hash
    assert msg.signature_validated is True
    assert msg.unverified_reason is None
    assert ReticulumTransport._extract_inbound(msg) == (victim.hash.hex(), "hello")


def test_real_packet_from_unknown_identity_is_source_unknown(peers):
    """No key in the store means the signature cannot be checked at all."""
    from hermes_reticulum.plugin.transport import ReticulumTransport

    victim, stranger = peers
    ours = _Peer()

    msg = LXMessage.unpack_from_bytes(
        victim.forged_packet(ours.hash, source_hash=stranger.hash)
    )

    assert msg.signature_validated is False
    assert msg.unverified_reason == SOURCE_UNKNOWN
    assert ReticulumTransport._extract_inbound(msg) == (None, None)


# ── bridge path (shipped, even though the service is retired) ───────────


def _wired_bridge(monkeypatch):
    """A bridge instance wired well enough for the message path to run.

    Without a pool and profiler the callback dies in its own try/except, which
    made an empty-handler assertion true whether the gate ran or not — the
    first version of this test passed with the gate deleted.

    The drop logger is replaced with a fresh, fixed-clock one for the same
    reason: the module singleton remembers sources for 60 s, so a test that
    relied on it would pass or fail depending on what ran a minute earlier.
    """
    from hermes_reticulum.bridge import bridge as bridge_module

    class _Drops:
        def __init__(self):
            self.lines = []

        def warning(self, fmt, *args):
            self.lines.append(fmt % args)

    bridge = bridge_module.LXMFBridge.__new__(bridge_module.LXMFBridge)
    submitted = []
    bridge.profiler = type(
        "P", (), {"classify": staticmethod(lambda metrics: "profile")}
    )()
    bridge._pool = type(
        "Pool", (), {"submit": staticmethod(lambda fn, *a: submitted.append(a))}
    )()
    bridge._message_handler = object()
    monkeypatch.setattr(
        bridge_module.ChannelMetrics, "from_lxmessage", staticmethod(lambda m: None)
    )
    drops = _Drops()
    monkeypatch.setattr(
        bridge_module,
        "_drop_log",
        DropLogger(drops, clock=lambda: 0.0),
    )
    return bridge, submitted, drops


def test_bridge_drops_unverified_before_reading_the_content(monkeypatch):
    bridge, submitted, drops = _wired_bridge(monkeypatch)

    msg = _ForgedMessage()
    bridge._on_lxmf_message(msg)

    assert submitted == []
    assert msg.content_reads == 0, "content was read before the signature gate"


def test_bridge_passes_verified_messages_through(monkeypatch):
    bridge, submitted, drops = _wired_bridge(monkeypatch)

    msg = _VerifiedMessage()
    bridge._on_lxmf_message(msg)

    assert len(submitted) == 1
    assert submitted[0][0] == ALLOWED
    assert submitted[0][1] == "hello"


def test_bridge_drop_survives_a_message_without_a_usable_hash(monkeypatch):
    """The drop line is what an operator greps for; it must not be replaced by
    a callback error when the source hash is missing or malformed."""
    bridge, submitted, drops = _wired_bridge(monkeypatch)

    class _NoHash:
        signature_validated = False
        unverified_reason = SIGNATURE_INVALID

    bridge._on_lxmf_message(_NoHash())

    assert submitted == []
    assert len(drops.lines) == 1
    assert "unverified signature" in drops.lines[0]
