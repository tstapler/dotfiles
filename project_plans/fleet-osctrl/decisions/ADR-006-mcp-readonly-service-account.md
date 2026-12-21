# ADR-006: Read-only MCP via stdio service account, field allowlist in the briefing

**Date**: 2026-12-20
**Status**: Proposed
**Deciders**: Tyler Stapler

## Context

osctrl's MCP has read tools (`fleet_stats`, `search_nodes`, `get_node`, `list_queries`, `get_query_results`, alert and baseline reads) and write tools only when writes are enabled (`run_query`, `tag_node`, `expire_query`, ...). `run_query` is a write tool, so ad hoc questions cannot be answered read-only; no read tool returns scheduled-query results (INFERRED, spike Q8). The token's permissions are the only boundary: the MCP layer has no authorization of its own. Fleet data (hostnames, package names, query rows) is untrusted model context (`research/stack.md` 1.5; `research/pitfalls.md` section 1; `research/features.md` headline 4).

## Decision

1. **Transport**: standalone stdio `osctrl-mcp` (no listening socket), pinned release asset with checksum, token supplied through `OSCTRL_API_TOKEN` via `op run` (never a flag, visible in the process list). The hosted `/api/v1/mcp` endpoint stays disabled (`mcp.enabled=false`). Accepted trade-off: the hosted mode audits every call, the stdio mode does not; osctrl's API handler rows and the briefing logs are the record.
2. **Account**: osctrl user `mcp-agent`, `--user` (read) permission on environment `personal`, no admin, no query-level permission, `--allow-writes` never set. The token lives in 1Password.
3. **Answers come from sanitized data**: scheduled results reach Claude only through `fleet-briefing`, whose `FieldAllowlist` (in `fleet.allowlist`, not in the MCP) validates VALUES as well as field names: hostnames, package names and versions must match `^[A-Za-z0-9@._+:~-]{1,64}$`, CVE ids a strict CVE pattern, os and role closed sets; anything else becomes `<invalid>` and is counted. Code spans are presentation, not the defence. The briefing never states "all clear" with stale or missing data and distinguishes none, not-yet and no-access. Amendment (re-review round 1): rules are applied with `re.fullmatch` (Python `$` accepts a trailing newline); the charset is only the first gate, followed by per-field rules (hostname must be an inventory `DeviceName`, package name must be known to the device package database, version allows at most one hyphen before a numeric pkgrel); shape and membership bound syntax and provenance, not meaning, so node-derived values are also emitted only inside a `BEGIN UNTRUSTED DATA` / `END UNTRUSTED DATA` fence that the skill treats as data. Residual risk accepted: a real package with an instruction-shaped name.
4. **Success Metric 4** is met from the briefing plus the aggregate-only `fleet_stats` tool, not from `run_query` and not from record-level reads. `get_node`, `search_nodes`, `list_queries`, `get_query_results` and alert/baseline reads return raw node-controlled text into a session that also has Bash and file tools, so they are denied client-side (`permissions.deny` shipped with the MCP entry; the MCP itself has no field allowlist) and the skill forbids them. A poisoned-fixture test covers the path (plan E9.2b, gate line 4). Amendment: the deny rules live in a tracked template (`.config/mcp/osctrl-mcp.permissions.json`) and bind only sessions that load the owner-merged `~/.claude/settings.json` (user scope, untracked); `fleet_stats` is allowed only if its response is integers over closed keys (plan Story E9.1), otherwise it is denied too. Claude can still read the local `status.json` through Bash or Read, so the writer validates that file at write time (plan Story E7.1).
5. Any write (tagging, ad hoc query) requires the owner to enable writes on a separate, short-lived token and confirm each call.

## Alternatives considered

| Option | Rejected because |
|---|---|
| Hosted `/api/v1/mcp` | Extra listener and token handling; benefit (audit rows) is minor for one operator; revisit if a second user appears |
| Enable `allowWrites` for a trusted operator token | Prompt injection through fleet data could then run SQL as root on nodes |
| Own MCP wrapper that filters fields | Duplicates upstream and its permission model (`research/build-vs-buy.md` section 6); revisit only if Metric 4 needs record-level questions |

## Consequences

- If spike Q8 shows scheduled results are readable by a read tool, the briefing may use it; the account still has no query-level permission unless the spike proves that tool is safe.
- JWT secret rotation invalidates the MCP token; the rotation runbook lives in `docs/fleet-osctrl.md` (plan E11.1c).
- Claude transcripts persist inventory; fleet output is not pasted into notes (`research/pitfalls.md` section 5).

## Amendment 1 (Phase 4 patch pass): entry committed disabled

Pre-mortem failure 10: `llm-sync` mirrors `.config/mcp/mcp-servers.json` to other agent targets, while the deny rules exist only in `~/.claude/settings.json` after an owner step. Decision: the `osctrl-mcp` entry is committed with `"disabled": true` (supported by the llm-sync loader, `stapler-scripts/llm-sync/AGENTS.md:124`) and enabled only in the same owner step that merges the deny rules (plan Task E9.1c, OWNER STEP E9.1d); `test_mcp_permissions.py` fails, not skips, when the entry is enabled and the deny rules are absent. Metric 4 is met from the briefing plus aggregate `fleet_stats` (requirements Success Metric 4 amended to match).
