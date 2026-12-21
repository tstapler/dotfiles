"""Claude Desktop on Arch/Manjaro, shipped through the local pacman repo.

Anthropic only publishes a Debian package. arch-packages/claude-desktop/
repackages it as a real pacman package (see deploys/local_repo.py, which main.py runs first), so
pacman, pamac and Discover install and update it, and Cowork's QEMU/OVMF/
virtiofsd dependencies come along as ordinary pacman dependencies. This deploy
adds the host-level Cowork requirements pacman can't express: kvm group
membership and the vhost_vsock module.

Debian-like hosts should use Anthropic's apt repo directly and are skipped.
Flatpak was rejected: its sandbox blocks the host git/ssh/KVM access the app
exists to use, and extra-data pins one release per manifest.
"""

import getpass
import io

from pyinfra.api import deploy  # type: ignore[attr-defined]  # pyinfra/#439
from pyinfra.operations import files, server

from common import arch, is_archlinux, shell_ok
from deploys.local_repo import install_from_local_repo


@deploy("claude desktop")
def claude_desktop() -> None:
    if not is_archlinux() or arch() != "x86_64":
        return

    install_from_local_repo(
        "claude-desktop",
        replaces=("claude-desktop-appimage",),  # unofficial AppImage build; conflicts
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
