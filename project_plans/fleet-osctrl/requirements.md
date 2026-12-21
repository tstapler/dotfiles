# Requirements: fleet-osctrl

**Date**: 2026-12-20
**Type**: new service (personal infrastructure) layered on existing pyinfra provisioning
**Complexity**: 3 — system design (new project, multiple epics, external integration with osctrl/osquery)

## Problem Statement

Tyler owns several personal devices but has no single view of their state. Provisioning is declarative (`bootstrap-pyinfra`, `inventory.py` is only `hosts = ["@local"]`), and update tooling exists per machine (`system-update-watch`, `security-updates-check`, the `[stapler]` local pacman repo), but nothing answers fleet-level questions: *which devices are enrolled, what software and versions are installed, which have fixable CVEs or pending reboots, which have gone stale.*

**Name versus release-1 evidence.** "Fleet" names the target design (several devices, one view). Release 1 is a single-device, Arch-family-only trial: only `onyx` is online and enrolled, the second-device and other-OS paths are procedures tested with fakes, and every claim about more than one device is `UNPROVEN` until Story E11.4 closes it. The project keeps the name because the inventory, enrollment and briefing are built for N devices; the evidence it can produce is for one.

**Decisions and actions the fleet view should change** (the outcome, not just visibility):

- *When do I run `manjaro-update` or reboot?* A device with pending updates or a pending reboot is surfaced with its age, so the owner acts within days instead of whenever a per-machine toast happens to be noticed.
- *Which device needs attention right now?* One verdict line (`ok|caution|blocker|unknown`) replaces checking each machine by hand.
- *Is a fixable CVE pending on any device?* Answerable in one question to Claude, from the validated briefing, without a shell on the box.
- *Has a device stopped reporting?* Silence becomes a flagged state with a threshold, instead of noticing it in `tailscale status`.

Traceability of the two epics that serve no single decision above: Epic E10 (pull-based convergence) serves gate line 14 and the question *what needs a root-level update*: root-tier drift is announced (T6, `root @<sha>`) instead of discovered by hand, which feeds the first decision; Epic E12 (backup, upgrade rehearsal, move-server) serves gate line 9 and, through the Q1 hosting decision, gate line 12 (a movable server can be watched by something other than itself). Decisions 2 to 4 have no separate outcome metric on one device: they are measured by the first falsifier below (the owner acted on a briefing or toast item) and by a three-question owner check printed in the soak-end report (plan Story E13.1, `OWNER CHECK`).

The stale boxes in the tailnet (absis, leviathan, nimbus, smicro1) are not part of this motivation: they stay out of scope (see Out of Scope).

## Baseline

- Single device view: `onyx` only, via shell commands (`pacman -Qu`, `arch-audit`, `uname -r`) and the per-machine notifications built this session.
- No inventory of other devices; no record of last converge, installed software, or patch state.
- Security awareness per machine only: daily `checkupdates --download`, `arch-audit` notifications, Manjaro announcement briefings.
- Detecting a stale device means noticing it in `tailscale status`.

## Users / Consumers

- Tyler (sole owner/operator), via an operator UI and via Claude Code using the osctrl MCP endpoint.
- Enrolled devices running `osqueryd`: first `onyx` (Manjaro KDE), later Tyler's "other laptops" (OS mix not yet stated).
- Existing automation (systemd user timers, pyinfra deploys) as producers of per-device status.

## Success Metrics

Measured against the baseline above:

1. `onyx` enrolled in osctrl and reporting; an operator can list its installed packages and answer "what is pending/fixable/needs reboot" without a shell on the box.
2. Manjaro inventory quality judged: the trial yields a recorded verdict on whether osquery (core or extension) can report pacman packages and versions accurately enough to drive CVE decisions.
3. A new laptop can be enrolled by one documented, repeatable pyinfra-driven procedure (enroll secret from 1Password, TLS endpoint over Tailscale) with no hand-editing of osctrl.
4. Claude can answer a fleet question (e.g. "which devices have a fixable CVE in a package I use?") read-only, from the validated fleet briefing plus aggregate `fleet_stats` counts over osctrl's read-only MCP endpoint (the MCP read tools cannot run ad-hoc queries, and record-level MCP tools are denied to Claude; see Corrections and `decisions/ADR-006`).
5. Staleness is visible: a device not checking in for N days is flagged automatically, replacing "noticed in `tailscale status`". N is a per-role threshold in `fleet.toml` (owner-editable defaults, consistent with plan Stories E2.1 and E8.2): **laptop (role `workstation`) amber at 3 days, red at 14 days; server amber at 1 day, red at 3 days.** With one enrolled device this is verified by simulation (a `last_seen` forced back in a fixture), not by a real second device, until a second device enrolls.

6. **Outcome (the decision the view should change): the age of the oldest pending update at the time `manjaro-update` runs.** Recorded from the status record (`patch.oldest_pending_age_s`, written hourly; each run that clears the pending list appends an event to `update-events.jsonl`, plan Story E7.1). Baseline: the period from the first hourly status write until notifications are first enabled (`fleet_notify_enabled`), which naturally precedes the soak because the status writer (Epic E7) is built before the notification epic (Epic E9); after: the soak window. `fleet-trial-report` prints the median for both periods (plan Story E13.1) and `K too small to compare` when either has fewer than 3 updates. Release 1 reports this as advisory evidence that the first named decision changed, not as a gate line: with one device and a 7-day soak the sample is small, and the report says so. Target: median age after is lower than before (a direction, not a number, until a baseline exists).

### Metric 2 bar ("accurately enough")

Metric 2 passes when, for a 10-package sample, osctrl's reported name and version (epoch included) match `pacman -Q` exactly on all ten, the row count is within a tolerance of 2 of `pacman -Qq`, and the chosen package source is stable across the soak. Coverage for flatpak, Linuxbrew and AUR/foreign (`pacman -Qm`) packages is recorded as one of *reported*, *not reported* or a count; `not covered` is an acceptable answer, a missing record is not (plan gate line 2, Task E7.4b). If the `pacman_packages` path becomes the extension route (`PackageInventorySource.EXTENSION`, ADR-002; not built in release 1, a new story would be needed), Metric 2 cannot complete in release 1 (ADR-001 fallback trigger 1 is then evaluated) and the package-listing half of Metric 1 degrades to the local record's package counts; Metric 1's pending, fixable and reboot answers and Metrics 3, 4, 5 and 6 are unaffected.

### What each metric proves at release 1

| Metric | Release 1 status | How verified |
|---|---|---|
| 1. onyx enrolled; pending/fixable/reboot without a shell | Verifiable on onyx | Gate lines 1 and 3, against `checkupdates`/`arch-audit` on the box |
| 2. Inventory quality verdict | Verifiable on onyx | Gate line 2, the bar above |
| 3. New laptop enrolled by one procedure | **Procedure verified, real enrollment post-verdict** | Fake-runner journey tests and a documented procedure at release 1 (gate line 10); a real second-laptop enrollment is Story E11.4 after the trial verdict, due date owner-set |
| 4. Claude answers a fleet question read-only | Verifiable on onyx | Gate line 4, with a poisoned-fixture injection test |
| 5. Staleness visible automatically | **Simulated** with one device | Gate line 11 reads `UNPROVEN (simulated)` until a second device exists; closed by Story E11.4. During the single-device soak `onyx` power-off is an expected, non-alerting staleness case: it reads GREY (`server host down`), never RED, and does not count against gate line 1 or the soak |
| 6. Oldest pending update age at update time | Reported, advisory | `fleet-trial-report` `OUTCOME` line; underpowered with one device, and says so |

### Risky assumptions

- **Largest value assumption: a fleet view is worth running with one online device.** Falsifier: after the soak window the owner has never acted on a briefing or toast item (no `ack`, `snooze` or `review` recorded in the notification state and no `manjaro-update` run prompted by one) **and** no second device is enrolled by the post-verdict follow-up date (plan Story E11.4 `followup_due`, default the verdict date plus 30 days, computed by the report when unset so the check cannot be disabled by omission). If falsified, `fleet-trial-report` prints it beside the verdict so the owner weighs the existing `GO_PLAIN_OSQUERY` exit (plan Story E13.1, trial-verdict gate).
- **Second value assumption: osctrl adds value in release 1 over plain `osqueryd` plus the local status record.** Falsifier (plan Story E13.1, `OSCTRL VALUE CHECK`): after the soak window there are zero `mcp-agent` API calls and zero web-UI logins, and the owner records `osctrl_only_info_used: no` in `trial-verdict.md`; the report then prints `OSCTRL VALUE ASSUMPTION FALSIFIED` beside the verdict and the owner weighs the existing `GO_PLAIN_OSQUERY` exit. Advisory: it changes no gate line.
- Technical risky assumptions (pacman visibility, Manjaro CVE lag, server on the monitored host, osctrl churn) are listed under Rabbit Holes and Feasibility Risks and have spike tasks in the plan.

### What osctrl adds over plain `osqueryd` plus the local status record (release 1)

For `onyx` alone the local status record, `fleet-status show`, `fleet-notify` and `fleet-briefing` already answer Metrics 1, 4, 5 and 6 without a server. osctrl adds, in release 1: (a) a web UI and node console (installed-package list, last-seen per node, one-time evaluated in plan Story E5.5); (b) alert rules (an `inactive_hours` backstop, never the toast source); (c) one enrollment point (enroll secret, node tags, `osctrl-cli` bootstrap) which Metric 3 depends on; (d) the read-only MCP aggregate `fleet_stats` for Claude; and (e) the multi-device path: a second device's local state can reach the briefing on `onyx` only as the scheduled-query results osctrl mirrors (ADR-003), and plain `osqueryd` with no server has no such path. (a), (b) and (d) are marginal on one device; (c) and (e) carry the value and are exercised only once a second device exists. That is why "osctrl adds value in release 1" is a risky assumption with a falsifier above, and why `GO_PLAIN_OSQUERY` stays a first-class verdict.

## Size

Large (3–15M CU band; the plan totals about 16.5M CU, about 9.7% above the band's top edge, INFERRED) — informational estimate in price-weighted cost units for all agents incl. review/verify. Full scope is the default; this is not a gate and not a question for the owner. The total exceeds the band's top edge, which is informational and requests no cut. The plan has two layers: the first-to-verdict slice, Epics E1 to E9, is the smaller cost-class sub-total (5120k raw tokens, about 13.3M CU, computed from the plan's effort table, about 81% of the total of about 16.5M CU), and Epics E10 to E13 (convergence, laptop procedure, backup and upgrade, soak and report) are the rest. **Roadmap fit.** The project reuses the in-flight pyinfra migration's conventions (plain `test_*.py` run by `make pyinfra-test`, `deploy_timer`, `probes`) and stands on five deploys that are committed but never run live (Epic E3), so it shares the owner's sudo time with that migration's own live verification; it does not block the migration: no existing deploy changes behaviour (Story E2.0 pins `main.py` with a golden step list) and pull-based convergence ships off.

**Wall-clock blockers**:
- Owner (Tyler): sudo password for pyinfra steps (needs a real terminal; includes installing `osquery` and the previously committed but never-run deploys).
- Owner: identifying the other laptops (OS, how they authenticate to the tailnet) before the enrollment procedure is generalised.
- Soak window: several days of `onyx` check-ins to judge inventory quality and alert noise (default 7 days from T0, the day an onyx check-in and fresh status and poll markers first coexist).
- The named events that set the calendar for release 1, in order: the pre-change `--dry` baseline, the five live deploy verifications, the osquery install, `fleet-secrets-init` and the stack bring-up, onyx enrollment, the MCP token and deny rules, Q4 answered, then T0, T0 plus 7 days (the verdict date) and the owner's sign-off. Each is an owner step in plan.md's Task schedule; the plan does not predict calendar dates for them.
- Hosting decision after the trial: where the osctrl server lives long term (only `onyx` is online today).
- Never the work Mac (see Out of Scope).

## Constraints

- Open-source only for the server (osctrl is MIT); FleetDM stays a fallback if built-in CVE matching proves necessary.
- Transport and identity: the existing Tailscale tailnet; no new public exposure of the TLS enrollment endpoint.
- pyinfra remains the write side; `pyinfra --dry` still runs `shell_capture` mutations, so every change must be queued with `server.shell`/operations.
- Never `pacman -Sy`; Manjaro lags Arch, so `arch-audit` may flag CVEs without a Manjaro fix yet.
- Manjaro forum announcements, KEV, and other feed text are untrusted data (no instructions followed from them).
- Existing assets must be reused, not duplicated: `stapler-scripts/system-update-watch`, `security-updates-check`, `local-repo-build`, `arch-packages/`, `deploys/security_updates.py`, skills `manjaro-update` and `arch-local-repo-package`.

## Non-functional Requirements

- **Performance SLO**: not specified; one to a few devices, query latency in seconds is fine.
- **Scalability**: 1 device now, plausibly <10 later. No multi-tenant or HA requirement.
- **Security classification**: internal/confidential — inventory reveals installed software, hostnames and user names; enroll secrets and API/JWT tokens are credentials.
- **Data residency**: no special requirements; data stays on Tyler's own hosts.

## Scope

### In Scope

- Run osctrl (PostgreSQL + Redis) for the trial on `onyx` via its Docker Compose staging stack; record how to move it.
- Install and enroll `osqueryd` on `onyx` over TLS, managed by pyinfra (package from `extra`, 5.23.1 at time of writing).
- Evaluate Manjaro inventory: pacman package visibility (osquery core table vs extension vs custom query), flatpak/brew/AUR coverage, kernel/reboot state.
- A per-device status record and CVE inputs: `arch-audit --upgradable`, CISA KEV, Arch security tracker; surfaced via osctrl alerts/queries or a status record the device publishes.
- osctrl MCP endpoint wired to Claude, read-only by default (mutating tools gated).
- Declarative device inventory with roles, replacing `hosts = ["@local"]` as the source of truth for what is a device and how it enrolls.
- Release 1 enrolls `onyx` only. For additional personal laptops it delivers a documented, repeatable enrollment procedure (preflight, apply, wait, decommission), tested with fake runners and not run against a real second laptop until after the trial verdict (plan Epic E11, Story E11.4). The stale-device alert is built and verified by simulation until a second device exists.
- Pull-based convergence (pyinfra on a timer from git): two tiers, built and gated off by default until the prior deploys are live-verified (plan Epic E10).
- Encrypted nightly backup of the osctrl database with an off-host copy (destination per Q6) and a restore drill. Enabling work for the trial verdict (plan gate line 9, Epic E12), not a user-visible feature.
- An external dead-man's-switch heartbeat so a server on the monitored host going down is visible out of band (plan gate line 12, Story E8.3; vendor per Q4).
- Desktop notifications and briefing delivery: `fleet-notify` toasts with a CLI equivalent for every action, a weekly all-green toast, `fleet-briefing show`, so the four decisions reach the owner (plan gate lines 3 and 5, Stories E9.3 to E9.5).
- A move-the-server runbook and an upgrade rehearsal with rollback (plan gate lines 7 and 9, Epic E12), so the Q1 hosting decision is a variable change plus a restore.

### Out of Scope

- The work Mac / any corporate-managed device (dotfiles only; no osquery enrollment).
- Android phones (observe-only via Tailscale), tagged k8s tailnet nodes, and reviving the stale Linux boxes (absis, leviathan, nimbus, smicro1) in this release.
- Replacing pyinfra as the provisioning engine, or adopting FleetDM/Wazuh/Kolide/Zentral.
- Unattended installation of OS updates (download-only plus human-approved updates stays).
- Public internet exposure of osctrl.

## Rabbit Holes

- **pacman visibility**: osquery core may lack a pacman packages table; the answer decides whether an extension or custom collection is needed (Fleet claims it; unverified for osctrl).
- **CVE matching**: osctrl's README shows no vulnerability matching; building one risks becoming a vulnerability scanner. Boundary: ingest existing feeds (`arch-audit`, KEV), don't reimplement matching.
- **Where the server lives** when only `onyx` is online: a server on the monitored host cannot report that host going down.
- **Enrollment secrets and TLS certs** for a service reachable only on the tailnet (cert issuance, rotation).
- **Manjaro vs Arch lag** causing false-positive CVEs.
- **Hand-written osquery packs** growing into an unmaintained second config system.

## Alternatives Considered

- **FleetDM** (open-core; `ee/` commercial license; Premium $7/host/month; strong built-in Linux/pacman inventory and CVE matching). Kept as fallback.
- **Kolide Agent** (SaaS-only), **Zentral** (Apple-focused, ZPEL-1.0), **Doorman** (archived 2019), **Wazuh** (XDR/SIEM stack, overkill) — rejected.
- **Plain `osqueryd` + local status record with no server** — viable fallback if the trial shows osctrl adds little.
- **Tailscale posture/ACL tags as the only visibility** — insufficient (no software/CVE data).

## Feasibility Risks

- osctrl is described as "rapidly evolving"; breaking changes between releases (v0.7.1 on 2026-12-06).
- `osquery` in `extra` is 5.23.1 while osctrl ships schema metadata through 5.24.1; minor schema skew.
- Docker Compose on `onyx` is not durable hosting; data loss on reinstall unless backed up.
- Notification/alert volume if CVE sources disagree with Manjaro's lagged versions.
- Previously committed deploys (`security_updates`, `system_update_watch`, `local_repo`, `claude_desktop`, `google_chrome`) have never run on the machine; osquery enrollment lands on top of unverified state.

## Observability Requirements

- osctrl health page and Prometheus metrics enabled for the trial; node check-in age per device.
- Alert conditions: device stale beyond a threshold, enrolled node reporting pending fixable CVE, reboot required, osqueryd not running.
- Record per-device last converge time and git SHA in the status record.
- Logs retained with osctrl's `log_retention_days` bounded to avoid unbounded Postgres growth.

## Risk Control

- Trial first: enroll only `onyx`; osctrl runs read-only (no mutating MCP tools enabled) until the owner approves.
- Rollback: stop/remove the Docker Compose stack and uninstall `osquery` via pyinfra (`pacman -Rns osquery`); nothing in provisioning depends on osctrl being up.
- Enrollment and MCP behind Tailscale only; secrets (enroll secret, JWT) in 1Password, never in git.
- Staged rollout: onyx → one additional laptop → remaining laptops, each only after the previous passes the success metrics.
- Every pyinfra change queued with operations (not `shell_capture` mutations) so `--dry` is honest.

## Open Questions

**Owner-open decisions (mirror of plan.md Unresolved Questions; ids are the plan's Q numbers).** Each states its default, the consequence if unanswered, and its decision date or trigger.

| Plan id | Question | Default if unanswered | Consequence if unanswered | Decision date or trigger |
|---|---|---|---|---|
| Q1 (OQ3 below) | Where does the osctrl server live long term? | `onyx` behind `tailscale serve`, designed to move | No build story blocked; the post-trial relocation (E12.3) and the verdict's hosting line wait; onyx cannot report itself offline, only the external heartbeat (Q4) covers it | At the verdict date (T0 plus the 7-day window, where T0 is the first day an onyx check-in and fresh status and poll markers coexist); accepted as uncertain |
| Q2 (OQ4 below) | What OS are the other laptops, and how do they join the tailnet? | Per-device `os_family`; only Arch-family implemented, others refuse with exit 3 before pyinfra starts | Enrollment procedure covers Arch-family laptops only; Story E11.4 can close only with an Arch laptop or a recorded waiver | Before the owner names a second laptop to enroll, at the latest the E11.4 `followup_due` (verdict date plus 30 days); accepted as uncertain |
| Q3 | Enable Tailscale HTTPS in the admin console? | Self-signed cert pinned via `--tls_server_certs`; admin UI trust by importing the pinned CA | No build story blocked; the browser keeps a pinned-CA import step instead of a trusted cert | Whenever the owner enables `CertDomains`; accepted as open, no trigger date |
| Q4 | Vendor for the external heartbeat receiver | Deploy takes a URL from 1Password, vendor-agnostic; absent URL fails the heartbeat deploy loudly | Heartbeat stays off, gate line 12 is `UNPROVEN`, the verdict is provisional and `GO_OSCTRL` is blocked | Before T0 (soak start) |
| Q5 | Tailnet tags and ACL (`tag:osctrl`, `tag:fleet`) | No ACL change; ports on loopback, only agent port 9443 forwarded by `tailscale serve --tcp` | The "ACL-limited" hardening line stays unmet; a second off-host device needs an owner-run API forward | Before the second device is enrolled |
| Q6 | Off-host backup destination for the encrypted dump | Local restic repository only | Gate line 9 stays `UNPROVEN (local only)` and `GO_OSCTRL` stays blocked | The verdict date (T0 plus the window) |
| Q9 | How does the briefing surface on first login of the day? | No shell-rc change; digest toast, weekly all-green toast and `fleet-briefing show` | Only an optional login print is missing; no story blocked | Whenever the owner asks for a login line |
| Q10 | Does Plasma honour toast actions, critical persistence and Do Not Disturb? | Body fallback `Run: fleet-notify review`; repeat cadence plus briefing; every toast also kept in a notification history with an unseen count | Toasts are best-effort; recovery is the cadence, the history and the briefing | Resolved by the plan's Plasma spike (Task E9.4d), owner observes the desktop |
| Q11 | Residual: poller and its watchdog share one failure domain (the user session on onyx) | Loud `last poll` line plus an independent watchdog timer; accepted | A stopped user session or powered-off onyx silences both; only the Q4 heartbeat covers it | With the Q4 answer, or when the server moves to an always-on host (Q1) |

Resolved by Phase 2 research (see `research/`):

1. ~~pacman table~~ — **Not in osquery 5.23.1** (the `extra` package, 5.23.1-2). `pacman_packages` ships from 5.24.0 (PR #9035). Options: package 5.24.1+ in the `[stapler]` repo, or upload a Go extension through osctrl's extension library (Fleet's `fleetd_pacman_packages` does this). *Needs a trial spike to choose.*
2. ~~CVE inputs~~ — osctrl's optional vulnerability module (`--vuln-enabled`, OSV + CISA KEV) covers deb/rpm/PyPI/npm only, **not Arch/Manjaro**. Manjaro CVEs come from `arch-audit` + Arch tracker + KEV, and a finding is "fixable" only when `checkupdates` shows a fixed version pending on the host.
5. ~~Status delivery~~ — device-owned JSON status record written by the timers, read by a scheduled osquery query (ATC/`file`-based; needs a 5.23.1 spike). osctrl mirrors; the device owns last-converge/git SHA.
6. ~~Convergence~~ — two tiers: unattended user-level timer from a clean clone with lock/failure notification; root-level changes stay human-run with drift detected by git SHA. `--dry` is not a safe drift detector.

Corrections to earlier assumptions in this document: osctrl does have a vulnerability module (see 2); osctrl's MCP **read** tools cannot answer "which devices have a fixable CVE" because `run_query` is a write tool, so Success Metric 4 must be met from scheduled-query results/status records rather than ad-hoc SQL. Phase 4 patch (consistency C10): Metric 4's wording above was amended to match the plan: answers come from the local, allowlisted fleet briefing plus aggregate `fleet_stats` counts over the read-only MCP (plan Stories E9.1, E9.2; gate line 4); the MCP itself contributes counts only.

Unresolved after Phase 2 research (owner decisions; carried into plan.md Unresolved Questions):

3. Where should the osctrl server live long term — `onyx`, a small always-on host, or elsewhere? *(unresolved after Phase 2 research; plan the onyx trial behind `tailscale serve`, designed to move)*
4. What OSes are the "other laptops", and how do they join the tailnet? *(unresolved after Phase 2 research; treat laptop OS as a per-role setting)*
