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
(The library's own SOURCE_UNKNOWN branch assigns a *local*
`signature_validated = False` rather than the attribute — `LXMessage.py:845` —
so the object is False only because `__init__` set it that way, `:173`. The gate
reads the attribute with a False default, which is why it holds either way.)
The drop logs at WARNING through `core/drop_log.py`: one line per source per
window inside an overall budget of ten drop lines plus one flood summary per
window, and every suppressed *packet* is counted (not every source, which would
report a 5,000-packet flood as one drop). The summary is carried by the first
drop of the next window — there is no timer, so a flood that stops dead leaves
its last window's count unprinted. Both bounds are needed: a sender varies the
16 header bytes it controls, so per-source throttling alone still costs one line
per packet.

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

- **A transport node can deny, not forge.** Peer keys arrive in announces, and
  a path response is a rebroadcast announce (`Transport.py:986-987`); every
  received announce goes through `Identity.validate_announce`, which checks the
  signature over the announce data (`Identity.py:909`), recomputes
  `full_hash(name_hash + identity.hash)[:16]` and drops the announce unless it
  equals the destination hash (`:915-916`), and rejects a key that differs from
  the one already known for that hash (`:923-927`). A malicious transport
  therefore cannot slide its own key under a victim's hash. What it can do is
  withhold announces and path responses: the allowlisted peer's key never
  reaches the store and its messages are dropped — the same fail-closed state a
  quiet peer lands in, arrived at adversarially.
- **Replay.** A captured, validly signed packet can be re-sent by anyone who saw
  it. LXMF dedupes on delivered message hashes (`conditionally_claim_delivered`,
  `LXMRouter.py:2239`), but that is a cache that can be culled, so the allowlist
  does not buy you freshness. For an agent that executes commands, an old signed
  command relayed again is inside the trust boundary; timestamp/expiry checks
  would be a separate feature, not a property of this gate.
- **The budget is first-come.** Under a sustained flood the ten named lines are
  taken at the top of each window, so one specific peer's hash may never be
  named even though its drops are happening; the summary still reports the
  suppressed total, and says "at least" when its source count is capped.
- **The ACL authorises an identity, not a human.** After this fix "allowed"
  means "signed by the key behind this hash", which is what an allowlist can
  honestly promise.
- **Future import surfaces need the same gate.** There is no paper-message or
  `unpack_from_uri` / `unpack_from_file` path in `src/` today. Anything that
  later turns a string into an `LXMessage` must apply the same check.
- The drop line is bounded in both dimensions now (one line per source per
  window, ten lines a window overall, with a summary), so a flood costs log
  volume proportional to minutes, not packets.
