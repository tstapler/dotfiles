# bootstrap-pyinfra

Strangler-fig port of `../bootstrap/` (Ansible) to [pyinfra](https://pyinfra.com). Both
projects coexist during the migration — each role lives in exactly one of them at a
time, never both. See `../.claude/plans/quizzical-stirring-kahan.md` for the full plan.

## Usage

```bash
cd bootstrap-pyinfra
uv run pyinfra -y inventory.py main.py [--dry]
```

`-y` is required in non-interactive contexts (CI, this repo's own tooling) — without it,
pyinfra prompts for confirmation before running. `--dry` previews without executing
(pyinfra's analog to `ansible-playbook --check`).

Operations that need root (`_sudo=True`) will prompt interactively for a sudo password —
run this from a real terminal, not a non-interactive shell.

## Per-role migration status

| Ansible role | Status | pyinfra deploy |
|---|---|---|
| `sudo-mfa` | Ported, pending live verification (sudo steps need a real terminal) | `deploys/sudo_mfa.py` |
| `secrets` | Ported, pending live verification (sudo steps need a real terminal) | `deploys/secrets.py` |
| `overlays` | **Done** — run live twice, removed from playbook.yml | `deploys/overlays.py` |
| `fonts` | **Done** — run live twice, removed from playbook.yml | `deploys/fonts.py` |
| `dotfiles` | **Done** — run live twice, removed from playbook.yml | `deploys/dotfiles.py` |
| `homebrew` | Ported, pending live verification (Linux-prereq sudo step needs a real terminal) | `deploys/homebrew.py` |
| `asdf` | **Done** — no sudo needed, run live twice, removed from playbook.yml | `deploys/asdf.py` |
| `nix` | Ported, pending live verification (fresh-install path needs a real terminal for sudo; already-installed path run live twice on this machine, plus the redirect/tag/URL resolution logic verified read-only against the real install.determinate.systems service) | `deploys/nix.py` |
| `shell` | Ported, pending live verification (chsh step needs a real terminal for sudo — pyinfra's own `server.user` fact-check needs it too, not just the mutation; zplug clone run live twice, idempotent) | `deploys/shell.py` |
| `github` | Ported, no sudo needed at all — run live twice on this machine, fully idempotent, confirmed against real GitHub state (`gh ssh-key list` shows `onyx-primary` registered, matching this code's title format exactly). NOT moved to Done: the personal-account (FBG) branch is completely unexercised on this non-FBG machine — needs verification on an FBG machine before removing from playbook.yml | `deploys/github.py` |
| `llm-sync` | **Done** — no sudo needed, run live twice (really synced skills/agents/MCP config both times), removed from playbook.yml | `deploys/llm_sync.py` |
| `pi` | Ported, pending fresh personal macOS/Linux verification. `auto` preserves any existing/work-managed Pi; `external` delegates installation; `managed` converges the pinned public release. | `deploys/pi.py` |
| `claude` | Ported, pending live verification (fresh-install path not run for real, to avoid disrupting the currently-running Claude Code session — but its component logic verified live: real platform detection `linux-x64`, real version resolution `2.1.212`, real checksum pulled from the manifest; already-installed path run live twice on this machine, correctly printed the real installed version both times) | `deploys/claude.py` |
| `fbg` | Ported (work-specific, hostname-auto-gated like `bootstrap/run.sh`). NOT run for real or via `--dry` on this non-FBG machine after a mistake during development (see "`--dry` does NOT protect immediate execution" below) — code review only. Needs live verification on an actual FBG machine before removing from playbook.yml | `deploys/fbg.py` |
| `tymuxd` | Ported, no sudo needed — run live twice on this machine (tymuxd already on PATH via an unrelated dev symlink, correctly detected as present via the ENOENT-vs-other-exit-code check both times, zero operations queued either run). The actual fetch-and-symlink install path is code-review only — this machine already has tymuxd, so it's never been exercised for real; needs verification on a machine without a stapler-squad tymuxd build | `deploys/tymuxd.py` |
| `ssh-bastion-client` | Ported, no sudo needed — run live twice on this machine with the default empty `bastion_op_item` (no bastion configured here), correctly no-op both times (zero operations queued). The configured path (`op read`, keygen, SSH config + escutcheon.toml rendering) is code-review + `test_ssh_bastion_client.py` only — deliberately not triggered for real without a `bastion_op_item` set, since it writes real SSH config/keys and queries 1Password (same caution as `fbg`) | `deploys/ssh_bastion_client.py` |
| `memory-optimizer` (no Ansible-role equivalent in `bootstrap/` — lives in `stapler-scripts/roles/memory-optimizer`, invoked from `bootstrap/playbook.yml`) | Ported, NOT run live anywhere — every task needs root (swapfile/zswap/GRUB/systemd/sysctl), and this session has no real terminal for the sudo prompts. Code review + the GRUB-cmdline regex/replacement pure-logic check in `test_memory_optimizer.py` are the verification so far. Needs a real terminal to run live and confirm idempotency before removing from `playbook.yml` | `deploys/memory_optimizer.py` |

### Rollback for the five live-verify deploys

Commands derived from each deploy's source; run the deploys singly so a failure is local. Each row is checked by `test_readme_rollback.py`.

| Deploy | Rollback |
|---|---|
| `security_updates` | Rollback: `systemctl --user disable --now security-updates-check.timer flatpak-user-update.timer`; `rm ~/.config/systemd/user/{security-updates-check,flatpak-user-update}.{service,timer}`; `systemctl --user daemon-reload`; `sudo systemctl disable --now pacman-download-updates.timer flatpak-system-update.timer`; `sudo rm /etc/systemd/system/{pacman-download-updates,flatpak-system-update}.{service,timer}`; `sudo systemctl daemon-reload`. Optionally `sudo pacman -Rns arch-audit libnotify` (keep `pacman-contrib`: the osquery precondition needs `checkupdates`). |
| `system_update_watch` | Rollback: `systemctl --user disable --now system-update-watch.timer`; `rm ~/.config/systemd/user/system-update-watch.{service,timer}`; `systemctl --user daemon-reload`. |
| `local_repo` | Rollback: first remove packages installed from it (`sudo pacman -Rns claude-desktop google-chrome`); `systemctl --user disable --now local-repo-build.timer`; `rm ~/.config/systemd/user/local-repo-build.{service,timer}`; `systemctl --user daemon-reload`; `sudo sed -i '\#^Include = /etc/pacman.d/local-repo.conf$#d' /etc/pacman.conf` (the deploy adds an `Include` line, not a `[stapler]` section); `sudo rm /etc/pacman.d/local-repo.conf`; `sudo rm -r /var/local/pacman-repo`. No clean rollback for `base-devel` and `libarchive` (shared with other software; leave installed). |
| `claude_desktop` | Rollback: `sudo pacman -Rns claude-desktop`; `sudo rm /etc/modules-load.d/vhost_vsock.conf`; `sudo gpasswd -d "$USER" kvm` (only if the deploy added you; log out and in). No clean rollback for the removed `claude-desktop-appimage`: reinstall it from the AUR if wanted. |
| `google_chrome` | Rollback: `sudo pacman -Rns google-chrome`. No clean rollback for an AUR-built `google-chrome` the deploy upgraded in place: reinstall it from the AUR if wanted. |

**`ai_tools`** (no Ansible equivalent — new): provisions the Tyler-owned tools used by
both Claude and Pi. Kibitzer and consolette come from `tstapler/homebrew-tap` on macOS
and Linux, with stable links under `~/.local/bin`; stapler-mcp is built with Cargo from
the exact commit pinned in `deploys/ai_tools.py`. The source build is a queued operation,
so `--dry` previews it without compiling or writing files.

**`btrfs_maintenance`** (replaces the never-wired-in
`stapler-scripts/roles/btrfs-balance/` Ansible role, now deleted): installs the
`btrfsmaintenance` package (Arch/Manjaro + btrfs-root only) and enables its
balance/scrub/trim systemd timers, pinning each to `/`. Deliberately never enables
the defrag timer — it breaks the reflinked extents CoW snapshots (Timeshift, used on
this machine) depend on. Structurally verified via `pyinfra --debug-operations`
against this real Arch/btrfs machine: all 7 operations (package install, 3
mountpoint-pin edits, 3 timer enables) queue in the correct order with `_sudo: True`
and no defrag step — not run for real yet, since this machine's btrfs volume had
almost no unallocated space left (a `btrfs balance` was needed first; see git history
around 2026-09-12). `deploys/btrfs_maintenance.py`

**`zerobrew`** (no Ansible equivalent — new, opt-in): builds/installs `zb`/`zbx` from
`github.com/tstapler/zerobrew` (branch `linux-reflink-ficlone`, a fork adding a Linux
btrfs/XFS reflink fast path upstream only has for macOS). Built from source, not a
downloaded binary, so it's auditable. Runs alongside Homebrew, never replacing it — off
by default (`--data zerobrew_enabled=true` to turn on), since building Rust from source
is slow and this is experimental. `deploys/zerobrew.py`. Verified live: correctly no-ops
when disabled, correctly skips the rustup/clone/build steps when `zb` is already built
(confirmed both paths on this machine).

A role only moves to "Done" once: it's been run for real (not just `--dry`), a second
run confirms zero changes (idempotency), and it's removed from
`bootstrap/playbook.yml`'s `roles:` list. Once every role above is "Done", `bootstrap/`
(Ansible + Mitogen) gets deleted and this directory is renamed to `bootstrap/`.

## Critical rule: queued operations vs. immediate execution

pyinfra queues operations (`brew.packages`, `files.download`, `server.shell`, etc.) and
only actually runs them in a separate "execute" phase, after **all** prepare-time Python
across the entire deploy file (every function called from `main.py`) has finished
running. Any `host.get_fact()` call — including `common.shell_ok`/`shell_capture` — runs
**immediately**, during prepare, regardless of what operations have been queued before
it.

Confirmed empirically: queuing a `files.file` operation to create a file, then
immediately checking for that file with a fact, reports it as **not existing** — the
queued operation hasn't run yet. It only exists once the whole pyinfra invocation
finishes.

This bit `homebrew.py` and `asdf.py`: an immediate check ("is `brew`/`asdf` installed,
does `brew bundle check` pass") was checking state that an *earlier-queued* install
operation hadn't actually produced yet. It didn't show up in testing because this
machine already had everything installed — it would have broken on a genuinely fresh
machine, which is the actual point of a bootstrap script.

**The rule going forward:** if *anything* later in the same run — same deploy, or a
later-called deploy in `main.py` — needs to immediately check or use the result of an
install/creation step, that step must run via `shell_capture`/`shell_ok` (immediate),
not a queued operation. Queued operations are fine only for steps nothing else in the
same run depends on seeing completed (e.g. a final symlink, a last cleanup step).
`_if` (pyinfra's execution-time-deferred condition) does not fix this for plain Python
logic — it only defers whether an *operation's own* commands run, not values used by
ordinary code (parsing a file, building a command string, branching).

## `--dry` does NOT protect immediate execution — learned the hard way

`--dry` only withholds **queued** pyinfra operations from actually running. Plain
Python and `shell_capture`/`shell_ok` calls (the immediate-execution style used
throughout this project, per the rule above) run for real regardless of `--dry` —
because they're not operations at all, pyinfra has no way to intercept them.

This bit `deploys/fbg.py` directly: it's entirely immediate-execution (by design, per
its own docstring), and running it with `--dry` on this (non-FBG, personal) development
machine — intending a safe, side-effect-free check — actually wrote `~/.gitconfig.fbg`
(a real work email/identity), created `~/.ssh/config` from scratch, wrote SSH host
aliases, created `~/WorkProjects/`, and made a real SSH connection + `git clone` attempt
against a private repo. All of it had to be manually reverted. The clone attempt
happened to fail harmlessly (no access to the private repo from this account), but nothing
about `--dry` prevented any of it from being attempted for real.

**The rule:** never invoke an immediate-execution deploy function directly to "test"
it — not even with `--dry` — unless you've read every line and are certain none of it
has real side effects (network calls, file writes, subprocess calls with mutating
intent). For anything with real side effects that shouldn't run outside its intended
target (e.g. `fbg.py` outside an actual FBG machine), the only safe verification is
static code review, or testing individual pure-logic helpers in isolation with paths/
inputs that can't touch real state.

## `sudo` only works through `_sudo=True` — never embed `sudo` in a command string

A `shell_capture`/`shell_ok` command with a literal `sudo` in it (e.g. `"sudo pacman
-Sy ..."`) will time out reading a password **even from a real interactive terminal**,
every time it doesn't hit a warm sudo credential cache. Confirmed live: `homebrew.py`'s
Linux-prereq install failed with `sudo: timed out reading password` on an interactive
run.

Root cause, traced through pyinfra's own source: `LocalConnector.run_shell_command`
(`pyinfra/connectors/local.py`) never attaches a pty to the subprocess — it pops and
discards `_get_pty` unconditionally — so a bare `sudo` inside the command text has
nowhere to read a password from. pyinfra's actual interactive-sudo support
(`execute_command_with_sudo_retry` in `pyinfra/connectors/util.py`) only kicks in for a
command that carries the `_sudo` argument: it detects the `sudo: a password is
required`/`sudo-rs: interactive authentication is required` sentinel lines, `getpass()`s
the user, and retries. A bare `sudo` in the text bypasses that machinery entirely — this
applies equally to queued operations and to facts (confirmed: `host.get_fact(Command,
cmd, _sudo=True)` does trigger the real prompt).

**The rule:** `shell_capture`/`shell_ok` (in `common.py`) take a `sudo: bool` keyword —
use `shell_capture(cmd, sudo=True)`, never `shell_capture(f"sudo {cmd}")`. Queued
operations already do this correctly via their own `_sudo=True` kwarg (see
`secrets.py`/`sudo_mfa.py`) — only the immediate-execution (`shell_capture`/`shell_ok`)
call sites in `homebrew.py`, `nix.py`, and `memory_optimizer.py` had the bug, now fixed.

## Project layout

- `inventory.py` — single `@local` host, no SSH.
- `group_data/all.py` — static config only (Ansible group_vars equivalent). Anything
  OS/arch-dependent does NOT belong here — group_data is evaluated before any host is
  connected, so it can't call `host.get_fact()`.
- `common.py` — the dynamic equivalent of `playbook.yml`'s `pre_tasks` (`is_wsl`,
  `brew_prefix`, `is_archlinux`, `github_personal_user`), computed via facts at deploy
  time.
- `deploys/` — one module per ported role, `@deploy`-decorated functions, called from
  `main.py` in the same order as `playbook.yml`'s `roles:` list.
- `operations/` — custom operations for the two confirmed gaps in pyinfra's built-ins:
  GPG signature verification (`gpg.verify`) and PAM-file-with-backup (handled inline in
  `deploys/sudo_mfa.py` via `server.shell` + `files.put`, not worth its own operation
  for a single use site).

## Tooling

```bash
make pyinfra-lint   # ruff + mypy, from repo root
make pyinfra-dry     # dry-run against this machine, from repo root
make ready           # runs both of the above alongside the existing ansible-lint/shellcheck checks
```

mypy runs in `strict` mode; pyinfra's `@operation`/`@deploy` decorators don't preserve
type information (confirmed upstream issue, not fixable from here), so decorated
functions carry a documented `# type: ignore[attr-defined]` on their pyinfra imports.
