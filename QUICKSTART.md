# QUICKSTART — Hermes for Reticulum

> **Which path is this?** This guide covers the supported path: the Hermes gateway plugin (`src/hermes_reticulum/plugin/`), which runs Reticulum/LXMF as a native Hermes platform inside the gateway process. The standalone bridge (`hermes-reticulum run`) is retired: its complete tree and quickstart are archived on branch `archive/hermes-reticulum-bridge`, tag `bridge-archive-v0.3.1`, and the console script is a one-sentence shim that points there.

**Goal:** run an AI agent on your Reticulum mesh in under 10 minutes.

**Outcome:** any LXMF client — an off-grid [RNode](https://github.com/markqvist/Reticulum) on LoRa, [Sideband](https://github.com/markqvist/Sideband) on your phone, NomadNet, or a custom Python app — can send a message to your gateway and receive a Hermes Agent reply. Mesh clients do not need direct internet. The gateway node (often a VPS or home server) holds the uplink to LLM APIs.

**Who this guide is for:** developers and architects who already know Reticulum basics and want the fastest path from zero to a working LXMF endpoint.

## Before you start (5W2H checklist)

| Question | Answer for this guide |
|----------|----------------------|
| **What** are you building? | A Hermes gateway platform that dispatches mesh LXMF traffic to the agent |
| **Why** now? | To give off-grid nodes AI capability without custom gateway code |
| **Who** sends messages? | Your RNode, Sideband install, or any LXMF peer you allowlist |
| **When** does it run? | As soon as the Hermes gateway starts with the plugin enabled and Reticulum has mesh paths |
| **Where** does it live? | A Linux/macOS host with Python 3.11+ — VPS, home server, or mesh gateway |
| **How** do you validate success? | A mesh client message reaches the gateway; Hermes reply returns over LXMF |
| **How much** setup? | ~10 minutes: `install.sh`, two Hermes settings, one allowlist entry |

## Prerequisites

- Linux or macOS with Python **3.11+**
- [Hermes Agent](https://github.com/NousResearch/hermes-agent) installed and responding:

```bash
hermes chat -q "reply with OK only"
```

- (Optional) VPS with port **37428/TCP** open in the firewall, if internet-connected Reticulum peers should reach your node

## 1. Clone and install

```bash
git clone https://github.com/strtPath/hermes_reticulum_platform.git
cd hermes_reticulum_platform
bash install.sh
```

`install.sh` creates the venv (RNS/LXMF live there), prepares `~/.lxmf/storage` (an empty directory the adapter does not use), copies `config/reticulum.conf` to `~/.reticulum/config` when it does not exist yet, installs both Hermes plugins (`reticulum`, `mesh-tool-gate`) into `~/.hermes/plugins/` — the **default home** — and adds `reticulum` to `plugins.enabled` in that home's `config.yaml`. The `mesh-tool-gate` is copied but left off by default; pass `--enable-tool-gate` to opt in. Installing into a different Hermes home is covered under "Installing into a profile" below.

Hermes directory plugins are opt-in: a copied plugin only loads when its name is listed under `plugins.enabled`, so this step is not optional — and the gateway must be **restarted** afterwards before anything takes effect.

If several Pythons are installed, `install.sh` selects the venv interpreter from `hermes`'s `#!` line, else `python3.13`/`3.12`/`3.11`/`3` on `PATH`; pass `--python <value>` (a path containing `/` or a command name on `PATH`, resolved to an absolute path — parent directory canonicalized) or set `HERMES_RETICULUM_PYTHON` to choose another (`--python` wins; refused with `--global`, where the env var is ignored). It must be Python 3.11+. When the gateway loads the plugin, the shim logs one WARNING per process if the venv's Python minor differs from the gateway's.

### Installing into a profile

The steps above target the default Hermes home. To install into a named profile's home instead:

```bash
hermes profile create p2
bash install.sh --hermes-home "$HOME/.hermes/profiles/p2"
```

The flag beats the `HERMES_HOME` env, which beats the default home. A named home that does not exist yet is refused by name — create the profile first, then install. The checkout's `venv/` and `src/` are shared; each home gets its own plugin shim, `venv_path.txt` and config entries. Confirm which homes point at this checkout with the read-only drift report, `bash install.sh --check`. Run installs and `--check` outside live turns: a re-run rewrites the venv the live gateway imports the adapter from, and the restart that follows ends the live session (in-flight chats end).

### More than one profile on one machine

Each Hermes home that enables the platform needs its own storage path, a display name you choose and an allowlist before it first connects. On a TTY, `install.sh` sweeps the root home and its `profiles/*`, classifies each home, and offers the ones that need work — all, choose each, or none. Only the homes you accept get the `# Reticulum` block in their `.env` and the `reticulum` entry in `plugins.enabled`; the gate is opt-in with `--enable-tool-gate`.

A worked two-profile example, with placeholders where the hashes go:

```bash
bash install.sh                                   # default home: accept the offer, type a name
bash install.sh --hermes-home "$HOME/.hermes/profiles/p2"   # second profile, same flow
```

```bash
# after accepting, each home's .env carries its own values
RETICULUM_STORAGE_PATH=$HOME/.hermes/profiles/p2/.reticulum-gateway/storage
RETICULUM_DISPLAY_NAME="Mesh Agent p2"
HERMES_RETICULUM_ALLOWED_USERS=<lxmf-hash-of-the-client>
```

A shared storage path is an identity collision, not a convenience: the second registration wins, the first profile's owner is silently deny-called with no rejection, and the contact name flaps hourly as both adapters re-announce. Give the second home a **fresh** identity — a new path, a new name, and tell peers the old address is dead. Never copy the shared storage directory. The installer prints those rotate-fresh steps and names the home that keeps the shared identity, including when it gives a keyless profile a path of its own. `install.sh --hermes-home <home> --enable-mesh --announce-name "<name>"` is the way back onto the mesh for a home that was copied, parked or switched off.

The limit: A31 removes the hijack, not the silence. A profile installed with an empty allowlist still denies every peer and sends no rejection.


## 2. Configure the Hermes profile

The adapter runs inside the gateway and reads the **Hermes profile's** environment — never this repository's `.env`. Set in `~/.hermes/.env`:

```bash
# Required for env-only enablement; a plugins.enabled home registers
# silently without it.
RETICULUM_DISPLAY_NAME="My Mesh Agent"

# LXMF hash of your mesh client (deny-by-default)
HERMES_RETICULUM_ALLOWED_USERS=YOUR_LXMF_HASH_HERE
```

**Why allowlist?** Unknown senders are rejected before reaching Hermes. Add the 32-character hex hash from your RNode identity, Sideband (Settings → Identity), or any client that will talk to the agent. `HERMES_RETICULUM_ALLOW_ALL=true` exists — set it only if you mean it.

Optional env keys the adapter honours: `RETICULUM_ANNOUNCE_INTERVAL`, `RETICULUM_STORAGE_PATH`, `RETICULUM_RNS_CONFIG_PATH`, `RETICULUM_REQUIRE_SHARED_INSTANCE`, `RETICULUM_HOME_CHANNEL`.

If you prefer gateway config over `.env`, `display_name` and `announce_interval`
also work as keys under `platforms.reticulum:` in `~/.hermes/config.yaml` —
the display name there enables the platform on its own. `.env` values win on
conflict.

## 3. Tame the progress stream (recommended)

The gateway's global default streams tool-progress and thinking ticks as separate one-shot LXMF messages — fine on Telegram, ruinous on a LoRa link (and it can hold back the real reply). In `~/.hermes/config.yaml`:

```yaml
display:
  platforms:
    reticulum:
      tool_progress: false
      thinking_progress: false
  show_reasoning: false
```

`install.sh` already ships `approvals.timeout: 900` for the mesh (the gateway default of 300s fails closed before a LoRa round-trip plus an AFK operator can answer). If you hand-edited config instead, keep it. If you also run `mesh-tool-gate` with custom gate timeouts, read the timeout-alignment rule in [README.md](README.md) before changing anything.

## 4. Adjust Reticulum (if needed)

File: `~/.reticulum/config` (or `config/reticulum.conf` in the repo as reference). The adapter shares this Reticulum instance; interfaces are configured here.

**TCP Server** — listens for connections on your machine (typical for a VPS node):

```ini
[[TCP Server Interface]]
  type = TCPServerInterface
  enabled = yes
  listen_ip = 0.0.0.0
  listen_port = 37428
```

**TCP Client** — connects to an existing mesh peer (optional; links off-grid nodes to internet gateways):

```ini
[[TCP Client]]
  type = TCPClientInterface
  enabled = yes
  target_host = YOUR_MESH_PEER_HOST
  target_port = YOUR_MESH_PEER_PORT
```

Firewall (example):

```bash
sudo ufw allow 37428/tcp
```

## 5. Start the gateway

```bash
hermes gateway restart   # or: hermes gateway start
hermes gateway status    # reticulum should appear as an enabled platform
```

At startup the adapter announces on the mesh. Read the agent's **LXMF address** (32-character hex hash) off Sideband or the RNode display once the node appears. This is the contact address mesh clients use to reach your agent. (`hermes-reticulum address` went with the archived bridge; the shim prints a pointer and exits 2.)

## 6. Connect from the mesh

Pick the path that matches your deployment.

### Option A — RNode (off-grid, primary use case)

1. Ensure your RNode Reticulum instance has a path to the gateway (LoRa mesh and/or TCP/I2P peers)
2. Send an LXMF message to the gateway hash from your RNode/LXMF tooling
3. The reply routes back over Reticulum — no internet required on the RNode itself

**Success signal:** you receive a Hermes reply on the RNode after one or more mesh hops.

### Option B — Sideband (mobile / desktop)

1. Install [Sideband](https://github.com/markqvist/Sideband/releases/latest)
2. Configure a network interface (TCP to gateway IP:37428, or LoRa)
3. Add the gateway LXMF address as a **contact**
4. Send a test message

**Success signal:** Sideband shows an agent reply within your configured Hermes timeout.

### Option C — Any other LXMF client

Use the same address with NomadNet, custom LXMF scripts, or any Reticulum peer — no Sideband-specific setup required.

## Quick verification

- `hermes gateway status` — reticulum platform listed and enabled
- The node announces on the mesh (its LXMF hash shows up in Sideband or on the RNode display) — this needs a display name; a node without one registers silently
- A message from an allowlisted hash gets a reply; one from an unknown hash gets the automated rejection (or silence, per your ACL config)

If nothing announces, check in order: is `reticulum` in `plugins.enabled`? Is `RETICULUM_DISPLAY_NAME` set in the Hermes profile env? Without it an env-only setup does not register; a `plugins.enabled` home still runs, but silently — it registers and does not announce. Does `~/.reticulum/config` have at least one working interface?

## Common issues

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Platform missing from `hermes gateway status` | Plugin not in that home's `plugins.enabled`, or no `RETICULUM_DISPLAY_NAME` for an env-only setup | Re-run `install.sh` naming the home (`--hermes-home <home>`; `install.sh --check` reports which homes are stale), or add both yourself; restart the gateway |
| Message ignored, no reply | Sender not allowlisted (deny-by-default) | Add client hash to `HERMES_RETICULUM_ALLOWED_USERS` |
| Allowlisted client rejected; log says `unverified signature` | The peer's key is not in this node's store, so the signature cannot be checked | Have the client announce on a path the gateway can hear. Keys live in `~/.reticulum/storage/known_destinations.db` while a path exists (about 7 days after its last announce), then RNS culls them; a peer that only reaches you through a propagation node has no path here and will keep being dropped |
| Client won't connect | No Reticulum path or blocked port | Check mesh peers, IP, port 37428, firewall, LoRa links |
| Mesh floods with tiny status messages | Global `display.tool_progress` streaming onto a one-shot link | Set the per-platform overrides in step 3 |
| LXMF identity error | Corrupted local identity file | Stop the gateway, then delete `<RETICULUM_STORAGE_PATH>/gateway_identity` (and `gateway_identity.lock` if present) — default `<home>/.reticulum-gateway/storage`, not `~/.lxmf/storage` — **only** if you can regenerate contacts; a new identity changes the node's LXMF address |
| Replies stop after a code update | Gateway imports the adapter live from this checkout; imports bind at start | `git pull` here, then `hermes gateway restart` (see [docs/skills/updating-the-adapter.md](docs/skills/updating-the-adapter.md)) |
| `No module named 'LXMF'` at gateway start | The plugin's venv is missing or `venv_path.txt` was hand-pointed at a checkout without deps | Re-run `install.sh` for that Hermes home (it builds the venv and rewrites `venv_path.txt`); `install.sh --check` reports drift between homes |
| Gateway runs an older adapter than the checkout | `venv_path.txt` points at a stale or deleted directory (an old scratch venv keeps working silently) | `install.sh --check`, re-run `install.sh` for the affected home, restart the gateway |
| First connect dies with `KeyError: Attempt to register an already registered destination.` (host with no shared `rnsd`) | RNS >= 1.6 starts the transport daemon inside `RNS.Reticulum()`; the adapter's extra `Transport.start()` re-registered the daemon's internal destinations | Upgrade to a build with the owner guard (PR #28). Workaround until then: run `rnsd` and let the adapter attach to the shared instance |
| Reconnect loop with escalating backoff after a partially failed connect | The first attempt left the delivery destination registered on the reused RNS instance; every retry collided on re-registering it | Same fix as above: stale registrations are now deregistered before re-registering |
| Enabling a second profile on the same host | The home has no storage path, no announce name, or no allowlist yet | Checklist before the first connect: a distinct `RETICULUM_STORAGE_PATH`, a display name you chose, and `HERMES_RETICULUM_ALLOWED_USERS`. `install.sh --hermes-home <home>` offers the `.env` block and writes it when you accept; `install.sh --hermes-home <home> --enable-mesh --announce-name "<name>"` brings a copied, parked or switched-off home back onto the mesh. Rename the copied home as well as the announce name — the installer will not rename a Hermes home for you |
| `RETICULUM_REQUIRE_SHARED_INSTANCE=1` but nothing connects | No `rnsd` actually running on that machine — the platform refuses to build its own stack | Unset the var (embedded mode starts its own stack), or start `rnsd` first |
| Second Hermes profile on the same host never announces, or steals the first one's identity | Profiles shared one `RETICULUM_STORAGE_PATH` (same identity/destination) or had no per-profile storage | Give each profile its own storage: `install.sh --hermes-home ~/.hermes/profiles/<name>` offers a scoped `.env` block with a distinct path and writes it when you accept; never reuse one storage dir across profiles. If two homes already resolve one path, give the second a fresh identity — do not copy the shared directory — and tell peers the old address is dead |

## Next steps

- Architecture, gate timeouts, security: [README.md](README.md)
- Adapter design spec: [docs/specs/adapter/spec.md](docs/specs/adapter/spec.md)
- Retired standalone bridge (`hermes-reticulum run`): archived on branch `archive/hermes-reticulum-bridge` at tag `bridge-archive-v0.3.1` — `git show bridge-archive-v0.3.1:src/hermes_reticulum/bridge/README.md`
- Contribute or run tests: `pip install -e ".[dev]" && pytest tests/ -v`

When your first off-grid message gets a reply, you have a production-ready pattern: **mesh transport on the edge, AI reasoning at the gateway.**
