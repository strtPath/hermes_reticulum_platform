<!-- Part of the adapter feature bundle: docs/specs/adapter/.
     Each card is one branch and one PR into `dev`. Working sections live in plan.md.
-->

# Adapter implementation steps (split 2026-09-30)

The design spec (`docs/specs/adapter/spec.md`, §1-17) and the working decisions
that grew on top of it are split on purpose: the spec says *what the adapter is*, this file
says *what we build next*. Sections §18-21 of the old spec moved to `plan.md` intact (their text
governs; only their numbering changed into cards). Each card is one branch and one PR into
`dev`, so the review bot reviews one vertical change at a time.

Card anatomy: **Build** (one sentence), **Spec basis** (which design invariant it implements),
**Blocked by** (cards that must merge first), **Acceptance** (what proves it works; each item
is a Given/When/Then), **Status** (open / in-review / merged).

Peer rule that governs all cards: no spec content enters a card without the peer approving
it ("I want you to run everything by me"). A card whose acceptance depends on an open
decision (O-8, delivery bot choice) stays blocked, not guessed.

## Step index

| Card | Build | Blocked by | Acceptance (headline) | Status |
|---|---|---|---|---|
| A1 | Docs foundation: spec split, step cards, PII quarantine rule, findings docs, the registration `_bool_conv` fix | - | public sweep is clean; spec + cards reviewable | done |
| A2 | Automatic per-conversation context discovery; silence the dead step POST | A1 | resolved window == live n_ctx, no pin; log noise stops | closed (PR #14, merged 2026-10-12) |
| A3 | Automated ACL rejection (code gate, canned reply, zero model involvement) | A1 | unauthorized peer gets `⛔ Access not authorized.` and nothing else | closed (PR #16, merged 2026-10-24) |
| A4 | Command feedback: verify the gateway-handled commands on the mesh; send-failure truth as a WARNING | A1 | `/status`, `/resume`, `/new`→`yes` answered on the phone with zero adapter command code; failed LXMF delivery logs a WARNING | code in `dev` (merged 2026-11-21, PR #1; post-merge senior follow-ups same day); rows 1-3 phone exercise open |
| A5 | `/new` ack names new session id + auto-title — **dropped 2026-11-04 (peer)**; the ack is gateway-side and already carries the title | A4 | none; verification only | dropped |
| A6 | Tool-call visibility: declare the platform's display tier/overrides so the gateway's existing progress lane renders (low tier by default; mid-turn commentary kept on; `/verbose` is the gateway's command) | A4 | a 22-tool turn is no longer silent after the peer opts in with `/verbose`; mid-turn commentary reaches the peer; `/verbose off` truncates like the CLI | open (amended 2026-11-04) |
| A7 | YAML config hook (`apply_yaml_config_fn`), display name + announce interval as config keys | A1 | `config.yaml` keys work without env vars | merged 2026-11-28 (PR #15, squash `76d7696`); the live gateway-start row stays untested |
| A8 | Ship `approvals.timeout: 900` with LoRa rationale | A1 | mesh approvals survive LoRa latency | done |
| A9 | P-13 command audit — **dropped 2026-11-04 (peer)**; P-5/P-6 already superseded by gateway commands | A4 | none; no build | dropped |
| A10 | P-8 `/clarify` verification (source read done; live run outstanding) | A4 | `/clarify` resolves on the mesh or a findings doc proves the gateway gap | open (amended 2026-11-04) |
| A11 | Per-profile mesh identity + ACL profile-scoping: one shared parser; ACL + identity read profile-scoped via `platform_gate_env` | A3 | two profiles on one box carry different identities + trust lists; no raw `os.getenv` in the A3 read path | closed (guard PR #21; isolation proven live 2026-10-28: `build_profile_secret_scope` on both homes returns distinct trust lists, both fail-closed — see `docs/mesh-bridge-findings-2026-10-28-a11-profile-isolation.md`) |
| A12 | Stop false `⛔ Access not authorized.` after a busy-session inline command: the base leaves `_gateway_accepted` False on the inline-dispatch paths, so the adapter's D7 deny signal fires for an allowlisted peer | A3 | `/stop`, `/new` and a clarify answer mid-turn get their own ack and no rejection; a genuine gateway deny still logs a desync line and sends the canned reply | merged 2026-11-15 (PR #40, senior review 5/5 round 3); live `/stop` mesh confirmation still open |
| A13 | Retire the `platform_hint` line forbidding markdown, for a mesh that renders markdown and code blocks | - | the hint no longer forbids markdown; the bandwidth caveat survives | merged 2026-11-10 (PR #37) |
| A14 | A12 residue: inline paths that handle an event but send nothing (handler yields no text; the base swallows the inline-dispatch exception; queue-mode busy-text debounce parks the follow-up) still read as a D7 deny under A12's evidence rule | A12 | the upstream flag fix lands and the evidence rule retires, or an upstream-safe signal separates handled-but-silent from dropped; until then the documented silent-inline paths are known false-alarm surfaces | open, proposed 2026-11-14 |
| A15 | Real-base harness double-loads `gateway.platforms.event`, so `MessageType` comparisons inside `base.py` are dead in tests — a green-suite blind spot | - | four pinned identities sharing one module per name, real-base identity test node, and a bounded audit of the dead branches in verification.md | merged 2026-12-21 (PR #11, squash `ec06333`): built on `step/A15-event-single-load` off `dev@e4264a1`; 1 new test node; real-base 597/2/3, CI-stub 594/5/3; senior code GO 5/5 round 2; card rev 2 (D1-D4 ruled 2026-12-20) |
| A16 | `scripts/security-sweep.py` silently passes a nonexistent path argument, so `security-sweep.py origin/dev..HEAD` is a false green | - | nonexistent paths exit nonzero and a git-range-looking argument is honored or rejected loudly | code merged into dev 2026-11-21 (PR #2; same-day follow-up teaches the sweep to allow GitHub noreply author addresses) |
| A17 | One mesh identity per profile: per-profile default storage path and an identity collision refused once with a named error; `rnsd` and interfaces stay shared | - | two profiles on one box connect with distinct identities; the platform-default home's address does not change | merged 2026-12-22 (PR #13, squash `bef978d`; amended 2026-12-07: R-1a ownership carve, R-2 widened trigger; two-profile harness + verification in the PR) |
| A18 | `docs/skills/repo-navigation.md` is stale: its bundle line says "build cards A1-A10" while tasks.md has 31 index rows (through A38), its Branch model still calls `adapter` a live integration branch (deleted 2026-10-24), and its stale text still reads present-tense (`:24` "build cards A1-A10", `:33` "kept for the planned step pusher", `:51-53` the bridge answer, `:67-69` the `adapter` branch) | - | every path in the navigation table resolves in-tree; card and branch references match the tree | open, proposed 2026-11-21 (PR #3 review, finding F3) |
| A19 | License close-out per ADR-0002: pyproject still declares ranges (`rns>=1.5.4,<2.0`, `lxmf>=1.1.1,<2.0`) where the ADR decided exact pins, and the Reticulum License's field-of-use terms appear nowhere a user actually meets them — README's License section says only "MIT", install.sh never shows them, and the PyPI wheels carry no terms text. Vendoring audit 2026-11-21: zero RNS/LXMF source blobs across every committed path and object — re-runnable as `git log --remotes --name-only --pretty=format:` (paths only) or `git rev-list --objects --remotes`, each piped to the vendoring names grep spelled out in the acceptance list below → 0 — and across every local ref; keep it that way. | - | pins match uv.lock under `uv lock --check` plus a test; suite at the pinned pair with only the two named known reds; README and install.sh state the terms verbatim, test-grepped; both vendoring nets in the acceptance list below (content grep and names grep) stay empty | merged 2026-11-23 (PR #5, squash e75e6b0; senior GO 4/5 round 2, greptile 5/5; card landed 2026-11-21 in PR #4): pins applied as rns==1.6.1 / lxmf==1.3.1 (superseded in 0.4.0 by rns==1.6.2 / lxmf==1.3.2), terms in README + install.sh, both vendoring nets empty |
| A20 | `ReticulumTransport.__init__` accepts `storage_path` but never uses it, so every transport test that passes the kwarg believes it isolated storage while `os.makedirs` writes the default path under the developer's `HOME` — CI-stub runs at `HOME=/nonexistent` fail 28 tests that have nothing to do with the code under test | - | the kwarg reaches `self.storage_path` (chain order pinned), a started transport creates nothing under `$HOME`, the transport file is 0-failure at `HOME=/nonexistent` | merged 2026-11-25 (PR #7, squash c1dec26; senior GO 4/5 first pass with conditions, GO 5/5 second pass; greptile 5/5, threads auto-resolved): fold applied as `extra` > kwarg > env > default; sibling unwired arguments filed as issue #8 |
| A21 | `install.sh` hardcodes `${HOME}/.hermes`, so every other Hermes home (each profile is its own home, and the multiplexed gateway loads plugins from each) keeps whatever shim and `venv_path.txt` it had: observed 2026-11-26, the default home connected on the release checkout while a second profile connected on the retired one, each logging a happy `connected` line | - | a named home receives the shim, both `venv_path.txt` roots, the gate copy and the config writes; an existing user value survives; no-flag run is identical on home-scoped writes; a read-only drift check (`--check`) names stale and marker-less homes; non-default homes skip the archived unit; docs name the per-home marker. Homes consistent here; mesh identities stay distinct in A17 — until that lands a second profile still collides on `gateway_identity` (`tasks.md:808-810` records the collision; the field is named at `:798`, `:821`) | merged 2026-11-28 (PR #18, squash `d2a807b`); card landed 2026-11-27 (senior GO 4/5 fifth pass); named-home install, config writes and read-only `--check` shipped |
| A23 | Embedded transport lifecycle seams left by PR #20: `start()` does not gate on `Transport._should_run`; no test drives `stop()` as a shared-instance client; the fake uses an RLock and a "/"-joined `expand_name` and never starts the transport in its constructor; the stale-destination warning does not name the storage path | - | a stopped daemon is refused rather than reported connected; the shared-instance stop() contract is pinned by a test; the fake matches RNS 1.6.1 (plain `Lock`, dotted `expand_name`, constructor starts the transport); the sweep warning names the profile's storage path | merged 2026-12-02 (PR #28, squash `d50ea79`): built on `step/A23-transport-lifecycle` off dev@`acbc6e1`, rebased onto the A24 merge; collected 518 (509 + 9 new); real-base 513 passed / 2 skipped / 3 deselected, CI-stub 511 / 4 / 3; review round 1 GO 4/5, its five applicable items folded |
| A24 | The suite's answer depends on the operator's environment: `test_sd_notify_sends_to_socket` binds a UNIX socket under `tmp_path` and dies `AF_UNIX path too long` on any `TMPDIR` over ~39 characters, and `TestParityWithInstalledGateway` fails where our table carries names the installed gateway does not register (10 `browser_*` no longer registered upstream but still named in the gateway's hardcoded lists, 5 `yb_*` whose plugin is absent here). Meanwhile nothing requires a new test to be seen red | - | default `pytest tests/ -q` exits 0 on a box with a long `TMPDIR` and a divergent registry; the parity drift check still runs on demand via `-m ambient` and is provably not weakened; `scripts/red-check.sh <node> --base <commit>` shows a committed fix's test red against the base it is given, without touching the real tree | merged 2026-12-02 (PR #27, squash `2bb58ba`); one PR from `step/A24-suite-honesty`: registered `ambient` marker with `-m "not ambient"` in `addopts` plus `--strict-markers`, `scripts/red-check.sh` with `--self-test`, the AGENTS.md rule; row 1 retired with A30 (its test left with `test_core`'s bridge tests), row 7 re-measured at `acbc6e1` |
| A30 | The archived standalone bridge still ships: `src/hermes_reticulum/bridge/` is 13 modules plus a README (5,633 lines) behind the `hermes-reticulum` console script, 14 of the 31 test files exercise it, and every agent that opens the tree meets two implementations of one feature. Nothing in `plugin/` or `core/` imports it | - | `dev` carries no bridge code and `hermes-reticulum` prints one sentence naming the archive branch instead of a traceback; the last 0.3.x tree is reachable on an archive branch with an annotated tag; the seven files that document or invoke it name the archive instead | merged 2026-11-30 (PR #24, squash `b1b9aee`): built on `step/A30-retire-bridge`, collected 509; the one real-base red was the A24 parity drift, fenced by PR #27 |
| A31 | Per-profile mesh bring-up: `install.sh` enables the platform in a named home and writes no storage path, no display name and no allowlist, so a second profile on one box silently shares the default identity — while QUICKSTART already promises the scoped env the installer does not write | - (A21 shipped, `d2a807b`/PR #18) | the installer finds the homes it offers (broken, absent, enabled with no own storage path, or enabled with no announce name), offers them (all / choose each), and on acceptance writes each home's own `.env` block and the announce name the operator typed (never a default); declined and disabled homes get neither block nor entries but are named with the identity they share, `--check` names homes resolving one path, `--enable-mesh` gives any single home its own identity, and README/QUICKSTART carry the two-profile section | merged 2026-12-03 (PR #31, squash `ad48568`): built on `step/A31-per-profile-mesh-bringup` off `dev@d50ea79`; installer sweep + `--enable-mesh` + D5 resolver + operator docs; collected 550 (518 at base); real-base 545 passed / 2 skipped / 3 deselected, CI-stub 543 passed / 4 skipped / 3 deselected; rows 1-9, 11-13 PASS, row 10 BLOCKED on A17 |
| A32 | A home enabled through `plugins.enabled` with no `RETICULUM_DISPLAY_NAME` announces as the package name: the empty case falls through to `Hermes for Reticulum` in `plugin/transport.py:286-290`, `plugin/adapter.py:309` and `config/env.example:9`, and `start()` announces unconditionally | - | an unnamed node registers its destination and announces nothing; the WARNING names the setting and storage path; a name set before or after start is what puts it on the mesh; the package default leaves the substitution sites and the example | merged 2026-12-04 (PR #33, merge commit `53507c8`); real-base 552/2/3, CI-stub 550/4/3 |
| A33 | The embedded-transport scenario child survives a SIGKILLed pytest parent: it reparents to `systemd --user` and runs until SIGKILL (orphans found on 2026-12-02 and again on 2026-12-03, one 31 h old) | - | a killed parent leaves no child behind; the frozen base arm is the mechanism-absent control; the fixed child exits on its own, on SIGTERM in the blocked-exit state, and at its own deadline; cleanup runs before every `os._exit` | merged 2026-12-04 (PR #34, merge commit `869919d`); ruled D1-D3; real-base 562/2/3, CI-stub 560/4/3 |
| A34 | `install.sh --venv venv` writes a relative venv root into `plugins/reticulum/venv_path.txt` (the src line is absolute), and the shim puts both on `sys.path` unresolved; the gateway's CWD (systemd `WorkingDirectory` = HERMES_HOME when it exists, else the gateway install root) loses the venv's RNS/LXMF, and the adapter either fails its import (a WARNING) or runs on the wrong deps. `--check` validates the same line against its own CWD, so a dead install can print `✓ No drift` | - | relative `--venv` resolves against the invocation CWD before the marker is written, including a not-yet-created venv; `--check` flags a relative marker root as drift; help text stops calling `./venv` the default; temp-venv tests and a frozen-base red arm | merged 2026-12-06 (PR #39, squash `c796312`): built on `step/A34-relative-venv-marker` off `dev@488e730`; seven new tests; real-base 571/2/3, CI-stub 569/4/3; GO 4/5 at `acddf8d` (N1-N6 non-blocking; N3/N4 carded as A36, N1 reserved as A37) |
| A35 | A deleted profile's leftover home (`profiles/<name>` plus the `profiles/.deleted/<name>` tombstone) is reported and installed as if it were live: `--check` prints `[enabled]` + `✓ No drift`, the sweep calls it `already set up` or offers it, a single-home install writes into it — while Hermes itself prints `delete incomplete` and refuses to serve it | A34 | tombstoned named-profile homes are classified and named by the installer: `--check` (root and home-as-root) exits nonzero when enabled, the sweep reports `deleted profile (not offered)` in both arms, both explicit write paths refuse; README/QUICKSTART gain `hermes profile create` and the finish-delete/rename recovery | merged 2026-12-07 (PR #43, squash `b166ce3`): built on `step/A35-tombstoned-profile-homes` off `dev@ecf6412`, rebased onto A36; eight new tests; real-base 579/2/3, CI-stub 577/4/3; review GO 4/5 round 1, all six items closed in round 2 |
| A36 | A34's seven rows stay green against an anchor moved ahead of the named-home refusal and against one stripped of its `INSTALL_MODE=venv` guard (both wrong variants 7/7), and `install.sh:1235` still calls `./venv` the default after A34 fixed the help line | A34 (PR #39); A35 shares `tests/test_install_sh.py` and `install.sh` (rebase, not a block) | the refused-install and `--global` rows each go red under their mutant, and no `./venv` default remains in `install.sh` | merged 2026-12-07 (PR #42, squash `234f66e`): built on `step/A36-a34-test-guards` off `dev@ecf6412`; two guard rows + license comment; review GO 4/5 (five non-blocking nits carried) |
| A38 | `install.sh` picks the venv interpreter by PATH order (`install.sh:399-412`), with no `--python` and no check against the interpreter that will host the gateway; the shim then adds every `lib/python*/site-packages` (`plugins/reticulum/__init__.py:69-77`), so a 3.11 venv inside a 3.14 gateway mixes ABI trees and the platform silently fails to register | - | `--python` builds on the named interpreter, a missing/old one fails before writing, the chosen interpreter is reported, and the shim warns once when its marker's site-packages minor differs from the running gateway | merged 2026-12-20 (PR #8, squash `dcda6cf`): built on `step/A38-venv-interpreter` off `dev@32859c7`; 15 new tests; real-base 596/2/3, CI-stub 594/4/3; senior GO 4/5 round 2 (round 1 NO-GO: empty `--python`, version-display ruling) |
| A39 | Inbound image support: an image a peer attaches to a mesh DM is decoded on inbound and routed into the gateway's vision path, so the agent answers from the pixels; oversized, malformed, or non-image media is dropped (WARNING + a durable ledger line) rather than delivered, and a knob adds one canned reply | A3, A7, A15, A24 (all merged) | an allowlisted peer's image lands as one PHOTO event the agent describes; a bogus format word is accepted on the sniff; oversize/malformed/non-image drops with a ledger line; no A3 collision; the agent can report what happened to a dropped image | open, proposed 2027-01-02 (all nine decisions ruled 2027-01-02; spec `a39-spec.md`) |

## Cross-cutting constraint: no interactive UI over LXMF

LXMF carries text only — no buttons, no inline keyboards, no interaction prompts.
Anything that asks the peer to pick from options must be spec'd as a text exchange:
the adapter sends a numbered/plain-text prompt, the peer replies in text, a follow-up
message resolves it. Verified live 2026-10-28: `/new` needed `approvals.timeout` /
autoapprove to start a new conversation, and interactive approval/clarify flows cannot
render on the mesh. A4/A6/A10 must be designed against this (A10 in particular: a
`/clarify` prompt that waits for an unrenderable button is a stuck turn).

## Where the moved sections live

Sections 18-21 of the old spec moved to `plan.md` (this bundle), under their own headings:
**18 (context overflow)**, **19 (feature parity delta)**, **20 (command feedback)**,
**21 (session rulings)**. Cards cite them directly. The cards are the build units; the moved
sections remain the governing text they were written from.

Open decisions O-7 and O-8 stay where they were, in the design spec's §15 open-decision list
(`docs/specs/adapter/spec.md`); card A4 closes O-8. O-7's decided text stands, but the card that
would have implemented it (A5) was dropped 2026-11-04 — the ack turned out to be gateway-side.
See the A5 card record.

## Un-carded by peer decision

Parked, not forgotten: cron-over-RNS delivery vehicle (community LXMF bot note, §21.3 item 8
in `plan.md`), `standalone_sender_fn` design question, P-2 `/steps`, P-3
`/hold`/`/go`, P-4 `/pause`/`/resume`, P-9 gateway watchdog, P-14 media
(inbound image support below). (The RNS version pin,
long parked here as "§14", is carded now — A19; the §14 pointer was a
misreference, the licensing section is §11.)

**Owner request 2026-10-28 — spec pass next:** inbound image support (P-14 media,
image-in half): a client attaches an image to a mesh DM; the adapter carries it
(base64 in-band vs the standing RNS `Resource` + LXMF hash-pointer design, §19.2),
decodes on inbound, and hands it to the model's vision path. The inbound path is
currently text-only — no image/media handling in `adapter.py`/`transport.py`.
Companion item: identity display-name resolution — `IdentityMap` (spec §4) exists
but is unseeded (`IdentityMap()` built empty; `set_name` has no live call path),
so peers surface as raw 32-hex hashes only. Spec either an `.env` seed
(hash→name) or announce-callback name learning, so a multi-identity ACL is
humanly distinguishable (each identity is already its own `chat_id`/session —
only the names are missing).

## Bridge archival (2026-10-28) — superseded by A30 retirement

History. The 2026-10-28 note moved the standalone bridge to
`src/hermes_reticulum/bridge/` and kept it for existing deployments with no new
features; the plugin in `plugin/` was the direction of travel. **A30 has since
retired that package:** merged 2026-11-30 (PR #24, squash `b1b9aee`), it removed
`src/hermes_reticulum/bridge/` (13 modules plus its README) and the eleven
bridge test files from `dev`, left `hermes-reticulum` as a one-sentence shim
that exits 2, and preserved the last 0.3.x tree on branch
`archive/hermes-reticulum-bridge` with annotated tag `bridge-archive-v0.3.1`.
There is no `src/hermes_reticulum/bridge/` in this tree
(`git ls-tree -r --name-only HEAD -- src/hermes_reticulum/bridge` prints
nothing); `plugin/` is the only supported path. See README.md "The retired
standalone bridge" and AGENTS.md Layout for the fetch line.

## Card A1: Docs foundation

**Build:** Split the spec (design §1-17 stays; working sections become these cards), add the
PII quarantine rule in this card, land the findings docs and roadmap banner, and the one registration
boolean fix.
**Spec basis:** §16 invariants; the findings doc `docs/findings-2026-09-30-session-management-
and-telegram-parity.md`.
**Blocked by:** nothing.
**Acceptance:**
- Given every tracked and untracked visible file, When the pre-push sweep runs (hash-shaped
  strings, host:port endpoints, numeric account/session ids, `-----BEGIN` headers), Then zero
  non-synthetic hits remain.
- Given a reader new to the repo, When they read spec §1-17 then this file, Then every open
  decision and every planned build is findable without reading 1,100 lines of history.

### The PII quarantine rule (card A1's security content)

Recurring failure mode: docs written from live log excerpts or live command output carry real
peer destination hashes, real session ids, and real account ids into files that outlive the
session. Two live leaks were found and redacted on 2026-09-30 (a numeric chat id quoted from a
gateway log line; a session id quoted as an example), and one remains in committed §19.2
(a hook docstring quoting a real peer hash in a "do not copy verbatim" example, now marked
synthetic).

Rules, all enforced *before writing*, not during the push sweep:

1. **Docs never quote raw identity values.** Identity values (32-hex destination hashes,
   display names, session row ids, account/chat ids) get a label at the point of writing:
   `<peer-A>`, `<session-id>`, `<chat_id>`. The mapping lives nowhere in the repo.
2. **Log excerpts are redacted on paste**, the same rule the gateway's own sanitizer applies
   to outbound text (destination hashes scrubbed at the display boundary, `redact.py`
   `_IDENT_PATTERNS`), extended to session ids and numeric account ids.
3. **Session ids count as fingerprint material.** A session id is 8 random hex characters;
   8-hex strings are fingerprintable and fall under the same 32-hex quarantine.
4. **Pre-push gate stays and grows**: the repo has no committed sweep script yet (the
   2026-09-15 quarantine ran ad-hoc). Card A1 adds a tracked `scripts/security-sweep.py`
   that walks every tracked and untracked visible file for: 32-hex identity values, other
   hash-shaped runs (8+ hex), host:port endpoints, `-----BEGIN` headers, and 9-11 digit
   numeric ids, with a synthetic-allowlist (`aabbccdd`, `deadbeef`, `0badc0de`,
   `abcd1234`, zero-filled placeholders). Non-synthetic hits exit non-zero, so no push
   happens until they are redacted. Plus a **pre-write habit**: when a doc quotes a log line
   or command output, sanitize first, then paste.
5. **Open decision (peer):** whether identity values also get scrubbed from *gateway-visible
   log lines* at the log boundary (`--redact-pii` exists but is opt-in), so docs quoted from
   logs are clean by construction. This touches the logging story and awaits the peer's
   ruling before it becomes a card.

**Status:** done (index); git history: `4f762ab` (A1 docs foundation, upstream #13).

## Card A2: Automatic context discovery + step-POST noise

**Build:** Leave `model.context_length` unset; the gateway's automatic discovery chain
(custom-endpoint `/models` probe, llama.cpp `/props` local probe, `model@base_url` disk
cache, live re-probe on cached entries) is the design — verified working on the live
endpoint (2026-10-08: installed resolver returned the live `n_ctx` exactly). Add a small
adapter-side verification: compare the resolved window against the endpoint-reported
`n_ctx` and log one warning line on disagreement, in a pure module. Operator ruling
2026-10-08: the adapter must find the context automatically per conversation, not rely on
a manual pin. Separately: stop the `mesh-tool-events` *hook*'s step POSTs to the deleted
control server by gating both `_post` call sites on a single "control server configured?"
predicate (`HERMES_MESH_CONTROL_URL` unset/empty/invalid ⇒ no-op). Do NOT touch the
`mesh-tool-gate` pre-exec plugin — different component (see `a2-spec.md` §4 sibling
invariants).
**Spec basis:** `a2-spec.md` v2 (root causes: silent probe-down to the 256K fallback; dead
POST flood); invariant: the adapter never asserts a context window it has not verified
against the serving endpoint — verification, not a number, is the adapter's job.
**Blocked by:** A1 (config docs land first).
**Acceptance:**
- Given `model.context_length` unset and a live llama.cpp endpoint, When a conversation's
  turn resolves its window, Then the resolved value equals the endpoint's live `n_ctx`
  (`/props` and `/v1/models` `meta.n_ctx`), and a turn sized near the window compresses
  instead of truncating.
- Given a stub endpoint reporting `n_ctx` far below the resolved window, When the adapter
  verification runs, Then exactly one disagreement warning appears (red-before: today no
  comparison exists, so none appears).
- Given the adapter model running (no bridge control server), When a guarded turn executes,
  Then zero `Connection refused` lines appear from step pushes.

**Status:** closed (index: merged upstream PR #14, 2026-10-12; squash `9d986e9`).

## Card A3: Automated ACL rejection

**Build:** Inbound from a peer outside the allowlist gets the canned automated rejection
(`⛔ Access not authorized.`, the original bridge's `core/acl.py` + `cli.py` behaviour),
returned by adapter code before any model involvement.
**Spec basis:** peer ruling 2026-09-30 (§21.3 item 3 in `plan.md`): "if they're not
authorized, don't leave it to the model to try to figure it out and get prompt injected."
Security invariant: an unauthorized peer's text never enters a prompt, a system note, or a
model-visible log lane. Supersedes the silent-drop behaviour documented in §17.8.
**Blocked by:** A1.
**Acceptance:**
- Given a peer hash absent from the allowlist, When it sends any text, Then it receives
  exactly the canned rejection and no Hermes turn runs (gateway logs show no session touch).
- Given the rejection path, When its logs are swept, Then the unauthorized peer's message text
  appears nowhere in gateway-visible output.
- Open sub-question for the peer (carried from §15): the rejection is a liveness oracle by
  design (a stranger learns a destination exists). Peer ruling accepts this trade for UX
  clarity; recorded, not re-litigated.

**Status:** closed (index: merged upstream PR #16, 2026-10-24; squash `f879ff7`).

## Card A4: Command feedback + send truth

**Build:** Phone-exercise `/status`, `/resume`, and the `/new` confirm→`yes` cycle (gateway
commands, no adapter code); make the delivery tracker log WARNING when a send is lost.
`mesh_terse()` for the confirm body is **dropped** — see the amendment below.
**Spec basis:** old §20 (mechanism verified from source; gateway core untouched; ride the base
`send_slash_confirm` / `send_clarify` defaults).
**Blocked by:** A1.
**Acceptance:**
- Given the phone on the mesh, When `/status` is sent, Then a reply packet is observed on the
  peer side (not just a gateway "response ready" log line).
- Given the phone on the mesh, When `/resume` is sent, Then the gateway's session listing / picker
  text arrives and the named session becomes current.
- Given the phone on the mesh, When `/new` is sent and the peer replies `yes`, Then the reset
  runs and the peer sees the gateway's ack (`gateway.reset.header_titled`, title only). The
  session id, if wanted, comes from `/status` — the dropped card A5 covered that.
- Given a send whose LXMF delivery fails, When the failure callback runs, Then the send is
  reported failed and a **WARNING** names the lost delivery.

**Amendment 2026-11-04 — command dispatch is gateway-side, so most of this card is verification.**

Verified against the installed gateway source:

- `MessageEvent.allow_gateway_control` defaults to `True` (`gateway/platforms/event.py:121`) and
  `MessageEvent.is_command()` is gated on it (`:178`). The adapter builds the event without
  setting the field (`src/hermes_reticulum/plugin/adapter.py:556`), so commands are allowed by
  default, and `adapter.deliver_inbound` deliberately delegates to the gateway's
  `handle_message` (`adapter.py:590`), which coerces and routes on the same flag
  (`gateway/platforms/base.py:3941`).
- `/status` (`hermes_cli/commands.py:170`, handler `gateway/slash_commands_status.py:242`),
  `/resume` (`hermes_cli/commands.py:182`, handler `gateway/slash_commands_session.py:1054`),
  `/new` (`hermes_cli/commands.py:87`), `/retry` (`:100`) and `/verbose` (`:208`) are all
  non-`cli_only`, so every one of them is dispatched for this platform with no adapter code.
- The confirm reply works as the card assumed: `_hm_slash_confirm_reply` runs on the inbound
  path (`gateway/run_inbound.py:1150`) and bare `yes` resolves to `once` because it is in
  `approval.inputs.confirm_once` (`locales/en.yaml:23`).

Consequence — `mesh_terse()` cannot do what the card asked. The adapter never composes the
confirm body: the gateway formats it (`gateway/run_busy.py:1578`) and, because the adapter does
not override `send_slash_confirm`, the base returns `SendResult(success=False, "Not supported")`
(`gateway/platforms/base.py:2820`) and the gateway replies with that same message text
(`gateway/run_busy.py:1673`). The adapter receives only the finished locale string, so a
terse re-render would mean parsing a translated, locale-dependent block to recover the detail
— brittle, and the detail line is the part the peer must actually read.

Measured cost of leaving it: 288 rendered characters for `/new` (`locales/en.yaml:794`,
counted 2026-11-04), i.e. one LXMF packet, well inside this platform's 1024-byte
`max_message_length`. Accepting the gateway's text as-is therefore costs one packet, not the
card's assumed multi-line flood. The locale's `**bold**` markdown was the remaining worry (a
client that renders it literally shows the markers); the ruling below settles that for the
clients in use.

What the peer actually sees today, for `/new`:

```
⚠️ **Confirm /new**

This clears the current conversation history.

Choose:
• **Approve Once** — proceed this time only
• **Always Approve** — proceed and silence this prompt permanently
• **Cancel** — keep current conversation

_Text fallback: reply `/approve`, `/always`, or `/cancel`._
```

Three dispositions were open; **ruled 2026-11-04 (peer): leave it as the Hermes default.** Reticulum
clients mostly render markdown and code blocks, so the `**`/`_` markers are not a defect on this
platform, and the menu text is the same one every other platform shows. Options 2 (a gateway
`detail` argument) and 3 (a plugin locale pack) are not taken; each would be its own card if
they are ever wanted.

**Follow-up defect this ruling exposes (proposed card A13, awaiting peer ruling):** the platform's
registration tells the model the opposite of the ruling above —
`src/hermes_reticulum/plugin/registration.py:147-151` passes a `platform_hint` reading "Messages
are plain text only — no markdown formatting". If clients render markdown, that hint suppresses
formatting the peer could actually read (code blocks in particular). Fixing the hint is one string
but it changes model behaviour on every mesh turn, so it is carded, not slipped into A4.

**Remaining code in this card:** the WARNING level. `_handle_outbound_failure` logged at INFO
and the FAILED *state receipt* path (`_handle_outbound_outcome`) logged the same event at INFO
as a success receipt would; both now log WARNING naming the lost delivery (destination + payload
snippet), with the DELIVERED path pinned below WARNING. Shipped on branch
`step/A4-send-warning` (tests `test_a4_01`-`test_a4_03`, red-before recorded in
`verification.md`); rows 1-3 remain a phone exercise, no adapter code. The 2026-11-18 phone
attempt is parked with its evidence in the A4 live-run note in `verification.md` (suspected
client-side slash-command interception masking the gateway dispatch; peer deferred the follow-up).

**Status:** code in `dev` (index: merged PR #1, 2026-11-21; post-merge senior follow-ups same day; merge commit `ea17cd2`); rows 1-3 phone exercise open.

## Card A5: `/new` ack with session id + title — DROPPED 2026-11-04

**Status:** dropped by peer decision. No build, no branch, no PR. Kept as a record so the card is
not re-proposed from the old parity table.

The card assumed the adapter composes the `/new` ack. It does not — the gateway does
(`gateway/slash_commands_session.py:242`, `:283`). What the gateway's ack actually carries:

- title: yes — `gateway.reset.header_titled: "✨ New session started: {title}"` (`:283`), with the
  untitled fallback `gateway.reset.header_new: "✨ New session started!"` (`:242`).
- session id: **no**. Nothing in either string names it.

The id is available on demand: `/status` returns `gateway.status.session_id`
(`gateway/slash_commands_status.py:242-300`), and `/resume` lists titled sessions
(`gateway/slash_commands_session.py:1054-1071`). So the peer's stated goal — "a new session ID or
name so that you can go back to it" — is served by the gateway without adapter code.

O-7 (`docs/specs/adapter/spec.md:575`) stays decided: the ack should name the id and title. The
title half is implemented gateway-side; the id half is not. If the peer still wants the id in the
ack itself, that is a **gateway** card, not an adapter build — the adapter cannot reach the text.

## Card A6: Tool visibility (P-1) + `/verbose` (P-7)

**Build:** Declare the platform's display defaults (`display_tier` + `display_overrides`) on the
`PlatformEntry` so the gateway's existing tool-progress lane renders correctly for Reticulum;
add the `display.tool_progress_command` check/prompt to `install.sh`; verify emoji/truncation
parity. Do **not** build a step pusher — see the amendment.
**Spec basis:** peer rulings: auto title gen (already gateway-side), "verbose on, should be
like the cli default, otherwise truncated like the cli does."
**Blocked by:** A4.
**Acceptance:**
- Given a turn with 22 tool calls, When it runs on the mesh with the peer having run `/verbose`
  to turn progress on, Then the peer sees tool-call progress like the CLI sees it.
- Given `/verbose off`, When a turn runs, Then recaps arrive in the truncated form.
- Given the adapter's tool emoji table, When the gateway's own label table is compared, Then
  the same tool maps to the same emoji (`tests/test_tool_emoji.py:139
  TestParityWithInstalledGateway`).
- Given a `~/.hermes/config.yaml` with no `display.tool_progress_command`, When `install.sh` runs
  interactively, Then it asks once and writes the key only if the answer is yes.
- Given a config that already carries `display.tool_progress_command` (either value), When
  `install.sh` runs, Then no prompt appears and the existing value is unchanged.
- Given an install whose stdin is not a TTY, When `install.sh` runs, Then it does not block, does
  not write the key, and prints the YAML snippet to paste.

**Amendment 2026-11-04 — the progress lane already exists in the gateway, and it is the pusher.**

Verified against the installed gateway source:

- Tool progress is resolved per platform from `display.platforms.<platform>.tool_progress`
  (`gateway/run_turn.py:872`, `gateway/run_turn.py:912`) and delivered by the gateway's own
  progress renderer through **the adapter's ordinary `send()`**
  (`gateway/run_turn_progress.py:626`). `/verbose` cycles that same setting
  (`hermes_cli/commands.py:208`). Nothing needs to consume tool events in the adapter.
- What is actually missing is only the declaration: `ctx.register_platform(...)` in
  `src/hermes_reticulum/plugin/registration.py:134-158` passes no `display_tier` and no
  `display_overrides`, although `PlatformEntry` supports both
  (`gateway/platform_registry.py:117`, `:121`). With neither set, the resolver falls through to
  `_GLOBAL_DEFAULTS` (`gateway/display_config.py:18`): `tool_progress: "all"` and
  `tool_progress_grouping: "accumulate"`.
- `accumulate` sets `can_edit` true (`gateway/run_turn_progress.py:591`), so the gateway calls
  `edit_message`, which this adapter inherits unmodified from the base and which returns
  `SendResult(success=False, "Not supported")` (`gateway/platforms/base.py:2650`). The renderer
  then falls back to sending anew — the extra chatter and duplicate bubbles the 2026-10-26 live
  run suppressed with a *user-side* `display.platforms.reticulum.tool_progress: false`
  (`docs/mesh-bridge-findings-2026-10-26-adapter-live-delivery-one-shot.md`). A per-platform
  declaration fixes it at the source instead of in one operator's config.

**Ruled 2026-11-04 (peer): tool progress is `low` by default.** The registration declares
`display_tier: "low"` (full override block below), so the peer opts in with `/verbose` rather
than every mesh turn carrying progress packets.

What `_TIER_LOW` turns off (`gateway/display_config.py:45-48`, inherited from `_TIER_HIGH`):
`tool_progress: "off"`, `streaming: False`, `interim_assistant_messages: False`,
`long_running_notifications: False`, `busy_ack_detail: False`; `tool_preview_length` would
inherit `40` from the HIGH tier, which is why the override sets it to `0`. Command acks and turn
replies are unaffected.

**Ruled 2026-11-04 (peer), separately: keep `interim_assistant_messages` ON.** That is the
mid-turn commentary the model writes alongside a tool call — the "let me check X first" prose the
CLI shows while work is running. The agent emits it per tool round
(`agent/stream_delivery.py:231`, called from `agent/turn_tool_round.py:158` after the row is
persisted), and the gateway delivers each segment as its own message
(`gateway/run_turn_runner.py:322-346` → `stream_consumer.on_commentary` or `_send_status_text`).
It is genuinely useful for following a long turn, so the LOW tier's `False` is overridden back to
`True`:

```
display_tier: "low"
display_overrides: {"tool_progress_grouping": "separate",
                     "tool_preview_length": 0,
                     "interim_assistant_messages": True}
```

Accepted cost, recorded so nobody rediscoveres it as a bug: each commentary segment is its own
`send()`, so a chatty model on a 22-tool turn can add a packet per tool round on top of the final
reply. That is the trade the ruling takes — the peer sees progress instead of silence.

**Blocker found while recording the ruling — `/verbose` is gated off for messaging chats.**
`_handle_verbose_command` writes `display.platforms.<platform>.tool_progress` and persists it
(`gateway/slash_commands.py:975-1009`), but for a chat with no local live session it first
checks `display.tool_progress_command` (default **off**, `gateway/slash_commands.py:986`) and
returns the "not enabled" string when unset. So with the tier shipped and nothing else, a mesh
peer cannot turn progress on: A6's opt-in half is unreachable and row 1 below can only pass
after an operator-side config edit.

`display.tool_progress_command` is a top-level key, so a plugin cannot set it from its own
subtree — it lands the same way `approvals.timeout` does (A8): through `install.sh` / the
shipped config.

The gate is applied twice from the same key, so one flip satisfies both: the registry drops a
`cli_only` command unless its `gateway_config_gate` dotpath is truthy
(`hermes_cli/commands.py:208-209`, gate logic `:504-523`), and the handler re-checks it and
returns "not enabled" for a messaging chat (`gateway/slash_commands.py:986`). Default is `False`
(`hermes_cli/config_defaults.py:913`).

**Ruled 2026-11-04 (peer): ship the key through `install.sh`, and ask the installer.** The
installer checks `display.tool_progress_command` in `~/.hermes/config.yaml` first; if the key is
already present, its value is left alone (the same "an existing user value is left alone"
convention the script already applies to `approvals.timeout`). If the key is absent, the
installer prompts once, and only writes it when the answer is yes. Declining leaves the key
absent — the gateway default (`False`) stands and `/verbose` stays unavailable on the mesh.

Two implementation constraints found while reading `install.sh` — both belong to the build, not
to the design:

- The script has **three** config write paths and each `raise SystemExit(0)`s as soon as its own
  keys look satisfied: append-everything (`install.sh:221-236`), append-plugins-only when an
  `approvals:` block already exists (`:238-249`), and the YAML round-trip (`:253-307`, whose own
  early exit is `:283-285`). The append paths test only for `plugins:` and `approvals:`, so
  appending a top-level `display:` block into a file that already has one would duplicate the
  key — a YAML error. The display check has to join each branch's condition, not be added after
  the early exits.
- The script contains **no prompts today** (no `read`, no `input()`) and its documented
  invocation is `bash install.sh` from a checkout (`README.md:74`, `:101`), where stdin is the
  terminal — but a piped or CI install would hit EOF on a bare `input()`.
- The config editor is a Python here-document (`install.sh:197`, `<<'PYEOF'`), so **its stdin is
  the script body, not the terminal**: `sys.stdin.isatty()` inside that block is always false,
  and a bare `input()` there would consume the rest of the script rather than the user's answer.
  The interactivity check therefore belongs in bash before the here-document (`[ -t 0 ]`),
  passed in as argv/env, and the prompt itself must read `/dev/tty`; a missing `/dev/tty` means
  non-interactive. (Greptile raised this on #36; the correction is its finding.)

**Ruled 2026-11-04 (peer): a non-interactive install skips the prompt.** No answer means no key:
leave the default (`False`), and print the three-line YAML snippet for the user to paste if they
want `/verbose` later. Nothing is enabled unattended — turning a gateway command on without
anyone asking is the one outcome this rule exists to prevent.

**What the emoji half becomes:** the peer ruling asked the step push posts to use "the same
registry Telegram/CLI use". Under gateway rendering the emoji come from the gateway's own display
layer, so the requirement collapses into the parity check already in the tree
(`tests/test_tool_emoji.py:139`), not into adapter-side lookup code.

**Status:** open (index: amended 2026-11-04).

## Card A7: YAML config hook

**Build:** Register `apply_yaml_config_fn` on the platform entry; `display_name` and
`announce_interval` become `config.yaml` keys under `platforms.reticulum`.
**Spec basis:** §12, §17.5 (env-only config is a known gap that must close before public
plugin shipping).
**Blocked by:** A1.
**Acceptance:** Given a fresh checkout with only `config.yaml` set (no env vars), When the
gateway starts, Then the adapter announces with the configured display name and cadence.
**Progress:** the transport receives `PlatformConfig.extra` (`connect()` passes it), so a
setting that reaches the adapter is no longer dropped before the transport; the
`apply_yaml_config_fn` registration landed with the merge below.
**Status:** merged 2026-11-28 (PR #15, squash `76d7696`); branch off dev@`91f97f0`. Hook registered table-driven through
`_shared.apply_yaml_bridge` (`display_name`, `announce_interval`); §17.5 closed with it.
Live row (gateway start announcing from YAML-only config) not run on the box yet; the
deployment keeps its `.env` path, which the card deliberately leaves working.

## Card A8: Approvals 900s

**Build:** Ship `approvals.timeout: 900` in the plugin config with the LoRa-latency rationale.
**Spec basis:** §7 approval row, §16 invariant, §17.6 (without it, mesh approvals fail closed
at the gateway's 300s default).
**Blocked by:** A1.
**Acceptance:** Given an approval prompt on a multi-hop LoRa path, When the peer answers within
900s, Then the approval is honoured.

**Status:** done (index).

## Card A9: P-13 command audit — DROPPED 2026-11-04

**Status:** dropped by peer decision. No build, no branch, no PR. Kept as a record so the card is
not re-proposed from the old parity table.

P-5 (`/retry`) and P-6 (adapter-built `/status`) were already removed: both are gateway commands
(`hermes_cli/commands.py:100`, `:170`; handler `gateway/slash_commands_status.py:242`), non-
`cli_only`, so they answer on the mesh today.

P-13 itself does not earn a build, for three reasons recorded on 2026-11-04:

1. **Its premise is gone.** Dispatch is a staged router, not a table lookup: `_hm_dispatch_idle_commands`
   (`gateway/run_inbound.py:1155-1177`) resolves the event, tries the canonical handler, then
   quick/plugin commands, then a skill-slash rewrite, and finally admits an unrecognised slash
   command as a normal agent turn. The bridge needed the audit because a command could vanish;
   under this router it becomes a turn.
2. **Classifying "is this a command" in the adapter would duplicate gateway logic** and drift from
   it — the exact failure mode that made P-6 worth deleting. The gateway owns the definition
   (`MessageEvent.get_command`, `hermes_cli/commands.py`); an adapter-side copy is a second
   source of truth on a security-adjacent path.
3. **The security-relevant events are already logged.** A3 logs every ACL denial per peer, and the
   adapter logs gateway desyncs; the incidents in `docs/mesh-bridge-findings-*` are denial- and
   delivery-shaped, not "what command did the peer run" shaped.

Nothing exists gateway-side as a structured command record (the only `audit_log` in the tree is
dashboard auth, `hermes_cli/dashboard_auth/audit.py:96`; there is no `commands.log`). If an audit
is ever wanted, it belongs in a card that consumes the gateway's dispatch hook rather than
re-classifying inbound text in the adapter.

## Card A10: P-8 `/clarify` verification

**Build:** Verification only. The source read is done (amendment); what remains is a live mesh
exercise of a clarify prompt and its answer. No adapter plumbing is expected.
**Spec basis:** §19.2 in `plan.md`, P-8 row ("gateway plumbing existence unverified; adapter-side callback if
absent").
**Blocked by:** A4.
**Acceptance:** Given `/clarify`-style output is possible on the mesh, When probed from source
or a live run, Then either it works or a findings doc names the gateway gap precisely.

**Amendment 2026-11-04 — the source half is answered; no plumbing is needed.**

The base adapter's `send_clarify` already is the mesh-shaped implementation: with `choices` it
emits the question, a numbered option list, and a hint, then calls
`tools.clarify_gateway.mark_awaiting_text` so the next inbound message is captured as the answer;
without `choices` it sends the question alone (`gateway/platforms/base.py:2830-2855`). The turn
runner explicitly handles an adapter that has no native override and drives that base path
(`gateway/run_turn_runner_clarify_delivery.py:29-39`). The adapter overrides neither method, so
it gets the numbered-text path by construction — exactly what the cross-cutting "no interactive
UI over LXMF" constraint requires, with no button to wait on.

The answer-interception side is the same one the confirm cycle uses
(`_hm_pending_reply_intercepts` -> `_hm_clarify_reply`, `gateway/run_inbound.py:1140-1155`).

**Remaining work is the live run:** trigger a clarify from a mesh turn, answer with a number or
text, and record the result in `verification.md`. If the live run contradicts this source read,
the contradiction is a findings doc and a new card — not an adapter callback written on a guess.

**Status:** open (index: amended 2026-11-04).

## Card A11: Per-profile mesh identity + ACL profile-scoping

**Build:** (owner amendment 2026-10-24; full text in the main checkout at
`docs/owner-amendment-2026-10-24-acl-profile-scoping.md`.) Make the four
`HERMES_RETICULUM_*` ACL knobs reliably profile-scoped: one shared
`AccessControl.parse_allow_all` / `ALLOW_ALL_TRUTHY` (`{true,1,yes,on}`) used at
every authorization-decision point; the A3 read path goes through
`platform_gate_env` (multiplex-safe), never raw `os.getenv`; co-resident profiles can
each carry their own identity (`RETICULUM_DISPLAY_NAME`, already profile-scoped) and
their own trust list.
**Spec basis:** owner amendment 2026-10-24; spec.md:99-101 (never raw `os.getenv`);
spec.md:17.5 (config read via `get_scoped_secret`); a3-spec.md D1/I3 as amended
2026-10-24. Supersedes the earlier same-day "ACL .env-only" reading (the mesh leans
TCP; co-resident multi-profile bridges are the target topology, so a process-global
`.env` cannot own per-profile trust).
**Blocked by:** A3 (builds on the shipped gate; lands the P2-5 correction).
**Acceptance:**
- Given two Hermes profiles on one box, When each bridges different
  `HERMES_RETICULUM_ALLOWED_USERS` from its config.yaml, Then each profile's adapter
  admits only its own allowlist (no cross-profile leak).
- Given `HERMES_RETICULUM_ALLOW_ALL=on` set in process env and, separately, in a
  profile scope, When the adapter evaluates the same peer, Then both produce the SAME
  verdict (the by-source asymmetry is gone).
- Given the adapter running, When the A3 config read path is swept, Then no `os.getenv`
  appears as the deciding source for the four ACL knobs.
- Given `core/acl.py` imported without the gateway package, When `parse_allow_all` is
  called with a reader injected by the adapter, Then the parse resolves (core stays
  gateway-import-free; tests inject).

**Handoff (2026-10-24, carry into this session):**
- *Repro.* `uv sync --extra dev` then `uv pip install ruamel.yaml` (the local conftest
  needs it). Lint with `uvx ruff check src/ tests/` — CI installs unpinned `ruff>=0.4`
  (today 0.17.2, so UP032/UP035 are live) and runs ruff on `src/ tests/` only. Test the
  adapter with `uv run pytest tests/test_reticulum_adapter.py`. The full suite locally
  shows 2 benign `test_tool_emoji::TestParityWithInstalledGateway` drift failures CI does
  not hit (CI stubs the Hermes gateway).
- *Don't rebuild — shipped in A3 (PR #16):* the identity knobs
  `RETICULUM_DISPLAY_NAME` / `RETICULUM_ANNOUNCE_INTERVAL` are already profile-scoped via
  `_get_scoped_secret` (adapter ~L225); `_build_access_control` already injects the
  `platform_gate_env` reader (`AccessControl(get_env=...)`, `import` fallback → `os.getenv`);
  `ControlServer._acl_mode()` already shares `AccessControl.parse_allow_all`. A11 extends
  and verifies those under a real two-profile broker — it does not rebuild them.
- *Size this first.* Every acceptance criterion needs two Hermes profiles on one box
  (`profiles/<name>/config.yaml` per profile, `multiplex_profiles` broker). Nothing in the
  repo or the amendment notes shows an existing second profile or a multi-profile test
  harness — confirm/build that setup before the criteria are provable, and keep the A3
  PII rule in mind (no real peer hashes/display names in committed docs).
- The amendment's "still open" item on the transport knobs stays open here: should
  `platform_gate_env` also subsume `RETICULUM_DISPLAY_NAME` / `RETICULUM_ANNOUNCE_INTERVAL`,
  or keep them on `_get_scoped_secret`?
- *Lanes (2026-10-24):* canonical checkout `.../rns_hermes_endpoint_private`; `..._pr16` =
  the shipped A3 impl (merged); `..._pr16b` untouched/off-limits; `pr-13-review` still holds
  an unpushed Jev-doc commit (`c46d1d4`, move to dev pending). One card = one PR into `dev`,
  squash-merged (see #13-17). PII-scan every staged diff before commit; author `strtPath`.

**Status:** closed (guard PR #21, merged 2026-10-25; isolation proven live 2026-10-28: `build_profile_secret_scope` on both homes returns distinct trust lists, both fail-closed — see `docs/mesh-bridge-findings-2026-10-28-a11-profile-isolation.md`). Guard shipped merged PR #21: regression test `test_acl_knob_names_are_spelled_reticulum` pins canonical `RETICULUM` knob names and asserts the misspelled `RETICUM` variant is never consulted (live-outage class guard). Harness profile `mesh-test` exists on-device with a synthetic allowlist; `test_build_access_control_reads_profile_scoped_env` covers the injected profile-scoped reader in CI. The transport-knob question named in the Handoff stays open; both knobs still resolve through `_get_scoped_secret`.

**Delivery context (2026-10-26):** live single-profile adapter round-trip now confirmed
end-to-end after a per-platform display fix (`display.platforms.reticulum.tool_progress:
false` + `thinking_progress: false`); see
`docs/mesh-bridge-findings-2026-10-26-adapter-live-delivery-one-shot.md`. That unblocks the
live two-profile broker run this card still needs to close.

## Card A12: No false desync rejection on a busy-session inline dispatch

**Build:** Stop the adapter sending `⛔ Access not authorized.` to an allowlisted peer right
after that peer's own command ack. A command (`/stop`, `/new`, `/reset`, …) or a clarify answer
arriving while a turn is running is dispatched inline by the base's
`_handle_message_while_active`; those paths return without setting `event._gateway_accepted`,
so `deliver_inbound` reads the base's `False` default as a gateway authz deny (A3 4.5 D7) and
fires the canned rejection on an event the gateway actually handled.
**Spec basis:** A3 4.5's premise — "False when its own authz/ingress gate dropped the event,
True once the event is claimed for a session" — is false on the inline paths. An inline
dispatch *is* a claim. The D7 deny signal must stay reliable for genuine denies (A3 criterion
10) while not firing on a handled event. Findings:
`docs/mesh-bridge-findings-2026-11-01-false-desync-after-busy-command.md`.
**Blocked by:** A3 (merged). Not blocked by A4-A11.
**Acceptance:**
- Given an allowlisted peer with a turn running, When it sends `/stop`, Then it receives the
  stop ack and **no** `⛔ Access not authorized.` follows, and no `gateway desync` line is
  logged for that peer.
- Given the same peer sends `/new` (or `/reset`) mid-turn and answers the confirm prompt inline,
  When the prompt is answered, Then no desync line and no rejection are produced.
- Given a clarify prompt is pending and the agent is blocked, When the peer's text answer is
  dispatched inline, Then no desync line and no rejection are produced.
- Given the adapter admits a peer and the gateway genuinely denies the delivered event (authz
  mismatch), When the event returns with `_gateway_accepted` False and no send to that peer was
  attempted during the call, Then the desync line is logged and the canned reply is sent — A3 criterion 10 still holds.
- Given an accepted inline dispatch whose reply send fails (LXMF delivery failure), When the
  event returns with `_gateway_accepted` False, Then no desync line and no rejection are
  produced — the marker records the send attempt, not its result.
- Given an accepted inline dispatch whose reply is still in flight when `handle_message`
  returns, When the event returns with `_gateway_accepted` False, Then no desync line and no
  rejection are produced.
- Given the A3 suite plus a busy-session regression case in the CI stub (the stub currently
  covers only the fresh-inbound path), When the suite runs, Then all pass, including the new
  case that reproduces the false alarm red-before/green-after.
**Fix-shape ruling (peer, 2026-11-11):** option 1 — the adapter-side evidence-based
discriminator. `_gateway_accepted is False` counts as a deny only when no send was *attempted*
for the event during the `handle_message` await; the marker is a context-local attempts list
installed around the await and ticked at `send()` entry. The deny read matches the recorded
destinations against the event's own peer — a send routed to a different destination is no
evidence about this event (review round 1, 2026-11-14). Option 2 rejected (half-fixes).
Option 3 (gateway sets the flag after a successful inline dispatch) is still the correct
long-term shape and lives in the upstream report
`docs/upstream-report-2026-11-11-gateway-inline-dispatch-accepted-flag.md`, not in this repo.
**Known limits (review 2026-11-14):** the evidence rule separates *handled-and-replied* from
*dropped*; it cannot separate *handled-but-silent* inline paths — a bypass/clarify handler
that yields no text (early return, `base.py:3492`), a swallowed inline-dispatch exception
(`base.py:4018-4019`, `:4038-4039`), or a queue-mode busy-text debounce — with the busy text
mode set to `queue`, follow-up text is parked by `_queue_text_debounce` and the base returns
without the flag (`base.py:4081-4085`; the runner defers to that path at `run_busy.py:977-982`)
— from a genuine deny. Those still read as a denial; the residue is carded as A14, not papered
over here. Queue mode is a deliberate config choice (`busy_input_mode: queue`, legacy
`busy_text_mode: queue` — `run_config_loaders.py:296-306`, wired at `run_adapters.py:1381`),
the obvious one on a slow link, so this clause is reachable by intent, not only by accident.
**Status:** merged 2026-11-15 — PR #40 (merge commit into `dev`). Red-before recorded in
`verification.md` (five cases fail on `dev`: the rejection fires after the inline ack); green
after in both gateway modes (real base and CI stub). Senior cold review round 1 (2026-11-14,
3/5, nine findings): round-1 commits close findings 1-7 and 9 (peer-scoped deny read, marker
context-scoping pinned by new tests, stub self-guard, parametrization honesty,
comment/docstring/verification corrections, upstream-report citations); A13's status paperwork
moved to its own docs branch (finding 8). Senior re-review round 2 (2026-11-14, 4/5, one
finding): all nine round-1 closures verified by repro and mutation; the residue enumeration
was short the queue-mode busy-text debounce path — completed here and in A14. Round 3
(2026-11-15): zero findings, 5/5 — merge bar met; all anchors verified against the installed
gateway, mutations re-run independently, suites green in both modes and on the merge with
dev. Of the reviewer's three non-blocking notes, the two A15-relevant ones (A15 blast
radius beyond MessageType; the count-check clause of A15 acceptance row 1 already passing
on the broken state) are recorded on the A15 card itself; the third — a3-spec 4.5 and
verification.md cite only the primary `base.py:4081-4085` anchor while the full config
chain lives in the A12 card and A14 — was judged in scope for those docs' purpose and left
as is. Full verdict text lives on the dev machine under
`~/.hermes/reviews/pr40-seniordev-round3-verdict.txt`. Live mesh confirmation is still
open: one `/stop` mid-turn over a real RNode session remains the outstanding acceptance
criterion.

## Card A14: Handled-but-silent inline paths still read as a D7 deny

**Build:** A12's evidence rule (False flag + no send to this peer = deny) cannot distinguish
an inline path that handled the event but produced no send from the gateway's authz drop:
a bypass/clarify handler that returns no text exits `_dispatch_inline_reply` before any send
(`base.py:3492`), and a handler exception is swallowed by the dispatch branches'
`except Exception` (`base.py:4018-4019`, `:4038-4039`). A third path joins them by config,
not accident: with the busy text mode set to `queue`, follow-up text mid-turn goes through
`_queue_text_debounce` and `_handle_message_while_active` returns without setting the flag
(`base.py:4081-4085`; the runner defers to the base path at `run_busy.py:977-982`; mode wiring
`run_config_loaders.py:296-306` -> `run_adapters.py:1381`) — queued, silent, flag False, and
the adapter fires the 2026-11-01 symptom again (senior review round 2, 2026-11-14).
Live traffic so far only used
commands that always reply, so the false alarm has not recurred — but the surface exists and
the docs must say so (senior review of A12, finding 1).
**Spec basis:** A3 4.5 / criterion 10 as refined by A12 (`a3-spec.md` 4.5).
**Blocked by:** A12 (it refines that card's rule). The upstream flag fix — option 3 in
`docs/upstream-report-2026-11-11-gateway-inline-dispatch-accepted-flag.md` — makes the
evidence rule unnecessary and this card closes by retiring it.
**Acceptance:**
- Given a busy-session inline path that handles the event and sends nothing, When the event
  returns with the flag False, Then the adapter does NOT log a desync line or send the canned
  reply — or the path is proven unreachable from this platform and the finding is documented
  as unreachable instead.
- Given the busy text mode is `queue` and a plain follow-up arrives mid-turn, When the
  debounce path queues it and the event returns with the flag False, Then the adapter does
  NOT log a desync line or send the canned reply — or the mode is proven unsettable for this
  platform and documented as unreachable.
- Given the upstream flag fix lands, When the adapter runs against that gateway, Then the
  evidence rule retires to the plain flag read, the A12 marker tests are archived with a
  pointer, and A3 criterion 10 stays green throughout.
**Status:** open, proposed 2026-11-14. No build until the upstream report or an
upstream-safe adapter signal settles the shape.

## Card A15: the real-base harness double-loads `gateway.platforms.event`

**Build:** conftest's real-base branch loads `gateway.platforms.base`
(`conftest.py:127-130`) and only then re-loads `gateway.platforms.event`
under the same module name (`conftest.py:131-135`; `_load` at `:94-99`
installs the fresh module into `sys.modules` before exec). base's own
module-level imports reach event first — `base.py:25` via
`base_media_flags.py:4`, and `base.py:431` via `helpers.py:23` — and
`base.py:444` binds names from that first module; conftest's second `_load`
re-executes event.py into a second module object. base holds the first
`MessageEvent` / `MessageType` / `ProcessingOutcome` class objects; anything
imported after conftest (the adapter,
`src/hermes_reticulum/plugin/adapter.py:44`, and the tests) gets the second —
`base.MessageType is sys.modules["gateway.platforms.event"].MessageType` is
False in every real-base run. For second-module inbound events and foreign
`ProcessingOutcome` members, every `event.message_type == MessageType.*`
comparison and the `ProcessingOutcome` lookup inside base therefore evaluate
False, and those branches are silently untested (base's own calls that pass
its own enum still match). The same reload hits
`gateway.config`: `base.py:429` imports `Platform` from it while conftest
re-executes it (`conftest.py:137-140`), so base's `Platform` and the adapter's
are distinct enum classes too.

The fix is confined to conftest.py and tests (no shipping-code change, no
gateway edit): make `_load` idempotent — when `name` is already in
`sys.modules`, return that module instead of re-executing it — and load
`gateway.platforms.event` and `gateway.config` once before
`gateway.platforms.base` in the real-base branch, so base's own imports and
conftest share one module object per name. Then pin the identities in
conftest's real-base branch: `base.MessageEvent is event.MessageEvent`,
`base.MessageType is event.MessageType`,
`base.ProcessingOutcome is event.ProcessingOutcome`,
`base.Platform is config.Platform`.

**Spec basis:** none — harness correctness; it undermines the real-base
evidence mode every adapter card's verification leans on. Surfaced while
repro-ing the A14 queue-mode residue (senior review round 2, 2026-11-14).
Same defect class as A12/A14's lesson: a green suite that is not exercising
what its docstring claims. Line numbers here were measured on the live gateway
source at the 2026-12-20 re-cut (`base.py` ~4,571 lines); the symbols are
authoritative and were re-derived then.

**Acceptance:**
1. Given real-base mode, When conftest finishes loading, Then the identity
   pins hold: `base.MessageEvent is event.MessageEvent`,
   `base.MessageType is event.MessageType`,
   `base.ProcessingOutcome is event.ProcessingOutcome`, and
   `base.Platform is config.Platform` (against the `gateway.platforms.event` /
   `gateway.config` objects in `sys.modules`). The assertion is identity, not
   a module count — a `sys.modules` count is 1 on the broken and the fixed
   tree alike. It lives inside conftest's `if _GATEWAY_SITE:` real-base
   branch (the stub branch installs only minimal stand-in modules, with no
   base `MessageEvent`/`ProcessingOutcome`, and asserts nothing), and a
   pytest node under `tests/` guarded like `_GATEWAY_BASE_IS_STUB`
   (`tests/test_reticulum_adapter.py:1891-1893`) pins the same identities so
   the fix has a test node.
2. Given the identity fix, When the dead comparisons are re-audited against
   the current gateway source, Then `docs/specs/adapter/verification.md`
   records, for each site below (symbol + line), that no test covers or
   asserts the dead behaviour today (naming any guard reached incidentally
   through a live path — `coerce_plaintext_gateway_command` via
   `handle_message`'s call at `base.py:3798-3799`, `sender_may_see_activity`
   via `_run_processing_hook` at `base.py:3325`) and that no existing
   verification row leaned on it. The sites:
   `coerce_plaintext_gateway_command` (`base.py:1514`),
   `merge_pending_message_event` (`base.py:1655-1680`),
   `on_processing_complete`'s `ProcessingOutcome` lookup (`base.py:3301`,
   lookup `:3317-3318`; foreign members minted at
   `gateway/session_ingress.py:8` and
   `gateway/session_producer_lifecycle.py:23` and walked in at `:76`; the
   reverse case is adapter overrides that import `ProcessingOutcome` from
   event, `gateway/relay/adapter.py:27/:2132-2134` — `run_turn.py:27` is safe
   for base's own hook only), `_is_queue_text_debounce_candidate`
   (`base.py:3585`, the A14 queue residue), `_pending_takes_text`
   (`base.py:3600`), the photo branch (`base.py:3928`), `merge_text=`
   (`base.py:3942`), `_wants_auto_tts` (`base.py:3967`), and
   `helpers.py:316`'s `sender_may_see_activity`. Regression tests for these
   branches are recorded in a gap table in the A15 `verification.md` section
   (each uncovered branch and its follow-up card/findings-note path), not
   required in this build; the identity test node is this card's regression
   test.
3. Red-first (A24 substitute): Given the committed real-base-only identity
   test node, When it runs at head in a throwaway worktree with `conftest.py`
   restored from the base commit (or at the base commit with the head's test
   file copied in), Then it fails with `base.MessageType is event.MessageType`
   False; When it runs at head, Then it passes. `scripts/red-check.sh` reports
   NOT APPLICABLE here (with no `src/` change it exits before the UNCOVERED
   check, so NOT COVERED is unreachable unless the diff also touches `src/`);
   the raw before/after node output is pasted in the PR body and recorded in
   `verification.md`.

**Status:** merged 2026-12-21 (PR #11, squash `ec06333`); built on
`step/A15-event-single-load` off `dev@e4264a1`; 1 new test node; real-base 597
passed / 2 skipped / 3 deselected, CI-stub 594 / 5 / 3; senior code GO 5/5
round 2 (round 1 GO 4/5, four prose nits folded) after card rev 2 GO 4/5.
Rulings 2026-12-20 (operator): D1 pin and fix all four
identities — MessageEvent, MessageType, ProcessingOutcome, Platform; D2 the
fix is an idempotent `_load` (reuse `sys.modules[name]`) with event and
config loaded once before base; D3 the red-first substitute is a committed
real-base-only identity test node run against the base conftest (red) and at
head (green), raw output in `verification.md` and the PR body, `red-check.sh`
left unchanged; D4 row 2's deliverable is the bounded written audit in
`verification.md` plus the identity node, dead-branch regression tests
recorded as gap records (not required). Test-honesty only; no shipping-code
change. A12 remains merged and its real-base test does not depend on the dead
comparisons: the inline bypass/clarify branches return before base's
photo/queue/merge/auto-TTS comparisons (`base.py:3861-3892` precedes `:3928`,
`:3933`, `:3941-3942`), and `coerce_plaintext_gateway_command` — reached
earlier at `base.py:3798-3799` — is a no-op for /model, /approve, yes in both
broken and fixed states. No verification row's stated premise leans on one as
of this re-cut.


## Card A16: security-sweep blesses nonexistent paths

**Build:** `scripts/security-sweep.py /nonexistent/file.md` prints the clean line and exits 0
— verified during the PR #43 review (2026-11-15). The naive positional form
`scripts/security-sweep.py origin/dev..HEAD` is therefore a green light that scanned nothing,
not an error. Make a nonexistent path argument exit nonzero naming the path, and either honor
a git-range-looking positional (`a..b`) as `--commits a..b` or reject it with usage.
**Spec basis:** AGENTS.md asks for verification evidence a second party can re-run; a scanner
that exits 0 while scanning nothing manufactures false evidence. The sweeps recorded in this
repo used `--commits` for commit ranges, and the `--untracked` and path-mode runs
recorded there all name files that exist, so their results stand — but path mode is
exactly where this bug bites, not a bystander.
**Acceptance:**
- Given a nonexistent path argument, When the sweep runs, Then it exits nonzero naming the
  path and prints no "clean" line.
- Given a positional matching `a..b`, When the sweep runs, Then it is treated as a commit
  range or rejected with usage text — never scanned as a literal path.
- Given an empty positional argument, When the sweep runs, Then it exits nonzero (or
  ignores it loudly) rather than reporting clean — the loop documented at
  `docs/PII-RULES.md:65` passes "$f", which is empty whenever a diff line is blank.
Fixing bullets 1-3 in a pass also updates the commit-time loop at
`docs/PII-RULES.md:64-66`: raw `git diff --cached --name-only` lists staged deletions, so
a nonzero nonexistent-path exit would have that loop cry "PII in: <file>" on every
`git rm`. Pipe through `--diff-filter=d` (or use an index read, where a deleted path is
simply absent) in the same commit.
Adjacent, same pass: the script docstring claims coverage of `~/...` paths, but the
HOMEPATH rule (`scripts/security-sweep.py:46`) only matches absolute `/home/<user>` /
`/Users/<user>` — correct the docstring or the rule.
**Status:** code merged into dev 2026-11-21 (PR #2; same-day follow-up allows GitHub noreply
author addresses in the sweep), proposed 2026-11-15 (from senior review of PR #43). Tooling only;
no shipping-code change.

## Card A13: `platform_hint` no longer forbids markdown

**Build:** Rewrite the `platform_hint` string (then inline at
`src/hermes_reticulum/plugin/registration.py:147-151`) so it stops telling the model "Messages
are plain text only — no markdown formatting", and keeps the parts that are still true
(bandwidth-driven concision, possible off-grid client). It now lives in the module constant
`_PLATFORM_HINT` (`:111-127`).
**Spec basis:** peer ruling 2026-11-04, recorded in the card A4 amendment: most Reticulum clients
render markdown and code blocks, so the default Hermes text can stay as-is (A4) and the hint
should not suppress formatting the peer can read.
**Blocked by:** nothing. Deliberately not folded into A4 — that card's diff stays one card.
**Acceptance:**
- Given a mesh turn that produces code or a list, When the reply is composed, Then nothing in the
  platform's hint forbids markdown, and fenced code arrives intact through the existing
  content-aware chunking.
- Given the same hint, When it is read, Then the bandwidth/concision instruction and the
  plain-text *fallback* caveat survive (a client that does not render markdown still gets
  something legible — state the expectation explicitly rather than assuming).
- Given a client known not to render markdown, When it receives a formatted reply, Then the
  degradation is recorded (a findings note naming the client), not discovered later as a bug.

**Progress:** the hint is now the module constant `_PLATFORM_HINT`
(`src/hermes_reticulum/plugin/registration.py:120-127`) and four tests pin it in
`tests/test_reticulum_registration_env.py` (red-before: the old string fails three of them).

**Status:** merged 2026-11-10 (PR #37, merge commit into `dev`). Criterion 3's named client arrived
2026-11-11: `reticulum-mobile-app` (github.com/thatSFguy/reticulum-mobile-app) renders no
markdown — native message bubbles, no renderer field — recorded in
`docs/mesh-bridge-findings-2026-11-11-nonrendering-client-reticulum-mobile.md`.

## Card A17: One mesh identity per profile

**Build:** Give every Hermes profile its own Reticulum identity by default. The
storage path default becomes `$HERMES_HOME/.reticulum-gateway/storage`, with
`HERMES_HOME` resolved at adapter construction from
`hermes_constants.get_hermes_home()` (context-local override → `HERMES_HOME` →
platform default), never from a module-level constant. The default is supplied
by `core.paths.resolve_storage_path` (A31's D5 resolver, the single
implementation of this order); the transport keeps A20's chain above it:
`extra["storage_path"]`, then the constructor argument, then the scoped
`RETICULUM_STORAGE_PATH` reader, then the resolver
(`tests/test_reticulum_transport.py:543` pins extra > kwarg > env). The
platform-default home therefore keeps today's path and every other profile gets
its own `gateway_identity`. A second adapter that resolves a path already held in this
process fails once with a named `IdentityInUse` error naming both profiles and
the remedies, instead of retrying for the life of the process; the failure is
published as a non-retryable `identity_in_use` runtime-status conflict; a
conflicting RNS instance setting publishes `rns_instance_conflict` in the same
record. Propagation policy stays per adapter: outbound
node choice is per-router state and each profile keeps its own, and propagation
downloads are not implemented today (spec §5), so nothing here fetches mail for
either identity. Only the RNS instance and its interfaces are shared, by peer
ruling.
**Spec basis:** `docs/specs/adapter/a17-spec.md`. Card A11's amendment promised
co-resident profiles could each carry their own identity, and made the ACL and
display name profile-scoped, but the identity directory stayed global; the
failure observed before #20 was `Attempt to register an already registered
destination` on a 30s→300s backoff that never ends (`transport.py:307-311`
path default; `transport.py:505-507` loads the identity and `:520-523`
registers it against the process singleton).
**Blocked by:** a two-profile test harness. A11's handoff bullet 3 records that
no multiplex fixture exists; A11's isolation evidence was a manual live check
recorded in its Status, and every criterion needing two profiles had to be
proven on a box. Rows 1, 3, 4, 6 and 7 here need
two adapters in one process, and AGENTS.md wants re-runnable evidence, so the
harness is the first task in this card (or a card of its own, listed here).
Both rulings landed 2026-11-19: D1 keeps the `RETICULUM_DISPLAY_NAME` gate, D2
refuses a conflicting RNS instance setting.
**Acceptance:** (the same nine rows as the spec, in order)
1. Given two profiles on one box, neither setting a storage path, When both
   Reticulum adapters start, Then each has a distinct `gateway_identity` and
   destination hash, and both connect.
2. Given the platform-default home (`HERMES_HOME` unset or `~/.hermes`) with
   nothing configured, When the adapter resolves
   its storage path, Then `Path(storage_path)` equals `Path.home() / ".hermes" /
   ".reticulum-gateway" / "storage"` and the pre-existing identity file is used,
   so the address does not change.
3. Given two adapters resolving the same storage path in one process, When the
   second starts, Then it raises `IdentityInUse` naming both profiles and the
   path, published as a non-retryable `identity_in_use` runtime-status conflict,
   and the recovery layer schedules no retry.
4. Given `gateway status` after a conflict, When it is read, Then the profile is
   listed as a configuration conflict with the remedies and the
   `identity_in_use` code, not a transport error.
5. Given a profile with an explicit `RETICULUM_STORAGE_PATH`, When it starts,
   Then the explicit path wins over the per-profile default.
6. Given two adapters in one process, When both start, Then each keeps its own
   propagation setting from its own profile and neither disables nor reassigns
   the other's.
7. Given a second adapter whose `rns_config_path` or `require_shared_instance`
   differs from the running instance's resolved settings, When it starts, Then
   it raises `RnsInstanceConflict` naming the owning profile and both settings,
   no retry is scheduled, and `gateway status` reports a configuration conflict
   with the `rns_instance_conflict` code.
8. Given any start, When the Reticulum adapter comes up, Then the existing single
   `Reticulum instance:` INFO line is extended with the instance owner and
   settings (`config`, `shared`, `owner`) — one line, not a second.
9. Given any home whose resolved default storage path now differs from the
   pre-A17 literal (`~/.hermes/.reticulum-gateway/storage`) and the old directory
   holds an identity, When its gateway starts after the upgrade, Then one WARNING
   names the old path and the new directory. If the old path is held by a live
   adapter in this process, it names that profile (the default profile when the
   owner label is empty) and instructs a fresh identity. If another process holds
   the old path's `gateway_identity.lock`, it says the path is in use and
   instructs a fresh identity. If the old literal is the platform-default home's
   resolved path (the home at `~/.hermes` when `HERMES_HOME` is unset, not the
   adapter's own home), it names `default` and instructs a fresh identity.
   Otherwise it says no live owner was detected and gives both conditional
   steps: copy the whole old directory and restart to keep the address only if
   this home ran on the old path before the upgrade; otherwise take a fresh
   identity. Nothing is moved or deleted either way.

**Status:** merged 2026-12-22 (PR #13, squash `bef978d`). Proposed 2026-11-19, rulings landed same day. D1: keep the
`RETICULUM_DISPLAY_NAME` enablement gate (a new mesh profile opts in with one
line). D2: refuse a conflicting RNS instance setting with `RnsInstanceConflict`
and an INFO line naming the owner; a profile that needs its own RNS instance
runs its own gateway process. Peer also ruled that sharing `rnsd` and the
interfaces is fine, so the card only has to make the identities distinct.
Amended 2026-12-07 after a recheck against the post-A31/A32 tree: row 9 now
carves the migration remedy by identity ownership (R-1a) and triggers on any
home whose resolved path moves, not only non-default profiles (R-2); citations
and runtime mechanisms refreshed; A32 D7 settles the config-enablement gate
question. PR #13 carries the two-profile harness and the nine acceptance rows'
verification (`verification.md` § Card A17).

2026-11-30, live-box evidence: with #20 merged the collision is no longer loud.
A second profile that resolves the shared default path now re-registers the
shared destination on reconnect and *wins* — delivery silently moves to its
router and its empty allowlist deny-calls the first profile's owner. The rename
symptom retired with A32: an unnamed node never announces, and a named one
announces its own name. Row 3's `IdentityInUse` is the guard
that would have refused it. Findings:
`docs/mesh-bridge-findings-2026-11-30-identity-hijack-shared-storage-path.md`.
The install-time and docs half of the problem split out to Card A31; this card
stays the code guard and does not wait on A31.

Also recorded, for D1's sake: the incident profile was enabled through its
`config.yaml` `plugins.enabled` list, and `registration.py`'s display-name gate
covers *env-only* enablement only — a config-enabled home runs the adapter with
no display name. Before A32 it announced the package default; A32 retired that,
so it now runs silent. D1 intends a deliberate one-line opt-in; that path
bypasses it. That question is settled: A32's D7 (Card A32, this file) keeps the
env gate and lets the silent-runtime guard cover config-enablement; no A17 row
changes.

## Card A18: stale `repo-navigation` references

Card text is the step index row; no separate spec exists.

**Build:** `docs/skills/repo-navigation.md` is stale: its bundle line says "build cards
A1-A10" while tasks.md has 31 index rows (through A38), its Branch model still calls
`adapter` a live integration branch (deleted 2026-10-24), and its stale text still
reads present-tense (`:24` "build cards A1-A10", `:33` "kept for the planned step
pusher", `:51-53` the bridge answer, `:67-69` the `adapter` branch).
**Blocked by:** nothing.
**Acceptance:** every path in the navigation table resolves in-tree; card and branch
references match the tree.
**Status:** open, proposed 2026-11-21 (PR #3 review, finding F3).

## Card A31: Per-profile mesh bring-up — installer prompts and operator docs

> **Superseded in 0.4.0:** `mesh-tool-gate` is opt-in. The A31 statements
> below that say both plugins are enabled describe the pre-0.4.0 behavior; a
> default install enables only `reticulum` and copies the gate.

**Build:** Make a multi-profile box fail-safe at *install and enable time*, the half
of the identity collision A17's code guard does not cover. Four pieces.

**Sweep root, pinned.** The run's target home resolves as today — `--hermes-home` >
`HERMES_HOME` > `${HOME}/.hermes` (`install.sh:305-330`). The sweep root is that home's
Hermes root: when the target's parent is a directory named `profiles` whose *parent*
passes A21's root predicate (`install.sh:46-53`; the profiles-container refusal at
`:321-323` already spells this shape), the root is that grandparent; otherwise the root
is the target home itself. So `install.sh --hermes-home <root>/profiles/p2` sweeps
`<root>` and its `profiles/*`, and a plain `install.sh` — whose target is `${HOME}/.hermes`
— sweeps that home and its own `profiles/*`: the default home is both a home and a root,
and the no-flag run is the invocation most operators actually type. `--check`'s own root
rule (`install.sh:154`) is unchanged; the installer does not borrow it.

1. `install.sh` — an interactive per-profile sweep. On a TTY, enumerate the root home
   plus `profiles/*` and classify each home by three orthogonal facts (D8), never by one
   rolled-up state. Nothing per-home is installed before the question: the target is one
   of the homes the sweep may accept (D7), while the global setup still runs.
   - **directory:** `plugins/reticulum/` with a non-empty `venv_path.txt` is the sound
     install A21's `--check` already defines (a file at `:238-243`, a non-empty one at `:246-252`); the directory
     without a marker is a *broken* install and is offered a repair;
   - **listing:** Hermes' loader reads `plugins.enabled` and `plugins.disabled`, and the
     disable wins when a name is in both (`hermes_cli/plugins_discovery.py:112-113`,
     `:289-299`) — so "listed in `plugins.disabled`" is the disabled state, and an entry
     in `enabled` alone is the enabled one;
   - **setup:** an explicit storage key (`platforms.reticulum.storage_path` in
     `config.yaml`, or `RETICULUM_STORAGE_PATH`/legacy `RETICULUM_STORAGE` in `.env`)
     resolves to a path no other home resolves. A home with no explicit key is its own
     class, below: the adapter still reads the default home's literal until A17. The
     default home is exempt, because the default literal is its own.

   Then, per home, exactly one outcome, decided in this order — "offered" means the
   broken, absent, name and keyless bullets below and nothing else:

   - **listed in `plugins.disabled` → never touched**, whatever the other two facts say
     (a disabled home with no directory stays disabled and is not offered); reported with
     D6's line, `<home>: <resolved path> [not enabled]`, and its route back is
     `--enable-mesh`, not a routine sweep;
   - **the resolved path belongs to another home, whatever its directory says** → D4's
     notice plus the rotate-fresh instruction, and nothing is written. This is checked
     before the directory facts on purpose: a colliding key with nothing installed is
     still a key that hands the second home someone else's identity the moment it is
     installed, so offering it a "full install" would enable the hijack;
   - broken directory (no `venv_path.txt`) → offer a repair, naming the missing marker;
   - no directory → offer a full install;
   - directory sound, enabled, no display name from any source — neither
     `RETICULUM_DISPLAY_NAME` nor `platforms.reticulum.display_name`, which bridges into
     `extra` at `registration.py:72` — → offer the name (and the storage block too when
     the home has no explicit key); the directory and entries are already sound, and
     skipping it leaves the node running silent (A32 retired the package default; Card
     A32 is the runtime half);
   - directory sound, enabled, named, no explicit storage key in `config.yaml` or `.env`
     → offer the storage block; the name and entries are already sound, and the path is
     written because the running adapter falls back to the default home's literal until
     A17 (`transport.py:311`). Acceptance still runs the ordinary config write. On
     acceptance it prints the rotate-fresh notice: the home was resolving the default
     home's storage path, so an instance that has been running has a dead old address to
     announce (a home that never ran is told the notice is informational), and the default
     home keeps the shared identity. The default home is exempt: its resolver answer is
     that literal by design.
   - directory sound, enabled, an explicit storage key, named → skip, reported as already
     set up.

   **The instruction for a collision is rotate-fresh, never copy.** A17's migration
   warning copies the old storage directory only when no live owner holds it and
   the old path is not the platform-default home's (A17 row 9, ownership-carved
   2026-12-07); applied to the second home of a
   shared-path pair the old path is the default profile's identity, so the
   remedy is a fresh identity, and copying it would reproduce the hijack at two
   paths, which D3 admits the guard cannot see. So a colliding home is told to take a
   **new** identity, announce its new name, and tell peers the old address is dead,
   and the summary names the home that keeps the shared identity: the one whose own
   resolved default equals the shared path, normally the default home.

   A path that arrives through `platforms.reticulum.storage_path` in `config.yaml` is the
   same collision and cannot be fixed by writing `.env` — `extra` outranks the env reader
   at `transport.py:308` — so the run says which key to edit instead of writing a value
   the adapter would ignore.

   The offered homes get one question — all, choose each, or no — and "choose each"
   walks them one at a time, in the order the question listed them, yes/no per home.
   Each accepted home receives, inside that home: the plugin directory and marker
   (A21's install work), a `.env` `# Reticulum` block whose `RETICULUM_STORAGE_PATH`
   comes from the D5 resolver for *that* home, and a commented
   `HERMES_RETICULUM_ALLOWED_USERS` (D2), plus both names added to `plugins.enabled`
   and removed from `plugins.disabled` when they are listed there — without the removal
   Hermes logs `IN_BOTH_LISTS` — "listed in both plugins.enabled and plugins.disabled —
   disabled wins" (`plugins_discovery.py:256`, `:289-299`) — and the install would report
   success while loading
   nothing. A home the operator declines gets none of it: no directory copy, no block,
   no entries (D7), and the summary names it as declined; because nothing was installed,
   a later sweep offers it again instead of reclassifying it as disabled.

   Each accepted home then has to be given an announce name, typed (D11). The prompt
   shows `Hermes (<profile>)` as a hint only — pressing Enter does not accept it — and
   no `.env` is written until a name is entered. An existing `RETICULUM_DISPLAY_NAME` is
   shown and kept, never offered again. No path writes `Hermes for Reticulum`; that
   string is the product name in the banner (`install.sh:3`, `:334`) and stays there.

   Guard every question on `[[ -t 0 ]]`, not on a failed read: under `set -euo pipefail`
   (`install.sh:31`) an EOF on `read` exits 1 before any line prints. With no TTY the
   sweep does not run: the installer does for its target home exactly what it does today
   (directories, marker, both entries, approvals), writes no `.env` block, prints the
   block lines, and — when the target is not the default home — prints the exact
   `--enable-mesh --announce-name <name>` command that finishes the job, and says plainly
   that until it runs that home resolves the shared default path and runs silent (D9;
   A32 retired the package-name default). An unattended run must never enable a profile nobody asked
   about, and must not leave one half-configured in silence.

   `install.sh --check` stays the auditor (A21's read-only mode, extended per D6): it
   reads each home's `config.yaml`, which `_check_home` does not do today — it keys on
   the marker alone — and prints `<home>: <resolved path> [enabled|not enabled]`, saying
   so where two homes resolve one path; an enabled-but-not-installed home stays
   informational at exit 0. Beside a shared or missing path it prints the one command
   that fixes it (D10).

2. `install.sh --hermes-home <home> --enable-mesh --announce-name <name>` — the
   single-home mode (D10). It exists so a home the sweep leaves alone (disabled,
   declined, or half-installed) can be brought onto the mesh on purpose. It requires
   `--announce-name` and exits nonzero naming the flag without it (D11); it installs the
   plugin directory and marker when they are absent, writes that home's own resolved
   path, that name and both `plugins.enabled` entries, and removes both names from
   `plugins.disabled`; it reports the resulting state the way `--check` would,
   so the operator sees "enabled" rather than trusting a success line. It is idempotent:
   a home that already carries its own unique path, a name and both entries, with neither
   name in `plugins.disabled`, is reported as already set up and nothing is written. It
   refuses — nonzero, naming the conflict — when the home's explicit
   `RETICULUM_STORAGE_PATH` resolves to a path another home resolves, printing D4's
   rotate-fresh instruction and writing nothing, and it refuses with `--check` (read-only) or
   `--global` (a pip-install mode, not a per-home one); `--announce-name` without `--enable-mesh` is refused
   too. With no `--hermes-home` it targets the resolved default home, and it accepts a
   home outside the sweep root when that home is named explicitly — both benign, because
   the operator named exactly one home.

3. README/QUICKSTART: a "More than one profile on one machine" section — every profile
   that enables the platform needs its own storage path, a chosen display name and an
   allowlist; a worked two-profile example; and a plain statement of what a shared path
   does (the second registration wins, the first profile's owner is silently deny-called
   with no rejection, the contact name flaps hourly). This is the operator-facing
   description of the 2026-11-30 incident, with hashes replaced by placeholders. Item 3
   also settles QUICKSTART.md:205, which today promises that `install.sh --hermes-home
   ...` "writes a scoped env with a distinct path" — a promise the installer has never
   kept. Under D1 the sentence becomes "offers, and writes when you accept", so it is
   rewritten rather than left as an unconditional claim, and acceptance row 9 pins it.
   State the limit plainly as well: A31 removes the hijack, not the silence — a profile
   installed with an empty allowlist still denies every peer and sends no rejection
   (`adapter.py:489-493`, `:679-684`).

4. QUICKSTART's troubleshooting table gains the enable-a-second-profile checklist next
   to #20's row (distinct storage path, chosen display name, allowlist before first
   connect), and `docs/skills/updating-the-adapter.md` gains a pointer to it. The
   checklist covers the copied-profile case in the operator's words: rename the copied
   home as well as the announce name, because the installer will not rename a Hermes
   home for them — and it names `--enable-mesh` as the way back onto the mesh for a home
   that was copied, parked or switched off. Leave A30's bridge-archived row in the skill
   alone; it was added deliberately.

**Non-goal, stated so a builder cannot drift into it:** the adapter never creates,
renames or deletes a Hermes home or profile, and neither does the installer. The
adapter's only writable surface is the storage directory under the path it resolves
(`transport.py:432`), where RNS puts the identity and LXMF its ratchets. A profile is
the operator's object; this card offers to configure one, never to make one.

**Spec basis:** `docs/specs/adapter/spec.md` §16 — "profile-scoped env reads fail closed
and never fall back to `os.environ` under multiplex" — plus
`docs/mesh-bridge-findings-2026-11-30-identity-hijack-shared-storage-path.md`. The box
has proved the failure twice (2026-11-19 loud, 2026-11-30 silent). The docs are not
silent about the rule — QUICKSTART.md:205 already states it — but they state it about
behaviour the installer has never had, which is worse than silence: the operator who
follows them and re-runs the installer gets no path, and learns the truth from a
user-visible symptom. The installer is the machine that built this incident: it enables
the platform in a named home (`install.sh:489-609`) and writes no storage path, no
display name and no allowlist. A11/A17/A21 decided the code shape; nothing tells an
operator *at setup* that a second profile is a second mesh identity.

**Ruled 2026-12-01 (operator):**

- **D1 — prompt per profile; never enable one silently.** *(Revised by the operator the
  same day: the first ruling was a single-target prompt; the ruled flow is a sweep over
  the homes that need it.)* On a TTY the installer offers those homes, one action for all
  or a yes/no per home; no TTY, no sweep (D9). The reason on record is the operator's: a
  home that never wanted the mesh must not come out of a routine install carrying a
  Reticulum block, because the desktop then reports the platform as enabled and not set
  up.
- **D2 — commented placeholder; no allowlist prompt.** The destination hash is public;
  the first allowed destination is usually unknown at install time, and typed input
  echoes into terminal scrollback.
- **D3 — `--check` only** for the duplicate check. Runtime detection is A17 row 3's job.
  The residual goes in the docs without settling it: row 3 is written in-process while
  a17-spec §2 claims the same flock covers two gateways, and the copied-identity case is
  invisible to both ("two paths, one identity").
- **D4 — (a), with the explicit-key rule.** Re-running against an already-colliding
  profile writes its own path and prints the rotate-fresh instruction, naming any profile whose
  address moves. An explicit `RETICULUM_STORAGE_PATH` is never rewritten — not even when
  it names the shared path: there the run prints the rotation notice and the rotate-fresh
  instruction (a new identity for the colliding home, not a copy of the shared one) and
  writes nothing. That rule is what keeps D4 and never-overwrite from
  contradicting each other, and it is what a copied profile hits (its `.env` inherits the
  source's absolute path).
- **D5 — one Python resolver, called from the installer.** A stdlib-only
  `hermes_reticulum/core/paths.py` exposing `resolve_storage_path(home)`, which applies
  A17 §1's order — `platforms.reticulum.storage_path` in the home's `config.yaml` first,
  then `RETICULUM_STORAGE_PATH` in its `.env`, then the legacy `RETICULUM_STORAGE`, then
  `<home>/.reticulum-gateway/storage` (a17-spec.md:67-77) — which is the order
  `transport.py:307-311` already reads (config's `extra` ahead of the env reader); the installer runs
  `python3 -m hermes_reticulum.core.paths --home <home>` with
  `PYTHONPATH=$SCRIPT_DIR/src` and writes what it returns; A17 imports the same function.
  Not `cli.py`: A30 retired that entry point to a shim that exits 2.
- **D6 — the path line, exit 0.** `--check` prints a resolved storage path for every
  installed home, and for an enabled-but-not-installed home as informational, exit 0 — no
  new warning class. README.md:93's sentence is amended with it, framed as an addition to
  A21 D-4's report classes.
- **D7 — a declined home is left exactly as it was.** No directory copy, no block, no
  entries, no approval write; the summary names it, and the next sweep offers it again.
  *(Corrected after review: the earlier text had the plugin directories copied into every
  home, which under D8's own test turned a declined home into a permanently "disabled"
  one that no later sweep would ever offer.)*
- **D8 — classify by three facts, never by one state** *(re-specified after review: the
  first version rolled detection into states and keyed the copy case on the absence of a
  `.env` key, which misses a copy that inherited its source's absolute path).*
  *directory* sound / broken / absent; *listing* enabled / disabled / absent; *setup* an
  explicit storage key (config.yaml `platforms.reticulum.storage_path`, or
  `RETICULUM_STORAGE_PATH`/legacy `RETICULUM_STORAGE` in `.env`) resolving to a path no
  other home resolves, with the default home exempt. A home with no explicit key is
  offered the block, because the adapter still reads the default home's literal at
  `transport.py:311` until A17. Disabled is the
  only *listing* state always left alone (the collision and the set-up skip write nothing
  either); broken is a repair offer; absent is a full install; a collision is D4's notice
  and no write.
- **D9 — a non-interactive run never sweeps** (agent's call, accepted). No TTY means the
  single-target install A21 ruled, plus the printed block lines and the exact
  `--enable-mesh` command with its required `--announce-name`; an unattended run must
  never enable a profile nobody asked about. On a TTY the target home is not installed
  before the question: the sweep installs it only if accepted (D7), and the global setup
  (venv, Reticulum/LXMF directories, env template) still runs on every path. The
  single-target install is the pipe path only.
- **D10 — a way back onto the mesh, per home** (the operator's ask): `--enable-mesh`.
  Its scope is homes with no explicit path, or an explicit path that is already their
  own; a colliding explicit path is refused with the rotate-fresh instruction rather than written
  over (D4). It clears `plugins.disabled`, because the loader's deny-list wins and a
  write to `enabled` alone would leave the plugin off while reporting success.
  *`mesh-tool-gate` is not a listing fact.* The sweep and `--enable-mesh` decide on
  `reticulum` only; the base install writes both entries. A missing gate is not a sweep
  outcome, and this note exists so the omission does not read as an oversight.
- **D11 — the operator chooses the announce name; nothing ships a default** (the
  operator's rule: "I don't want 'Hermes for Reticulum' everywhere on the mesh"). The
  installer never writes a display name nobody typed: `Hermes (<profile>)` is a hint,
  blank re-asks, and `--enable-mesh` without `--announce-name` fails by name. Narrower
  than A17 §3, whose derived default for a config-enabled home with nothing set is
  A17's to revisit — Card A32 retires it at runtime: a config-enabled home with
  nothing set now runs as a silent node.

**Blocked by:** nothing for rows 1-9, 11, 12 and 13 (A21's installer surface shipped as
`d2a807b`, PR #18). Row 10 has one dependency and the card states it rather than denying
it: that row compares the D5 resolver with the adapter's own chain, and A17 is what makes
the adapter consult the home instead of the built-in literal (`transport.py:311`), so row
10 requires A17's resolver. Merge order otherwise free.

**Acceptance:** Each row re-runnable by a second party. **Every installer row** runs
against a temp `HOME` (never a real one) and passes `--venv <tmp>/venv --no-service`.
Row 1 and row 5 pipe stdin; rows 2-4, 6-7, 12 and 13 drive a pty (`script -qec`) where a prompt is
part of the assertion; row 8 is the only `--check` row and names its own root; row 10 runs
in-process. No row runs against the live gateway (A21's fence and its `pip install -e`
warning, both above).

1. Given an existing but empty named home — A21 D-1's "deliberately new home", never a
   nonexistent one, which is refused — When `install.sh --no-service --hermes-home
   <tmp>/... --venv <tmp>/venv` runs with stdin a pipe (D9), Then the home gets today's
   install (directory, marker, both `plugins.enabled` entries, `approvals.timeout`), its
   `.env` is absent or byte-identical, no question appears, and the run prints the three
   block lines — `RETICULUM_STORAGE_PATH=<resolved path>`, `RETICULUM_DISPLAY_NAME=`,
   `# HERMES_RETICULUM_ALLOWED_USERS=` — plus `--enable-mesh --announce-name <name>` as
   part of the printed command, together with the warning that until that command runs the
   home resolves the shared default path and runs silent (A32 retired the package-name
   default). And When the same home is installed twice, Then no file's content changes
   (`diff -r --exclude=venv_path.txt --exclude=__pycache__`).
2. Given `HOME=<tmp>` where `<tmp>/.hermes` passes A21's root predicate and its root home
   is sound, enabled and named, plus three profiles — p2 with no plugin, p3 enabled with
   its own resolved path and display name, p4 listed in `plugins.disabled` with **no
   plugin directory** — When a plain `install.sh --no-service --venv <tmp>/venv` (no
   `--hermes-home`) is driven through a pty and the answer is "all", Then the question
   offers p2 only; p2 gets the directory, the block, both `enabled` entries, no `disabled`
   entry and a typed name; p3's and p4's `config.yaml` and `.env` are byte-identical
   afterwards and p4 gains no directory; and the summary separates the root home and p3
   (already set up) from p4 (disabled).
3. Given that root plus p5, whose `plugins/reticulum/` has no `venv_path.txt`, When the
   answer is "choose each", the question lists p2 then p5 (the root home, p3 and p4 are
   not offered), p2 is answered no and p5 yes, Then p2 has no plugin directory, no `.env`
   block and neither entry (D7), p5 is repaired with the marker, the block, both entries
   and a name, p3 and p4 are untouched — p4 still without a directory — and the summary
   names p2 as declined.
4. Given a home whose `RETICULUM_STORAGE_PATH` — copied from another home or set by hand —
   names a directory another home resolves, When the sweep reaches it, Then the rotation
   notice names both homes, the rotate-fresh instruction prints (new identity, new name,
   tell peers the old address is dead), the home that keeps the shared identity is named,
   and nothing in it changes; and Given the same collision arriving through
   `platforms.reticulum.storage_path` in `config.yaml`, Then the run names that key and
   writes no `.env` value the adapter would ignore (D4).
5. Given a home listed in `plugins.disabled` with no directory, When `install.sh
   --no-service --hermes-home <home> --enable-mesh --announce-name MeshProfile --venv
   <tmp>/venv` runs piped, Then the home carries its own resolved path, that name, both
   `enabled` entries and neither name left in `plugins.disabled`, and `HERMES_HOME=<home>
   hermes plugins list` reports reticulum enabled; and When the same command runs again,
   Then it reports the home as already set up and writes nothing.
6. Given the same home, When `--enable-mesh` runs with `--check`, with `--global`, without
   `--announce-name`, or with `--announce-name` but no `--enable-mesh`, Then each exits
   nonzero naming the conflict and writes nothing; and When the home's explicit path names
   another home's directory, Then it exits nonzero with the rotate-fresh instruction
   instead of writing — the fixture is row 4's home.
7. Given an accepted home with no `RETICULUM_DISPLAY_NAME`, When the announce-name prompt
   is answered blank, Then it asks again, the directory and both entries still land
   (acceptance already happened), and only the `.env` block waits; When a name is typed,
   Then it is written verbatim; When the home already carries one, Then the prompt shows
   it and the value is byte-identical. And the only occurrences of "Hermes for Reticulum"
   in `install.sh` are the banner at `:3` and `:224` (D11).
8. `--check` prints `<home>: <resolved path> [enabled|not enabled]` for every installed
   home and for an enabled-but-not-installed home (exit 0, informational), and says so
   where two homes resolve one path (D6).
9. README and QUICKSTART carry the "More than one profile on one machine" section as of
   merge, the worked example uses only placeholder hashes (sweep-clean), QUICKSTART.md:205
   greps for the offer-and-accept wording, and README.md:93's `--check` sentence greps
   against row 8's line format.
10. Given a home with no configured path — the case that actually tests the rule — When
    `resolve_storage_path(<home>)` and the transport's own chain (`transport.py:307-312`)
    run in-process under a monkeypatched `HERMES_HOME`, no gateway start, Then they agree,
    and the value the installer writes (row 1's print or row 5's `--enable-mesh`) equals
    both; the resolver runs the same way on a bare interpreter (`PYTHONPATH=src python3
    -S`). Red before A17: the adapter still resolves the literal at `:311`.
11. `python3 scripts/security-sweep.py --untracked` clean, and the skill-doc pointer added
    per the standing spec-code-skill rule.
12. Given a named, enabled, sound home with no storage key in `config.yaml` or `.env`,
    When the sweep offers it and the answer is all, Then it is listed as
    `[enabled, no own storage path]`, its `.env` gains its own resolved path, its existing
    display name is kept, and a second sweep reports it as already set up. The default
    home in the same tree is never offered; a home whose only key is a legacy or
    `config.yaml` key is not offered; an empty `RETICULUM_STORAGE_PATH=` counts as no key
    in any spelling (bare, quoted, `export`ed, or with an inline comment), and the empty
    assignment is replaced rather than duplicated. The acceptance prints the rotate-fresh
    notice for the repaired home and names the default home as the keeper of the shared
    identity.
13. Given an existing but empty named home as the target of a TTY run, When the sweep is
    answered no, Then the home is byte-identical (no plugin directory, no entries, no
    approvals) while the global setup still ran; the same fixture answered all installs
    it. A piped run keeps the single-target install.

**Status:** merged 2026-12-03 (PR #31, squash `ad48568`). Ruled 2026-12-01 — D1-D11
closed by the operator: D1 revised by them the same day (single-target prompt → per-profile
sweep), D7 and D8 re-specified after review to
match the code (the loader's `plugins.disabled` deny-list, and copies that inherit an
absolute path), D9's non-sweep rule and D10's scope decided. D8 was narrowed again on
2026-12-02 during the build review: the setup fact is an explicit storage key, and a
named home with no key is offered the block because the adapter reads the default
literal until A17. Each entry records its own
history rather than being rewritten to look unanimous.
Build in a fresh session, to the acceptance list above. Citations into `tasks.md` here
are textual anchors (heading or paragraph quoted verbatim), not line numbers: this file
is the one every card edits, so a numeric coordinate has a half-life of one merge. A21
carries three dated amendments from this card — D-2 and D-4 (the interactive write paths:
single target, sweep, `--enable-mesh`) and D-5 (conditional entries) — so its record
reads as amended rather than contradicted.

**Built** 2026-12-02 on `step/A31-per-profile-mesh-bringup` off `dev@d50ea79`, PR #31,
merged 2026-12-03 (squash `ad48568`):
the sweep, `--enable-mesh`, the D5 resolver and the operator docs are in place; collected
550 (518 at base), real-base 545 passed / 2 skipped / 3 deselected and CI-stub 543
passed / 4 skipped / 3 deselected (the two modes differ by a skipif pair);
acceptance rows 1-9, 11-13 PASS, row 10 BLOCKED on A17 as stated. GitHub Actions was in a
major outage at open time, so the local runs are the evidence.

## Card A19: License close-out — exact pins, terms where users meet them

**Build:** Finish what ADR-0002 decided. `pyproject.toml` declares `rns` and
`lxmf` as ranges; the ADR ruled exact pins — "a range can resolve to a version
whose source nobody here has read" — and spec §11 completes the thought: "the
same exposure the vendoring argument rejects." The delta was never applied.
Pin both `==` the uv.lock resolved pair — at proposal time rns 1.6.1 /
lxmf 1.3.1 — a self-consistent pair, since lxmf 1.3.1 declares `rns>=1.6.1`
in its own PyPI metadata (checked 2026-11-21), so the exact pins cannot
contradict the dependency. Run the suite in both gateway modes at that pair,
and record the pair in the card status line so the release note names it. Then put the
Reticulum License where a user meets it. The README License section says only
"MIT"; the wheels carry `License: Reticulum License` in metadata with no
conditions text; upstream the terms live in each repo's LICENSE file and the
manual license page, and in the header of most RNS source files (77 of the
105 .py files the 1.6.1 wheel installs) but almost none of LXMF's (1 of the
10 files its 1.3.1 wheel installs) — measured in the live gateway venv,
2026-11-21 — and nowhere a downstream install meets them. (RNS also carries
third-party parts under other licenses: `vendor/` (i2plib among them),
pure25519, and `Interfaces/util/netinfo.py` under a 2014 Stefan C. Mueller
MIT header.) The license
is MIT-shaped with three conditions: no use in "any kind of system which
includes amongst its functions the ability to purposefully do harm to human
beings", no use in creating AI/ML training datasets, and the copyright and
permission notice travels with any copy. Canonical source:
https://reticulum.network/manual/license.html. Add a third-party
notice to the README quoting them, and make `install.sh` print the same notice
before its `pip install` step — on both the default-venv path and
`--venv PATH` (which installs this package, and with it rns/lxmf, into a
chosen existing venv rather than creating one).
**Spec basis:** `docs/adr/0002-pin-rns-lxmf-not-vendor.md` (Accepted) and the
licensing half of spec §11; the instance-sharing half of §11 covers why one
rnsd serves several adapters. The ADR's own "spec §14" implementation-delta
pointer is a misreference — §14 is error taxonomy — and the un-carded list in
this file kept the pin parked under the same wrong pointer until this card;
both corrected above.
**License posture, honestly stated:** the Reticulum License grants use subject
to its conditions; no clause names "dependency" or "transport" use as a
permitted category. Our reading — ours, not an upstream blessing — is that
installing rns/lxmf from PyPI at setup time and running them as the mesh
transport sits inside the grant, while vendoring their source into a
crawler-visible public repository is the exposure the dataset clause aims at.
Upstream does warn — but not where a pip install meets it: both PyPI
descriptions in the pinned pair (checked 2026-11-21) call the copyright and
license assertions that machine/LLM-generated derivatives of the projects
make "void grants", and warn that "all downstream projects using the
infringing derivatives, are directly and personally liable for the legal
consequences". The package metadata carries a single `License: Reticulum
License` field and no conditions text — the warning itself only rides along
in the embedded long description, which pip never prints. Nothing at
install time shows a user the conditions, which is why install-time
disclosure is part of this card rather than optional polish.
**State on this box (checked 2026-11-21):** the supported gateway path
imports RNS from the venv named in `~/.hermes/plugins/reticulum/venv_path.txt`
(Projects/rns_hermes_endpoint_private/venv), which already runs rns 1.6.1 and
lxmf 1.3.1 — the pin codifies the live state rather than changing it, and no
rns 1.5.4 exists on this box. The same fact cuts the other way: that venv is
the live adapter's import root, so an `install.sh` re-run here touches the
running gateway. Do not re-run install.sh on this box until the pinned pair
has had its live check on the RNode.
**Blocked by:** nothing.
**Acceptance:**
1. `uv lock --check` passes and a test asserts pyproject's pinned rns and
   lxmf versions equal the uv.lock resolved pair; no range specifiers left.
2. Suite run in real-base and CI-stub modes at the pinned pair. Name the two
   known reds so review does not chase them:
   `test_core.py::TestBridgeLiveness::test_sd_notify_sends_to_socket` and
   `test_tool_emoji.py::TestParityWithInstalledGateway::test_table_has_no_undeclared_extras`
   — both reproduce at dev in the same environment (measured 2026-11-21,
   2 failed / 647 passed / 4 skipped); any other failure must be proven
   pre-existing at base per the house rule.
3. README License section and install.sh both contain the dataset-clause
   sentence verbatim ("shall not be used, directly or indirectly, in the
   creation of an artificial intelligence…") and the license URL — asserted
   by a test that greps both files, not by review prose.
4. Still no vendored RNS/LXMF at the merge commit: `git grep -l -E 'This file
   is part of RNS|^# Reticulum License' -- ':!docs'` returns nothing, and
   `git ls-files | { grep -icE '(^|/)(rns|lxmf)[-/_.]|\.(whl|tar\.gz)$' || true; }`
   stays 0 — one net for vendored dirs, renamed modules and wheel/sdist
   archives, with the `|| true` keeping a zero count from reading as command
   failure.

**Status 2026-11-23:** merged in PR #5 (squash `e75e6b0`). Built on `step/A19-license-pins-and-terms`. `pyproject.toml`
pins `rns==1.6.1` / `lxmf==1.3.1` (the uv.lock pair, unchanged by `uv lock`), and
`tests/test_license_posture.py` holds the mechanical claims — pins equal the lock,
the three condition sentences plus the manual URL appear in README's License section
and in `install.sh` ahead of the install branch, the notice orders ahead of both pip
commands, and both vendoring nets stay empty. Measured at head with `TMPDIR=/tmp`:
real-base 660 passed / 4 skipped / 1 failed (the carded `test_tool_emoji` parity
red); CI-stub 656 passed / 9 skipped / 0 failed against base's 644 / 9 / 0, so the
delta is exactly the new tests. Against the card's acceptance 2, the second carded
red (`test_sd_notify_sends_to_socket`) only fails when `TMPDIR` is this profile's
long scratch dir — an AF_UNIX path-length artifact, not the tree — so the card's
"2 failed" line describes that environment. The stub recipe needs a writable empty
`HOME` because the transport tests pass a `storage_path=` kwarg that
`ReticulumTransport.__init__` drops (`plugin/transport.py:168-172`), so the default
expands from `HOME`; with `/nonexistent` that is 28 failures in
`test_reticulum_transport.py` at both base and head — a test defect to card, not an
effect of the pins. Evidence rows: `verification.md` § Card A19.

## Card A20: `ReticulumTransport` drops its own `storage_path` argument

**Build:** `__init__` accepts `storage_path` (`plugin/transport.py:142`) and never uses it:
`self.storage_path` is built from `extra`, then the scoped env reader, then the
`~/.hermes/.reticulum-gateway/storage` default (`plugin/transport.py:168-172`). A caller who
passes the kwarg believes storage is isolated and it is not. Production is unaffected — the
adapter passes settings through `extra` (seeded by `registration.py`) — but every transport
test that calls `.start()` with the kwarg (nine call sites in
`tests/test_reticulum_transport.py`: 357, 489, 610, 665, 798, 805, 820, 833, 843;
coordinates as of dev@`ba5b5c2`, where every line reference in this card was measured)
actually runs `os.makedirs` (`plugin/transport.py:266`) against the default path
expanded from the developer's `HOME`. That makes suite results depend on the environment: measured 2026-11-25
at dev@`ba5b5c2`, the documented CI-stub recipe with `HOME=/nonexistent` gives 28 failed /
27 passed in that file — `PermissionError` from `makedirs` under `/nonexistent` — while a
writable `HOME` is green. A19 spent two review rounds disagreeing over whether those numbers
reproduce (recorded in its verification row 2) before the A19 build filed this as GitHub
issue #6 and stayed out of scope.
**Spec basis:** none — API honesty and test honesty; same defect class as A15/A16, a green
suite not doing what it claims, and it poisons the CI-stub evidence mode every card leans on.
**Ruling:** the fold (option 1 from issue #6), chain order `extra` > kwarg > scoped env >
default: it keeps the documented constructor API, makes the nine existing test call sites
mean what they say, and leaves `extra` authoritative, so production cannot be surprised.
The sibling named parameters (`display_name`, `announce_interval_min`, `rns_config_path`)
are still accepted and dropped — same defect class, filed as issue #8 rather than widened
into this card. Senior review (2026-11-25, first pass) ruled to keep the fold: deletion
would rewrite the nine call sites and silently drop an advertised argument to buy
consistency with no behavioral gain.
**Acceptance:**
- Given `ReticulumTransport(storage_path=X)`, Then `self.storage_path == expand_path(X)` —
  the argument reaching the attribute is pinned by a test, not just demonstrated in the diff.
- Given the whole chain: `extra`'s `storage_path` beats the kwarg, and the kwarg beats the
  scoped env variable — chain order pinned by a test, since the fix defines it.
- Given a transport built with an isolated storage path and a monkeypatched `HOME`, when it
  `.start()`s, Then nothing is created under that `HOME` — red before (the makedirs hits the
  default under the fake home), green after.
- Given the CI-stub with `HOME=/nonexistent`, when the transport test file runs at head,
  Then 0 failures (base: 28). The full suite in real-base and CI-stub modes matches the base
  run except for this card's new tests.
- The comment at `tests/test_reticulum_transport.py:734` ("the `storage_path` kwarg is legacy
  and ignored") states the defect as fact — it becomes false with the fix and is corrected
  here, not left behind.
**Status:** merged 2026-11-25 (PR #7, squash c1dec26 into dev). Senior GO 4/5 on the
first pass with docs/test-hygiene conditions, GO 5/5 confirming they were applied;
greptile 5/5 with its one thread auto-resolved. Carded 2026-11-25 from GitHub issue #6
(owner directed the same day). Branch `step/A20-transport-storage-path` (deleted on
merge). Evidence rows: `verification.md` § Card A20.
## Card A21: `install.sh` installs into one hardcoded Hermes home, so every extra profile drifts

Source: live switch-over of the supported gateway path to the release checkout on
2026-11-26 (`install.sh --no-service` reported success; the second profile kept running the
retired bridge's code — see "Evidence of the gap").

**Build:** Thread the Hermes home through `install.sh` — a flag surface plus `HERMES_HOME` resolution —
so the shim copy, both `venv_path.txt` roots, the `mesh-tool-gate` copy, the config
enablement and the next-steps output land in the home the operator names, instead of only
`${HOME}/.hermes`. This means:

- `--hermes-home PATH` / `HERMES_HOME` resolution (D-1) feeding the plugin-dir, config and
  marker write paths — including `:205`'s `mkdir -p "${HOME}/.hermes"`, which must follow
  the selected home or be conditional, or a profile install manufactures the default home
  it was told not to touch;
- a new read-only `--check` subcommand: the drift report of D-4 (the one place the card
  adds a subcommand, ruled in deliberately);
- the service step is skipped when the target home is not the default one (D-6) — the
  archived bridge unit must not be enabled against a profile;
- `--global` mode currently writes `$VENV_DIR` into the marker (`install.sh:181`) although
  that mode never creates it (`:109-112` is not on that path), which under D-4(a) would
  make every `--global` home permanently red; the marker write lists only roots the run
  actually used, conditioned on `INSTALL_MODE == venv` — not on path existence: the default
  `${SCRIPT_DIR}/venv` (:22) exists on any box that ever took a default install, so an
  `-d` test would list a venv the global run never used, and the shim would prepend it
  (`__init__.py:101-106` — the A22 shadowing class) while `--check` reads green. The script
  already computes the right value (`BRIDGE_VENV=""` for global, `:338-344`);
- `--check` must branch out before the A19 license notice (`:86-102`) and the install
  branch, or every check prints twenty licensing lines; A19's ordering test pins the
  notice ahead of the `INSTALL_MODE` branch (`verification.md:256`), so the placement is
  chosen against that test, not guessed;
- the script's own help (`:6-15` usage banner, `:46-53` `--help` block) gains
  `--hermes-home` and `--check` — an undocumented flag surface is this card's defect in
  miniature;
- the next-steps text (`install.sh:455-456`): today it directs the operator to put
  `RETICULUM_*` and `HERMES_RETICULUM_*` in `~/.hermes/.env`, and for a profile install
  that is the wrong home — the profile's adapter hydrates secret sources from the profile
  home (`run_adapters.py:1095`), so an allowlist written by the installer's own
  instructions lands where nothing reads it and deny-by-default
  (`_shared.platform_gate_env`, `spec.md:238`) silently rejects every peer. One echo line;
  the same silent-drift failure this card exists to kill.

Not retargeted, and stated so the acceptance guard can name them: `${HOME}/.reticulum`
(mkdir + example config copy, `install.sh:138-147`) and `${HOME}/.lxmf/storage` (`:152`)
are OS-home RNS/LXMF directories, not Hermes-home artifacts — they belong to the shared
rnsd this repo's README supports. (A17's per-profile storage is a different path,
`$HERMES_HOME/.reticulum-gateway/storage`; no conflict.) The `${SCRIPT_DIR}/.env`
interaction (`:156-161`) stays checkout-scoped.

**Spec basis:** No spec section prescribes the installer's target home — checked, not assumed: §16 is the
adapter-invariant list (`spec.md:598-610`) and §17.5 is the env-vs-YAML config gap
(`spec.md:662-669`); neither is about install targets. The closest spec fact is §16's
invariant **"Profile-scoped env reads fail closed and never fall back to `os.environ`
under multiplex"** (`spec.md:604`) — profile isolation is spec'd behavior, and that is the
design pressure behind this fix.

The basis is therefore an observation with code citations, not spec prose: Hermes resolves
its home as context override → `HERMES_HOME` → platform default
(`hermes_constants.py:207`); a named profile's home is `<root>/profiles/<name>`
(`named_profile_home`, `hermes_constants.py:358`; the profiles-root check is
`_is_hermes_profiles_root`, `:336`); directory plugins are discovered per home at
`$HERMES_HOME/plugins/` (`plugin_loader.py:82-88` — `def` at :82, and it returns `None`
when the directory is missing, which is why the installer's `mkdir -p` at `:168` matters);
and the multiplexed gateway discovers plugins inside each profile's own runtime scope
(`gateway/run_adapters.py:1099-1102`; the dispatcher is `_start_secondary_profiles` at
`gateway/run_startup.py:1407`, comment at `:1416`). The shim's own contract is already
home-agnostic (`plugins/reticulum/__init__.py:41-42` resolves `venv_path.txt` from
`__file__`, `_roots()` `:45-62` reads the roots). Only the installer hardcodes the
destination. (Citation convention, as elsewhere in `tasks.md`: `install.sh`,
`plugins/reticulum/…`, `.gitignore` are this repo; `hermes_constants.py`,
`plugins/plugin_loader.py`, `gateway/…` are the Hermes core installation.)
Whether any of this should become a spec statement is the operator's call, not this
card's — it authors none.

**Blocked by:** Nothing hard. Sequencing: **A6 (open)** edits the same config-editor block
(`install.sh:215-326` — three write paths; five `raise SystemExit(0)` sites at `:254`,
`:267`, `:276`, `:284`, `:303`, of which `:276`, `:284` and `:303` write nothing; the
third write path at `:318-319` has no early exit), so whichever card lands second rebases
onto the other's branch conditions. A19's install-time notice text (`install.sh`, ahead of
the install branch) is untouched by this card. (A6's own cited install.sh line numbers are
stale against the current file; the rebase fixes A6's numbers rather than inheriting them.)

**Evidence of the gap:** Observed on this box, 2026-11-26 (PII rule respected: no paths outside `~/`, no hashes, no
hostnames, no session ids):

- `install.sh --no-service` from the release checkout finished green and rewrote the default
  home's shim (`~/.hermes/plugins/reticulum/`) with both roots naming the release checkout.
- A second profile's shim (`~/.hermes/profiles/<profile>/plugins/reticulum/`) still named the
  retired bridge checkout's `venv` and `src`, with a stale shim body one revision behind
  (no `reversed(_roots())`, no deps-path comment) and a stale `mesh-tool-gate`.
- Consequence: while the default profile connected on the release code, the second profile
  connected on the retired code — the gateway logged a happy `✓ reticulum connected
  (profile: …)` line for both. Nothing in the install output, the gateway log, or `hermes
  status` says "this home was not installed".
- Repair was by hand (copy the two plugin directories, rewrite `venv_path.txt`, restart).
  That hand-repair is the procedure this card replaces.
- Installer side, same session: `install.sh:167`
  `HERMES_PLUGINS_DIR="${HOME}/.hermes/plugins"`; `:204`
  `HERMES_CONFIG="${HOME}/.hermes/config.yaml"`; `:205` `mkdir -p "${HOME}/.hermes"`; `:456`
  the next-steps text names `~/.hermes/.env`. No branch anywhere in `install.sh` consults
  `HERMES_HOME`.

**Ruled:** recommended by peer, adopted by operator 2026-11-26; senior fifth-pass review
**GO 4/5** (2026-11-27).

D-1. **Flag surface.** `--hermes-home PATH` plus honouring `HERMES_HOME`; precedence
flag > env > default. No `--profile` sugar — resolving `<root>/profiles/<name>` in bash
duplicates `hermes_constants` root logic and invites drift. The documented profile
invocation is `--hermes-home <root>/profiles/<name>`. **Nonexistent target refused:** when
a *named* home (flag or env) does not exist, the installer refuses by name and exits
nonzero — `mkdir -p` for a named home blesses a typo as a green install no gateway ever
reads, the exact failure class this card exists to kill. Only a **resolved** default home —
the path equals `${HOME}/.hermes` whether the flag, the env or neither selected it, the same
resolved-value test D-6 uses — keeps today's create-on-install semantics (`:205`): on a fresh
box `HERMES_HOME=${HOME}/.hermes` creates the home (the default, not a typo), while
`HERMES_HOME=${HOME}/.hermes2` is refused. An existing but empty named directory is
accepted (a deliberately new home). **Profiles-root predicate, pinned:** the refusal
applies when the *named target itself* is a directory named `profiles` whose parent is a
Hermes root under the single root predicate used across this card (`_is_hermes_profiles_root`,
`hermes_constants.py:336-355` — marker files, a root named `.hermes`, the default root, or a
`profiles/.deleted` tombstone) — so `--hermes-home <root>/profiles` cannot install into the root. An ordinary home that
merely *contains* a `profiles/` subdirectory (every multiplex root home, including
today's default) is accepted; without this pinning, D-2's own default-home path would be
refused by its own clause.

D-2. **Default stays `${HOME}/.hermes`.** No flag, no env: byte-identical to today.
**Amended 2026-12-01 by A31 D1/D7/D9:** with no TTY this decision stands
unchanged — one target, today's writes, no questions. An interactive run instead
sweeps the homes A31 marks offered (a broken install, a home with no install, or
an enabled home with no announce name); a collision is A31 D4's notice and no
write, and a home listed in `plugins.disabled` is never touched. "No flag, no
env: byte-identical" therefore describes the unattended path, and row 4 below is
that path once it pins its stdin.

D-3. **One venv, many homes.** Statement-only — like D-8, it constrains design, not a
row. A home may name a shared venv + `src/`; the per-home artifact is the plugin
directory, not the interpreter. Coupling stated: a shared venv must satisfy every home's
gateway interpreter — which is exactly why the sibling finding (A22) matters.
One operational sequencing caveat: a second home installed against the shared venv re-runs
`pip install -e` into the venv the *first* home is live-importing (`install.sh:114-116`) —
A19's fence applies across homes, so order installs with that in mind.

D-4. **Sweep or single target.** Install stays single-target. `--check` is ruled in as a
**read-only** drift report with its own target: `--check [ROOT]`, `ROOT` defaulting to
`${HERMES_HOME:-${HOME}/.hermes}` — the *root* (a home plus its `profiles/`); honouring
`HERMES_HOME` matters because README.md:118 documents exactly that env for a dedicated
profile, and a check that ignored it would scan an unrelated root and exit green.
**`--check` combined with `--hermes-home` is refused by name** — the flag names a home to
write; letting it half-name a scan root while D-4's stated semantics ignore it would scan
homes the operator never asked about, possibly green. `--check` validates its ROOT: a
nonexistent ROOT exits nonzero naming it; a ROOT that exists but is no Hermes root under
the card's single root predicate (D-1: marker files, a root named `.hermes`, the default
root, or a `profiles/.deleted` tombstone) is reported
"not a Hermes root" and exits nonzero — a typo'd ROOT scanning nothing and printing the
not-installed line is the same false green, moved from the write path to the read path.
Limitations are printed in the check's own output — first: a home installed *outside* any
root (D-1 permits `--hermes-home <tmp>/alt`) is invisible to `--check` unless named as ROOT.
**Amended 2026-12-01 by A31 D1/D9/D10:** this decision now governs **three write
paths** — the non-interactive single-target install, the interactive per-profile
sweep, and `--enable-mesh` for one named home — and its report classes apply to
all three. Single-target is the unattended case only; the sweep offers the homes
A31 D8 finds needing work and installs into each accepted one, while a collision
is D4's notice and no write. `--enable-mesh` is `--check`'s read-only contract's
opposite and is refused when combined with `--check`.
`--check` walks
`ROOT/plugins/reticulum/venv_path.txt` and every
`ROOT/profiles/*/plugins/reticulum/venv_path.txt` — dot-directories excluded, since
`profiles/.deleted` is a real directory (`hermes_constants.py:331`) and a tombstone
printing as a not-installed home would confuse the check's own output — and reports:
(a) a home whose marker names root paths that do not exist — drift, exit nonzero (the
Build's `--global` marker conditional is what keeps such a home from being permanently
red for the wrong reason);
(b) a home with no `plugins/reticulum/` directory at all — **not** drift: an informational
"adapter not installed here" line, exit 0, or every fresh box is permanently red;
(c) a home with `plugins/reticulum/` present but **no** `venv_path.txt` — the shim's own
contract needs the marker (`__init__.py:41-42` resolves it from `__file__`), so this is a
broken install: report it, exit nonzero.
No "foreign checkout" detection — there is no registry of legitimate checkouts, so
existence is the whole check. The other two limitations, also printed in the check's own
output:
when `HERMES_RETICULUM_VENV` (`plugins/reticulum/__init__.py:49-51`) overrides the marker
at runtime, the check cannot see that; and the marker attests to roots, not to the age of
the copied `mesh-tool-gate` — a fresh marker beside a stale gate reads green (a gate
`plugin.yaml` version compare is available — `src/hermes_reticulum/mesh-tool-gate/plugin.yaml`
carries a `version` field — but comparing copied-tree versions is A21-adjacent scope;
this card prints the limitation instead). Sweeping **writes** are out:
a re-run rewrites the venv the running gateway imports from (`install.sh:114-116`; A19's
note in its "State on this box (checked 2026-11-21)" paragraph, above: the checkout venv "is the live adapter's import root, so an
`install.sh` re-run here touches the running gateway"), and the documented consequence of
the restart that follows is in our own docs — "A restart drops the live gateway session
(in-flight chats end); pick the moment" (`docs/skills/updating-the-adapter.md:71`).
Operators run installs outside live turns; this goes in the docs (D-7).

D-5. **Config-editor parity.** Same two writes per home (`plugins.enabled`,
`approvals.timeout: 900`), same "existing user value is left alone" convention. The editor
block is *already* parameterised on the config path — `:215` passes `"$HERMES_CONFIG"` as
`argv[1]`, `:221` reads it — so A21's delta there is the two HOME-hardcoded lines `:204`
(config path) and `:205` (`mkdir -p "${HOME}/.hermes"`, which must follow the selected
home or a profile install manufactures the default home), nothing more; the `:198-200`
comment above the heredoc names the old config path literally and should be updated with
the two lines. Joining the early-exit branches is A6's work, not this card's. A6's prompt stays
A6's. **Amended 2026-12-01 by A31 D7:** the plugin entries become conditional on
A31's mesh prompt — a named home that declines the offer gets neither entry (a home
never asked, the no-TTY path, keeps them exactly as this decision writes them), so row 2's "both plugin names in `plugins.enabled`" describes an install
that accepted. `approvals.timeout: 900` stays unconditional there.

D-6. **Archived bridge unit.** The rendered unit goes to `${HOME}/.config/systemd/user/`
(`install.sh:378-379`) — the OS home, never a Hermes home — so the live question is what
`--hermes-home <profile> --service` does, and as written today it would render and enable
the archived unit anyway. Ruled: when the resolved target home ≠ `${HOME}/.hermes`
("non-default" means the resolved value, not merely the flag's presence — which also
catches an operator who followed README.md:118 and exported `HERMES_HOME`), the installer
**skips the service step, `--service` given or not**, and prints the skip line naming the
reason (the bridge is archived and must not be enabled against a profile's mesh identity)
in auto mode too — silently dropping an explicit flag, or silently shipping a different
artifact set because of an env var, is the same silence this card kills.

D-7. **Docs wording.** README / QUICKSTART keep `~/.hermes` as the primary example and gain
a short "installing into a profile" section showing the flag. The docs that teach operators
where to look name the default home today — `docs/skills/updating-the-adapter.md:56` and
`:83` carry the marker path literally (`:10-11` split it across lines), `README.md:139`
names the default-home plugin dir, `QUICKSTART.md:42` states the installer installs into
`~/.hermes/plugins/` and edits `~/.hermes/config.yaml`, and `QUICKSTART.md:154`'s remedy
says "re-run `install.sh`" without naming a home. They gain "the
`plugins/reticulum/venv_path.txt` under the home you installed into (check with
`install.sh --check`)"-style wording and the remedy names the home. README.md:118 is
itself ambiguous between `HERMES_HOME` naming the multiplex root and naming one profile's
home — the docs pass disambiguates it, or an operator installs into the root and wonders
why the profile is still stale.
Plus one operator caution, lead first with the mutation and second with the restart: a
re-run while the gateway is live rewrites the venv the live adapter is importing
(`install.sh:114-116`; A19's fence, its "State on this box (checked 2026-11-21)" paragraph, above), and the restart that follows ends
the live session — "A restart drops the live gateway session (in-flight chats end); pick
the moment" (`docs/skills/updating-the-adapter.md:71`). Do not assert in the docs what a
mesh peer sees beyond that: an interrupted turn leaves a fenced session, freed when its
300-second turn lease expires or its holder is found dead (`persistence/authority/coordination.py:477`; TTL default `agent/runtime_session_store.py:362`) and the
peer-visible path is A12/A14 territory — verify before shipping a stronger claim. Run
installs and `--check` outside live turns. A19's license notice text stays verbatim.

D-8. **Naming.** A21 lands alone; the interpreter finding becomes its own card (A22).
Tracker: both gaps are already filed upstream as strtPath/hermes_reticulum_platform issue
#11 — when these cards land, split #11 or reference-and-close it so the tracker does not
double-count. #11 also asks for `--profile` sugar, which D-1 explicitly declines; record
that in the split/close note so closing #11 does not read as ignoring the ask.

**Acceptance:** Each row re-runnable by a second party. **Every installer row** runs against a temp
`HOME` (never a real one) and passes `--venv <tmp>/venv --no-service`. Exactly two
exceptions, each stated in its own row: **row 10** passes `--service` instead of
`--no-service` and still passes `--venv <tmp>/venv`; it additionally stubs `systemctl`
on `PATH` (`systemctl --user` reaches the operator's real user manager regardless of
`HOME` redirection — `install.sh:373-374`, `:422-432` — so an unguarded second-party run
mutates the live gateway and can re-enable the deliberately archived bridge unit).
**Row 12** tests `--global` mode and therefore takes **no** `--venv` flag (`--venv` sets
`INSTALL_MODE=venv` at `:29-33` and `--global` sets it back at `:34-37`; a run carrying
both is order-dependent and tests the wrong mode) — it instead stubs `pip` on `PATH`, or
the run reaches `:128`'s real `pip install --break-system-packages -e "$SCRIPT_DIR"`.
Anything about the **default** venv location is read statically from `:22`/`:110`, never
executed (`pip install -e` into `${SCRIPT_DIR}/venv` is this box's live import root —
A19's fence, its "State on this box (checked 2026-11-21)" paragraph, above).

1. Given a temp root `<tmp>/.hermes/` with `plugins/` already created (so an untouched-directory
   assertion proves something about a directory that existed) and `profiles/p2/config.yaml`
   whose `plugins.enabled` is empty, When `install.sh --no-service --hermes-home
   <tmp>/.hermes/profiles/p2 --venv <tmp>/venv` runs, Then under that profile home exactly:
   `plugins/reticulum/` equal to the checkout's **minus** `venv_path.txt`
   (`diff -r --exclude=venv_path.txt --exclude=__pycache__` — the marker is written into the
   destination at `install.sh:180-183` and is gitignored (`.gitignore:57`), `cp -r` copies
   any `__pycache__` (`:177`), so whole-directory byte identity is unachievable; assert the
   marker separately: two lines, `<tmp>/venv` then `<checkout>/src`);
   `plugins/mesh-tool-gate/`; and `<tmp>/.hermes/plugins/` — the default home's plugin
   directory, a *different* home from the target — untouched (before/after `find -newer`
   snapshot).
2. Given the same temp home, When the run finishes, Then that home's `config.yaml` parses as
   YAML with exactly one top-level `plugins:` key, both plugin names in `plugins.enabled`, and
   `approvals.timeout: 900`.
3. Given a profile config that already sets `approvals.timeout: 300` and lists an unrelated
   plugin, When the run finishes, Then both survive **at the value level** (the
   `plugins:`-present path round-trips through `yaml.safe_dump` at `:318-319`, so comments
   and formatting do not survive by design — assert parsed values, not bytes), no duplicate
   top-level key appears, and the exit code is 0 (assert with system `python3`, not the venv's
   PyYAML — per the sibling finding that venv's C extensions can be foreign-ABI).
4. Given no `--hermes-home` flag and `HERMES_HOME` unset, When the run executes with `HOME` pointed at a temp
   dir, stdin a pipe (A31 D9: a TTY here would prompt), and `--venv <tmp>/venv --no-service`
   per the preamble, Then every **home-scoped**
   write (plugin dirs, markers, `config.yaml`) lands under `<tmp>/.hermes/…` with the same
   file set and content rules as today (D-2 back-compat). The default venv location is a
   **static read** of `:22`/`:110`, never an execution (`python -m venv ${SCRIPT_DIR}/venv`
   at `:109-112` and the `source` at `:114` run before any `pip` stub could matter); same
   for the `${SCRIPT_DIR}/.env` interaction (`:156-161`).
5. Given `HERMES_HOME=<tmp>/alt` (an existing dir), When the run executes with no
   `--hermes-home` flag, Then the target is `<tmp>/alt` — D-1 ruled flag > env > default,
   so the outcome is assertable, not disjunctive — and no `<tmp>/.hermes` path is created
   (the `:205` mkdir followed the selected home). And given `HERMES_HOME=${HOME}/.hermes`
   on a fresh box, the default home is created, not refused (D-1's resolved-value rule).
   And given `--hermes-home <tmp>/no-such-dir`, the run exits nonzero naming
   the path and creates nothing (D-1 refusal). And a home that merely contains a `profiles/`
   subdirectory is accepted (D-1 predicate pinned), while `--hermes-home <root>/profiles`
   under a Hermes root is refused by name. And given both `--hermes-home <tmp>/flag-home`
   and `HERMES_HOME=<tmp>/env-home` (both existing), the **flag** target is the one
   installed into (D-1 precedence exercised, not just named).
6. Given homes whose fixtures are each **built by a real install run into that home** (so a
   `config.yaml` exists and no fixture trips the "not a Hermes root" rule before any drift
   report), then **mutated per case**: one whose `plugins/reticulum/venv_path.txt` names a
   root that does not exist, When
   `--check` runs, Then it exits nonzero, names that home and the stale root, and writes
   nothing; a home with no `plugins/reticulum/` directory is reported as not-installed and
   does not make the exit code nonzero; a home with `plugins/reticulum/` but no marker is
   reported and exits nonzero (D-4(c)); `--check` with `HERMES_HOME` set and no `ROOT`
   argument scans the `HERMES_HOME` root (D-4 default); a nonexistent `ROOT` exits nonzero
   naming it; an existing `ROOT` failing the card's root predicate is
   reported "not a Hermes root" and exits nonzero; `--check --hermes-home <anything>` exits
   nonzero naming the combination; the output prints all three stated limitations —
   outside-ROOT invisibility, the `HERMES_RETICULUM_VENV` override, and marker-attests-roots-
   not-gate-age; the `profiles/.deleted` tombstone produces no output line (D-4 walk).
   Remediation is a separate install run naming that home.
7. Given the new tests, When the CI pytest job runs, Then they pass in a `HOME`-redirected
   fixture — and fail if `install.sh` writes outside the explicit allow-set: the selected
   home, `$SCRIPT_DIR` (default venv and `.env` are checkout-scoped, `:22`/`:110`/
   `:156-161`), the explicit `--venv` target, `${HOME}/.reticulum` and
   `${HOME}/.lxmf/storage` (`:138-147`, `:152` — OS-home RNS/LXMF artifacts, not
   Hermes-home artifacts, per Build). Not `${HOME}` wholesale: a stray write into the
   *default* home during a profile install must fail the guard it advertises. A guard that
   forbade the checkout paths would contradict the script under test. Note the guard's
   boundary honestly: `$SCRIPT_DIR` in the allow-set contains the default venv by design
   (home-scope proof, not a net), so row 7 is **not** the safety net for the venv-mutation
   class — the preamble's flag rules are. If the guard matrix includes a `--global` run, it
   stubs `pip` there per the preamble's row-12 exception.
8. Given a profile-home install, Then the next-steps output names the **selected** home —
   its `.env` pointer paths `<selected home>/.env`, not `~/.hermes/.env` (a grep for
   `/home/`/`/Users/` cannot catch that defect), and same for the `RETICULUM_*` guidance
   (`install.sh:455-456`).
9. Given the diff, When `python3 scripts/security-sweep.py --untracked` runs, Then exit 0;
   and the diff adds no literal absolute home path (`/home/…`, `/Users/…`) to the script —
   runtime echoes of `$VENV_DIR`/`$RETICULUM_PLUGIN_DST`/`$UNIT_DST`/`$HERMES_CONFIG`
   (`:107`, `:184`, `:253`, `:442`) are fine and expected.
10. Given `--hermes-home <tmp>/.hermes/profiles/p2 --service --venv <tmp>/venv` with
    `HOME=<tmp>` and `systemctl` stubbed on `PATH`, Then no unit file exists under
    `<tmp>/.config/systemd/` (any path), the stub was **never invoked**, and the output
    contains the named skip line (D-6; same skip line expected in auto mode — assert it
    there too). And the negative half: `--hermes-home ${HOME}/.hermes --service
    --venv <tmp>/venv` (the **resolved default** named via the flag) with the same stub →
    the stub **is** invoked and no skip line prints — D-6 keys the skip on the resolved
    path, not on flag presence.
11. Given the docs diff, Then README/QUICKSTART carry the "installing into a profile"
    section; `docs/skills/updating-the-adapter.md:56`/`:83` and the split path at `:10-11`
    no longer name only the default home; `README.md:139` and `QUICKSTART.md:42` are
    generalised; `QUICKSTART.md:154`'s remedy names the home; `README.md:118` is
    disambiguated (root vs one profile's home); and the live-turn caution leads with the
    venv mutation (`install.sh:114-116`), restart second, without unverified peer-visible
    claims (D-7).
12. Given `--global --no-service` with `HOME` redirected, **no `--venv` flag, and `pip`
    stubbed on `PATH`** (per the preamble exception; the stub records its args — without
    it, `:128` performs a real editable install outside HOME; `--no-service` stated here
    too because in `--global` the target is the resolved default, so D-6's skip cannot
    fire and an omitted flag reaches the real user manager at `:422-432`), Then the marker
    lists only the roots
    that mode actually used — `src`, no venv line (`INSTALL_MODE`-conditioned, `:338-344`
    model) — and `--check` on that home exits green; no mode other than venv can put a
    venv root in the marker.
13. Given `install.sh --help` and the usage banner, Then both list `--hermes-home` and
    `--check` (`:6-15`, `:46-53`).

**Out of scope:** - Per-profile mesh identity and default storage path (A17), ACL profile scoping (A11), the
  config editor's prompt behaviour (A6). The archived bridge's code is frozen; only its
  install-time enablement is fenced here (D-6).
- Anything about which checkout an operator *should* run; this card only removes the reason a
  home silently keeps an older one.
- A connect-time log line naming the plugin home / import root (`gateway/run_adapters.py:1384`
  already logs the profile name; one addition naming the import root would have made tonight
  self-diagnosing). Candidate follow-up card — the cheapest permanent fix for "nothing says
  this home wasn't installed", but not this card's scope.

**Sibling finding — not this card (candidate A22):** `install.sh:66` prefers `python3.13 python3.12 python3.11 python3` when creating the venv, so
the venv can be a different **minor** than the gateway interpreter. The shim then prepends that
venv's `site-packages` to the gateway's `sys.path` (`plugins/reticulum/__init__.py:99-106`,
`sys.path.insert` at `:105`), so
wrong-ABI C extensions in it shadow the gateway's own (`_yaml.cpython-311-*.so`,
`_cffi_backend.cpython-311-*.so` under a 3.14 gateway on this box — PyYAML degrades to its pure
parser, cffi fails after the shim is loaded). Observed 2026-11-26 as an install-time 3.11 venv
under a 3.14 gateway; rebuilding the venv on the gateway's interpreter fixed it.

Suggested shape if carded: choose the interpreter from the Hermes installation the target home
belongs to (or refuse a mismatch by name), assert the venv's `sys.version_info[:2]` equals the
gateway's in a test, and never prepend a foreign-ABI `site-packages`. Card it separately per the
no-scope-expansion rule.

**Status:** merged 2026-11-28 (PR #18, squash `d2a807b`); proposed 2026-11-26 — peer
recommendation adopted by the operator; passed senior review **GO 4/5** (fifth pass,
2026-11-27) with zero blocking issues and that pass's eight non-blocking nits folded in;
carded into `tasks.md` 2026-11-27 (this PR). Line references to `tasks.md` inside this card
are coordinates as of dev@`faa63b5`, where they were measured. Evidence rows:
`verification.md` § Card A21.


## Card A23: embedded transport lifecycle, close the seams PR #20 left

**Build:** Gate `start()` on `Transport._should_run`, pin the shared-instance
`stop()` contract with a test, make the RNS fake match 1.6.1 (plain `Lock`,
dotted `expand_name` that rejects dots, a constructor that starts the
transport), and name the storage path in the stale-destination warning.

**Spec basis:** §11 (do not fight the shared instance) for the shared-instance
case. The rest is test honesty, the same class as A15/A20: a green suite that
does not exercise the shape the pinned install actually produces. The card
authors no spec text.

These are the non-blocking follow-ups from the PR #20 senior review (GO 4/5,
round 2, 2026-11-29). The code references below were measured at the squash
commit `be69bd0` on dev.

- `Transport.exit_handler` sets `_should_run = False` (`Transport.py:4980`)
  and nothing in RNS ever sets it back. `start()` already refuses a foreign
  `owner` and an unset `Transport.ready`, but a daemon stopped by the exit
  handler keeps both set while its loops are dead, so a later `start()` would
  pass both checks and report connected on a stack that processes nothing.
- No test drives `stop()` with `is_connected_to_shared_instance = True`, which
  is the desktop deployment shape. The embedded path is covered end to end;
  the shared-instance contract (deregister only our destination, never call
  the exit handler, leave the daemon alone) is not exercised anywhere.
- Fake fidelity: `_FakeTransport.destinations_lock` is a
  `threading.RLock()` where RNS uses a plain `Lock` (`Transport.py:288`). The
  sweep is deadlock-safe only because it deregisters outside the lock; with a
  reentrant lock a future edit could move the deregistration inside the block,
  pass the suite, and deadlock in RNS. `_FakeDestination.expand_name` joins
  names with `"/"` and validates nothing, while RNS joins with `"."` and
  raises `ValueError` on a dot in the app name or any aspect
  (`Destination.py:98-112`). `_make_ret` never calls `Transport.start`, so
  every lifecycle test except the constructor-started one runs against an
  owner-less transport shape that the pinned 1.6.1 never produces.
- `_drop_stale_delivery_destination`'s warning does not name the storage path,
  so on a multi-profile host sharing one log the swept destination cannot be
  attributed to a profile.

**Blocked by:** nothing.

**Acceptance:**

1. Given `Transport._should_run` is False (an exit handler ran in this
   process), When `start()` runs, Then it raises and names the restart remedy,
   and the message is pinned by a test. Red at the card base `acbc6e1`
   (measured), where `start()` reports connected.
2. Given a shared-instance client (`is_connected_to_shared_instance` True),
   When the adapter stops and starts again, Then `stop()` deregisters only its
   own delivery destination, never calls `Transport.exit_handler`, and the
   shared transport keeps `owner`/`ready` untouched.
3. Given the test fakes, Then `destinations_lock` is a non-reentrant lock,
   `expand_name` joins with `"."` and raises on a dotted app name or aspect
   (mirroring `Destination.py:98-112`), and the fake `Reticulum` constructor
   calls `Transport.start`, so every test that drives the constructor path runs
   against the 1.6.1 shape by construction; the tests that deliberately pre-set
   `owner` (foreign owner, half-started, reuse) are the stated exceptions.
4. Given an isolated storage path, Then the stale-destination warning names it
   (asserted on the log record), so a multi-profile host can attribute a sweep.
5. Nit batch: QUICKSTART's "(this PR)" reference is replaced with the PR
   number that carries the fix, and the fake's `self.hash = self.hash(...)`
   is renamed so it stops reading as self-assignment.
6. Full suite unchanged from the card base `acbc6e1` except for the new tests.
   Base re-measured at `acbc6e1`: 509 collected — real-base 506 passed, 2
   skipped, 1 failed (the known `test_tool_emoji` parity drift); CI-stub 502
   passed, 7 skipped. The figure this row originally carried (734 passed, 4
   skipped, 1 failed — the parity drift — at `be69bd0`, 739 collected) was
   pre-A30: A30 deleted the archived bridge and eleven test files from `dev`.

**Status:** merged 2026-12-02 (PR #28, squash `d50ea79`) — branch `step/A23-transport-lifecycle` off
dev@`acbc6e1`. All six rows closed: rows 1-4 built, row 5's
rename done and `QUICKSTART.md:178` now names PR #28, row 6 re-measured at
`acbc6e1`. Review round 1 returned GO 4/5 with seven items: six applied here
(the `_should_run` gate moved ahead of the idempotent return plus a repeat-start
test, the version claim in the renamed test corrected, the post-A24 stub count,
`stop()`'s `ready` docstring, the flake record and the red-before method) and the
seventh the optional separate card for the same version story in the CHANGELOG.
Collected 518 = base 509 + 9 new tests in `tests/test_reticulum_transport.py`
(`TestFakeFidelity` 5, `TestLifecycle` 4);
`test_embedded_start_without_owner_starts_transport` is renamed
`test_unstarted_transport_is_started`, because no released RNS (0.9.4 through
1.6.1) leaves the daemon unstarted after the constructor. Suite at this head,
rebased onto the A24 merge: real-base 513 passed / 2 skipped / 3 deselected, no
failures, CI-stub 511 passed / 4 skipped / 3 deselected. Row 6's 734 figure was
re-measured, see the row.

## Card A24: the default suite is green on any box, and a new test is seen red first

**Build:** Fence the two environment-dependent tests — a relative socket name under a
changed cwd for `sd_notify`, an `ambient` marker for the gateway-parity drift check —
register the marker and deselect it by default, write the red-before rule into `AGENTS.md`
under "Rules that are not optional", and add `scripts/red-check.sh <node id> --base <commit>`,
which proves a test red against the base it is **given** in a throwaway worktree
(delete-then-restore, fence cleared, outcome classified) and therefore never touches the real
tree.

**Spec basis:** none. No design invariant changes; this is test honesty, the class A15, A20
and A23 already carry. The card authors no spec text.

Source: a senior review of the adapter development process (2026-11-29) that read the 32
inline findings from the review bot across PRs #22-#40 and ran the suite, followed by three
card review rounds. The "one canonical repo" item from that review is already done and is
not here. Every command below carries its own `TMPDIR`, because this suite's verdict depends
on it (measured at `aee762d`, `.venv` Python 3.14.10, one operator box):

- **`TMPDIR` is the switch, and the boundary is 108 bytes.** A 107-byte `AF_UNIX` path
  binds, 108 raises `OSError: AF_UNIX path too long`. `tmp_path` adds about 69 bytes, so any
  `TMPDIR` over roughly 39 characters breaks the test. The box this was measured on has
  scratch dirs at 32 and 51 characters — one passes, one fails, and neither number appears
  in the suite.
- Full suite, real-base, `TMPDIR=/tmp` → `1 failed, 760 passed, 4 skipped`. The one failure
  is `tests/test_tool_emoji.py::TestParityWithInstalledGateway::test_table_has_no_undeclared_extras`
  (assertion at `:260`, computed as `set(TOOL_EMOJIS) - set(gateway)` at `:259`), naming 15
  table entries the registry does not have.
- Full suite, CI-stub, `TMPDIR=/tmp` → `756 passed, 9 skipped`, exit 0.
- The same two runs from a shell whose `TMPDIR` is 51 characters: real-base
  `2 failed, 759 passed, 4 skipped`; stub `1 failed, 755 passed, 9 skipped`. The extra
  failure in both is this card's `sd_notify` test. **A suite whose result moves with the
  caller's scratch directory is the defect, not the two tests it exposes.**
- What silences the parity class in stub mode is `HOME`, not `HERMES_GATEWAY_ROOT`: the path
  is hardcoded at `tests/test_tool_emoji.py:148-149` and `_gateway_tool_emojis` calls
  `skipTest(...)` at `:161-162`. A real `HOME` with the `HERMES_*` vars pointed at
  `/nonexistent` still runs the class and fails it; an empty `HOME` skips it.
- The 9-vs-4 skip delta is not all parity. Measured with `-rs`: 3 parity skips
  (`tests/test_tool_emoji.py:210`, `:222`, `:251`), 3 at
  `tests/test_reticulum_adapter.py:2087` (the A14/A15 blind-spot class), 1 at
  `tests/test_mesh_tool_events_control_url.py:111`, 2 at `tests/test_turn_alive.py:255` and
  `:274`.
- The 15 names split, and the split is the point: the 10 `browser_*` entries are **table
  drift** — the installed registry has 68 tools and registers `browser_cdp`,
  `browser_dialog`, `browser_exec`, `browser_vault`, so those names are no longer registered
  upstream; they still appear in the gateway's hardcoded lists (ACP mapping, display, result
  classification, context compression). The 5 `yb_*` entries are
  absent because that plugin is not installed. Fencing the check hides the first half, which
  is the debt candidate A25 owns.
- `tests/test_core.py:269-280` binds `NOTIFY_SOCKET` to `tmp_path / "notify.sock"`
  (`:271-273`); it dies at `:273` at 51 characters of `TMPDIR` and passes at 32. A relative
  name under a changed cwd fixes it with no source change (probed at a 134-character cwd:
  `sent: True`, payload `b"WATCHDOG=1"`, and `sd_notify`'s only branch is the `@` mapping at
  `bridge_liveness.py:80-81`). An abstract name also works but a fixed one takes
  `[Errno 98] Address already in use` on a second concurrent bind and is Linux-only.
- No `ambient` marker exists and no `addopts` deselects anything: `pyproject.toml:70-72`
  carries `testpaths`/`asyncio_mode` only, and `conftest.py` registers no marker.
- `AGENTS.md:62-100` ("Rules that are not optional") carries PII, attribution,
  spec-from-inference, card-first, no-scope-expansion, no-PR-comment, verify-before-assert.
  Nothing there asks for a test to be seen failing.

Four places where the obvious `red-check.sh` implementation lies, each probed in a scratch
clone before being written down here:

- **Restore must delete first.** `git checkout <base> -- src` restores modified files and
  *leaves* files the branch added, so a fix whose new module is the fix still passes. After
  `git rm -rq --ignore-unmatch -- src` then the checkout, the added module is gone.
- **A missing module is red as a collection error, not a failed assertion** (`1 error ...
  Interrupted: 1 error during collection`). A helper that only accepts `failed` refuses the
  most common fix shape; one that accepts any nonzero exit accepts a typo'd node id.
- **The fence deselects the tests red-check exists for.** With `addopts = -m "not ambient"`
  a bare ambient node id gives `1 deselected`, exit 5; `-m ""` or `-o addopts=` runs it and
  gives exit 1. red-check must clear the fence itself.
- **The base is passed, never inferred.** This repo stacks branches; `merge-base HEAD
  origin/dev` then points at the stack's fork point and reverts the parent's work, so a test
  green without the fix reads red. Probed on a three-commit stack: src at HEAD → 3 passed; at
  the parent tip → 2 passed 1 failed; at the fork point → 1 passed 2 failed. Every inferred
  default was tried across five review rounds — `merge-base`, nearest ancestor branch,
  `origin/dev`'s tip, and a four-limb discriminator over local and remote refs — and each is
  wrong in at least one state this repo actually produces: a parent that advanced, a parent
  squash-merged with its ref deleted, a branch cut before dev's last merge, and a stack whose
  parent was never pushed. The states are distinguishable only by a discriminator that costs
  more code than the helper exists to carry, so `--base <commit>` is **required**: the helper
  exits nonzero with a one-line usage when it is missing, and never guesses. Because the
  caller can now pass the wrong thing, the helper refuses three shapes: a base that is not an
  ancestor of `HEAD`, a base that **is** `HEAD` (nothing to revert, so the run would report
  `GREEN WITHOUT THE FIX` vacuously), and a base it cannot resolve to a commit. `AGENTS.md`
  says what to pass, in commits rather than branches — `git merge-base HEAD <pr-base>` for an
  ordinary PR, or the parent commit the fix sits on for a stack — because branch refs move: a
  base branch that advanced after the cut reverts work the branch never had, and `origin/dev`
  on a branch cut before dev's last merge reverts dev's later commits.

- **RED needs a passing HEAD run first.** An added-module fix arrives as a base-side
  collection error, which is the right outcome for that row; but pytest aborts the *session*
  on any collection error, so the same signal can be produced by a test file that never
  imported at HEAD either. The helper therefore runs the node at HEAD first and requires it to
  collect and pass; only then can a base-side result be evidence. HEAD does not collect or
  does not pass → `DID NOT RUN (broken at HEAD)`, never `RED`. A base-side collection error
  counts as `RED` only when the HEAD run was clean **and** the error names the named node's
  file; an error elsewhere is `DID NOT RUN`, because the named test never ran.

**Blocked by:** nothing.

**Amended 2026-12-02 at build time** (three amendments touching five rows: row 1 retired;
3, 4 and 7 re-measured at the current base; 5 re-read):

- **Row 1 retires with A30.** `test_sd_notify_sends_to_socket` lived in `test_core`'s bridge
  tests; A30 deleted them with the package, so no test in this tree binds a UNIX socket under
  `tmp_path`, and the row's `tests/test_core.py:269-278` citations are out of range now (the
  file is 89 lines). The row stays as the record of what was measured at `aee762d`; the
  `TMPDIR` story is gone rather than fixed, and row 2 now carries the whole environment claim.
- **Rows 3, 4 and 7 are measured at `acbc6e1`, not at `aee762d`.** A30's deletions moved the
  base: real-base is `1 failed, 506 passed, 2 skipped` and CI-stub `502 passed, 7 skipped`,
  509 collected. With the fence in place real-base is `504 passed, 2 skipped, 3 deselected`
  and stub `502 passed, 4 skipped, 3 deselected`. The card's `1 failed + 2 passed → 3
  deselected` arithmetic still describes the same three tests; the absolute counts it names
  do not.
- **Row 5's coverage rule is read as "outside `src/` and `tests/`"** — agent's call at build
  time, flagged, one clause from veto. Taken literally ("a diff that also touches anything
  else"), row 5 and row 6 contradict each other: row 6 requires the test to be committed
  before the helper runs, and a committed test is a diff outside `src/`, so every real fix
  would report `NOT COVERED`. Tests are the instrument, not the fix; the helper reverts `src/`
  and leaves `tests/` at HEAD, which is exactly what the red run needs. Any other path
  (`docs/`, `install.sh`, `plugins/`, `pyproject.toml`) still reports `NOT COVERED`. The
  same exemption has an edge the code cannot see: a change under `tests/` (a conftest
  fixture, a helper the node imports) is not reverted either, so a test that passes only
  because of a tests/-side change is indistinguishable from a `src/` fix — the verdict is
  about `src/`, and the caller owns keeping the instrument honest.

  **Two helper holes found in review round 1, both closed here.** A `.pyc` written by the
  HEAD run survived the revert of tracked files, and CPython validates a cache on
  (mtime second, size), so a size-neutral fix could run HEAD's bytecode over the base
  source and report `GREEN WITHOUT THE FIX` — measured 5 of 6 runs on the pre-fix helper,
  0 of 6 after `PYTHONDONTWRITEBYTECODE=1` plus a `__pycache__` sweep after the revert, and
  pinned by a same-size pair in `--self-test`. And a node that *skips* at HEAD also exits
  0, which let a base-side failure be reported as `RED`; the HEAD gate now requires a
  summary line with a real pass and no skip/xfail/deselect (`DID NOT RUN`, exit 4).

**Acceptance:**

1. **RETIRED by A30 — see the amendment above; no UNIX socket is bound in this tree.**
   Given a `TMPDIR` of 76 characters, When `TMPDIR=<76 chars> pytest tests/test_core.py -q`
   runs, Then it exits 0 with no skip in that run, and the test still asserts
   `sd_notify("WATCHDOG=1") is True` and that the received payload is `b"WATCHDOG=1"`
   (`tests/test_core.py:276-278`). The socket is a relative name under a changed cwd; an
   abstract name does not satisfy this row. Recorded red at `aee762d` under `TMPDIR=<51
   chars>`: `OSError: AF_UNIX path too long` at `tests/test_core.py:273`.
2. Given a `TMPDIR` of 76 characters, When the full suite runs in both modes — real-base
   `TMPDIR=<76 chars> PYTHONPATH=$HOME/.hermes/hermes-agent/venv/lib/python3.11/site-packages
   .venv/bin/python -m pytest tests/ -q` and stub
   `TMPDIR=<76 chars> env -u PYTHONPATH HOME=<fresh empty dir> HERMES_GATEWAY_ROOT=/nonexistent
   HERMES_VENV_PATH=/nonexistent .venv/bin/python -m pytest tests/ -q` — Then both exit 0, and
   the same two commands at `TMPDIR=/tmp` give the same verdicts.
3. Given a registry the table diverges from by 15 names, When `TMPDIR=/tmp pytest tests/ -q`
   runs, Then the three `TestParityWithInstalledGateway` tests are deselected and the run is
   green, and When `TMPDIR=/tmp pytest -m ambient tests/test_tool_emoji.py -q` runs, Then the
   drift check executes and fails at `aee762d` quoting the same 15 names — the marker fences
   the check, it does not delete it.
4. Given `pytest -m ambient --collect-only -q` and `pytest --collect-only -q`, Then the first
   selects exactly those three tests, the second selects none of them, and no
   `PytestUnknownMarkWarning` is emitted —
   `--strict-markers` is on, so a typo'd marker is a collection error instead of an escape,
   and the marker is declared in the same commit it is used.
5. Given a branch whose fix is committed, When `scripts/red-check.sh <node id> --base <commit>`
   runs, Then it
   creates a throwaway worktree at `HEAD`, runs the node there first (it must collect and
   pass), deletes tracked paths under `src/`, restores `src/` from the `--base` commit it was
   given (and refuses when the flag is absent, when the commit is not an ancestor of `HEAD`,
   when it is `HEAD` itself, or when it does not resolve), clears the
   marker fence in its pytest invocation, classifies the outcome, removes the worktree, and
   prints the base it used and the exact command. Covered paths are what the primitive actually
   reverts: `src/` only. A diff that also touches anything else reports `NOT COVERED` naming the
   path, and a branch whose diff contains no `src/` change reports `NOT APPLICABLE`. The verdict
   matrix,
   each row an assertion a reviewer can re-run:

   | Case | Expected verdict |
   |---|---|
   | fix modifies a tracked file under `src/` | `RED` |
   | fix adds a new module under `src/` (the test cannot import it without the fix) | `RED`, reported as a collection error, and still `RED` |
   | fix is committed and an untracked copy sits in the main tree | the committed case's verdict, never `GREEN WITHOUT THE FIX` |
   | an unrelated tracked edit sits under `src/` in the main tree | ignored; verdict identical to the clean-tree run |
   | `scripts/red-check.sh --self-test`, which builds base → parent → fix in a temp dir outside pytest and runs the fix's node twice, plus a same-size pair (fix differs from its parent by one character, so a reused `.pyc` would report `GREEN`) | `--base <parent commit>` is `RED`; `--base <fork point>` is `GREEN WITHOUT THE FIX`; the pair proves the flag load-bearing, the same-size pair is `RED`, and the self-test names every commit so a reviewer can rebuild it by hand. PR #20's branch is **not** that fixture: its ref has moved onto the later fix, so both readings report `RED` |
   | `--base` omitted | usage line on stderr, nonzero exit, nothing run |
   | `--base` not an ancestor of `HEAD` | refused, nonzero exit, nothing run |
   | `--base` equal to `HEAD` | refused as vacuous, nonzero exit, nothing run |
   | `--base` does not resolve to a commit | refused, nonzero exit, nothing run |
   | diff touches only paths outside `src/` | `NOT APPLICABLE`, not `NOT COVERED` (which names a covered-plus-uncovered diff) |
   | node id names an `ambient` test | it runs (fence cleared), never `1 deselected` |
   | node id is a typo | `DID NOT RUN (no such node)`, exit 4, never `RED` |
   | the node fails or cannot collect at `HEAD` | `DID NOT RUN (broken at HEAD)`, never `RED` |
   | a base-side collection error that does not name the node's file | `DID NOT RUN`, never `RED` |
   | `src/` reverted and the test passes | `GREEN WITHOUT THE FIX`, exit nonzero |
   | the diff touches a path outside `src/` | `NOT COVERED`, naming the path |
   | a change under `tests/` (a fixture, a helper the node imports) makes the node pass without `src/` | not detectable: `tests/` stays at HEAD, so the verdict is about `src/` only and the caller owns keeping the instrument honest |
   | `SIGINT` or `SIGTERM` mid-test | a trap prints the leaked worktree path before exiting |
   | `SIGKILL` mid-test | nothing is printed; `git worktree list` shows it and the docs say how to remove it |

6. Given `AGENTS.md`, Then the red-before rule appears under "Rules that are not optional"
   with the command including `--base`, what to pass for it **as a commit rather than a branch
   ref**, the requirement that the red
   output go in the PR body, the note that an `ambient` test needs `-m ambient` (a bare node id
   deselects it with a count and no reason), and the instruction to commit the test before
   running red-check — the worktree is cut at `HEAD`, so an uncommitted test is not there.
7. Given the full suite, Then both modes exit 0 and the recorded delta against `aee762d` at
   `TMPDIR=/tmp` is exactly: real-base `1 failed + 2 passed` → 3 deselected
   (`758 passed, 0 failed, 4 skipped`); stub `3 skipped` → 3 deselected
   (`756 passed, 6 skipped, 3 deselected`); plus one test if row 1's socket shape is
   parametrized into a second case (then 759/757 passed respectively). `scripts/red-check.sh`
   carries no tests of its own.

   **Measured at `acbc6e1` (2026-12-02), where the counts are smaller:** real-base
   `504 passed, 2 skipped, 3 deselected`, exit 0; CI-stub `502 passed, 4 skipped, 3
   deselected`, exit 0. The `3 deselected` is the parity class, and the deleted `TMPDIR`
   test is why the absolute numbers differ from the card's `aee762d` accounting.

**Status:** merged 2026-12-02 (PR #27, squash `2bb58ba`); branch `step/A24-suite-honesty`. Build complete: registered
`ambient` marker + `--strict-markers` in `pyproject.toml`, the three parity tests fenced,
`scripts/red-check.sh` with `--self-test`, and the AGENTS.md rule. Evidence in the card
amendment above and in `verification.md`. Card landed 2026-11-29; review history: round 1
NO-GO 3/5 (three blockers), round 2 NO-GO 4/5 (B-1..B-3 RESOLVED, B-4 open on three helper
cases), round 3 NO-GO 4/5 (every measurement reproduced; B-4 cases a and b RESOLVED, the
remaining two were clause-level — the HEAD-side gate closed there, the base rule did not),
round 4 NO-GO 4/5 (the HEAD-side gate confirmed; the inferred base rule still handed back a
stale base), round 5 NO-GO 4/5 (a fourth inferred discriminator fails too), round 6 NO-GO 4/5
(requiring the flag is the right call, but the caller contract was one sentence naming the
refs that move, and the cited fixture does not demonstrate the pair). Inference is gone, so the
helper can no longer pick a wrong base; the class has moved to the caller, and this revision
covers it with commit-shaped guidance, four refusals, and a `--self-test` that builds the
three-commit stack outside pytest — so row 7's "carries no tests of its own" still holds.
round 7 NO-GO 4/5 (the fixture contradicted row 7's "no tests of its own"; four refusals
named), round 8 **GO 4/5** with non-blocking nits. The fixture now lives in
`scripts/red-check.sh --self-test`. D1 and D3 ruled by the operator 2026-11-29; D2 ruled but cut
to candidate A27.

**Ruled 2026-11-29 (operator):**

- **D1 — the parity check becomes opt-in via a registered `ambient` marker** with
  `-m "not ambient"` in `addopts`. Rationale, corrected on review: not that a skip is
  invisible — both are counted — but that a named, addressable set replaces three anonymous
  skips, and `-m ambient` is the documented route back. The CLI `-m` overrides the `addopts`
  expression (probed: last wins), so the fence is reversible. Consequence stated rather than
  hidden: with the fence in `addopts`, no CI job runs the drift check any more -- it is a
  local/on-demand check, and candidate A25 owns the debt of reconciling the table.
- **D3 — red-before is enforced by a command, not prose alone**: the `AGENTS.md` rule plus
  `scripts/red-check.sh <test node id>`. The mechanism moves from the operator's first reading
  (`git stash push -- src/`, proved a no-op on a committed fix) to a throwaway worktree with
  delete-then-restore, because a committed branch has no uncommitted state to stash. Intent
  unchanged: one command must show the test red without the fix.
- **D2 — pre-push gating: cut from this card on review.** The ruling (a fast
  `scripts/preflight.sh` = ruff + PII sweep on push, full suite behind `--full`) stands but is
  a different subject, so it becomes candidate A27.

**Rejected alternatives (for the record):** skipping inside the test unless
`HERMES_RNS_AMBIENT=1`; a fixed abstract socket name (collides on a second bind, Linux-only,
drops the non-abstract route); `git stash push` as the red-before primitive (no-op on
committed fixes, false RED on an unrelated edit, false GREEN for an untracked file, SIGKILL
leaves a clean-looking tree with the work in a stash entry); `git checkout <base> -- src`
without the preceding `git rm`; `merge-base HEAD origin/dev` as the default base on a stacked
branch; "any nonzero exit is red"; "the node must be reported failed" (refuses the
added-module case); requiring `-m ambient` on every invocation.

**Candidate sibling findings — not this card.** A22 stays reserved for the interpreter finding
inside A21's card (its "Sibling finding — not this card (candidate A22)" paragraph); A23 is the newest landed card, so A25-A29 are free.

- **A25: reconcile the tool table with what the gateway registers.** The 10 `browser_*` names
  A24 fences are no longer registered upstream but still appear in the gateway's hardcoded
  lists; each needs removal or an `_ALIASES` entry with a reason (`tests/test_tool_emoji.py:204-214`, `:251-264`). A24 creates that debt by
  deselecting the test that reports it.
- **A26: the chunker's silent safety net.** `sequence_chunks`
  (`src/hermes_reticulum/plugin/delivery.py:122-156`) truncates at `raw[:max_bytes]` (`:146`).
  It is not dead code and must not be deleted — it guards `chunk_for_send`'s fixed point not
  converging (`:1020-1040`) and two tests pin it directly. `chunk_for_send` budgets the prefix
  before splitting (`:995-1043`), so 4000 bytes → 12 parts, every part ≤ 367 bytes, nothing
  lost. The card: log or count when the net is reached, and pin `strip(prefixes) == text` plus
  `part <= budget` with a property test.
- **A27: pre-push gating.** `.githooks/pre-push:22` runs `security-sweep.py` and nothing else.
  `scripts/preflight.sh` (ruff with CI's own arguments, the PII sweep, the suite behind
  `--full`) plus the hook calling it. Carries the operator's D2 ruling.
- **A28: nothing static guards shell or complexity.** `.github/workflows/ci.yml` has three
  jobs (ruff `:11`, pytest `:32`, PII `:51`) and no shellcheck; `pyproject.toml:62` selects
  `["E","F","W","I","N","UP"]`, so no `B`, no `C901`, no mypy, no coverage floor. A policy
  choice first (a ratchet, `max-complexity = 15`, existing offenders allow-listed).
- **A29: the archived-but-shipped bridge still loses most of a long reply.** The bridge copy of
  the chunker (`src/hermes_reticulum/bridge/downlink.py:54`, `_BLOCK_CONTENT_BUDGET = 368` at
  `:41-43`) takes `split_message(text, 1500)` parts straight from `bridge.py:261-267`, so
  `sequence_chunks` truncates each 1500-byte part to 368 bytes. Probed: a 4000-byte reply → 3
  parts of 368 bytes, 1077 of 4000 bytes recoverable (27%). Live data loss on a deployed path,
  codified by a test. If A30 (bridge retirement) lands first, this card's subject disappears.

## Card A30: retire the standalone bridge to an archive branch

**Build:** Cut an archive branch at the last commit that contains `bridge/` and tag it, delete
`src/hermes_reticulum/bridge/` together with the eleven test files that test it, trim
`test_core` and `test_inbound_authenticity` to their non-bridge tests, delete the two systemd
units, leave `hermes-reticulum` as a one-sentence shim, and rewrite the seven files that
document or invoke the package — `AGENTS.md`, `README.md`, `QUICKSTART.md`, `CHANGELOG.md`,
`start.sh`, `install.sh` and `config/env.example`.

**Spec basis:** none; this is repository hygiene. The design decision is the operator's: the
gateway in-process adapter is the only mesh path, the bridge service was retired operationally
in November, and the code is preserved on a branch rather than deleted from the repository.

Why now, measured at `aee762d`:

- `src/hermes_reticulum/bridge/` is 13 modules plus its own README: 5,633 lines (5,559 Python).
- **Nothing imports it.** `plugin/`, `core/`, the package `__init__`, `conftest.py`, the
  workflows are clean, and the one entry point is the console script this card re-points. `sd_notify`/`bridge_liveness` have no production
  caller outside the package. What survives is prose and strings: two docstrings
  (`src/hermes_reticulum/__init__.py:5`, `core/__init__.py:3`), a stale member list in
  `scripts/check_imports.py:21-24`, a pathspec in `scripts/update-adapter.sh:104`, and a shim
  docstring at `plugins/reticulum/__init__.py:5-28` that explains install paths in terms of the
  bridge's venv.
- Only `adapter.py` is duplicated by name; `control_server` and `downlink` were ported into
  `adapter.py` and `delivery.py`.
- **Tests, measured by deleting and collecting.** `tests/` holds 31 `.py` files and 14 reference
  the bridge. Deleting the package alone leaves **11 collection errors**. Deleting the package
  and the eleven files that test it leaves **one** error (`test_core`, module-level import) and
  506 collected; the eleven are `test_announce_interval_validation` (8 tests),
  `test_context_verification` (10), `test_downlink` (34), `test_downlink_integration` (3),
  `test_gate_timeout_validation` (10), `test_hermes_client` (43), `test_profiler` (25),
  `test_turn_alive` (14), `test_control_server` (41), `test_env_config` (4) and
  `test_interaction_parity` (37). `test_announce_interval_validation` is the trap in the other
  direction: its bridge imports are nested (`:22`, `:79`), so it collects clean and fails at run
  time.
- Trims, counted: `test_core` is 30 tests and six survive — `TestACL` (4, the shared gate that
  `plugin/adapter.py:46` imports) and `TestVersion` (2); `test_inbound_authenticity` is 13 and
  ten survive, three of them using the bridge helper at `:313`; `test_tool_emoji` is 13 and
  twelve survive — only `:118` (`RISKY_TOOLS`/`SAFE_TOOLS` from `bridge.control_server`) goes.
- Deployment surface that outlives the code: `pyproject.toml:42-43` publishes
  `hermes-reticulum = "hermes_reticulum.bridge.cli:main"`, and the entry point must be re-pointed
  at the shim in the same commit; `install.sh:563-569` installs the user unit and **exits 1**
  when the template is missing, `:653` prints `hermes-reticulum run` as the next step, and
  `:284`/`:292` print `hermes-reticulum --help` as the install's last instruction;
  `tests/test_install_sh.py:678` asserts the installed unit exists; `start.sh:37-40` launches the
  binary with `nohup`, writes a PID file and never checks the exit status, so it would print
  `Started (PID n)` for a process that exited 2.
- Documentation that would lie: `AGENTS.md:23-25` and `:104-110` (the tree map an agent reads
  first), `README.md:5`, `:129`, `:183`, `QUICKSTART.md:3`, `:130`, `:160`, `:187`,
  `config/env.example:67`, and `docs/skills/repo-navigation.md:32-33` plus
  `docs/skills/updating-the-adapter.md:48-57`. Two are operational: `README.md:129` and
  `QUICKSTART.md:130`/`:160` tell a plugin-path user to run `hermes-reticulum address`; under the
  shim that is an exit 2, so those sentences move to the alternative the same paragraph already
  offers — read the hash off Sideband or the RNode.
- Findings docs: `docs/` holds 47 `mesh-bridge-findings-*` files, **2** of which quote
  `hermes-reticulum run` and 1 `journalctl -u hermes-reticulum`. The header line is a two-file
  edit.
- A29's live data loss lives only here: a 4000-byte reply ships 1077 bytes (26.9%). The plugin's
  `chunk_for_send` returns 4000 of 4000, byte-identical, and its docstring
  (`delivery.py:997-1006`) describes the bridge's bug as the one it fixes.

**Preservation, verified against a throwaway bare remote.** Archive branch at the last tree
containing `bridge/`, annotated tag `bridge-archive-v0.3.1`, both pushed before the removal
commit; the removal then lands on `dev`, and `main` follows at the next release round. A full
clone has the branch, the tag and `git show <tag>:src/hermes_reticulum/bridge/bridge.py` (664
lines); a single-branch clone still fetches the tag; deleting the branch afterwards leaves the
tag usable. **`--depth=1` gets neither ref**, so the one-line fetch lives in `AGENTS.md`, where a
shallow clone can read it, and the tag message repeats it verbatim. A tarball download carries
no refs at all. `step/archive-rns-bridge` already exists on the remote with an older bridge
tree, so "the archive branch" has a stale look-alike; this card names the exact ref.

**Blocked by:** nothing.

**Acceptance:**

1. Given the PR head, When `git ls-tree -r --name-only HEAD -- src/hermes_reticulum/bridge`
   runs, Then it prints nothing. `main` is out of scope here by decision: it takes the change at
   the next release round, and row 8 records that.
2. Given the PR head, When `git grep -n 'hermes_reticulum.bridge' -- '*.py'` runs, Then every hit
   is in a file this PR edits: the two package docstrings and the
   `scripts/check_imports.py` allow-list are what the grep returns. Two more places carry the
   name as prose rather than as an import — the `plugins/reticulum` shim docstring and the
   `scripts/update-adapter.sh` pathspec — and this PR rewrites both even though the grep cannot
   see them. No hit is waived.
3. Given an installed wheel built from the PR head, Then `hermes-reticulum` with no arguments
   writes one line to stderr naming the archive branch and tag and exits 2; `--version` prints
   the version **and** that sentence and exits 0; `address`, `run` and `status` print the
   sentence and exit 2; `--help` prints the sentence plus the exit-code note and exits 2. A test
   asserts all five, and `pyproject.toml:43` points the entry point at the shim module.
4. Given an archived unit still enabled on a host, Then the release note says the shim exits 2
   under `Restart=on-failure`/`StartLimitBurst=5`, so the unit fails loudly five times rather
   than stopping cleanly.
5. Given `pytest tests/ -q` in both modes, Then the diff contains no `importorskip`,
   `verification.md` records the collected count per file, and the suite's colour is stated
   rather than assumed. The base's **765** is the reference, not the target: deletions and trims
   net **508** (506 collected once the package and the eleven files are gone, plus six surviving
   `test_core` tests, minus one `test_tool_emoji` test and three `test_inbound_authenticity`
   tests). That is the delta, not the total: row 3 adds a shim test, so the number recorded in
   `verification.md` is 508 plus whatever that test collects. Recording 508 as a total would fail
   the build that satisfies row 3. Its two base reds part company here: the `sd_notify`
   socket-path test leaves with `test_core`'s bridge tests, while the `test_tool_emoji` parity
   drift **stays**, because narrowed D4 keeps that file — so both modes are green only once
   A24's `ambient` fence has landed, and until then the drift is the one known red **in
   real-base mode** — in CI-stub the class skips, so stub mode is already green. This card names
   it and does not fix it.
6. Given the archive, Then the branch and annotated tag exist on the remote, `git diff --stat
   <archive> HEAD -- src/hermes_reticulum/bridge` shows the package present on one side and
   absent on the other, `git show <tag>:src/hermes_reticulum/bridge/bridge.py` prints the file,
   and the tag message carries the shallow-clone fetch line verbatim. The builder cuts the tag
   before opening the PR.
7. Given six of the seven documents this card touches (the seventh, `CHANGELOG.md`, is row 8), Then
   `AGENTS.md`'s Layout section stops describing the package and
   carries the shallow-clone fetch line; `README.md` and `QUICKSTART.md` link no dead paths and
   send an address-seeking plugin user to Sideband or the RNode; `start.sh` exits nonzero when
   the binary does instead of recording a dead PID; `install.sh --service` no longer requires a
   unit this card deletes, and `:653`, `:284` and `:292` stop printing deleted commands;
   `config/env.example:67` stops documenting the removed variable; both skill docs name the
   archive branch.
8. Given `CHANGELOG.md`, Then the `## [Unreleased]` section carries the removal as a breaking
   change naming the shim's exit behaviour, the archive branch and the tag, and states that
   `main` takes it at the release round.
9. Given the PR head, When `git grep -nE '(from|import) hermes_reticulum\.core\.tool_emoji'`
   runs, Then it
   returns no hit under `src/` outside `core/tool_emoji.py` itself, and When `git grep -ln
   'tool_emoji'` runs, Then every hit outside the module and its test file sits in a path this
   PR keeps. The module survives, so its prose mentions in `AGENTS.md`, `core/__init__.py`,
   `config/env.example`, `plan.md` and the findings docs are allowed by design and are not
   enumerated here — the row checks the import graph, which is the thing that breaks.
10. Given the two findings docs that quote the retired command, Then each carries a header line
   naming the archive branch and tag, and the other 45 are byte-identical: 2 edited, 45
   untouched, 47 in `docs/` after the card.

**Status:** merged 2026-11-30 (PR #24, squash `b1b9aee`) — branch `step/A30-retire-bridge` off dev@`f51cf96`, one PR into
`dev`; archive branch `archive/hermes-reticulum-bridge` + annotated tag `bridge-archive-v0.3.1`
pushed before the removal commit. Build not started -> built: package, both units and eleven test
files gone; `test_core` (6 tests), `test_inbound_authenticity` (10) and `test_tool_emoji` (12)
trimmed; `hermes-reticulum` is the `cli.py` shim with one test asserting all five shapes.
Collected 509 (765 - 257 + 1: 257 deletions and trims, one shim test added). Suite: real-base 1 failed / 506 passed / 2 skipped (the parity
drift only, awaiting A24), CI-stub 502 passed / 7 skipped. No open decisions, D1-D4 ruled.
Row 7 is complete: `AGENTS.md` landed as its own commit after the guard blocked the build
session, so the tree map names the archive branch and tag, carries the shallow-clone fetch line,
and stops describing `core/` as serving two architectures.
Review: round 1 NO-GO 2/5 (inventory and surfaces wrong, row 2 red before the first commit);
round 2 NO-GO 3/5 (numbers confirmed, checks not), round 3 NO-GO 4/5 (every count reproduced; row 9's allowed-hit list did not match the tree),
round 4 NO-GO 4/5 (row 5 promised a green suite this card cannot produce while D4 keeps the
parity drift), round 5 NO-GO 4/5 (row 5 certified 508 as a total while row 3 adds a test),
round 6 **GO 4/5** with eight non-blocking nits, all folded above: This
revision turns row 9 into an import-graph check instead of an enumeration, splits row 2 into what
the grep returns and what it cannot see, adds row 10 for the two findings docs, and narrows D4 by
the operator's ruling.

**Ruled 2026-11-29 (operator):**

- **D1 — `hermes-reticulum` becomes a one-sentence shim** naming the archive branch and tag,
  exit 2, rather than the entry point vanishing.
- **D2 — the findings docs stay where they are** with a header line naming the archive; the two
  systemd units move to the archive with the code.
- **D3 — archive mechanics: a real branch**, `archive/hermes-reticulum-bridge` at the last `dev`
  commit containing `bridge/`, plus annotated tag `bridge-archive-v0.3.1`, pushed before the
  removal PR opens.
- **D4 — narrowed after review: `core/tool_emoji.py` and its test file stay.** Only the bridge
  test at `tests/test_tool_emoji.py:118` goes. The first ruling was delete, taken on the fact
  that every current importer is a bridge module; the reviewer then found `plan.md:144`, where a
  peer decision (P-1, the step pusher) ports that registry into the adapter unchanged, so the
  module has a decided future consumer. Re-ruled by the operator on that evidence: keep the
  module, keep twelve of its thirteen tests, and let A25 reconcile the table. `core/acl.py` was
  never in question — `plugin/adapter.py:46` imports it for the shared gate.

**What is preserved, precisely.** No history is rewritten and no code leaves the repository. The
archive branch and its tag hold the complete package at its last `dev` commit, so a checkout of
the branch gives a working 0.3.x tree and `git show <tag>:src/...` reads any file without one.
What changes is what `dev` — and later `main` — carry. Deletion moves forward from the
integration branch; history behind it is untouched.

**Interaction with A24.** A24's row 1 concerns
`tests/test_core.py::test_sd_notify_sends_to_socket`, which leaves with `test_core`'s bridge
tests, so the `TMPDIR` story retires here, and row 2's exact delta loses one red from its
accounting. Rows 3 and 4 survive, because narrowed D4 keeps `test_tool_emoji.py` and its parity
class. The dependency points one way: A24 greens the suite on its own — its fence plus its own
socket fix take both modes to zero — while this card cannot, because it keeps the parity drift
and only A24 fences it. So A30's row 5 waits on A24. A24's colour waits on nothing here, but its row 1 runs against
the very node this card deletes — so A24's row 1 either lands before this card or retires with
the test. Branch order is otherwise free.

## Card A32: No display name, no announce

**Build:** The adapter must never put a name on the mesh that the operator did not
choose. Today a home enabled through `plugins.enabled` loads whether or not a name is
configured, and the empty case falls through to the package name in three places:
`plugin/transport.py:286-290`, `plugin/adapter.py:309`, and `config/env.example:9`.
After that `start()` announces unconditionally (`plugin/transport.py:571-573`).
Hand-enabled profiles therefore show up in every peer's contact list as "Hermes for
Reticulum": noise, and a beacon that says which node runs what software.

Plugin enablement itself is Hermes core's business and stays untouched. The change is
entirely on this side.

1. **Empty stays empty.** The transport and the adapter keep `""` when nothing valid is
   configured. `validate_display_name` still trims, coerces and rejects control
   characters and over-length names (`transport.py:131-187`; the byte cap is `:181-186`);
   it stops substituting the package name. Keep `""` rather than `None` at the LXMF
   boundary: `register_delivery_identity` sets its `default_app_data` callable only when
   `display_name != None` (`LXMF/LXMRouter.py:432-435`); `None` would strip the versioned
   blob (name, stamp cost, compression) from any announce that does go out, while `""`
   keeps a valid blob with a zero-length name.
2. **No name, no announce.** `start()` still registers the delivery destination, so a
   peer who already knows the address reaches the node, but it skips both the immediate
   `announce()` and the periodic timer, and logs one WARNING that names
   `RETICULUM_DISPLAY_NAME` (or the YAML `display_name` key) and the storage path, which
   identifies the profile. State the limit precisely: on a shared instance RNS itself
   emits a path-response announce at registration (`RNS/Transport.py:3402-3407`) and
   again on reconnect (`:4421-4424`). PATH_RESPONSE announces are not rebroadcast
   (`:2722`) and are forwarded only when an external interface has a pending path request
   for the hash (`:2748-2760`). A peer holding the hash still gets a positive path answer
   because a locally registered destination answers path requests (`:4022`). The node
   stops broadcasting a name and stops telling strangers which software it runs; it does
   not become invisible to anyone holding its hash. Fix the comment at
   `transport.py:564-566` that says RNS/LXMF do not auto-announce on registration; on a
   shared instance that is false. The same wrong model survives at `transport.py:153-157`,
   `:281-285`, `tests/test_reticulum_transport.py:1760`, and in the start logs at `:573`,
   `:577` and `:584`, which must not print an empty name or a cadence for a node that will
   not announce.
3. **A name set later announces.** `set_display_name` assigns `destination.display_name`
   directly (the attribute LXMF's app-data callable reads per announce,
   `transport.py:376-383`) and fires an announce immediately (`transport.py:373-404`,
   the call is at `:403`), not "on the next announce". Starting the periodic timer is new
   code: today only `start()` starts it (`:575`, `:796`). `set_display_name` must start
   it at the configured interval when the transport has started and one was not running,
   must not install one on a node whose interval is 0, and must stop it when the name is
   cleared (D5). Before `start()`, a rename only updates state and arms nothing
   (`tests/test_reticulum_transport.py:1650`).
4. **The string leaves the package and the example.** "Hermes for Reticulum" remains the
   product name in `install.sh:3`/`:339` and the README; it is not a mesh identity
   anywhere in the package. `config/env.example:9` ships it as
   `RETICULUM_DISPLAY_NAME="Hermes for Reticulum"`; blank that line here, so an operator
   who copies the example does not get a name they did not choose.
5. **The docs and specs move with it.** Edit `docs/specs/adapter/spec.md` §12 to retire
   the default-name fallback, and `docs/specs/adapter/a17-spec.md` §3 to retire the
   derived `Hermes (<profile>)` default while keeping its ruled gate (D7). Remove
   `a17-spec.md:104`'s "The default profile keeps `Hermes for Reticulum`", update the
   A17 card's D11 note that ends "Card A32 (PR #26) proposes retiring it at runtime too",
   and correct `docs/skills/repo-navigation.md:60`, which still calls the name mandatory.
   These spec edits are deliverables of this card, not a later pass. A17 §3 also cites
   `registration.py:97-108` for a function that now lives at `:133-144`; update that
   reference.
6. **Tests** pin the behaviours, including the tests that encode the old default or its
   edges:
   - `test_default_interval_is_60` (`tests/test_reticulum_transport.py:101`, name assert
     `:107`);
   - `test_display_name_chain_env_beats_extra_beats_kwarg` (`:584`, default assert
     `:604`);
   - `test_set_display_name_mutates_dest_and_announces` (`:1635`/`:1638`);
   - `test_empty_runtime_rename_is_a_no_op` (`:1721`/`:1729`);
   - `test_runtime_rename_gets_the_same_hygiene` (`:1740`/`:1747`) and its `_make_tested`
     helper (`:1749`/`:1752`);
   - `test_interval_zero_disables_periodic_timer` (`:1777`/`:1783`);
   - `test_set_display_name_before_start_only_updates_state` (`:1650`).
   The connect log line (`adapter.py:495-497`) gets a silent-node wording so it does not
   read "display name , announce interval 3600s". Row 1 asserts the adapter's own call
   count; RNS's shared-instance path-response is stated as accepted rather than modelled.

**Spec basis:** `docs/specs/adapter/spec.md` §12 (announces and discoverability — its
default-name fallback is retired here; its 60-minute cadence and interval-0 rule stand),
`docs/specs/adapter/a17-spec.md` §3 (the derived `Hermes (<profile>)` default retires
here too; A17's D1 gate, ruled 2026-11-19, stays), and Card A31 D11, which stops the
installer writing a name at all. The gate consequence the card must state: after A32, the
env-only gate still refuses a nameless home (`registration.py:133-144` returns `None`).
A `plugins.enabled` entry, or a `platforms.reticulum` block in `config.yaml` (issue #16),
can still activate the adapter without a name; A32's runtime guard is what keeps those
nodes silent. This card changes neither the gate nor the activation logic.

**Blocked by:** nothing.

**Rulings (2026-12-03):**

- D1: start silently rather than refuse. A receive-only node is legitimate; the WARNING
  is the operator signal.
- D2: a runtime rename starts the periodic timer at the configured interval when the
  transport has started and one was not running; interval 0 still means one announce and
  no timer.
- D3: dropped. `gateway status` is config-derived and has no announce field; the WARNING
  is the signal. No status row.
- D4: interval 0 keeps its meaning for a named node: one announce, then never.
- D5: `set_display_name("")` clears the name, stops the timer and announces nothing; it
  is no longer a documented no-op.
- D6: an existing unnamed node stops dead on upgrade. No final announce. CHANGELOG,
  README and QUICKSTART move with the card.
- D7: the A17 D1 env-enablement gate stays. A `config.yaml` `platforms.reticulum` block
  (issue #16) and a `plugins.enabled` entry can both produce a nameless running adapter;
  the runtime guard handles both.

**Acceptance:**

1. Given a transport constructed with no `RETICULUM_DISPLAY_NAME`, no `display_name`
   extra and no argument, When `start()` runs, Then the destination is registered, the
   adapter made no `announce()` call, no timer exists, no "Announced delivery identity" or
   "Periodic re-announce" line is logged, and one WARNING names both the setting and the
   storage path. RNS's shared-instance path-response is accepted and not part of the call
   count.
2. Given the same transport with `RETICULUM_DISPLAY_NAME=MeshGateway`, When `start()`
   runs, Then exactly one adapter announce carries that name and a timer exists at the
   configured interval.
3. Given a name and `RETICULUM_ANNOUNCE_INTERVAL=0`, When `start()` runs, Then one
   announce happens and no timer exists (today's meaning unchanged).
4. Given a transport started with no name, When `set_display_name("MeshGateway")` is
   called, Then it announces immediately with the new name and a timer runs at the
   configured interval (D2).
5. Given a named transport with interval 0, When `set_display_name("MeshGateway2")` is
   called, Then it announces once and no timer is installed.
6. Given a named transport with a running timer, When `set_display_name("")` is called,
   Then `transport.display_name` and `destination.display_name` are empty, the timer is
   stopped and the clear makes no announce; an explicit `destination.announce()` after the
   clear carries no name (D5).
7. Given `RETICULUM_DISPLAY_NAME="   "` (whitespace only), Then the behaviour is row 1's:
   trimmed to empty, no announce.
8. `git grep -n '"Hermes for Reticulum"' -- src/hermes_reticulum/plugin config/env.example`
   returns no hit. The literal may remain in module docstrings, `install.sh` and the
   README as the product name.
9. The spec edits land: `spec.md` §12 no longer says an empty result falls through to the
   default, and `a17-spec.md` §3 no longer derives `Hermes (<profile>)` or keeps
   `Hermes for Reticulum` as the default profile's name, while keeping its gate. The A17
   card's D11 note no longer says "Card A32 (PR #26) proposes retiring it at runtime too".
   The tests named in build step 6 pass. The suite is green in both modes, with A24 row 2's
   commands verbatim: real-base `TMPDIR=<76 chars>
   PYTHONPATH=$HOME/.hermes/hermes-agent/venv/lib/python3.11/site-packages .venv/bin/python
   -m pytest tests/ -q`, and CI-stub `TMPDIR=<76 chars> env -u PYTHONPATH HOME=<fresh
   empty dir> HERMES_GATEWAY_ROOT=/nonexistent HERMES_VENV_PATH=/nonexistent
   .venv/bin/python -m pytest tests/ -q`. Each new test is seen red at the base and the
   red evidence is recorded in the PR body.
10. CHANGELOG has an Unreleased "Changed" entry saying a nameless node is now silent.
    README:70 and :140 and QUICKSTART:183/:186/:192 no longer claim a missing name always
    means "never registers" or promise an announce; they say the name is required for
    env-only enablement, and required to be discoverable in every case.
    `docs/skills/repo-navigation.md:60` says the same. `git grep -n "never registers"
    README.md QUICKSTART.md docs/skills/repo-navigation.md` returns no hit.

**Status:** merged 2026-12-04 (PR #33, merge commit `53507c8`); built on
`step/A32-no-display-name-no-announce` off `dev@7f896e0`. Suite 552 passed / 2
skipped / 3 deselected real-base, 550 / 4 / 3 CI-stub; seven new tests, both
modes green.

## Card A33: the embedded-transport scenario child outlives a killed pytest run

**Build:** Give the `SCENARIO` child in `tests/test_embedded_real_reticulum.py` its own
way out. The test spawns it with `subprocess.run(..., timeout=120)` (`:130-136`); that
timeout handles a wedged scenario only while the pytest process is alive to enforce it.
When an outer harness timeout SIGKILLs pytest, the child reparents to `systemd --user`
and stays. Its success path ends at `os._exit(0)` (`:116`), but that is not its only
exit: an assertion failure, or a write to a closed stdout pipe after the parent dies,
leaves through a traceback, interpreter shutdown and RNS's own exit handler, which is
the more likely orphan route. Measured on 2026-12-03: a child of this test started
2026-12-02 01:53 was still running 31 hours later, reparented to `systemd --user`; it
survived SIGTERM, and SIGKILL ended it. Issue #30 records two earlier children from the
same test, found on the morning of 2026-12-02.

The child should:

1. Start its parent watch and its wall-clock deadline at process start, before the
   first `import` of RNS/LXMF or `conftest`: the RNS constructor is where the signal
   handlers get installed, and a child can sit before it indefinitely. The test passes
   its own pid in `EMBEDDED_SCENARIO_PARENT_PID`; the child records `os.getppid()` too
   and a daemon thread checks both twice a second, calling the cleanup-and-exit path on
   a mismatch. Comparing the passed pid covers a parent that died before the child's
   first line, where `getppid()` is already the subreaper and never changes.
2. Enforce the deadline through the same path. The bound comes from
   `EMBEDDED_SCENARIO_DEADLINE_S`, which the test sets explicitly in the child's
   environment; the child defaults it to 110 s, inside `subprocess.run`'s 120 s timeout.
3. Install SIGTERM and SIGINT handlers after `Reticulum(...)` returns, replacing RNS's,
   that call the same path. RNS's handler sets a one-shot guard before its exit handler
   runs; if that handler raises or blocks, every later SIGTERM is a no-op. The child's
   handler must not depend on that guard.
4. Make cleanup inline in the exit path, before every `os._exit`, and tolerate a tree
   that does not exist yet: the watch starts before `tempfile.mkdtemp`, so a parent
   death during the imports must not turn cleanup into a `NameError` that leaves the
   child running. Guard the removal (`if tree is not None`) and register the same
   cleanup with `atexit` after RNS does, so the traceback route (an assertion failure
   with the parent alive) also removes the tree. The test gives the child a private
   `TMPDIR` it controls, so it can assert the tree is gone without the child reporting
   a path.

`subprocess.run`'s timeout stays as the parent-side path. Nothing in `src/` changes.

**Spec basis:** none; this is test honesty, the class A24 owns ("a test must not
outlive its run"). It closes the reproduction in issue #30.

**Blocked by:** nothing. Card A32 is in this file and does not block this card.

**Decisions (ruled 2026-12-03; the operator accepted all three recommendations):**

D1 is the parent-pid watchdog plus the child deadline, without PDEATHSIG; the
GIL-held case stays uncovered by choice. D2 is yes. D3 is yes. The bullets
below are the reasoning the ruling was made on.

- D1: mechanism. Recommendation: the parent-pid watchdog plus the child deadline,
  portable, no `preexec_fn` in a pytest process that already has threads, and no
  Linux-only syscall. The issue also lists `prctl(PR_SET_PDEATHSIG, SIGKILL)`; it is
  kernel-delivered and faster, but `preexec_fn` is documented unsafe in a threaded
  process and macOS has no counterpart. Do not add both. This choice leaves one case
  uncovered on purpose: a child wedged while holding the GIL is not catchable by any
  in-process watchdog, and PDEATHSIG is the only listed mechanism that would end it.
  Pay that cost knowingly, or add PDEATHSIG on Linux as well.
- D2: does the child install its own SIGTERM/SIGINT handlers, replacing RNS's, that
  call the exit path? Recommendation: yes, as a stopgap and as the fix for the one-shot
  guard. "The measured orphan survived SIGTERM" is compatible with three states: the
  RNS handler ran and blocked in its exit handler or the shutdown join; the disposition
  was inherited as ignored; or the process was past `atexit`, inside interpreter
  finalization, where daemon threads are frozen too. The child's handler covers the
  first, and the second once it gets bytecode; the watchdog covers the first two
  because both blocks release the GIL. The last is in the GIL-held/PDEATHSIG bucket and
  is not claimed here.
- D3: does the child delete its temp tree, or is that pytest's job? Recommendation:
  delete it in the child's exit path. A killed parent never runs pytest's cleanup, and
  the current child leaves its directories behind even on success (four runs, four
  directories, measured in review).

**Acceptance:**

1. Given the ordinary scenario, When the suite runs, Then it exits 0 and prints `OK`.
   The new tests sit in the same module and inherit its `pytest.importorskip("RNS")`
   and `("LXMF")`, so a box without RNS counts them as skips; name the expected passed
   and skipped counts per mode in the PR.
2. Given a frozen copy of the base scenario and the fixed scenario, both with the default
   110 s deadline and carrying the same test-only stall hook, When the parent is SIGKILLed
   at two points, as soon as the child is visible (before its temp tree) and again after it
   reports ready, Then the base copy still runs past the window and the fixed child exits
   nonzero within a ten-second polling deadline, with its exit cause written to a file or
   inherited fd (not the dead parent's stdout) and naming the parent-death branch, not the
   110 s deadline. The matcher is pinned to `/proc/<pid>/cmdline` (or `ps -ww -eo args=`),
   and the test proves its candidate set was non-empty before asserting it is empty.
   It then SIGKILLs the base copy and asserts it is gone.
3. Given a child driven into RNS's exit path with the one-shot guard already set and a
   teardown stand-in blocked (a test-only scenario mode), When SIGTERM is sent, Then the
   fixed child exits nonzero within two seconds; the base child survives because
   `RNS.exit()` returns immediately at the set guard. A healthy child dying on SIGTERM
   is not this row: that is already true at base and is a separate smoke guard.
4. Given a child wedged before the first RNS import and again after it, with its
   parent still alive, When `EMBEDDED_SCENARIO_DEADLINE_S=2` passes, Then each exits
   nonzero before `subprocess.run`'s 120 s timeout would fire; the pre-import wedge
   also proves the clock starts before the first import.
5. Given the child's cleanup path, When it ends by success, watchdog, deadline,
   SIGTERM or an assertion failure (the traceback/atexit route), Then no
   `hermes-embedded-*` directory remains under the private `TMPDIR` the test set for it.
6. The new test carries the frozen base as its mechanism-absent control, so the fixed
   arm is red when the watchdog is removed; record the base arm's survival, the fixed
   arm's exit cause and the pytest node in the PR body. `scripts/red-check.sh` is not
   used: it refuses a diff that touches no `src/` path (`red-check.sh:242`,
   `AGENTS.md:116`), and its revert-src-only mode cannot see a fix that lives in the
   test file.
7. Both suite modes are green at the head with the base pass/skip counts plus the new
   tests: real-base `pytest tests/ -q`, and CI-stub with A24 row 2's recipe
   (`env -u PYTHONPATH HOME=<fresh empty dir> HERMES_GATEWAY_ROOT=/nonexistent
   HERMES_VENV_PATH=/nonexistent .venv/bin/python -m pytest tests/ -q`).

**Status:** merged 2026-12-04 (PR #34, merge commit `869919d`); rebased onto `dev@53507c8` (A32) on
`step/A33-embedded-child-orphans`. Real-base 562 passed / 2 skipped / 3 deselected,
CI-stub 560 / 4 / 3; ten new tests, both modes green.

## Card A34: `--venv` leaves the venv root relative, and the marker check resolves it against the caller's CWD

**Build:** `install.sh --venv` keeps its argument verbatim (`install.sh:62-64`) and the marker
write copies `$VENV_DIR` as the first line (`:1244-1248`). The second line is always
`$SCRIPT_DIR/src` (`:36`, `:1246`), absolute. A relative `--venv venv` therefore leaves one
relative root and one absolute one; reproduced 2026-12-06 from a temp cwd: `venv` then
`/…/hermes_reticulum_platform/src`. The shim prepends both to `sys.path` without resolving them
(`plugins/reticulum/__init__.py:49-63`, `:79-110`, inserts at `:101`/`:109`). The second line keeps
`hermes_reticulum` importable, but RNS and LXMF live in the venv's site-packages, which the dead
first line never adds. The gateway (systemd `WorkingDirectory` is HERMES_HOME when it exists, else the gateway
install root — never the operator's cwd; `hermes_cli/gateway.py:2976-2986`, asserted at
`tests/hermes_cli/test_gateway_service.py:1986`)
then either fails the adapter import and registers nothing — the shim logs a WARNING naming
`HERMES_RETICULUM_VENV` (`plugins/reticulum/__init__.py:113-127`) — or, worse, succeeds against
whatever RNS/LXMF the gateway interpreter happens to have. Not silent, but not the install the
operator ran.

The drift report shares the defect. `--check` validates every marker line with `[[ ! -e "$line" ]]`
(`install.sh:263`), relative to the checker's working directory: from the checkout root `venv`
exists there, so the dead home prints `[enabled]` + `✓ No drift`; from anywhere else it reports
stale roots. A green check must not depend on where the operator stood.

1. **Anchor a relative `--venv` once, on the install path.** The argument is stored verbatim
   (`:63`) and the only `cd` in the script is `SCRIPT_DIR`'s command substitution (`:36`), so a
   relative `$2` stays relative to the invocation CWD. Do the anchoring after the named-home refusals
   (`:334-343`) and the Python requirement (`:368-371`), before the `--enable-mesh` branch
   (`:1291`), and only when `INSTALL_MODE` is `venv` (a `--global` run writes no venv line into
   the marker, `:1243-1245`) — not in the `--venv)` parse arm: `--check` exits earlier (`:154-304`) and is
   read-only by contract (banner `:174`, A21 D-4), so a `mkdir -p` at parse time would write
   during a check, and a refused install would leave the parent behind. There, `mkdir -p
   "$(dirname "$VENV_DIR")"` sits on a real install path (the venv-creation step creates it
   anyway, `:1301-1304`); then resolve the parent
   (`cd "$(dirname "$VENV_DIR")" && pwd -P`, append the basename) — the nested-relative form
   `--venv ../x/y/venv` then resolves like any other. `set -euo pipefail` (`:34`) makes the `cd`
   guard necessary. Collapse `..`, trailing slashes and symlinks with the portable `pwd -P` form.
2. **Fix the help line.** `:116` says `default: ./venv`; the default is `$SCRIPT_DIR/venv`. Say
   that, and say a relative `--venv` is resolved against the current directory.
3. **`--check` treats a relative root as drift.** Print
   `✗ relative marker root in <home>/plugins/reticulum/venv_path.txt: <line>`, with the existing
   remediation wording, and count it in the nonzero exit (`:260-271`). Do not resolve the line
   against the home — the gateway resolves it against its own CWD. README.md:95's `--check`
   summary gains relative roots beside "no longer exist or are empty", or states that `--help` is
   the contract and README keeps the summary.
4. **Tests never touch the checkout venv.** Every installer run goes against a temp HOME and
   `--venv <tmp>/box/venv`, and the relative form is exercised from a temp cwd
   (`tests/test_install_sh.py:1-17` states the rule; that venv is a live gateway's import root on
   real boxes). Rows: (a) marker line 1 absolute and existing, line 2 the checkout's absolute
   `src`; (b) a subprocess started from `/` imports the copied `plugins/reticulum/__init__.py`
   and gets `hermes_reticulum` and `RNS`, run under an interpreter that does **not** already have
   them (`-S`, or bare `/usr/bin/python3` — the repo venv carries rns 1.6.1 and an editable
   install, so `sys.executable` is green at the base) and asserting `RNS.__file__` begins with
   `<tmp>/box/venv` — the shim expands the venv root to its site-packages (`__init__.py:69-76`,
   `:105-110`); a bare two-line `sys.path` cannot find RNS; (c) `--check` from the checkout root and from `/tmp` agree;
   (d) a fixture home with a relative line flags drift and exits nonzero; (e) `--venv fresh-venv` and
   `--venv nested/fresh/venv` whose parents do not exist yet still yield an absolute, existing
   marker line after the install.
5. **Red-first uses a base-script arm.** `scripts/red-check.sh` reverts only `src/` and reports
   `NOT APPLICABLE` for an install.sh-only diff (`:10-12`, `:242-248`). Freeze the base script in
   a **full** tree: copy the repo at HEAD (`cp -a`, or `git worktree add`) outside the checkout,
   overwrite `<tree>/install.sh` with `git show <base>:install.sh`, and run the node from inside
   that tree (`tests/test_install_sh.py:31-32` derives REPO from the test file's own location, so
   nothing needs overriding). A bare script in an empty dir is a vacuous red: `SCRIPT_DIR` then
   holds no `plugins/reticulum/`, and the copy step is an `if` with no else (`:1236`). Put that red
   verdict in the PR body — A33's frozen-base arm is the precedent.
6. **CHANGELOG.** One Unreleased entry (user-visible installer/help change; A32 row 10 precedent).

**Spec basis:** Card A21 (`--check`'s contract: a read-only drift report whose verdicts are true
for the home, not the caller's CWD) and README "Installing into a profile" / QUICKSTART install
steps; the temp-HOME/`--venv <tmp>` rule is A21's test preamble. The shim's degrade-to-no-op
guarantee (`plugins/reticulum/__init__.py:1-38`, warnings at `:113-127`) is unchanged.

**Blocked by:** nothing.

**Rulings (2026-12-06):**

- D1: normalize. A relative `--venv` resolves against the invocation CWD before the marker is
  written; no refusal, and the help text says so.
- D2: yes. A relative marker root is drift — nonzero exit — even when the adapter would happen to
  import from the checker's CWD.

**Acceptance:**

1. Given a clean checkout, When
   `bash install.sh --no-service --hermes-home <tmp>/home --venv venv` runs with cwd `<tmp>/box`,
   `<tmp>/home` pre-created (a named home must exist, `:339-342`), and `<tmp>/box/venv`
   pre-created with `python -m venv` (`:1306` sources its activate
   unconditionally), Then marker line 1 resolves inside `<tmp>/box/venv`, line 2 is
   the checkout's `src`, and the checkout's own venv is untouched.
2. Given that install, When a Python process imports the copied `plugins/reticulum/__init__.py`
   from cwd `/` under an interpreter that does not already carry RNS (`-S` or bare
   `/usr/bin/python3`), Then `import hermes_reticulum` and `import RNS` succeed and `RNS.__file__`
   begins with `<tmp>/box/venv`.
3. Given that install, When `--check` runs once from the checkout root and once from `/tmp`, Then
   both runs print the same home line and exit 0 (CWD independence).
4. Given a fixture home whose marker holds `venv`, When `--check` runs, Then it prints the
   relative-root error and exits nonzero; the same home with absolute lines exits 0. The relative
   case is red at the base.
5. Given `--venv fresh-venv`, and again `--venv nested/fresh/venv`, with the directories absent,
   When the installer runs, Then it creates them and the marker's first line is absolute and
   exists.
6. `bash install.sh --help` no longer calls `./venv` the default and states that relative paths are
   resolved.
7. CHANGELOG carries the Unreleased entry; suite green in both A24 row-2 modes; the new tests are
   red against the frozen base script (build step 5), evidence in the PR body.

**Status:** merged 2026-12-06 (PR #39, squash `c796312`): built on `step/A34-relative-venv-marker` off `dev@488e730`; seven new tests; real-base 571/2/3, CI-stub 569/4/3; review GO 4/5 at `acddf8d`, non-blocking N1-N6 (N3/N4 carded as A36, N1 reserved as A37).

## Card A35: the installer treats a deleted profile's leftover home as installable and live

**Build:** `hermes profile delete` tombstones a profile at `profiles/.deleted/<name>` and leaves
the directory behind; the tombstone's presence is the signal (`hermes_constants.py:400-405`), and
Hermes decides liveness as directory + identity marker + not tombstoned (`:446-451`). The record
bytes (`TOMBSTONE_INCOMPLETE` / `TOMBSTONE_DELETED`, `:454-467`) are Hermes' own bookkeeping and
are not parsed here. Hermes itself names the state: `hermes profile list` prints a
`delete incomplete` row for a tombstoned dir that still holds files
(`hermes_cli/profile_cmd.py:126-142`), and `hermes -p <name>` raises the finish-delete/rename
message (`hermes_cli/profiles.py:333-335`, `:2341-2342`; `profiles_remove.py:16-24`). The installer
is the surface that does not: it classifies homes by directory shape and plugin listing only
(`install.sh:216-273`, kind ladder `:488-510`), so a fully configured tombstoned home lands in the sweep's
`already set up` arm (`:937-939`, messages `:1090`/`:1129`) with no mention of the tombstone, and a
tombstoned home that needs work is offered and installed into like any other (`absent`/`broken`,
`:940-949`). `--check` prints it `[enabled]` with its storage path and `✓ No drift`. Reproduced
2026-12-06 on a fixture root with `profiles/.deleted/p9`: `--check` → `[enabled]`, `✓ No drift`,
exit 0; a single-home install exits 0 and writes into the home. (An absent `plugins/reticulum/` on
a live home stays informational per A21 (b); this card amends that rule for the tombstoned case
only.) On a real box that produced a home the gateway never serves while the report said it was
fine.

1. **Classify named-profile homes by the tombstone.** For `<root>/profiles/<name>`, a tombstone at
   `<root>/profiles/.deleted/<name>` means Hermes will not serve it. Read the filesystem, not
   `hermes profile list` (slow, version-dependent); cite `hermes_constants.py:446-451`, `:454-467`
   and `:400-405`. Do not duplicate the profile-name grammar in bash — A21 D-1 refused `--profile`
   sugar for exactly that reason (`tasks.md:1510-1512`); the tombstone plus the identity-marker
   question is what this card needs. One predicate for all three surfaces — `--check`, a
   home-as-root `--check`, and the explicit install — is parent named `profiles` and
   `<parent>/.deleted/<basename>` exists; the explicit path goes through shared resolution
   (`install.sh:334-343`), which has no such guard today. Marker-less dirs under `profiles/` remain classified as today
   and are a known separate gap (`profiles.py:495-508` filters them from Hermes' own list).
2. **`--check` names it instead of printing a storage path.**
   `✗ deleted profile (tombstoned): <home>` with
   `finish it with 'hermes profile delete <name>', or keep it with 'hermes profile rename <name> <new-name>'`
   (Hermes' own wording, `profiles_remove.py:16-24`); exit nonzero whenever that home's listing
   says enabled — a green line over a dead profile is the trap this card exists for. A tombstoned
   home that is not enabled is informational, with `○` (A21's prefix, `:241`) rather than `✗`, so
   an exit-0 run shows no error glyph. The liveness branch runs before `_print_check_path`
   and before the marker loop and returns, so a tombstoned home with a relative root prints the
   deleted-profile line only.
3. **`--check <home-as-root>` takes the same branch.** The check's own remediation tells operators
   to run `install.sh --check <home-as-root>` (`install.sh:160`); when
   `$(basename "$(dirname "$CHECK_ROOT")")` is `profiles`, apply the liveness line to
   `$CHECK_ROOT` itself.
4. **The sweep skips it and says so.** A31's sweep (kind ladder `install.sh:488-510`, display arms
   `:925-949`) must
   not offer a tombstoned home; both the needs-work and already-set-up arms name it
   `deleted profile (not offered)` — the label avoids the existing `already set up` skip kind, and
   both arms are covered.
5. **An explicit install refuses it, on every write path.**
   `--hermes-home <root>/profiles/<tombstoned>` exits 1 with the same message and writes nothing;
   the refusal sits in shared home resolution (`install.sh:334-343`) so the `--enable-mesh` path
   (`:1156`) is covered too, and the acceptance exercises both. This is the one case where an explicit target
   gets an error rather than a skip.
6. **Docs gain the command and the right recovery.** QUICKSTART.md:54 already says "create the
   profile first, then install" without naming the command; insert `hermes profile create <name>`
   there (an insertion, not a new instruction). README "Installing into a profile" (`:85-95`) and
   "More than one profile on one machine" (`:97-129`) gain the same step, and README.md:115's
   "three separate facts" becomes four (liveness first) with a `deleted profile (not offered)`
   bucket in the outcome list. Then one sentence: a deleted profile's leftover directory is not a
   home; finish the delete (`hermes profile delete <name>`) or keep the files under a new name
   (`hermes profile rename <name> <new-name>`) — `create` refuses until the directory is gone
   (`profiles.py:1370-1389`, `:343-346`).
7. **Tests.** Fixture root: p2 live and set up; p3 tombstoned and fully configured; p4 tombstoned
   and never configured (no `config.yaml`, so its listing is `absent`) and without
   `plugins/reticulum/`. The fixture writes `incomplete\n` into `profiles/.deleted/<name>`
   — a real tombstone file; A21's existing fixture writes a *directory* named `.deleted` holding
   plugin files (`tests/test_install_sh.py:276-280`), which is not this shape. At base: p3 prints
   `already set up`, p4 is offered; after: both `deleted profile (not offered)`, p2 unchanged.
   `--check` at base: p3 `[enabled]`, `✓ No drift`, exit 0; after: the deleted-profile error for
   p3 (exit nonzero), and p4 prints `deleted profile (tombstoned): <home>` at exit 0 — the
   liveness line, not `adapter not installed`. Plus
   `--check <p3-as-root>`, the explicit install over both write paths, and one row that A21's
   verification rule still holds: a tombstone alone produces no *installed-home* output line
   (`verification.md:341`) — the new line is a liveness line, not an install line.

**Spec basis:** Card A21 (`--check` must not be green over a home that cannot run; its (b) rule is
amended for tombstoned homes only) and Card A31 (the sweep's classification gains liveness; the
installer still never creates, renames or deletes a home, `README.md:129`). The tombstone and the
delete-incomplete message are Hermes core's (`hermes_constants.py:446-467`,
`profiles_remove.py:16-24`); this card reads them.

**Blocked by:** Card A34 — both edit `install.sh` (A34's marker check and A35's `_check_home`) and
`tests/test_install_sh.py`; A35 also adds rows to `tests/test_install_sh_a31.py`, which A34 does
not touch. Build A34 first.

**Ruled (2026-12-06):** scope option 1 — the installer reads the tombstone (presence) and skips, reports and
refuses it, and the README/QUICKSTART step lands with it. D1 nonzero when enabled, informational
otherwise; D2 refuse an explicit install; D3 no remove/recreate offer.

**Acceptance:**

1. Given the fixture (p2 live/set-up, p3 tombstoned/configured, p4 tombstoned, never configured,
   without the plugin), When the sweep runs, Then p3 and p4 are both named
   `deleted profile (not offered)`, neither is offered, and p2 is unchanged.
2. Given that root, When `--check` runs, Then p3 prints the deleted-profile error (no storage path,
   no `[enabled]`), p4 prints `deleted profile (tombstoned): <home>`, and the run exits nonzero
   overall because p3 is enabled; a root without tombstones exits 0 with the same p2 line.
3. Given a root with live p2 and tombstoned p4 only (no enabled tombstone), When `--check` runs,
   Then `○ deleted profile (tombstoned): <home>` prints and the exit is 0 (the informational
   arm).
4. Given `--check <root>/profiles/p3`, Then the same deleted-profile line and nonzero exit.
5. Given `--hermes-home <root>/profiles/p3` and again with `--enable-mesh --announce-name <name>`,
   When the installer
   runs, Then each exits 1 before writing and p3's tree is byte-identical afterwards; the message
   names `hermes profile delete p3` and `hermes profile rename p3 <new-name>`.
6. Given p3's tombstone removed by hand, When `--check` runs, Then p3 classifies as live (fresh
   filesystem read, no cache); when the Hermes CLI is on PATH (`shutil.which("hermes")`, the A31
   guard at `tests/test_install_sh_a31.py:419-420`), `hermes profile create p3` still refuses until
   the directory is renamed or deleted (`profiles.py:1370-1389`) — a smoke assertion the installer
   suite skips without the CLI.
7. README and QUICKSTART name `hermes profile create` before the per-profile install step and carry
   the finish-delete/rename sentence; `git grep -n "hermes profile create" -- README.md QUICKSTART.md`
   is empty at the base and returns both files after the edit.
8. CHANGELOG Unreleased entry (exit-code and install-refusal change; A32 row 10 precedent). Suite
   green in both A24 row-2 modes: rows 1-5 are red against the frozen base `install.sh` (A34 build
   step 5) and the docs row at the base commit; row 6 is a no-regression guard, green at both ends.
   Red
   evidence in the PR body.

**Status:** merged 2026-12-07 (PR #43, squash `b166ce3`): built on `step/A35-tombstoned-profile-homes` off `dev@ecf6412`, rebased onto A36; eight new tests; real-base 579/2/3, CI-stub 577/4/3; review GO 4/5 twice (six items closed, wording nit folded).

## Card A36: A34's guard rows are not pinned, and one license comment still calls `./venv` the default

**Build:** PR #39 (Card A34) added seven tests to `tests/test_install_sh.py` (21 test
functions at `acddf8d`, 14 at `488e730`). The round-1 senior verdict
(`pr39-seniordev-verdict.txt`, GO 4/5) left two non-blocking findings this card closes:

- N3: all seven A34 rows stay green against two variants of the anchor that break the
  card's placement rule — the anchor block moved ahead of the named-home refusal
  (`install.sh:340-349` at `acddf8d`), and the block with its `INSTALL_MODE == "venv"`
  condition dropped (`:386`). Each wrong variant still passes `pytest -k a34` 7/7.
- N4: `install.sh:1235` (at `acddf8d`; `:1212` at `488e730`) still says "on every path
  (default ./venv, ...)" after A34 fixed the help line to `$SCRIPT_DIR/venv`. The line
  number is A34-relative: A35 also edits `install.sh` above it, so locate the comment by
  its text after a rebase.

Add two rows to the A34 section of `tests/test_install_sh.py`. Both are guards: green at
`acddf8d` because the shipped anchor is correct, green at `488e730` because there is no
anchor at all, so the red evidence is a mutant, not a base-tree run. `scripts/red-check.sh`
reverts only `src/` and reports `NOT APPLICABLE` for this diff (A34 build step 5's reason);
use a scratch copy of the A34 head tree and apply one mutant per run.

1. **Refused install.** A temp cwd `<tmp>/box`, a named home that does not exist, and
   `bash install.sh --no-service --hermes-home <tmp>/absent --venv rel/sub/venv`: the run
   exits nonzero at the named-home refusal (`:346` at `acddf8d`) and `<tmp>/box/rel` does
   not exist. Mutant A moves the anchor block (banner `:379` through `fi` at `:394`) to
   `:312`, before the home-resolution block (`_normalize_home`, `:321`), creates
   `<tmp>/box/rel/sub` before the refusal, and turns this row red.
2. **Global mode.** A temp cwd `<tmp>/box`, a stubbed `pip` on PATH (row 12's test at
   `tests/test_install_sh.py:710` and its `_make_stub` helper at `:134-140`, at
   `acddf8d`), and `bash install.sh --no-service --venv rel/venv --global`: exit 0, no
   `<tmp>/box/rel` directory, `plugins/reticulum/venv_path.txt` is exactly the checkout's
   `src`, and the stub log carries `--break-system-packages`. The flag order is part of
   the row: `--global` last makes `INSTALL_MODE=global`; with `--venv` last the run is a
   venv install and the anchor correctly runs. Mutant B drops the mode condition from
   `:386`, creates `<tmp>/box/rel`, and turns this row red. The module preamble
   (`tests/test_install_sh.py:6-20` at `acddf8d`) says "exactly two exceptions"; amend it
   with this row as the third — both flags passed, `--global` last.
3. **Comment.** At `install.sh:1235` change `default ./venv` to `default $SCRIPT_DIR/venv`;
   the sentence's claim ("before the install step, on every path") stays. A static read,
   no red.

Do not touch the anchor, the check arm, the help text or the seven A34 rows: the shipped
script is correct on every row and every variant the verdict probed (N3). N1 (an
`--enable-mesh` skip/collision run can leave the resolved parent behind) is a behaviour
question for the operator, not this card — reserve it as candidate A37: either skip the
anchor for the `--enable-mesh` skip/collision kinds or move the `mkdir` into
`_ensure_package_venv`. N2 (`--venv .` / `..` spellings), N5 (CHANGELOG wording) and N6
(whitespace) stay with the verdict, unaddressed.

**Spec basis:** Card A34 (PR #39) and its round-1 senior verdict N3/N4; A24 (suite
honesty, red-first); A21's test preamble (temp HOME and `--venv <tmp>` for every installer
run, never the checkout's `venv/`).

**Blocked by:** Card A34 (PR #39). A35 shares `tests/test_install_sh.py` and `install.sh`
with this card; whichever of A35/A36 builds second rebases, and this change appends, so
the conflict is textual. After an A35 rebase, locate the `install.sh` comment by its text
rather than its A34 line number.

**Acceptance:**

1. Given a temp cwd `<tmp>/box` and an absent named home, When
   `bash install.sh --no-service --hermes-home <tmp>/absent --venv rel/sub/venv` runs,
   Then it exits nonzero, prints the named-home refusal naming `<tmp>/absent`, and
   `<tmp>/box/rel` does not exist. Green at `acddf8d`; red against mutant A.
2. Given a temp HOME, a stubbed `pip` on PATH and a temp cwd `<tmp>/box`, When
   `bash install.sh --no-service --venv rel/venv --global` runs, Then exit 0, no
   `<tmp>/box/rel` directory, the marker's only line is the checkout `src`, and the stub
   log records `--break-system-packages`. Green at `acddf8d`; red against mutant B.
3. `install.sh:1235` (A34-relative; locate by text after an A35 rebase) reads
   `$SCRIPT_DIR/venv`, and `grep -n 'default ./venv' install.sh` returns nothing.
4. The existing A34 rows still pass; the file collects its prior count plus the two new
   functions; the module preamble lists row 2's `--venv … --global` ordering as a third
   exception; the suite is green in both A24 row-2 modes, with the two new rows included
   in each.
5. `scripts/security-sweep.py --untracked` is clean; no `src/` change; each mutant exists
   only in a scratch tree and the PR body carries the mutant's failing row.

**Status:** merged 2026-12-07 (PR #42, squash `234f66e`): built on `step/A36-a34-test-guards` off `dev@ecf6412`; two guard rows and the license comment; review GO 4/5 (five non-blocking nits carried).

## Card A38: `install.sh` picks the venv interpreter by PATH order, with no `--python` and no mismatch guard

**Build:** `install.sh:399-412` takes the first of `python3.13`, `python3.12`,
`python3.11`, `python3` on PATH that reports >= 3.11. There is no `--python`
option (`--help` at `install.sh:129-141`; the usage header at `:5-25`) and no
check that the chosen venv's minor matches the interpreter that will host the
gateway. The shim then adds
every `lib/python*/site-packages` under each marker root to `sys.path`
(`plugins/reticulum/__init__.py:69-77`), so a 3.11 venv read by a 3.14 gateway
mixes trees; pure-Python imports work, ABI-tagged extensions (`_yaml`,
`_cffi_backend`) do not, and the registration import degrades to the no-op
shim (`:123-127`) — the gateway looks like the platform was never enabled.
Observed live 2026-11-27 (issue #4, formerly platform #11); A21 and A34 fixed path handling since,
not interpreter choice. One checkout venv serves every home, so one bad pick
follows all profiles.

Three pieces:

1. `--python VALUE` plus an env override (`HERMES_RETICULUM_PYTHON`). A value
   containing `/` is a path; otherwise it is a command name resolved with
   `command -v`. In both cases the resolved result must be a regular executable
   file (`-f` and `-x`) whose path contains `/`; canonicalize it with the `cd`
   + `pwd -P` pattern A34 uses (the final symlink component may stay
   unresolved). Run `--version`, parse its `Python <major>.<minor>` once (one
   comparison, not two independent tests), and require >= 3.11 — compare the
   pair numerically, so a 4.0 passes. Precedence:
   `--python` > `HERMES_RETICULUM_PYTHON` > host attempt > PATH probe; repeated
   `--python` is last-wins; an empty env value is unset. Validate on the install
   path immediately before the relative-`--venv` anchor creates its parent, so
   a bad value writes nothing; a missing option value, an unreadable version, a
   < 3.11 interpreter, or a non-executable resolution exits 1 naming the option,
   the value when present, and what it resolved to. `--python` with `--global`
   is refused (no venv exists to build) and the env override is ignored in
   global mode; `--check` ignores `--python` as it ignores `--venv`. The chosen
   absolute path is printed; keep today's version display string (major.minor
   only, per the 2026-12-18 ruling) and use the parsed pair only for the
   comparison. `--help`
   lists the option in both the usage header and the option block.
2. Default selection: when `hermes` resolves to a file whose `#!` line names a
   python interpreter, attempt that interpreter; otherwise keep today's PATH
   probe (D1). Print the chosen absolute path and version either way. (A shell
   wrapper `hermes` identifies nothing; that is a fallback to the probe, not an
   error. If the implementation compares that path with a candidate, use
   `samefile`, not string equality: the canonical path may leave the final
   symlink unresolved. A failed attempt — unreadable, non-executable, or < 3.11
   — falls back to the probe; it never exits 1.)
3. Shim guard: inside `_extend_sys_path`'s insert branch, after the
   `in sys.path`/isdir guards (`plugins/reticulum/__init__.py:105-110`), when a
   `lib/pythonX.Y/site-packages` is added and `(X, Y) != sys.version_info[:2]`,
   log one mismatch WARNING per process naming the marker, both minors, and the
   remedy (`re-run install.sh --python <gateway interpreter>`), then continue.
   Apply `python(\d+)\.(\d+)` to the `pythonX.Y` directory name, not the whole
   candidate path (a root whose own name contains `python3.11` must not win the
   search); the free-threaded `python3.13t` layout yields 3.13, and an
   unparsable name is skipped silently. No refusal: Hermes startup must never
   break.

Not in scope: rebuilding an existing venv automatically, changing A21/A34 path
handling, or touching the rns/lxmf pins. A free-threaded `python3.13t` venv
read by a GIL-enabled 3.13 gateway is not detected by the minor guard; that ABI
distinction is out of scope here.

**Spec basis:** issue #4 (formerly platform #11); A21 (`--hermes-home`, `--check`, shared checkout
venv), A34 (relative `--venv` anchoring), A19 (pins), A24 (suite honesty and
red-first). The shim's degrade-to-no-op contract is its own docstring
(`plugins/reticulum/__init__.py:27-33`).

**Blocked by:** none. A17 is independent.

**Acceptance:**

1. Given `--python <an absolute path>` and a temp cwd, When
   `install.sh --venv <tmp>/venv --no-service --python <path>` runs, Then the
   venv's `bin/python -V` reports that interpreter's major.minor, the marker is
   written exactly as today, and `--help` lists the option in the usage header
   and the option block. Repeat with `--python <bare name>` (a stub on PATH) and
   with a path containing spaces: the resolved absolute path is printed and
   used. Green at head; red at the base script (unknown option).
2. Given `--python` with no value, a missing path, a bare command not on PATH, a
   mode-0644 stub, or a stub reporting 3.10, When the installer runs with
   `--venv <tmp>/nested/deep/venv`, Then each exits 1 with a message that is not
   "Unknown option: --python", before creating the venv, `<tmp>/nested`, or a
   marker; the message names the option, the value when present, and what it
   resolved. Given `--python` with `--global` last (the flag order is the mode
   under test), Then it exits 1 naming both flags and creates nothing.
3. Given no `--python`, When the installer selects an interpreter, Then it
   prints the chosen absolute path and version; a `python3.13` stub reporting
   3.9 earlier on PATH is skipped; a fake `hermes` first on PATH with a 3.14
   shebang is attempted; a shell-wrapper `hermes` falls back to the probe.
4. Given a marker whose root has a fake `lib/pythonX.Y/site-packages` one minor
   away from the running interpreter, When a subprocess imports the shim, Then
   exactly one mismatch WARNING (matched by text, not by the total WARNING
   count) names the marker, both minors, and the remedy; registration still
   degrades cleanly; a matching-minor root logs none. Run the probe with `-B`
   and leave no `__pycache__` under the copied plugin.
5. Existing install tests and the suite are green in both A24 row-2 modes; a
   run with no `--python` and a matching interpreter leaves the venv tree and
   marker byte-identical to today; the only stdout difference is the
   interpreter token (absolute path in place of the bare command name). Compare
   at one venv path or normalise the path: `pyvenv.cfg` embeds it.

Red-first: `scripts/red-check.sh` reverts only `src/`; both changed files live
outside it (`install.sh`, `plugins/reticulum/__init__.py`), so it reports NOT
APPLICABLE. Use a full tree at head with those two files restored from the base
commit: rows 1-4 red, row 5 green.

**Status:** merged 2026-12-20 (PR #8, squash `dcda6cf`); built on
`step/A38-venv-interpreter` off `dev@32859c7`; 15 new tests; real-base 596
passed / 2 skipped / 3 deselected, CI-stub 594 / 4 / 3; senior GO 4/5 round 2.
D1 ruled: keep the PATH probe
and report the chosen absolute path/version; attempt host detection only when
identifiable. D2 ruled: `--python` takes a path when the value contains `/`,
else a command name; both canonicalized to an absolute path. D3 ruled: the
mismatch guard is the shim's one WARNING; `--check` gets no line. Ruled
2026-12-18 (operator): row 5's version display stands — the `✓ Found Python`
line keeps today's major.minor (only the interpreter token becomes the
chosen absolute path).

## Card A39: Inbound image support (LXMF `FIELD_IMAGE` receive)

**Build:** Decode an image a mesh peer attaches to a DM on inbound and route it
into the gateway's vision path so the agent answers from the pixels; drop
oversized, malformed, or non-image media (WARNING + a durable ledger line)
rather than deliver it, and let a knob send one canned reply.

**Spec basis:** owner request 2026-10-28 (`tasks.md` "Owner request" note, P-14
media, image-in half); `plan.md` §19.2 P-14 (`:161`); the nine operator rulings
of 2027-01-02 (all rec). Implementing ruling record:
`docs/specs/adapter/a39-spec.md`. Implements the standard-LXMF `FIELD_IMAGE`
design and retires the base64-in-band vs `Resource`+hash-pointer fork.

**Blocked by:** nothing open — depends on A3 (merged, PR #16: the drop-reply
rides A3's rejection lane + per-source cooldown and must not collide), A7
(merged, PR #15: the YAML config hook the two knobs ride), A15 (merged, PR #11:
module identity so `MessageType` comparisons are live in tests), A24 (merged,
PR #27: the red-check harness the new tests use).

**Acceptance:**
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

**Drop ledger (ruling 5):** append-only JSONL at
`<storage_path>/media-drops.jsonl`. `storage_path` resolves by A17's order
(`core/paths.py`): `platforms.reticulum.storage_path` config →
`RETICULUM_STORAGE_PATH` env → legacy `RETICULUM_STORAGE` env → default
`<home>/.reticulum-gateway/storage` (so the default ledger is
`<home>/.reticulum-gateway/storage/media-drops.jsonl`). One line per media drop
from a gated-in sender: `ts`, `source_hash`, `kind`, `mime` (the sniffed MIME;
`null` when no sniff ran), `size_bytes` (the payload byte length; 0 when the
payload is not bytes), `reason` (`oversize` / `non_image` / `malformed`),
`drop_reply_sent`. Rotates at 1 MiB to `<path>.1` (single overwrite, one
backup); no image bytes dumped; gated-out senders get no line; the WARNING log
line stays for the live log.

**Docs amendments (same PR, per B6):**
- `spec.md` §8 (`:261`) "No media in v1." — retired for image-in (image-in is
  now in scope). §9 (`:269`) "Media send/receive over LXMF." — roadmap row
  updated: image-in ships via the standard `FIELD_IMAGE` design; image-out,
  audio, and files remain roadmap (A40 / separate cards). Distinct rows; §9 is
  not folded under the §8 retirement.
- `spec.md` §2 (`:62`) and §14 (`:572` + malformed-inbound wording + the
  image/empty-caption exception); the media malformed drop path is the named
  exception to §14's "no reply to unparseable input" (WARNING + ledger +
  optional canned reply when `media_drop_reply` is true).
- `plan.md` §19.2 P-14 (`:161`): retire "RNS `Resource` + LXMF hash pointer
  remains the roadmap" in favor of the standard field design.
- `README.md`, `plugins/reticulum/config.yaml`, `config/env.example`: document
  both knobs (`media_drop_reply` default false, `max_inbound_media_bytes`
  default 1,000,000), how to change them, and how to ask the agent about image
  status. Per AGENTS, spec + code + skill land together and `verification.md`
  gets a row per acceptance item; name the skill touched or state none applies.
- Stale "A22 reserved for the interpreter finding" note (`tasks.md:2286`) is
  consumed — A38 took the slot; cleanup rides this card. A37 stays reserved.

**Knobs (same PR):** `media_drop_reply` env `RETICULUM_MEDIA_DROP_REPLY`, kind
`str`, default `false` (explicit case-insensitive bool parse; unknown →
default + WARNING); `max_inbound_media_bytes` env
`RETICULUM_MAX_INBOUND_MEDIA_BYTES`, kind `str`, default `1000000` (int parse;
<= 0 or non-integer → default + WARNING). Kind is `str` because gateway
`_shared._YAML_KINDS` supports only `lower`/`str`/`csv`/`json`; consumed by the
adapter (`PlatformConfig.extra`), parsed explicitly (never `bool(str)`).

**Status:** open, proposed 2027-01-02 (all nine decisions ruled 2027-01-02;
senior round 5 GO 4/5). Build runs in a fresh session on a branch off `dev`,
one PR into `dev`, landing code + skill + `verification.md` rows together.
Phase 2 (audio + file attachments) is a follow-up card, A40. Image-out and peer
display names stay separate, unnumbered cards.

## Branch and PR workflow

- `dev` is the integration branch every card merges into (squash; see PRs #13-18).
  The legacy `adapter` integration branch and its `feat/reticulum-platform-adapter`
  predecessor were **deleted 2026-10-24** — their work was re-split into the card series
  and is fully contained in `dev`. Other agents will not find them if they look; branch
  from `dev`.
- One card per branch (`step/A3-acl-rejection` style), one PR, review bot feedback on the PR,
  fixes pushed to the same branch. Card acceptance above is the PR's "done" definition.
- No card merges while a blocked-by card is unmerged.
- Spec, code, and skill update together per card, except pure planning rounds (spec + skill
  only) - the standing peer rule.
- No implementation before the card is ruled. A card lands in this file first, and the
  operator rules on the open decisions it names. Senior review of the card happens when the
  operator asks for one: review runs cost real time and tokens, so they are never dispatched
  unprompted. Code starts after that, and builds to the card's acceptance list.
- Implementation runs in a fresh session. Do not write code in the session that drafted or
  reviewed the card: old assumptions carry over, long contexts get compressed and start
  inventing, and the review trail stops matching the diff. Open a clean session, read the
  card, and build to it.

---
