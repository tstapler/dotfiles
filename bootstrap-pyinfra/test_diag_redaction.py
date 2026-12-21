"""Tests for secret redaction and private diag files in common.py.

Run directly: uv run test_diag_redaction.py
"""

import base64
import json
import os
import stat
import tempfile
import urllib.parse
from pathlib import Path

import common
from common import register_secret, summarize_output

_SECRET = 's3cr3t/va+lue"x=='


def _noise_with(*values: str) -> str:
    return "\n".join([f"line {i}" for i in range(30)] + list(values))


def _scratch_home() -> Path:
    home = Path(tempfile.mkdtemp(prefix="diag-redaction-"))
    os.environ["HOME"] = str(home)
    return home


def test_run_step_should_redact_registered_secret_in_all_four_encodings_in_diag_file() -> (
    None
):
    home = _scratch_home()
    register_secret(_SECRET)
    forms = [
        _SECRET,
        base64.b64encode(_SECRET.encode()).decode(),
        urllib.parse.quote(_SECRET, safe=""),
        json.dumps(_SECRET)[1:-1],
    ]
    summary = summarize_output(
        _noise_with(*(f"token {f}" for f in forms)), step="redact"
    )

    diag = home / ".cache" / "pyinfra" / "diag"
    files = list(diag.iterdir())
    assert files
    for f in files:
        content = f.read_text()
        assert "***" in content
        for form in forms:
            assert form not in content
    for form in forms:
        assert form not in summary


def test_diag_dir_should_be_0700_and_file_0600_under_umask_022_with_preexisting_0755_dir() -> (
    None
):
    home = _scratch_home()
    diag = home / ".cache" / "pyinfra" / "diag"
    diag.mkdir(parents=True)
    diag.chmod(0o755)
    old = os.umask(0o022)
    try:
        summarize_output(_noise_with("x"), step="modes")
        summarize_output(_noise_with("x"), step="modes")  # same-second name collision
    finally:
        os.umask(old)

    assert stat.S_IMODE(diag.stat().st_mode) == 0o700
    files = list(diag.iterdir())
    assert len(files) == 2
    assert all(stat.S_IMODE(f.stat().st_mode) == 0o600 for f in files)


def test_empty_secret_is_ignored() -> None:
    before = set(common._secret_forms)
    register_secret("")
    assert common._secret_forms == before


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
