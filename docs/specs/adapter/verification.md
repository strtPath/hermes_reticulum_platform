<!-- Part of the adapter feature bundle: docs/specs/adapter/.
     One row per acceptance criterion per card. A card is not done until every
     row is filled with evidence a second party can re-run. The verifier (a
     separate agent or the reviewer) fills the Result and Gap columns; the
     implementer fills Evidence. Do not write "done" in a cell without a
     command, a file:line, or a test id.
-->

# Adapter verification

Requirement-by-requirement traceability. One section per card. Copy the card's
**Acceptance** items from `tasks.md` into rows here when the card opens, and fill the
row when the work is claimed done.

Rule: a failing or missing criterion is a spec or implementation defect, not something to
explain away. A row that cannot be tested is itself a finding about the acceptance list.

## Template (per card)

| # | Acceptance criterion (from tasks.md) | Evidence (command / test id / file:line) | Result | Gap |
|---|---|---|---|---|
| 1 |  |  |  |  |
| 2 |  |  |  |  |

Result values: `PASS`, `FAIL`, `BLOCKED`, `NOT-TESTED`. A card closes only when every row
is `PASS` or is explicitly accepted by the peer as `BLOCKED` with a reason.

---

## Card A1: Docs foundation

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | Public sweep is clean over tracked and untracked files | `python3 scripts/security-sweep.py --untracked` exits 0 (run at merge commit efef313) | PASS |  |
| 2 | Design spec and build cards are reviewable as a split set | `docs/specs/adapter/{spec,plan,tasks,verification}.md` exist; spec is §1-17 | PASS |  |
| 3 | The registration `_bool_conv` fix is present and covered | `src/hermes_reticulum/plugin/registration.py:43` `_bool_conv`, used at :51 for `RETICULUM_REQUIRE_SHARED_INSTANCE`; `tests/test_reticulum_registration_env.py` re-runs green | PASS |  |

Merged in PR #13 (squash `efef313`, base `dev`).

## Card A2: Context pin + step-POST noise

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | Overflow turns stop |  |  |  |
| 2 | Dead step-POST log noise stops |  |  |  |

## Card A3: Automated ACL rejection

Spec: `docs/specs/adapter/a3-spec.md` (the implementing ruling record).

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | Unauthorized peer gets `⛔ Access not authorized.` and nothing else | `test_a3_01_unlisted_peer_receives_canned_rejection` | pass | - |
| 2 | Rejection is a deterministic gate before the model (no prompt-injection path) | `test_a3_02_rejection_logs_never_carry_peer_message_text` | pass | - |
| 3 | Cooldown: repeat denies inside 300 s do not re-send; the reply returns after expiry | `test_a3_06_cooldown_suppresses_second_rejection_then_resumes` | pass | - |
| 4 | Closed default: unset/empty gate denies, allow-all only by explicit opt-in | `test_a3_03_unset_allowlist_denies_everyone_with_no_reply`, `test_a3_04_empty_allowlist_string_also_suppresses`, `test_a3_05_allow_all_admits_everyone_with_zero_rejections` | pass | - |
| 5 | Blocklist outranks allow-all; a blocklist deny is a full deny | `test_a3_08_blocklist_outranks_allowlist`, `test_a3_09_blocklist_deny_in_open_mode_is_full_deny` | pass | - |
| 6 | Malformed inbound is dropped before ACL evaluation (ordering rule) | `test_a3_10_malformed_inbound_stays_silent_drop` | pass | - |
| 7 | Cooldown storage is expiry-ordered and bounded by the window | `test_a3_12_cooldown_map_stays_bounded_after_cleanup_tick` | pass | - |
| 8 | Deny flood does not raise per-allowed-message cost | `test_a3_13_deny_flood_does_not_grow_allowed_message_cost` | pass | - |
| 9 | Dedicated cleanup task runs while the adapter is idle; cancelled on disconnect | `test_a3_14_cleanup_task_prunes_while_adapter_is_idle` | pass | - |
| 10 | Gateway deny desync: adapter logs the desync line and sends the canned reply | `test_a3_15_gateway_deny_of_admitted_peer_gets_canned_reply`, `test_a3_16_gateway_deny_respects_cooldown`, `test_a3_17_gateway_deny_in_empty_allowlist_boot_is_silent` | pass | - |

## Card A4: Command feedback + send truth (amended 2026-11-04)

Rows 1-3 are commands the gateway dispatches (see the card amendment); they need a phone
exercise, not adapter code. Row 4 is the only code change.

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | `/status` answered on the phone (reply packet observed peer-side) | gateway handler `gateway/slash_commands_status.py:305`; dispatch path common to every command | NOT-TESTED | live run blocked: suspected client-side command interception — see the live-run note below |
| 2 | `/resume` answered on the phone; named session becomes current | gateway handler `gateway/slash_commands_session.py:1308` | NOT-TESTED | same live-run blocker as row 1 |
| 3 | `/new` + `yes` reply runs the reset | `_hm_slash_confirm_reply` wired at `gateway/run_inbound.py:522`; `yes` in `approval.inputs.confirm_once` (`locales/en.yaml:23`) | NOT-TESTED | same live-run blocker as row 1 |
| 4 | Failed LXMF delivery reported failed and logged at WARNING naming the lost delivery | `test_a4_01_failed_callback_warns_naming_the_lost_delivery` (failed callback), `test_a4_02_failed_state_receipt_warns_naming_the_lost_delivery` (FAILED state receipt), `test_a4_03_delivered_receipt_stays_below_warning` (loss-only guard: DELIVERED stays below WARNING) | PASS | - |

Dropped from the card 2026-11-04: `mesh_terse()` for the confirm body. The adapter receives the
gateway's finished locale string and cannot re-render it without parsing a translated block;
measured cost of the gateway text is 288 chars, one LXMF packet. **Ruled the same day: leave the
Hermes default text** — Reticulum clients mostly render markdown, so the markers are not a
defect. See the card A4 amendment in `tasks.md`.

Row 3's `yes` reply is the one to watch in the live run: if the peer sends `/new` while a turn is
running, that is the busy-session inline-dispatch path where the base can leave
`_gateway_accepted` `False` — the false-rejection bug carded as A12 (2026-11-11; merged
2026-11-15, PR #40).

Red-before, recorded at the branch base (`dev` @ b321a24): row 4 fails — the failure callback
logged INFO, so a `caplog` filtered at WARNING saw nothing (a4_01/a4_02 red, a4_03 green).
The live surface is the transport's failed callback (`_handle_outbound_failure`); LXMF's
delivery callback fires only for DELIVERED/SENT/PAPER (checked against 1.3.0 and 1.3.1), so a
FAILED *state receipt* (`_handle_outbound_outcome`) is defensive depth, not a second observed
surface — an earlier draft of this card claimed two live surfaces. Both branches now log a
WARNING naming the lost delivery (destination + payload snippet); the DELIVERED path stays
below WARNING, pinned by `test_a4_03`. Post-merge senior review (2026-11-21) narrowed the
outcome branch: FAILED/REJECTED/CANCELLED get the loss WARNING, an unrecognised state (PAPER,
future states) logs INFO as what it is — a success must never be called "lost"
(`test_a4_04_unrecognised_state_is_info_not_a_loss`) — and the payload-attribution fallback in
the failure WARNING admits it is guessing (`test_a4_05_unattributed_failure_admits_the_guess`).
Green after in both modes (adapter + delivery files): real base 152 passed / 1 skipped,
CI-stub 150 passed / 3 skipped.

**Live-run note (2026-11-18, deferred by peer to address later):** the peer reports sending a
bare `/status` at 20:48 and seeing a reply — but the gateway logged **zero trace** of it: no
`[Reticulum] Sending command '/status' response` line (the log holds exactly two command lines
ever, both `/stop`, 2026-11-01 and 2026-11-10), no inbound, no send — while ordinary chat text
from the same client landed at 20:49:49. Chat-path delivery is intact, so the suspected shape is
**client-side slash-command interception**: the client answers `/status` locally and the packet
never reaches the mesh. A client-observed "reply" alone is therefore a false positive for rows
1-3. Re-run must use a client that does not intercept slash commands — or a payload the client
cannot fabricate, like `/resume`'s session listing — with the gateway
`Sending command` line as the corroborating trace.

## Card A5: `/new` ack with session id + title — dropped 2026-11-04

No rows: the card was dropped by peer decision before implementation. The ack is composed
gateway-side (`gateway/slash_commands_session.py:387`, `:426`) and already carries the title
(`gateway.reset.header_titled`); the session id is reachable on demand from `/status`
(`gateway.status.session_id`). If the peer later wants the id in the ack itself, that is a
gateway card — see the card record in `tasks.md`.

## Card A6: Tool visibility + `/verbose` (amended 2026-11-04)

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | A 22-tool turn is no longer silent after the peer runs `/verbose` | gateway progress lane delivers through `adapter.send()` (`gateway/run_turn_progress.py:716`) | NOT-TESTED | tier ruled `low` 2026-11-04 (progress off by default, peer opts in); no `display_tier`/`display_overrides` declared yet in `registration.py:208-226` |
| 2 | `/verbose off` truncates like the CLI | `/verbose` is the gateway command over `display.platforms.<platform>.tool_progress` (`hermes_cli/commands.py:200`, `gateway/run_turn.py:806`) | NOT-TESTED | key ruled 2026-11-04 (ship `display.tool_progress_command` via `install.sh`); the installer check/prompt is not written yet. Double-gated on the same key: registry `gateway_config_gate` (`hermes_cli/commands.py:574-597`) and handler (`gateway/slash_commands.py:1168-1174`) |
| 3 | Tool emoji match the gateway's own labels | `tests/test_tool_emoji.py:125` `TestParityWithInstalledGateway` | NOT-TESTED | test exists; needs a green run recorded against the current gateway build |
| 4 | Mid-turn commentary still reaches the peer (LOW tier overridden back on) | `display_overrides` `interim_assistant_messages: True` over `_TIER_LOW`'s `False` (`gateway/display_config.py:48-51`); delivered per segment at `gateway/run_turn_runner.py:502-507` | NOT-TESTED | override not written yet; no live run |
| 5 | A fresh config gets the key only after the installer says yes | `install.sh` config write paths (`:773-900` `_edit_home_config`, fast + YAML round-trip) | NOT-TESTED | not written yet; the non-interactive branch is ruled (skip, no key, print snippet) but unbuilt |
| 6 | An existing `display.tool_progress_command` is never overwritten and never re-asked | same three write paths; the `approvals.timeout` precedent leaves user values alone | NOT-TESTED | not written yet; the append paths must also test for an existing `display:` key or they duplicate it |
| 7 | A non-TTY install neither blocks nor enables the key | ruled 2026-11-04: no answer, no key; print the three-line YAML snippet | NOT-TESTED | not written yet; the Python block's stdin is the heredoc, so `isatty()` there is always false — the guard belongs in bash (`[ -t 0 ]`) and the prompt must read `/dev/tty` |

## Card A7: YAML config hook

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | `config.yaml` keys work without env vars | Unit-level, both halves of the acceptance: `test_yaml_display_name_satisfies_the_enablement_gate` starts with no `RETICULUM_*` env, `_env_enablement()` closed, calls the hook with only a YAML block, and the gate opens with the configured name — the adapter would register. `test_seeded_extra_reaches_the_transport` builds `ReticulumTransport(extra=seeded)` from the hook's return alone: `display_name == "Mesh Relay"`, `announce_interval_min == 20.0`, so the configured name and cadence land on the transport that announces. The autouse `_clean_env` fixture guarantees no operator env leaks into the hook | PASS | live row open: gateway start with YAML-only config not yet run on the box; deployment keeps the `.env` path |
| 2 | Review conditions (senior's dedicated security review, 2026-11-28): raw YAML types must not kill the transport; announce-unfit names must be rejected; the hook's registration must be proven without skipping | `test_yaml_typo_types_are_coerced_not_fatal` (unquoted `display_name: 123` announces as `"123"`; the raw int reaching `extra` is itself pinned, per gateway contract), `test_yaml_bool_cadence_is_rejected_loudly` (`true` must not `float()` into a legitimate-looking 1-minute cadence), `test_yaml_name_is_stripped_before_announce`, `test_announce_unfit_names_are_rejected_at_construction` / `test_names_at_the_cap_survive_including_multibyte` / `test_runtime_rename_gets_the_same_hygiene` (control chars and >64-UTF-8-byte names raise `ValueError` at startup and at rename; the 64-byte cap and multibyte names pass), `test_register_passes_the_yaml_hook` (no `importorskip` — a fake registry module is injected so CI proves the wiring), `test_register_omits_the_hook_for_an_older_gateway` (version skew withholds the keyword instead of taking down all registration) | PASS | — |

Red-before, recorded at branch base dev@`91f97f0` with the new tests added and
`registration.py` untouched: 7 failed / 16 passed in the file — every new test
fails with `AttributeError` on `_YAML_BRIDGE`/`_apply_yaml_config`, and
`test_register_passes_the_yaml_hook` fails because the entry carries no
`apply_yaml_config_fn`. Green after the first round: file 23/23 real-base;
22 passed + 1 skipped CI-stub. Senior's dedicated security review on this PR
refused that skip — a test that vanishes on CI cannot prove the wiring it
exists for — and found the raw-type and name-hygiene gaps above; all fixed in
the same commit round. Green after that round: file 27/27 real-base and 27/27
CI-stub (no skips in the file). Full suite real-base 687 passed / 4 skipped /
1 failed — the failure is the known `test_tool_emoji` parity red, reproduced
at base by the reviewer; CI-stub (fresh writable `$HOME`, scrubbed env) 683
passed / 9 skipped — skip count down from 10 as the register test now runs.
The stub `$HOME` gains only the known alive-writer and step-log paths, no
`reticulum-gateway` storage dir.

Test-honesty note: the conftest `_shared` stub gained a hand-written
`apply_yaml_bridge` mirror, and the mirror documents where it is deliberately
simpler than the real setter (no operator-source detection, no bridge markers,
no scoped loads under stub mode). Without the mirror, CI-stub mode would score
the hook green without running it — the A12/A15 lesson, applied pre-emptively.
D1 is pinned at the plugin gate rather than assumed:
`test_announce_interval_alone_does_not_enable_the_platform` bridges a cadence key with no
name and asserts `_env_enablement()` stays closed. The gate is plugin-level only: senior
review on this PR observed that the gateway activates the platform on the mere presence of
a `platforms.reticulum` block with `is_connected` unconditionally `True`, so a cadence-only
block comes up silent today (A32 retired the default name). That end-to-end gap is issue #16.

## Card A8: Approvals 900s

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | Mesh approvals survive LoRa latency | Value ships in `plugins/reticulum/config.yaml` (`timeout: 900`); `install.sh` applies it to the user's `config.yaml` (fast + merge paths, existing value preserved); adapter tests green (`tests/test_reticulum_adapter.py`, 37 passed) | BLOCKED | Wire check on a live mesh (approval arriving >300s after the prompt) not yet run. Mechanism is in place and installer-verified; the end-to-end latency behaviour is unproven. |

Merged in PR #13 (squash `efef313`, base `dev`). The gateway reads `approvals.timeout` from
top-level config, which a plugin cannot set from its own subtree, so the value lands via
`install.sh`; see spec §17.6 and ADR-0003.

## Card A9: P-13 command audit — dropped 2026-11-04

No rows: the card was dropped by peer decision before implementation (reasoning in the card
record, `tasks.md`). P-5 `/retry` and P-6 adapter-built `/status` were already superseded by
gateway commands (`hermes_cli/commands.py:100`, `:170`). See `plan.md` §19.2a.

## Card A10: P-8 `/clarify` verification (amended 2026-11-04)

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | `/clarify` resolves on the mesh, or a findings doc proves the gateway gap | source read: `gateway/platforms/base.py:2712-2739` (numbered text + `mark_awaiting_text`), `gateway/run_turn_runner_clarify_delivery.py:36-46` (base path driven for a non-overriding adapter) | NOT-TESTED | source half answered; the live mesh exercise has not been run |

## Card A11: Per-profile mesh identity + ACL profile-scoping

Post-hoc record (section added 2026-12-21; card closed via guard PR #21, merged
2026-10-25, isolation proven live 2026-10-28; tests are the committed repo tree
at `bef978d` (anchors refreshed after PR #13), not re-run for this record).

| # | Acceptance criterion (from tasks.md) | Evidence (command / test id / file:line) | Result | Gap |
|---|---|---|---|---|
| 1 | Given two Hermes profiles on one box, When each bridges different `HERMES_RETICULUM_ALLOWED_USERS` from its config.yaml, Then each profile's adapter admits only its own allowlist (no cross-profile leak). | `docs/mesh-bridge-findings-2026-10-28-a11-profile-isolation.md` ("The proof": default vs `mesh-test` scopes resolve distinct trust lists, both fail-closed; "Runtime layer" repeats through `platform_gate_env`); `tests/test_reticulum_adapter.py:2410` `test_build_access_control_reads_profile_scoped_env` (injected profile-scoped reader in CI) | PASS | Gap: live proof used the config-only `mesh-test` home (no live adapter node); follow-up recorded in the findings note |
| 2 | Given `HERMES_RETICULUM_ALLOW_ALL=on` set in process env and, separately, in a profile scope, When the adapter evaluates the same peer, Then both produce the SAME verdict (the by-source asymmetry is gone). | `tests/test_reticulum_adapter.py:2377` `test_acl_parse_allow_all_truthiness` (one shared parser); `:2387` `test_access_control_injected_reader_is_used` (injected reader wins over `os.environ`); `:2410` `test_build_access_control_reads_profile_scoped_env` (profile-scope `ALLOW_ALL=on` while `os.environ` is unset gives `allow_all is True`) | PASS | - |
| 3 | Given the adapter running, When the A3 config read path is swept, Then no `os.getenv` appears as the deciding source for the four ACL knobs. | `src/hermes_reticulum/plugin/adapter.py:1440-1455` `_build_access_control` returns `AccessControl(get_env=platform_gate_env)`; `grep -n 'os\.getenv' src/hermes_reticulum/plugin/adapter.py` hits only comments/docstrings (`:305`, `:1451`); `tests/test_reticulum_adapter.py:2410`, `:2432` `test_acl_knob_names_are_spelled_reticulum` | PASS | - |
| 4 | Given `core/acl.py` imported without the gateway package, When `parse_allow_all` is called with a reader injected by the adapter, Then the parse resolves (core stays gateway-import-free; tests inject). | `src/hermes_reticulum/core/acl.py:10-12` imports only `logging`, `os`, `collections.abc`; `:36-49` injected reader + `parse_allow_all`; `tests/test_reticulum_adapter.py:2377` `test_acl_parse_allow_all_truthiness`, `:2387` `test_access_control_injected_reader_is_used` | PASS | - |

## Card A12: No false desync rejection on a busy-session inline dispatch

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | `/stop` mid-turn: stop ack only, no rejection, no desync line | `test_a12_01_inline_command_ack_gets_no_false_rejection[/stop]` | PASS | live confirmation outstanding |
| 2 | `/new` (or `/reset`) mid-turn + inline confirm answer: no desync, no rejection | `test_a12_01[/new]` (the command ack); the confirm-style bypass command on the REAL base is pinned by `test_a12_06` (`/approve`) | PASS | live confirmation outstanding |
| 3 | Pending clarify, text answer dispatched inline: no desync, no rejection | `test_a12_01[yes]` (stub pipeline; same code path as the other parametrized rows — see red-before note) plus `test_a12_06` (clarify answer routed into the real `_dispatch_inline_reply`) | PASS | live confirmation outstanding |
| 4 | Genuine gateway deny still logs the desync line and sends the canned reply (A3 criterion 10 intact) | `test_a12_04_real_gate_drop_still_denies`; the A3 D7 suite (`test_a3_15/16/17`) still green | PASS | - |
| 5 | Accepted inline dispatch whose send FAILED: no desync, no rejection (marker records the attempt) | `test_a12_02_inline_ack_send_failure_is_not_a_deny` | PASS | - |
| 6 | Accepted inline dispatch with the reply still in flight at return: no desync, no rejection | `test_a12_03_inline_reply_in_flight_at_return_is_not_a_deny` | PASS | - |
| 7 | CI stub extended to the busy-session path | `test_a12_05_ci_stub_busy_session_path` (stub mode; skipped against the real base); the conftest stub models the no-claim inline path, and the test self-guards: it records the flag at handler entry and asserts the handler was reached UNCLAIMED, so the shape it depends on cannot silently vanish. NOT red-before (pre-fix `dev`'s stub had no busy branch for it to be wrong about — review finding 4); it is a shape-preservation guard | PASS | - |
| 8 | The marker's assumption holds on the REAL base: its command/confirm/clarify inline paths enter this adapter's `send()` before returning | `test_a12_06_real_base_inline_dispatch_enters_send` (`/model`, `/approve`, clarify text; skipped in stub mode) — no seam replaces `handle_message`; busy is armed at the session-key lookup and the rest runs the real `_handle_message_while_active` → `_dispatch_inline_reply` → `_send_with_retry` → `send()` chain | PASS | - |
| 9 | A send routed to a DIFFERENT peer during the await must not silence a genuine deny | `test_a12_07_send_to_other_peer_does_not_mask_a_deny` — red under the pre-round-1 peer-blind read, green with the peer-matched read (mutation-verified on the branch, 2026-11-14) | PASS | - |
| 10 | A send from a turn already in flight (task created before this event's delivery) must not tick the marker | `test_a12_08_concurrent_turn_send_does_not_mask_a_deny` — red when the ContextVar is swapped for a plain instance attribute, green as shipped (mutation-verified) | PASS | - |
| 11 | The attempts marker is installed fresh around the await, reset after, never leaking into an outer marker | `test_a12_09_marker_installed_for_await_and_reset_after` — red under the same instance-attribute swap | PASS | - |

Red-before, recorded on `dev` at 2026-11-11: rows 1-3 and 5-6 fail — the inline ack is
followed by `⛔ Access not authorized.` and the `gateway desync` WARNING line, exactly the
live 2026-11-01 sequence. The five red cases are `test_a12_01` parametrized over three
command shapes plus rows 5-6: one inline-dispatch code path, deliberately parametrized over
the documented trigger shapes — a12_01 now asserts the parametrized text is what actually
reaches the dispatcher, so the parametrization cannot overstate coverage (review finding 5);
row 4 passes before and after, pinning criterion 10. Row 7 was recorded red-before in error —
it is green against pre-fix `dev` (the stub there had no busy branch at all); the round-1
self-guard closes that vacuity (review finding 4). Rows 9-11 are mutation-pinned on the
branch rather than dev-red, verified 2026-11-14: row 9 red under the peer-blind read, rows
10-11 red under a plain instance-attribute swap of the marker (the ContextVar is now
load-bearing *and* tested).
Green after in both modes: real base 79 passed / 1 skipped, CI stub 77 passed / 3 skipped.
Stub mode is forced with `env HOME=/nonexistent HERMES_GATEWAY_ROOT=/nonexistent
HERMES_VENV_PATH=/nonexistent` — unsetting one variable is not enough, the conftest also
falls back to the default Hermes checkout and venv. Full suite: 591 passed / 4 skipped; the
only failure (`test_tool_emoji` gateway-parity row) is pre-existing drift on `dev`, unrelated
to A12.
Discriminator: `deliver_inbound` installs a fresh attempts list into the `_SEND_ATTEMPTS`
ContextVar around the `handle_message` await; `send()` ticks it at entry with the
destination. A deny is read only when the flag is False AND the event's own peer is absent
from the attempts list. Handled-but-silent inline paths (no-text handler, swallowed inline
exception, queue-mode busy-text debounce at `base.py:3581-3585`) stay indistinguishable
from a deny — known residue, card A14.

## Card A13: `platform_hint` no longer forbids markdown

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | Nothing in the hint forbids markdown, and fenced code arrives intact through chunking | `_PLATFORM_HINT` (`src/hermes_reticulum/plugin/registration.py:156-166`); `test_platform_hint_no_longer_forbids_markdown`, `test_platform_hint_states_that_clients_render_markdown`; code integrity across chunks: `tests/test_reticulum_delivery.py:570` `test_code_block_preserved_across_chunk_boundary` | PASS | - |
| 2 | The bandwidth/concision instruction and the plain-text fallback caveat survive | `test_platform_hint_keeps_the_bandwidth_caveat`, `test_platform_hint_covers_clients_without_markdown_rendering` | PASS | - |
| 3 | A client known not to render markdown is recorded as a findings note when seen | `reticulum-mobile-app` (github.com/thatSFguy/reticulum-mobile-app): native Kotlin/Swift bubbles, no markdown rendering and no renderer-field support (repo code search for `FIELD_RENDERER`: 0 hits; evidence block in the note); recorded in `docs/mesh-bridge-findings-2026-11-11-nonrendering-client-reticulum-mobile.md` | PASS | - |

Red-before, recorded: the previous string ("Messages are plain text only — no markdown
formatting") fails rows 1 and 2 of the assertion set; only the bandwidth check passes.

## Card A16: security-sweep blesses nonexistent paths

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | Nonexistent path argument exits nonzero naming the path, no "clean" line | `test_a16_01_nonexistent_path_is_an_error_not_a_pass` (exit 2, `error: no such file: <path>` on stderr, clean line absent) | PASS | - |
| 2 | Positional matching `a..b` is honored as a commit range, never scanned as a literal path | `test_a16_02_dot_range_positional_is_honored_as_commits` (bare `HEAD~2..HEAD` finds the value a later commit redacted, as `--commits` would); `RANGEISH.fullmatch` + not-exists guard keeps real dotted paths in path mode | PASS | - |
| 3 | Empty positional exits nonzero rather than reporting clean | `test_a16_03_empty_positional_is_not_reported_clean` (exit 2, "refusing to clean" on stderr) | PASS | - |
| 4 | Commit-time loop does not cry PII on staged deletions | `docs/PII-RULES.md` loop now `git diff --cached --name-only --diff-filter=d` with the rationale note | PASS | - |
| 5 | Docstring no longer claims `~/...` coverage the rule lacks | docstring homepath bullet states `~/...` is NOT scanned; rule (`HOMEPATH`) unchanged | PASS | - |

Same-class hardening beyond the card's bullets: `--staged` with a path absent from
the index exits 2 naming it (`test_a16_04_staged_mode_missing_index_path_is_an_error`);
a failing `git rev-list` for a routed range exits 2 with the git error instead of a
traceback, and a routed positional that resolves neither way says so in those words.
A directory argument fails as `not a file`; a bare `..` is a path error, not a range
(`test_a16_08_bare_dotdot_is_a_path_error_not_a_range`); a range and named paths
together scan both instead of silently dropping the paths
(`test_a16_07_range_and_path_together_scan_both`). The error contract the docs
advertise is pinned in the tests: exit 2, message on stderr. Path mode still scans
normally (`test_a16_05_existing_paths_still_scan_normally`). No caller depended on
the silent skip: every call site (`.githooks/pre-push`, `.github/workflows/ci.yml`)
uses no-args or explicit `--commits` form. The commit-deletion fix also reaches the
second copy of the loop, in `docs/skills/pii-check-before-commit-and-pr.md`.

Red-before, recorded at branch base dev@b321a24: `test_a16_01`-`test_a16_04` fail
(the sweep prints clean and exits 0 for each), `test_a16_05` green. Green after,
both modes: `tests/test_security_sweep.py` 15 passed; full suite at the final rebased
tree 646 passed / 4 skipped / 1 failed (`test_tool_emoji` parity - pre-existing on
dev, verified in the A4 pass, unrelated).
Post-merge follow-up (same day): the first push to main tripped the gate on its own
author metadata - 14 findings, all the numeric prefix of the repo's standardised
GitHub noreply address (`<digits>+<user>@users.noreply.github.com`) reading as
`shorthex`. That address is public author metadata, so the sweep now blanks the
whole address shape before pattern matching; bare digit runs stay caught
(`test_noreply_author_identity_is_not_a_finding`,
`test_same_digits_bare_in_a_message_are_still_caught`).

## Card A19: License close-out — exact pins, terms where users meet them

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | `uv lock --check` passes; a test asserts pyproject's pinned rns/lxmf equal the uv.lock pair; no range specifiers left | `uv lock --check` exits 0 at head; `test_pin_is_exact_not_a_range` (one case per dependency, fullmatch `rns==X.Y.Z`) and `test_pin_matches_uv_lock` read pyproject and uv.lock via `tomllib`, so both files are the oracle rather than a copied constant. `uv lock` regenerated only the root `requires-dist` metadata lines (2 insertions, 2 deletions); the resolved pair is unchanged at rns 1.6.1 / lxmf 1.3.1 (superseded in 0.4.0 by 1.6.2 / 1.3.2) | PASS | - |
| 2 | Suite run in real-base and CI-stub modes at the pinned pair, with the known reds named | Real-base at head, `TMPDIR=/tmp PYTHONPATH=$HOME/.hermes/hermes-agent/venv/lib/python3.11/site-packages .venv/bin/python -m pytest tests/ -q`: 660 passed / 4 skipped / 1 failed — the carded `test_tool_emoji.py::TestParityWithInstalledGateway::test_table_has_no_undeclared_extras` (the installed gateway registers browser_*/yb_* tools the bridge emoji table does not). `TMPDIR` matters and is recorded here because it bit a reviewer: with this profile's long scratch `TMPDIR`, `test_core.py::TestBridgeLiveness::test_sd_notify_sends_to_socket` also fails, on an AF_UNIX 108-byte `sun_path` limit, not on anything in the tree — so the card's "2 failed" line describes that long-TMPDIR environment, and the sd_notify test passes under `TMPDIR=/tmp`. CI-stub at head: `env -u PYTHONPATH HOME=/tmp/a19-home HERMES_GATEWAY_ROOT=/nonexistent HERMES_VENV_PATH=/nonexistent TMPDIR=/tmp .venv/bin/python -m pytest tests/ -q` → 656 passed / 9 skipped / 0 failed; the same command against a detached worktree of base `73b2ab5` → 644 passed / 9 skipped / 0 failed, so the delta is exactly this card's 12 new tests, all passing. `HOME` must be an existing writable empty directory. It is the one stub variable whose value changes results on this box, and the reason is a test defect rather than the pins: `tests/test_reticulum_transport.py` builds each transport with `storage_path=`, but `ReticulumTransport.__init__` reads only `extra`, the scoped env reader, and the `~/.hermes/.reticulum-gateway/storage` default (`plugin/transport.py:168-172`, pre-A20 measurement; the kwarg is accepted at `plugin/transport.py:307-311` since A20) — the kwarg was dropped, so the default expands from `HOME` and `plugin/transport.py:266` (pre-A20; `os.makedirs` is now at `:563` / `:607`) called `os.makedirs("/nonexistent")`. Measured 2026-11-23: `HOME=/nonexistent` gives 28 failures in that file at both base and head, while `HOME=/tmp/a19-home` gives 656/9/0. The reviewer measured 0 failures under `/nonexistent`, so treat that variant as environment-dependent and use the writable-HOME command above; the dropped kwarg is worth its own card. (Mystery closed by Card A20: the reviewer's shell almost certainly exported `RETICULUM_STORAGE_PATH` — this box runs the adapter — which satisfies the chain so the default never expands; scrubbing `-u RETICULUM_STORAGE_PATH -u RETICULUM_DISPLAY_NAME` makes 28/27 reproduce exactly, and A20 makes the file immune to the variable at head.) | PASS | - |
| 3 | README License section and install.sh both contain the dataset-clause sentence verbatim and the license URL, asserted by a test that greps both files | `test_readme_states_the_conditions_verbatim` scopes to the `## License` section only; `test_installer_states_the_conditions_verbatim` greps the whole installer; both assert all three clauses (harm, dataset, notice) as single lines plus `https://reticulum.network/manual/license.html`, copied from the manual page rather than typed from memory. `test_installer_notice_precedes_the_install_branch` pins the notice ahead of the `INSTALL_MODE` branch line — the boundary that actually covers the default `./venv`, `--venv PATH` and `--global` paths; `test_installer_notice_precedes_the_pip_step` additionally orders it ahead of both pip commands | PASS | - |
| 4 | Still no vendored RNS/LXMF at the merge commit (content net and names net both empty) | At head the content net (`git grep` for `This file is part of RNS` or a line opening `# Reticulum License`) prints nothing outside the two card documents that quote the pattern, and the names net over `git ls-files` for vendored rns/lxmf dirs, wheel and sdist archives prints 0; history forms (`git log --remotes --name-only --pretty=format:`, `git rev-list --objects --remotes`) are also 0. Both are pinned as tests (`test_no_vendored_source_by_content`, `test_no_vendored_source_by_name`), which `git grep` for the content net and read `git ls-files` for the names net. The content net refuses to read as clean when the search itself fails: it accepts `git grep` exits 0 and 1 and raises with stderr on anything else (`test_content_net_reports_a_broken_search_instead_of_passing`), because empty stdout from a broken index would otherwise look like an empty tree. Two corrections came out of review: a comment block in `install.sh` that began a line with `# Reticulum License` matched the net, so the notice comment keeps that phrase mid-line; and the test's original `docs/` exclusion was narrowed to an explicit two-file `PATTERN_QUOTERS` set, so a blob dropped in any other doc would still be found | PASS | - |

Red-before at branch base dev@73b2ab5, measured with the final 12-case file: 9 failed /
3 passed (the two vendoring nets plus the broken-search guard pass at base by design;
the pin rows, the terms rows, the two pip-order rows and the branch-order row fail).
Green after: 12 passed.

The README's third-party paragraph and this row both had to be corrected against the
installed 1.6.1 wheel. First claim, wrong: `pure25519` was described as "only an
attribution string inside `Ed25519.py`" — it is a five-module vendored package at
`RNS/Cryptography/pure25519/` (MIT, 2015 Brian Warner and other contributors),
shipped in the wheel and imported at `Ed25519.py:32`, so the README now names it.
Second claim, wrong: the README pointed at "the upstream LICENSE files in the
installed packages" — neither wheel ships one (`find` for `*licen*` under `RNS/`,
`LXMF/` and both dist-info directories returns nothing; the metadata carries only
`License: Reticulum License`). The README now says where the terms actually reach an
installed copy: the per-file headers (`RNS/__init__.py`, `LXMF/Utilities/lxmd.py`),
that metadata field, and the credits list in the RNS package description on PyPI.
Third, smaller: the copyright range is not one range — RNS headers read 2016-2026,
LXMF's read 2020-2025 — so the README states each instead of applying RNS's to both.

## Card A20: `ReticulumTransport` drops its own `storage_path` argument

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | The `storage_path` kwarg reaches `self.storage_path`, pinned by a test | `test_storage_path_kwarg_reaches_the_attribute` asserts the attribute equals `transport_module.expand_path(X)` — the same helper the fix uses, so normalization cannot mask a dropped value | PASS | - |
| 2 | Chain order pinned: `extra` beats kwarg, kwarg beats scoped env | `test_chain_order_extra_beats_kwarg_beats_env` sets all three sources at once and checks the two pairings; the scoped reader is stubbed to `os.environ` through the module-level `scoped_env` fixture shared with `TestConstruction`, so the env half of the chain is exercised without profile state | PASS | - |
| 3 | A started transport with an isolated storage path creates nothing under `$HOME` | `test_started_transport_creates_nothing_under_home` monkeypatches `HOME` to a fresh dir, starts, and asserts the dir is still empty (`list(fake_home.iterdir()) == []`) — the assertion says what the acceptance says, not just that one known child is missing. Red-before: run against the base `transport.py` (fix stashed) at branch base, it fails — the makedirs lands in the fake home. Independently confirmed at the suite level: the head CI-stub full run against a fresh empty `$HOME` leaves 0 paths matching `reticulum-gateway` anywhere under it | PASS | - |
| 4 | Transport file at `HOME=/nonexistent`: 0 failures at head (base: 28); suite matches base except new tests | Red-before measured at dev@`ba5b5c2`: that file gives 28 failed / 27 passed under `env -u PYTHONPATH -u RETICULUM_STORAGE_PATH -u RETICULUM_DISPLAY_NAME HOME=/nonexistent HERMES_GATEWAY_ROOT=/nonexistent HERMES_VENV_PATH=/nonexistent TMPDIR=/tmp .venv/bin/python -m pytest tests/test_reticulum_transport.py -q` — the two `-u` scrubs are mandatory for the base number, an ambient `RETICULUM_STORAGE_PATH` (this box runs the adapter) satisfies the chain and hides all 28; the same command at head gives 58 passed (the file's 55 plus 3 new). Real-base full suite: base 660 passed / 4 skipped / 1 failed (the carded `test_tool_emoji` parity red), head 663 / 4 / 1 — delta exactly the 3 new tests, same known red. CI-stub (scrubbed) with fresh writable `$HOME`: base 656 / 9 / 0, head 659 / 9 / 0 | PASS | - |
| 5 | The stale comment stating the defect is corrected | `tests/test_reticulum_transport.py` `TestRatchetQuarantine._make` comment ("the `storage_path` kwarg is legacy and ignored") replaced with a pointer to the pinned channel tests; the test keeps exercising the `extra` channel on purpose | PASS | - |
| 6 | The docstring claims only what the constructor does (Greptile P2 on PR #7) | 0156f64 rewrites the precedence sentence to speak only of `storage_path` (`extra` > named argument > env reader > defaults) instead of promising the order for all named arguments, which is false: `display_name`, `announce_interval_min` and `rns_config_path` are still accepted and dropped, and `require_shared_instance` deliberately takes the argument over `extra`. Those three are the same defect class, filed as issue #8 rather than widened into this card | PASS | - |

Bonus row (not an acceptance condition, recorded because it retires a standing
environment caveat): the **full** suite at head under the CI-stub with
`HOME=/nonexistent` now gives 659 passed / 9 skipped / 0 failed — A19's row 2 had
to insist `HOME` be an existing writable directory precisely because of this
defect, and that constraint is gone at head. Other writes still appear under a
stub `$HOME` (`~/.hermes/.reticulum-turn-alive`, a bridge-era step log) but none
of them fail on a nonexistent `HOME`, so no follow-up is carded for them; they
were observed at the base run too.

Red-before, recorded at branch base dev@`ba5b5c2`: the final 3-case file run
against the base `transport.py` (fix stashed) gives 3 failed — the kwarg test,
the chain test, and the home-isolation test. Green after: 58 passed at
`HOME=/nonexistent` for the whole transport file; 3/3 pass in every mode.

## Card A21: `install.sh` installs into one hardcoded Hermes home, so every extra profile drifts

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | plugin copies (marker/`__pycache__` excluded from dir-diff, marker asserted separately) land in the named home; pre-existing default-home `plugins/` untouched | `test_row01_named_home_gets_plugin_copies_default_home_untouched`: `HOME=<tmp> bash install.sh --no-service --hermes-home <tmp>/.hermes/profiles/p2 --venv <tmp>/venv`; `diff -r --exclude=venv_path.txt --exclude=__pycache__` exits 0 for the profile's `plugins/reticulum/`; marker asserted separately as two lines, `<tmp>/venv` then `<checkout>/src`; `plugins/mesh-tool-gate/` present; the pre-created default-home `plugins/` is untouched per a before/after `find -newer` snapshot | PASS | - |
| 2 | `plugins.enabled` + `approvals.timeout: 900` written to the named home | `test_row02_named_home_config_yaml_enabled_and_timeout`: same run; the profile's `config.yaml` parses as YAML with exactly one top-level `plugins:` key, `reticulum` in `plugins.enabled` (the gate is opt-in since 0.4.0), `approvals.timeout: 900` | PASS | - |
| 3 | an existing `approvals.timeout` and unrelated entries survive (value-level); no duplicate keys | `test_row03_user_config_values_survive_at_value_level`: profile config pre-set to `approvals.timeout: 300` plus an unrelated enabled plugin; parsed values survive (300 stays, the unrelated entry stays, no duplicate top-level key), asserted with `/usr/bin/python3` — not the venv's PyYAML, per the A22 ABI finding | PASS | - |
| 4 | no-flag run identical on home-scoped writes; default venv a static read, never executed | `test_row04_no_flag_default_run_back_compat`: no flag/env, `HOME=<tmp>`; shim is dir-diff-identical under `<tmp>/.hermes`, marker = `<tmp>/venv` + `<checkout>/src`, `mesh-tool-gate` and config entries land there; the default venv is pinned as a static read of the assignment and creation lines, plus a two-sided run pin: where `${SCRIPT_DIR}/venv` exists its stat is identical before/after, and on a fresh checkout (absent before) the run must not **create** it — a `None == None` comparison would fake-pass there | PASS | - |
| 5 | precedence flag > env > default (flag+env sub-case); nonexistent named home refused; env install creates no default home; env-named default created on a fresh box; profiles/ home accepted, `<root>/profiles` refused; spelling variants resolve to one home | `test_row05_resolution_matrix`: `HERMES_HOME=<tmp>/alt` targets the alt and creates no `<tmp>/.hermes` (the default-home mkdir follows the selected home); `HERMES_HOME=${HOME}/.hermes` on a fresh box creates the default, not refused; `--hermes-home <tmp>/no-such-dir` exits nonzero naming the path and creates nothing; a home merely *containing* a `profiles/` subdir is accepted; `--hermes-home <root>/profiles` is refused, the assertion pinned on the reason line (`profiles container`) not the bare word `profiles`; with both flag and env set, the flag target is installed into; sub-case (g): `HERMES_HOME=<alt>/` (tab-completion spelling) resolves to alt, installs there, creates no default home, and the echo names the **normalized** spelling — every fixture home comes from `tmp_path_factory.mktemp` | PASS | - |
| 6 | `--check`: stale roots nonzero; missing marker nonzero; empty marker nonzero; not-installed informational and always printed; `HERMES_HOME` as ROOT default; bad ROOT nonzero; `--hermes-home` combination refused; all three limitations printed; fixtures built by install runs, mutated per case | `test_row06_check_drift_report`: every fixture home built by a real install run, then mutated per case — marker naming a nonexistent root → exit nonzero naming home and root, and `find -newer` proves `--check` wrote nothing; a home with no `plugins/reticulum/` → informational not-installed line, exit 0; shim present without marker → reported, exit nonzero (D-4(c)); a **zero-byte** marker → reported (`empty venv_path.txt`), exit nonzero — the shim reads zero roots and registers nothing, yet every line of the marker is vacuously current, so the per-line staleness loop alone would call it green; after fixing p2, the recheck **asserts exit stays nonzero** on the remaining p4/p5 drifts and names neither fixed home; `HERMES_HOME` set with no ROOT arg scans that root; a nonexistent ROOT exits nonzero naming it; an existing ROOT failing the root predicate reads "not a Hermes root", exit nonzero; `--check --hermes-home <x>` exits nonzero naming the combination; all three limitation lines print; a `profiles/.deleted` tombstone produces no output line. The not-installed line is no longer gated on `plugins/` existing (silence read as "nothing to see"); the isolated case is `test_row06b_never_installed_profile_reported_on_green_tree`: stub-pip `--global` install into a clean tree, `mkdir profiles/never`, then `--check` prints the line naming `profiles/never` at exit 0 | PASS | - |
| 7 | CI guard: writes outside selected home ∪ `$SCRIPT_DIR` ∪ explicit `--venv` ∪ `${HOME}/.reticulum` ∪ `${HOME}/.lxmf/storage` fail the test | `test_row07_write_allow_set_guard` walks every path the profile-install fixture's run touched and fails any path outside the allow-set; the *default* home is deliberately not in the allow-set during that profile install, so a stray default-home write fails the guard. Boundary stated as the card requires: `$SCRIPT_DIR` contains the default venv by design, so row 7 is home-scope proof, not a net for the venv-mutation class — the preamble's flag rules are that net | PASS | - |
| 8 | next-steps names the selected home (`.env` pointer, `RETICULUM_*` guidance) | `test_row08_next_steps_names_selected_home`: profile-install stdout contains `<selected home>/.env` and no longer contains `~/.hermes/.env` — the literal string the grep-blind defect hides | PASS | - |
| 9 | PII sweep exit 0; no literal absolute home path added to the script | `test_row09_pii_sweep_and_no_literal_home_paths`: `scripts/security-sweep.py install.sh tests/test_install_sh.py` exits 0 from inside the test; the script is asserted free of `/home/` and `/Users/` literals; the sweep was re-run over the full staged set at commit time (note below) | PASS | - |
| 10 | non-default home skips the service step (`--service --venv <tmp>/venv`, stub `systemctl` never invoked); skip line in auto and explicit mode; resolved-default-via-flag run does **not** skip (stub invoked), including `/` and `/.` spellings of the resolved default | `test_row10_service_skipped_for_non_default_home`, `systemctl` stubbed on PATH with args logged: `--hermes-home <profile> --service --venv <tmp>/venv` → stub never invoked, no unit under any path in `<tmp>/.config/systemd/`, named skip line printed; auto mode (no service flag) prints the same line; negative half — `--hermes-home ${HOME}/.hermes --service` (the resolved default named via the flag) → stub IS invoked and no skip line prints, pinning D-6's resolved-value semantics; the negative half is additionally run with the resolved default spelled `${default}/` and `${default}/.` — neither falls into the skip branch and each re-invokes the stub | PASS | - |
| 11 | docs: profile section; default-home-only references generalised (incl. QUICKSTART:42, README:118 disambiguated); caution ordered, no unverified peer claims | `test_row11_docs_generalised_to_the_selected_home` plus the docs diff: README and QUICKSTART gain an "Installing into a profile" section showing `--hermes-home` and `--check`; README:118 disambiguated (`HERMES_HOME` = multiplex root vs one profile's home); QUICKSTART:42 and README's update section generalised to "the home you installed into"; QUICKSTART's Common-issues remedy names the home; `docs/skills/updating-the-adapter.md` no longer names the default-home marker path at any of the five sites (`:10-11`, table rows, verify section) and points at `install.sh --check`; the caution leads with the venv re-write, restart second, printed outside-live-turns guidance, and claims nothing about what a mesh peer sees | PASS | - |
| 12 | `--global --no-service` (no `--venv`, stub `pip`): marker lists only roots that mode used (no venv line); `--check` green; venv root impossible outside venv mode | `test_row12_global_marker_lists_only_used_roots`: `--global --no-service` with `pip` stubbed on PATH and **no** `--venv` flag (the stub log proves the editable-install call happened inside the sandbox); the marker holds exactly one line, `<checkout>/src`, no venv line; `--check <home>` exits green; static pin: the marker-write block is conditioned on `INSTALL_MODE == "venv"` with no `-d`/`-e` path-existence test, so no other mode can put a venv root in the marker | PASS | - |
| 13 | `--help` and usage banner list `--hermes-home` and `--check` | `test_row13_help_and_usage_list_new_flags`: `--help` output exits 0 and lists both flags, and the script's usage banner (first 25 lines) lists both | PASS | - |

A30 note on row 10: card A30 archived the standalone bridge and its systemd unit, so this row's
subject retired and `test_row10_service_writes_no_unit_and_the_shim_is_the_entry_point` now
asserts the opposite
side of the same change — `--service` is accepted, writes no unit and never calls `systemctl`
for any home — plus the shim entry point. The test was rewritten, not deleted (14 collected
before and after).

Status: **implemented on `step/A21-install-home` (branch base dev@91f97f0), 2026-11-28.**
Red-before, recorded at branch base with the final case file run against the unmodified
`install.sh`: 9 failed / 2 passed / 2 errors in 29 s — rows 04 (no-flag back-compat) and 09
(sweep) pass at base by design, rows 05 and 06 error in fixture setup because the
subcommands they drive do not exist yet, and the other nine fail. Green after: 14 passed
in 77 s (13 row tests + the reviewer-round `row06b`). Full suite in CI-stub mode
(`env -u PYTHONPATH HOME=<fresh tmp> HERMES_GATEWAY_ROOT=/nonexistent HERMES_VENV_PATH=/nonexistent TMPDIR=/tmp`,
`.venv/bin/python -m pytest tests/ -q`): base 669 passed / 9 skipped, head 683 passed /
9 skipped — the delta is exactly this card's 14 tests. `bash -n` clean; the A19 ordering
pin (`tests/test_license_posture.py`) still holds, and the `--check` branch sits ahead of
the license notice, so a check never prints the twenty licensing lines. The D-2 default
case keeps its write behavior and next-steps text byte-identical; the only default-path
text change is the help/usage banner itself, which row 13 demands. Reviewer-round
additions: resolved homes are normalized once at parse time (`_normalize_home` — trailing
`/`, the tab-completion spelling, and `/.` never fork the resolved-default comparison that
gates D-1's service-skip and D-6's next-steps pointer; rows 5(g)/10 pin this) — and the
row-10 spelling case caught a first-iteration `_normalize_home` infinite loop on `X/.`
(loop condition matched `*/.` but the truncation only stripped a trailing `/`); it showed
as a 420 s install timeout, fixed and re-greened the same session. `--check` gained the
zero-byte-marker drift state (row 6) and always prints the not-installed line
(`plugins/`-exists gate dropped — silence read as "nothing to see"). Two docs sites were
wording-drift corrections: README's `--check` line names the `$HERMES_HOME` fallback, and
the docs-skill marker sentence names roots per install mode instead of always "two roots".
D-8 tracker note: upstream issue #11 covers A21 and A22 together — split or
reference-and-close it when both land, recording there that #11's `--profile` sugar ask is
explicitly declined by D-1.

---

## Finding F1: inbound signature gate (PR #19)

Findings record: `docs/specs/adapter/findings-inbound-signature.md`. Not a card:
this is a defect found while reviewing the ACL design, filed under the repo's
out-of-card rule.

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | A forged source hash never reaches the ACL on the plugin path | `tests/test_inbound_authenticity.py::test_forged_source_hash_is_dropped_before_the_acl`, `::test_forged_message_never_reaches_the_agent`; gate at `plugin/transport.py:1103-1110` before `content_as_string` | PASS | - |
| 2 | The same holds on the bridge path, and the payload is not read | `::test_bridge_drops_unverified_before_reading_the_content` (counts `content_as_string` calls; red with the gate deleted) | PASS | - |
| 3 | An unverifiable source (`SOURCE_UNKNOWN`) fails closed | `::test_unknown_source_identity_is_dropped_too`, `::test_real_packet_from_unknown_identity_is_source_unknown` | PASS | - |
| 4 | The gate is on the library's own packet contract, not our assumption about it | `::test_real_forged_packet_carries_the_victims_hash_and_is_dropped`, `::test_real_packet_signed_by_another_key_is_dropped`, `::test_real_properly_signed_packet_passes` — real `LXMessage.unpack_from_bytes` over bytes built in the pinned format | PASS | - |
| 5 | No inbound route reaches the adapter without passing the gate | All four `lxmf_delivery` call sites converge on one delivery callback (`LXMRouter.py:2287, 2331, 2863`, callback at `:2251`); plugin registers one delivery callback (`transport.py:494`); bridge one (`bridge.py:317`). Re-grep with `grep -n lxmf_delivery` and `grep -n __delivery_callback` after any LXMF bump | PASS | - |
| 6 | The drop is visible to an operator while a flood of *rotating* hashes cannot fill the log, and the flood report counts packets | `tests/test_drop_log.py`: first line immediate; 5,000 distinct hashes → `MAX_LINES_PER_WINDOW` lines with a magnitude pin (`test_rotating_hashes_cannot_exceed_the_line_budget`); the summary counts 5,000 suppressed packets from one source (`test_the_summary_counts_packets_not_source_windows`) and says "at least" when the source map caps (`test_the_summary_says_at_least_when_the_source_map_is_capped`); map bounded at 128. `core/drop_log.py`: ten drop lines plus one summary per window, per inbound path | PASS | - |
| 7 | Docs name the store the keys actually live in and do not overpromise recovery | README "Approvals and pre-execution gating", QUICKSTART Common issues row: `~/.reticulum/storage/known_destinations.db`, the ~7-day path lifetime, and the propagation-only peer case | PASS | - |

Evidence at the review-fixes head, 2026-11-29:
`.venv/bin/python -m pytest tests/test_inbound_authenticity.py tests/test_drop_log.py -q` → 26 passed.
Red-before, recorded by deleting the gate: plugin 8 of 13 red, bridge 2 red (the
first bridge test version stayed green — it is now driven through a wired pool and
counts content reads).

A30 note on this table: row 2's bridge-path evidence
(`test_bridge_drops_unverified_before_reading_the_content`) retired with the package — card A30
deleted the bridge half of `tests/test_inbound_authenticity.py` and archived the code on branch
`archive/hermes-reticulum-bridge` (tag `bridge-archive-v0.3.1`). The plugin-path rows above stand
unchanged; the gate they pin is untouched.

---

## Card A23: embedded transport lifecycle, close the seams PR #20 left

Built on `step/A23-transport-lifecycle` off dev@`acbc6e1`. The card's three library
citations were re-checked against the installed RNS 1.6.1 wheel (the box's `reticulum-env`
venv, `lib/python3.14/site-packages/RNS`) before coding, and all three land
exactly: `Transport.exit_handler` sets `_should_run = False` at `Transport.py:4980`,
`destinations_lock = Lock()` is a plain lock at `Transport.py:288`, and
`Destination.expand_name` joins with `"."` and raises `ValueError` on a dot at
`Destination.py:98-112`. `Reticulum.__init__` calls `Transport.start(self)` unconditionally at
`Reticulum.py:404`, which is the constructor shape the fake now models.

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | A start after an exit handler raises and names the restart remedy, pinned by a test | `tests/test_reticulum_transport.py::TestLifecycle::test_start_after_an_exit_handler_ran_is_refused` — the fake's `exit_handler` mirrors `Transport.py:4980` (`_should_run = False`, nothing re-arms it), then `start()` raises `RuntimeError` matching `restart the gateway` and `is_running` stays `False`. `::test_start_after_an_exit_handler_on_a_started_transport_is_refused` covers the repeat-start case: the adapter is still `_started`, so the gate sits ahead of the idempotent return (`src/hermes_reticulum/plugin/transport.py:590-595`) and ahead of the owner/ready guards, os.makedirs and the ratchet quarantine — a refused start creates nothing. Red before: without the gate the call returns normally (`DID NOT RAISE`) | PASS | - |
| 2 | A shared-instance client's `stop()` deregisters only its own destination, never calls `exit_handler`, and leaves `owner`/`ready` alone | `::TestLifecycle::test_shared_instance_stop_leaves_the_daemon_alone` — `is_connected_to_shared_instance=True` with a foreign destination pre-registered: after `stop()` the foreign one is still there, ours is gone, `exit_calls == 0`, `owner`/`ready` unchanged; the restart re-registers and `start_calls` stays 1. Green at the base as well: the contract already held and nothing exercised it, so this row is the coverage, not a behaviour change. The embedded half of the same invariants is pinned against real RNS in `tests/test_embedded_real_reticulum.py` (`ready`/`_should_run` intact after `stop()`, destination deregistered, reconnect without `KeyError`); the shared-instance half is fake-only because a live `rnsd` is not part of the suite | PASS | - |
| 3 | The fakes carry 1.6.1's shapes: plain lock, dotted `expand_name` that rejects dots, constructor starts the transport | `TestFakeFidelity::test_destinations_lock_is_not_reentrant` (type is `threading.Lock()`, not `RLock`), `::test_expand_name_joins_with_dots` (`lxmf.delivery`, `lxmf.delivery.path`), `::test_expand_name_rejects_a_dot_in_the_app_name`, `::test_expand_name_rejects_a_dot_in_an_aspect` (both `ValueError`, message pinned to `app names` / `aspects`), `::test_reticulum_constructor_starts_the_transport` (the fixture's `Reticulum` constructor calls `Transport.start`, mirroring `Reticulum.py:404`; `owner` is the instance and `ready` is True). The fake also flips `_should_run` in its `exit_handler`, without which row 1's shape is unreachable | PASS | - |
| 4 | The stale-destination warning names the isolated storage path, asserted on the log record | `::TestLifecycle::test_stale_destination_warning_names_the_storage_path` — caplog finds exactly one `Deregistering stale delivery destination` record and asserts its `getMessage()` contains `rebuilt.storage_path`; message at `transport.py:1037-1042`. Red before: the same record carried no path | PASS | - |
| 5 | Nit batch: the fake's `self.hash = self.hash(...)` renamed; QUICKSTART's "(this PR)" replaced with the PR number | Rename done at the fake's `__init__`: `self.hash = _FakeDestination.hash(...)`, the form `Destination.py:204` itself uses (`self.hash = Destination.hash(...)`), so the name no longer reads as self-assignment and the class lookup is explicit. QUICKSTART.md:202 now reads "a build with the owner guard (PR #28)", the PR that carries the fix | PASS | - |
| 6 | Full suite unchanged from the card base except the new tests | Base at `acbc6e1` (the card's 734 was written at `be69bd0`, before A30 deleted the bridge and eleven test files): 509 collected, real-base `1 failed, 506 passed, 2 skipped`, CI-stub `502 passed, 7 skipped`. At this head, rebased onto the A24 merge, real-base is `513 passed, 2 skipped, 3 deselected` with no failures, CI-stub `511 passed, 4 skipped, 3 deselected`, exit 0 both; collected 518 = 509 + 9. The one failure seen before the rebase was the parity drift, which A24's fence now deselects | PASS | - |

Red-before, measured in a throwaway worktree at `acbc6e1` with the head test file and base
`src/`: of the nine new nodes, three fail — the gate, the repeat-start case and the warning
path — and six pass. The five `TestFakeFidelity` cases pass there because they assert the
file's own double, and the shared-instance pin passes because the contract already held; with
the base fakes in place as well, the shape assertions fail too, so row 3's red is the fake's
own shape by construction, which is what that row asks for. Green after: the whole transport
file `103 passed`, and the two full-suite modes as in row 6.

One test is renamed rather than repurposed: `test_embedded_start_without_owner_starts_transport`
became `test_unstarted_transport_is_started`, because no released RNS leaves the daemon
unstarted after `Reticulum.__init__` (0.9.4 through 1.6.1 all call `Transport.start` there),
so the guard is defensive — strict for a future RNS that moves that call. No assertion was
lost; the owner-less shape is built explicitly.

Observed once, not a row: the full CI-stub run hit `subprocess.TimeoutExpired` in
`tests/test_embedded_real_reticulum.py`'s 120-second child, with `OK` in the partial output.
The file passes alone in under a second and is unmodified by this branch. The budget's
headroom against a sub-second child is worth a look and needs its own card; nothing here
explains it, so this card records the observation and not a mechanism.

---

## Card A30: retire the standalone bridge to an archive branch

Archive first, delete second: branch `archive/hermes-reticulum-bridge` and annotated tag
`bridge-archive-v0.3.1` were cut at the last `dev` commit that contained
`src/hermes_reticulum/bridge/` and pushed **before** the removal commit, so the diff proves
present-on-one-side / absent-on-the-other. Nothing left the repository and no history was
rewritten: `dev` (and later `main`) simply stop carrying the package.

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | The package is gone from the PR head | `git ls-tree -r --name-only HEAD -- src/hermes_reticulum/bridge` → no output (exit 0) | PASS | - |
| 2 | Every `hermes_reticulum.bridge` hit under `*.py` is in a file this PR edits | `git grep -n 'hermes_reticulum.bridge' -- '*.py'` → no output (exit 1): the two package docstrings (`src/hermes_reticulum/__init__.py`, `core/__init__.py`) and the `scripts/check_imports.py` allow-list no longer name the package, so there is no hit to waive. The two prose-only carriers the grep cannot see — the `plugins/reticulum/__init__.py` shim docstring and the `scripts/update-adapter.sh` pathspec — were rewritten in the same commit | PASS | - |
| 3 | The console script is a one-sentence shim, and the entry point points at it | `tests/test_cli_shim.py::test_console_script_prints_the_retirement_sentence` runs the same call the console script makes (`from hermes_reticulum.cli import main; sys.exit(main())`) in a subprocess and asserts all five shapes: no args → one line on stderr naming branch and tag, exit 2, empty stdout; `--version` → version line plus the sentence, exit 0, empty stderr; `address`/`run`/`status` → the sentence on stderr, exit 2; `--help` → the sentence plus `Exit code: 2`, exit 2. Same test asserts `pyproject.toml:43` is `hermes-reticulum = "hermes_reticulum.cli:main"`. Red before the pyproject edit: that assertion failed while the five shapes already passed | PASS | - |
| 4 | The release note says an archived unit fails loudly | `CHANGELOG.md`, `## [Unreleased]` → `### Removed`: names the shim's exit behaviour, the archive branch and the tag, and states that `Restart=on-failure` / `StartLimitBurst=5` makes an enabled unit fail five times and hit its start limit instead of stopping cleanly; says `main` takes the change at the release round | PASS | - |
| 5 | Both modes' colour is stated, not assumed, and the counts are recorded | No skip guard was added anywhere in `tests/` (`git diff origin/dev..HEAD -- tests/ \| grep '^+.*importorskip' \| wc -l` → 0). Real-base: `1 failed, 506 passed, 2 skipped` in 101.31s — the failure is `test_tool_emoji.py::TestParityWithInstalledGateway::test_table_has_no_undeclared_extras`, the A24 parity drift this card deliberately keeps. CI-stub: `502 passed, 7 skipped`, exit 0. Collected total **509** = base 765 − 257 (deletions and trims) + 1 shim test; per-file table below | PASS | real-base has the one named red (A24 fences it) |
| 6 | The archive is on the remote and holds the package | `git ls-remote --heads --tags origin` lists `refs/heads/archive/hermes-reticulum-bridge` and `refs/tags/bridge-archive-v0.3.1` (+ its peeled `^{}` commit); `git diff --stat archive/hermes-reticulum-bridge HEAD -- src/hermes_reticulum/bridge` → 14 files, 5,633 deletions; `git show bridge-archive-v0.3.1:src/hermes_reticulum/bridge/bridge.py` → 664 lines; the tag message carries the shallow-clone fetch line verbatim | PASS | - |
| 7 | Six of the seven documents tell the truth | `README.md` (intro, config layer, `--service` note, address line → Sideband/RNode, "The retired standalone bridge" section with the fetch line — no dead links), `QUICKSTART.md` (:3 banner, :58 config layer, address line, quick-verification bullet, next-steps pointer), `install.sh` (service step replaced by a retirement notice — no unit template to require, no `exit 1`; `:284`/`:292` and the next-steps `hermes-reticulum run` line stop printing deleted commands), `start.sh` (exits with the binary's own status and records no PID — measured: fake binary exiting 2 → `exit=2`, no pidfile; long-running fake → PID recorded), `config/env.example` (Tool Emojis section documenting `HERMES_TOOL_EMOJIS` removed), `docs/skills/repo-navigation.md` and `docs/skills/updating-the-adapter.md` (both name the archive branch; the two deleted-path rows and the `:(exclude).../bridge` pathspec are gone) | PASS | `AGENTS.md` landed separately (`2a5d4e6`): the tree map says the package is not in this tree, names the archive branch and tag, and carries the shallow-clone fetch line; `core/` no longer claims `acl.py` serves two architectures or that `tool_emoji` ships for the bridge's tests; the surprise section is reframed as history |
| 8 | `CHANGELOG.md` carries the breaking removal | See row 4 — `### Removed` under `## [Unreleased]`, naming the shim's exit behaviour, branch, tag, and `main`'s later release round | PASS | - |
| 9 | The emoji module's import graph is clean | `git grep -nE '(from\|import) hermes_reticulum\.core\.tool_emoji'` → the only hit is the test's own import (`tests/test_tool_emoji.py:20`); no hit under `src/` outside `core/tool_emoji.py`. `git grep -ln 'tool_emoji'` → module, its test, and prose in `AGENTS.md`, `CHANGELOG.md`, `docs/` and `docs/specs/adapter/{plan,tasks,verification}.md` — every one a path this PR keeps | PASS | - |
| 10 | The two findings docs that quote the retired command are marked | Header line added to `docs/mesh-bridge-findings-2026-08-20.md` and `docs/mesh-bridge-findings-2026-09-18-unanswered-gate-wedges-turn.md` naming branch and tag; `git diff --name-only HEAD -- 'docs/mesh-bridge-findings-*' \| wc -l` → 2, `ls docs/mesh-bridge-findings-* \| wc -l` → 47 (2 edited, 45 byte-identical) | PASS | - |

Collected count per file at the PR head (`pytest tests/ --collect-only -q`), with the base count
where this card changed it:

| File | Collected | Base |
|---|---|---|
| `tests/test_cli_shim.py` | 1 | new (row 3) |
| `tests/test_core.py` | 6 | 30 — kept `TestACL` (4) + `TestVersion` (2) |
| `tests/test_inbound_authenticity.py` | 10 | 13 — dropped the three `_wired_bridge` cases |
| `tests/test_tool_emoji.py` | 12 | 13 — dropped only the `RISKY_TOOLS`/`SAFE_TOOLS` case |
| `tests/test_install_sh.py` | 14 | 14 — row 10 rewritten, not deleted |
| `tests/test_drop_log.py` | 13 | 13 |
| `tests/test_embedded_real_reticulum.py` | 1 | 1 |
| `tests/test_license_posture.py` | 12 | 12 |
| `tests/test_loopback_lxmf.py` | 0 | 0 (module-level guard, unchanged) |
| `tests/test_mesh_tool_events_control_url.py` | 22 | 22 |
| `tests/test_mesh_tool_gate_triage.py` | 25 | 25 |
| `tests/test_mesh_tool_gate_triage_wiring.py` | 13 | 13 |
| `tests/test_pr_babysit.py` | 11 | 11 |
| `tests/test_reticulum_adapter.py` | 104 | 104 |
| `tests/test_reticulum_delivery.py` | 84 | 84 |
| `tests/test_reticulum_identity.py` | 40 | 40 |
| `tests/test_reticulum_registration_env.py` | 30 | 30 |
| `tests/test_reticulum_transport.py` | 94 | 94 |
| `tests/test_security_sweep.py` | 17 | 17 |
| **total** | **509** | **765** |

The eleven deleted files, with their base counts, for the arithmetic: 8 + 10 + 34 + 3 + 10 + 43 +
25 + 14 + 41 + 4 + 37 = 229. 765 − 229 − 24 (`test_core`) − 1 (`test_tool_emoji`) − 3
(`test_inbound_authenticity`) = 508, plus the shim test = 509.

Real-base, verbatim (`TMPDIR=/tmp PYTHONPATH=$HOME/.hermes/hermes-agent/venv/lib/python3.11/site-packages .venv/bin/python -m pytest tests/ -q`):

```
1 failed, 506 passed, 2 skipped in 101.31s (0:01:41)
FAILED tests/test_tool_emoji.py::TestParityWithInstalledGateway::test_table_has_no_undeclared_extras
```

CI-stub, verbatim (`TMPDIR=/tmp env -u PYTHONPATH HOME=<fresh empty dir> HERMES_GATEWAY_ROOT=/nonexistent HERMES_VENV_PATH=/nonexistent .venv/bin/python -m pytest tests/ -q`):

```
502 passed, 7 skipped in 112.66s (0:01:52)
```

The parity drift is the one known red and it is **not** silenced: `tests/test_tool_emoji.py`
keeps twelve of its thirteen tests (D4 narrowed), including
`TestParityWithInstalledGateway`, which skips in stub mode. A24's `ambient` fence is what takes
real-base to zero; this card waits on it rather than deleting the test or widening the table.

Interaction with A24: row 1 of A24 concerns `tests/test_core.py::test_sd_notify_sends_to_socket`,
which left with `test_core`'s bridge tests, so A24's `TMPDIR` story retires here and A24's row 2
loses one red from its accounting.

## Card A24: the default suite is green on any box, and a new test is seen red first

Built on `step/A24-suite-honesty` off `dev@acbc6e1` (2026-12-02). Base measurements below are
at that commit; the card's `aee762d` counts are pre-A30 and are recorded in the card amendment.

| Row | Criterion | Evidence | Result | Notes |
|---|---|---|---|---|
| 1 | `TMPDIR` no longer breaks `test_sd_notify_sends_to_socket` | **RETIRED** — the test left with `test_core`'s bridge tests in A30; `git grep -n 'sd_notify' -- tests/ src/` → no hit, so no UNIX socket is bound in this tree | RETIRED | A30's verification section records the same retirement; row 2 carries the environment claim now |
| 2 | Both modes exit 0 at `TMPDIR=<76 chars>` and at `TMPDIR=/tmp` | `TMPDIR=/tmp PYTHONPATH=$HOME/.hermes/hermes-agent/venv/lib/python3.11/site-packages .venv/bin/python -m pytest tests/ -q` → `504 passed, 2 skipped, 3 deselected`, exit 0; stub `TMPDIR=/tmp env -u PYTHONPATH HOME=<fresh> HERMES_GATEWAY_ROOT=/nonexistent HERMES_VENV_PATH=/nonexistent …` → `502 passed, 4 skipped, 3 deselected`, exit 0. The 76-character run (the path from the card, plus 20 `x`) gives the same two verdicts | PASS | base before the fence was `1 failed, 506 passed, 2 skipped` real-base and `502 passed, 7 skipped` stub |
| 3 | The drift check is fenced, not deleted | Default run selects none of the class; `-m ambient tests/test_tool_emoji.py -q` → `1 failed, 2 passed, 9 deselected` and the failure names the same 15 entries (`browser_*` ×10, `yb_*` ×5) | PASS | the assertion is the unchanged one at `tests/test_tool_emoji.py:246` |
| 4 | Marker is declared and strict | `pytest --collect-only -q` → `506/509 tests collected (3 deselected)`; `pytest -m ambient --collect-only -q` → `3/509 tests collected (506 deselected)`; no `PytestUnknownMarkWarning` (output grepped) | PASS | `--strict-markers` joined `addopts` in the same commit as `markers` |
| 5 | `scripts/red-check.sh` classifies the matrix | `./scripts/red-check.sh --self-test` → parent→exit 0 (RED), fork→exit 1 (GREEN WITHOUT THE FIX), and the same-size pair→exit 0 (RED). Hand probes in fixture repos: tracked-src fix → 0; added-module fix → 0 as a collection error; src reverted and test passes → 1; typo node → 4; node broken at HEAD → 4; a base-side collection error naming an unrelated file → 4, never RED (pytest reports a test-module collection error as exit 2, which is what keeps it out of the rc==1 branch); node that skips at HEAD → 4 `DID NOT RUN (not a pass at HEAD)`; `--base` omitted → 2; `--base` = HEAD → 2; unresolvable → 2; non-ancestor → 2; untracked copy + unrelated tracked `src/` edit in the main tree → 0 (same as clean); docs-only diff → 3; `src/` plus root `README.md` → 5 naming it; ambient node id → runs (exit 1 here because it passes either way); `SIGTERM` mid-run → prints `interrupted - worktree left behind: <path>` and `git worktree list` shows it | PASS | `SIGKILL` prints nothing by design; the header documents removal. The bytecode cache case is pinned by the self-test's same-size pair: the pre-fix helper reported GREEN on 5 of 6 runs of it, the shipped helper 0 of 6 |
| 6 | The rule is in `AGENTS.md` | Under "Rules that are not optional": command, commit-not-branch guidance, commit-the-test-first, `-m ambient` for hand runs with the note that the helper clears the fence itself, the raw-verdict-in-PR-body requirement, the `NOT COVERED` boundary, and the tests/-side edge | PASS | review round 1 found the ambient sentence walking a reader into a usage error and the "all it can revert" phrasing; both fixed in a follow-up commit. The `tests/` exemption is recorded in the card amendment as an agent's call |
| 7 | Counts recorded against the current base | Real-base `504 passed, 2 skipped, 3 deselected`; CI-stub `502 passed, 4 skipped, 3 deselected`; collected 509 unchanged. Card-side arithmetic (`1 failed + 2 passed → 3 deselected`) holds; absolute numbers differ from `aee762d` because A30 removed tests | PASS | no test was added for the helper itself (`--self-test` runs outside pytest) |

## Card A31: Per-profile mesh bring-up — installer prompts and operator docs

> **Superseded in 0.4.0:** `mesh-tool-gate` is opt-in. The A31 evidence rows
> that say both plugins are enabled describe the pre-0.4.0 behavior.

Built on `step/A31-per-profile-mesh-bringup` off `dev@d50ea79` (2026-12-02). Every installer
row ran against a temp `HOME` and passed `--venv <tmp>/venv --no-service`; rows 2-4, 6-7, 12 and 13
drove a real pty through `script -qec`, rows 1 and 5 piped stdin, row 8 is the only
`--check` row. No row touched the live gateway.

Measurements at the branch head:

- collect: `pytest tests/ --collect-only -q` -> `547/550 tests collected (3 deselected)`
  (518 at `d50ea79`; +14 in `tests/test_paths.py`, +18 in `tests/test_install_sh_a31.py`).
- real-base: `PYTHONPATH=$HOME/.hermes/hermes-agent/venv/lib/python3.11/site-packages
  .venv/bin/python -m pytest tests/ -q` -> `545 passed, 2 skipped, 3 deselected`.
- CI-stub: `env -u PYTHONPATH HOME=/tmp/empty-home-a31 HERMES_GATEWAY_ROOT=/nonexistent
  HERMES_VENV_PATH=/nonexistent .venv/bin/python -m pytest tests/ -q` ->
  `543 passed, 4 skipped, 3 deselected`.

The two modes differ by the skipif pair at `tests/test_reticulum_adapter.py:2113-2116`
("runs the gateway's real inline dispatch; CI-stub mode has no real base"): it passes
under real-base and skips under CI-stub, 547 selected either way.
- `python3 scripts/security-sweep.py --untracked` -> `clean: no non-synthetic identity
  material found`, exit 0; the same on the explicit changed paths.

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | Piped install of an empty named home gets today's install, no question, no `.env`, prints the three block lines and the `--enable-mesh --announce-name <name>` command plus the shared-path warning; a second run changes no file content | `tests/test_install_sh_a31.py::test_row01_pipe_does_not_sweep_and_second_run_changes_nothing` -> `1 passed`; observed output carries `RETICULUM_STORAGE_PATH=<home>/.reticulum-gateway/storage`, `RETICULUM_DISPLAY_NAME=`, `# HERMES_RETICULUM_ALLOWED_USERS=`, `resolves the shared default storage`, and `--enable-mesh --announce-name <name>`; second run's `snapshot(target)` is byte-identical; a piped install on a copied home naming a keyless sibling's own path prints the rotation notice and no block | PASS |  |
| 2 | Plain pty install, answer "all": the question offers p2 only; p2 gets directory, block, both enabled entries, no disabled entry, typed name; p3/p4 byte-identical and p4 gains no directory; summary separates root+p3 from p4 | `tests/test_install_sh_a31.py::test_row02_sweep_all_offers_only_p2_and_leaves_p3_p4_alone` -> `1 passed`; the question block contains only p2; `summary` has `already set up: <root> <p3>` and `disabled (not enabled): <p4>`; p3/p4 config+`.env` snapshots equal | PASS |  |
| 3 | "choose each": question lists p2 then p5; p2 answered no, p5 yes; p2 has no dir/block/entries; p5 repaired with marker, block, entries and name; p3/p4 untouched; p2 named declined | `tests/test_install_sh_a31.py::test_row03_choose_each_declines_p2_repairs_p5` -> `1 passed`; question order p2 < p5; `p5/plugins/reticulum/venv_path.txt` exists; `declined: <p2>` in the summary; p4 still has no plugin directory | PASS |  |
| 4 | A copied env path and a config-key path both name another home's directory: rotation notice names both homes and the keeper, rotate-fresh instruction prints (new identity, new name, old address dead), nothing changes; the config-key case names `platforms.reticulum.storage_path` and writes no ignored `.env` value | `tests/test_install_sh_a31.py::test_row04_collisions_print_rotate_fresh_and_write_nothing` -> `1 passed`; two `identity collision:` lines, `FRESH identity`, `old address is dead`, `The shared identity stays with <root>`, `platforms.reticulum.storage_path`; p6 `.env` and p7 `config.yaml` byte-identical; no plugin dirs created | PASS |  |
| 5 | `--enable-mesh --announce-name MeshProfile` piped on a disabled home with no directory: own path, name, both enabled entries, neither name in `plugins.disabled`, `hermes plugins list` reports reticulum enabled; a second run reports already set up and writes nothing | `tests/test_install_sh_a31.py::test_row05_enable_mesh_enables_a_disabled_home_and_is_idempotent` -> `1 passed`; manual run of the same fixture: `hermes plugins list` line `| reticulum | enabled | 0.3.1 | ... | user |`; second run prints `already set up` and the target snapshot is byte-identical | PASS |  |
| 6 | `--enable-mesh` with `--check`, `--global`, without `--announce-name`, and `--announce-name` without `--enable-mesh` each exits nonzero naming the conflict and writes nothing; an explicit path naming another home's directory exits nonzero with rotate-fresh | `tests/test_install_sh_a31.py::test_row06_mode_conflicts_refuse_by_name_and_write_nothing` -> `1 passed`; messages name `--check`, `--global`, `--announce-name`, `--enable-mesh`; the collision case prints `FRESH identity` / `old address is dead` and leaves `.env` unchanged; an out-of-root home whose `.env` inherits the default home's path gets the same refusal, target snapshot unchanged | PASS |  |
| 7 | A blank announce name re-asks, the directory and both entries already landed, only the `.env` block waits; a typed name is written verbatim; an existing name is shown and its value byte-identical; "Hermes for Reticulum" appears in `install.sh` only in the banner | `tests/test_install_sh_a31.py::test_row07_blank_name_reasks_and_existing_name_is_kept` -> `1 passed`; `out.count("A name is required") == 1`; p2 env `RETICULUM_DISPLAY_NAME=Typed Name`; p8 `.env` byte-identical and the output shows `Announce name for <p8>: Already Named (existing, kept)` with no re-ask; `install.sh` count of `Hermes for Reticulum` = 2 | PASS |  |
| 8 | `--check` prints `<home>: <resolved path> [enabled|not enabled]` for every installed home and for an enabled-but-not-installed home (exit 0 informational), and says where two homes resolve one path | `tests/test_install_sh_a31.py::test_row08_check_prints_path_and_enabled_state_for_every_home` -> `1 passed`; regex `\[(enabled|not enabled)\]` matches root, p3, p4, p6 and p7; p7 (installed, marker sound, `plugins.enabled: []`) reads `[not enabled]`; `shared storage path:` printed once for the pair; scanned tree snapshot unchanged; exit 0 with p4 enabled-but-not-installed | PASS |  |
| 9 | README and QUICKSTART carry the "More than one profile on one machine" section; the worked example uses placeholders only; QUICKSTART's second-profile remedy greps for offer-and-accept wording; README's `--check` sentence carries row 8's line format | `tests/test_install_sh_a31.py::test_row09_two_profile_docs_and_offer_wording` -> `1 passed`; README contains `<home>: <resolved storage path> [enabled|not enabled]`; QUICKSTART's Common issues section contains `offers` and `writes it when you accept`; no 32-hex literal in the new two-profile section | PASS |  |
| 10 | `resolve_storage_path(<home>)` and the transport's own chain agree in-process under a monkeypatched `HERMES_HOME`, and the installer writes the same value | Resolver contract is green (`tests/test_paths.py` -> `14 passed`, including the bare `python3 -S` import and every order step). The comparison itself cannot run: `src/hermes_reticulum/plugin/transport.py` still resolves the literal `~/.hermes/.reticulum-gateway/storage` at its chain (A17 owns the call). | BLOCKED | A17 must make the adapter consult the home. No test was written to fake agreement; the row stays RED. |
| 11 | `python3 scripts/security-sweep.py --untracked` clean, and the skill-doc pointer added | `python3 scripts/security-sweep.py --untracked` -> `clean: no non-synthetic identity material found`, exit 0; explicit changed paths the same; `tests/test_install_sh_a31.py::test_row11_security_sweep_clean_and_installer_has_no_literal_home` -> `1 passed`; `docs/skills/updating-the-adapter.md` contains the "A second profile on the same box" pointer to QUICKSTART's checklist | PASS |  |
| 12 | A named, enabled, sound home with no storage key in `config.yaml` or `.env` is offered its own path; the default home is never offered; legacy and config-key homes are not offered; an empty `.env` assignment is repaired, not duplicated | `tests/test_install_sh_a31.py::test_row12_named_enabled_home_without_a_key_is_offered_its_path` -> `1 passed`; p8 listed `[enabled, no own storage path]`, `.env` gains `RETICULUM_STORAGE_PATH=<p8>/.reticulum-gateway/storage`, name byte-identical; `p_empty` (`RETICULUM_STORAGE_PATH=`) gains one canonical assignment, second sweep reports both already set up; `test_row12_empty_spellings_are_repaired` parametrised over bare, double-quoted, single-quoted, `export`ed, legacy and inline-comment spells each to one canonical line and a second sweep with no offer; legacy-only and config-key homes absent from the offered block and byte-identical; a declined keyless home byte-identical and repaired on the next sweep; `--enable-mesh` on a quoted-empty home repairs it; both the sweep and `--enable-mesh` print the rotate-fresh notice and name the default home as keeper | PASS |  |
| 13 | An existing but empty named home as a TTY target is not installed before the sweep; declining leaves it byte-identical, accepting installs it | `tests/test_install_sh_a31.py::test_row01b_tty_target_is_installed_only_if_accepted` -> `1 passed`; declined p1 snapshot byte-identical, no `plugins/reticulum/`, no `config.yaml`; the same fixture answered all gets the plugin directory, both enabled entries, `approvals.timeout: 900` and the typed name | PASS |  |

Red-first for the resolver. The helper was run while the branch carried only `src/` and
`tests/` (commit `b048ad8`), so it was applicable and RED; on the final head it refuses
with `NOT COVERED` because the card also edits docs. The primitive was then run by hand
in a throwaway worktree at the final head (`git rm -rq --ignore-unmatch -- src;
git checkout d50ea79 -- src`), with the same result: the node cannot import the module.

```
$ scripts/red-check.sh tests/test_paths.py::test_config_key_wins_over_both_env_keys --base d50ea79
RED: collection error names tests/test_paths.py with src/ at d50ea79
exit=0

$ scripts/red-check.sh tests/test_paths.py::test_bare_interpreter_runs_the_resolver --base d50ea79
RED: collection error names tests/test_paths.py with src/ at d50ea79
exit=0

$ scripts/red-check.sh tests/test_paths.py::test_config_key_wins_over_both_env_keys --base d50ea79   # final head
NOT COVERED: this diff changes paths red-check never reverts: ... install.sh ...
exit=5

$ # hand primitive in a throwaway worktree at the final head, src/ reverted to d50ea79
$ python -m pytest tests/test_paths.py::test_config_key_wins_over_both_env_keys -q -o addopts=
E   ImportError: cannot import name 'paths' from 'hermes_reticulum.core'
ERROR tests/test_paths.py
1 error in 0.03s   (pytest exit 4; the node is red without src/hermes_reticulum/core/paths.py)
```

## Card A32: No display name, no announce

Built on `step/A32-no-display-name-no-announce` off `dev@7f896e0` (2026-12-03).

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | An unnamed transport registers the destination, makes no `announce()` call, starts no timer, logs no announce lines, and logs one WARNING naming the setting and the storage path | `tests/test_reticulum_transport.py::TestNoDisplayName::test_start_without_name_registers_but_announces_nothing` -> `1 passed`; `destination is not None`, `announce_count == 0`, `_announce_timer is None`; the WARNING matches `RETICULUM_DISPLAY_NAME`, `display_name` and `t.storage_path`; caplog captured at INFO and neither `Announced delivery identity` nor `Periodic re-announce` is in `caplog.text` | PASS |  |
| 2 | A named transport announces exactly once with that name and arms a timer at the configured interval | `tests/test_reticulum_transport.py::TestNoDisplayName::test_name_from_env_announces_once_and_arms_the_timer` -> `1 passed`; `announce_count == 1`, `announced_display_name == "MeshGateway"`, `_announce_timer is not None`, `_announce_timer.is_alive()`, `_announce_timer_interval == 60.0` (default 60 min) | PASS |  |
| 3 | A named transport with interval 0 announces once and starts no timer | `tests/test_reticulum_transport.py::TestAnnounceOnStart::test_interval_zero_disables_periodic_timer` -> `1 passed`; `announce_count == 1`, `_announce_timer is None` | PASS |  |
| 4 | `set_display_name("MeshGateway")` on a started unnamed transport announces immediately and starts the timer | `tests/test_reticulum_transport.py::TestNoDisplayName::test_runtime_name_on_a_silent_node_announces_and_arms_the_timer` -> `1 passed`; starts with `_announce_timer is None`; after the rename `destination.announce_count == 1`, `announced_display_name == "MeshGateway"`, `_announce_timer is not None`, `_announce_timer.is_alive()`, `_announce_timer_interval == 60.0` | PASS |  |
| 5 | `set_display_name("MeshGateway2")` on a named interval-0 transport announces once and installs no timer | `tests/test_reticulum_transport.py::TestNoDisplayName::test_runtime_name_with_interval_zero_announces_once_no_timer` -> `1 passed`; count moves 1 -> 2, `_announce_timer is None` before and after | PASS |  |
| 6 | Clearing a name empties both attributes, stops the timer, makes no announce, and a later explicit announce carries no name | `tests/test_reticulum_transport.py::TestDisplayName::test_clearing_display_name_stops_timer_and_announces_nothing` -> `1 passed`; `transport.display_name == ""`, `destination.display_name == ""`, `_announce_timer is None`, `announce_count` unchanged by the clear, and `destination.announce()` then records `announced_display_name == ""` | PASS |  |
| 7 | A whitespace-only name trims to empty and behaves as row 1 | `tests/test_reticulum_transport.py::TestNoDisplayName::test_whitespace_only_name_is_empty_and_silent` -> `1 passed`; `transport.display_name == ""`, `announce_count == 0`, `_announce_timer is None`, WARNING present | PASS |  |
| 8 | The package-name literal leaves the plugin and the example env file | `git grep -n '"Hermes for Reticulum"' -- src/hermes_reticulum/plugin config/env.example` -> no output, exit 1 (no hits); the literal remains only in module docstrings, `install.sh`, the README and the env example's header comment | PASS |  |
| 9 | The spec edits land, the named tests pass, both suite modes are green, and each changed-behavior test is seen red at the base | `docs/specs/adapter/spec.md` §12 no longer has a default-name fallback; `docs/specs/adapter/a17-spec.md` §3 derives no default and cites `registration.py:133-144`; the A17 D11 note says A32 retires the runtime default. Real-base: `552 passed, 2 skipped, 3 deselected` (base `545 / 2 / 3`); CI-stub: `550 passed, 4 skipped, 3 deselected` (base `543 / 4 / 3`). Raw red-check verdicts below. Rows 2 and 5 pin pre-card behavior; at `a9fbf38` those tests passed at the base because the `_announce_timer_interval` assertion did not exist yet, and at this head they fail at the base with that assertion. The eight nodes in the block are the red-first evidence at `a9fbf38`; every node whose expectation includes the new seam is red at `7f896e0` | PASS |  |
| 10 | CHANGELOG carries the silent-node upgrade note, and README/QUICKSTART/repo-navigation stop promising a registration or an announce | `CHANGELOG.md` Unreleased "Changed" has the silent-node entry, including the no-final-announce upgrade note; `README.md:72` and `:146`, `QUICKSTART.md:184/:187/:193` and `docs/skills/repo-navigation.md:60-62` say the name is required for env-only enablement and required to be discoverable; `QUICKSTART.md:85-86` now qualifies env-only and says a `plugins.enabled` home registers silently; `install.sh:1447-1448` says the unnamed home runs silent; the two A31 restatements at `tasks.md:1133-1134` and `:1300-1301` carry the A32 retirement note; `git grep -n "never registers" README.md QUICKSTART.md docs/skills/repo-navigation.md` -> no output, exit 1 | PASS |  |

Red-first. The code and tests were committed together as `a9fbf38` before the docs, so the
helper could see the fix; every verdict below ran at that head with `src/` reverted to the
branch point.

```
# at a9fbf38 (code+tests; the final head also touches docs/config, which the helper refuses)
$ scripts/red-check.sh tests/test_reticulum_transport.py::TestNoDisplayName::test_start_without_name_registers_but_announces_nothing --base 7f896e0
RED: the test fails with src/ at 7f896e0
$ scripts/red-check.sh tests/test_reticulum_transport.py::TestNoDisplayName::test_whitespace_only_name_is_empty_and_silent --base 7f896e0
RED: the test fails with src/ at 7f896e0
$ scripts/red-check.sh tests/test_reticulum_transport.py::TestNoDisplayName::test_runtime_name_on_a_silent_node_announces_and_arms_the_timer --base 7f896e0
RED: the test fails with src/ at 7f896e0
$ scripts/red-check.sh tests/test_reticulum_transport.py::TestDisplayName::test_clearing_display_name_stops_timer_and_announces_nothing --base 7f896e0
RED: the test fails with src/ at 7f896e0
$ scripts/red-check.sh tests/test_reticulum_transport.py::TestConstruction::test_default_interval_is_60 --base 7f896e0
RED: the test fails with src/ at 7f896e0
$ scripts/red-check.sh tests/test_reticulum_transport.py::TestNamedArgumentChain::test_display_name_chain_env_beats_extra_beats_kwarg --base 7f896e0
RED: the test fails with src/ at 7f896e0
$ scripts/red-check.sh tests/test_reticulum_adapter.py::TestAdapterConfigValidation::test_no_display_name_keeps_the_adapter_name_empty --base 7f896e0
RED: the test fails with src/ at 7f896e0
$ scripts/red-check.sh tests/test_reticulum_adapter.py::TestAdapterConfigValidation::test_connect_log_names_the_silent_node --base 7f896e0
RED: the test fails with src/ at 7f896e0
```

## Card A33: the embedded-transport scenario child outlives a killed pytest run

Built on `step/A33-embedded-child-orphans`, rebased onto `dev@53507c8` (A32) on
2026-12-03. Operator ruling: the parent-pid watchdog plus the child deadline, no
PDEATHSIG; the child installs its own SIGTERM/SIGINT handlers; the child
deletes its temp tree.

| # | Acceptance criterion | Evidence | Result | Gap |
|---|---|---|---|---|
| 1 | The ordinary scenario still exits 0 and prints `OK`; the new tests inherit the module's RNS/LXMF skips; the PR names the passed and skipped counts per mode | `tests/test_embedded_real_reticulum.py` -> `11 passed in 37.05s`; `test_embedded_reconnect_survives_and_sweeps_stale_registration` still asserts `returncode == 0` and `OK`; the module's `pytest.importorskip("RNS")` / `("LXMF")` make a box without the stack a module skip; suite counts below | PASS |  |
| 2 | Frozen base and fixed scenario, both with the default 110 s deadline and the same stall hook; parent SIGKILLed before the temp tree and after ready; base survives past the window, fixed exits nonzero within 10 s with a parent-death cause, not the deadline; `/proc` matcher proves a non-empty candidate set first; base then SIGKILLed and gone | `test_fixed_child_exits_when_its_parent_is_killed[preimport]` and `[ready]` -> `2 passed`, cause `parent-death`, no `deadline`; `test_base_child_survives_a_killed_parent[preimport]` and `[ready]` -> `2 passed`, base still alive after the 10 s window, then SIGKILLed and `_wait_gone` true; `_scenario_pids` scans `/proc/<pid>/cmdline` (falling back to `ps -ww -eo args=`) and each test asserts the first candidate set is non-empty | PASS |  |
| 3 | RNS guard set, teardown stand-in blocked; SIGTERM; fixed exits nonzero within 2 s; base survives; healthy-SIGTERM smoke guard | `test_sigterm_with_rns_guard_set_exits_the_fixed_child` -> exit 4, cause `sigterm`, teardown marker absent; `test_base_child_survives_sigterm_with_the_rns_guard_set` -> base alive after 1.5 s, marker absent; `test_healthy_fixed_child_still_exits_on_sigterm` -> smoke guard passes | PASS |  |
| 4 | Deadline 2 s before the first RNS import and again after it; each exits nonzero before the 120 s parent timeout; the pre-import wedge proves the clock starts before the import | `test_deadline_fires_before_a_wedged_child_can_outlive_it[preimport-False]` and `[ready-True]` -> `2 passed`; cause `deadline`, elapsed under 10 s; the post-import arm's ready file exists, so it got past `Reticulum()` before the clock expired | PASS |  |
| 5 | Cleanup on success, watchdog, deadline, SIGTERM and the assertion/traceback route; no `hermes-embedded-*` directory left under the private `TMPDIR` | `_assert_clean` runs in the ordinary success test, both fixed kill points, both deadline arms, both SIGTERM tests and `test_cleanup_runs_on_the_assertion_failure_route`; `_embedded_dirs` finds none in any arm | PASS |  |
| 6 | The frozen base is the mechanism-absent control; `scripts/red-check.sh` is not used; the PR records base survival, the fixed cause and the pytest node | `BASE_SCENARIO` is a trimmed pre-A33 copy with only the test hooks added; the base arms above survive while the fixed arms exit with `parent-death`; no `src/` path changes, so the helper's revert-src-only mode cannot see this fix; the PR body names the nodes and both observations | PASS |  |
| 7 | Both suite modes are green at the head with the base counts plus the new tests | Real-base `562 passed, 2 skipped, 3 deselected` in 373.90 s (base `552 / 2 / 3`); CI-stub `560 passed, 4 skipped, 3 deselected` in 365.14 s (base `550 / 4 / 3`); the module contributes 10 new tests and keeps the existing one | PASS |  |

## Card A15: the real-base harness double-loads `gateway.platforms.event`

Built on `step/A15-event-single-load` off `origin/dev` at `e4264a1` (2026-12-20).
No shipping-code change: `conftest.py` and `tests/test_reticulum_adapter.py` only;
this section is the doc change.

Live-source check (2026-12-20): every symbol and line cited by the card was
re-read against the live gateway tree at `~/.hermes/hermes-agent/gateway/`
(`base.py` is 4,571 lines; also read `event.py`, `helpers.py`, `config.py`,
`session_ingress.py`, `session_producer_lifecycle.py`, `relay/adapter.py`,
`run_turn.py`, `platforms/base_media_flags.py`). No line moved: the card's
citations point at the dead comparison/guard lines in the live files, and the
line numbers recorded below are the live ones.

| # | Acceptance criterion (from tasks.md) | Evidence (command / test id / file:line) | Result | Gap |
|---|---|---|---|---|
| 1 | Real-base mode finishes with the four identities pinned — `base.MessageEvent is event.MessageEvent`, `base.MessageType is event.MessageType`, `base.ProcessingOutcome is event.ProcessingOutcome`, `base.Platform is config.Platform` (against the `sys.modules` objects, not a count) — and a real-base-only pytest node pins the same | `conftest.py:94-102` `_load` returns `sys.modules[name]` when present; `conftest.py:136-149` loads `gateway.platforms.event` then `gateway.config` once before `gateway.platforms.base`; `conftest.py:153-158` asserts the four identities against `sys.modules["gateway.platforms.event"]` / `sys.modules["gateway.config"]`. Stub branch (`conftest.py:160+`) untouched. Node: `tests/test_reticulum_adapter.py::test_a15_real_base_identity_pins_share_one_module_per_name` (`:2774-2794`, skipif `_GATEWAY_BASE_IS_STUB`) -> `1 passed in 0.07s` real-base; real-base suite `597 passed, 2 skipped, 3 deselected` vs base `596 / 2 / 3`; CI-stub suite `594 passed, 5 skipped, 3 deselected` vs base `594 / 4 / 3` (the new node skips, hence +1 skip, same passes) | PASS | - |
| 2 | The dead comparisons are re-audited against the current gateway source; `verification.md` records, for each listed site (symbol + line), that no test covers or asserts the dead behaviour today (naming guards reached incidentally through a live generic path) and that no existing verification row's premise leaned on it; uncovered branches are a gap table (regression tests not required in this build) | Bounded audit and gap table below; live-source lines re-read as stated above; no drift | PASS | gap table below; regression tests for the dead branches are recorded as gaps per D4, not written here |
| 3 | Red-first substitute (A24): the committed real-base-only identity node in a throwaway copy with `conftest.py` restored from the base commit fails with `base.MessageType is event.MessageType` False; at head it passes; `scripts/red-check.sh` reports NOT APPLICABLE; raw before/after output in `verification.md` (and the PR body) | Raw node output and red-check line below; scratch arm `1 failed in 0.12s` (exit 1), head arm `1 passed in 0.07s` (exit 0); `scripts/red-check.sh ... --base e4264a1` -> `NOT APPLICABLE: e4264a1..d492382 changes no path under src/`, exit 3 | PASS | red-check.sh has no `src/` path to revert; the scratch hand-run is the A24 substitute |

### Bounded audit of the dead branches (row 2)

No test covers or ASSERTS any of the dead behaviour below. The only
`ProcessingOutcome` references in `tests/` are A15's class-identity pins
(`tests/test_reticulum_adapter.py:2777`, `:2793`, comment and assertion), which
never run the lookup; the adapter imports
`MessageEvent, MessageType` only (`src/hermes_reticulum/plugin/adapter.py:44`) and
mints only `MessageType.TEXT` (`adapter.py:671-677`), so adapter-built events
never enter the PHOTO/VOICE branches in the first place. Two guards are
nevertheless reached incidentally through a live generic path, so "no test
executes it" would be the wrong statement: `coerce_plaintext_gateway_command`
is called from `handle_message` at `base.py:3798-3799`, and
`sender_may_see_activity` is called from `_run_processing_hook` at
`base.py:3325` (also from `typing_refresh_wanted` at `helpers.py:303`). What is
absent is an assertion on the dead comparison or guard outcome. No existing
verification row's premise leaned on any of them: the only mention in this file
is `verification.md:227-229`, which records the queue-mode debounce as known
residue for card A14, not as evidence; A12's real-base evidence rests on the
inline bypass/clarify dispatch that returns at `base.py:3861-3892`, before the
photo/queue/merge/auto-TTS comparisons at `:3928`, `:3933`, `:3941-3942`, and
`coerce_plaintext_gateway_command` is a no-op for `/model`, `/approve`, `yes` in
both the broken and the fixed harness (card D3 note).

| Site (live symbol + line) | Dead branch in the broken harness | Tests / existing verification premise |
|---|---|---|
| `coerce_plaintext_gateway_command` — def `base.py:1509`, comparison `base.py:1514` (`event.message_type != MessageType.TEXT`) | An adapter-built event carries the second module's `MessageType.TEXT`; the comparison against base's enum is True, so the function returns before the DM plaintext restart phrases are rewritten (the `/restart` coercion never happens for adapter events) | No test references `coerce_plaintext_gateway_command` or asserts the rewrite. The guard's call at `base.py:3798-3799` is reached incidentally via `handle_message` (real-base A12 tests drive it), but nothing asserts its result; no verification row's premise leans on the coercion |
| `merge_pending_message_event` — def `base.py:1647`, comparisons `base.py:1655-1680` (`MessageType.PHOTO`/`TEXT` checks, `both_photo`, `both_text`) | For adapter-built text-only events (`adapter.py:671-677` mints no `media_urls`) the photo/text equality checks are false for a second-module event, so the merge branches (including `merge_text`) are skipped and the new event replaces the pending slot. `incoming_has_media = bool(event.media_urls)` (`base.py:1658`) and the media branch at `:1666` are not enum-gated — a second-module event carrying media still takes that branch | No test references `merge_pending_message_event` or exercises pending-slot merging; no verification row's premise leans on it |
| `on_processing_complete` `ProcessingOutcome` lookup — def `base.py:3301`, lookup `base.py:3317-3318` | Base's dict keys are the first module's enum members; foreign members minted after conftest at `gateway/session_ingress.py:8` and `gateway/session_producer_lifecycle.py:23` (walked into the hook from `session_producer_lifecycle.py:76`) fail the lookup and add no reaction. Reverse case: overrides importing `ProcessingOutcome` from event (`gateway/relay/adapter.py:27`, comparisons `:2132-2134`) see base-minted outcomes and never match; `gateway/run_turn.py:27` imports from base, safe for base's own hook calls (`:1694`, `:1697`) only | No test references `on_processing_complete`; the only `ProcessingOutcome` references in `tests/` are A15's class-identity pins (`tests/test_reticulum_adapter.py:2777`, `:2793`), which do not run the lookup; the adapter does not override the hook or set reaction emoji; no verification row's premise leans on it |
| `_is_queue_text_debounce_candidate` — def `base.py:3581`, comparison `base.py:3585` (`event.message_type == MessageType.TEXT`) | A second-module `TEXT` event fails equality, so the method returns `False` and queue-mode busy-text debounce is never selected | No test references the method or configures queue mode; `verification.md:227-229` notes the queue-mode path as known residue for A14, not as a premise |
| `_pending_takes_text` — def `base.py:3596`, comparison `base.py:3600` (`pending.message_type == MessageType.TEXT`) | A second-module pending event loses its `TEXT` acceptance (only `media_urls` keeps it True), so debounced text is not merged into a text slot | No test references the method; part of the same unexercised queue-mode path recorded as A14 residue, not a premise |
| Photo branch — `base.py:3928` (`if event.message_type == MessageType.PHOTO:`) | A second-module `PHOTO` event never equals base's `MessageType.PHOTO`, so a busy-session photo follow-up skips the photo queue branch and falls through to debounce/merge | No test builds a photo event; the adapter mints only `MessageType.TEXT` (`adapter.py:673`); no verification row's premise leans on it |
| `merge_text=` — `base.py:3942` (`merge_text=event.message_type == MessageType.TEXT`) | A second-module non-photo follow-up passes `merge_text=False`, so the pending slot is replaced instead of having the follow-up text appended | No test references `merge_text` or asserts a merged follow-up; no verification row's premise leans on it |
| `_wants_auto_tts` — def `base.py:3961`, comparison `base.py:3967` (`event.message_type == MessageType.VOICE`) | A second-module `VOICE` event never equals base's `MessageType.VOICE`, so auto-TTS is always False for adapter events | No test references `_wants_auto_tts` or voice auto-TTS; no verification row's premise leans on it |
| `sender_may_see_activity` — def `helpers.py:306`, guard `helpers.py:316` (`if not isinstance(event, MessageEvent)`) | `helpers` holds the first module's `MessageEvent`; an adapter event from the second module fails `isinstance` and returns True at `:317`, skipping the runner authorization probe and `_activity_authorized` cache for adapter events | No test references `sender_may_see_activity` or asserts typing/reaction authorization. The guard is reached incidentally via `_run_processing_hook` at `base.py:3325` (and `typing_refresh_wanted` at `helpers.py:303`); nothing asserts its verdict; no verification row's premise leans on it |

### Gap table (D4)

Each uncovered dead branch and where its regression test / follow-up lives.
No regression test for these branches is required in A15; the identity node is
this card's regression test. No new findings doc or card was created in this
build (scope fence: only `conftest.py`, `tests/`, and this section).

| Uncovered dead branch | Follow-up card / findings-note path |
|---|---|
| `coerce_plaintext_gateway_command` (`base.py:1514`) | Follow-up card (unfiled; propose a real-base pin that an adapter-built DM event coercing `restart gateway` becomes `/restart`); gap recorded in `docs/specs/adapter/verification.md` § Card A15 (this table) |
| `merge_pending_message_event` photo/text merge (`base.py:1655-1680`) | Follow-up card (unfiled; propose busy-session pending-slot merge regressions); gap recorded in `docs/specs/adapter/verification.md` § Card A15 (this table) |
| `on_processing_complete` `ProcessingOutcome` lookup and cross-producer outcomes (`base.py:3317-3318`; producers `session_ingress.py:8`, `session_producer_lifecycle.py:23`/`:76`, `relay/adapter.py:27`/`:2132-2134`) | Follow-up card (unfiled; propose cross-producer outcome/reaction identity regressions); gap recorded in `docs/specs/adapter/verification.md` § Card A15 (this table) |
| `_is_queue_text_debounce_candidate` (`base.py:3585`) | Card A14 (existing open card: queue-mode busy-text residue); gap recorded in `docs/specs/adapter/verification.md` § Card A15 (this table) |
| `_pending_takes_text` (`base.py:3600`) | Card A14 (same queue-mode busy-text path); gap recorded in `docs/specs/adapter/verification.md` § Card A15 (this table) |
| Photo follow-up queue branch (`base.py:3928`) | Follow-up card (unfiled; adapter mints only `TEXT` at `adapter.py:673` today — pin when inbound media lands); gap recorded in `docs/specs/adapter/verification.md` § Card A15 (this table) |
| `merge_text=` follow-up merge (`base.py:3942`) | Follow-up card (unfiled; propose busy-session text follow-up merge regression); gap recorded in `docs/specs/adapter/verification.md` § Card A15 (this table) |
| `_wants_auto_tts` voice branch (`base.py:3967`) | Follow-up card (unfiled; propose voice auto-TTS regression when voice input/auto-TTS is in scope); gap recorded in `docs/specs/adapter/verification.md` § Card A15 (this table) |
| `helpers.py:316` `sender_may_see_activity` authz guard | Follow-up card (unfiled; propose typing/reaction authorization suppression regression for adapter events); gap recorded in `docs/specs/adapter/verification.md` § Card A15 (this table) |

### Red-first substitute (A24), raw node output

Scratch copy of the head tree at the code+tests commit `d492382`
(`git archive HEAD | tar -x -C <scratch>`) with only `conftest.py` restored from
`e4264a1` (`git show e4264a1:conftest.py > <scratch>/conftest.py`). Both arms run
the committed node in real-base mode with the same recipe
(`PYTHONPATH=$GWPATH $PY -m pytest tests/test_reticulum_adapter.py::test_a15_real_base_identity_pins_share_one_module_per_name -q`).
The full `-q` output is pasted below with the two absolute prefixes redacted
per the PII rules — `<pytest-venv>` for the venv that ran pytest and
`<gateway-root>` for the Hermes gateway checkout; pytest's source-context
lines, assertion, warning, summary and timing are verbatim.

Before — `conftest.py` from `e4264a1` (exit 1):

```
<pytest-venv>/lib/python3.14/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
F                                                                        [100%]
=================================== FAILURES ===================================
__________ test_a15_real_base_identity_pins_share_one_module_per_name __________

    @pytest.mark.skipif(
        _GATEWAY_BASE_IS_STUB,
        reason="identity pins need the real gateway modules; CI-stub mode has no real event/config",
    )
    def test_a15_real_base_identity_pins_share_one_module_per_name():
        base = sys.modules["gateway.platforms.base"]
        event = sys.modules["gateway.platforms.event"]
        config = sys.modules["gateway.config"]
>       assert base.MessageType is event.MessageType
E       AssertionError: assert <enum 'MessageType'> is <enum 'MessageType'>
E        +  where <enum 'MessageType'> = <module 'gateway.platforms.base' from '<gateway-root>/gateway/platforms/base.py'>.MessageType
E        +  and   <enum 'MessageType'> = <module 'gateway.platforms.event' from '<gateway-root>/gateway/platforms/event.py'>.MessageType

tests/test_reticulum_adapter.py:2791: AssertionError
=========================== short test summary info ============================
FAILED tests/test_reticulum_adapter.py::test_a15_real_base_identity_pins_share_one_module_per_name
1 failed in 0.12s
```

After — head `conftest.py` from `d492382` (exit 0):

```
<pytest-venv>/lib/python3.14/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
.                                                                        [100%]
1 passed in 0.07s
```

`scripts/red-check.sh` at the same commit (exit 3):

```
$ PYTHON=$PY PYTHONPATH=$GWPATH scripts/red-check.sh tests/test_reticulum_adapter.py::test_a15_real_base_identity_pins_share_one_module_per_name --base e4264a1
NOT APPLICABLE: e4264a1..d492382 changes no path under src/
```

(The docs commit for this section adds no `src/` path, so the verdict is
unchanged at the final head.)

### Suite modes at the head

The code+tests tree is byte-identical at `d492382`, `757c1d9` and the final
head (the later commits are docs-only). The runs below were made on that tree
before the docs commits, and an independent re-run at `757c1d9` reproduced the
same counts and exits.

Real-base (`PYTHONPATH=$GWPATH $PY -m pytest tests/ -q`, exit 0), verbatim:

```
597 passed, 2 skipped, 3 deselected in 394.39s (0:06:34)
```

Independent re-run at `757c1d9`, verbatim:

```
597 passed, 2 skipped, 3 deselected in 415.38s (0:06:55)
```

CI-stub (`env -u PYTHONPATH HOME=<fresh empty dir> HERMES_GATEWAY_ROOT=/nonexistent HERMES_VENV_PATH=/nonexistent $PY -m pytest tests/ -q`, exit 0), verbatim:

```
594 passed, 5 skipped, 3 deselected in 399.98s (0:06:39)
```

Independent re-run at `757c1d9`, verbatim:

```
594 passed, 5 skipped, 3 deselected in 416.59s (0:06:56)
```

Collected: `599/602 tests collected (3 deselected)` — base 601 plus the one new
node; compared with base `596 / 2 / 3` real-base and `594 / 4 / 3` CI-stub, the
new node passes in real-base and skips in CI-stub (+1 skip, passes unchanged).

## Card A17: one mesh identity per profile

Built on `step/A17-identity-per-profile` off `origin/dev` @ `ec06333`
(2026-12-21); round-2 fold `7c2fc47`. The fold pins row 8's expected
config/shared values and a second adapter's line (owner stays p1),
realpaths both sides of row 3's path check, drops the unused `owner`
argument from `check_instance_conflict`, and releases the identity lock at
the end of `stop()`; the red-first record and suite tails below are from
that code+tests commit. The two-profile in-process harness lives in
`tests/two_profile_harness.py` (`TwoProfileBox` at :289, `FakeMeshStack` at
:163): two profile homes under one temp Hermes root, each bound with the
gateway's context-local home override, two real `ReticulumPlatformAdapter` /
`ReticulumTransport` instances in one process sharing one fake RNS singleton
and its destination registry. `tests/conftest.py` supplies the CI-stub slices
(`hermes_constants`, `gateway.status`, base fatal-error/profile methods) and
resets the process guards before each test. `tests/`-side only, so
`scripts/red-check.sh` still reverts `src/` cleanly at the code+tests commit.

| # | Acceptance criterion (from tasks.md) | Evidence (command / test id / file:line) | Result | Gap |
|---|---|---|---|---|
| 1 | Given two profiles on one box, neither setting a storage path, When both Reticulum adapters start, Then each has a distinct `gateway_identity` and destination hash, and both connect | `tests/test_a17_identity_per_profile.py::test_a17_row01_two_profiles_get_distinct_identities_and_both_connect` (:58) -> `1 passed`; both homes resolve their own default (`transport.py:313-371`, adapter captures home at construction `adapter.py:302`), `gateway_identity` files differ, `t1.identity.hash != t2.identity.hash`, `t1.destination.hash != t2.destination.hash`, both `connect()` True, one shared RNS singleton (`t1.reticulum is t2.reticulum`) | PASS | - |
| 2 | Given the platform-default home (`HERMES_HOME` unset or `~/.hermes`) with nothing configured, When the adapter resolves its storage path, Then `Path(storage_path)` equals `Path.home() / ".hermes" / ".reticulum-gateway" / "storage"` and the pre-existing identity file is used, so the address does not change | `tests/test_a17_identity_per_profile.py::test_a17_row02_platform_default_home_keeps_path_and_existing_identity` (:86) -> `1 passed`; seeds `gateway_identity` at the platform-default path, starts, asserts `Path(t.storage_path) == expected`, loaded identity hash equals the seeded hash and the file bytes are unchanged; resolver call at `transport.py:358-371` (`core.paths.resolve_storage_path`, A31/D5). Preservation row: green at the base too (the base already used this literal) | PASS | - |
| 3 | Given two adapters resolving the same storage path in one process, When the second starts, Then it raises `IdentityInUse` naming both profiles and the path, published as a non-retryable `identity_in_use` runtime-status conflict, and the recovery layer schedules no retry | `tests/test_a17_identity_per_profile.py::test_a17_row03_same_path_second_adapter_raises_once_and_publishes_fatal` (:114) -> `1 passed`; `IdentityInUse` raised by `identity_guard.acquire_identity_lock` (`identity_guard.py:144-207`) from `transport.py:538-575` names `p1`, `p2`, the path and both remedies (`identity_guard.py:44-82`); adapter catches at `adapter.py:478-490`, publishes `fatal_error_code == "identity_in_use"` / `fatal_error_retryable is False`, runtime record `state=fatal error_code=identity_in_use`; `GatewayRunner._queue_retryable_fatal_platform` returns False where importable (recovery gate `gateway/run_adapters.py:277`) | PASS | - |
| 4 | Given `gateway status` after a conflict, When it is read, Then the profile is listed as a configuration conflict with the remedies and the `identity_in_use` code, not as a transport error | `tests/test_a17_identity_per_profile.py::test_a17_row04_gateway_status_lists_configuration_conflict_not_transport` (:172) -> `1 passed`; status record `platforms["p2:reticulum"]` is `state=fatal`, `error_code=identity_in_use`; `gateway status` health lines (`hermes_cli.gateway._runtime_health_lines` real-base; `gateway.py:4525-4529` mirror in CI-stub, harness `:417`) list `⚠ p2:reticulum: Reticulum configuration conflict (identity_in_use): ...` with both remedies and no "transport error" wording | PASS | - |
| 5 | Given a profile with an explicit `RETICULUM_STORAGE_PATH`, When it starts, Then the explicit path wins over the per-profile default | `tests/test_a17_identity_per_profile.py::test_a17_row05_explicit_env_storage_wins_over_per_profile_default` (:210) -> `1 passed`; first asserts the no-env profile default is `<home>/.reticulum-gateway/storage`, then sets `RETICULUM_STORAGE_PATH` and asserts the transport resolves and starts on the explicit path (chain `transport.py:356-368`: extra > kwarg > scoped env > resolver; existing order pin `tests/test_reticulum_transport.py::TestStoragePathChannel::test_chain_order_extra_beats_kwarg_beats_env:543` stays green) | PASS | - |
| 6 | Given two adapters in one process, When both start, Then each keeps its own propagation setting from its own profile and neither disables nor reassigns the other's | `tests/test_a17_identity_per_profile.py::test_a17_row06_propagation_policy_stays_per_adapter` (:235) -> `1 passed`; per-profile config sets `p1` `propagation_node: off` and `p2` a pinned placeholder hash; asserts distinct identities (row-1 precondition), `t1.propagation_mode == "off"` with `router.autopeer is False` / node None, `t2.propagation_mode == "pinned"` with `router.autopeer is True` / node equal to its own hash; no cross-profile disable/reassign (`transport.py:761-817` `_apply_propagation_policy` untouched) | PASS | - |
| 7 | Given a second adapter whose `rns_config_path` or `require_shared_instance` differs from the running instance's resolved settings, When it starts, Then it raises `RnsInstanceConflict` naming the owning profile and both settings, no retry is scheduled, and `gateway status` reports a configuration conflict with the `rns_instance_conflict` code | `tests/test_a17_identity_per_profile.py::test_a17_row07_rns_instance_conflict_is_refused_with_code_and_status` parametrized `[config]` and `[shared]` (:266) -> `2 passed`; direct transport raises `RnsInstanceConflict` (`identity_guard.py:87-132,268-296`, checked at `transport.py:557` before the RNS singleton is touched), message names owner `p1`, requester `p2`, both `rns_config_path` / both `require_shared_instance` values and the own-gateway-process remedy; adapter publishes fatal `rns_instance_conflict` non-retryable; status record + status line carry the code/configuration conflict/remedy | PASS | - |
| 8 | Given any start, When the Reticulum adapter comes up, Then the existing single `Reticulum instance:` INFO line is extended with the instance owner and settings (`config`, `shared`, `owner`) — one line, not a second | `tests/test_a17_identity_per_profile.py::test_a17_row08_single_instance_info_line_names_config_shared_owner` (:334) -> `1 passed`; both adapters are configured with explicit `rns_config_path: <tmp>/rns-row8` and `require_shared_instance: True` (:340-341), both connect (:347-348), and caplog holds exactly two `Reticulum instance:` lines — one per start (:356) — each matching `... (RNS ...); config <tmp>/rns-row8, shared=True, owner=p1` (:358-361) (`transport.py:819-848`, settings recorded at `:631`/`:850-861`) | PASS | - |
| 9 | Given any home whose resolved default storage path now differs from the pre-A17 literal (`~/.hermes/.reticulum-gateway/storage`) and the old directory holds an identity, When its gateway starts after the upgrade, Then one WARNING names the old path and the new directory. If the old path is held by a live adapter in this process, it names that profile (the default profile when the owner label is empty) and instructs a fresh identity. If another process holds the old path's `gateway_identity.lock`, it says the path is in use and instructs a fresh identity. If the old literal is the platform-default home's resolved path (the home at `~/.hermes` when `HERMES_HOME` is unset, not the adapter's own home), it names `default` and instructs a fresh identity. Otherwise it says no live owner was detected and gives both conditional steps: copy the whole old directory and restart to keep the address only if this home ran on the old path before the upgrade; otherwise take a fresh identity. Nothing is moved or deleted either way | `tests/test_a17_identity_per_profile.py::test_a17_row09_warns_live_owner_in_process_names_that_profile` (:370), `::test_a17_row09_warns_live_default_owner_label_as_default` (:401), `::test_a17_row09_warns_path_in_use_when_another_process_holds_the_lock` (:423), `::test_a17_row09_platform_default_literal_names_default` (:464), `::test_a17_row09_no_live_owner_gives_both_conditional_copy_steps` (:486), `::test_a17_row09_no_warning_when_old_identity_missing_or_path_explicit` (:523) -> `6 passed`; implementation at `transport.py:863-961` (`_old_literal_is_platform_default`, `_maybe_warn_storage_migration`, cases in card order); each warning asserts one WARNING record, old/new paths, the branch-specific owner/remedy wording, old identity bytes still present and (case 4) old directory listing unchanged and no lock file written there; guards call `identity_guard.py:209-261` | PASS | - |

Harness-only note: none of the nine rows is proven by the old "live on a box"
route; rows 1, 3, 4, 6 and 7 start two adapters in one process through
`TwoProfileBox`. Row 2 is the address-stability preservation row and the final
negative row closes the "no old identity / explicit path" branches; both are
green at `ec06333` by design (the pre-A17 literal already matched the
platform-default home, and absence of a warning is the baseline).

Rulings held: D1's `RETICULUM_DISPLAY_NAME` enablement gate and D2's refusal
are unchanged/added as above; sharing `rnsd`/interfaces is asserted in row 1
(one singleton). `src/hermes_reticulum/plugin/registration.py` is untouched and
`tests/test_reticulum_registration_env.py` stays green.

Red-first (A24), raw verdicts at the code+tests commit `7c2fc47` with
`src/` reverted to `ec06333` (`PYTHON=$PY PYTHONPATH=$GWPATH
scripts/red-check.sh <node> --base ec06333`, venv path elided):

```
tests/test_a17_identity_per_profile.py::test_a17_row01_two_profiles_get_distinct_identities_and_both_connect
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row02_platform_default_home_keeps_path_and_existing_identity
GREEN WITHOUT THE FIX: the test passes with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row03_same_path_second_adapter_raises_once_and_publishes_fatal
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row04_gateway_status_lists_configuration_conflict_not_transport
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row05_explicit_env_storage_wins_over_per_profile_default
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row06_propagation_policy_stays_per_adapter
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row07_rns_instance_conflict_is_refused_with_code_and_status[config]
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row07_rns_instance_conflict_is_refused_with_code_and_status[shared]
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row08_single_instance_info_line_names_config_shared_owner
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row09_warns_live_owner_in_process_names_that_profile
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row09_warns_live_default_owner_label_as_default
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row09_warns_path_in_use_when_another_process_holds_the_lock
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row09_platform_default_literal_names_default
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row09_no_live_owner_gives_both_conditional_copy_steps
RED: the test fails with src/ at ec06333
tests/test_a17_identity_per_profile.py::test_a17_row09_no_warning_when_old_identity_missing_or_path_explicit
GREEN WITHOUT THE FIX: the test passes with src/ at ec06333
```

Suite modes at `7c2fc47` (code+tests tree; later commits on dev are docs-only),
collected `614/617 tests collected (3 deselected)` in
both modes:

Real-base (`PYTHONPATH=$GWPATH $PY -m pytest tests/ -q`, exit 0), verbatim:

```
612 passed, 2 skipped, 3 deselected in 403.65s (0:06:43)
```

CI-stub (`env -u PYTHONPATH HOME=<fresh empty dir> HERMES_GATEWAY_ROOT=/nonexistent HERMES_VENV_PATH=/nonexistent $PY -m pytest tests/ -q`, exit 0), verbatim:

```
609 passed, 5 skipped, 3 deselected in 407.30s (0:06:47)
```
---

## Card A34: `--venv` leaves the venv root relative, and the marker check resolves it against the caller's CWD

Post-hoc record (section added 2026-12-21; card merged 2026-12-06, PR #39, squash
`c796312`; evidence is the committed tests and `install.sh` at `021db4b`, not
re-run for this record). Copied criteria carry card-era `install.sh` refs
(`:339-342`, `:1306`); at `bef978d` the named-home refusal is `:413` and the
activate source is `:1527` / `:1552`.

| # | Acceptance criterion (from tasks.md) | Evidence (command / test id / file:line) | Result | Gap |
|---|---|---|---|---|
| 1 | Given a clean checkout, When `bash install.sh --no-service --hermes-home <tmp>/home --venv venv` runs with cwd `<tmp>/box`, `<tmp>/home` pre-created (a named home must exist, `:339-342`), and `<tmp>/box/venv` pre-created with `python -m venv` (`:1306` sources its activate unconditionally), Then marker line 1 resolves inside `<tmp>/box/venv`, line 2 is the checkout's `src`, and the checkout's own venv is untouched. | `tests/test_install_sh.py:843` `test_a34_row_a_relative_venv_marker_is_absolute`; anchor `install.sh:567-582` (cwd-resolved parent) | PASS | - |
| 2 | Given that install, When a Python process imports the copied `plugins/reticulum/__init__.py` from cwd `/` under an interpreter that does not already carry RNS (`-S` or bare `/usr/bin/python3`), Then `import hermes_reticulum` and `import RNS` succeed and `RNS.__file__` begins with `<tmp>/box/venv`. | `tests/test_install_sh.py:858` `test_a34_row_b_shim_imports_adapter_and_rns_from_any_cwd`; shim adds site-packages at `plugins/reticulum/__init__.py:147-155` | PASS | - |
| 3 | Given that install, When `--check` runs once from the checkout root and once from `/tmp`, Then both runs print the same home line and exit 0 (CWD independence). | `tests/test_install_sh.py:878` `test_a34_row_c_check_is_cwd_independent`; read-only guard `:960` `test_a34_check_does_not_create_a_relative_venv_parent` | PASS | - |
| 4 | Given a fixture home whose marker holds `venv`, When `--check` runs, Then it prints the relative-root error and exits nonzero; the same home with absolute lines exits 0. The relative case is red at the base. | `tests/test_install_sh.py:895` `test_a34_row_d_relative_marker_root_is_drift`; detector `install.sh:313-318` | PASS | Gap: the frozen-base red arm is recorded in the PR #39 body, not in this tree |
| 5 | Given `--venv fresh-venv`, and again `--venv nested/fresh/venv`, with the directories absent, When the installer runs, Then it creates them and the marker's first line is absolute and exists. | `tests/test_install_sh.py:919` `test_a34_row_e_missing_parent_directories_are_created`; anchor `install.sh:574-581` | PASS | - |
| 6 | `bash install.sh --help` no longer calls `./venv` the default and states that relative paths are resolved. | `tests/test_install_sh.py:941` `test_a34_row_f_help_and_changelog`; help line `install.sh:148` | PASS | - |
| 7 | CHANGELOG carries the Unreleased entry; suite green in both A24 row-2 modes; the new tests are red against the frozen base script (build step 5), evidence in the PR body. | `tests/test_install_sh.py:941` `test_a34_row_f_help_and_changelog` (CHANGELOG Unreleased `CHANGELOG.md:21-28`); seven new tests (`git show --stat c796312`: +7 functions); card status records real-base 571/2/3, CI-stub 569/4/3 (`tasks.md` Card A34 Status) | PASS | Gap: frozen-base red arm is recorded in the PR #39 body, not in this tree; not re-run for this record |

---

## Card A35: the installer treats a deleted profile's leftover home as installable and live

Post-hoc record (section added 2026-12-21; card merged 2026-12-07, PR #43, squash
`b166ce3`; evidence is the committed tests and `install.sh` at `021db4b`, not
re-run for this record).

| # | Acceptance criterion (from tasks.md) | Evidence (command / test id / file:line) | Result | Gap |
|---|---|---|---|---|
| 1 | Given the fixture (p2 live/set-up, p3 tombstoned/configured, p4 tombstoned, never configured, without the plugin), When the sweep runs, Then p3 and p4 are both named `deleted profile (not offered)`, neither is offered, and p2 is unchanged. | `tests/test_install_sh_a31.py:867` `test_a35_row1_sweep_names_tombstoned_homes_and_never_offers_them`; sweep labels `install.sh:1166-1168`, `:1332-1333` | PASS | - |
| 2 | Given that root, When `--check` runs, Then p3 prints the deleted-profile error (no storage path, no `[enabled]`), p4 prints `deleted profile (tombstoned): <home>`, and the run exits nonzero overall because p3 is enabled; a root without tombstones exits 0 with the same p2 line. | `tests/test_install_sh.py:1081` `test_a35_row2_check_names_both_tombstones_and_exits_nonzero`; liveness branch `install.sh:257-267`; predicate `:72-77` | PASS | - |
| 3 | Given a root with live p2 and tombstoned p4 only (no enabled tombstone), When `--check` runs, Then `○ deleted profile (tombstoned): <home>` prints and the exit is 0 (the informational arm). | `tests/test_install_sh.py:1117` `test_a35_row3_informational_tombstone_exits_zero` | PASS | - |
| 4 | Given `--check <root>/profiles/p3`, Then the same deleted-profile line and nonzero exit. | `tests/test_install_sh.py:1149` `test_a35_row4_check_home_as_root_takes_the_liveness_branch` | PASS | - |
| 5 | Given `--hermes-home <root>/profiles/p3` and again with `--enable-mesh --announce-name <name>`, When the installer runs, Then each exits 1 before writing and p3's tree is byte-identical afterwards; the message names `hermes profile delete p3` and `hermes profile rename p3 <new-name>`. | `tests/test_install_sh.py:1183` `test_a35_row5_explicit_install_refuses_both_write_paths`; refusal `install.sh:399-405` | PASS | - |
| 6 | Given p3's tombstone removed by hand, When `--check` runs, Then p3 classifies as live (fresh filesystem read, no cache); when the Hermes CLI is on PATH (`shutil.which("hermes")`, the A31 guard at `tests/test_install_sh_a31.py:419-420`), `hermes profile create p3` still refuses until the directory is renamed or deleted (`profiles.py:1370-1389`) — a smoke assertion the installer suite skips without the CLI. | `tests/test_install_sh.py:1220` `test_a35_row6_removed_tombstone_reads_live_and_create_still_refuses` | PASS | - |
| 7 | README and QUICKSTART name `hermes profile create` before the per-profile install step and carry the finish-delete/rename sentence; `git grep -n "hermes profile create" -- README.md QUICKSTART.md` is empty at the base and returns both files after the edit. | `tests/test_install_sh.py:1255` `test_a35_row7_docs_name_create_and_the_finish_delete_recovery`; `README.md:90`, `:113`, `:119`, `QUICKSTART.md:51`; `git grep -n "hermes profile create" -- README.md QUICKSTART.md` returns both files | PASS | - |
| 8 | CHANGELOG Unreleased entry (exit-code and install-refusal change; A32 row 10 precedent). Suite green in both A24 row-2 modes: rows 1-5 are red against the frozen base `install.sh` (A34 build step 5) and the docs row at the base commit; row 6 is a no-regression guard, green at both ends. Red evidence in the PR body. | `tests/test_install_sh.py:1287` `test_a35_row8_changelog_unreleased_entry`; `CHANGELOG.md:11-20`; eight new tests (`git show --stat b166ce3`); card status records real-base 579/2/3, CI-stub 577/4/3 (`tasks.md` Card A35 Status) | PASS | Gap: frozen-base red arm and base docs-row evidence are recorded in the PR #43 body, not in this tree; not re-run for this record |

---

## Card A36: A34's guard rows are not pinned, and one license comment still calls `./venv` the default

Post-hoc record (section added 2026-12-21; card merged 2026-12-07, PR #42, squash
`234f66e`; evidence is the committed tests and `install.sh` at `021db4b`, not
re-run for this record). Row 4's `:843-1022` range includes the two A36 guards
at `:978`, `:996`.

| # | Acceptance criterion (from tasks.md) | Evidence (command / test id / file:line) | Result | Gap |
|---|---|---|---|---|
| 1 | Given a temp cwd `<tmp>/box` and an absent named home, When `bash install.sh --no-service --hermes-home <tmp>/absent --venv rel/sub/venv` runs, Then it exits nonzero, prints the named-home refusal naming `<tmp>/absent`, and `<tmp>/box/rel` does not exist. Green at `acddf8d`; red against mutant A. | `tests/test_install_sh.py:978` `test_a34_guard_refused_install_leaves_no_relative_venv_parent`; anchor `install.sh:574-582` | PASS | Gap: mutant A run recorded in PR #42 body, not in tree |
| 2 | Given a temp HOME, a stubbed `pip` on PATH and a temp cwd `<tmp>/box`, When `bash install.sh --no-service --venv rel/venv --global` runs, Then exit 0, no `<tmp>/box/rel` directory, the marker's only line is the checkout `src`, and the stub log records `--break-system-packages`. Green at `acddf8d`; red against mutant B. | `tests/test_install_sh.py:996` `test_a34_guard_global_mode_leaves_no_relative_venv_parent`; preamble `tests/test_install_sh.py:15-20` records the third exception; anchor condition `install.sh:574` | PASS | Gap: mutant B run recorded in PR #42 body, not in tree |
| 3 | `install.sh:1235` (A34-relative; locate by text after an A35 rebase) reads `$SCRIPT_DIR/venv`, and `grep -n 'default ./venv' install.sh` returns nothing. | `install.sh:1458` reads `default $SCRIPT_DIR/venv`; `grep -n 'default ./venv' install.sh` returns no match | PASS | - |
| 4 | The existing A34 rows still pass; the file collects its prior count plus the two new functions; the module preamble lists row 2's `--venv … --global` ordering as a third exception; the suite is green in both A24 row-2 modes, with the two new rows included in each. | A34 rows remain at `tests/test_install_sh.py:843-1022`; guards at `:978`, `:996`; preamble `:8-20` lists three exceptions; `git show 234f66e:tests/test_install_sh.py` defines 23 `def test_` functions; its parent `234f66e^` has 21, so the commit adds 2 (the file stands at 45 at `021db4b` after A35 and A38) | PASS (with gap) | Gap: full-suite counts in both modes are not recorded in the tree/PR #42 body accessible here; card status records review GO 4/5 |
| 5 | `scripts/security-sweep.py --untracked` is clean; no `src/` change; each mutant exists only in a scratch tree and the PR body carries the mutant's failing row. | `python3 scripts/security-sweep.py --untracked` -> `clean: no non-synthetic identity material found`, exit 0; `git show --stat 234f66e` changes only `install.sh` and `tests/test_install_sh.py` (no `src/`) | PASS | Gap: mutant failing-row output lives in the PR #42 body, not in tree |

---

## Card A38: `install.sh` picks the venv interpreter by PATH order, with no `--python` and no mismatch guard

Post-hoc record (section added 2026-12-21; card merged 2026-12-20, PR #8, squash
`dcda6cf`; evidence is the committed tests, `install.sh` and the shim at
`021db4b`, not re-run for this record).

| # | Acceptance criterion (from tasks.md) | Evidence (command / test id / file:line) | Result | Gap |
|---|---|---|---|---|
| 1 | Given `--python <an absolute path>` and a temp cwd, When `install.sh --venv <tmp>/venv --no-service --python <path>` runs, Then the venv's `bin/python -V` reports that interpreter's major.minor, the marker is written exactly as today, and `--help` lists the option in the usage header and the option block. Repeat with `--python <bare name>` (a stub on PATH) and with a path containing spaces: the resolved absolute path is printed and used. Green at head; red at the base script (unknown option). | `tests/test_install_sh.py:1347` `test_a38_row1_python_absolute_bare_name_and_space_path`, `:1429` `test_a38_row1_env_override_selects_interpreter`, `:1459` `test_a38_row1_help_lists_python_in_header_and_option_block`; parse `install.sh:91-102`, help `:147-149` | PASS | - |
| 2 | Given `--python` with no value, a missing path, a bare command not on PATH, a mode-0644 stub, or a stub reporting 3.10, When the installer runs with `--venv <tmp>/nested/deep/venv`, Then each exits 1 with a message that is not "Unknown option: --python", before creating the venv, `<tmp>/nested`, or a marker; the message names the option, the value when present, and what it resolved. Given `--python` with `--global` last (the flag order is the mode under test), Then it exits 1 naming both flags and creates nothing. | `tests/test_install_sh.py:1473` `test_a38_row2_bad_python_values_fail_before_any_write`, `:1533` `test_a38_row2_python_with_global_refused_and_creates_nothing`, `:1557` `test_a38_row2_empty_python_value_is_rejected`, `:1600` `test_a38_row2_unreadable_version_is_rejected`; refusal `install.sh:362-369`, validation `:485-502` | PASS | - |
| 3 | Given no `--python`, When the installer selects an interpreter, Then it prints the chosen absolute path and version; a `python3.13` stub reporting 3.9 earlier on PATH is skipped; a fake `hermes` first on PATH with a 3.14 shebang is attempted; a shell-wrapper `hermes` falls back to the probe. | `tests/test_install_sh.py:1776` `test_a38_row3_default_selection_probe_and_hermes_shebang`, `:1820` `test_a38_row3_accepts_major_four_and_direct_shebang`; host attempt/probe `install.sh:504-565` | PASS | - |
| 4 | Given a marker whose root has a fake `lib/pythonX.Y/site-packages` one minor away from the running interpreter, When a subprocess imports the shim, Then exactly one mismatch WARNING (matched by text, not by the total WARNING count) names the marker, both minors, and the remedy; registration still degrades cleanly; a matching-minor root logs none. Run the probe with `-B` and leave no `__pycache__` under the copied plugin. | `tests/test_install_sh.py:1981` `test_a38_row4_shim_mismatch_warning_and_matching_minor_silent`, `:2035` `test_a38_row4_shim_guard_layout_edges_and_one_warning_per_process`; shim `plugins/reticulum/__init__.py:96-120`, `:147-155` | PASS | - |
| 5 | Existing install tests and the suite are green in both A24 row-2 modes; a run with no `--python` and a matching interpreter leaves the venv tree and marker byte-identical to today; the only stdout difference is the interpreter token (absolute path in place of the bare command name). Compare at one venv path or normalise the path: `pyvenv.cfg` embeds it. | `tests/test_install_sh.py:1855` `test_a38_row5_default_run_matches_today_and_empty_env_is_unset`; 15 new tests (`git show --stat dcda6cf`); card status records real-base 596/2/3, CI-stub 594/4/3 (`tasks.md` Card A38 Status) | PASS | - |
