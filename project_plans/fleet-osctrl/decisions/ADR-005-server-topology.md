# ADR-005: Server on onyx for the trial, behind tailscale serve, designed to move

**Date**: 2026-12-20
**Status**: Proposed; long-term host is an open owner decision (plan Unresolved Question Q1)
**Deciders**: Tyler Stapler

## Context

Only `onyx` is online on the tailnet; four Linux nodes have been unseen for 600-900 days (`requirements.md`). A server on the monitored host cannot report that host down, and Docker volumes on a reinstallable desktop are not durable (`research/architecture.md` 1.1, `research/pitfalls.md` section 3). osctrl cannot run on Cloudflare Workers with D1 (Go services, Redis hard dependency) and Cloudflare Tunnel or Containers would put the enrollment endpoint on public infrastructure (`research/architecture.md` 1.2). Tailnet HTTPS is not enabled (`CertDomains: None`, `research/stack.md` headline 4).

## Decision

1. **Trial**: osctrl v0.7.1 via the upstream Compose staging stack in `~/.local/share/osctrl`, ports published on `127.0.0.1` only, never `0.0.0.0`, and reached from the tailnet through `tailscale serve --bg --tcp=<port> tcp://127.0.0.1:<port>` (raw TCP, so osctrl's own certificate reaches the agent). `tailscale serve` 1.106.6 has no bind-address option (VERIFIED with `tailscale serve --help`), and binding Docker to `tailscale0` would race `tailscaled` at boot. Funnel off; rollback removes only osctrl's entries (`serve --tcp=<port> off`), never `serve reset`; console and file explorer off; no `docker.sock` mount.
2. **Relocatable by construction**: agents address the server only by the inventory `osctrl_url` (stable MagicDNS name), never `localhost`; one Compose project; encrypted nightly `pg_dump` into restic plus a tested restore drill. Moving = restore dump, serve on the new host, change `osctrl_url`, re-run pyinfra (plan E12).
3. **Certificate**: self-signed pinned through `--tls_server_certs` by default; `tailscale cert` variant if the owner enables HTTPS (Q3). `OSCTRL_INSECURE` is never used.
4. **Self-monitoring**: an external heartbeat (healthchecks-style URL from 1Password, vendor-agnostic, Q4) which pings success only while `/readyz` passes and pings `/fail` when it does not, so timer silence means the host is down and a `/fail` means osctrl is down (plan E8.3). The deploy fails loudly when the URL is absent; a waiver makes trial gate line 12 `UNPROVEN` and blocks `GO_OSCTRL`.
5. **Post-trial target** is a small always-on tailnet host, subject to Q1; this ADR does not choose it.

## Alternatives considered

| Option | Rejected because |
|---|---|
| Always-on host now | None exists; hardware or VM cost; one more machine to patch |
| Native Arch `osctrl` packages | Installs PostgreSQL, Redis and nginx system-wide on a workstation; not disposable (`research/architecture.md` 1.1) |
| Cloudflare Workers/D1, Tunnel, Containers | Incompatible with the stack or violates no public exposure |
| Podman quadlets | No upstream support; viable post-trial |

## Consequences

- Until a second device enrolls, staleness detection is unproven; the verdict gate labels it `UNPROVEN (simulated)`.
- Tailnet ACL tags (`tag:osctrl`, `tag:fleet`) are recommended but not applied from automation (Q5).
- Data on onyx is treated as disposable except users, alert rules and saved queries, covered by backups.

## Amendment 1 (Phase 4 patch pass): forward only the agent port

Decision 1 above forwarded 9443 and 9444 (and plan Story E5.5 added the admin UI). Pre-mortem failure 9: that exposes the admin console and API, which can issue queries to a root agent, to every tailnet node (11, including stale ones) behind one password. Revised: only the agent TLS port 9443 is forwarded with `tailscale serve --tcp`; 9444 and the admin UI stay on `127.0.0.1` for the trial because the server and the owner are both on onyx. Inventory keys `osctrl_api_url` and `osctrl_admin_url` hold the loopback addresses. A second off-host device or a server move adds an owner-run forward for the API (plan Task E11.1c, Q5). Rollback is the single `tailscale serve --tcp=9443 off`. Owner step E5.2b prunes stale tailnet devices first.
