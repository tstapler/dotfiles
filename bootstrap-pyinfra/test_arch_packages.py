"""Tests for the update-pkgbuild helpers that track vendors' apt indexes.

Run directly: uv run test_claude_desktop.py
"""

import os
import shutil
import subprocess
import tempfile

PACKAGE_DIR = os.path.join(
    os.path.dirname(__file__), "..", "arch-packages", "claude-desktop"
)

_INDEX = """Package: claude-desktop
Version: 1.17377.0
SHA256: aaaa

Package: claude-desktop
Version: 19.39161.4
SHA256: bbbb

Package: claude-desktop
Version: 19.9.0
SHA256: cccc
"""


def _run_update(index: str) -> tuple[str, str]:
    """Run update-pkgbuild on a copy of the PKGBUILD; return (stdout, PKGBUILD)."""
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(os.path.join(PACKAGE_DIR, "PKGBUILD"), tmp)
        index_path = os.path.join(tmp, "index")
        with open(index_path, "w") as f:
            f.write(index)
        out = subprocess.run(
            [os.path.abspath(os.path.join(PACKAGE_DIR, "update-pkgbuild"))],
            cwd=tmp,
            env={**os.environ, "CLAUDE_DESKTOP_PACKAGES_FILE": index_path},
            capture_output=True,
            text=True,
            check=True,
        )
        with open(os.path.join(tmp, "PKGBUILD")) as f:
            return out.stdout, f.read()


def test_picks_highest_version_not_last_listed() -> None:
    stdout, pkgbuild = _run_update(_INDEX.replace("19.39161.4", "20.0.1"))

    assert "pkgver=20.0.1\n" in pkgbuild
    assert "sha256sums_x86_64=('bbbb')" in pkgbuild
    assert "-> 20.0.1" in stdout


def test_current_version_leaves_pkgbuild_untouched() -> None:
    with open(os.path.join(PACKAGE_DIR, "PKGBUILD")) as f:
        original = f.read()
    current = next(
        line.split("=")[1]
        for line in original.splitlines()
        if line.startswith("pkgver=")
    )

    stdout, pkgbuild = _run_update(f"Package: x\nVersion: {current}\nSHA256: zz\n")

    assert stdout == ""
    assert pkgbuild == original


_CHROME_INDEX = """Package: google-chrome-stable
Version: 159.0.8154.112-1
SHA256: dddd
"""
_CHROME_DIR = os.path.join(
    os.path.dirname(__file__), "..", "arch-packages", "google-chrome"
)


def test_chrome_updater_splits_version_and_debrev() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(os.path.join(_CHROME_DIR, "PKGBUILD"), tmp)
        index = os.path.join(tmp, "index")
        with open(index, "w") as f:
            f.write(_CHROME_INDEX.replace("159.0.8154.112-1", "160.0.1.5-2"))
        out = subprocess.run(
            [os.path.abspath(os.path.join(_CHROME_DIR, "update-pkgbuild"))],
            cwd=tmp,
            env={**os.environ, "CHROME_PACKAGES_FILE": index},
            capture_output=True,
            text=True,
            check=True,
        )
        with open(os.path.join(tmp, "PKGBUILD")) as f:
            pkgbuild = f.read()

    assert "pkgver=160.0.1.5\n" in pkgbuild
    assert "_debrev=2\n" in pkgbuild
    assert "sha256sums_x86_64=('dddd')" in pkgbuild
    assert "-> 160.0.1.5-2" in out.stdout


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
