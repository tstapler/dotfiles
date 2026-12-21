# ADR-002: Pacman package inventory path

**Date**: 2026-12-20
**Status**: Proposed; Outcome field set by plan Task E4.2d after the spikes
**Deciders**: Tyler Stapler

## Context

osquery 5.23.1 (Arch `extra`) has no `pacman_packages`; it ships from 5.24.0 (VERIFIED, `research/stack.md` headline 1; `research/pitfalls.md` headline 1). `research/build-vs-buy.md` states the table is present "in master" and treats it as probably available; the stack and pitfalls research contradict this for the packaged version, and the plan follows them. osqueryd on Arch is dynamically linked against about 40 libraries, so a self-built version must track Arch's patch set (`research/stack.md` 2.1, 2.3).

## Decision

Strategy pattern `PackageInventorySource` with a fixed preference order, decided by spikes (plan E4.2):

1. **`CORE_TABLE`**: package osquery 5.24.1 into the `[stapler]` local repo (`arch-packages/osquery`, skill `arch-local-repo-package`). Gains `pacman_packages`, `flatpak_packages` and Linuxbrew `homebrew_packages` with no custom code. Taken if the PKGBUILD builds and `SELECT count(*) FROM pacman_packages` is within 2 of `pacman -Qq | wc -l` (Q7).
2. **`ATC_DUMP`**: the status writer adds a `stapler_pacman_packages` table (from `pacman -Q`) to the SQLite file that osquery reads through `auto_table_construction`. No compiled code; reuses the publication path from ADR-003. Taken if option 1 fails.
3. **`EXTENSION`**: a Go extension via `osquery-go` (as Fleet's `fleetd_pacman_packages` does) uploaded through osctrl's extension library or autoloaded by pyinfra. Only if 1 and 2 both fail; requires a new story, not planned now.

Until the spikes finish, the trial runs on 5.23.1 with the table absent. Core tables (`kernel_info`, `systemd_units`, `python_packages`, `npm_packages`, `docker_containers`) work.

## Alternatives considered

| Option | Rejected because |
|---|---|
| Wait for `extra` to ship 5.24+ | Flagged out of date since 2026-10-21 and still 5.23.1 on 2026-12-20; no date, so not a plan |
| Parse `/var/lib/pacman/local/*/desc` with augeas | No lens exists (INFERRED) |
| Adopt a community extension | None found (`research/build-vs-buy.md` section 3); unvetted root-run binary |
| Python extension | Needs Python in a root daemon; not recommended (`research/stack.md` 2.3) |

## Consequences

- Success Metric 2 is judged with a ten-package exact-match comparison (plan E7.4).
- A self-built osquery adds update-lag and soname-drift risk; the post-update `ldd` check (plan E8.4) is mandatory with option 1.
- Never `pacman -Sy`. `[extra]` installs use `pacman -S --needed` only after a read-only check that no updates are pending, run as `checkupdates` unpiped with its exit status mapped explicitly (0 with output = refuse, 2 = proceed, anything else = refuse; a piped `| wc -l` reads an error as zero and fails open); a 404 or `target not found` from the install fails with a message to run `manjaro-update` and is never retried with `-Sy`; `checkupdates` uses a temporary database, so a clean result does not prove the real sync database is fresh (residual risk, plan Story E4.1); `[stapler]` packages install only with `pacman -U` (as `deploys/local_repo.py:9` does on purpose), so repo order in `pacman.conf` cannot shadow them. After a major-library update the `[stapler]` osquery must be rebuilt (plan E8.4).
