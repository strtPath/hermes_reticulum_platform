# The Reticulum/LXMF bridge

`hermes-reticulum run` starts an LXMF router, receives a mesh message, runs one
Hermes turn, and sends the reply back over LXMF. It drives the Hermes CLI in
one-shot mode, so the agent is reachable from RNodes, Sideband, and any other
LXMF client without a central messaging server.

The same package also ships a Hermes gateway platform adapter in
`src/hermes_reticulum/plugin/`, which registers Reticulum/LXMF as a native
gateway platform.

## Layout

- `bridge/bridge.py` — owns the RNS instance, the LXM router and the identity;
  receives messages and sends replies.
- `bridge/downlink.py` — outbound pacing, sequence tracking and first-hop
  delivery tracking (ack vs propagation vs timeout sweep).
- `bridge/profiler.py` — classifies the channel from LXMF/RNS telemetry and
  selects a response profile.
- `bridge/adapter.py` — truncates and splits replies to the profile's limits.
- `bridge/hermes_client.py` — runs the `hermes chat` subprocess and parses the
  reply.
- `bridge/bridge_liveness.py` — liveness probe and systemd watchdog pings.
- `bridge/preflight.py` — startup checks for the Hermes binary, storage and
  config.
- `bridge/cli.py` — the `hermes-reticulum` entry point.
- `core/acl.py` — the access-control gate shared with the gateway adapter.
- `core/drop_log.py` — rate-limited logging for dropped inbound messages.
- `utils/` — shared helpers (`expand_path`).

## Running the bridge

```bash
hermes-reticulum run          # LXMF router; runs one Hermes turn per message
hermes-reticulum address      # print the LXMF delivery hash of the saved identity
hermes-reticulum status       # show announce and storage state
```

Configuration comes from the repository `.env` (see `config/env.example`);
`start.sh` sources it and `cli.py` loads it on startup. This release carries the
core chat path: the slash-command dispatcher, the local control endpoint and the
tool gate are not part of it yet, so incoming messages are forwarded to Hermes
as plain chat.

| Variable | Default | Notes |
|----------|---------|-------|
| `RETICULUM_DISPLAY_NAME` | `Hermes for Reticulum` | Mesh announce name |
| `RETICULUM_STORAGE` | `~/.lxmf/storage` | Identity/LXMF storage |
| `RETICULUM_STAMP_COST` | `8` | LXMF stamp cost |
| `RETICULUM_CONFIG` | *(RNS default)* | Reticulum config file path |
| `RETICULUM_ANNOUNCE_INTERVAL` | `30` | Re-announce cadence, minutes; floor 1 (below that it is a spam loop), 0 disables periodic re-announce |
| `HERMES_BIN` | *(auto-detected)* | Hermes CLI binary/path |
| `HERMES_TIMEOUT` | `300` | Seconds allowed per Hermes turn |

## Access control

The ACL is deny-by-default: only senders listed in
`HERMES_RETICULUM_ALLOWED_USERS` can interact with the agent. Set
`HERMES_RETICULUM_ALLOW_ALL=true` to open the bridge to any sender, and use
`HERMES_RETICULUM_BLOCKED_USERS` to reject specific hashes (the blocklist wins
over both other modes). Unauthorized requests get a rejection message without
invoking Hermes.

systemd units ship as `config/hermes-reticulum.service` (system) and
`config/hermes-reticulum.user.service` (user unit). Both use `Type=notify` with
a 90-second watchdog; the bridge pings `READY=1` on startup and `WATCHDOG=1`
while its liveness probe is healthy.
