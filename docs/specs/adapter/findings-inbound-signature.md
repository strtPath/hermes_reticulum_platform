<!-- Findings record for a defect noticed outside a card (AGENTS.md: an
     out-of-card defect gets a card or a findings doc). This one is a security
     fix, so it gets a page a second party can re-derive from. -->

# Finding F1: the allowlist trusted an unauthenticated source hash

Found while reviewing the ACL design (Greptile asked whether admission should
require `signature_validated`). Fixed in PR #19.

## The defect

The ACL admitted a sender by exact match on `message.source_hash`. In LXMF that
hash is bytes 16..32 of the payload — a plain header field, written by the
sender — and the library nowhere requires it to match the key that signed the
message:

- `LXMessage.unpack_from_bytes` reads the hash off the wire and sets
  `signature_validated` True only after `source.identity.validate(...)`
  succeeds; on failure it sets False plus `unverified_reason =
  SIGNATURE_INVALID`, and False plus `SOURCE_UNKNOWN` when the source identity
  is not in the local store (`LXMF/LXMessage.py:779, 806, 831-850`).
- `LXMRouter.lxmf_delivery` consults `signature_validated` exactly once, to
  decide whether to honour a ticket field (`LXMRouter.py:2178`), then calls
  `self.__delivery_callback(message)` unconditionally (`:2251`).
- All four inbound routes converge on that callback: opportunistic packet
  (`:2287`), DIRECT packet (same packet callback), DIRECT resource (`:2331`),
  propagation download (`:2863`). There is no fifth.

So a peer with a valid path to the delivery destination could copy a victim's
hash into the header, attach bytes of its choosing as a signature, and have its
content processed as the victim. Reproduced against the pinned `lxmf==1.3.1` on
the wire format itself: the packet parses, `source_hash` is the victim's, the
content is readable, the flag is False — and the old ACL said yes.

## The gate

Both inbound entry points now drop unverified messages before anything reads
the content or consults the ACL:

- `plugin/transport.py::_extract_inbound` — the plugin/gateway path, called from
  the router's single delivery callback.
- `bridge/bridge.py::_on_lxmf_message` — the archived bridge, still shipped.

`SOURCE_UNKNOWN` fails closed: an unverifiable sender is not a verified one.
The drop logs at WARNING through `core/drop_log.py`, one line per source per
minute with a suppressed count, because the volume is attacker-chosen and the
line is written on the RNS thread.

## What operators will notice

A peer's key is learned from an announce this node actually received and lives
in `~/.reticulum/storage/known_destinations.db` (`RNS/Identity.py:261,
286-294`), culled once no path remains — 360 s after the last announce for an
unused entry, about 8.75 days for a used one (`Identity.py:451-453`,
`Transport.py:227-230`). `unpack_from_bytes` recalls with `_no_use=True`
(`LXMessage.py:806`), so receiving a message never refreshes the entry.

Consequences, both documented in README and QUICKSTART:

1. A peer quiet for longer than its cached path survives is dropped until it
   announces again.
2. A peer that only reaches this node through a propagation node has no path
   here and no announce traversing here — announces are not store-and-forwarded
   — so it is dropped. Nothing in the adapter can fix that; it is a property of
   store-and-forward delivery.

## Residual risks, stated rather than hidden

- **Transport nodes are trusted for path resolution.** RNS accepts the public
  key in a path response for a destination hash it has no other evidence for,
  so an attacker in a transport role could bind a key of its choosing to a
  victim's hash and then sign as them. This is inherent to RNS path resolution,
  not to the gate; the ACL is not an answer to a compromised transport.
- **The ACL authorises an identity, not a human.** After this fix "allowed"
  means "signed by the key behind this hash", which is what an allowlist can
  honestly promise.
- **Future import surfaces need the same gate.** There is no paper-message or
  `unpack_from_uri` / `unpack_from_file` path in `src/` today. Anything that
  later turns a string into an `LXMessage` must apply the same check.
- The drop line is rate-limited per source, so a flood of distinct hashes can
  still produce up to `MAX_SOURCES` (128) lines per minute.
