"""Keep an Arch/Manjaro host patched without unattended installs.

- Daily root timer downloads pending updates into the pacman cache using
  `checkupdates --download`, which works on a temporary database copy. Unlike
  `pacman -Syuw` it never advances the real sync databases, so it can't create
  the partial-upgrade state that breaks later single-package installs.
- Daily user timer runs stapler-scripts/security-updates-check: notifies on
  installed packages with known CVEs that have a fix pending (arch-audit) and
  when the running kernel is older than the installed one.
- Daily timers update Flatpak apps (system and user installations).

Installing stays a human step (pamac/Discover/`pacman -Syu`): a bad Manjaro
update can break boot, and updates must always be a full upgrade.
"""

import io
import os

from pyinfra.api import deploy  # type: ignore[attr-defined]  # pyinfra/#439
from pyinfra.operations import files, pacman, systemd

from common import is_archlinux

SYSTEM_UNIT_DIR = "/etc/systemd/system"
USER_UNIT_DIR = os.path.expanduser("~/.config/systemd/user")
CHECK_SCRIPT = os.path.expanduser("~/dotfiles/stapler-scripts/security-updates-check")


def service_unit(
    description: str,
    exec_start: str,
    *,
    success_exit: str = "",
    environment: str = "",
) -> str:
    lines = [
        "[Unit]",
        f"Description={description}",
        "After=network-online.target",
        "Wants=network-online.target",
        "",
        "[Service]",
        "Type=oneshot",
        f"ExecStart={exec_start}",
        "Nice=19",
        "IOSchedulingClass=idle",
    ]
    if success_exit:
        lines.append(f"SuccessExitStatus={success_exit}")
    if environment:
        lines.append(f"Environment={environment}")
    return "\n".join(lines) + "\n"


def timer_unit(description: str, *, on_calendar: str = "daily") -> str:
    return (
        "[Unit]\n"
        f"Description={description}\n"
        "\n"
        "[Timer]\n"
        f"OnCalendar={on_calendar}\n"
        "RandomizedDelaySec=1h\n"
        "Persistent=true\n"
        "\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )


# (unit base name, description, ExecStart, extra service kwargs). checkupdates
# exits 2 when nothing is pending, which is success here.
SYSTEM_TIMERS: tuple[tuple[str, str, str, dict[str, str]], ...] = (
    (
        "pacman-download-updates",
        "Download pending pacman updates (no install)",
        "/usr/bin/checkupdates --download",
        {"success_exit": "2"},
    ),
    (
        "flatpak-system-update",
        "Update system Flatpak apps",
        "/usr/bin/flatpak update --system --noninteractive -y",
        {},
    ),
)
USER_TIMERS: tuple[tuple[str, str, str, dict[str, str]], ...] = (
    (
        "flatpak-user-update",
        "Update user Flatpak apps",
        "/usr/bin/flatpak update --user --noninteractive -y",
        {},
    ),
    (
        "security-updates-check",
        "Notify about fixable CVEs and pending reboots",
        CHECK_SCRIPT,
        {},
    ),
)


def deploy_timer(
    base: str,
    description: str,
    exec_start: str,
    extra: dict[str, str],
    *,
    unit_dir: str,
    user: bool,
    on_calendar: str = "daily",
) -> None:
    sudo = not user
    files.put(
        name=f"Deploy {base}.service",
        src=io.StringIO(service_unit(description, exec_start, **extra)),
        dest=f"{unit_dir}/{base}.service",
        mode="0644",
        _sudo=sudo,
    )
    files.put(
        name=f"Deploy {base}.timer",
        src=io.StringIO(timer_unit(description, on_calendar=on_calendar)),
        dest=f"{unit_dir}/{base}.timer",
        mode="0644",
        _sudo=sudo,
    )
    systemd.service(
        name=f"Enable and start {base}.timer",
        service=f"{base}.timer",
        running=True,
        enabled=True,
        user_mode=user,
        daemon_reload=True,
        _sudo=sudo,
    )


@deploy("security updates")
def security_updates() -> None:
    if not is_archlinux():
        return

    pacman.packages(
        name="Install update/audit tooling",
        packages=["arch-audit", "pacman-contrib", "libnotify"],
        present=True,
        _sudo=True,
    )
    files.directory(
        name="Ensure ~/.config/systemd/user exists",
        path=USER_UNIT_DIR,
        present=True,
        mode="0755",
    )
    for base, description, exec_start, extra in SYSTEM_TIMERS:
        deploy_timer(
            base, description, exec_start, extra, unit_dir=SYSTEM_UNIT_DIR, user=False
        )
    for base, description, exec_start, extra in USER_TIMERS:
        deploy_timer(
            base, description, exec_start, extra, unit_dir=USER_UNIT_DIR, user=True
        )
