# ADR-004: Two-tier pull convergence (user timer unattended, root human-run)

**Date**: 2026-12-20
**Status**: Proposed
**Deciders**: Tyler Stapler

## Context

pyinfra's local connector never attaches a pty and only retries for operations carrying `_sudo`, so a systemd timer cannot answer a sudo prompt (`bootstrap-pyinfra/common.py` `shell_ok` docstring, `research/architecture.md` 3.1). Running pyinfra as a root system service executes code from a user-writable checkout as root. `pyinfra --dry` still executes `shell_capture`/`shell_ok`, so it is not a safe drift detector while 20 deploys use them (`grep -lE "shell_capture|shell_ok" deploys/*.py`) (`research/pitfalls.md` section 3). OS updates stay human-approved (`requirements.md` Out of Scope).

## Decision

- **USER tier** (no `_sudo`): runs unattended from a user timer in a clean clone `~/.local/share/fleet/checkout` (never `~/dotfiles`), `flock`-guarded, with `--data converge_tier=user`, hourly with `Persistent=true`. Failure writes `converge.result`, keeps the last-good SHA and notifies.
- **ROOT tier**: never run by a timer. Drift is detected by comparing the fetched SHA with `converge.root_sha` over paths classified ROOT/MIXED in `tiers.py`; the device raises `RootDriftDetected` and notifies. A human runs `make converge-root` in a terminal; the `converge-root` skill hands off the way `manjaro-update` does.
- **MIXED deploys** (`homebrew`: two `sudo=True` sites and no `_sudo`; `shell`: one `_sudo` site) get a per-operation guard on `converge_tier` that covers root facts as well as root operations (facts run even under `--dry`); splitting them is not in scope. Root escalation is detected by AST (`_sudo=`, `sudo=True`, forwarded `sudo` parameters), not by grepping `_sudo`; an unclassified deploy, or one detected as root but registered `USER`, fails the test (fail closed).
- The unit runs with `NoNewPrivileges=yes`, so a setuid `sudo` or `pkexec` cannot gain root and a guard bug fails instead of escalating; `SUDO_ASKPASS=/bin/false` is also set but only affects `sudo -A`, so it is defence in depth, not a control. An owner-run `systemd-run --user -p NoNewPrivileges=yes sudo -n true` check (plan OWNER STEP E2.2c) tests the property itself, not just the unit text. The detector flags any `sudo=`/`_sudo=` keyword that is not literally `False` and command strings naming `sudo`, `pkexec`, `doas` or `su -`.
- The timer is off by default and refuses to enable until `live_verify` records exist for every deploy the unattended run executes: USER-tier and the MIXED `homebrew` and `shell` (plan E10.2).

## Alternatives considered

| Option | Rejected because |
|---|---|
| Root system service running pyinfra | Privilege escalation via git push or local checkout write |
| NOPASSWD sudoers for specific commands | `pacman -S`, `systemctl enable`, `tee` to `/etc` are root-equivalent |
| polkit rule | Same escalation concern |
| `--dry` as drift detector | Dishonest until legacy `shell_capture` mutations are converted |

## Consequences

- Adds `converge_tier` data, `fleet/tiers.py` and guards in two deploys (plan E2.2, Tech Debt Disposition).
- Root-tier freshness depends on the owner acting on notifications; the briefing shows `tier_root_pending`.
- Optional hardening (refuse unsigned or off-branch commits) is left as a later option.

## Amendment 1 (repair iteration 1): checkout is the deploy source

Deploys hard-coded `~/dotfiles` (homebrew, dotfiles, asdf, llm_sync, system_update_watch, security_updates, local_repo), so a clean checkout alone changed nothing. Decision: deploys resolve repo paths through `common.repo_root()` and `script_dir()` (plan Story E2.4); the converge wrapper passes both pointing at `~/.local/share/fleet/checkout`. Consequences: unit files installed by a converge run reference the checkout; `dotfiles` and `llm_sync` (which re-point `$HOME` symlinks at whichever repo they run from) are `unattended_ok=False` and stay human-run from `~/dotfiles`. A later interactive run from `~/dotfiles` would re-point units back; that flip is accepted and visible in the next converge status record. Rejected alternative: fast-forward `~/dotfiles` when clean (touches the owner's working repo).

## Amendment 2 (Phase 4 patch pass): unattended converge applies only owner-released, live-verified code

An enable-time prerequisite check goes stale at the next commit, and `origin/master` also carries agent-authored work. Decision: (1) `fleet-converge` fetches a `converge` ref that only the owner advances with `make converge-release` (plan Task E10.1c), never `origin/<branch>`; (2) before any pyinfra call it hashes every deploy it would run (every registry entry with `unattended_ok=True`) plus `common.py`, `deploys/_timers.py` and `fleet/tiers.py` and compares them with `~/.local/state/fleet/verified.json`, written by `make live-verify`; a mismatch gives `Skipped("unverified: <names>")`, one toast and no pyinfra call (plan Story E10.1). The enable-time check of Story E10.2 stays as an additional guard. Consequence: every deploy or helper edit needs a new `make live-verify` run before the timer applies it; that cost is the point. Trial gate line 14 records it.
