# Research: FEATURES (fleet-osctrl)

Date: 2026-12-20. Labels: VERIFIED = source opened or command run this session; INFERRED = reasoned from verified facts or prior knowledge, not opened.
Raw fetches were saved under the session scratchpad; links below are the primary sources.

## 0. Headline findings (change the plan)

1. **osquery 5.23.1 (the `extra` package) has no `pacman_packages` and no `flatpak_packages` table.** Both specs 404 at tag 5.23.1 and exist at 5.24.0 (VERIFIED: `curl` of `raw.githubusercontent.com/osquery/osquery/{5.23.1,5.24.0}/specs/linux/pacman_packages.table` gave 404 / 200; `systemd_units.table` at 5.23.1 gave 200, so the tag is valid). Open Question 1 is answered: not in core at the packaged version. Spec at 5.24.0: [pacman_packages.table](https://raw.githubusercontent.com/osquery/osquery/5.24.0/specs/linux/pacman_packages.table) (name, version incl. epoch, source, arch, install_reason, install_time...). Options: wait for `extra` to ship 5.24.x, build 5.24.x into the `[stapler]` local repo (skill `arch-local-repo-package`), or collect via ATC/extension (section 2).
2. **osctrl already has vulnerability monitoring, contradicting the requirements' Rabbit Hole ("README shows no vulnerability matching").** `pkg/vulns`: `--vuln-enabled`, OSV + CISA KEV (+ optional NVD) matching, `vuln_finding` alert rules with `kev`/`critical`/`high` thresholds ([pkg/vulns/README.md](https://github.com/jmpsec/osctrl/blob/master/pkg/vulns/README.md), VERIFIED). **But coverage is Debian/Ubuntu/RHEL-family/PyPI/npm only; Arch/Manjaro pacman is not listed and "other distributions" are explicitly counted "not assessed"** (same README). So for Manjaro the CVE signal must still come from `arch-audit`; osctrl's matcher is useful for the python/npm inventory and for later Ubuntu/Debian laptops, and for Fedora/Ubuntu-type laptops it replaces custom work.
3. **osctrl has no "read file contents" table path** and the repo's timers write no machine-readable output: `security-updates-check` only `echo`es one line to the journal and calls `notify-send` ([stapler-scripts/security-updates-check:24-37](../../stapler-scripts/security-updates-check)); `system-update-watch` writes `~/.local/state/system-update-watch/state.json` with `seen`, `verdict`, `pending_review`, `title`, `link`, `briefing_path` ([system-update-watch:36-38,157-164,226-234](../../stapler-scripts/system-update-watch)) but nothing about pending/fixable/reboot. A new status-record writer is required regardless of osquery path.
4. osctrl MCP ([MCP.md](https://github.com/jmpsec/osctrl/blob/master/MCP.md), VERIFIED) read tools: `fleet_stats`, `search_nodes`, `get_node`, `list_osquery_tables`, `get_table_schema`, `list_queries`, `get_query_results`, `list_saved_queries`, alert/baseline reads (`list_alert_rules`, `list_baselines`, `get_node_drift`...). **No read tool returns findings or software inventory directly**; "which devices have a fixable CVE" must be answered via `run_query` (a write tool, gated) + `get_query_results`, or via a scheduled-query result / baseline drift. This conflicts with "read-only by default" (success metric 4) unless answers come from scheduled results or baselines. Hosted MCP audits every call (MCP.md "Audit trail"); standalone `osctrl-mcp` does not (only API handler rows). Prefer hosted `/api/v1/mcp` for the audit requirement. Endpoint-returned text is flagged as untrusted by osctrl itself.

## 1. Feature landscape and capability matrix

Sources: osctrl [README](https://github.com/jmpsec/osctrl) and [ARCHITECTURE.md](https://github.com/jmpsec/osctrl/blob/master/ARCHITECTURE.md) (VERIFIED); FleetDM [fleetdm.com/linux](https://fleetdm.com/linux) (VERIFIED page text: "See what's installed on Linux hosts, including pacman packages", lists Manjaro as recognised with full software inventory); Kolide: SaaS-only per requirements, features not re-fetched (INFERRED/UNVERIFIED).

| Capability | osctrl native | Plain osquery pack | Our timers / pyinfra | Needs custom code | Notes |
|---|---|---|---|---|---|
| Device inventory (hostname, OS, kernel, hw) | Node list, `get_node`, `fleet_stats`, per-platform breakdown | `system_info`, `os_version`, `kernel_info`, `uptime`, `cpu_info` | - | no | VERIFIED tables exist at 5.23.1 (kernel_info; others in specs/) |
| Stale-device detection | Alert rule on node state "inactive/recovered"; `api/inactive_hours` env override, default global (ARCHITECTURE.md lines 344-374) | - | Optional tailscale cross-check | no | Server cannot flag itself down (Rabbit Hole); needs an external heartbeat (healthchecks-style push or tailscale `last seen`) for the host running the server |
| osqueryd down | `osctrld_osquery_down` gauge + `node_osctrld_status` (needs osctrld service mode) | `osquery_info` | systemd unit health | no | Only if osctrld used; otherwise stale-inactive covers it |
| Software inventory (pacman) | Only via query/pack; vuln profiles exclude Arch | `pacman_packages` **absent at 5.23.1** | Timer dumps `pacman -Q` | ATC/extension or upgrade osquery | Section 0.1 |
| Software inventory (flatpak/brew/AUR/pip/npm) | `python_packages`, `npm_packages` feed vuln matcher | `python_packages`, `npm_packages` (200 at 5.23.1); `flatpak_packages` absent at 5.23.1; `homebrew_packages` 404 at `specs/posix` in 5.23.1 (macOS table only, INFERRED) | Timer dumps `flatpak list`, `brew list --versions`, `pacman -Qm` (AUR) | yes for flatpak/AUR/linuxbrew | |
| Fixable CVE (Arch) | None for pacman | - | `arch-audit --upgradable` (existing) | Status record | Boundary: ingest, don't match (requirements) |
| Fixable CVE (Debian/Ubuntu/RHEL/PyPI/npm) | Yes, OSV/KEV matcher + alerts | - | - | no | For later laptops if they are those OSes |
| CISA KEV | Yes inside matcher (flag/escalation) | - | - | for Arch: KEV x arch-audit CVE ids join | arch-audit prints CVE ids; KEV join is a small script, INFERRED |
| Pending updates / reboot-needed | Posture has no reboot check | Compare `kernel_info.version` vs installed pkg - needs pacman table | `security-updates-check` already computes both | Status record | |
| Timer health | - | `systemd_units` (linux, 5.23.1 VERIFIED; filter `id LIKE '%update%'`; user units are NOT visible to system osqueryd - see 2.3) | - | maybe | |
| Alerting channels | Webhook, email, Slack, Teams, PagerDuty, Opsgenie, SNS; cooldown, silence, ack (README) | - | `notify-send` patterns exist | Webhook-to-ntfy/notify bridge | Local desktop toast needs a receiver on the box |
| Claude/MCP fleet queries | Hosted `/api/v1/mcp` + standalone; read tools above; per-call audit (hosted) | - | - | Possibly a skill wrapping prompts | Section 0.4 caveat |
| On-demand live query/console | Distributed queries, read-only node console, file explorer, carves | `osqueryi` | - | no | |
| Posture / drift | Posture score, baselines with drift (`--baseline-enabled`) | - | - | no | Baselines are the read-only way to ask "is X true on all nodes" via MCP (`list_baselines`, `get_node_drift`) |
| Retention | `log_retention_days` etc.; default 0 = forever | - | - | pyinfra sets | ARCHITECTURE.md lines 87-117 |
| Enrollment/provisioning | enroll secret, `osctrld` service mode (config/flags/extensions sync, upgrades) | flags file | pyinfra | pyinfra deploy | |
| Software install / remote lock / wipe | No | No | pyinfra (pull) | - | FleetDM Linux MDM does scripts/lock/wipe (fleetdm.com/linux); out of scope |

## 2. Concrete query / pack designs (Manjaro KDE, then generic Linux/macOS)

Table existence at **5.23.1**, checked by HTTP status of `raw.githubusercontent.com/osquery/osquery/5.23.1/specs/<path>.table` (VERIFIED, 200 = present):

| Need | Table(s) | 5.23.1? |
|---|---|---|
| hardware/OS/kernel | `system_info`, `os_version`, `kernel_info`, `uptime`, `cpu_info`, `platform_info` | kernel_info 200; others present in the specs/ listing (master) - INFERRED present at 5.23.1 |
| running kernel | `kernel_info.version` (uname -r equivalent) | 200 |
| installed packages | `pacman_packages` | **404** (5.24.0: 200) |
| flatpak | `flatpak_packages` | **404** (5.24.0: 200) |
| systemd units | `systemd_units` | 200 |
| browsers/extensions | `chrome_extensions`, `firefox_addons` | 200 / 200 |
| python/npm | `python_packages`, `npm_packages` | 200 / 200 |
| docker | `docker_containers`, `docker_images`, `docker_info` (`specs/posix`) | docker_containers 200 |
| listening ports | `listening_ports` | 200 |
| secure boot | `secureboot` | 200 |
| prom scrape | `prometheus_metrics` | 200 |
| http fetch | `curl` | present (spec fetched) |
| tailscale | no table; derive from `interface_addresses` (`tailscale0`), `processes` (tailscaled), `listening_ports`; node/online state from tailnet is better read via the existing `tailscale status --json` timer record | - |
| AUR / linuxbrew | no table | - |

### 2.1 How timer output gets into osquery (decision input for architecture)

No `file_lines`/`read_file`-style table exists in `specs/` (VERIFIED: grep of the specs/, linux/, posix/, utility/ listings found only `file`, `hash`, `augeas`, `curl`, `prometheus_metrics`, `magic`...). `file` returns metadata (mtime, size) only. Candidate paths, ranked:

1. **ATC (auto_table_construction) over a SQLite file the timers write** (e.g. `/var/lib/fleet-status/status.db` or per-user `~/.local/state/...`): zero daemon, osquery-native, appears as a table to osctrl queries, MCP, baselines. ATC being sqlite-only is from osquery docs knowledge (INFERRED; I could not open the 5.23.1 parser source: the guessed raw path 404'd). Needs a validation spike.
2. **`prometheus_metrics` table scraping a localhost textfile-style exporter** (200 at 5.23.1, VERIFIED). Numeric only (metric_value DOUBLE), poor for CVE lists, fine for `reboot_needed`, `pending_updates`, `fixable_cves`, `last_converge_unixtime`.
3. **`curl` table against `http://127.0.0.1:PORT/status.json`** + `json_extract`: the curl implementation uses osquery's own `http::Client` (curl.cpp includes `osquery/remote/http_client.h`, VERIFIED), so it is HTTP(S) only, no `file://` (INFERRED from that, protocol allow-list not read). Requires a tiny local server unit; larger attack surface. JSON1 availability not verified.
4. **osquery extension (Go/Python thrift)** exposing a `stapler_status` table, deployable via osctrl's extension library (README: super admins upload extension binaries up to 64 MB/platform; osctrld service mode installs them with hash verification and rollback). Most flexible, most code; would also provide `pacman_packages` on 5.23.1.
5. **Push API / out-of-band** (timer POSTs status to a small endpoint): bypasses osquery, loses osctrl UI/MCP integration.

Recommendation for the planner: ATC (1) for the status record + a `pacman -Q` dump table, and re-evaluate when `extra` ships osquery 5.24+ (then `pacman_packages` and `flatpak_packages` are native and only the status record needs ATC). Use `systemd_units` for system-level units; our timers are **user** units (`system-update-watch`, `security-updates-check`, `local-repo-build` under `~/.config/systemd/user`, per deploys at `bootstrap-pyinfra/deploys/security_updates.py:102-130`), which a root osqueryd's `systemd_units` likely does not show (INFERRED; verify in the trial), so health should be recorded as `last_success_unixtime` in the status record instead.

### 2.2 Proposed schedule (pack "stapler-base"; intervals are trial defaults, not measured)

| Query name | SQL sketch | Mode / interval |
|---|---|---|
| `host_identity` | `SELECT hostname, uuid, cpu_brand, physical_memory, hardware_vendor FROM system_info;` + `os_version` | snapshot, daily |
| `kernel_running` | `SELECT version, arguments FROM kernel_info;` | snapshot, 6h |
| `pkg_pacman` (5.24+) | `SELECT name, version, install_reason FROM pacman_packages;` | differential, daily |
| `pkg_flatpak` (5.24+) | `SELECT app_id, version, installation FROM flatpak_packages;` | differential, daily |
| `pkg_python`, `pkg_npm` | `python_packages`, `npm_packages` (also feeds `vuln-linux` profile) | differential, daily |
| `browser_ext` | `chrome_extensions` JOIN `users`; `firefox_addons` | differential, daily |
| `docker_state` | `SELECT name, image, state, status FROM docker_containers;` | snapshot, 1h |
| `listening` | `SELECT port, address, protocol, pid FROM listening_ports WHERE address NOT IN ('127.0.0.1','::1');` | differential, 1h |
| `fleet_status` (ATC table) | `SELECT pending_updates, fixable_cves, reboot_needed, last_converge, git_sha, checked_at FROM stapler_status;` | snapshot, 1h; alert target |
| `sysd_failed` | `SELECT id, active_state FROM systemd_units WHERE active_state='failed';` | differential, 15min |
| `ts_iface` | `SELECT interface, address FROM interface_addresses WHERE interface='tailscale0';` | snapshot, 1h |

Alert rules (osctrl alerting on result logs, scope: node): `fleet_status.reboot_needed=1 for > N days`, `fixable_cves>0` (maps from `arch-audit --upgradable`), node inactive > `inactive_hours`, `sysd_failed` non-empty. Use osctrl baselines (read tools exist for MCP) for "expected state" checks like `secureboot`. The `vuln-linux` osctrl profile is applied only to Debian/Ubuntu/RHEL nodes and python/npm; do not apply it expecting Arch coverage.

Status record shape (written by one new `stapler-scripts/fleet-status` script called from the existing timers; atomic rename; single writer): `{schema:1, host, checked_at, pending_updates, fixable:[{pkg,cves[],fixed_in}], reboot_needed, running_kernel, installed_kernel, converge:{at,git_sha,result}, timers:{name:{last_success,last_result}}, kev_hits:[...]}`. Arch-vs-Manjaro lag: record `fixed_in` and whether `pacman -Si` (sync db) already offers it, so "fixable" means "fix available on this host's branch" (consistent with the existing `arch-audit --upgradable` choice).

## 3. Edge cases and failure modes

| Case | Handling to design in | Evidence |
|---|---|---|
| Laptop asleep/offline | Staleness threshold must exceed normal sleep (tune `inactive_hours`, e.g. >48h not 15min); osquery buffers logs while disconnected; per-node override of inactive hours is NOT available, env-level only (ARCHITECTURE.md 344-374), so put laptops and always-on hosts in separate environments or tag-scoped silences | VERIFIED docs; buffering = INFERRED osquery behavior |
| Clock skew | Server-side timestamps are used for rollback logic (ARCHITECTURE.md osctrld paragraph "host clocks are never used"); our status record carries `checked_at` from the host - never alert on it vs server time, alert on server-side `last_seen` | VERIFIED text |
| Enrollment secret rotation | Env secret is per environment; osctrld has per-IP wrong-secret budget (10/hour) and 429 lockout (ARCHITECTURE.md ~179); rotating needs pyinfra re-run on every enrolled host from 1Password; keep old secret valid until all re-enrolled (overlap) | VERIFIED rate limits; overlap practice INFERRED |
| Re-enrolling a reinstalled machine | Node identity is node UUID + `node_key` (ARCHITECTURE.md 19). Hostname-based lookups are accepted, so reinstall can leave a ghost node. Choose `--host_identifier` deliberately (osquery options: `uuid` default, `hostname`, `instance`, `ephemeral`, `specified`); recommend `specified` = inventory name so a rebuilt box reuses its row, and make decommission delete the old node. Whether osctrl dedupes on identifier or UUID is UNVERIFIED -> trial test | partly UNVERIFIED |
| TLS cert expiry | Tailscale-only endpoint: use `tailscale cert` (Let's Encrypt, ~90 days) or self-signed with long life pinned via `--tls_server_certs`; add a cert-expiry check (`curl_certificate` table, present in specs/ listing) as a scheduled query on a node, plus a calendar-style alert | `curl_certificate` listing VERIFIED; cert-issuance approach INFERRED |
| Result volume / retention | Default `log_retention_days=0` keeps forever; set e.g. 30 and `query_metadata_retention_days >= log_retention_days` (docs warn) ; prefer snapshot/differential over event tables; Postgres autovacuum default is fine at this scale | VERIFIED docs lines 98-117 |
| Distributed-query timeouts | Offline nodes never answer; `complete_query`/`expire_query` exist (MCP write tools) so "stuck query waiting on silent nodes" is expected; prefer scheduled queries for MCP answers | VERIFIED tool list |
| osqueryd resource use | Watchdog defaults (`--disable_watchdog` off, memory/CPU limits) apply; avoid `file_events`/process_events/hash-on-large-trees on a laptop; set `--watchdog_level=1`/`--watchdog_memory_limit` in the flags file; keep package queries to daily (INFERRED; numbers must be measured in the soak) | INFERRED |
| Docker restart policy | Compose stack: `restart: unless-stopped` on postgres, redis, tls, api; healthchecks via `/livez` `/readyz` (README); but a stack on `onyx` is down when onyx is down, which is also when onyx cannot report | `/livez`,`/readyz` VERIFIED |
| Postgres backup | Nightly `pg_dump` via a systemd timer to a path covered by the existing backup flow (rclone/Syncthing/restic - not inspected; UNVERIFIED which exists); restore drill is a decommission/migration prerequisite. Since inventory is re-creatable by re-enrolling, the irreplaceable data is only users, alert rules, saved queries, tags, enroll secrets: export these with `osctrl-cli` into git-less 1Password/age-encrypted file | `osctrl-cli` exists (README); backup tooling INFERRED |
| osctrl rapid change | Pin `OSCTRL_VERSION` (README "Docker staging from a published release"); `osctrl-cli migrate --db` runs at start | VERIFIED |
| osquery schema skew | osctrl ships schema to 5.24.1 so the UI offers tables (`pacman_packages`) the 5.23.1 agent lacks; queries will error on the node, not the server | VERIFIED + INFERRED |

## 4. Unstated needs of a solo operator

1. **Notifications**: reuse the `notify-send --app-name=... --urgency=... --icon=...` wrapper from `security-updates-check:8-11` and `system-update-watch:187-205` (that one wraps with `timeout 3600`, VERIFIED). osctrl alert channels cannot toast a desktop; add a webhook receiver (e.g. a user-level `ntfy`/local script) or email, and keep local toasts for "this machine" events. Remote events (laptop B stale) need a channel that reaches the phone.
2. **Single fleet briefing Claude can read**: a daily generated `fleet-briefing.md` (stale nodes, fixable CVEs, reboot-needed, failed timers, version skew `osquery`, last converge SHAs), written by a timer that queries osctrl-api; consumed by a skill akin to `manjaro-update`. Same data is reachable via MCP `fleet_stats`/`search_nodes`/`get_node`, but the file gives a stable, diffable, offline-readable artifact (and avoids needing `run_query` write access). Treat node-sourced strings as untrusted (osctrl MCP doc says the same).
3. **Enrollment checklist (new laptop)**: tailnet join; pyinfra role `osquery_enroll` with the host in `inventory.py`; secret fetched via `op read`; verify node appears via `search_nodes`; verify first `fleet_status` row; confirm `inactive_hours` env assignment; record owner/role tag; first-run baseline report.
4. **Decommission**: remove node in osctrl (and delete its `node_key`), remove from inventory, revoke tailscale key, stop/disable `osqueryd`, `pacman -Rns osquery`, optionally rotate the env secret; verify the node no longer appears and no ghost duplicate remains.
5. **Audit of who/what (Claude) changed config**: hosted MCP writes one `MCP` audit row per tool call (MCP.md "Audit trail") - another reason to use the hosted endpoint, with writes off (`mcp.allowWrites=false`); osctrl audit log also records per-node config/flags overrides (README). Git history in the dotfiles repo is the audit trail for pyinfra-side changes; add a dedicated low-privilege service-user token for Claude (MCP.md: "dedicated, narrowly scoped service-user token").
6. **Moving the server**: document export/import (pg_dump, secrets in 1Password) since hosting is undecided.

## 5. In-repo assets (VERIFIED by reading ranges)

- `stapler-scripts/security-updates-check` (37 lines, POSIX sh): computes `vulnerable` (`arch-audit --upgradable --quiet`), `pending` (`checkupdates | wc -l`), kernel-reboot (`uname -r` vs `pacman -Q linuxNN`, Manjaro-only `*-MANJARO` case). Best seam: split the data gathering into a function that also emits the status record; keep notifications as is. Never `pacman -Sy` already honored (comment lines 3-5).
- `stapler-scripts/system-update-watch` (261 lines, Python): state dir `~/.local/state/system-update-watch` (`UPDATE_WATCH_STATE_DIR`), `state.json`, subcommands `check|review|status|context`; `gather_context()` already collects system context for Claude briefings.
- `bootstrap-pyinfra/deploys/security_updates.py` provides `timer_unit()` (`OnCalendar`, `Persistent=true`) and `deploy_timer()` reused by `system_update_watch.py` (imports `USER_UNIT_DIR, deploy_timer`). A new `fleet_status` / `osquery` deploy should reuse `deploy_timer`. `local_repo.py` has its own build-timer unit (`BUILD_SERVICE`, `BUILD_TIMER`).
- `bootstrap-pyinfra/inventory.py` is exactly `hosts = ["@local"]`; `group_data/all.py` holds static opt-in flags (`sudo_mfa_enabled`, `bastion_op_item`, ...) with the convention "no host facts here; computed in common.py" and `--data key=value` overrides. A declarative inventory (name, role, os, tailscale name, enroll group) fits as host data in `inventory.py` rather than `all.py`; flags like `osquery_enabled` follow the existing opt-in convention.
- `project_plans/dotfiles-bootstrap-revamp/` has `implementation/{plan,validation,adversarial-review}.md` and `research/{architecture,features,pitfalls,stack}.md` (listed only, not read): follow its layout.
- Gap: no `osquery` deploy, no status record, no inventory beyond `@local`. The `docker`/`op`/Postgres backup roles were not inspected.

## 6. Open items for later phases

- Spike: ATC over SQLite on 5.23.1 (works? permissions for root osqueryd reading a user-owned file?).
- Confirm `systemd_units` visibility of user units under root osqueryd; if not, status record covers it.
- Check how osctrl dedupes re-enrolled nodes and choose `host_identifier`.
- Check whether `extra` ships 5.24.x soon; if so, pin vs wait.
- Fleet's `fixable CVE` for Manjaro from `arch-audit` vs Manjaro branch lag: record both host-branch fix availability and Arch-tracker status.
