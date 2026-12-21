# Architecture research: fleet-osctrl

**Date**: 2026-12-20 | **Dimension**: architecture | **Labels**: VERIFIED = source opened or command run this session; INFERRED/UNVERIFIED = reasoning or recall, not checked.

No hotspot or architecture analysis (kibitzer, code-hotspot-analysis) was run for this new-infrastructure project; the Tech Debt Disposition below rests on reading the touched files directly. Earlier SDD runs overlap little: `project_plans/ssh-bastion/research/architecture.md` (327 lines) is the only one touching 1Password/secret conventions (bastion key from a 1Password item, `bastion_op_item` in `group_data/all.py`); `dotfiles-bootstrap-revamp/research/architecture.md` is about SSH config layout (VERIFIED by grep), so there is no prior decision on convergence timers or fleet inventory to inherit.

## Headline findings that change the brief

1. **osctrl has a built-in vulnerability module** (`--vuln-enabled`: OSV + CISA KEV matching, `vuln_findings`, alerting watcher) (VERIFIED: [ARCHITECTURE.md](https://raw.githubusercontent.com/jmpsec/osctrl/master/ARCHITECTURE.md) lines 81, 561; [pkg/vulns/README.md](https://raw.githubusercontent.com/jmpsec/osctrl/master/pkg/vulns/README.md) table). requirements.md says the README shows none; that is out of date. **But the match table has no Arch/Manjaro/pacman ecosystem**: it covers `deb_packages`, `rpm_packages`, `python_packages`, `npm_packages` (OSV) and Homebrew/macOS apps/Windows programs (NVD, "possible" only). So for Manjaro, CVE truth must still come from `arch-audit` published as a status record; osctrl vuln matching helps only for the pip/npm packages on onyx and for Debian/Ubuntu/RHEL laptops later.
2. **osctrl has native alerting for node inactive/recovered** with webhook/email/Slack/PagerDuty channels (README line 57). The stale-device metric (#5) is a built-in rule, not custom code. It does not solve the self-monitoring problem when the server is the monitored host (section 1.4).
3. **osctrl ships an Arch package** (`osctrl` meta-package, `[osctrl]` pacman repo at packages.osctrl.net, systemd target; ARCHITECTURE.md lines 599-621, VERIFIED) and **supports SQLite** via GORM, but Redis is a hard startup dependency (line 632) and read replicas are refused with SQLite. So Compose is not the only topology; a native-package install on Arch is possible. Which one to prefer is a trade-off below.
4. **security-updates-check writes no state**: it only `echo`es one summary line to the journal and sends notifications (VERIFIED: `stapler-scripts/security-updates-check`). The only JSON state is `~/.local/state/system-update-watch/state.json` (announcement `seen` list, `verdict`, `pending_review`; VERIFIED: `stapler-scripts/system-update-watch` lines 36-38, 157-164). A new per-device status record is net-new work, not a rename.
5. Tailscale on onyx: client 1.106.6 vs daemon 1.102.5 mismatch warning (VERIFIED: `tailscale status`); `docker` and `tailscale` installed, `osqueryd` not (VERIFIED: `which`).

## 1. Topology

### 1.1 Options

| | (a) Server on `onyx` (trial) | (b) Small always-on host | (c) Hosted elsewhere (Cloudflare) |
|---|---|---|---|
| Fit with requirements | Matches "trial on onyx, record how to move it" | Best long-term; none exists today (only onyx online; 4 Linux nodes unseen 600-900 days, VERIFIED requirements.md) | Not feasible as-is (below) |
| Self-monitoring | Server dies with the host it monitors | Server independent of onyx; still needs its own watchdog | Independent, if it worked |
| Cost/effort | Lowest: Compose staging stack or Arch package | New hardware/VM + backup + patching of one more box (which this project is meant to manage) | n/a |
| Durability | Weak: Compose volumes on a reinstallable desktop; needs `pg_dump` backup | Good | n/a |
| Tailscale exposure | `tailscale serve` or bind to tailscale0 | Same, plus ACL tag | n/a |

**Recommendation: (a) for the trial, designed as relocatable, with (b) as the post-trial target.** Make relocation cheap by (i) keeping everything in one Compose project with env-file config, (ii) addressing the server only by a stable MagicDNS/serve name stored in the inventory (`osctrl_url`), never `localhost`, so moving the server means changing one variable and re-running pyinfra, and (iii) a nightly `pg_dump` plus enroll-secret export to a path in the backup set. Moving later = restore dump, `tailscale serve` on the new host, flip the DNS name (or `osctrl_url`). Rollback stays as in requirements (stop the stack, `pacman -Rns osquery`; nothing depends on osctrl being up).

Compose vs native Arch package for the trial: Compose staging uses published Docker Hub images and a separate project/DB/ports 9443 (agents) and 9444 (frontend) (VERIFIED: [README](https://raw.githubusercontent.com/jmpsec/osctrl/master/README.md) "Docker staging"); it needs `OSCTRL_VERSION`, `JWT_SECRET`, `POSTGRES_DB_PASSWORD`, `OSCTRL_PASS` (VERIFIED). Native package gives systemd units and no Docker socket but installs PostgreSQL, Redis, nginx system-wide on the workstation and its `post-in` behaviour was not read. Prefer Compose for the trial (disposable, matches rollback), reassess for the always-on host. Note nginx in the stack terminates TLS with a cert you supply; the staging helper only makes a self-signed cert for `localhost` (VERIFIED, deploy/docker/README.md), which must be replaced (1.3).

### 1.2 Cloudflare (option c): evidence

- osctrl is Go services (`osctrl-tls`, `osctrl-api`) that require a SQL backend and **Redis at startup** (ARCHITECTURE.md line 632, VERIFIED) and hold long-lived listener processes. Cloudflare **Workers** run JS/Wasm isolates, not arbitrary Go server binaries or Redis clients over raw TCP (INFERRED from the Workers model; not re-verified this session). **D1** is SQLite-over-HTTP/bindings, not a PostgreSQL wire endpoint, and osctrl's SQLite mode still needs Redis. Verdict: osctrl cannot run on Workers+D1. INFERRED, high confidence.
- **Cloudflare Containers** exist ("Run serverless containers alongside Workers ... existing container images", VERIFIED: developers.cloudflare.com/containers, dateModified 2026-12-03). In principle the Compose images could run there, but it adds a public-cloud hosting bill, no tailnet identity, and moves enrollment endpoints toward public exposure, which violates "no new public exposure". Not recommended; not evaluated for pricing.
- **Cloudflare Tunnel** to publish osctrl-tls would put the osquery enrollment endpoint on a public hostname (Access service tokens could gate it but osqueryd cannot send custom headers per the flag set INFERRED). Reject for the same constraint.
- Where Cloudflare is useful: an optional **external dead-man's-switch receiver** (a Worker/cron that expects a heartbeat and emails or pings on silence) or DNS. Treated as an option in 1.4, not a platform.

### 1.3 Tailscale as identity and transport

- **Transport**: `tailscale serve --bg --https=443 https+insecure://localhost:9443` (or `tailscale serve` to a local proxy) exposes osctrl on `https://onyx.<tailnet>.ts.net` to tailnet members only; **Funnel stays off** (separate command; never enabled). VERIFIED the `tailscale serve` CLI exists and shares "within your tailnet" (Tailscale docs kb/1242); exact flag syntax for this version UNVERIFIED, check `tailscale serve --help` on 1.106.6 during implementation.
- **Certificates**: HTTPS must be enabled in the tailnet admin console, and `tailscale cert` issues a publicly trusted cert for the node's MagicDNS name; the doc warns machine names and tailnet DNS name go into the public Certificate Transparency ledger (VERIFIED: kb/1153). Consequence: osqueryd clients can trust the cert with the system CA bundle (no private CA to distribute; INFERRED, needs `--tls_server_certs` pointed at the system bundle path). `tailscale serve` also provisions and renews its own cert, which is simpler than feeding nginx a `tailscale cert` file. Rotation: serve handles it automatically (INFERRED); if nginx uses files, a pyinfra-managed systemd timer re-runs `tailscale cert` (renewal behaviour for file-delivered certs is documented as caller's responsibility, VERIFIED kb/1153 snippet).
- **Identity/ACL**: tag the server `tag:osctrl` and enrolled devices `tag:fleet`; ACL grants `tag:fleet -> tag:osctrl:443` and `autogroup:owner -> tag:osctrl:443,22`. Tagging requires the tag owner in the policy file and re-auth of the node (INFERRED; tailnet policy not read; owner decision, changes tailnet ACL = shared state, do not apply from automation).
- **Layered auth**: Tailscale proves the *device* can reach the port; osctrl still requires the enroll secret (per environment) for osquery and JWT for API/MCP. Neither is replaced by the tailnet.
- Remaining gap: other laptops must join the tailnet before enrolling (open question 4). Enrollment procedure assumes `tailscale status` shows the device.

### 1.4 Self-monitoring and dead-man's switch

The server on onyx cannot alert that onyx is down. Design: **layered heartbeats**, cheapest first.

1. Each device's status-record writer (section 2) pings an external endpoint on success: `curl -fsS https://<heartbeat-url>` (healthchecks.io-style; free hosted service or a ~20-line Cloudflare Worker + cron trigger + email). Silence beyond a grace period alerts the owner through a channel that does not depend on onyx. Include onyx itself, so "server host dead" and "osctrl dead on a live host" are distinguishable (osctrl `/livez` `/readyz` are unauthenticated probes, VERIFIED README line 63; the heartbeat job should hit `/readyz` and report that status, not just "timer ran").
2. osctrl's own inactive-node alert rule covers *other* devices while the server is up.
3. Post-trial, server on (b) host with the same heartbeat; onyx then becomes just another monitored node.

Which external service is an open decision (new vendor vs Cloudflare Worker you own). Default recommendation: Worker + cron + email, since Cloudflare access exists; UNVERIFIED that the MCP can deploy Workers here (not tested).

## 2. Data flow and consistency

```mermaid
flowchart LR
  subgraph Device["Device (onyx, later laptops)"]
    OQ["osqueryd (root)"]
    TM["systemd timers:<br/>system-update-watch,<br/>security-updates-check,<br/>converge"]
    SR["status record<br/>~/.local/state/fleet/status.json"]
    PY["pyinfra deploys"]
  end
  subgraph Server["Server (onyx trial, later always-on host)"]
    TS["tailscale serve (TLS)"]
    NG["nginx"]
    TLS["osctrl-tls"]
    API["osctrl-api (+ /api/v1/mcp)"]
    FE["frontend"]
    PG[("PostgreSQL")]
    RD[("Redis")]
  end
  GIT[("git repo (dotfiles)")]
  OP["1Password (op)"]
  HB["external heartbeat receiver"]
  CL["Claude Code"]
  TM --> SR
  TM -- "heartbeat" --> HB
  SR -- "read via file/table query" --> OQ
  OQ -- "enroll/config/log/distributed (TLS)" --> TS --> NG --> TLS
  TLS --> PG
  TLS --> RD
  API --> PG
  API --> RD
  FE --> API
  CL -- "MCP, bearer token, read-only" --> API
  GIT -- "pull" --> PY
  PY -- "writes enroll secret, osquery flags" --> OQ
  OP -- "enroll secret / JWT" --> PY
```

### 2.1 The osquery protocol path (VERIFIED from README/ARCHITECTURE; protocol details are standard osquery remote API)

`enroll` (enroll secret -> node_key) -> `config` (packs/schedule from the environment) -> `log` (status + result batches) -> `distributed_read/write` (ad-hoc queries from the operator or Claude via API). osctrl-tls persists to PostgreSQL (logs only if the DB logger is on; log tables need it, ARCHITECTURE.md line 505) and caches in Redis. Retention: set `log_retention_days` (README line 58) to bound growth, per requirements.

### 2.2 Where status records enter

Open question 5 options, with a recommendation:

| Option | Pros | Cons |
|---|---|---|
| **A. Scheduled osquery query over files the timers write** (`file_lines`/`parse_json` on `status.json`, or `augeas`-free `file` + `json` table) | No extension, no extra auth, flows through the normal result log; shows up in osctrl and MCP | osquery `parse_json` table availability and version on 5.23.1 must be confirmed (UNVERIFIED); differential results on a changing file need care |
| B. osquery extension exposing a custom `fleet_status` table | Typed columns | Needs extension delivery (osctrld supports it, ARCHITECTURE.md line 450) plus a build/sign pipeline; more moving parts |
| C. Push to osctrl API | Simple | Second auth path, bypasses osquery, not replayable |

**Recommend A**, falling back to B only if `parse_json`/equivalent is unavailable. The record is JSON written atomically (tmp file + rename) by one small `fleet-status` writer script (new, in `stapler-scripts/`) that *reads existing outputs* instead of re-implementing them: pending count via `checkupdates`, fixable CVEs via `arch-audit --upgradable`, reboot via the same kernel comparison as `security-updates-check` (extract that logic into a shared function or have the check script print JSON with `--json`; do not duplicate it), `system-update-watch`'s state (`verdict`, `pending_review`, latest announcement id), plus the converge fields.

Suggested schema: `{schema:1, host, role, written_at, converge:{sha, at, result, tier_user, tier_root_pending}, patch:{pending, fixable_cves[], reboot_required, kernel_running, kernel_installed}, watch:{latest_id, verdict, pending_review}}`.

### 2.3 Ownership

- **Last converge / git SHA is owned by the device** (the converge runner writes it after a run; the repo is the desired state, the device is the witness). osctrl is a read replica of that fact, never its source. Staleness of the *record itself* (`written_at`) is checked server-side so a stuck writer is distinguishable from a stuck osqueryd.
- osctrl owns: enrollment identity (node key, UUID), check-in age, query results, alerts. Git owns: desired state (inventory, roles). Neither writes the other's data.
- Consistency is eventual and one-directional (device -> server). No distributed write conflict exists; the only race is a reader seeing a status file mid-write, solved by atomic rename.
- Manjaro lag: `arch-audit` can flag CVEs not yet fixed in Manjaro's branch; the record carries `fixable` only from `--upgradable` (as the existing script does) so a fix pending in the configured repos is the criterion, not upstream Arch.

## 3. Write side: pull-based convergence

### 3.1 The sudo problem (VERIFIED)

`common.py:shell_ok` docstring (lines 107-127) records that pyinfra's local connector never attaches a pty and only prompts and retries for commands carrying `_sudo`, and that a bare embedded `sudo` hangs "timed out reading password". From a systemd timer there is no tty, so any `_sudo=True` operation in a timer run fails or hangs. Counts of sudo-using deploys (VERIFIED by grep): memory_optimizer 26, local_repo 6, secrets 4, security_updates 4, btrfs_maintenance 3, sudo_mfa 3, claude_desktop 2, homebrew 2, nix 1, shell 1. 19 deploys call `shell_capture`/`shell_ok` (VERIFIED), which the brief says still execute under `--dry`.

### 3.2 Options evaluated

| Pattern | Verdict |
|---|---|
| Run whole pyinfra from a root system service | Rejected: executes code from a user-writable git checkout as root, an easy privilege escalation, and `main.py` assumes `~` is the user's home (uses `os.path.expanduser`, `Path.home()`). |
| NOPASSWD sudoers drop-in for specific commands | Narrow variants are acceptable only for commands that cannot install arbitrary code. `pacman -S`, `systemctl enable`, `tee` to `/etc` are all root-equivalent; do **not** whitelist them. Possible for idempotent read-ish commands only; low value. |
| polkit rule | Same escalation concern for `systemd`/`pkexec` actions; skip. |
| **Tiered convergence (recommended)** | Split by privilege. **User tier** (dotfiles, shell, llm_sync, asdf, overlays, fonts, tymuxd, pi, ai_tools, github, secrets-verify, ssh_bastion_client; anything without `_sudo`) runs unattended from a **systemd user timer**. **Root tier** (security_updates timers, local_repo, memory_optimizer, btrfs_maintenance, sudo_mfa, osquery package install) is never run by the timer. The timer instead *detects* root-tier drift (git SHA differs from `converge.root_sha`, or a root-tier deploy's `--dry` plan is non-empty, see 3.4), records `tier_root_pending: true`, and notifies via the existing `notify-send` pattern with a button opening Claude with a runbook skill (mirrors how `system-update-watch` hands off). A human then runs `make converge-root` in a terminal. |

This matches existing precedent: OS-level updates stay human-approved (requirements Out of Scope; `security_updates.py` docstring: "Installing stays a human step").

Implementation shape: `main.py` already sequences `run_step(...)`; add `host.data.converge_tier` (`user`, `root`, `all`; default `all` for interactive runs) and a `tier` attribute on each deploy (a small registry in `common.py` or a `TIERS` dict in `main.py`) so the timer runs `pyinfra inventory.py main.py --data converge_tier=user -y`. Deploys that mix both (e.g. `homebrew.py`, `shell.py` have one `_sudo` each) need splitting or a per-operation guard, an additional cost to flag for planning.

### 3.3 Mechanics

- **Clean checkout**: timer works on `~/.local/share/fleet/checkout` (a separate clone, not `~/dotfiles` where the owner has uncommitted work; at session start `git status` showed untracked `project_plans/fleet-osctrl/`, VERIFIED). `git fetch --depth 1 && git reset --hard origin/master` there; refuse to run if the fetched commit is not signed or not on the expected branch (optional hardening).
- **Locking**: `flock -n ~/.cache/fleet/converge.lock` in the unit's `ExecStart` wrapper; second run exits 0 quietly and records `skipped`.
- **Idempotence**: every operation uses pyinfra operations (idempotent diff-then-apply). Raw `shell_capture` mutations are the exceptions; list them as defects to convert before enabling the timer (rule in requirements Risk Control).
- **Failure reporting**: `run_step` already prints per-deploy banners, timing and a summary to stderr and writes full output to `~/.cache/pyinfra/diag/` (VERIFIED common.py lines 188-242). The wrapper captures exit status and the failing step name, writes `converge.result` and `converge.sha` into the status record, and sends a `notify-send` on failure. systemd `OnFailure=` is a second path.
- **Dry-run honesty**: `pyinfra --dry` still runs `shell_capture` mutations (stated in requirements; `fbg` precedent in `bootstrap-pyinfra/README.md` line 38). Therefore *do not* use `--dry` as the drift detector until the 19 shell-using deploys are audited. Interim drift signal = SHA comparison, which needs no pyinfra run.
- **Scheduling**: reuse the `deploy_timer(...)` helper (below) with `on_calendar="hourly"` or daily and `Persistent=true` so a laptop that was asleep converges on wake.

### 3.4 Inventory with roles

Today `inventory.py` is `hosts = ["@local"]` (VERIFIED). Proposed single source of truth `bootstrap-pyinfra/fleet.toml` (or `inventory.py` data) with devices keyed by hostname and role lists; pyinfra reads it:

- `inventory.py` derives `hosts = ["@local"]` as today for the *pull* case (each device converges only itself), choosing the matching device record by `hostname()`; unknown hostname -> role `unmanaged` and refuse to enroll.
- Roles map to pyinfra **group_data**: add `group_data/role_workstation.py`, `role_server.py` etc. loaded via inventory group assignment (`hosts = {"role_workstation": [("@local", {...per-host data})]}` is the pyinfra tuple syntax, UNVERIFIED for this version). Role flags replace today's `--data` toggles (`sudo_mfa_enabled`, `memory_optimizer_enabled`, etc.).
- Roles map to **osctrl**: environment = fleet (single env `personal`), **tags** = `role:workstation`, `os:manjaro`, `tier:trial`. The enroll flow assigns tags at enrollment (osctrl supports node tags, README line 45-46; exact enroll-time tagging API UNVERIFIED), so queries/alerts can scope by role. Hostname is the join key between git inventory and osctrl node. A reconciliation check (device in inventory but not in osctrl, or the reverse) is a cheap server-side alert.
- `@local` pull model means no SSH from a control host and no inventory secrets; push mode (pyinfra over SSH to laptops) is not needed.

## 4. Integration points (VERIFIED by reading)

- `bootstrap-pyinfra/main.py`: linear `run_step(...)` list, `host.data` gating for opt-ins; add `osquery` (new deploy) after `security_updates` and before `system_update_watch`.
- `deploys/security_updates.py`: `deploy_timer(base, description, exec_start, extra, *, unit_dir, user, on_calendar)` and `service_unit`/`timer_unit` are directly reusable for the converge timer, the status-writer timer, the heartbeat, and `pg_dump` backup; `system_update_watch.py` already imports it across deploys (`from deploys.security_updates import USER_UNIT_DIR, deploy_timer`). Gap: `service_unit` has `Nice=19`/`IOSchedulingClass=idle` hard-coded and no `flock`, `OnFailure=`, `TimeoutStartSec`, or `WorkingDirectory`; extend with optional kwargs.
- `common.py`: `run_step`/`summarize_output` for failure UX; `is_archlinux`, `hostname()`, `shell_ok/shell_capture`.
- `stapler-scripts/system-update-watch`: `state.json` fields and `gather_context()` (JSON of pending names, `reboot_hints` via `REBOOT_PACKAGES`) already compute what the status record needs; reuse via the existing `gather` subcommand (line 256 prints it) rather than re-deriving.
- `stapler-scripts/security-updates-check`: no machine-readable output today; add `--json` or have the writer share logic (see 2.2).
- `.claude/skills/manjaro-update/SKILL.md`: the human-approved root-tier handoff pattern ("The Bash tool can't type a sudo password: ask the user to run root commands with `!`"), reusable as the `converge-root` runbook; add a sibling skill rather than overloading it.

## 5. Tech Debt Disposition

| Area | Recommendation | Why |
|---|---|---|
| `bootstrap-pyinfra/inventory.py` (+ `group_data/all.py`) | **Refactor-first** (small) | One-line file today, so changing it is cheap, but role-based data and a tier registry must exist before enrollment procedure and converge timer can depend on them; doing it afterwards forces rework in every consumer. |
| `deploys/security_updates.py` `deploy_timer` helper | **Extend as-is** (add optional kwargs, keep the signature backward compatible) | It already serves two deploys and has tests (`test_security_updates.py`, `test_system_update_watch.py`); the new timers need only `flock`/`OnFailure`/`WorkingDirectory`, additive. Consider later moving it into `common.py`, because `system_update_watch` importing from a sibling deploy is a smell, but that is not a blocker. |
| `common.py` (`shell_capture`, `run_step`) | **Isolate via seam** | The 19 shell-using deploys make `--dry` dishonest; do not rewrite them under this project. Add the tier registry and an `ops_only`/`mutates` marker in `common.py` and convert deploys opportunistically; new osquery/fleet deploys must use operations only. |

## 6. Event-Command-Policy table

Bounded contexts: **Provisioning/Convergence** (git inventory, pyinfra, tiers), **Visibility/Inventory** (osquery, osctrl, enrollment, staleness), **Patch/Update** (pacman, arch-audit, reboot), **Briefing/Analysis** (announcement feed, Claude, runbooks).

| Context | Event | Triggering actor/system | Policy ("whenever event, then...") | Command | Actor/system executing |
|---|---|---|---|---|---|
| Provisioning | `Inventory Changed` (git push) | Owner | Whenever inventory/roles change, devices pick it up on next pull | `Fetch and Converge (user tier)` | converge timer on device |
| Provisioning | `Root Drift Detected` | Converge timer (SHA differs from root SHA) | Notify; do not auto-apply | `Notify Owner (open runbook)` | notify-send + Claude skill |
| Provisioning | `Convergence Failed` | pyinfra wrapper | Whenever failed, record result, notify, keep last-good SHA | `Write Status + Notify` | wrapper / `OnFailure=` |
| Provisioning | `Convergence Succeeded` | pyinfra wrapper | Update status record and heartbeat | `Write Status Record`, `Send Heartbeat` | wrapper |
| Visibility | `Device Enrolled` | osctrl-tls on first `enroll` | Assign role tags; verify hostname in git inventory | `Tag Node`, `Reconcile Inventory` | osctrl / MCP (gated write) |
| Visibility | `Device Went Stale` | osctrl inactive-node rule | Alert after N days | `Send Alert (channel)` | osctrl alert worker |
| Visibility | `Device Recovered` | osctrl | Close alert | `Resolve Alert` | osctrl |
| Visibility | `Status Record Stale` | Server-side check on `written_at` | Alert distinct from node staleness | `Send Alert` | osctrl rule / scheduled query |
| Visibility | `Server Unreachable` | External heartbeat silence | Alert owner via independent channel | `Notify Owner` | Cloudflare Worker / heartbeat service |
| Visibility | `Osqueryd Not Running` | Absence of check-ins while heartbeat alive | Alert | `Send Alert` | osctrl + heartbeat comparison |
| Patch | `Fixable CVE Detected` | arch-audit (status record) or osctrl vuln finding (pip/npm/deb) | Notify; hand to briefing | `Notify` and `Open manjaro-update skill` | security-updates-check / osctrl alert |
| Patch | `Updates Downloaded` | `pacman-download-updates` timer | None; updates remain human-installed | `(none)` | root timer |
| Patch | `Reboot Required` | security-updates-check / status record | Notify; tee up reboot only with owner yes | `Notify`, `Tee Up Reboot` | notify-send + Claude skill (owner runs `sudo`) |
| Briefing | `Announcement Published` | system-update-watch (Manjaro forum feed, untrusted data) | Brief with tool-less Claude, notify with verdict | `Generate Briefing`, `Notify` | system-update-watch |
| Briefing | `Briefing Reviewed` | Owner clicks notification | Start interactive runbook | `Run manjaro-update skill` | Claude Code |
| Briefing | `Fleet Question Asked` | Owner | Query via MCP, read-only | `Query Fleet (list_nodes, query results)` | Claude via osctrl MCP |

## 7. Security architecture

- **Enroll secret**: stored in 1Password; pyinfra reads it with `op read "op://<vault>/<item>/enroll_secret"` at deploy time and writes it to `/etc/osquery/enroll.secret` mode 0600 root, never into git or the Compose env committed to the repo (precedent: `bastion_op_item` pattern, `group_data/all.py` and ssh-bastion research). `op` needs an unlocked session, a real-terminal step: another reason enrollment is a root-tier, human-run step. Rotating the secret = new item version + re-run converge-root; osctrl environment supports changing it (INFERRED).
- **JWT/API token**: server `JWT_SECRET`, `POSTGRES_DB_PASSWORD`, `OSCTRL_PASS` come from 1Password into the `.env.staging` (git-ignored per osctrl README, VERIFIED) on the server host at deploy time. The MCP service-user token (`mcp-agent`, per MCP.md lines 38-51, VERIFIED) lives in 1Password and is injected into Claude's MCP config via `op run`/env var `OSCTRL_API_TOKEN` (docs say prefer env var over flag: visible in process list, VERIFIED MCP.md line 63).
- **MCP exposure**: use the **hosted `/api/v1/mcp`** (HTTP behind tailnet) or standalone stdio `osctrl-mcp` launched by Claude; both are token-bounded: "that token's per-environment permissions are the only thing bounding the agent" (VERIFIED MCP.md line 34-35). Read-only by default: hosted mode is `enabled: false` and writes are separately gated by `--mcp-allow-writes` (VERIFIED MCP.md lines 109-113); create the `mcp-agent` user with `--user` (read-level) permissions via `osctrl-cli user change-permissions` (VERIFIED line 42). Enrollment secrets and certs are deliberately excluded from `list_environments` output (VERIFIED line 152).
- **Prompt-injection posture**: osquery results and Manjaro announcements are untrusted data surfaced to Claude; the MCP token must stay read-only so injected text in a query result cannot trigger writes. Do not enable `distributed` query-creation tools for Claude without the write gate.
- **TLS on a tailnet-only service**: see 1.3; `tailscale serve`-managed cert (public CA, CT-logged names) preferred; Funnel off; osctrl nginx bound to `127.0.0.1` or the tailscale0 address only, not `0.0.0.0` (the dev compose publishes ports, VERIFIED by `ports:` lines; staging file not read, check it before use).
- **osqueryd privilege**: runs as root by design (reads packages, processes, files). Mitigate by: flags file `0600`, config read-only from the server, **disable carves and `distributed` ad-hoc query tools unless needed** (carves exfiltrate files; INFERRED osctrl carve feature from README line 46), restrict the osquery `--disable_extensions`/default, and use scheduled packs that are owned by git (rabbit-hole: do not let hand-written packs fork a second config system; keep packs in the repo and applied by pyinfra to the osctrl environment via `osctrl-cli`/API).
- **Docker socket**: nothing in the stack needs the socket; do not mount `/var/run/docker.sock` into any container. The owner's user being in the `docker` group is root-equivalent on onyx (INFERRED, standard Docker caveat): consider rootless/`podman`, or run Compose via the human root tier only. Converge timer (user tier) must not call `docker`.
- **Backups/retention**: Postgres dump contains inventory (security classification: confidential per requirements); encrypt at rest (restic/age, key in 1Password) if shipped off-host.

## 8. Diagram 2: enrollment sequence

```mermaid
sequenceDiagram
  autonumber
  actor Owner
  participant Git as git inventory
  participant PY as pyinfra (root tier, terminal)
  participant OP as 1Password (op)
  participant TS as Tailscale serve (osctrl)
  participant OQ as osqueryd (device)
  participant TLS as osctrl-tls
  participant DB as Postgres/Redis
  participant API as osctrl-api/MCP
  participant CL as Claude
  Owner->>Git: add device + role to inventory
  Owner->>PY: run converge-root on new laptop (needs sudo, tailnet joined)
  PY->>OP: op read enroll secret
  OP-->>PY: secret
  PY->>PY: install osquery, write enroll.secret (0600), flags (tls_hostname, system CA)
  PY->>OQ: systemctl enable --now osqueryd
  OQ->>TS: POST /enroll (secret)
  TS->>TLS: forward (tailnet identity only)
  TLS->>DB: create node, return node_key
  OQ->>TLS: config, then periodic log (status + results)
  TLS->>DB: persist, update activity
  Note over OQ,TLS: scheduled query reads fleet status.json
  CL->>API: MCP list_nodes / query results (read-only token)
  API->>DB: read
  API-->>CL: JSON (untrusted data)
```

## 9. Risks and open items for planning

- The osquery 5.23.1 vs osctrl schema 5.24.1 skew and whether `parse_json`/needed tables exist on 5.23.1 (UNVERIFIED); verify by running `osqueryi` after install (other research dimensions cover pacman visibility).
- `tailscale serve` flags, tag/ACL ownership, and enroll-time tag assignment need a hands-on check on onyx; Tailscale client/daemon version mismatch (1.106.6 vs 1.102.5) should be resolved first (restart `tailscaled`).
- Root-tier deploys have never run on this machine (requirements Feasibility Risks); enroll them first, interactively, before enabling the user-tier timer.
- Decision needed from owner: external heartbeat vendor (Cloudflare Worker vs hosted service); long-term server host.
- Enabling `--vuln-enabled` costs OSV downloads (`--vuln-max-download-mb` caps) and gives little for Manjaro; recommend off for the trial, on later only if Debian/Ubuntu laptops enroll. The brief should be updated to remove "osctrl has no vulnerability matching".

## Sources

- osctrl: https://github.com/jmpsec/osctrl (README, ARCHITECTURE.md, MCP.md, pkg/vulns/README.md, docker-compose-dev.yml, deploy/docker/README.md; fetched 2026-12-20 from master).
- Tailscale: https://tailscale.com/kb/1242/tailscale-serve, https://tailscale.com/kb/1153/enabling-https.
- Cloudflare Containers: https://developers.cloudflare.com/containers/.
- Local: `bootstrap-pyinfra/{main.py,common.py,inventory.py,group_data/all.py,deploys/security_updates.py,deploys/system_update_watch.py}`, `stapler-scripts/{system-update-watch,security-updates-check}`, `.claude/skills/manjaro-update/SKILL.md`.
