"""Tests for the local pacman repo units and the local-repo-build script.

Run directly: uv run test_local_repo.py
"""

import os
import subprocess
import tempfile

from deploys.local_repo import (
    REPO_NAME,
    build_timer_unit_content,
    install_command,
    repo_conf_content,
)

BUILD_SCRIPT = os.path.join(
    os.path.dirname(__file__), "..", "stapler-scripts", "local-repo-build"
)

_PKGBUILD = """pkgname=hello-local
pkgver=1.0
pkgrel=1
arch=('any')
package() { install -Dm644 /dev/null "$pkgdir/usr/share/hello-local"; }
"""


def test_repo_is_not_named_local() -> None:
    assert REPO_NAME != "local"
    assert f"[{REPO_NAME}]" in repo_conf_content()


def test_install_uses_pacman_u_not_sync() -> None:
    cmd = install_command("claude-desktop")

    assert cmd.startswith("pacman -U ")
    assert "-Sy" not in cmd


def test_timer_sets_interval_and_persists() -> None:
    unit = build_timer_unit_content(boot_delay="10min", interval="1d")

    assert "OnUnitActiveSec=1d" in unit
    assert "Persistent=true" in unit


def test_build_script_publishes_then_skips_unchanged() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pkgdir = os.path.join(tmp, "pk", "hello-local")
        repo = os.path.join(tmp, "repo")
        os.makedirs(pkgdir)
        os.makedirs(repo)
        with open(os.path.join(pkgdir, "PKGBUILD"), "w") as f:
            f.write(_PKGBUILD)
        env = {
            **os.environ,
            "LOCAL_REPO_DIR": repo,
            "ARCH_PACKAGES_DIR": os.path.join(tmp, "pk"),
            "XDG_CACHE_HOME": os.path.join(tmp, "cache"),
        }

        def run() -> str:
            return subprocess.run(
                ["sh", BUILD_SCRIPT, "--all"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            ).stdout

        assert "hello-local: published" in run()
        assert os.path.exists(os.path.join(repo, f"{REPO_NAME}.db.tar.zst"))
        assert "hello-local: up to date" in run()


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
