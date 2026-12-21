"""Tests for the repo's secret-hygiene ignore rules.

Run directly: uv run test_repo_hygiene.py
"""

import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SECRET_NAMES = [
    ".env.staging",
    "server.pem",
    "osctrl.key",
    "osctrl-api.json",
    "enroll.secret",
]
TEMPLATE_NAMES = ["stapler-scripts/litellm-proxy/.env.template", "fleet.env.example"]


def _check_ignore(repo: Path, names: list[str]) -> set[str]:
    proc = subprocess.run(
        ["git", "check-ignore", *names],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    return set(proc.stdout.split())


def test_git_check_ignore_should_match_secret_filenames_and_not_match_tracked_templates() -> (
    None
):
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        (repo / ".gitignore").write_text((REPO_ROOT / ".gitignore").read_text())

        assert _check_ignore(repo, SECRET_NAMES) == set(SECRET_NAMES)
        assert _check_ignore(repo, TEMPLATE_NAMES) == set()


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
