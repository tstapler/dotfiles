"""Tests for the security-updates units and the security-updates-check script.

Run directly: uv run test_security_updates.py
"""

import os
import subprocess
import tempfile

from deploys.security_updates import SYSTEM_TIMERS, service_unit, timer_unit

CHECK_SCRIPT = os.path.join(
    os.path.dirname(__file__), "..", "stapler-scripts", "security-updates-check"
)


def test_download_service_never_installs_or_syncs_real_db() -> None:
    by_name = {t[0]: t for t in SYSTEM_TIMERS}
    _, _, exec_start, extra = by_name["pacman-download-updates"]
    unit = service_unit("x", exec_start, **extra)

    assert "ExecStart=/usr/bin/checkupdates --download" in unit
    assert "-Sy" not in unit
    assert "SuccessExitStatus=2" in unit


def test_timer_is_daily_and_persistent() -> None:
    unit = timer_unit("x")

    assert "OnCalendar=daily" in unit
    assert "Persistent=true" in unit


def _run_check(
    *,
    audit: str,
    pending: str,
    kernel_pkg_version: str,
    running: str = "6.6.158-1-MANJARO",
) -> list[str]:
    """Run the script with stubbed tools; return the notify-send call log."""
    with tempfile.TemporaryDirectory() as tmp:
        log = os.path.join(tmp, "notify.log")

        def stub(name: str, body: str) -> None:
            path = os.path.join(tmp, name)
            with open(path, "w") as f:
                f.write(f"#!/bin/sh\n{body}\n")
            os.chmod(path, 0o755)

        stub("arch-audit", f"printf '%s' '{audit}'; exit {1 if audit else 0}")
        stub("checkupdates", f"printf '%s' '{pending}'; exit {0 if pending else 2}")
        stub("uname", f"echo {running}")
        stub("pacman", f"echo 'linux66 {kernel_pkg_version}'")
        stub("notify-send", f'echo "$@" >> {log}')
        subprocess.run(
            ["sh", CHECK_SCRIPT],
            env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"},
            check=True,
            capture_output=True,
        )
        if not os.path.exists(log):
            return []
        with open(log) as f:
            return f.read().splitlines()


def test_notifies_on_fixable_cves_and_pending_reboot() -> None:
    calls = _run_check(
        audit="openssl\nsudo\n", pending="a\nb\nc\n", kernel_pkg_version="6.6.165-1"
    )

    assert len(calls) == 2
    assert "--urgency=critical" in calls[0] and "openssl sudo" in calls[0]
    assert "3 updates pending" in calls[0]
    assert "Reboot recommended" in calls[1]
    assert "installed 6.6.165-1" in calls[1]


def test_silent_when_clean_and_kernel_matches() -> None:
    assert _run_check(audit="", pending="", kernel_pkg_version="6.6.158-1") == []


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
