"""
Host-dependent facts computed at deploy time — the pyinfra equivalent of
playbook.yml's pre_tasks. These call host.get_fact(), so they must be called
from within deploy code (after the host is connected), never from group_data
(which is static Python evaluated before any host exists).
"""

import base64
import json
import os
import re
import sys
import time
import urllib.parse
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from pyinfra import host  # type: ignore[attr-defined]  # pyinfra/#439
from pyinfra.facts.server import Arch, Command, Hostname, Kernel, LinuxDistribution


def is_wsl() -> bool:
    output = host.get_fact(
        Command, "grep -qi microsoft /proc/version 2>/dev/null && echo yes || echo no"
    )
    return bool(output.strip() == "yes")


def is_macos() -> bool:
    return bool(host.get_fact(Kernel) == "Darwin")


def is_archlinux() -> bool:
    distro = host.get_fact(LinuxDistribution)
    if not distro:
        return False
    id_like = distro.get("release_meta", {}).get("ID_LIKE", "")
    return distro.get("release_meta", {}).get("ID") == "arch" or "arch" in id_like


def is_debian_like() -> bool:
    distro = host.get_fact(LinuxDistribution)
    if not distro:
        return False
    id_like = distro.get("release_meta", {}).get("ID_LIKE", "")
    return (
        distro.get("release_meta", {}).get("ID") in ("debian", "ubuntu")
        or "debian" in id_like
    )


def is_btrfs_root() -> bool:
    output = host.get_fact(Command, "stat -f -c '%T' /")
    return output.strip() == "btrfs"


def brew_prefix() -> str:
    if is_macos():
        return "/opt/homebrew" if host.get_fact(Arch) == "arm64" else "/usr/local"
    return "/home/linuxbrew/.linuxbrew"


def arch() -> str:
    """Raw uname -m string (e.g. x86_64, arm64, aarch64)."""
    return str(host.get_fact(Arch))


def hostname() -> str:
    return str(host.get_fact(Hostname))


def is_fbg_machine() -> bool:
    """Matches bootstrap/run.sh's own `[Ff][Bb][Gg]-*` hostname auto-detection."""
    return hostname().lower().startswith("fbg-")


def is_dev_workspace() -> bool:
    """
    Coder-based remote dev-workspace detection, for employers whose paved
    path provisions one per engineer. `$CODER=true` is set by the agent on
    every such workspace (confirmed live) — prefer this over a hostname
    pattern: a real workspace's hostname is the human-chosen workspace name
    (e.g. `crimson-wildebeest`), not a fixed convention like
    `coderworkspace-i-<instance id>`, which turned out to only ever appear
    in security-tooling documentation about the underlying EC2 instance, not
    the workspace's own `hostname(1)`.
    """
    output = host.get_fact(Command, '[ "$CODER" = "true" ] && echo yes || echo no')
    return bool(output.strip() == "yes")


def github_personal_user() -> str | None:
    return "tstapler" if is_fbg_machine() else None


def dev_tools_path_env() -> str:
    """
    PATH prefix for commands that need asdf/homebrew/uv-tool-installed
    binaries (cfgcaddy, uv, etc.) — matches the `environment: PATH: ...`
    block repeated across several roles in the original Ansible playbook.
    """
    home = str(Path.home())
    return (
        f"{home}/.local/bin:{brew_prefix()}/bin:{home}/.asdf/bin:{home}/.asdf/shims:"
        "/opt/homebrew/bin:/home/linuxbrew/.linuxbrew/bin:$PATH"
    )


def shell_ok(command: str, *, sudo: bool = False) -> bool:
    """
    Run `command` and return whether it exited 0, WITHOUT raising or marking
    the host failed on a non-zero exit. The server.Command fact raises
    PyinfraError (and removes the host from the rest of the run — confirmed
    empirically) on any non-zero exit, which is wrong for checks that are
    expected to legitimately fail sometimes (Ansible's `failed_when: false`
    equivalent) — e.g. "is there an active op session yet?".

    `sudo=True` uses pyinfra's own `_sudo` fact argument, which is REQUIRED
    for a real interactive password prompt to work — confirmed by tracing
    pyinfra.connectors.local.LocalConnector.run_shell_command (which never
    attaches a pty: `_get_pty` is popped and discarded) and
    connectors/util.py's execute_command_with_sudo_retry (which only
    getpass()-prompts and retries for a command carrying `_sudo`). A bare
    `sudo` embedded in `command` text bypasses that machinery entirely and
    hangs/times out reading a password even from a real terminal, unless
    sudo's credential cache already happens to be warm — confirmed live:
    `homebrew.py`'s embedded-`sudo` pacman install failed with "sudo: timed
    out reading password" on an interactive run.
    """
    started = time.monotonic()
    output = host.get_fact(
        Command,
        f"({command}) >/dev/null 2>&1 && echo __OK__ || echo __FAIL__",
        _sudo=sudo,
    )
    ok = output.strip() == "__OK__"
    _trace_fact(command, 0 if ok else 1, time.monotonic() - started)
    return ok


def shell_capture(command: str, *, sudo: bool = False) -> tuple[int, str]:
    """
    Like shell_ok, but returns (exit_code, combined stdout+stderr) instead of
    a bool — for commands where the caller needs to inspect output text to
    decide whether a non-zero exit is actually fine (e.g. `asdf plugin add`
    exits non-zero for "already added", which isn't a real failure).

    See shell_ok's docstring for why `sudo=True` (pyinfra's `_sudo` fact
    argument), not embedding `sudo` in `command`, is the only way to get a
    real interactive password prompt.
    """
    marker = "__PYINFRA_EXIT__"
    started = time.monotonic()
    raw = host.get_fact(
        Command,
        f'OUT=$({command} 2>&1); CODE=$?; printf "%s{marker}%d" "$OUT" "$CODE"',
        _sudo=sudo,
    )
    text, _, code_str = raw.rpartition(marker)
    _trace_fact(command, int(code_str), time.monotonic() - started)
    return int(code_str), text


# --- Diagnostics -----------------------------------------------------------
# Facts and deploy code run while pyinfra is still "Preparing operation files",
# so nothing is printed there by default. These helpers make that phase
# visible. Set PYINFRA_DIAG=1 to trace every fact command.

_SLOW_FACT_SECONDS = 5.0
_KEY_LINE = re.compile(
    r"error|fail|fatal|conflict|cannot|can't|denied|not found|breaks dependency"
    r"|already exists|timed out",
    re.IGNORECASE,
)
_secret_forms: set[str] = set()
_step_log: list[tuple[str, float, bool]] = []


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _trace_fact(command: str, code: int, seconds: float) -> None:
    if os.environ.get("PYINFRA_DIAG"):
        _log(f"      fact exit={code} {seconds:5.1f}s  {command[:160]}")
    elif seconds >= _SLOW_FACT_SECONDS:
        _log(f"      slow fact ({seconds:.1f}s): {command[:160]}")


def _diag_log_dir() -> Path:
    return Path.home() / ".cache" / "pyinfra" / "diag"


def register_secret(value: str) -> None:
    """Register a secret so redact() masks it and its base64, URL and JSON forms.

    Redaction is exact-match only: a value split across lines, hex-encoded or
    hashed is not caught, so secrets must also stay off argv.
    """
    if not value:
        return
    forms = {
        value,
        base64.b64encode(value.encode()).decode(),
        urllib.parse.quote(value, safe=""),
        json.dumps(value)[1:-1],
    }
    _secret_forms.update(f for f in forms if f)


def redact(text: str) -> str:
    # Longest first so an encoded form containing the plain value is masked whole.
    for form in sorted(_secret_forms, key=len, reverse=True):
        text = text.replace(form, "***")
    return text


def _write_private_log(directory: Path, name: str, text: str) -> Path:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory.chmod(0o700)
    for attempt in range(100):
        path = directory / (name if attempt == 0 else f"{name}.{attempt}")
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, "w") as f:
            f.write(text)
        return path
    raise FileExistsError(f"no free diag log name for {name} in {directory}")


def summarize_output(output: str, *, step: str = "output") -> str:
    """Condense long command output to what explains a failure.

    Short output is returned unchanged. Long output becomes the distinct
    error-looking lines plus the last few lines, with the full text saved to
    ~/.cache/pyinfra/diag/ so nothing is lost.
    """
    output = redact(output)
    lines = [line.rstrip() for line in output.splitlines() if line.strip()]
    max_key, tail = 8, 4
    if len(lines) <= max_key + tail:
        return output.strip()

    key_lines = list(dict.fromkeys(ln for ln in lines if _KEY_LINE.search(ln)))
    parts: list[str] = []
    if key_lines:
        parts += ["key lines:", *(f"  {ln}" for ln in key_lines[:max_key])]
    shown = set(key_lines[:max_key])
    parts += ["last lines:", *(f"  {ln}" for ln in lines[-tail:] if ln not in shown)]

    slug = re.sub(r"[^A-Za-z0-9]+", "-", step).strip("-")[:40] or "output"
    log_name = f"{datetime.now().astimezone():%Y%m%d-%H%M%S}-{slug}.log"
    log_path = _write_private_log(_diag_log_dir(), log_name, output)
    parts.append(f"full output ({len(lines)} lines): {log_path}")
    return "\n".join(parts)


def run_step(deploy_fn: Callable[[], object]) -> None:
    """Run one deploy with a banner and timing so stalls and failures are
    attributable to a specific deploy during the planning phase."""
    name = getattr(deploy_fn, "__name__", str(deploy_fn))
    index = len(_step_log) + 1
    _log(f"==> [{index}] {name}")
    started = time.monotonic()
    try:
        deploy_fn()
    except BaseException:
        seconds = time.monotonic() - started
        _step_log.append((name, seconds, False))
        _log(f"==> [{index}] {name} FAILED after {seconds:.1f}s")
        print_step_summary()
        raise
    seconds = time.monotonic() - started
    _step_log.append((name, seconds, True))
    _log(f"    {name} ok ({seconds:.1f}s)")


def print_step_summary() -> None:
    if not _step_log:
        return
    total = sum(seconds for _, seconds, _ in _step_log)
    _log("\n==> Planning summary (facts gathered, operations queued)")
    for name, seconds, ok in sorted(_step_log, key=lambda item: -item[1])[:8]:
        _log(f"    {'ok  ' if ok else 'FAIL'} {seconds:6.1f}s  {name}")
    _log(f"    {len(_step_log)} deploys, {total:.1f}s total")
