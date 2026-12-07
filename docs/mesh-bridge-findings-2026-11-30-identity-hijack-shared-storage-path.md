# Findings 2026-11-30 — a second profile silently hijacked the default identity

All hashes in this document are placeholders per `docs/PII-RULES.md`; real values
live in the gitignored logs on the box.

## Symptom

The owner's messages to the gateway's LXMF address reported `delivered` on the
client and drew no reply — no rejection either, and not one inbound line in the
default profile's log. Over the same window the contact's display name for that
address moved from the default profile's announce name to the package default,
"Hermes for Reticulum", and then kept moving. It looked like a radio or path
problem. It was neither.

## What actually happened

- 2026-11-29 16:07: a second profile on the box enabled the Reticulum platform.
  Its `.env` carried only an empty `HERMES_RETICULUM_BLOCKED_USERS=` — no
  `RETICULUM_STORAGE_PATH`, no `RETICULUM_DISPLAY_NAME`, no allowlist. It was
  enabled through its `config.yaml` `plugins.enabled` list, which is the path
  `registration.py`'s display-name gate does not cover: that gate refuses
  *env-only* enablement, and a home whose config lists the plugin runs the
  adapter with no `platforms.reticulum.display_name` set. Its first connect
  failed with the collision A17 was written for, `Attempt to register an
  already registered destination.`, and fell into the 30s→300s reconnect loop
  A17 describes.
- 2026-11-30 08:49: gateway restart changed who won. Within the one process the
  default adapter connected first, loaded its identity, registered, announced.
  About 150 ms later the second profile's adapter connected, resolved the same
  hardcoded default storage path, loaded the **same** `gateway_identity` —
  same destination hash — and this time its registration *succeeded*, by
  removing the stale destination and registering its own. Its router became the
  single sink for every message to the address.
- The second profile's allowlist was empty. The adapter said so at startup:
  "allowlist is empty and `HERMES_RETICULUM_ALLOW_ALL` is not set — the adapter
  denies every peer and sends no rejection." The owner's three test messages were
  then dropped at the ACL step, `Sender not in allowlist`, with no rejection
  back to the client — the silence the owner experienced.
- `delivered` stayed true the whole time, and the receipt was issued by the
  *invading* router, not by the one the operator believed was answering. What
  was shared was worse than the identity: both adapters built an `LXMRouter`
  on one storage directory (`transport.py:500-502`), which `a17-spec.md` forbids on its
  own account — ratchets are named per destination hash, and cross-identity
  ratchets are indistinguishable from corruption. That directory belongs to the
  default profile, and the remediation left it there.
- The renamed contact is the same event. Both adapters re-announce every 60
  minutes (`transport.py:66`), the second one announces last, so the name
  alternates between the default profile's announce name and the package
  default — a flap, not a one-time rename. Last announce wins.

## The new interaction: #20 turned a loud collision into a silent takeover

Before `be69bd0` (PR #20, embedded hosts died on double `Transport.start`;
reconnect loop poisoned) the shared-identity collision announced itself: every
retry of the second adapter raised `KeyError('Attempt to register an already
registered destination.')` forever. #20 made the reconnect path self-healing —
it drops a stale destination the same adapter left behind and re-registers.
That is correct for its own failure mode. Applied to a destination *another
adapter* owns, the same self-heal is a hijack: the second registration
displaces the first and delivery moves.

The takeover is not silent. It is logged once — in the *invading* profile's
log, blaming the victim:

```
WARNING Deregistering stale delivery destination <hash> left by a previous
connect on the reused RNS instance
```

`_drop_stale_delivery_destination` (`transport.py:738-774`) computes the hash
from its own identity and sweeps `RNS.Transport.destinations` for **any**
destination with that hash. There is no ownership test anywhere in it, and its
docstring — "a dead attempt left it registered" — is the assumption that breaks.
A line that confidently blames the wrong process is a worse diagnostic than no
line at all: the owning profile's log is clean, and the only trace in the tree
reads as routine cleanup. #20's tests did not cover a second adapter sharing an
identity, and nothing else downstream distinguishes the two cases:

- The signature gate (#19) behaved correctly — the drop logged is an ACL line,
  which runs *after* signature validation, so the messages passed the gate.
- The path-probe changes (#9, #10) are irrelevant here; delivery to the node
  demonstrably worked.
- `gateway status` and the logs show both adapters "connected".

A17's acceptance row 3 (`IdentityInUse` when a second adapter in one process
resolves a path already held) is precisely the guard that turns this back into
a named, non-retrying configuration error. A17 remains unbuilt, blocked on the
two-profile multiplex harness it names. The half of the problem A17 does not
cover — nobody tells the operator at enable time that a second profile needs
its own identity — is Card A31.

## Remediation (same day, live box)

The second profile got its own `RETICULUM_STORAGE_PATH` under its profile home,
its own `RETICULUM_DISPLAY_NAME`, and an explicit allowlist. After a gateway
restart it created a fresh identity and announced its own name at its own
address; the default profile reclaimed its address and announce name; no
collision errors in the log. The adapter moves nothing across a path change —
A17 row 9's "nothing is moved or deleted" — and leaving the shared identity
with the default profile is correct here, because that profile owns the
address.

This is also the one case where row 9's copy-the-directory remedy must **not**
be applied. Row 9 tells a migrated profile to copy its old storage directory
over the new path so the profile keeps its address, ratchets included. Copying
a shared `gateway_identity` into a second profile's path is not that: it is one
identity at two paths in one process. Row 3's guard is path-keyed — an flock on
the resolved path plus a registry of held paths — so `IdentityInUse` does not
fire, the destination hash is identical, and `_drop_stale_delivery_destination`
still sweeps by hash. The hijack survives the guard, with the guard's blessing.
Row 9 needs an amendment before it advises a copy to a multiplexed profile;
that ruling is A17's, not this document's.

## What to remember

- `delivered` proves a router took the packet, never that an adapter will
  answer. Zero inbound lines plus an announce-name flap is an identity
  collision signature, not a path problem.
- `Deregistering stale delivery destination` in a profile's log whose adapter
  has never had a failed connect of its own is that same signature, however
  routine the line reads. A23's row about the warning not naming the storage
  path is what turns it into a usable diagnostic.
- Any second profile that enables the platform without `RETICULUM_STORAGE_PATH`
  shares the default identity — through its `.env` *or* through
  `plugins.enabled` in `config.yaml`. Until A17 lands, "loud" or "silent"
  depends on which fix version the box runs — do not trust the absence of
  KeyError spam.
- Copying a shared identity to a second path defeats A17's path-keyed guard.
  Giving the profile a new path and a new identity is the migration that works.
