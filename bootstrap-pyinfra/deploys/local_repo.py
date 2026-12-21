"""A user-owned local pacman repo ([stapler]) for shipping software to Arch hosts.

Anything without an Arch package (vendor .debs, internal tools) becomes a
PKGBUILD under arch-packages/<name>/. stapler-scripts/local-repo-build builds
those into /var/local/pacman-repo without root, and pamac/Discover then list
updates like any repo package. A daily systemd --user timer rebuilds, so a new
upstream release shows up as a normal pending update.

Arch/Manjaro only. Installs use `pacman -U` on purpose: `pacman -Sy` without
-u is an unsupported partial upgrade (see the homebrew deploy's history).
"""

import getpass
import io
import os

from pyinfra.api import deploy  # type: ignore[attr-defined]  # pyinfra/#439
from pyinfra.operations import files, pacman, server, systemd

from common import is_archlinux, shell_ok

REPO_NAME = "stapler"  # "local" is reserved by pacman for the installed-package db
REPO_DIR = "/var/local/pacman-repo"
REPO_CONF = "/etc/pacman.d/local-repo.conf"
PACMAN_CONF = "/etc/pacman.conf"
BUILD_SCRIPT = os.path.expanduser("~/dotfiles/stapler-scripts/local-repo-build")
SYSTEMD_USER_DIR = os.path.expanduser("~/.config/systemd/user")
BUILD_SERVICE = "local-repo-build.service"
BUILD_TIMER = "local-repo-build.timer"


def repo_conf_content() -> str:
    return f"[{REPO_NAME}]\nSigLevel = Optional TrustAll\nServer = file://{REPO_DIR}\n"


def build_service_unit_content() -> str:
    return (
        "[Unit]\n"
        "Description=Rebuild packages in the local pacman repo\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"ExecStart={BUILD_SCRIPT} --all\n"
    )


def build_timer_unit_content(*, boot_delay: str, interval: str) -> str:
    return (
        "[Unit]\n"
        "Description=Check upstreams for new local-repo packages\n"
        "\n"
        "[Timer]\n"
        f"OnBootSec={boot_delay}\n"
        f"OnUnitActiveSec={interval}\n"
        "Persistent=true\n"
        "\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )


def install_command(package: str) -> str:
    """Install the newest built `package` file without syncing databases."""
    return (
        f"pacman -U --noconfirm --needed "
        f"$(ls -1 {REPO_DIR}/{package}-[0-9]*.pkg.tar.* | sort -V | tail -n 1)"
    )


def install_from_local_repo(package: str, *, replaces: tuple[str, ...] = ()) -> None:
    """Queue `pacman -U --needed` of the newest built `package` file.

    --needed makes it a no-op when current and an upgrade when the repo is ahead
    (e.g. replacing an AUR build of the same name). `replaces` lists installed
    packages that conflict with it; they're removed first because
    `--noconfirm` would otherwise answer "no" to the conflict prompt and abort.
    Call after local_repo(): the package file comes from the queued build, and
    the install command resolves it at execution time.
    """
    for old in replaces:
        if shell_ok(f"pacman -Q {old}"):
            server.shell(
                name=f"Remove conflicting {old} (replaced by {package})",
                commands=[f"pacman -Rns --noconfirm {old}"],
                _sudo=True,
            )
    server.shell(
        name=f"Install {package} from the local repo",
        commands=[install_command(package)],
        _sudo=True,
    )


def _install_build_timer() -> None:
    files.directory(
        name="Ensure ~/.config/systemd/user exists",
        path=SYSTEMD_USER_DIR,
        present=True,
        mode="0755",
    )
    files.put(
        name=f"Deploy {BUILD_SERVICE} (user)",
        src=io.StringIO(build_service_unit_content()),
        dest=os.path.join(SYSTEMD_USER_DIR, BUILD_SERVICE),
        mode="0644",
    )
    files.put(
        name=f"Deploy {BUILD_TIMER} (user)",
        src=io.StringIO(build_timer_unit_content(boot_delay="10min", interval="1d")),
        dest=os.path.join(SYSTEMD_USER_DIR, BUILD_TIMER),
        mode="0644",
    )
    systemd.service(
        name=f"Enable and start {BUILD_TIMER}",
        service=BUILD_TIMER,
        running=True,
        enabled=True,
        user_mode=True,
        daemon_reload=True,
    )


@deploy("local pacman repo")
def local_repo() -> None:
    if not is_archlinux():
        return

    pacman.packages(
        name="Install package-build tooling",
        packages=["base-devel", "libarchive"],
        present=True,
        _sudo=True,
    )
    files.directory(
        name=f"Create {REPO_DIR} owned by the user",
        path=REPO_DIR,
        present=True,
        user=getpass.getuser(),
        mode="0755",
        _sudo=True,
    )
    server.shell(
        name="Create the empty repo database",
        commands=[
            (
                f"test -e {REPO_DIR}/{REPO_NAME}.db.tar.zst "
                f"|| repo-add {REPO_DIR}/{REPO_NAME}.db.tar.zst"
            )
        ],
    )
    files.put(
        name=f"Deploy {REPO_CONF}",
        src=io.StringIO(repo_conf_content()),
        dest=REPO_CONF,
        mode="0644",
        _sudo=True,
    )
    files.line(
        name=f"Include {REPO_CONF} from pacman.conf",
        path=PACMAN_CONF,
        line=f"^Include = {REPO_CONF}$",
        replace=f"Include = {REPO_CONF}",
        _sudo=True,
    )
    server.shell(
        name="Build every package in arch-packages/",
        commands=[f"{BUILD_SCRIPT} --all"],
    )
    _install_build_timer()
