# ADR-003: Device-owned status record, mirrored by osquery (no push)

**Date**: 2026-12-20
**Status**: Proposed
**Deciders**: Tyler Stapler

## Context

Pending updates, fixable CVEs, reboot state and last converge SHA are not osquery tables. The existing timers write no machine-readable output: `security-updates-check` only echoes a line and toasts, and `system-update-watch` keeps announcement state only (`research/architecture.md` headline 4; `research/features.md` headline 3). osquery core has no file-contents table (`research/stack.md` 2.3, option 4), so a JSON file cannot be read directly; `auto_table_construction` (ATC) over SQLite is the lowest-code route but is unverified on 5.23.1 (`research/features.md` 2.1, INFERRED).

## Decision

1. **The device owns the fact.** One script `stapler-scripts/fleet-status` writes `status.json` (schema 1) atomically (temp file plus rename), single writer under `flock`. It reads existing outputs (`checkupdates`, `arch-audit --upgradable`, kernel comparison shared with `security-updates-check`, `system-update-watch` state) instead of re-deriving them.
2. **osctrl mirrors, never owns.** osquery reads a derived SQLite file through ATC; a scheduled query (`fleet_status`) returns it. Fallbacks, decided by spike E4.2b: `prometheus_metrics` against a local text endpoint for numeric fields; an extension only as a last resort.
3. **Fixable means host-branch fixable.** A finding is a `FixableFinding` only if `arch-audit --upgradable` lists it and `checkupdates` shows the fix version pending at or above the tracker's fixed version; otherwise `KnownNoFix` (briefing only, no toast). This handles Manjaro lagging Arch (`research/pitfalls.md` section 3).
4. **KEV is an overlay**, not a matcher (ingest, never reimplement matching).
5. Staleness of the record itself (`written_at`) is checked server-side so a stuck writer differs from a stuck `osqueryd`.

## Alternatives considered

| Option | Rejected because |
|---|---|
| Timers push to the osctrl API | Second auth path on every device, bypasses UI/MCP/baselines, not replayable (`research/architecture.md` 2.2 option C) |
| Rely on osquery tables only | Cannot express pending updates, KEV priority or last converge (`research/build-vs-buy.md` section 5) |
| `curl` table against a local HTTP server | Extra listener and attack surface (`research/features.md` 2.1) |

## Consequences

- Same record works with no server (plain-osqueryd exit in ADR-001).
- Reader refuses unknown schema majors; fields carry ages so consumers never present stale data as current.
- A device's `status.json` is local to it. Another device's record (for example laptop-2's pending reboot or `osqueryd` down) reaches the briefing host on onyx only as the mirrored scheduled-query result in osctrl, read over the read-only REST token; if spike Q8 finds node results unreadable that way, the device row is GREY with `not available`, never GREEN (plan Story E9.2, `ux.md` UX-59).
- ATC permissions (user-owned path vs root-readable directory) are decided by the spike.
- The record is advisory: a user-writable file read by root `osqueryd` lets that user feed rows into osctrl. Every consumer parses it at the boundary with bounded sizes and value validation (`fleet.allowlist`), or the export moves to a root-owned path.
