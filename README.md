# Hermes for Reticulum

**Put an AI agent on your Reticulum mesh — reachable from off-grid RNodes, Sideband, and any LXMF client, without a central messaging server.**

The supported path is the **Hermes gateway plugin** in `src/hermes_reticulum/plugin/`: Reticulum/LXMF runs as a native Hermes platform inside the gateway process. The original standalone bridge (`hermes-reticulum run`) is retired: its complete last tree is archived on branch `archive/hermes-reticulum-bridge` (annotated tag `bridge-archive-v0.3.1`), and the `hermes-reticulum` console script is now a one-sentence shim that names that archive and exits 2. This README covers the plugin path.

```
RNode / Sideband / any LXMF client          Hermes gateway (Reticulum node)
┌──────────────────────────┐   LoRa / TCP / I2P   ┌──────────────────────────┐
│  Off-grid mesh client    │ ◄════ Reticulum ═══► │  Hermes Agent platform   │
│  (no internet required)  │   LXMF (encrypted)   │  + approvals             │
└──────────────────────────┘                      └──────────────────────────┘
         ▲                                                    │
         │         mesh hops through Reticulum peers          │
         └──────── (field nodes, gateways, TCP/I2P bridges) ──┘
```

## Who this is for

| Persona | What you need | What this gives you |
|---------|---------------|---------------------|
| **Mesh developer** | A standard LXMF endpoint you can hit from Python, Sideband, or custom tooling | A drop-in Hermes platform — no proprietary API, no Sideband lock-in |
| **Systems architect** | AI capability at the edge of a heterogeneous mesh (LoRa + TCP + I2P) | One gateway pattern: mesh clients stay off-grid; the gateway holds the uplink to LLM APIs |
| **Field operator** | Reliable comms where cellular and Wi-Fi fail | Ask your agent from an [RNode](https://github.com/markqvist/Reticulum) in the bush; replies route back over the same mesh |

If you design or operate off-grid communication systems, this is the missing link between **Reticulum's transport layer** and **Hermes Agent's reasoning layer**.

## The problem this solves

Off-grid mesh nodes can move data. They usually cannot reach a capable AI without brittle workarounds — custom gateways, ad-hoc HTTP tunnels, or forcing every client to carry its own internet link. This project closes that gap: field nodes talk to an agent through the mesh they already trust, not through a new protocol stack. Typical deployment takes under 10 minutes.

## What you get

- **AI reachable from off-grid mesh nodes** — especially [RNodes](https://github.com/markqvist/Reticulum) on LoRa; no Android or Sideband required
- **Client-agnostic LXMF** — [Sideband](https://github.com/markqvist/Sideband), NomadNet, custom Python apps, or any Reticulum peer that speaks LXMF
- **Reticulum-native routing** — LoRa, TCP, I2P, and other transports interoperate on one network
- **End-to-end encryption** — Curve25519 key exchange + AES-128; Ed25519 message signatures
- **No central messaging server** — identity-based LXMF delivery across autonomous peers
- **Internet where it belongs** — the gateway node (often a VPS or home gateway) reaches LLM APIs; mesh clients do not need a direct ISP link
- **Access control by LXMF identity hash** — allowlist or blocklist senders before they reach Hermes, applied only to messages whose Ed25519 signature actually verified

## Real-world scenarios

| Scenario | Challenge | Outcome |
|----------|-----------|---------|
| **RNode in the field** | No cellular coverage; operator needs situational answers | Message goes out over LoRa; Reticulum forwards through mesh peers; Hermes replies on the return path |
| **Off-grid camp or event** | Local LoRa mesh, no ISP on site | One gateway node with TCP or I2P reachability acts as the AI endpoint for the whole mesh |
| **Hybrid mesh** | Remote nodes on LoRa; infrastructure on TCP | Gateway on a VPS joins both worlds; Hermes uses cloud LLMs while clients stay radio-only |
| **Sideband on a phone** | Mobile operator wants the same agent contact | Same LXMF address — convenient client, not a requirement |

## Requirements

| Item | Version / detail |
|------|------------------|
| Python | 3.11 or newer (Linux and macOS; install.sh avoids GNU-only utilities) |
| Hermes Agent | Installed and working (`hermes chat -q "reply OK only"`). Verified against Hermes **v0.19.0** |
| Gateway node (optional) | Public IP with TCP port **37428** open, if internet-connected Reticulum peers should reach you |

## Quick start

```bash
git clone https://github.com/strtPath/hermes_reticulum_platform.git
cd hermes_reticulum_platform
bash install.sh          # venv + both plugin dirs; reticulum enabled
```

If more than one Python is installed, choose the interpreter that builds the venv with
`--python <value>` — a path containing `/` or a command name on `PATH`, resolved to an
absolute path (the parent directory is canonicalized) — or set `HERMES_RETICULUM_PYTHON` (`--python` wins). It must be
Python 3.11+; `--python` is refused with `--global`, and the env var is ignored there.
Without either, `install.sh` tries the interpreter on `hermes`'s `#!` line, then
`python3.13`/`3.12`/`3.11`/`3` on `PATH`. When the gateway loads the plugin, the shim logs
one WARNING per process if the venv's Python minor differs from the gateway's.

To install without cloning, download all the assets from the matching GitHub release into one directory and run `sha256sum -c SHA256SUMS` (macOS: `shasum -a 256 -c SHA256SUMS`), then extract `hermes-reticulum-<version>.tar.gz` and run `bash install.sh` inside it.

Then configure the **Hermes profile** — the plugin never reads this repository's `.env`. In `~/.hermes/.env`:

```bash
RETICULUM_DISPLAY_NAME="My Mesh Agent"          # required for env-only enablement; required to be discoverable
HERMES_RETICULUM_ALLOWED_USERS=YOUR_LXMF_HASH   # deny-by-default allowlist
```

Now restart the gateway so the plugins activate:

```bash
hermes gateway restart
hermes gateway status    # reticulum should appear as an enabled platform
```

`install.sh` does more than create the venv: it copies both Hermes plugins (`reticulum`, `mesh-tool-gate`) into `~/.hermes/plugins/` — the **default** Hermes home — and adds `reticulum` to `plugins.enabled` in `~/.hermes/config.yaml`. Hermes directory plugins are opt-in, so an install that only copied the directories would never load them. The `mesh-tool-gate` is copied but left off by default; pass `--enable-tool-gate` to opt in.

### Installing into a profile

`~/.hermes` is only the default. To install the adapter into another Hermes home — a named profile's plugin dir and `config.yaml` — create the profile first, then name its home:

```bash
hermes profile create p2
bash install.sh --hermes-home "$HOME/.hermes/profiles/p2"
```

Precedence is `--hermes-home` flag > `HERMES_HOME` env > default home. The checkout's `venv/` and `src/` are shared across homes; each install writes that home's plugin shims, `venv_path.txt`, the `mesh-tool-gate` copy and the `reticulum` entry in `plugins.enabled` (add `--enable-tool-gate` for the gate entry). A named home that does not exist is refused by name (a typo'd home would bless a green install no gateway ever reads); the default home is still created when missing.

`bash install.sh --check [ROOT]` is a read-only drift report: it lists every installed home under a root (default `$HERMES_HOME` if set, else `$HOME/.hermes`, including its `profiles/`) and flags markers whose roots are relative, no longer exist, or are empty. A relative marker root is drift even when it resolves under the checker's working directory: the gateway resolves marker roots against its own CWD, not the caller's. Each home's line reads `<home>: <resolved storage path> [enabled|not enabled]`; an enabled-but-not-installed home is informational at exit 0, and the report says where two homes resolve one path. It never writes; run it after every install to confirm which homes point at this checkout.

### More than one profile on one machine

Every Hermes home that enables the Reticulum platform is its own mesh identity. Three things have to be true for each one:

- its own storage path (`RETICULUM_STORAGE_PATH`, defaulting to `<home>/.reticulum-gateway/storage`);
- a display name you choose (`RETICULUM_DISPLAY_NAME`) — the installer never assumes one;
- an allowlist before its first connect (`HERMES_RETICULUM_ALLOWED_USERS`).

A worked two-profile example, with placeholders where the hashes go:

```bash
# default home: accept the sweep's offer, type a name when asked
bash install.sh

# second profile: create it, then install into its home
hermes profile create p2
bash install.sh --hermes-home "$HOME/.hermes/profiles/p2"
```

On a TTY, `install.sh` enumerates the sweep root — the target home, or the root above `profiles/` when the target is a profile — plus its `profiles/*`. It classifies each home by four separate facts: whether it is tombstoned as a deleted profile (an entry at `profiles/.deleted/<name>` — file or directory — means Hermes will not serve it), the plugin directory (`plugins/reticulum/` with a non-empty `venv_path.txt`), the `plugins.enabled`/`plugins.disabled` listing (a name in `disabled` wins), and the storage path the D5 resolver returns. A tombstoned home is never offered: it is named `deleted profile (not offered)` in the summary. Homes that need work are offered once: all, choose each, or none. An accepted home gets the plugin directory, a `# Reticulum` block in its own `.env` with its resolved path, and the `reticulum` plugin added to `plugins.enabled` and removed from `plugins.disabled`; the gate is copied but left off unless `--enable-tool-gate` is passed. A declined or disabled home gets none of it and is named in the summary. `install.sh --hermes-home <home> --enable-mesh --announce-name "<name>"` is the way back onto the mesh for a home that was copied, parked or switched off.

A deleted profile's leftover directory is not a home: finish the delete (`hermes profile delete <name>`) or keep the files under a new name (`hermes profile rename <name> <new-name>`); `hermes profile create` refuses until the directory is gone.

```bash
# in each home's .env, after accepting the offer
RETICULUM_STORAGE_PATH=$HOME/.hermes/profiles/p2/.reticulum-gateway/storage
RETICULUM_DISPLAY_NAME="Mesh Agent p2"
HERMES_RETICULUM_ALLOWED_USERS=<lxmf-hash-of-the-client>
```

What a shared storage path does is not a duplicate-contact cosmetic: the second registration wins, the first profile's owner is silently deny-called with no rejection, and the contact name flaps hourly as the two adapters re-announce. If two homes resolve one path, the second one takes a **fresh** identity — a new path, a new name, and a note to peers that the old address is dead. Never copy the shared storage directory: that reproduces the same identity at two paths, which the runtime guard cannot see. The installer prints those rotate-fresh steps and names the home that keeps the shared identity, including when it gives a keyless profile a path of its own.

Two limits worth stating:

- A31 removes the hijack, not the silence. A profile installed with an empty allowlist still denies every peer and sends no rejection (`adapter.py:489-493`, `:679-684`).
- The installer never creates, renames or deletes a Hermes home. A copied profile keeps its home name; rename the copied home as well as the announce name if that is what you meant.


Operator caution: a re-run rewrites the venv the live gateway is importing the adapter from (`install.sh` runs `pip install -e` into the repo venv), so run installs and `--check` outside live turns; the gateway restart that follows ends the live session — in-flight chats end, pick the moment. There is no systemd unit any more: the one `install.sh --service` used to install started the archived bridge, so the flag is accepted and does nothing.

The full walkthrough is [QUICKSTART.md](QUICKSTART.md). Remember the two configuration layers: the plugin reads the Hermes profile's `.env` and `config.yaml`; the repository `.env` is only a bridge-era reference template now.

## Configuration (plugin path)

The adapter runs **inside the Hermes gateway** and reads the Hermes profile's `.env` / `config.yaml` — never the repository `.env`. Key settings:

| Variable | Default | Description |
|----------|---------|-------------|
| `RETICULUM_DISPLAY_NAME` | *(none)* | Name announced on the mesh. Required for env-only enablement — without it the plugin's enable gate treats the platform as not set up. Required to be discoverable in every case: a `plugins.enabled` home runs without it, but registers silently and never announces. |
| `HERMES_RETICULUM_ALLOWED_USERS` | *(empty)* | LXMF hash allowlist (deny-by-default) |
| `HERMES_RETICULUM_BLOCKED_USERS` | *(empty)* | LXMF hash blocklist |
| `HERMES_RETICULUM_ALLOW_ALL` | `false` | Allow any sender — set only if you mean it |
| `RETICULUM_ANNOUNCE_INTERVAL` | `60` | Periodic re-announce cadence in minutes (0 disables; floor 1) |
| `RETICULUM_STORAGE_PATH` | `<home>/.reticulum-gateway/storage` | Identity/LXMF storage directory; `<home>` is the Hermes profile home (default home: `~/.hermes/.reticulum-gateway/storage`). `RETICULUM_STORAGE` is accepted as the legacy spelling |
| `RETICULUM_RNS_CONFIG_PATH` | `~/.reticulum` | Reticulum config directory |
| `RETICULUM_REQUIRE_SHARED_INSTANCE` | `false` | Require attaching to a running rnsd instead of starting an instance |
| `RETICULUM_HOME_CHANNEL` | *(none)* | Home channel for scheduled/cron delivery to the mesh |

The two behaviour keys can also be set in `~/.hermes/config.yaml`, under
`platforms.reticulum` (or a top-level `reticulum:` block):

```yaml
platforms:
  reticulum:
    display_name: Hermes Agent   # enables the platform, like the env var
    announce_interval: 30        # minutes; 0 disables
```

Precedence is the gateway's rule, not a plugin-local one: for `display_name` and
`announce_interval`, a value you put in `.env` or a secret source wins over the
YAML key. Everything else in the table stays env-only — those are secrets and
deployment plumbing, not behaviour — except the storage path:
`platforms.reticulum.storage_path` in `config.yaml` is honoured. The gateway
promotes that YAML key into the platform's `extra`, and the transport resolves
storage as `extra` > constructor argument > `RETICULUM_STORAGE_PATH` >
`core.paths.resolve_storage_path` (`config.yaml` > `RETICULUM_STORAGE_PATH` >
legacy `RETICULUM_STORAGE` > the per-profile default). For an env-enabled home
the gateway's `.env` seed lands in `extra`, so the env value is what the
transport sees.

Each client has a 32-character hex LXMF identity hash. The agent's own address is derived from the identity file under `RETICULUM_STORAGE_PATH`; read it off Sideband or the RNode display once the node announces. (The `hermes-reticulum address` command went with the archived bridge — the shim prints a pointer and exits 2.)

The shipped `plugins/reticulum/config.yaml` sets `approvals.timeout: 900` as this platform's documented default: a multi-hop LoRa path can take minutes for a prompt and answer to cross, and 300s (the Hermes default) fails closed before an AFK operator can reply.

### Clean replies on the mesh

The gateway's global defaults stream tool-progress and thinking ticks as separate one-shot LXMF messages, and Hermes renders a "Reasoning" recap panel — both are forwarded verbatim to LoRa/Sideband clients (and the progress stream can hold back the real reply). For a mesh deployment, set in `~/.hermes/config.yaml`:

```yaml
display:
  platforms:
    reticulum:
      tool_progress: false
      thinking_progress: false
  show_reasoning: false
```

These are Hermes display settings, not adapter settings. To keep them on your local CLI, run the gateway with a dedicated Hermes profile. Note that `HERMES_HOME` can name either the multiplex root (the home whose `profiles/` directory holds the other homes) or one profile's home directly (`<root>/profiles/<name>`) — set it to the home that gateway should read, and install the adapter into each home that runs it (see "Installing into a profile").

## Approvals and pre-execution gating

On the plugin path, dangerous commands go through **Hermes' own approval system** — the same one every other gateway platform uses — and `install.sh` ships `approvals.timeout: 900` so a LoRa round-trip plus an AFK operator fits inside it. The adapter also enforces the sender allowlist **before** any turn starts (deny-by-default), which is the access control most deployments need.

The inbound path drops any message whose Ed25519 signature did not validate before the allowlist is consulted. The LXMF `source_hash` is an unauthenticated header field and LXMF's router still delivers unverified messages, so hash membership only means something once the signature check has passed. A peer whose identity is not in this node's store cannot be verified and is dropped even when allowlisted. RNS learns peer keys from announces it receives and keeps them in `~/.reticulum/storage/known_destinations.db` while a path exists (about seven days after the last announce), then culls them. So a peer must have announced recently on a path this node can hear; one that has been quiet for over a week, or that only ever reaches this node through a propagation node, will be dropped until it re-announces. The drop is logged at WARNING as `unverified signature` with the reported source hash and the reason, one line per source a minute, capped at ten drop lines plus one flood summary per minute; the summary counts every packet it suppressed, carried by the first drop of the next minute.

The separate `mesh-tool-gate` plugin implements a mesh-side approve/deny gate (`/approve`, `/deny` over LXMF) for the **archived bridge's** sessions: it recognises turns by the bridge's `mesh-*` session titles and posts to the bridge's control server on port 8471. On native gateway sessions it is inert — `_is_mesh_session()` requires a `mesh-` title, and there is no control server unless the bridge is running. It is installed but not enabled by default; pass `--enable-tool-gate` (or add `mesh-tool-gate` to `plugins.enabled`) when running the archive. If you run the plugin path only, its settings below do not apply to your traffic.

The gate stacks three timeouts that MUST satisfy:

```
MESH_GATE_TIMEOUT >= HERMES_MESH_APPROVAL_TIMEOUT
MESH_GATE_TIMEOUT < plugins.hook_callback_timeout < 600
```

Hermes' hook wrapper (default 30s) fires far before a 900s gate resolves unless you raise it, and after a timeout Hermes suppresses `pre_tool_call` for the rest of the turn. Since v0.21.x the gate also refuses to start if `MESH_GATE_TIMEOUT < HERMES_MESH_APPROVAL_TIMEOUT`. Raising the gate toward 900s is pointless — the 600s hard clamp in Hermes core caps the real operator window at ~590s. A safe example for a fast link: 480/480/490. Full rationale: [docs/pre-tool-callback-timeout-issue.md](docs/pre-tool-callback-timeout-issue.md).

Optional Jev triage (`MESH_GATE_TRIAGE=allow_benign`, with an `OPENROUTER_API_KEY` or `TYPESAFE_API_KEY`) lets a classifier auto-allow routine, benign bridge tool calls before the human gate; anything sensitive, uncertain, or below `MESH_GATE_TRIAGE_CONF` (default 0.6) still escalates, and errors fail open to the human gate. `execute_code` is always human-gated: triage may deny it but never auto-allow it. Details: [docs/mesh-gate-triage-confidence-floor.md](docs/mesh-gate-triage-confidence-floor.md).

## Keeping the adapter up to date

The gateway imports the adapter **live from this checkout** — the copy in `plugins/reticulum/` under the home you installed into (default: `~/.hermes`) is a thin shim that points `sys.path` at this repo's `src/`. `bash install.sh --check` lists which homes have the adapter installed and flags ones whose marker roots no longer exist. Updating is two steps: `git pull` here, then a Hermes gateway restart to load the new code (imports bind at gateway start; there is no hot reload).

`scripts/update-adapter.sh` does the pull and tells you what the diff actually needs (a plain restart, a venv sync if dependencies moved, a re-copy if `mesh-tool-gate` changed). Full explanation: [docs/skills/updating-the-adapter.md](docs/skills/updating-the-adapter.md).

## Connecting from the mesh

Any LXMF client on Reticulum can reach the agent. Add the gateway's LXMF address as a contact or destination, then send a plain-text message.

- **RNode (primary off-grid use case)** — run Reticulum on the RNode with a LoRa interface linked to your mesh; ensure it has a path (direct LoRa or via TCP/I2P gateway peers) to the node; replies route back over the same mesh.
- **Sideband (Android / desktop)** — install [Sideband](https://github.com/markqvist/Sideband/releases/latest), configure a network interface, add the address as a contact.
- **Other LXMF clients** — NomadNet, custom Python scripts using the [LXMF](https://github.com/markqvist/lxmf) library, or any Reticulum node configured for LXMF delivery. No Sideband-specific features are required.

## The retired standalone bridge

`hermes-reticulum run` is no longer in this tree. The complete standalone bridge — install walkthrough, `run`/`address`/`status` command reference, environment variables, systemd units, and the mesh control-server gate — is preserved on branch `archive/hermes-reticulum-bridge`, annotated tag `bridge-archive-v0.3.1`. A `--depth=1` clone fetches neither ref; this restores both:

```bash
git fetch origin refs/tags/bridge-archive-v0.3.1:refs/tags/bridge-archive-v0.3.1 refs/heads/archive/hermes-reticulum-bridge:refs/remotes/origin/archive/hermes-reticulum-bridge
git show bridge-archive-v0.3.1:src/hermes_reticulum/bridge/README.md
```

The `hermes-reticulum` console script that used to start it stays as a one-sentence shim: it names that branch and tag and exits 2, so a cron job or unit left over from a bridge deployment fails loudly instead of looking healthy.

## Repository layout

This repository carries the gateway platform and the upstream bridge line without merging them:

- `main` is the release line; `dev` is the integration line where work lands first and merges to `main` for a release.
- `upstream` is the standalone-bridge line rooted at [apolosan/rns_hermes_endpoint](https://github.com/apolosan/rns_hermes_endpoint). Contributions go back there only from branches based on `upstream`; platform code never enters those PRs.

The repository is a GitHub fork of `apolosan/rns_hermes_endpoint`; the fork relationship is what lets those upstream PRs open. Ignore GitHub's "Sync fork" — the two lines are unrelated by design.

## Development

```bash
python -m venv venv && source venv/bin/activate
pip install -e ".[dev]"
python -m pytest tests/ -v
ruff check src/ tests/
```

## Security

- End-to-end encryption (Curve25519 + AES-128), forward secrecy via ephemeral links
- Ed25519 message signatures
- Access control by identity hash; deny-by-default allowlist
- Hermes' approval system gates dangerous commands, fail-closed on timeout
- The LXMF hash is public on the mesh (like a contact identifier)

## License

This project's own code is MIT — see [LICENSE](LICENSE).

It depends on two libraries, [RNS](https://github.com/markqvist/Reticulum) and
[LXMF](https://github.com/markqvist/LXMF), which are not MIT. Both ship under the
**Reticulum License** — MIT-shaped, with two extra conditions on how the software
may be used; Copyright (c) Mark Qvist (RNS headers read 2016-2026, LXMF's read
2020-2025). They are installed from PyPI at exact pinned versions — never vendored
into this repository — and their terms apply to every install of this project:

> The Software shall not be used in any kind of system which includes amongst its functions the ability to purposefully do harm to human beings.
>
> The Software shall not be used, directly or indirectly, in the creation of an artificial intelligence, machine learning or language model training dataset, including but not limited to any use that contributes to the training or development of such a model or algorithm.
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

Full text, and the authoritative source for these terms:
https://reticulum.network/manual/license.html

Neither installed wheel ships a LICENSE file — the terms reach an installed copy
through the per-file headers (`RNS/__init__.py`, and `LXMF/Utilities/lxmd.py` for
LXMF), and the package metadata's `License: Reticulum License` field. RNS also
carries third-party components under other licenses, including a vendored
`pure25519` (MIT, Copyright (c) 2015 Brian Warner and other contributors), an
i2plib copy under `RNS/vendor/i2plib`, and `RNS/Interfaces/util/netinfo.py` (MIT,
Copyright (c) 2014 Stefan C. Mueller and 2025 Mark Qvist). The RNS package
description on PyPI lists the full set of credits; the upstream repositories carry
the authoritative license files.

## Acknowledgments

- [Reticulum](https://reticulum.network) — mesh networking stack (RNode, transports, routing)
- [LXMF](https://github.com/markqvist/lxmf) — messaging protocol
- [Sideband](https://github.com/markqvist/Sideband) — LXMF client (one of many)
- [Hermes Agent](https://github.com/NousResearch/hermes-agent) — AI agent
- [rns_hermes_endpoint](https://github.com/apolosan/rns_hermes_endpoint) — the original project this was forked from; original work by Einar Cesar ([@apolosan](https://github.com/apolosan)), 2026-06-19

See [AUTHORS.md](AUTHORS.md) for the original-project boundary and where the
Hermes integration begins.
