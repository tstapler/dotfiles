"""Tests for the repo's secret-hygiene ignore rules.

Run directly: uv run test_repo_hygiene.py
"""

import shutil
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


def test_secret_scan_should_block_gitleaks_canonical_fixture_in_staged_file() -> None:
    if shutil.which("gitleaks") is None:
        print("SKIP: gitleaks not installed")
        return
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        git = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t"]
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        hooks = repo / ".githooks"
        hooks.mkdir()
        hook = hooks / "pre-commit"
        hook.write_text((REPO_ROOT / ".githooks" / "pre-commit").read_text())
        hook.chmod(0o755)
        subprocess.run(
            ["git", "config", "core.hooksPath", ".githooks"], cwd=repo, check=True
        )
        (repo / "creds.txt").write_text('aws_key = "AKIALALEMEL33243OLIA"\n')
        subprocess.run(["git", "add", "creds.txt"], cwd=repo, check=True)

        proc = subprocess.run(
            [*git, "commit", "-qm", "leak"],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )

        assert proc.returncode != 0, proc.stdout + proc.stderr
        assert "RuleID" in proc.stdout + proc.stderr, proc.stdout + proc.stderr


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
