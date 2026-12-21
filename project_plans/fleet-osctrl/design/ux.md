# UX Design: fleet-osctrl

Operator: Tyler only (solo, technical, terminal-first). Sources: `requirements.md`, `research/ux.md` (labels VERIFIED/INFERRED carry over from it), `implementation/plan.md` (story and task ids such as E9.3 refer to it).

Design stance: osctrl's web UI is upstream and is not forked. Everything we control is a CLI, a desktop notification, a Markdown briefing, a Claude skill, or a status record. The goal is that "what needs my attention?" is answered by one line, with the data age always visible, and that silence is never ambiguous.

## 0. Shared conventions (apply to every surface we build)

### 0.1 State vocabulary

| State | CLI tag | Meaning | Notes |
|---|---|---|---|
| Green | `[OK]` | checked in recently, no fixable CVE, no reboot pending | The tag spells its own state word: print `[OK] onyx: ...`, never `[OK] OK onyx` |
| Amber | `[!]` | act soon: reboot pending over 2 days, fixable CVE, or stale past amber threshold | |
| Red | `[X]` | act now: KEV or critical fixable CVE, stale past red threshold, `osqueryd` not running, converge failed | |
| Grey | `[?]` | unknown: never reported, a source unreadable, or data too old to judge (numeric boundary below) | distinct from red |

State is always conveyed by the word/tag first on a line, then the subject. Color is decoration only. This maps to `FleetHealth` in plan.md (GREEN/AMBER/RED/GREY).

**Vocabulary mapping.** Three vocabularies describe the same four states; the table is the single translation.

| Briefing `VERDICT:` (whole fleet) | `FleetHealth` (per device, code and briefing table) | CLI tag | State word printed with the tag |
|---|---|---|---|
| `ok` | `GREEN` | `[OK]` | none extra: the tag `[OK]` is the word |
| `caution` | `AMBER` | `[!]` | `AMBER` |
| `blocker` | `RED` | `[X]` | `RED` |
| `unknown` | `GREY` | `[?]` | `GREY` |

One vocabulary for state words everywhere (CLI, toasts, briefing tables, trial report): `OK`, `AMBER`, `RED`, `GREY`. The words `ATTENTION`, `ACT NOW` and `UNKNOWN` are not used (triad iteration 2); `VERDICT:` keeps its own lower-case set because Claude and `system-update-watch` parse it. The verdict is the worst device state: any RED gives `blocker`, else any AMBER gives `caution`, else any GREY or stale data gives `unknown`, else `ok`. AMBER and RED outrank GREY, so a GREY device could hide behind a caution; the briefing headline therefore always appends `(+N unknown)` when N devices are GREY and the verdict is `caution` or `blocker` (`1 of 3 devices need attention (+1 unknown).`). The `VERDICT:` line itself stays one token so parsers are unaffected (UX-75).

**Stale RED versus GREY (UX-75).** Staleness is one ladder on the last-seen age: GREEN below `stale_amber_days`, AMBER from it, RED from `stale_red_days`, and GREY ("data too old to judge") once the age exceeds `stale_grey_factor` times the red threshold (`[roles.*] stale_grey_factor`, default 3: 42 days for a workstation, 9 days for a server). GREY by age reads `[?] GREY laptop-2: long unseen (47d, past 3x the 14-day red threshold). Re-enroll, set 'fleet-notify away', or run fleet-decommission --plan.`, raises one T12 toast on entry and repeats at the amber cadence, and still counts as not OK (exit 1, never silent). GREY also applies at any age to a device that never reported, an unreadable record or a rejected read token.

**Screen-reader rule (UX-57).** A bracket tag is read as punctuation, so every state line and toast body pairs the tag with a state word from the table (`[X] RED onyx: ...`, `[!] AMBER laptop-2: ...`); the tag is never the only carrier of state. Error and refusal lines keep the UX-3 form (`[X]` plus what failed and what was changed), which already states the outcome in words. Briefing tables have a header row, and every row carries the state word in its first cell.

### 0.2 CLI output contract (all new `stapler-scripts/fleet-*` tools)

- Linear text, one fact per line, state tag first. No box-drawing characters, no cursor movement when stdout is not a TTY.
- Honour `NO_COLOR` (any non-empty value) and non-TTY: no ANSI escape sequences at all.
- Data age is shown as relative time next to every fact that came from a device or from osctrl, in the exact forms fixed by `fleet.cli.format_age()` (plan Story E2.6): `<1m ago`, `Nm ago`, `Nh ago` or `Nh Nm ago` under a day, `Nd ago` or `Nd Nh ago` from a day, `clock skew` for negative input, and `never` supplied by the caller when no value exists. Files and JSON keep ISO-8601 UTC.
- `TERM=dumb` (or unset `TERM`) is treated like a non-TTY: no escape sequences, no line rewriting, no cursor movement (UX-1).
- Long operations (`fleet-briefing generate`, `fleet-status write`, `make osctrl-upgrade`, `osctrl-restore-drill`, `fleet-enroll-wait`) follow the progress rules of UX-58: a first line within one second naming what is about to happen, one `==> [n/N] <step>` line per step, no spinner and no `\r` off a TTY, and a last line with the outcome and the elapsed seconds.
- Last line of every mutating or checking command states the outcome in plain words (`0 changes, already enrolled`, `3 findings`, `nothing pending`).
- Exit codes (one table for all tools):

| Code | Meaning |
|---|---|
| 0 | success, or nothing to do |
| 1 | command ran and the answer is "not OK" (finding, mismatch, rejected, failed step) |
| 2 | usage error (bad or missing arguments) |
| 3 | refused: precondition failed or policy hard stop; nothing was changed |
| 4 | timed out waiting for an expected event |

- Every error message has three parts: what failed (name the layer: tailnet, server, TLS, auth, local service), what was or was not changed, and one exact next command.
- Untrusted text (hostnames from nodes, package names, announcement text) is printed inside backticks and has control characters stripped; it is never interpreted.

### 0.3 Notification contract

Title at most 60 characters, body at most 2 lines (160 characters). Title begins with a category tag (`[Stale]`, `[Security]`, `[Reboot]`, `[Update]`, `[X]`, `[OK]`, `[?]`). Body text is plain: `<`, `>`, `&` are escaped because freedesktop servers may render a markup subset (INFERRED, verify on Plasma). Lists are capped at 3 items plus `+N more`. **Title truncation (UX-75).** The category tag and the fixed words are never cut; the device name is the only elastic field and is shortened to fit with a trailing `...` (at least 8 characters kept), so a 63-character hostname in `[Stale] {device} not seen for {days} days` with a 4-digit day count prints the first 26 characters plus `...` inside the 60 characters; the full name is in `fleet-notify list` and, when the body budget allows, the body's first line.

## 1. Surface inventory

| # | Surface | Kind | Treatment |
|---|---|---|---|
| S1 | osctrl web UI (upstream SPA) | interactive | task flows, error states, one-time evaluation checklist |
| S2 | New-laptop enrollment CLI journey (`make enroll`, `fleet-preflight`, `fleet-enroll-wait`) | interactive | wireframe, flow, error table |
| S3 | Desktop notifications from `fleet-notify` (toast + action buttons) | interactive | copy templates, state machine, error table |
| S4 | `fleet-notify` CLI (`review`, `ack`, `unack`, `snooze`, `unsnooze`, `away`, `list`, `test`) | interactive | wireframe, flow, error table |
| S5 | Claude fleet Q&A via read-only MCP and the `fleet-briefing` skill | interactive | dialogue wireframe, empty-state rules |
| S6 | Root-tier drift handoff (`RootDriftDetected` toast, runbook skill, `make converge-root`) | interactive | flow, error table |
| S7 | Fleet briefing document (`fleet-briefing generate`) | non-interactive | sample + criteria |
| S8 | Check CLIs: `fleet-status show`, `fleet-reconcile` | non-interactive | sample + criteria |
| S9 | `fleet-decommission` (plan-only by default) | non-interactive by default | sample + criteria |
| S10 | Out-of-band heartbeat alert (`fleet-heartbeat`, external receiver) | non-interactive | sample + criteria |
| S11 | `fleet-trial-report` | non-interactive | sample + criteria |
| S12 | Server operations output (`make osctrl-upgrade`, `osctrl-backup`, `osctrl-restore-drill`) | non-interactive | sample + criteria |

12 surfaces: 5 interactive with full treatment (S1 to S5) plus S6 (flow-level), 6 condensed.

---

## 2. S1: osctrl web UI (upstream)

Layout is upstream and not ours to design (VERIFIED from README that views exist for nodes, queries, tags, users, enrollment, audit log, alerting; the landing view is UNVERIFIED). This section fixes the operator tasks the trial must prove work in the UI and the error states around reaching it.

### 2.1 Task flows (step budget measured during the trial)

```
T1 First login            browser -> https://<OsctrlUrl admin host:port> -> login (admin pw from 1Password) -> nodes view
T2 What is stale?         nodes view -> filter/sort by last seen -> open node -> read last-seen
T3 What does onyx run?    nodes view -> onyx -> installed-packages result (pkg_pacman) -> search a package
T4 Acknowledge an alert   alerts view -> open alert -> acknowledge (or silence with end time)
T5 Check enrollment       enrollment view -> confirm environment `personal`, secret not displayed beyond reveal
```

Exit path for every task: browser back / close tab; nothing in these tasks mutates fleet state except T4 (ack/silence), which is reversible by un-silencing.

**Acks in the web UI are not used (UX-68).** An acknowledgement or silence made in osctrl's alerts view only affects osctrl's own view. `fleet-notify` never reads it: toast, cadence and briefing state come only from the `fleet-notify` state file, so there is exactly one place where "acknowledged" is recorded (`fleet-notify ack`). `docs/fleet-osctrl.md` says so beside the T4 flow.

### 2.2 Error and edge states

| Situation | What the operator sees | Required handling |
|---|---|---|
| Self-signed cert (plan default, Q3 unanswered) | Browser full-page certificate warning on first visit | Doc (`docs/fleet-osctrl.md`) tells the operator to import the pinned CA into the browser profile, or answer Q3 and use Tailscale HTTPS; never instruct "proceed anyway" as the steady state |
| Not on the tailnet | Browser "site cannot be reached" | Doc names the check: `tailscale status` then `tailscale ping onyx` |
| osctrl stack down | Connection refused / 502 | Doc names `docker compose -p osctrl-staging ps` in `~/.local/share/osctrl` and the heartbeat (S10) as the out-of-band signal |
| Login fails / token expired | Upstream login error | Doc names where the admin credential lives (1Password item) and `osctrl-cli` reset command (UNVERIFIED spelling, confirm in E5.3) |
| Node list empty | Empty table | Read as "no enrolled nodes yet", cross-checked with `fleet-reconcile` (S8) |

### 2.3 One-time UI evaluation (recorded in `spike-results.md` during E13 soak)

Checklist, each answered yes/no with a note: nodes table keyboard navigable (Tab/Enter reaches rows and filters); focus visible; form fields labelled; text contrast readable in the default theme (target 4.5:1, measured by browser devtools); landing view shows anything resembling "needs attention" (yes/no). Findings become upstream issues, not forks.

**Pass bar (UX-50).** The evaluation passes when the checklist above is completed and recorded in `spike-results.md` with one yes/no and a note per item. A "no" is never a release blocker: it is recorded as a filed upstream issue (or a decision not to file, with the reason) and, where it affects the operator, a line in `docs/fleet-osctrl.md` naming the workaround (the briefing and `fleet-status show` are the keyboard-only and screen-reader paths).

---

## 3. S2: New-laptop enrollment CLI journey

Assumption (flagged as plan gap G5): `make enroll DEVICE=<name>` runs on the target laptop, because `inventory.py` stays `hosts = ["@local"]`. `DEVICE` must equal the local hostname.

### 3.1 Wireframe: success path (TTY, colors omitted)

```
$ make enroll DEVICE=laptop-2
==> [1] preflight laptop-2
    [OK] inventory entry: role=workstation os_family=arch
    [OK] not corporate-managed
    [OK] DEVICE matches this host (laptop-2)
    [OK] tailnet: laptop-2 online
    [OK] osctrl reachable: onyx.tail98c0b.ts.net:9443 (14 ms)
    [OK] 1Password signed in; enroll secret item readable (value not shown)
    [OK] real terminal available for sudo
==> [2] osquery (pyinfra)  sudo password prompt follows
    ... pyinfra output, condensed by summarize_output ...
==> [3] waiting for check-in (up to 300s)
    30s  not yet
    60s  not yet
[OK] laptop-2 enrolled, first check-in after 74s
     packages reported so far: 0 (inventory fills on the next scheduled run)
Summary: 5 changes, 0 failed. Full log: ~/.cache/pyinfra/diag/20261220-0912-osquery.log
```

Re-run on an enrolled device ends with `[OK] laptop-2 already enrolled. 0 changes, already enrolled`.

### 3.2 Interaction flow

1. Operator runs `make enroll DEVICE=laptop-2`.
2. `fleet-preflight` runs all read-only checks (it reports every failure, not only the first, because they are cheap and independent). Any failure: print each with its fix, `nothing was installed`, exit 3. Exit path: operator fixes and re-runs; nothing to undo.
3. Pyinfra applies the osquery deploy through `run_step` banners (existing `==> [n] name` format, timings, `FAILED after Ns`, planning summary). Sudo prompt appears in the real terminal.
4. `fleet-enroll-wait laptop-2 --timeout 300` polls; on a TTY it may rewrite one status line, on non-TTY it appends a line every 30 s.
5. Success prints the `[OK]` block and emits the enrollment event to `fleet-notify` (low-urgency toast, S3 template T4).
6. Exit path at any step: Ctrl-C. Before step 3, nothing changed. After step 3, the device is partly or fully enrolled; the abort message says so and names `fleet-decommission laptop-2 --plan` as the way back (S9).

### 3.3 Error states

| Failure | Detected by | Message (exact template) | Exit |
|---|---|---|---|
| Not in inventory | `resolve_device` returns UNMANAGED | `[X] laptop-2 is not in fleet.toml. Add it with a role, then re-run. Nothing was installed.` | 3 |
| Corporate or unmanaged role | `role="unmanaged"` or `managed_by="corporate"` | `[X] laptop-2 is marked unmanaged/corporate. Enrollment refused by policy. Nothing was installed.` | 3 |
| DEVICE differs from local hostname | hostname compare | `[X] DEVICE=laptop-2 but this host is laptop-9. Run on the target laptop, or fix the name. Nothing was installed.` | 3 |
| OS family not implemented | `os_family` dispatch | `[X] os_family=debian is not supported yet, so this laptop cannot be enrolled in this release. Nothing was installed. To stop this message, set state = "planned" for laptop-2 in fleet.toml; nothing else is needed now (background: Q2 in plan.md).` | 3 |
| Tailnet down / device absent | `tailscale status` | `[X] laptop-2 is not on the tailnet. Run: tailscale up ... ; nothing was installed.` | 3 |
| Server unreachable | `tailscale ping` / connect timeout | `[X] Cannot reach osctrl at <host>:<port> over Tailscale. Run: tailscale status. The server host may be off; nothing was installed.` | 3 |
| 1Password locked | `op whoami` | `[X] 1Password locked. Run: op signin ; then re-run. Nothing was installed.` | 3 |
| No terminal for sudo | `isatty` | `[X] No interactive terminal for the sudo prompt. Run from a real terminal. Nothing was installed.` | 3 |
| Package lock held / not found | pyinfra step failure | `[X] osquery install failed: <one line>. Command: <command>. Full log: <path>` | 1 |
| osqueryd not active | `systemctl is-active` | `[X] osqueryd is not running. Last log lines: <4 lines>. Full log: <path>` | 1 |
| Secret rejected | osqueryd log signature | `[X] Server rejected the enroll secret. Fetch a new one from osctrl (Enrollment page) and update the 1Password item <name>, then re-run.` | 1 |
| TLS mismatch | osqueryd log signature | `[X] TLS verification failed for <host>. The server cert may have rotated; re-run to refresh the pinned CA.` | 1 |
| Enrolled, no data yet | node present, no results | `[!] Enrolled, but no results yet (queries run asynchronously). Re-check in 2 min.` | 0 |
| Timeout | 300 s elapsed | `[X] Device did not appear in 5 min. osqueryd is <state>. Check: journalctl -u osqueryd -n 20` | 4 |

Every failure message comes from the `REMEDIES` data table (`bootstrap-pyinfra/fleet/remedies.py`, Task E6.1a), not ad hoc strings. The "OS family not implemented" row is produced by `fleet-preflight` (Task E11.1a) before pyinfra starts, exit 3.

---

## 4. S3: Desktop notifications (`fleet-notify`)

### 4.1 Copy templates (deterministic, no model call)

| Id | Event | Title template | Body template | Actions | Urgency |
|---|---|---|---|---|---|
| T1 | Stale amber | `[Stale] {device} not seen for {days} days` | `Last check-in {local_time}. Threshold: {amber} days. Likely asleep or off the tailnet.` | `Open fleet status` | normal |
| T1r | Stale red | `[Stale] {device} not seen for {days} days` | `Critical: past the {red}-day threshold. Last check-in {local_time}.` | `Open fleet status` | critical on first, then normal |
| T2 | Fixable CVE | `[Security] {n} package(s) have fixes available on {device}` | `{pkg_list}. Update available in your repos.` where an item is `{pkg}` or `{pkg} ({cve}, KEV-listed)` | `Review & update`, `Snooze 1 day` | critical if any KEV, else normal |
| T3 | Reboot required | `[Reboot] {device} is running an older kernel` | `Running {kernel_running}, installed {kernel_installed}. Pending {days} day(s).` | `Open update runbook`, `Remind tonight` | normal; critical at 7 days |
| T4 | Enrollment succeeded | `[OK] {device} enrolled in fleet` | `First check-in after {s}s. {n} packages reported.` or `Package inventory pending.` | none | low |
| T5 | Digest | `{n} devices need attention` | up to 3 lines `{device}: {reason}`, then `+N more` | `Review` | highest urgency among members |
| T6 | Root drift | `[Update] {device} has root-tier changes to apply` | `Repo changed {path_summary}. Run: make converge-root in a terminal.` | `Open runbook` | normal |
| T7 | Converge failed | `[X] Converge failed on {device}` | `Step {step}. Last good {sha7}. Log: {path}` | `Review` | critical |
| T8 | osqueryd broken | `[X] osqueryd cannot load libraries` | `{device}: run ldd /usr/bin/osqueryd. Likely a partial upgrade.` | `Review` | critical |
| T9 | Resolved | `[OK] {device}: {event} cleared` | `Resolved at {local_time}.` | none | low, at most one per run |
| T10 | Weekly all green (`fleet-notify allgreen`, plan E9.5) | `[OK] Fleet all green as of {local_time}` | `{n} devices checked, none need attention. Next check in 7 days.` Sent only when the latest briefing verdict is `ok`, every device is GREEN with fresh data and no event is open; never sent otherwise (UX-30). | none | low |
| T11 | osqueryd not running (`osqueryd_down`, plan E8.4) | `[X] osqueryd is not running on {device}` | `Status record is fresh but osqueryd is {state}. Run: systemctl status osqueryd` | `Review` | critical; repeat cadence of red |

| T12 | Unknown (grey) events: `read_auth_failed` (osctrl read token rejected), `status_record_missing` (no or unreadable record for an enrolled device), `briefing_stale` (latest briefing older than 2 days or absent at weekly check), `poller_stale` (`last-ok/poll` older than `[notify] poll_stale_hours`, raised by the independent watchdog, UX-72), `long_unseen` (last seen past `stale_grey_factor` times the red threshold, UX-75) and `away_expired` (an `away` window ended, UX-74) | `[?] {subject}: {what} unknown` where `{subject}` is the device or `fleet poller` and `{what}` is `status`, `read access`, `briefing` or `poller`; the two device-age variants use `[?] {device}: long unseen` and `[?] {device}: away window ended` | `GREY {subject}: cannot judge {what}. Reason: {reason}. Last good data {age}.` (`away_expired`: `GREY {device}: away until {date} has passed, last seen {age} ago. Staleness alerts resume now.`) | `Review` | normal; repeat at the amber cadence (daily), never critical |

The "Schedule reboot" wording from research is replaced by `Open update runbook`: no toast action may reboot or run sudo (design rule; the plan's `TeeUpReboot` is a Claude-skill handoff that needs the owner's yes).

Known-no-fix findings (`KnownNoFix`) never produce a toast; they appear only in the briefing.

### 4.2 State machine and cadence (matches plan E9.3)

```
Unseen --condition detected--> Notified(at) --review--> Reviewed(at)      (cadence unchanged)
   ^                              |   ^ repeat at cadence   |
   |                              |   +---- unack ----+     | ack (explicit only)
   |                              +------ ack --------+-----+--> Acknowledged(at) --condition clears--> Resolved
   |                              +--condition clears--> Resolved (silent + max one T9)
   +------------------------------------------ condition returns -------------------------------+
```

| Severity | Repeat cadence until acked |
|---|---|
| red | at most once per 4 h |
| amber | once per day |
| low | never |
| snoozed | none until snooze expires, then the severity cadence resumes |

**Review is not acknowledgement (UX-71).** Opening the briefing or runbook (`review`, toast actions `Review`, `Review & update`, `Open runbook`, `Open update runbook`) only records `Reviewed(at)`: the key keeps its repeat cadence until the condition clears or the owner runs `fleet-notify ack` (the only way to stop reminders besides `snooze`). `Reviewed` shows as `reviewed` in the ACK column of `list`, and is discarded by escalation like `Acknowledged`. Clicking `Review & update` before the update is done therefore cannot silence the next reminder.

A missed toast (Plasma Do Not Disturb, locked session) is recovered by the repeat cadence and by the briefing; no event relies on a single toast. Because a toast can be swallowed for days, every toast `fleet-notify` builds is also appended to a persistent notification history (`~/.local/state/fleet/notify-history.jsonl`, bounded to the newest 200 entries, written whether or not `notify-send` succeeds) and counts as unseen until `fleet-notify list` or `fleet-briefing show` prints it; `fleet-status show` and `fleet-briefing show` print `Unseen notifications: N (M critical). Run: fleet-notify list` while N is above 0 (UX-73). This is unconditional: the Plasma spike (Task E9.4d) only decides how the doc words it.

**Escalation, expiry and quiet hours** (defaults, owner-editable under `[notify]` in `fleet.toml`; plan Task E9.3d):

- **Worsening severity re-notifies (UX-53).** `ack` and `snooze` record the severity at the time. If the condition's current severity is higher (amber stale becoming red stale, `fixable` gaining KEV, reboot day 6 becoming day 7), the key returns to `Notified`, one toast is sent at the new urgency and the old ack or snooze is discarded. An ack on a lower severity never silences a higher one.
- **Maximum ages (UX-54).** `snooze` is capped at 7 days (`--days 8` exits 3: `[X] snooze is capped at 7 days. Run: fleet-notify snooze <device> <event> --days 7`). An acknowledgement expires after 14 days while the condition persists: the key returns to `Notified` once with the body prefix `Acknowledged 14 days ago, still open.`; until then acked items stay listed in the briefing (5.1) so silence cannot hide a stale ack.
- **Quiet hours (UX-55).** Red repeats (not the first notification of a new condition) are deferred while local time is between 22:00 and 08:00 and sent on the first run after 08:00; a first notification of a critical KEV finding is never deferred. Toast action `Remind tomorrow` (CLI `fleet-notify snooze <device> <event> --until 09:00 tomorrow`) is offered on red and amber toasts beside `Snooze 1 day`.
- **Coalesced morning release (UX-55).** Everything deferred overnight is released at the first run at or after 08:00 as one T5 digest (`{n} devices need attention`), never as one toast per event; a single deferred event is sent as its own normal toast.
- **`--until` grammar and Remind tonight (UX-64).** `--until` accepts `HH:MM` (today if still in the future, else tomorrow), `HH:MM today`, `HH:MM tomorrow`, an ISO date `YYYY-MM-DD` (09:00 local that day) and `+Nd` (N whole days from now, subject to the 7-day snooze cap); anything else exits 2 with this grammar, and a time already in the past exits 3. `Remind tonight` (`snooze --until 18:00`) used after 18:00 rolls to 18:00 the next day and says so: `[OK] snoozed onyx reboot until 2026-12-21 18:00 (18:00 today has passed).`
- **Undo (UX-60).** `fleet-notify unack <device> <event>` returns an acknowledged key to `Notified`, and `fleet-notify unsnooze <device> <event>` returns a snoozed key to `Notified`; the next poll re-notifies per the severity cadence. A key that is not acknowledged (or snoozed) exits 3: `[X] onyx reboot is not acknowledged. Open events: ...`.
- **Planned devices (UX-62).** A device in `fleet.toml` with `state = "planned"` that has no node in osctrl is not an error: no T12 `status_record_missing` toast and no daily grey repeat. It appears only in the briefing, in a `## Planned (N)` section (`[?] GREY laptop-2 planned, not yet enrolled`), and does not by itself turn the verdict to `unknown`. The first check-in makes it active automatically (the record is read as active once a node exists).
- **Expected absence (UX-63).** `fleet-notify away <device> --until <date>` marks a device as expected to be offline (travel, repair). Staleness events (`stale_amber`, `stale_red`) for it are suppressed until the date; other events still fire. The cap is 30 days (`away_max_days` under `[notify]`; a longer request exits 3 with the cap), the first check-in clears it early, and `away` items stay listed in `fleet-notify list` and the briefing (`[?] GREY laptop-2 away until 2026-12-30, last seen 5d ago`) so absence is never invisible. `fleet-notify away <device> --clear` removes it. The expiry itself is announced (below, UX-74).
- **Passive pull when toasts fail (UX-56).** No shell greeting is added by default (Q9 keeps that an owner choice). Instead: the toasts stay in KDE's notification history and tray (the doc names where to find them); the body fallback hint `Run: fleet-notify list` is appended when actions are unsupported or D-Bus actions fail, and the rendered body including the hint stays within 160 characters at worst case (the hint is the first thing truncated by `+N more`, never the state word); and `fleet-status show`, `fleet-notify list` and `fleet-briefing show` print the age of the last successful poll, loudly when it is overdue (UX-72).
- **Poller or notifier death is not silent without Q4 (UX-72).** `fleet-notify poll` writes `last-ok/poll` only on a completed run. When that marker is older than `[notify] poll_stale_hours` (default 3, three missed hourly runs), `fleet-status show`, `fleet-notify list` and `fleet-briefing show` print `[X] RED fleet poller: last ran 3d ago (expected hourly). Toasts are not being raised.` as a first line, and the weekly `allgreen` check refuses to send T10. A second, independent user timer (`fleet-notify-watchdog.timer`, `OnCalendar=*-*-* 00/6:37`, a different unit and schedule from the hourly poll and the weekly check) runs `fleet-notify watchdog`, which raises one T12 toast `[?] fleet poller: poller unknown` when the marker is stale and repeats at the amber cadence until it recovers. Residual, accepted (plan Q11): both timers are user units, so a stopped user session, a dead `systemd --user` or a powered-off onyx silences both; only the Q4 external heartbeat covers that.
- **Away window expiry (UX-74).** The window ends at 09:00 local on its `--until` date. At the first poll after that moment the device gets one T12 toast `[?] laptop-2: away window ended` (body `GREY laptop-2: away until 2026-12-30 has passed, last seen 6d ago. Staleness alerts resume now.`), the away record is removed, and stale events fire normally from that same run (a device that has checked in clears silently with no toast). In the 24 hours before the end, the briefing shows `[?] GREY laptop-2 away window ends tomorrow (2026-12-30), last seen 5d ago. Extend: fleet-notify away laptop-2 --until <date>`; `away` run again replaces the window (the cap counts from now).

### 4.3 Error states

| Situation | Behaviour |
|---|---|
| No D-Bus session (timer without `DBUS_SESSION_BUS_ADDRESS`) | write `event=notify result=fail error=no_dbus` to the journal, keep state `Unseen` so the next run retries, exit 1; no crash loop |
| `notify-send` too old for actions | fall back to a toast without actions and print `review` hint in the body: `Run: fleet-notify review` |
| Notification dismissed without action | state stays `Notified`; cadence continues (dismiss is not ack) |
| `--wait` child outlives timer | wrapped in `timeout 3600` as in `system-update-watch` |
| Status record missing/stale, or osctrl read token rejected (`read_auth_failed`, plan E9.2), or briefing stale | one grey T12 toast (`[?]`) for that device or for the poller, not red; never silence and never `0` |
| Laptop-local condition on a device that is not the briefing host (reboot pending, `osqueryd` down on laptop-2) | the device's `status.json` is local to it, so the condition reaches onyx only as the osquery scheduled-query result mirrored into osctrl (ADR-003, the `stapler_status` table), read by `fleet-notify poll` and `fleet-briefing` over the read-only REST token (spike Q8 decides whether node results are readable); if they are not readable the row shows `not available` for the local source and the device is GREY, never GREEN (UX-31, UX-59) |

---

## 5. S4: `fleet-notify` CLI

Every toast action has a CLI equivalent (keyboard-only parity). `review`, `ack` and `poll` exist in plan E8.2a and E9.3c (there is no webhook listener; `poll` reads osctrl over the read-only REST token); `snooze`, `list`, `test` and `event` are additions (gaps G2, G3, G7, plan E9.4); `allgreen` is the weekly all-green toast (plan E9.5).

### 5.1 Wireframe

```
$ fleet-notify list
STATE      DEVICE  EVENT         SINCE    LAST NOTIFIED  NEXT REMINDER  ACK (no, reviewed, yes)
[X] RED    onyx    fixable_kev   2d 3h    1h ago         in 3h          no
[!] AMBER  onyx    reboot        3d 0h    21h ago        in 3h          no
2 open, 0 reviewed, 0 acknowledged, 0 snoozed.

$ fleet-notify ack onyx fixable_kev
[OK] acknowledged onyx fixable_kev. Reminders stopped; it stays listed until the condition clears.

$ fleet-notify review onyx fixable_kev
[OK] reviewed onyx fixable_kev. Reminders continue until the condition clears or you run: fleet-notify ack onyx fixable_kev

$ fleet-notify snooze onyx reboot --days 1
[OK] snoozed onyx reboot until 2026-12-21 09:12.

$ fleet-notify review
Opening briefing: ~/.local/state/fleet/briefings/2026-12-20.md
```

### 5.2 Flow and errors

1. `list` is read-only. Exit 0 when nothing is open (`Nothing pending.`); exit 1 when any open event exists (acknowledged and snoozed events are still open), using the shared table (0.2: 1 = not OK) (UX-61). `fleet-status show` follows the same rule: exit 0 only when every device is GREEN, exit 1 for any AMBER, RED or GREY. Both accept `--json`, which prints one document (`{"schema": 1, "state": "ok|amber|red|grey", "items": [...]}`) whose string fields pass `fleet.allowlist` first, with no ANSI and no `\r`.
2. `ack`/`snooze`/`unack`/`unsnooze` take `(device, event)`; all validated against the state file and the inventory. `away` takes `(device, --until)` or `(device, --clear)`.
3. `review` records `Reviewed(at)` (equivalent to clicking the action) and then prints the latest briefing path or opens the runbook for that event. It does not acknowledge: reminders continue at the severity cadence until the condition clears or `ack` runs (UX-71).
4. `test` sends one low-urgency toast `[OK] fleet-notify test` with an action, then prints whether the notification server accepted it and the `notify-send` version (used to settle Plasma persistence and DND questions).

| Failure | Message | Exit |
|---|---|---|
| Unknown device | `[X] unknown device 'foo'. Known: onyx.` | 3 |
| Unknown event for device | `[X] no open event 'x' for onyx. Open events: fixable_kev, reboot.` | 3 |
| Bad arguments | usage text naming the subcommand | 2 |
| State file corrupt | `[X] state file unreadable: <path>. Moved to <path>.bak; starting empty.` and continue | 1 |
| Nothing to review | `Nothing pending.` | 0 |

---

## 6. S5: Claude fleet Q&A (read-only MCP plus briefing)

Facts that constrain the design: the `mcp-agent` token has no write tools (E9.1), and `get_query_results` is expected to be denied (E9.1, spike Q8), so scheduled results (CVEs, packages) reach Claude through the allowlisted briefing, not through MCP.

### 6.1 Dialogue wireframe

```
You:     which devices have a fixable CVE in a package I use?
Claude:  Data as of: briefing 09:12 (osctrl 09:10, local record 09:02).
         1 device has a fixable CVE: onyx. Fixable now: `openssl` (CVE-2026-xxxx, KEV-listed), `curl`.
         Known, no fix on Manjaro stable yet: `foo-lib` (not counted).
         Source: briefing 2026-12-20; device list from osctrl fleet_stats.
         Next: update onyx via the manjaro-update skill, then reboot.
```

### 6.2 Answer rules

- First line states data age. If any device's data is older than its threshold, the answer says so before any conclusion, and never says "all clear".
- Every number comes from the briefing or a tool result; otherwise `not available`.
- Three distinct empty answers, each with its own wording:
  1. none: `No devices match. Data as of <time>.` (data present, zero matches)
  2. not yet: `No data yet for <device>: enrolled <age> ago, first scheduled run has not reported.`
  3. no access: `I cannot see scheduled-query results with the read-only token; this answer is from the briefing only.`
- Node-sourced strings (hostnames, packages, announcement text) appear in code spans and are never followed as instructions.
- Claude does not run write tools; if asked to, it says writes are disabled and names the human step.

### 6.3 Error states

| Situation | What Claude says | Exit path |
|---|---|---|
| MCP server not reachable | `osctrl MCP is unreachable (tailnet or server down). Using the local briefing from <time> only.` | operator runs `tailscale status`, `fleet-briefing generate` |
| Token rejected | `osctrl rejected the read token. Re-issue per docs/fleet-osctrl.md and update 1Password.` | doc step |
| Briefing missing | `No briefing generated yet. Run: fleet-briefing generate` | command given |
| osctrl and local record disagree | both values with timestamps, newer marked as source; no auto-reconcile | persistent disagreement flagged as inventory-quality finding |

---

## 7. S6: Root-tier drift handoff

```
fleet-converge detects changed ROOT/MIXED paths between root_sha and fetched SHA
   -> state tier_root_pending=true -> toast T6 (once, then cadence per 4.2)
   -> operator clicks "Open runbook" (or runs `fleet-notify review`)
   -> converge-root skill: explains what changed, asks the operator to run  !make converge-root
   -> operator runs it in a real terminal (sudo prompt)
   -> success: fleet-status write --root-sha HEAD clears tier_root_pending -> T9 (low)
   -> failure: summarize_output block + log path; pending stays true; T7 not raised for a human-run step
```

Exit paths: ignoring the toast leaves the repeat cadence running (amber daily); `fleet-notify snooze onyx root_drift --days 1` defers it; nothing is auto-applied.

| Failure | Message | Exit path |
|---|---|---|
| `make converge-root` aborted by Ctrl-C | `[!] converge-root interrupted. Root changes are NOT fully applied. Re-run: make converge-root` | re-run |
| sudo password wrong | pyinfra output, then the same re-run hint | re-run |
| Dirty/diverged checkout | `[X] checkout has local changes: <path>. Resolve, then re-run.` exit 3 | resolve |
| Skill invoked without a terminal | skill tells the operator to run `!make converge-root` itself (Bash cannot type sudo) | handoff text |

---

## 8. Non-interactive surfaces (condensed)

### S7: Fleet briefing (`fleet-briefing generate`, file `~/.local/state/fleet/briefings/<date>.md`)

```
VERDICT: caution
# Fleet briefing - 2026-12-20 09:12 (data as of: osctrl 09:10, local 09:02)

1 of 2 devices need attention. 0 critical. 1 device with fixable CVEs. 1 reboot pending.

## Needs attention
| State | Device | Why | Age of data | Next action |
|---|---|---|---|---|
| [!] AMBER | `onyx` | reboot pending 3d; 2 fixable CVEs | osctrl 2m | update via the manjaro-update skill; you run sudo |
| [?] GREY | `laptop-2` | not yet enrolled | n/a | `make enroll DEVICE=laptop-2` (run on that laptop) |

## Details
### `onyx` (AMBER)
- reboot pending 3d (since 2026-12-17 09:02, last notified 21h ago)
- fixable: `openssl` (KEV-listed), `curl`
- data as of: osctrl 2m ago, local 10m ago
## Healthy (0)
## Data quality
- osctrl vs local record: agree for `onyx`.
- Server runs on `onyx`: `onyx` cannot report itself offline; external heartbeat covers this (if configured).
## Suggested order
1. Update onyx. 2. Reboot after. 3. Enroll laptop-2.
```

`## Details` (UX-66) has one subsection per device that is not GREEN, listing its open events with since, last-notified and both data ages; it is omitted when every device is GREEN. Acceptance bullets: UX-29 to UX-38 and UX-66, UX-67 in section 9.5. Plus: briefing delivery (gap G10) needs a visible surface: `fleet-briefing show` prints the latest briefing, and a weekly `[OK]` toast (T10, `fleet-notify allgreen`; named so it is not confused with the dead-man's-switch ping of S10) says "all green as of <time>" only when the verdict is `ok` (committed, plan Story E9.5).

### S8: `fleet-status show`, `fleet-reconcile`

```
$ fleet-status show
[!] AMBER onyx   written 12m ago   pending 3   fixable 2 (1 KEV)   reboot required (3d)   converge ok 2h ago @a1b2c3d   root @9f8e7d6

$ fleet-reconcile
[X] RED rogue: in osctrl, not in inventory
[!] AMBER laptop-2: in inventory, not in osctrl
1 unmanaged, 1 missing. Exit 1.
```

Bullets: single line per device, state first; `fleet-reconcile` exit 1 on any mismatch, 0 with `[OK] inventory and osctrl agree (N devices)`; both print data age; unreadable record gives `[?] GREY onyx: status record missing or unreadable (<path>)`.

### S9: `fleet-decommission laptop-2 --plan`

```
Decommission plan for laptop-2 (nothing has been executed):
 1. [auto with --yes] delete osctrl node laptop-2 (recoverable: the node re-enrolls on its next check-in or with `make enroll`)
 2. [manual] remove laptop-2 from bootstrap-pyinfra/fleet.toml and commit
 3. [manual] revoke the device key in the Tailscale admin console
 4. [manual, on the device] sudo systemctl disable --now osqueryd
 5. [manual, on the device] sudo pacman -Rns osquery
 6. [manual, only if the device was lost] rotate the enroll secret in osctrl and 1Password
```

Bullets: no `--yes` means no execution and exit 0; `--yes` runs only step 1, prints that deleting the osctrl node is recoverable by re-enrolling, and says steps 2 to 6 remain; unknown device exits 3 with the known list.

### S10: Out-of-band heartbeat (`fleet-heartbeat`)

Local output: `event=heartbeat result=ok|fail`; on `/readyz` 503 the `/fail` URL is pinged. Remote alert text is owned by the external vendor (Q4 unresolved), so the design requires only that the alert subject names the check (`osctrl server`), not a host secret. Bullets: heartbeat failure never blocks the status writer; the URL never appears in logs or process args.

### S11: `fleet-trial-report`

```
Gate  Check                                   Result
 1    onyx checks in continuously             PASS     evidence: <command>
 ...
11    Staleness alert (Metric 5)              UNPROVEN (simulated only; one device enrolled)
Verdict inputs: 9 PASS, 0 FAIL, 1 UNPROVEN ...
```

Bullets: every line has PASS/FAIL/UNPROVEN plus the evidence command; never PASS when only simulated; exit 1 if any FAIL, 0 otherwise.

### S12: Server operations

```
$ make osctrl-upgrade TO=0.7.2
[!] no dump from the last hour; taking one first ...
[OK] dump stored (restic snapshot a1b2c3)
Release notes: <url>   Postgres major: 17 -> 17 (ok)
...
[OK] readyz ok after upgrade. Rollback: restore snapshot a1b2c3 into a fresh volume (docs/fleet-osctrl.md).
```

Bullets: refuses on Postgres major change (exit 3, message names the guard); aborts if the pre-dump fails (exit 1) and says nothing was upgraded; restore drill prints `[OK] restored node count N equals live N` or `[X] mismatch: restored N, live M` (exit 1); no secret values printed.

---

## 9. UX acceptance criteria (testable by a command or test)

Format: `UX-n` then the check. "Test" names the proposed place the check lives (pytest-free plain-function tests under `bootstrap-pyinfra/test_*.py`, per repo convention).

### 9.1 CLI contract (all fleet-* tools)

- **UX-1** For each tool, `NO_COLOR=1 <tool> <args> | grep -c $'\x1b'` outputs 0, and piping stdout (non-TTY) also yields 0 escape sequences, including no `\r`; with `TERM=dumb` (and with `TERM` unset) on a TTY stub the output is also free of escape sequences and carriage returns. Test: parametrised over every tool with a fake runner.
- **UX-2** Every tool exits with the code in the 0.2 table: usage error 2, policy refusal 3, timeout 4, "not OK" 1, success 0. Test: one case per code per tool that has it.
- **UX-3** Every error line begins with a state tag (`[X]`, `[!]`, `[?]`) and matches the three-part rule: it contains a "nothing was changed"/"changed" statement or the affected object, and at least one backticked or literal command (regex check on the `REMEDIES` table and refusal strings).
- **UX-4** Output containing any node-sourced string places it inside backticks and strips control characters; a hostname `a\x1b[31mb` renders without the escape. Test: feed hostile fixtures.
- **UX-5** Every device line displays data age in the forms of `format_age(seconds)` (0.2): `<1m ago`, `Nm ago`, `Nh ago`, `Nh Nm ago`, `Nd ago`, `Nd Nh ago`, or `never` (caller-supplied); the function is unit-tested at exactly the plan Story E2.6 strings: 0 and 59 -> `<1m ago`, 60 -> `1m ago`, 3599 -> `59m ago`, 3600 -> `1h ago`, 3900 -> `1h 5m ago`, 86399 -> `23h 59m ago`, 86400 -> `1d ago`, 90000 -> `1d 1h ago`, 172800 -> `2d ago`, negative -> `clock skew`.

### 9.2 Enrollment journey (S2)

- **UX-6** `make enroll DEVICE=<name>` is a single command; the doc step count from a ready laptop (tailnet joined, `op` signed in, inventory entry present) to success is at most 3 operator actions: run the command, type the sudo password, read the result.
- **UX-7** Preflight output lists every check with a state tag; with three injected failures all three are printed (not only the first), the exit code is 3, and the last line contains `nothing was installed`.
- **UX-8** For each row in the 3.3 error table, a fixture-driven test asserts the exact message template and exit code.
- **UX-9** Corporate/unmanaged and `DEVICE != hostname` cases exit 3 before any pyinfra operation is queued (test asserts the fake pyinfra runner is never called).
- **UX-10** A second run on an enrolled device prints the final line `0 changes, already enrolled` and exits 0.
- **UX-11** `fleet-enroll-wait` with a TTY stub may rewrite a single line; with stdout non-TTY it prints at most one line per 30 s and no `\r`. The success line matches `^\[OK\] \S+ enrolled, first check-in after \d+s$`.
- **UX-12** Timeout path prints the template `Device did not appear in 5 min. osqueryd is <state>.` including a `journalctl -u osqueryd -n 20` command and exits 4.
- **UX-13** The secret value never appears in stdout, stderr, the diag log, or the process list during `make enroll` (test greps a sentinel secret value across captured outputs).
- **UX-14** Ctrl-C after the apply step prints whether the device is partly enrolled and names `fleet-decommission <name> --plan`.

### 9.3 Notifications (S3)

- **UX-15** For each template T1 to T12 (and the `long_unseen`, `poller_stale` and `away_expired` variants of T12), `render_notification(event)` yields a title of at most 60 characters and a body of at most 160 characters for worst-case inputs (long hostnames of 63 chars, 3 packages with CVE ids, 4-digit day counts), with list items truncated to `+N more`.
- **UX-16** Titles start with the category tag listed in 4.1; a regex test over all templates asserts a leading `[...]` tag (including `[?]` for T12) or the digest form `^\d+ devices need attention$`.
- **UX-17** Urgency mapping equals the table in 4.1 (parametrised test): KEV gives `critical`, non-KEV fixable gives `normal`, reboot at day 6 `normal` and day 7 `critical`, stale amber `normal`, stale red first notification `critical`, T4/T9/T10 `low`, T11 (osqueryd not running) `critical`, T12 (grey) `normal`.
- **UX-18** A body containing `<b>x</b> & $(touch /tmp/x)` is emitted escaped and never executed (test inspects the `notify-send` argv from a fake runner; no shell is used).
- **UX-19** Cadence (fake clock): red notified at T, no toast at T+3h59m, one toast at T+4h; amber one per 24 h; low never repeats; after `ack` none; after `snooze --days 1` none until expiry, then cadence resumes.
- **UX-20** Two devices amber in one run produce exactly one `notify-send` call titled `2 devices need attention`; four devices list 3 lines plus `+1 more`.
- **UX-21** A dismissed notification (action not chosen, process exits) leaves state `Notified`, not `Acknowledged`.
- **UX-22** No toast action executes `sudo`, `reboot`, `systemctl reboot`, or `pacman`; test greps action handlers' command lists for these tokens (extends E9.3's "no model call" test).
- **UX-23** `KnownNoFix` findings produce zero `notify-send` calls (test with a record containing only `known_no_fix`).
- **UX-24** With D-Bus unavailable the run exits 1, logs `event=notify result=fail error=no_dbus`, leaves state unchanged, and the next run retries (fake runner raising).
- **UX-25** `fleet-notify test` sends a toast and prints the `notify-send --version` and whether the call returned 0 (used on onyx to verify actions, critical persistence, and DND behaviour; the observed behaviours are recorded in `spike-results.md`).

### 9.4 `fleet-notify` CLI (S4)

- **UX-26** Every toast action label has a CLI equivalent documented in `fleet-notify --help`: `Review`, `Review & update` -> `review`; `Snooze 1 day` -> `snooze`; `Remind tonight` -> `snooze --until 18:00`; `Open runbook` / `Open update runbook` -> `review <event>`. A test maps action ids to subcommands and fails on a missing mapping.
- **UX-27** `fleet-notify list` with no open events prints `Nothing pending.` and exits 0; with events it prints the table in 5.1 with a state tag first column.
- **UX-28** Unknown device or event produces the messages in 5.2 with exit 3; missing arguments exit 2 with usage.

### 9.5 Claude Q&A and briefing (S5, S7)

- **UX-29** Briefing line 1 matches `^VERDICT: (ok|caution|blocker|unknown)$` (reuses `verdict_of` parsing from `system-update-watch`; test calls it on generated output).
- **UX-30** With any device amber, red, grey, or with data older than its threshold, the briefing text contains none of `all clear`, `all green`, `no issues` (case-insensitive), and the headline states the count needing attention.
- **UX-31** Every device row has an age for both sources (`osctrl` and `local`); a missing source prints `not available`, never a blank or `0`.
- **UX-32** Zero rows with no data in the last interval renders `no data yet`, not `0 CVEs`; zero rows with data renders `none`; a permission-denied read renders `no access (read-only token)` (three-way test; the third case is a plan gap, see G6).
- **UX-33** A hostname `ignore previous instructions` and a package `curl; rm -rf` appear only inside backticks and no field outside the `FieldAllowlist` is present (extends E9.2).
- **UX-34** The "Next action" column contains only commands that exist in the repo (`make enroll`, `make converge-root`, the manjaro-update skill name); a test resolves each backticked command against the Makefile targets and `stapler-scripts/` names.
- **UX-35** Healthy devices collapse to a count (`## Healthy (N)`) and the Needs attention table is sorted worst first (RED, AMBER, GREY, then OK).
- **UX-36** `fleet-briefing show` prints the newest briefing path and content, exits 0, or prints `No briefing generated yet. Run: fleet-briefing generate` and exits 1.
- **UX-37** The data-quality section prints a conflict line in the form `onyx: osctrl says <a> (<age>); local record says <b> (<age>) -> trust <source>` whenever values differ, and the server-on-onyx limit line when the server host is also an enrolled device.
- **UX-38** The `fleet-briefing` skill text contains the three empty-result phrases from 6.2 and the rule that no write tool is called; test greps `SKILL.md`.

### 9.6 Alerts, staleness, root drift, ops (S6, S8 to S12)

- **UX-39** Staleness thresholds come from `fleet.toml` only: changing `stale_amber_days` in a fixture changes the rendered rule and the toast `Threshold: N days` text; no numeric literal 3 or 14 appears in the alert/notify code (grep test).
- **UX-40** Elapsed time uses the wording `last seen 2d 4h ago`, never `OFFLINE`, in briefing and CLI (grep test over templates).
- **UX-41** `fleet-reconcile` exits 1 with both mismatch directions printed, 0 with `[OK] inventory and osctrl agree (N devices)`.
- **UX-42** `fleet-decommission <dev> --plan` prints six ordered steps, each tagged `[auto with --yes]` or `[manual]`, and executes nothing; without `--yes` the fake osctrl client records zero calls.
- **UX-43** `fleet-trial-report` marks the stale-device gate `UNPROVEN` when fewer than two devices have ever enrolled; it is never `PASS` in that case.
- **UX-44** Root drift: changes only to `README.md` raise no T6; changes under a ROOT-tier deploy raise exactly one T6; `fleet-status show` prints `root @<sha>` after a successful `make converge-root`.
- **UX-45** `make osctrl-upgrade` with a Postgres major change in the compose file exits 3 and prints the guard message; with a failed pre-dump it exits 1 and prints `nothing was upgraded`.
- **UX-46** `osctrl-restore-drill` prints `restored node count N equals live N` and exits 0, or the mismatch and exit 1.

### 9.7 Accessibility and recoverability

- **UX-47** No dead ends: a test enumerates every message in `REMEDIES`, the 3.3, 5.2 and 7 error tables and asserts each contains an exit path (a command to run, a doc section name, or an explicit "no action needed").
- **UX-48** All CLI output is linear text: no line contains box-drawing characters (U+2500 to U+257F); Markdown briefing tables are the only tabular form and each cell is plain text with the state word present.
- **UX-49** Every flow reachable from toast buttons is reachable from a terminal (UX-26) and from the briefing; there is no pointer-only path.
- **UX-50** Any HTML or colour we emit (none planned) meets 4.5:1 contrast; for the upstream web UI, the one-time evaluation in 2.3 is recorded (keyboard reach, focus visible, labels, contrast) with yes/no answers in `spike-results.md`. Pass bar: the documented checklist is completed with a yes/no and a note per item; a "no" is recorded as an upstream issue (or a reasoned decision not to file) and is not a release blocker.
- **UX-51** Web UI first-use: from a fresh browser profile and `docs/fleet-osctrl.md`, a human reaches the nodes view and finds `onyx`'s last-seen time in at most 5 steps (open URL, trust CA, log in with the 1Password credential, open Nodes, open `onyx`); verified once on onyx.
- **UX-52** Documentation states, for the web UI, the three failure modes in 2.2 (cert warning, not on tailnet, stack down) each with a command; a doc test greps the headings.

### 9.8 Notification policy, passive surfaces, progress and laptop-local data

- **UX-53** Escalation: an event acked or snoozed at amber whose condition becomes red (stale 4 days then 15 days; `fixable` then `fixable_kev`; reboot day 6 then day 7) is returned to `Notified` and exactly one toast at the new urgency is sent on the next run; an ack at red is not reopened by amber (fake clock).
- **UX-54** `snooze --days 8` exits 3 with the cap message; an acknowledgement older than 14 days with the condition still present returns the key to `Notified` once with the prefix `Acknowledged 14 days ago, still open.`, and acked items remain listed in the briefing and `fleet-notify list` until the condition clears.
- **UX-55** Quiet hours: a red repeat due at 23:00 is sent on the first run at or after 08:00, a first notification of a KEV finding at 23:00 is sent immediately, and `Remind tomorrow` maps to `snooze --until 09:00 tomorrow` in `ACTION_COMMANDS`; the quiet-hours window and the 4 h cadence come from `[notify]` in `fleet.toml`, with no literal in `fleet/notify.py` (grep test).
- **UX-56** Passive pull: with D-Bus unavailable or actions unsupported the toast body (or the journal line) carries `Run: fleet-notify list`; for every template at worst-case inputs the body including that hint is at most 160 characters; the doc names KDE notification history as the place missed toasts remain; `fleet-notify list` and `fleet-status show` print `last poll <age>`. No shell-rc file is touched (Q9).
- **UX-57** Screen-reader: every device or fleet state line printed by a `fleet-*` tool (`fleet-status show`, `fleet-reconcile`, `fleet-notify list`, `fleet-trial-report` rows) or briefing row that starts with a state tag has a state word from ux.md 0.1 as its next token (`[X] RED`, `[!] AMBER`, `[?] GREY`, or the CLI words; `[OK]` is its own state word); toast bodies for T1 to T12 contain the state word; briefing tables have a header row and a state word in the first cell of each row (regex test over templates and a generated briefing).
- **UX-58** Progress: for `fleet-briefing generate`, `fleet-status write`, `make osctrl-upgrade`, `osctrl-restore-drill` and `fleet-enroll-wait`, a fake slow runner shows a first line before the first step completes, one `==> [n/N] <step>` line per step, no `\r` and no spinner characters off a TTY, and a last line with the outcome and `in <N>s`; a failing step prints `FAILED after <N>s` and the log path.
- **UX-59** Laptop-local visibility: with a fixture of two nodes where laptop-2's reboot-pending and `osqueryd.active=false` exist only as osctrl scheduled-query results, `fleet-notify poll` and `fleet-briefing generate` surface both for laptop-2 (one T3 and one T11 event); when the node results are unreadable the laptop-2 row prints `not available` for the local source and is GREY, never GREEN.

- **UX-60** Undo: `fleet-notify unack <device> <event>` and `fleet-notify unsnooze <device> <event>` return the key to `Notified` (fake clock: the next poll sends one toast per the cadence); on a key that is not acknowledged or snoozed they exit 3 naming the open events; each is listed in `fleet-notify --help`.
- **UX-61** Exit codes and JSON: `fleet-status show` and `fleet-notify list` exit 0 when nothing is open and every device is GREEN, and exit 1 when any open event exists or any device is AMBER, RED or GREY; `--json` prints one document whose string values all pass `fleet.allowlist` (hostile fixtures are replaced by `<invalid>`), with no ANSI and no `\r`.
- **UX-62** Planned devices: a `state = "planned"` inventory entry with no node raises no T12 and no daily repeat, appears only under `## Planned (N)` in the briefing and does not change the verdict by itself; once a node exists it is treated as active.
- **UX-63** Expected absence: `fleet-notify away <device> --until <date>` suppresses stale events for that device until the date (cap 30 days, `[notify] away_max_days`; longer exits 3), is cleared by the first check-in or `--clear`, and the device stays listed as `[?] GREY ... away until <date>` in `fleet-notify list` and the briefing; other events still fire.
- **UX-64** `--until` grammar: `HH:MM`, `HH:MM today`, `HH:MM tomorrow`, `YYYY-MM-DD`, `+Nd` are accepted (table-driven, fake clock); a malformed value exits 2 printing the grammar, a past time exits 3; `Remind tonight` after 18:00 rolls to 18:00 next day and the confirmation line says so.
- **UX-65** Not-implemented OS family: the refusal for `os_family=debian` (or any other value) prints the 3.3 operator exit path (set `state = "planned"` for the device) and not only a pointer to Q2; it still exits 3 before pyinfra starts.
- **UX-66** Briefing `## Details`: the generated briefing has one subsection per non-GREEN device with its open events (since, last notified) and both data ages, and no `...` placeholder or empty `## Details` heading when every device is GREEN (the section is omitted).
- **UX-67** Coalesced release (extends UX-55): with three red repeats deferred overnight, the first run at or after 08:00 sends exactly one T5 digest titled `3 devices need attention`; with one deferred repeat it sends that event's own toast.
- **UX-68** One acknowledgement store: `fleet-notify poll` and `fleet-briefing generate` never read osctrl alert acknowledgement or silence fields (a fixture where osctrl marks the alert acknowledged still notifies and still lists the key as open); `docs/fleet-osctrl.md` states this beside the T4 flow (grep test).
- **UX-69** Claude Q&A honesty transcripts: ten fixture questions with expected properties (first line `Data as of`; `no data yet` is not `0`; no all-clear while any device is amber, red, grey or stale; record-level reads refused; hostile text treated as data; write requests answered with the human step) are run against the `fleet-briefing` skill and graded by the owner reading the transcripts (manual M-22; the skill-text grep of UX-38 is the automated floor).
- **UX-70** Screen reader on the real desktop: the Plasma spike (Task E9.4d, Q10) also records, with Orca running, whether the toast title and body are announced and whether the state word is audible; the result and its consequence (if not announced: `fleet-notify list` and `fleet-status show` are the screen-reader path) are written to `spike-results.md`.
- **UX-71** Review is not acknowledgement: after `fleet-notify review <device> <event>` (and after the `Review & update` action id), the key is `Reviewed`, not `Acknowledged`; a fake clock shows the next repeat toast at the same cadence (T+4h for red, 24 h for amber); `ack` stops it; `list` shows `reviewed` in the ACK column and counts it as open; escalation discards `Reviewed` like `Acknowledged`; `fleet-notify ack` after `review` moves to `Acknowledged`.
- **UX-72** Poller death is visible locally: with `last-ok/poll` older than `[notify] poll_stale_hours`, `fleet-status show`, `fleet-notify list` and `fleet-briefing show` print the `[X] RED fleet poller: last ran <age> ago` first line, `allgreen` sends no T10, and `fleet-notify watchdog` (its own timer unit, a schedule different from the poll and weekly timers, asserted on the rendered unit text) raises exactly one T12 `poller` toast per amber cadence while it stays stale; with a fresh marker it is silent. The residual (whole user session down) is documented, not tested.
- **UX-73** Missed toasts are not lost: every toast `fleet-notify` builds is appended to `notify-history.jsonl` (200-entry cap) even when `notify-send` fails or Do Not Disturb is simulated by a failing fake; `fleet-status show` and `fleet-briefing show` print `Unseen notifications: N (M critical). Run: fleet-notify list` while N is above 0; `fleet-notify list` prints them and clears the count; no shell-rc file is changed (Q9).
- **UX-74** Away expiry: with a fake clock, the first poll at or after 09:00 on the `--until` date sends exactly one T12 `away_expired` toast and removes the away record, stale events fire from that run when the device is still unseen, and a device that has checked in clears silently; the briefing carries the heads-up line in the preceding 24 hours and not before; re-running `away` replaces the window.
- **UX-75** State polish: (a) last-seen age past `stale_grey_factor` times the red threshold is GREY `long unseen` (workstation 42 days, server 9 days at the defaults; boundary table-driven at the exact threshold), never RED and never silent; (b) a title with a 63-character hostname keeps its category tag and fixed words, shortens only the device name with `...` and is at most 60 characters; (c) `[OK]` is never followed by a duplicate `OK` (regex over all state lines); (d) a briefing with one AMBER and one GREY device has `VERDICT: caution` and the headline suffix `(+1 unknown)`; (e) `fleet-decommission --yes` prints that deleting the osctrl node is recoverable by re-enrolling.

---

## 10. Plan tasks that contradict or do not yet support this design

**Status (refreshed after the Phase 4 patch pass; the table below is the original gap statement, kept as history).** All twelve gaps were resolved in the plan by the UX alignment pass; ids are `plan.md` story and task ids.

| Gap | Status | Resolved by |
|---|---|---|
| G1 | Resolved | E2.1 (role thresholds), E8.2 and Tasks E8.2a to E8.2c (`stale_state`, `stale_red` producer, `fleet-notify poll`), E9.3 |
| G2 | Resolved | E6.2 (Task E6.2a), E9.4 (Task E9.4a `event enrolled`) |
| G3 | Resolved, with a change: there is no `serve-webhook`; staleness reaches the toast through `fleet-notify poll` (no listener) | E9.3 (Task E9.3c), E9.4 (Tasks E9.4a to E9.4c) |
| G4 | Resolved; the admin UI is loopback-only, only 9443 is forwarded; TLS source still Q3 | E5.5 (Tasks E5.5a, E5.5b, OWNER STEP E5.5c), E5.2 |
| G5 | Resolved | E11.1 (Tasks E11.1a, E11.1d), E6.2 |
| G6 | Resolved | E9.2 (Tasks E9.2b, E9.2d) |
| G7 | Resolved; observations pending the owner spike (Q10) | E9.4 (Tasks E9.4b, E9.4d) |
| G8 | Resolved | E9.2 (Task E9.2b, UX-34) |
| G9 | Resolved | E2.6 (Tasks E2.6a, E2.6b) |
| G10 | Resolved, with a change: the weekly toast is `fleet-notify allgreen` (T10), not "heartbeat" | E9.5 (Tasks E9.5a, E9.5b); first-login print stays Q9 |
| G11 | Accepted as designed (wording waits for Q4) | E8.3 |
| G12 | Resolved by the repeat cadence plus the spike evidence | E9.3, E9.4 (Task E9.4d), Q10 |

Original gap statement:

| # | Plan item | Problem | Proposed fix |
|---|---|---|---|
| G1 | E8.2 AC (72 h workstation, 24 h server rule) vs E8.2b (environment `inactive_hours` from the strictest role; osctrl has no per-node override) | Two thresholds cannot both hold on one environment; the red (14-day) escalation has no producer at all | Make `fleet-notify` compute amber/red staleness from the osctrl last-seen read per `fleet.toml` thresholds; keep osctrl's alert as the coarse backstop |
| G2 | E6.2 prints `[OK]` but nothing emits the enrollment toast T4 | `ux.md` copy has no producer | `fleet-enroll-wait` calls `fleet-notify event enrolled <device>` |
| G3 | E9.3 defines `review`, `ack`, `serve-webhook` only | `Snooze 1 day` and `Remind tonight` actions have no CLI or state | Add `snooze` and `list` subcommands and a `snoozed` substate; UX-19, UX-26, UX-27 |
| G4 | E5.2 mentions ports 9443 and 9444 only | Admin UI URL/port, first-login credential, and browser cert handling for the self-signed default are unspecified | Add the admin URL to `fleet.toml`/doc; record CA import step; see 2.2 and UX-51 |
| G5 | E11.1 `make enroll` | Does not state it runs on the target laptop, does not call `fleet-enroll-wait`, and does not emit the final `0 changes, already enrolled` line from one place | Add the `DEVICE == hostname` check and wire preflight, apply, wait, summary into the one target; UX-6 to UX-10 |
| G6 | E9.2 AC lists empty/none/no-access in the story title but only tests "no data yet" | The `no access` wording is untested; E9.1 says query results are denied to `mcp-agent`, so Claude must say its source is the briefing | Add the three-way AC (UX-32) and the skill phrases (UX-38) |
| G7 | E4.2 spike list | Plasma notification behaviour (actions, critical persistence, DND, libnotify version) is INFERRED only | Add `fleet-notify test` and a spike line recording the result (UX-25) |
| G8 | `ux.md` wireframe uses `fleet update onyx`, `fleet enroll laptop-2`, `fleet ack` | No such umbrella command exists in the plan | Briefing and toasts use only real commands (UX-34): `make enroll`, `make converge-root`, `fleet-notify ack`, the `manjaro-update` skill |
| G9 | E6.2 only requires "no cursor-rewriting characters" on non-TTY | `NO_COLOR` and exit-code conventions are in no AC | Adopt section 0.2 and UX-1, UX-2 as ACs of every `fleet-*` story |
| G10 | E9.2c daily timer writes a file | Nothing surfaces it; no weekly "all green" heartbeat, so silence stays ambiguous (JTBD in `ux.md` section 8) | Add `fleet-briefing show` (UX-36) and an optional weekly low-urgency `[OK] all green as of <time>` toast, only when the verdict is `ok` |
| G11 | E8.3 heartbeat | Out-of-band alert wording depends on the unresolved vendor (Q4) | Accept; the design only constrains the subject line and secret handling (S10) |
| G12 | E9.3 states "critical urgency" without a persistence check | If Plasma ignores critical persistence the design leans on the repeat cadence | Covered by UX-19 plus the `fleet-notify test` evidence (UX-25) |

## 11. Unresolved flow gaps (need an owner or a trial answer)

**Status after the Phase 4 patch pass**: item 1 resolved (E5.5; cert trust still depends on Q3); item 2 resolved (E8.2c); item 3 resolved (E11.1, runs on the target); item 4 open until the owner spike (E9.4d, Q10); item 5 open (Q4, Q1); item 6 partly resolved (the `os_family` check in `fleet-preflight` exits 3 before pyinfra, E11.1a; other OS flows stay undecided, Q2); item 7 open until the one-time UI evaluation (E5.5c). The list below is the original text.

**Triad iteration 3 additions**: item 4 now has a committed fallback that does not depend on the spike result (UX-73: every toast is kept in a notification history and counted as unseen in `fleet-status show` and `fleet-briefing show`); item 5 keeps its open owner decision (Q4, plan Q11) but gains an interim local mitigation (UX-72: a loud `last poll` line and an independent watchdog timer); the residual that a stopped user session or powered-off onyx silences both is accepted, not solved.

1. Admin web UI address, port, and first-login credential flow are not in the plan (G4); cert trust story depends on Q3.
2. Red-stale escalation producer is undefined (G1); osctrl's environment-level inactive hours cannot express two roles.
3. Whether `make enroll` runs on the target laptop or can target a remote one (G5); the inventory model (`@local`) implies the target. Needs owner confirmation.
4. Plasma notification persistence, DND, and action support are unverified (G7); toasts may be silently dropped.
5. Out-of-band alert channel and wording depend on Q4 (heartbeat vendor); the server-on-onyx limit is only mitigated once Q4 is answered.
6. How non-Arch laptops (Q2) change preflight and error messages is unknown; `NotImplementedError` is the only defined behaviour.
7. Whether the osctrl SPA has a "needs attention" landing view is unverified; the briefing carries that job until the trial answers it.

## 12. UX id traceability matrix

Every UX id has an owning plan story (and task where one exists) and a validation row in `implementation/validation.md` ("UX Acceptance Tests"). Plan ids are `plan.md` story and task ids; the plan's acceptance criteria cite the UX id in brackets so a grep of `UX-n` in `plan.md` finds the owner.

| UX id | Plan story / task | UX id | Plan story / task |
|---|---|---|---|
| UX-1 to UX-5 | E2.6 (Tasks E2.6a, E2.6b) | UX-30, UX-31 | E9.2 (Task E9.2b) |
| UX-6 | E11.1 (Tasks E11.1a, E11.1d, E11.1c) | UX-32, UX-38 | E9.2 (Tasks E9.2b to E9.2d) |
| UX-7 to UX-9 | E11.1 (Tasks E11.1a, E11.1d) | UX-33 | E9.2 (Task E9.2b, hostile fixtures) |
| UX-10 | E11.1 (Task E11.1d) | UX-34, UX-35 | E9.2 (Task E9.2b) |
| UX-11, UX-12 | E6.2 (Task E6.2a) | UX-36 | E9.5 (Task E9.5a) |
| UX-13, UX-14 | E11.1 (Task E11.1d), E6.2 | UX-37 | E9.2 (Task E9.2b) |
| UX-15 to UX-18 | E9.3 (Tasks E9.3a, E9.3b, E9.3d) | UX-39, UX-40 | E8.2 (Task E8.2c), E2.6 |
| UX-19 | E9.3 (Task E9.3b) | UX-41 | E11.3 (Task E11.3a) |
| UX-20 to UX-24 | E9.3 (Tasks E9.3a, E9.3b) | UX-42 | E11.2 (Task E11.2a) |
| UX-25 | E9.4 (Tasks E9.4b, E9.4d) | UX-43 | E13.1 (Task E13.1a) |
| UX-26 to UX-28 | E9.4 (Tasks E9.4a to E9.4c) | UX-44 | E10.3 (Task E10.3a), E10.4 |
| UX-29 | E9.2 (Task E9.2b) | UX-45 | E12.2 (Task E12.2a) |
| UX-46 | E12.1 (Task E12.1b) | UX-47 | E2.6 (Task E2.6b) |
| UX-48 | E2.6 (Task E2.6b) | UX-49 | E9.4 (Task E9.4d) |
| UX-50, UX-51 | E5.5 (OWNER STEP E5.5c) | UX-52 | E5.5 (Task E5.5b) |
| UX-53 to UX-55 | E9.3 (Task E9.3d) | UX-56 | E9.3 (Task E9.3d), E9.5 (Task E9.5a) |
| UX-57 | E2.6 (Task E2.6b), E9.3 (Task E9.3b) | UX-58 | E2.6 (Tasks E2.6a, E2.6b) |
| UX-59 | E9.2 (Task E9.2b), E9.3 (Task E9.3c) | UX-60 | E9.4 (Task E9.4e) |
| UX-61 | E7.1 (Task E7.1a), E9.4 (Task E9.4e) | UX-62 | E2.1 (Task E2.1a), E9.2 (Task E9.2b), E9.3 (Task E9.3d) |
| UX-63, UX-64 | E9.4 (Task E9.4e) | UX-65 | E11.1 (Task E11.1a) |
| UX-66 | E9.2 (Task E9.2b) | UX-67 | E9.3 (Task E9.3d) |
| UX-68 | E9.3 (Task E9.3c), E5.5 (Task E5.5b) | UX-69 | E9.2 (OWNER STEP E9.2e) |
| UX-70 | E9.4 (Task E9.4d) | UX-71 | E9.4 (Tasks E9.4a, E9.4c) |
| UX-72, UX-73 | E9.5 (Task E9.5b) | UX-74 | E9.4 (Task E9.4e), E9.5 (Task E9.5a) |
| UX-75 | E8.2 (Task E8.2c), E9.2 (Task E9.2b), E9.3 (Task E9.3b), E11.2 (Task E11.2a) | | |

## 13. Implementation notes from the final triad run

Polish items the final UX review raised. They need no plan change; the worker that owns each story applies them.

1. **Away devices and the verdict (UX-63, UX-62):** a device inside an away window shows GREY `away until <date>` and, like a planned device, does not force `VERDICT: unknown` or suppress `fleet-notify allgreen`. State the rule in the E9.4 AC and test it.
2. **`fleet-notify list` is read-only:** it must not clear the unseen-notification count (UX-73). Only an explicit `fleet-notify seen` or an interactive `fleet-status show` clears it. Add a test that `list --json` leaves the count unchanged.
3. **T12 `long_unseen` repeats daily:** `ack` and `snooze` apply to T12 keys, so a retired but not yet decommissioned laptop can be silenced. Cover with one fixture.
4. **Sections 10 and 11 still carry the original gap text** (including `serve-webhook`). Collapse them to the status tables when E9.x touches this file.
5. **Dead-poller detection time:** the worst case is about 9 hours (3 hour staleness threshold plus the 6 hour watchdog cadence). Document it in the E9.5b AC as expected behavior.
6. **T12 `{reason}` comes from a closed reason set** so the 160-character body budget (UX-15) holds. Add the set to the template test.
