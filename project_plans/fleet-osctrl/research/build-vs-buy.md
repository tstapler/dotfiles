# Build vs Buy: fleet-osctrl (SDD Phase 2)

Date: 2026-12-20. Server choice (osctrl over FleetDM) is settled in requirements.md and not reopened.
Labels: VERIFIED = command run or source opened this session; INFERRED = reasoning, not tested.

## Headline finding (changes the plan)

osquery core already ships a `pacman_packages` table (name, version, source, arch, install_reason, install_time, dbpath...).
VERIFIED: `specs/linux/pacman_packages.table` in osquery/osquery master (raw.githubusercontent.com/osquery/osquery/master/specs/linux/pacman_packages.table).
UNVERIFIED: that the table is compiled into the Arch `extra` 5.23.1-2 build. Check once with `osqueryi "select count(*) from pacman_packages"` after install (requirements Open Question 1 becomes a 1-minute check, not an extension project).
Consequence: item 3 (custom extension) is almost certainly unnecessary. Fleet's tracker has an open issue "Switch Arch software inventory to native osquery pacman_packages, deprecate fleetd_pacman_packages" (VERIFIED via `gh search issues`), which corroborates that upstream moved to the core table.

## 1. Server

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| osctrl v0.7.1 (MIT, released 2026-12-06, pushed 2026-12-20, not archived; VERIFIED `gh api`) | Chosen. Built-in MCP (read-only by default), alerting incl. node inactive/recovered, retention knobs, Prometheus, `/livez` `/readyz`, `deploy/{docker,pacman,apt,rpm,nginx,package}` dirs, release binaries incl. `osctrl-mcp` stdio (VERIFIED release assets). 555 stars | "Rapidly evolving" (breaking changes); small community; built-in vuln matching does NOT cover Arch/Pacman | Recommended |
| FleetDM free tier (MIT outside `ee/`; repo pushed 2026-12-20) | Mature, big community; native Linux software inventory | Heavier stack; CVE matching for Arch is itself shaky: open issue "Arch (pacman) packages matched to unrelated software, including critical CVEs" (VERIFIED title via `gh search issues`); premium gating of some features (INFERRED from pricing page per requirements) | Viable fallback only |

osctrl built-in vulnerability monitoring (`vulns_readme.md`, VERIFIED): matches Debian/Ubuntu `deb_packages`, RHEL-family `rpm_packages`, pip, npm via OSV, plus CISA KEV. Arch/Manjaro `pacman_packages` is not in the coverage table (searched for "arch|pacman": no match except an unrelated "Archives" line). So Manjaro gets inventory but no CVE matching from osctrl.

Fallback trigger conditions (take FleetDM only if one of these holds after the soak window):
1. `pacman_packages` is absent or inaccurate in the shipped osquery AND no cheap workaround (item 3 fallback) exists.
2. Owner decides CVE matching must live in the server and the arch-audit + KEV ingest (item 4) proves too noisy or too much code to maintain.
3. osctrl ships a breaking release that cannot be pinned around, or the project goes quiet (no release in ~6 months, INFERRED threshold).
4. Enrolling macOS/other laptops needs features osctrl lacks (e.g. software-install orchestration).
Not triggers: UI polish, community size.

Other open-source managers (VERIFIED `gh api`, pushed_at/archived/license):
- Zentral (zentralopensource/zentral): pushed 2026-12-19, active, license NOASSERTION (ZPEL per requirements); Apple-focused.
- Kolide launcher (kolide/launcher): pushed 2026-12-16, active, but it is the agent for Kolide's SaaS; not a self-hosted server.
- Doorman (mwielgoszewski/doorman): last push 2022-12-08, MIT, not flagged archived by API but dead; requirements say archived 2019 (conflict, either way unmaintained).
- kolide/fleet: archived, last push 2020-12-15 (the pre-FleetDM code).
- polylogyx/osquery-extensions-type repos: not found at guessed paths (UNVERIFIED, skip).

## 2. Agent

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| Arch `extra` `osquery` 5.23.1-2 (VERIFIED `pacman -Si`) | Signed, pacman-managed, updates with system, one `pacman`/pyinfra op, matches the repo's existing patterns | Lags upstream (osctrl schema metadata to 5.24.1: minor skew); Manjaro stable lags Arch; macOS/other distros need different install | Recommended for Manjaro |
| Upstream release binaries / .deb / .rpm | Newest version, same on every OS | Unmanaged updates, manual signature checks, PATH/service units to maintain | Viable for macOS (Homebrew `osquery` cask/formula is the simpler form, INFERRED) |
| Kolide launcher | Auto-updating TUF | Built for Kolide SaaS; osctrl enrolls plain `osqueryd` | Not recommended |
| fleetd/orbit | Auto-update, extensions bundled | Tied to Fleet's server | Not recommended unless fallback triggered |

Manjaro: package. macOS later: Homebrew osquery (INFERRED, check at that time). Other Linux later: distro package where it exists, else upstream .deb/.rpm.

## 3. Pacman inventory

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| Core `pacman_packages` table (zero code) | No code, upstream tested; one scheduled query `select name, version, install_reason from pacman_packages` | Needs confirming the table is in the Arch build; schema may lag if it is a recent addition (spec exists in master, release inclusion UNVERIFIED) | Recommended (verify first) |
| Adopt a community extension / alpm table | Possibly battle-tested | `gh search repos "osquery pacman"` returned nothing relevant (VERIFIED: empty result); an unknown extension is an additional unvetted binary running as root | Not recommended |
| Minimal custom extension via `osquery-go` (MIT, active) parsing `/var/lib/pacman/local/*/desc` | Full control | Go build/sign/deploy pipeline; parsing `desc` correctly (epoch, multi-value fields) is the correctness risk LLM-written code tends to get subtly wrong | Not recommended unless the core table is missing |
| Scheduled query over a JSON file our own timer writes (`pacman -Q`, `arch-audit`, `checkupdates`, reboot-needed) via the core `file`/`parse_json`/`json_each` tables | No compiled code; reuses timers; also carries data osquery cannot know (pending updates, last converge) | Another file format to keep stable | Recommended as the fallback for items 3 and 5 |

Smallest correct option: core table; if absent, JSON status file (below), never a custom extension.

## 4. CVE matching

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| `arch-audit` 0.2.0-5 (`extra`, VERIFIED) + CISA KEV + Arch security tracker `issues/all.json` (HTTP 200, 897,920 bytes, VERIFIED; fields include name, packages, severity, affected, fixed, issues[CVE]) | Arch-native advisory semantics (affected/fixed versions per package); already in repo (security-updates-check); no new matcher to maintain | Arch-based: Manjaro lags Arch, so "fixed in 1.2-1" may not yet exist in Manjaro stable; flags need a "fix available in Manjaro repo?" check (`checkupdates` on the host reflects the host's real repos, so combining `arch-audit --upgradable` with pending-update state is the lag-aware signal) | Recommended |
| osquery-based vuln tables | Server-side | No Arch OSV ecosystem used by osctrl (VERIFIED above) | Not recommended |
| Fleet built-in matching | Turnkey | Known false-positive issue for Arch (VERIFIED title); only available via fallback | Not recommended now |
| `osv-scanner` 2.7.1 (extra) | Maintained (pushed 2026-12-21, Apache-2.0) | OSV has no Arch Linux distro ecosystem to my knowledge (UNVERIFIED); would only cover language lockfiles/SBOM | Not recommended for OS packages |
| `trivy` 0.77.0 (extra) | Maintained | Its OS coverage table (trivy.dev/latest/docs/coverage/os, VERIFIED) lists Alpine, RHEL-family, SUSE, Debian, Ubuntu, Photon, Bottlerocket, etc. - no Arch or Manjaro | Not recommended |

Manjaro-lag handling rule: report a finding as "actionable" only if `arch-audit --upgradable` lists it AND `checkupdates` shows the fix package pending on this host; otherwise label "fix not yet in Manjaro" (INFERRED design; exact semantics is a plan task). KEV is a priority overlay on CVE ids, not a matcher.

## 5. Fleet status from existing timers

Existing producer: `stapler-scripts/system-update-watch` already keeps `STATE/state.json` (VERIFIED, `json.dumps` at line ~164). `security-updates-check` exists alongside it.

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| Timers write one JSON status record (`/var/lib/fleet-status/status.json`, root or user-readable); osquery reads it with a scheduled query | Zero new daemons; works offline; same file useful without a server (plain-osqueryd fallback); schema owned by us | Must define/versioned schema; osquery must read a user path (permissions) | Recommended |
| Push to osctrl API from timers | Immediate | Needs API credentials on every device; couples timers to server; breaks offline | Not recommended |
| Ignore, rely on osquery tables only | No code | Cannot express pending updates, KEV priority, last converge SHA (required by requirements Observability) | Not recommended |

## 6. Claude integration

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| osctrl `osctrl-mcp` stdio binary (release asset, Linux x86_64 VERIFIED) | Read-only default (`--allow-writes` opt-in, VERIFIED MCP.md), permission-checked, no listening socket | Another binary to pin/verify | Recommended for single-operator use |
| Hosted `/api/v1/mcp` | Per-user identity, audit row per call (VERIFIED MCP.md) | Needs token handling, on-tailnet TLS; more moving parts | Viable later (multi-user) |
| Own thin MCP/CLI wrapper | Custom queries | Duplicates upstream and its permission model | Not recommended |
| `claude -p` briefing pattern (existing `system-update-watch`, `--tools ""`, VERIFIED lines 138) | Already works; narrow, text-only | Cannot query the fleet | Keep for announcements; add osctrl-mcp for fleet questions |

Custom code worth maintaining: only the briefing prompt/context glue. MCP.md itself warns that tool output lands in model context (prompt injection), consistent with the untrusted-feed constraint.

## 7. Hosting

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| Docker Compose on onyx (osctrl `docker-compose-staging.yml`: nginx, tls, api, frontend, cli, postgres 17, redis 7, VERIFIED) | Fastest trial; upstream-supported path; hosts bind to 127.0.0.1 for DB/Redis | Not durable; monitored host = server (cannot report itself down) | Recommended for trial |
| Podman quadlets | Rootless, systemd-native | Compose translation work; no upstream support | Viable post-trial |
| systemd binary install (`deploy/pacman` PKGBUILD and .deb/.rpm in release assets, VERIFIED) | No container runtime | You still run Postgres+Redis; a `pkgbuild.txt` exists at deploy/pacman | Viable |
| Always-on Pi-class / cheap VM on tailnet | Fixes "server on monitored host" | Hardware/cost; one more thing to patch | Recommended long term (owner decision, requirements OQ3) |

Backups (adopt, not build; nothing run): `pg_dump -Fc` on a systemd timer into a restic repo (restic encrypts, dedups; local disk or object storage). Avoid `rclone sync/delete` in automation (blocked by repo rules in auto mode); restic has `forget --prune` retention instead. Redis is cache/queue state (INFERRED, confirm in ARCHITECTURE.md), so back up Postgres plus the compose `.env` secrets reference (secrets in 1Password).

## 8. Fork or adapt

- osctrl `deploy/` contains `docker`, `pacman`, `apt`, `rpm`, `nginx`, `cicd`, `package`; `docker-compose-staging.yml` takes a published `OSCTRL_VERSION` and requires `POSTGRES_DB_PASSWORD` (VERIFIED). Adapt: vendor or pull this file at a pinned tag via pyinfra, add tailnet-bound nginx; do not fork.
- Repo assets to reuse (VERIFIED present): `bootstrap-pyinfra/deploys/{security_updates,system_update_watch,local_repo}.py`, `stapler-scripts/{system-update-watch,security-updates-check}`. No existing osquery dir (`stapler-scripts/osquery` absent).
- osctrl ships `deploy/pacman` PKGBUILD: reuse via the existing `[stapler]` local pacman repo only if the server is installed as a binary later.

## Recommended bill of materials

Server: osctrl v0.7.1 pinned, run from its `docker-compose-staging.yml` on onyx for the trial, then moved to an always-on tailnet host; FleetDM only on the trigger list above. Agent: Arch `extra` `osquery` on Manjaro (Homebrew/upstream on other OSes later), enrolled by a pyinfra deploy with the secret from 1Password. Inventory: the core `pacman_packages` table (confirm presence first); if missing, the JSON status file read via `file`/`json` tables, not a custom extension. CVE: `arch-audit` + Arch tracker JSON + CISA KEV, filtered by `checkupdates` for Manjaro lag; no trivy/osv-scanner (no Arch OS support). Status: one JSON record written by the existing timers, read by a scheduled osquery query, no push API. Claude: `osctrl-mcp` stdio read-only plus the existing `claude -p` briefing pattern. Backups: `pg_dump` timer into restic. Custom code to maintain: the status-record writer/schema, the Manjaro-lag filter, enrollment pyinfra deploy, and compose wrapper.
