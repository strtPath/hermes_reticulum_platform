# A39 spec: inbound image support — LXMF `FIELD_IMAGE` receive

Card: A39 (`tasks.md` "Card A39"). Branch: `step/A39-inbound-image-support`.
Drafted 2027-01-01; the nine decisions ruled 2027-01-02 (operator: all rec).
This file is the implementing ruling record for the card.
Anchors verified against origin/dev (`831f7ef`); locate by symbol, note drift.

## The problem

A mesh peer attaches an image to an LXMF DM. The adapter drops it silently:
`transport.py` `_extract_inbound` returns only `(source_hash, text)` via
`content_as_string()`. Image bytes ride in `message.fields[FIELD_IMAGE]`, and
an image-only message has empty content, so `adapter.py` `_normalize_inbound`
drops it as empty text. Nothing reaches the gateway's media funnel, so the model
never sees the image. Owner asked 2026-10-28 (tasks.md "Owner request" note);
this is the P-14 media row (`plan.md` §19.2, line 161), image-in half.

Verified anchors: `LXMF.py:13` `FIELD_IMAGE = 0x06` (constant only; value shape
is an EXTERNAL client claim — see Phase 2); `LXMRouter.py:73` `DELIVERY_LIMIT =
1000`, applied `*1000` at `:2317` (~1 MB per transfer); transport builds
`LXMRouter` with `storagepath` only, no `delivery_limit` override
(`transport.py:640`); fields pack/unpack through the wire at `LXMessage.py:377`
(pack) and `:795-798` (unpack) plus the `lxmf_delivery` handoff; `_extract_inbound`
drops unverified signatures before the ACL (`transport.py:1510-1514` returns
`(None, None)`) and splats a 2-tuple (`transport.py:1581-1587`); `_normalize_inbound`
takes the single event and returns a 2-tuple (`adapter.py:836-855`); gateway
funnel: `event.py:132-133` media fields, `run_inbound.py:1543`
`_classify_inbound_media` and `:1564` `_enrich_inbound_images`, `base.py:627`
`cache_image_from_bytes`, `run_inbound_media.py:100` `rehome_inbound_media`,
`base_image_sniff.py:8` `_looks_like_image`, bare caption on media valid at
`run_inbound.py:1070` and `run.py:2269` `_build_media_placeholder`.

## Operator rulings — FENCES, settled

- **Wire = standard LXMF `FIELD_IMAGE` 0x06**, lenient read. Retires the
  base64-in-band vs `Resource`+hash-pointer fork.
- **Drop is the default** for bad media, WARNING log. Knob `media_drop_reply`
  (default false) enables one short canned reply; both knobs documented so a
  user can ask their agent about image status or toggle them.
- **Size knob** `max_inbound_media_bytes`, default 1,000,000. Router's ~1 MB
  per-transfer cap binds first; the knob can only tighten. Gateway's 128 MiB
  cap stays the backstop.
- **MIME policy (ruling 8):** sniff from bytes, accept funnel-recognized
  formats, extension from the sniff — NEVER from the wire format word.

## Scope — ruled 2027-01-02 (all rec)

- **D2 scope split — RULED:** A39 builds image-in only; audio + file
  attachments are a phase-2 section inside this spec landing as follow-up card
  A40.
- **Phase-2 difficulty — RULED:** files LOW, audio MODERATE-provisional
  (codec2 parked behind a spike).

## Design

### Wire

Read `message.fields[FIELD_IMAGE]` leniently: `[format, bytes]` (Sideband/Columba
shape — EXTERNAL) or bare `bytes`. Use `getattr(message, "fields", None)` so
existing fake messages without a `fields` attribute stay green
(`test_inbound_authenticity.py:52-65`).

The wire format word is **advisory only** — never used for accept, drop, or
extension (ruling 8). Drop triggers are exactly: malformed shape, non-bytes
payload, empty bytes, or a sniffed MIME that is unsniffable or not in the funnel
set. A valid PNG labelled with a bogus format word is ACCEPTED.

### Event contract

`_extract_inbound` keeps its 2-tuple `(source_hash, payload)`; payload widens:

- **text-only (unchanged):** `payload` is `str`. The callback lambda
  (`adapter.py:462`) and the `_on_router_delivery` splat (`transport.py:1587`)
  are untouched for this path; every existing tuple assertion passes.
- **media present:** `payload` is a dict `{"text": str, "media": [...]}`. Each
  media record is either a parsed record `{"kind": "image", "format": str,
  "bytes": bytes}` or a **rejected record** `{"kind": "image", "error":
  "malformed", "size_bytes": int}`. A list, so phase-2 audio/files slot in
  without a contract change; empty list means no media.
- **signature drop (unchanged):** `(None, None)` returned before any field work
  (`transport.py:1510-1514`).

Content-decode rule: `content_as_string()` returns `None` on non-UTF-8
content (`LXMessage.py:215-220`). When `None` AND media is present, use
`text=""` and keep the image. When `None` AND no media, `text=""` → dropped by
the existing empty-text rule (unchanged). The contract therefore always carries
`"text": str`.

A rejected record drops the WHOLE message (no caption delivery): the adapter
sees `media` non-empty with an `error` record and runs the drop path (WARNING +
ledger line reason `malformed` + optional reply if the knob is on).

### Adapter branching

`_normalize_inbound` takes the single event and returns a 2-tuple
(`adapter.py:836-855`). Branch on payload type at the TOP, before
`_is_new_session_command` — that helper runs before the ACL (`adapter.py:702`)
and calls `text.lstrip()` (`adapter.py:1169`, `:1179`), so a dict payload
reaching it raises `AttributeError` into the drain loop's catch and the image
silently vanishes. A text-only guard/branch must divert dict payloads away from
it. `is_parseable_inbound` (`identity.py:78`) stays the TEXT predicate; its
docstring "(hash, text) pair" is at `identity.py:89-90` — the image +
empty-caption exception belongs in that source docstring and spec §14, not in a
test.

### Gate order — invariant narrowed to side effects

LXMF msgpack-decodes the whole message, fields included, into memory before the
delivery callback fires, so "no bytes touched before the gate" is unachievable
at the field level. The enforceable invariant:

> No cache write, event enqueue, media-drop reply, or MEDIA-LEDGER line for a
> sender that fails signature validation or the ACL. ("Media ledger" = the new
> JSONL ledger below; the existing `DropLogger` still writes its unverified-
> signature line at `transport.py:1510-1514` — unchanged discipline.)

All media judging, caching, ledger, and reply happen in `_dispatch_inbound`
AFTER the ACL check (`adapter.py:704-708`); transport only assembles the payload
dict after the signature check. Parse deferral rejected (bytes are in memory
either way).

### Knobs

Canonical namespace `platforms.reticulum.*` (`spec.md` §12, `spec.md:688-715`).
Two new keys bridged in `registration.py` `_YAML_BRIDGE` (`registration.py:71-74`,
currently `display_name` + `announce_interval`, both kind `str`):

| YAML key | env var | kind | default |
| --- | --- | --- | --- |
| `media_drop_reply` | `RETICULUM_MEDIA_DROP_REPLY` | `str` | `false` |
| `max_inbound_media_bytes` | `RETICULUM_MAX_INBOUND_MEDIA_BYTES` | `str` | `1000000` |

Kind is `str` because gateway `_shared._YAML_KINDS` (`_shared.py:681-687`)
supports only `lower`/`str`/`csv`/`json`; an unknown kind raises `KeyError` at
`_shared.py:697` at config load. Parse explicitly in the adapter:
case-insensitive `true`/`false` for the bool (NEVER `bool(str)`), with any
other value falling back to the default and one WARNING; integer parse for the
size, with a non-integer or <= 0 value falling back to the default and one
WARNING. Mirror the kind in conftest's `_stub_apply_yaml_bridge`
(`conftest.py:207-230`). Precedence stays with `_shared.yaml_env_setter`
(`_shared.py:395-445`): `.env`/secret wins over YAML.
These knobs are consumed by the ADAPTER — it reads `PlatformConfig.extra`
(`adapter.py:297-333`) and hands `extra` to the transport (`adapter.py:540-541`)
— not by "the transport's resolution chain" alone.

Semantics (ruling 7): `max_inbound_media_bytes` counts the image field's bytes;
<= 0 falls back to default with a WARNING (cap never disabled); the router
rejects whole messages over ~1 MB before the knob is consulted (documented).

### Drop-status surface — durable ledger

The agent-answerable claim needs a durable surface; today's `DropLogger` is
in-memory, rate-limited, unverified-signature-only, no size, no file path.

- Append-only JSONL at `<storage_path>/media-drops.jsonl`. `storage_path`
  resolves by A17's order (config `platforms.reticulum.storage_path` →
  `RETICULUM_STORAGE_PATH` env → legacy `RETICULUM_STORAGE` env → default
  `<home>/.reticulum-gateway/storage`); the exact path is named in the card and
  repeated in the live-row steps.
- One line per media drop from a **gated-in** sender: `ts`, `source_hash`,
  `kind`, `mime` (the SNIFFED MIME, not the wire word — bounds the line and
  avoids a wire-supplied string bloating it; `null` when no sniff ran:
  malformed shape, non-bytes payload, empty bytes, unsniffable bytes),
  `size_bytes` (the payload byte length; 0 when the payload is not bytes),
  `reason` (`oversize` / `non_image` / `malformed`), `drop_reply_sent`.
- Rotate at 1 MiB to `<path>.1` (single overwrite, one backup, bounded).
- The WARNING log line stays for the live log. Gated-out senders get no ledger
  line (existing drop discipline and A3 unchanged for them).
- Docs name `config/env.example` and `plugins/reticulum/config.yaml`
  explicitly.

### Drop-reply mechanics — no conflict with A3

A3 ships a canned rejection (`REJECTION_TEXT` = `⛔ Access not authorized.`,
literal at `spec.md:579-580` and `adapter.py:82`; tasks.md:198 carries it) to
non-allowlisted senders, per-destination cooldown default 300 s
(`spec.md:581-582`, `REJECT_COOLDOWN_DEFAULT_S` = 300.0 at `adapter.py:86`; the
env name is read at `adapter.py:1464-1466`, inside `:1459-1473`).
The `media_drop_reply` knob controls ONLY replies to media drops
(oversize/non-image/malformed) from senders that passed signature + ACL. A3's
rejection is untouched.

Mechanics (ruling 6): one short canned line per dropped message (proposed:
"image not processed — too large or unreadable"), on A3's lane, subject to the
per-source cooldown. The cooldown map is shared with A3's denial cooldown: the
same per-source map and 300 s window. The current rejection lane queues only
`source_hash` and hardcodes `self.REJECTION_TEXT` (`adapter.py:1533-1586`), so
the second canned line needs a widened queue item or helper. Check
`_cooldown_suppressed` (`adapter.py:1479`) BEFORE enqueue and arm
`_record_rejection` (`adapter.py:1512-1516`) after — a burst must not enqueue
up to `REJECT_QUEUE_MAX` (8) replies. Cooldown check lives in
`_handle_denied_inbound` (`adapter.py:742`), not `_send_rejection`.

### MIME policy (ruling 8)

`cache_image_from_bytes` returns only a path, takes the extension from the
caller, and never returns a MIME (`base.py:627`). The adapter sniffs via
`_sniff_mime_from_bytes` (`agent/image_routing.py:548`). That helper also
returns `image/tiff`, `image/x-icon`, `image/svg+xml`, which `_looks_like_image`
rejects (`base_image_sniff.py:8-19`) — so INTERSECT the sniffed MIME with the
funnel set (PNG/JPEG/GIF/WebP/BMP/HEIC/AVIF); do not accept any non-None sniff.
Map MIME → whitelisted extension; never from the wire word. `_looks_like_image`
only delegates to `_sniff_mime_from_bytes` for the ISO-BMFF branch
(`base_image_sniff.py:18`); PNG/JPEG/GIF/WebP/BMP magic is checked locally, so
"delegates to" overstates the helper. Unsniffable or not-in-funnel → drop per
the rulings.

## Phase 2 — audio + file attachments (ruled scope — follow-up card A40)

Shapes, LOCAL vs EXTERNAL marked:

- **Audio:** `FIELD_AUDIO = 0x07` (`LXMF.py:14`), value `[audio_mode, bytes]`
  (EXTERNAL client shape). `AM_*` mode constants (Codec2 `0x01`–`0x09`, Opus
  `0x10`–`0x19`, `AM_CUSTOM 0xFF`) are LOCAL (`LXMF.py:65-93`). Codec2 modes
  carry raw concatenated frames (no header/container); Opus `0x10` carries a
  complete Ogg Opus file. Client shape claims (Sideband `send_message(... audio=...)`,
  FireFly voice notes, Columba reads) are EXTERNAL.
- **Files:** `FIELD_FILE_ATTACHMENTS = 0x05` (`LXMF.py:12`), a list of
  `[name, bytes]` (EXTERNAL client shape); name is a str. Receivers MUST
  sanitize (`../` stripping — Sideband behavior, EXTERNAL). The pinned
  `LXMF.py` defines the constant; the router passes fields through unchanged
  (`LXMessage.py:377`, `:795-798` — LOCAL). Per-file caps clients use
  (~990,000 bytes in Loquax) are EXTERNAL.

Difficulty verdict (RULED): **files LOW** — same lenient field extraction; the
gateway already has a DOCUMENT path; a generic file-cache helper with sanitized
names; per-message cap rides the size knob. **audio MODERATE-provisional** —
extraction is trivial, but the cost is decode before STT. Opus (Ogg, `0x10`) is
near-free (STT backend handles Ogg). Codec2 raw frames need a decoder to
PCM/WAV; candidate `pycodec2` 4.1.1 (EXTERNAL: PyPI sdist-only, needs the
libcodec2 distro package, GitHub archived/unmaintained, Python >=3.10, numpy 2,
Codec2 1.2 compatible; Python 3.14 compatibility UNVERIFIED on this box) or a
vendored ctypes binding (MeshChatX 0BSD pattern). Phase-2 v1 ships Opus-only;
Codec2 frames drop per the rulings (WARNING + ledger) until a spike names a
decoder that builds on this box's Python 3.14. Audio difficulty stays
MODERATE-provisional until that spike lands.

Phase 2 rides the same knobs, gate order, and ledger.

## Build sketch

1. `transport.py` `_extract_inbound`: lenient `FIELD_IMAGE` read via
   `getattr(message, "fields", None)`; signature drop first (unchanged); payload
   widens per the event contract; build parsed OR rejected media records.
2. `adapter.py` `_normalize_inbound` / `_dispatch_inbound`: branch on payload
   type at the top, before `_is_new_session_command`; media path sets
   `MessageType.PHOTO` and populates `media_urls`/`media_types`/
   `media_filenames` via `cache_image_from_bytes`, size knob checked BEFORE
   caching; empty text kept only when media present; rejected record → drop path.
3. Drop/reply surface: WARNING + JSONL ledger line + optional canned reply
   (knob), gated-in senders only; A3 rejection untouched; widened queue item /
   helper for the second canned line; cooldown check before enqueue.
4. `registration.py` `_YAML_BRIDGE`: add both knobs (kind `str`, env names
   above); adapter parses bool/int explicitly; mirror kind in conftest
   `_stub_apply_yaml_bridge`.
5. Docs amendments IN THE SAME PR: `spec.md` §2 (`:62`), §8 (`:261`), §9
   (`:269`), §14 (`:572` + malformed-inbound wording + image/empty-caption
   exception; the media malformed drop path is the named exception to §14's
   "no reply to unparseable input" — WARNING + ledger + optional canned reply
   when `media_drop_reply` is true). `plan.md` §19.2 P-14 (`:161`) — retire
   "RNS `Resource` + LXMF hash pointer remains the roadmap" in favor of the
   standard field design; `README.md`, `plugins/reticulum/config.yaml`,
   `config/env.example` document both knobs (defaults, how to change, how to
   ask the agent about image status). Per AGENTS, spec + code + skill land
   together and `verification.md` gets a row per acceptance item; name the
   skill touched or state none applies.
6. Tests: extend the CI-stub conftest (`conftest.py:298-315` stubs
   `MessageType.TEXT` only and has no base cache helper; the `agent` package
   shell is registered only in the real-base branch, so the CI-stub branch must
   also stub `agent.image_routing._sniff_mime_from_bytes`, or the adapter imports
   it behind a seam). Pin gateway `platforms.base`/`event` import identity
   so `MessageType` comparisons are live. ADD new tests (no existing
   "_normalize_inbound empty-text rejection test" exists): dict-payload cases,
   malformed-record drop, ledger, reply mechanics. Existing tuple assertions
   (`test_inbound_authenticity.py:152/:158`) and `_dispatch_inbound`
   (`test_reticulum_adapter.py:2674`) stay green. A24 red-check applies (src/
   code added): committed tests, `--base` commit, raw verdict line in the PR body.
7. Live acceptance runs the PRE-ANALYSIS path on this box:
   `_decide_image_input_mode` returns `"text"` for the hecatev custom provider
   (not on models.dev), so native routing does not fire without a
   `supports_vision`/`image_input_mode` override; pre-analysis resolves to the
   hecatev main model. Check the reticulum lane's persisted `/model` override
   first. Sideband/RNode interop rows are manual.

## Acceptance

1. Given an allowlisted peer sends an image, When it lands, Then one `PHOTO`
   event carries the cached bytes and the agent answers from the pixels
   (pre-analysis path on this box; the hecatev custom provider resolves to the
   main model, so native routing needs the `supports_vision`/`image_input_mode`
   override).
2. Given an image with a caption, When it lands, Then one event carries both.
3. Given a valid PNG labelled with a bogus format word, When it lands, Then it
   is ACCEPTED — the sniff wins, the wire word never dictates accept/drop/
   extension (ruling 8).
4. Given the `FIELD_IMAGE` value is a bare `bytes` field (no `[format, bytes]`
   pair), When a valid image lands, Then it is accepted the same as the pair
   shape.
5. Given the image field's bytes over `max_inbound_media_bytes` (knob lowered in
   the test — the router's ~1 MB cap makes real over-1 MB transfers
   unreachable), When it lands, Then it drops per the rulings: WARNING + ledger
   line reason `oversize`; a canned reply only when `media_drop_reply` is true.
   A gated-out sender never gets a MEDIA-DROP reply; A3's denial is unchanged.
6. Given a malformed `FIELD_IMAGE` (wrong shape, non-bytes payload, empty
   bytes), When it lands, Then the whole message drops per the rulings with a
   ledger line reason `malformed`, no crash, no caption delivered.
7. Given a sniffed MIME outside the funnel set (e.g. TIFF/SVG) or unsniffable
   bytes, When it lands, Then it drops per the rulings, reason `non_image`.
8. Given a non-allowlisted or unverified sender with an image, When it lands,
   Then no cache write, no event, no media-drop reply, no media-ledger line;
   A3's rejection and the existing DropLogger unverified line are unchanged.
9. Given `content_as_string()` returns `None` (non-UTF-8 content), When the
   message carries an image, Then `text` is `""` and the image is kept; When it
   carries no media, Then the existing empty-text drop applies (unchanged).
10. Given `max_inbound_media_bytes` set to <= 0 or to a non-integer value, When
    the knob is read, Then it falls back to the default (1,000,000) with a
    WARNING — the cap is never disabled (ruling 7).
11. Given `media_drop_reply` set to a case-insensitive `true`/`false` string,
    When the knob is read, Then it parses to a bool (never `bool(str)`); an
    unrecognized value falls back to the default with a WARNING (ruling 7).
12. Given a burst of dropped images from one gated-in sender with
    `media_drop_reply` true, When the replies fire, Then at most one canned line
    per dropped message is sent, subject to the per-source 300 s cooldown — the
    cooldown map is shared with A3's denial cooldown (same per-source map and
    window); the cooldown is checked before enqueue and the rejection recorded
    after, so a burst does not enqueue up to `REJECT_QUEUE_MAX` (8) replies
    (ruling 6).
13. Given a dropped image, When the agent is asked "what happened to my image?",
    Then the ledger line carries `source_hash`, the sniffed `mime` (`null` when
    no sniff ran), `size_bytes`, `reason`, and `drop_reply_sent` — no bytes
    dumped — rotates at 1 MiB to one `.1` backup, and the agent reads it to
    answer.
14. Given a text-only message, When it lands, Then behavior is unchanged
    (existing tests pass untouched).
15. Given each new test, When run against its base via `scripts/red-check.sh`,
    Then it is shown red (A24) and the raw verdict line is pasted in the PR
    body; the conftest `_stub_apply_yaml_bridge` kind is mirrored for the two
    knobs; suite counts recorded real-base + CI-stub.
16. Given a real Sideband peer on a real RNode link, When it sends a real image,
    Then the agent describes it (manual interop row; `/model` override checked
    first; ledger path named in the steps).

## Decisions — ruled 2027-01-02 (operator: all rec)

1. **D2 scope split — RULED (rec):** A39 = image-in only; audio + files =
   phase-2 section here, follow-up card A40.
2. **Phase-2 difficulty — RULED (rec):** files LOW; audio MODERATE-provisional.
3. **Codec2 decoder — RULED (rec):** spike before any dependency; phase-2 v1
   ships Opus-only either way.
4. **Gate-order wording — RULED (rec):** invariant narrowed to side effects;
   parse deferral rejected.
5. **Drop-status surface — RULED (rec):** durable JSONL ledger; exact path named
   in the card.
6. **Drop-reply mechanics — RULED (rec):** A3 lane + per-source cooldown (300 s
   default), one canned line per dropped message, gated-in senders only; the
   cooldown map is shared with A3's denial cooldown.
7. **Knob semantics — RULED (rec):** bytes counted; <= 0 or an unparseable
   value falls back to default with a WARNING; router cap binds first.
8. **MIME policy — RULED (rec):** sniff from bytes, accept funnel-recognized
   formats, ext from sniff never from the wire word.
9. **Follow-up ownership — RULED (rec):** image-out and display names stay
   separate, unnumbered cards; A40 for audio+files.

## Status

Cut 2027-01-02 as card A39 (`tasks.md` "Card A39"). Build pending in a fresh
session on `step/A39-inbound-image-support`, one PR into `dev`.
