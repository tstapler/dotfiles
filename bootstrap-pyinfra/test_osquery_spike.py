"""Behaviour tests for stapler-scripts/osquery-spike using stub executables."""

import os
import subprocess
import tempfile
from pathlib import Path

SCRIPT = str(
    Path(__file__).resolve().parent.parent / "stapler-scripts" / "osquery-spike"
)


def _run(
    args: list[str], stubs: dict[str, str], tmp: str
) -> subprocess.CompletedProcess[str]:
    bindir = Path(tmp) / "bin"
    bindir.mkdir()
    for name, body in stubs.items():
        path = bindir / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)
    # Only stub dir plus /usr/bin:/bin for sh basics; real osqueryi/checkupdates are not there.
    env = {"PATH": f"{bindir}:/usr/bin:/bin", "HOME": tmp}
    return subprocess.run(
        ["sh", SCRIPT, "--fixtures", str(Path(tmp) / "fx"), *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_exits_nonzero_when_osqueryi_missing() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        result = _run([], {}, tmp)
        assert result.returncode == 1
        assert "osqueryi not found" in result.stderr


def test_prints_fenced_queries_and_saves_fixtures() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        result = _run(
            [],
            {
                "osqueryi": 'echo "osq $*"',
                "checkupdates": "echo 'foo 1-1 -> 1-2'; exit 0",
            },
            tmp,
        )
        assert result.returncode == 0
        assert "```" in result.stdout
        assert "tls_%" in result.stdout
        fx = Path(tmp) / "fx"
        assert "pacman_packages" in (fx / "pacman-packages.out").read_text()
        assert (fx / "checkupdates.status").read_text().strip() == "0"
        assert "foo 1-1" in (fx / "checkupdates.out").read_text()


def test_records_nonzero_checkupdates_status() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        _run([], {"osqueryi": "true", "checkupdates": "exit 2"}, tmp)
        assert (Path(tmp) / "fx" / "checkupdates.status").read_text().strip() == "2"


def test_root_mode_refuses_non_root() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        result = _run(["--root"], {"osqueryi": "true"}, tmp)
        if os.getuid() != 0:
            assert result.returncode == 1
            assert "sudo" in result.stderr


def test_unknown_flag_is_usage_error() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        result = _run(["--bogus"], {"osqueryi": "true"}, tmp)
        assert result.returncode == 2


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
