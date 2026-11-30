# Findings 2026-11-30 — a second profile silently hijacked the default identity

All hashes in this document are placeholders per `docs/PII-RULES.md`; real values
live in the gitignored logs on the box.

## Symptom

The owner's messages to the gateway's LXMF address reported `delivered` on the
client and drew no reply — no rejection either, and not one inbound line in the
default profile's log. Over the same window the contact's display name for that
address changed from the default profile's announce name to the package default,
"Hermes for Reticulum". It looked like a radio or path problem. It was neither.

## What actually happened

- 2026-11-29 16:07: a second profile on the box enabled the Reticulum platform.
  Its `.env` carried only an empty `HERMES_RETICULUM_BLOCKED_USERS=` — no
  `RETICULUM_STORAGE_PATH`, no `RETICULUM_DISPLAY_NAME`, no allowlist. Its first
  connect failed with the A17 signature, `Attempt to register an already
  registered destination.`, and fell into the 30s→300s reconnect loop A17
  describes.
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
- `delivered` stayed true the whole time: the node's LXMRouter accepted the
  packet. Only the application behind it had changed, and it had decided not to
  answer.
- The renamed contact is the same event: the second adapter announces last, and
  its hourly re-announce carries the package default display name, so client
  contacts re-label with it.

## The new interaction: #20 turned a loud collision into a silent takeover

Before `be69bd0` (PR #20, embedded hosts died on double `Transport.start`;
reconnect loop poisoned) the shared-identity collision announced itself: every
retry of the second adapter raised `KeyError('Attempt to register an already
registered destination.')` forever. #20 made the reconnect path self-healing —
it drops a stale destination the same adapter left behind and re-registers.
That is correct for its own failure mode. Applied to a destination *another
adapter* owns, the same self-heal is a hijack: the second registration
displaces the first, delivery moves, and every log line afterwards reads as if
nothing is wrong. #20's tests did not cover a second adapter sharing an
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
collision errors in the log. The old identity file was left untouched, which is
also A17 acceptance row 9's migration story for anyone else in this state.

## What to remember

- `delivered` proves the router took the packet, never that an adapter will
  answer. Zero inbound lines plus an announce-name change is an identity
  collision signature, not a path problem.
- Any second profile that enables the platform without `RETICULUM_STORAGE_PATH`
  shares the default identity. Until A17 lands, "loud" or "silent" depends on
  which fix version the box runs — do not trust the absence of KeyError spam.
