# ADR-001: osctrl as the osquery server, FleetDM as documented fallback

**Date**: 2026-12-20
**Status**: Proposed (confirmed or amended at the E13 trial verdict)
**Deciders**: Tyler Stapler

## Context

The owner asked for fleet visibility across personal devices and chose the osctrl route over FleetDM. Facts from research: osctrl v0.7.1 is MIT, ships a hosted and a stdio MCP, alerting with node-inactive rules, retention knobs and Prometheus (`research/stack.md` 1.5-1.6; `research/build-vs-buy.md` section 1). It had six releases in about eight weeks and replaced AutoMigrate in 0.7.1 (`research/pitfalls.md` section 1). Its vulnerability module (`--vuln-enabled`) covers Debian/Ubuntu/RHEL, PyPI and npm but not Arch/Manjaro (`research/stack.md` headline 2). FleetDM free tier has native Linux inventory but is open-core (`ee/`) and has an open issue about Arch packages matched to unrelated CVEs (`research/build-vs-buy.md` section 1).

## Decision

Run osctrl pinned at v0.7.1 from its Compose staging stack for the onyx trial. Do not adopt FleetDM now. Keep FleetDM as the documented fallback, to be taken only when a trigger below holds after the soak window. Plain `osqueryd` with the device-owned status record (ADR-003) remains a valid exit if osctrl adds little.

## Fallback triggers (any one)

1. No acceptable pacman inventory path exists after ADR-002 is exhausted.
2. CVE matching must live in the server and the `arch-audit` plus KEV ingest proves too noisy or too costly to maintain.
3. An osctrl breaking release cannot be pinned around, or the project goes quiet (no release in about six months, INFERRED threshold).
4. Enrolling macOS or other laptops needs features osctrl lacks (for example software-install orchestration).

Not triggers: UI polish, community size.

## Alternatives considered

| Option | Rejected because |
|---|---|
| FleetDM now | Owner chose osctrl; open-core licensing; heavier stack; Arch CVE false-positive issue |
| Kolide, Zentral, Doorman, Wazuh | SaaS-only, Apple-focused or unmaintained, or an XDR stack that is overkill (`requirements.md`) |
| No server (plain osqueryd) | Loses alerting, UI and MCP; kept as an exit in the verdict gate |

## Consequences

- Version pinned, `pg_dump` before every bump, release notes read before upgrading (plan Story E12.2).
- Manjaro CVEs come from `arch-audit` (ADR-003), not from osctrl's matcher; `--vuln-enabled` stays off for the trial.
- The verdict gate (plan E13) records `GO_OSCTRL`, `GO_PLAIN_OSQUERY` or `NO_GO_FLEETDM`.
