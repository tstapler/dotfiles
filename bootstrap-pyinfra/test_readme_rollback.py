"""Checks that each live-verify deploy has a `Rollback:` entry in the README.

Run directly: uv run test_readme_rollback.py
"""

import os
import re

README = os.path.join(os.path.dirname(__file__), "README.md")
DEPLOYS = (
    "security_updates",
    "system_update_watch",
    "local_repo",
    "claude_desktop",
    "google_chrome",
)


def missing_rollbacks(text: str) -> list[str]:
    """Names of deploys whose table row lacks a `Rollback:` entry with a backticked command."""
    missing = []
    for deploy in DEPLOYS:
        row = next(
            (line for line in text.splitlines() if line.startswith(f"| `{deploy}` |")),
            "",
        )
        entry = row.partition("Rollback:")[2]
        if not re.search(r"`[^`]+`", entry):
            missing.append(deploy)
    return missing


def test_each_of_five_deploy_rows_should_contain_a_rollback_entry_with_commands() -> (
    None
):
    with open(README, encoding="utf-8") as handle:
        assert missing_rollbacks(handle.read()) == []


def test_missing_rollback_entry_should_fail_naming_the_deploy() -> None:
    fixture = "\n".join(
        f"| `{d}` | Rollback: `systemctl disable --now x`. |"
        for d in DEPLOYS
        if d != "local_repo"
    )
    fixture += "\n| `local_repo` | no entry here |"

    assert missing_rollbacks(fixture) == ["local_repo"]


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
