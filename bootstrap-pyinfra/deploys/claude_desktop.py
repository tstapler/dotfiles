"""Install and keep Claude Desktop current on Arch/Manjaro.

Anthropic only publishes a Debian package and an apt repo, and the app does not
self-update. On Arch we unpack the .deb into ~/.local/opt (no dpkg, no root)
with files/claude-desktop-update.sh. A daily systemd --user timer runs it with
--notify, which pops a desktop notification with an "Update now" button when a
newer release exists (pamac/Discover can't see non-pacman installs). Cowork needs QEMU/OVMF/virtiofsd, /dev/kvm access and the
vhost_vsock module, which are host-level, so they're handled here via pacman.

Debian-like hosts should use Anthropic's apt repo directly and are skipped.
Flatpak was rejected: its sandbox blocks the host git/ssh/KVM access the app
exists to use, and extra-data pins one release per manifest.
"""

import getpass
import io
import os

from pyinfra.api import deploy  # type: ignore[attr-defined]  # pyinfra/#439
from pyinfra.operations import files, pacman, server, systemd

from common import arch, is_archlinux, shell_ok

UPDATE_SCRIPT_SRC = os.path.join(
    os.path.dirname(__file__), "files", "claude-desktop-update.sh"
)
UPDATE_SCRIPT_DEST = os.path.expanduser("~/.local/bin/claude-desktop-update")
SYSTEMD_USER_DIR = os.path.expanduser("~/.config/systemd/user")
UPDATE_SERVICE = "claude-desktop-update.service"
UPDATE_TIMER = "claude-desktop-update.timer"

# binutils provides `ar`, which the update script uses to open the .deb.
ARCH_PACKAGES = ("binutils", "qemu-system-x86", "edk2-ovmf", "virtiofsd")


def update_service_unit_content() -> str:
    return (
        "[Unit]\n"
        "Description=Offer a Claude Desktop update from Anthropic's apt repo\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        "ExecStart=%h/.local/bin/claude-desktop-update --notify\n"
    )


def update_timer_unit_content(*, boot_delay: str, interval: str) -> str:
    return (
        "[Unit]\n"
        "Description=Check for a new Claude Desktop release\n"
        "\n"
        "[Timer]\n"
        f"OnBootSec={boot_delay}\n"
        f"OnUnitActiveSec={interval}\n"
        "Persistent=true\n"
        "\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )


def _install_update_timer() -> None:
    files.directory(
        name="Ensure ~/.config/systemd/user exists",
        path=SYSTEMD_USER_DIR,
        present=True,
        mode="0755",
    )
    files.put(
        name=f"Deploy {UPDATE_SERVICE} (user)",
        src=io.StringIO(update_service_unit_content()),
        dest=os.path.join(SYSTEMD_USER_DIR, UPDATE_SERVICE),
        mode="0644",
    )
    files.put(
        name=f"Deploy {UPDATE_TIMER} (user)",
        src=io.StringIO(update_timer_unit_content(boot_delay="10min", interval="1d")),
        dest=os.path.join(SYSTEMD_USER_DIR, UPDATE_TIMER),
        mode="0644",
    )
    systemd.service(
        name=f"Enable and start {UPDATE_TIMER}",
        service=UPDATE_TIMER,
        running=True,
        enabled=True,
        user_mode=True,
        daemon_reload=True,
    )


@deploy("claude desktop")
def claude_desktop() -> None:
    if not is_archlinux() or arch() != "x86_64":
        return

    pacman.packages(
        name="Install Claude Desktop (Cowork) dependencies",
        packages=list(ARCH_PACKAGES),
        present=True,
        _sudo=True,
    )

    user = getpass.getuser()
    if not shell_ok(f"id -nG {user} | tr ' ' '\\n' | grep -qx kvm"):
        server.shell(
            name="Add user to the kvm group (re-login required)",
            commands=[f"usermod -aG kvm {user}"],
            _sudo=True,
        )
    files.put(
        name="Load vhost_vsock on every boot",
        src=io.StringIO("vhost_vsock\n"),
        dest="/etc/modules-load.d/vhost_vsock.conf",
        mode="0644",
        _sudo=True,
    )

    files.put(
        name="Deploy claude-desktop-update",
        src=UPDATE_SCRIPT_SRC,
        dest=UPDATE_SCRIPT_DEST,
        mode="0755",
    )
    server.shell(
        name="Install or update Claude Desktop",
        commands=[UPDATE_SCRIPT_DEST],
    )
    _install_update_timer()
