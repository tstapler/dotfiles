"""Regression checks for the Claude Desktop updater script and timer units.

Run directly: uv run test_claude_desktop.py
"""

import os
import subprocess
import tempfile

from deploys.claude_desktop import (
    UPDATE_SCRIPT_SRC,
    update_service_unit_content,
    update_timer_unit_content,
)

_INDEX = """Package: claude-desktop
Version: 1.17377.0
Filename: pool/main/c/claude-desktop/claude-desktop_1.17377.0_amd64.deb
SHA256: aaaa

Package: claude-desktop
Version: 19.39161.4
Filename: pool/main/c/claude-desktop/claude-desktop_19.39161.4_amd64.deb
SHA256: bbbb

Package: claude-desktop
Version: 19.9.0
Filename: pool/main/c/claude-desktop/claude-desktop_19.9.0_amd64.deb
SHA256: cccc
"""


def _latest(index: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write(index)
        f.flush()
        env = {**os.environ, "CLAUDE_DESKTOP_PACKAGES_FILE": f.name}
        out = subprocess.run(
            ["sh", UPDATE_SCRIPT_SRC, "--latest"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
    return out.stdout.strip()


def test_script_picks_highest_version_not_last_listed() -> None:
    version, path, sha = _latest(_INDEX).split(" ")

    assert version == "19.39161.4"
    assert path.endswith("claude-desktop_19.39161.4_amd64.deb")
    assert sha == "bbbb"


def test_service_runs_the_installed_update_script() -> None:
    assert (
        "ExecStart=%h/.local/bin/claude-desktop-update --notify"
        in update_service_unit_content()
    )


def test_timer_sets_interval_and_persists() -> None:
    unit = update_timer_unit_content(boot_delay="10min", interval="1d")

    assert "OnBootSec=10min" in unit
    assert "OnUnitActiveSec=1d" in unit
    assert "Persistent=true" in unit


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
