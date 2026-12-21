# Cross-artifact consistency: fleet-osctrl (SDD Phase 4)

**Date**: 2026-12-20
**Inputs read in full**: `requirements.md`, `implementation/plan.md` (1533 lines), `design/ux.md`, `decisions/ADR-001` to `ADR-006`.
**Method**: read each artifact, then cross-checked counts and ids by command (output below). Labels: VERIFIED = command run or text opened; INFERRED = reasoned.

**Totals: 2 BLOCKER, 14 CONCERN, 13 NITPICK.**
Highest-severity finding: B1/B2, two requirements-level items with no story, test or producer (flatpak/brew inventory coverage; "osqueryd not running" alert).

## Cross-reference checks that passed (VERIFIED by command)

| Claim | Command | Result |
|---|---|---|
| plan header "13 epics, 47 stories, 93 tasks" | `grep -c '^## Epic '`, `'^#### Story '`, `'^##### Task '` | 13, 47, 93 |
| effort table rows and per-story task counts | awk over `\| E<n>.<n> \|` rows, diffed against per-story task counts | 47 rows, 93 tasks, 5780k raw, every story's count identical |
| "20 legacy `shell_capture`/`shell_ok` modules" (plan, ADR-004) | `grep -lE "shell_capture\|shell_ok" deploys/*.py \| wc -l` | 20 |
| `_sudo` in 8 files, `sudo=True` in 10 files (E2.2 evidence) | `grep -c` per file | 8 and 10; union is 10 (the eight plus homebrew and nix) |
| `main.py` 26 `run_step(` calls | `grep -cE '^\s*run_step\(' main.py` | 26 |
| glossary "4 contexts, 11 events, 28 terms" | counted by hand from the three glossary tables | 4, 11, 28 |
| UX-n ids cited by the plan exist | highest cited UX-52; `ux.md` defines UX-1 to UX-52 | consistent |
| Q ids in ADRs match plan (Q1, Q3, Q4, Q5, Q7, Q8) | read | consistent; plan Q1/Q2 = requirements OQ3/OQ4 |
| ADR-001 fallback triggers 1-4 = plan gate `NO_GO_FLEETDM` 1-4 | read | consistent |

---

## BLOCKER

### B1. In-scope "flatpak/brew/AUR coverage" has no story or test
- **Artifacts**: `requirements.md` Scope > In Scope bullet 3 ("pacman package visibility ..., flatpak/brew/AUR coverage, kernel/reboot state") vs `plan.md`.
- **Evidence**: `grep -i 'flatpak\|homebrew_packages\|brew'` over `plan.md` finds only the unrelated `homebrew.py` deploy and Brewfile lines. AUR appears once (E7.4 "AUR/foreign packages counted separately"); kernel/reboot is covered (E7.1). Flatpak and Linuxbrew coverage is mentioned only in ADR-002 option 1 as a side effect of `CORE_TABLE`. Gate line 2 and Story E7.4 judge pacman only, so Success Metric 2's "inventory quality" verdict omits two requested sources.
- **Fix**: add one AC to Story E7.4: for each of flatpak, Linuxbrew and AUR/foreign packages, record "reported / not reported / count vs `flatpak list`, `brew list`, `pacman -Qm`" in `spike-results.md`, and add it to gate line 2 evidence. Under `ATC_DUMP` or plain 5.23.1, the answer "not covered" is a valid recorded result.

### B2. Required alert "osqueryd not running" has no producer
- **Artifacts**: `requirements.md` Observability Requirements (alert conditions include "osqueryd not running"), `ux.md` 0.1 (Red state includes it), `plan.md` Observability Plan line 145 vs plan stories.
- **Evidence**: the plan lists it as an alert ("check-in absent while heartbeat alive") but no Event-Command-Policy row, no story and no AC produces it. Story E8.2 covers staleness and fixable/reboot; E8.4 covers only the `ldd` library failure (`osqueryd.healthy=false`). The one `systemctl is-active osqueryd` mention is gate line 1 sampling, and the only other one is the enrollment error row in `ux.md` 3.3. Check-in absence is indistinguishable from staleness unless something checks the unit.
- **Fix**: add a Story (or AC under E8.4) with event `OsqueryDNotRunning`: `fleet-status write` records `osqueryd.active` from `systemctl is-active osqueryd`; `fleet-notify poll` raises a red event when the record is fresh but `active=false`; add the glossary event row and a fixture test.

---

## CONCERN

### C1. Q2 / `ux.md` 3.3 promise exit 3 before pyinfra; E11.1 delivers an exception inside the deploy
- `plan.md` Q2 ("`NotImplementedError` refusal, exit 3, nothing installed"), `ux.md` 3.3 row "OS family not implemented" (exit 3) and UX-9 vs Story E11.1 AC "raises `NotImplementedError(...)` before any operation" and Task E11.1a (the preflight check list has no `os_family` check).
- A raised exception inside a pyinfra deploy is not exit 3 and happens after pyinfra starts.
- **Fix**: add an `os_family` implemented-check to `fleet-preflight` (Task E11.1a) emitting the `ux.md` 3.3 template with exit 3; keep the deploy `NotImplementedError` as the second guard.

### C2. `REMEDIES` is placed in a module that the fleet package may not import
- `plan.md` Task E6.1a ("`REMEDIES` ... next to `summarize_output` usage", Files: `deploys/osquery.py`) vs Story E2.5 boundary AC (no import of `pyinfra`, `common` or `deploys` inside `fleet/`; shims run under system `python3`) and its users: `fleet-enroll-wait` (E6.2a), `fleet-preflight` (E11.1a), `test_fleet_cli_contract.py` (E2.6, "every `REMEDIES` entry"), `ux.md` 3.3 ("every failure message comes from the `REMEDIES` data table (E6.1a)").
- A script cannot import `deploys/osquery.py` (it imports pyinfra).
- **Fix**: put `REMEDIES` in `fleet/remedies.py` (pure data), have Task E6.1a import it from there, and name it in E2.5's module list.

### C3. "Heartbeat" names three different things; the event table contradicts E8.3 and E10.1
- Event table line 49: `ConvergenceSucceeded` -> `SendHeartbeat` by the converge wrapper. Story E8.3 / Task E8.3b: `fleet-heartbeat` is its own timer pinging based on `/readyz`; Story E10.1 has no ping. Story E9.5 adds a third: `fleet-notify heartbeat` (weekly all-green toast, T10). Glossary `HeartbeatPing` defines only the external GET.
- **Fix**: remove `SendHeartbeat` from the `ConvergenceSucceeded` row (or add an E10.1 AC if a converge ping is really wanted); rename the toast one (`fleet-notify allgreen`, event "AllGreenReported") in plan and `ux.md`.

### C4. Q4 says it blocks only a live check, but E8.3 makes the status deploy fail without a URL
- `plan.md` Q4 ("Blocks the live check of Story E8.3") vs Story E8.3 AC "Absence fails loud" and Task E8.3b: with `fleet_status_enabled` and no heartbeat item, the deploy raises `MissingSecretError`. `fleet_status.py` also carries E7.2, E9.2c, E9.3c and E9.5b timers, so E7, E9 and E13 cannot deploy on onyx until the owner supplies a URL or sets `heartbeat_waived=true`. Pre-mortem failure #4 raises the same exposure.
- **Fix**: restate Q4's "Blocks" line (it blocks every `fleet_status.py` deploy unless waived) or split the heartbeat into its own deploy module/flag so `fleet_status_enabled` does not depend on it.

### C5. `NodeTag` / `TagNode` have no story
- Glossary `NodeTag` ("Assigned at enrollment"), event row `DeviceEnrolled` -> `TagNode`, `ReconcileInventory` (operator script, gated write), and E8.2's per-tag rules (`role:workstation`) vs stories: E5.3a creates tags in the environment, nothing assigns them to a node; E6 and E11 have no tagging step; `tag_node` is a denied MCP write tool.
- **Fix**: add an AC and task under E6.3 / E11.1 (a gated `osctrl-cli` tag step from the interface matrix, idempotent), or drop `NodeTag`, `TagNode` and the per-tag alert rules.

### C6. Toast T10 exists only in `plan.md`; `ux.md` tests stop at T9 and call the weekly toast a "proposal"
- `plan.md` E9.3 ("T1 to T10"), E9.4 `ACTION_COMMANDS` ("T1 to T10"), E9.5 (T10 text) vs `ux.md` 4.1 (T1 to T9, no T10), UX-15 ("T1 to T9"), S7 ("optional weekly ... (proposal)"), G10.
- A requirement-free addition (see C12) is promoted to a committed story, and its copy, urgency and UX-15/16/17 limits are not in the design.
- **Fix**: add T10 to `ux.md` 4.1 and extend UX-15/16/17 to T10; or demote Story E9.5's weekly toast to optional.

### C7. `ux.md` sections 5, 10 and 11 are stale after the repair passes
- `ux.md` line 209 ("`review` and `ack`/`serve-webhook` exist in plan E9.3") and G3 (line 479): the plan removed `serve-webhook` and added `poll` (E8.2a, E9.3c; "no webhook listener"). G1, G3, G4, G5, G6, G7, G10, G12 in section 10 and items 1 to 3 and 7 in section 11 describe plan defects that the "UX alignment pass" repair log says are resolved. A reader of `ux.md` alone sees live contradictions.
- **Fix**: add a "Status" column to section 10 and 11 (resolved by plan story id) or move them to a history appendix; fix line 209.

### C8. E8.4 osqueryd-library alert differs from toast T8 and uses a different notifier
- `plan.md` Story E8.4 ("`[X] osqueryd cannot load libraries; rebuild with: local-repo-build osquery ...`", raised from `system-update-watch`'s post-update path) vs `ux.md` 4.1 T8 (body `{device}: run ldd /usr/bin/osqueryd. Likely a partial upgrade.`, raised by `fleet-notify`, critical, repeat cadence). Two wordings and two notification state stores for one condition.
- **Fix**: make E8.4 set `osqueryd.healthy=false` only and let `fleet-notify` render T8; add the `local-repo-build` hint to T8's body only when the `[stapler]` build is in use, and update `ux.md` T8.

### C9. Wave plan puts E8 and E9 in parallel; the dependency diagram makes E9 wait for E8
- `plan.md` Dependency Visualization edge `E8 --> E9` (and `E4q --> E9`) vs "Critical path in agent waves": "Wave 6 {E8, E9.1 to E9.4, E10 in parallel}".
- **Fix**: move E9.2 to E9.4 to a later wave than E8, or drop the edge if only E8.2c's `stale_state` is needed (then state that E9.3c waits on Task E8.2c only).

### C10. Success Metric 4 text no longer matches how it is delivered
- `requirements.md` Success Metric 4 ("through osctrl's MCP endpoint") and the "Corrections" paragraph vs ADR-006 decision 4, plan E9.1/E9.2: record-level MCP reads are denied to Claude, `fleet_stats` is counts only, and the fixable-CVE answer comes from the local briefing. The MCP contributes aggregate counts only. The plan documents this honestly, but the requirement still reads as an MCP answer and the traceability row (E9.1, E9.2, gate 4) does not say so.
- **Fix**: amend Metric 4 to "answered by Claude from the validated briefing plus aggregate `fleet_stats` over the read-only MCP".

### C11. Shim rule is contradicted by task Files lists
- `plan.md` Story E2.5 final AC (script = shim of at most 25 lines; logic in `bootstrap-pyinfra/fleet/<module>.py`) vs Task E7.1a ("Python script with `CommandRunner` port, `build_status_record()`, `write_atomic()`", Files: `stapler-scripts/fleet-status` only), E6.2a, E9.2a, E10.1a, E11.x which also list only the script. The generic rule covers them, but an implementer following the task text writes the logic in the extensionless script, outside ruff and mypy (the exact defect A4 fixed).
- **Fix**: add the `fleet/<module>.py` file to each such task's Files line, or put one sentence in each epic header repeating the rule.

### C12. Traceability covers only the five Success Metrics; enabling work and a few stories trace to no requirement
- `plan.md` "Requirements traceability" (5 rows) vs requirements In Scope (inventory, convergence, enrollment procedure, trial hosting) and stories E1.0, E1.1, E2.3 to E2.6, E9.5, E3 (the five-deploy verification is mentioned only as a risk and wall-clock blocker). Most are justified in the Tech Debt Disposition, which supports the repo changes, but E1.1 (gitleaks on every machine's Brewfile) and E9.5 (weekly toast) have no requirement. Also Metric 3 ("a new laptop can be enrolled") is verified only with a fixture (gate 10); the plan says so.
- **Fix**: add rows for the In Scope bullets and an "enabling" tag with the requirement each supports (E1.1 -> Risk Control "secrets in 1Password, never in git"); mark E9.5 as owner-optional.

### C13. Environment name: `personal` vs the upstream staging stack's `staging`
- Glossary `OsctrlEnvironment` ("named `personal`; single environment for the trial"), E5.3a (creates `personal`), `ux.md` T5 vs E5.2 ("refuses to start if the `staging` environment already exists with a different host"), ADR-005 (upstream Compose **staging** stack, compose project `osctrl-staging`).
- INFERRED: the staging stack bootstraps a `staging` environment, so the trial has two environments, contradicting "single environment".
- **Fix**: in Task E4.2e record which environment the staging stack creates; either rename the glossary term to that name or state that `staging` is deleted/unused and why.

### C14. Procedure doc owners and scope do not cover what other artifacts point to
- ADR-006 consequence and `ux.md` 6.3 ("Re-issue per `docs/fleet-osctrl.md`") and 2.2 (admin reset) require a token re-issue / JWT rotation section; Task E11.1c's scope is "checklist, enrollment steps, remedies, decommission, server move". Also E5.5b "(Task E11.1c extends the same file)" vs E11.1c "Write `docs/fleet-osctrl.md`".
- **Fix**: add "token and secret rotation" to Task E11.1c and change its verb to "extend".

---

## NITPICK

- **N1**: wrong cross-references in `plan.md`: Task E9.2a "renders Markdown per `ux.md` section 7" (section 7 is the S6 drift handoff; the briefing is S7 in section 8); glossary `FleetHealth` cites "`ux.md` section 2" (S1 web UI; the state vocabulary is section 0.1).
- **N2**: Story E2.5 says "the eight `fleet-*` CLIs"; the plan names 11 (`grep -oE 'stapler-scripts/fleet-[a-z-]+'`: briefing, converge, decommission, enroll-wait, heartbeat, notify, preflight, reconcile, secrets-init, status, trial-report).
- **N3**: Dependency Visualization gate (2) lists E5.5 among the tasks E4.2e gates; Task E4.2e's own "Gates ..." list omits E5.5.
- **N4**: ADR-002 option 1 accepts a count "within 2" of `pacman -Qq | wc -l`; Story E7.4 requires only "at least ... minus 2" (one-sided).
- **N5**: gate line 3 evidence names `get_node` outputs, while ADR-006 and E9.1 deny `get_node` to Claude. Clarify it is the owner's own use, not a Claude session.
- **N6**: UX-26 lacks a mapping for the `Open fleet status` action used by T1/T1r (plan `ACTION_COMMANDS` has it); `ux.md` S4 omits `poll`, `event` and `heartbeat` subcommands that the plan adds.
- **N7**: notification event ids (`fixable_kev`, `reboot`, `stale_amber`, `stale_red`, `root_drift`) are not mapped to glossary event names (`FixableFindingDetected`, ...); no id exists for a non-KEV fixable finding although T2 has a non-KEV case.
- **N8**: field-name drift: glossary `PatchState.pending_updates` and the ATC table column `pending_updates` vs record path `patch.pending` (E7.1).
- **N9**: ADR-005 lists forwards 9443 and 9444 only; the plan adds an admin-UI forward (E5.5). ADR-006 writes `mcp.enabled=false`, plan E5.3a writes `--mcp-enabled`. Same setting, two spellings.
- **N10**: ADR-002 has no "Outcome" field yet; Task E4.2d edits "Status and Outcome fields". Add an empty `Outcome: pending (E4.2d)` line.
- **N11**: superseded task ids remain in the plan's historic repair logs (`E4.2g` at the UX-pass table rows G7, G12 and the UX recount line); the iteration-2 log explains it, so keep, but a one-line "superseded" note on those rows avoids a false grep hit.
- **N12**: `ux.md` UX-41 to UX-46 details (decommission step tags and `unknown device` exit 3, upgrade exit codes and "nothing was upgraded", `[OK] inventory and osctrl agree (N devices)`, `fleet-status show` line format of S8) are not in the ACs of E11.2, E11.3, E12.1, E12.2 or E7.1; only the shared CLI contract (E2.6) covers them generically.
- **N13**: size band: requirements say Medium-Large (0.5-15M CU); plan says Large with the total (14,964k) at the 15M edge. Consistent but one overrun moves it out of the stated band.
