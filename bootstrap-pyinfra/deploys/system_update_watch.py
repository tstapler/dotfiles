"""Brief the owner on Manjaro Stable Update announcements with Claude.

A user timer runs stapler-scripts/system-update-watch every 6 hours. A new
announcement from the Manjaro forum triggers a tool-less headless Claude
briefing and a notification whose button opens an interactive session driven
by the manjaro-update skill. Manjaro only: other Arch derivatives have no
equivalent feed.
"""

import os
import shutil

from pyinfra import host  # type: ignore[attr-defined]  # pyinfra/#439
from pyinfra.api import deploy  # type: ignore[attr-defined]  # pyinfra/#439
from pyinfra.facts.server import LinuxDistribution

from deploys.security_updates import USER_UNIT_DIR, deploy_timer

WATCH_SCRIPT = os.path.expanduser("~/dotfiles/stapler-scripts/system-update-watch")


def is_manjaro() -> bool:
    distro = host.get_fact(LinuxDistribution)
    return bool(distro) and distro.get("release_meta", {}).get("ID") == "manjaro"


def service_path() -> str:
    """PATH for the systemd user service, which doesn't inherit the shell's.

    Must include the directory holding `claude`, wherever it was installed.
    """
    dirs = ["~/.local/bin", "/usr/local/bin", "/usr/bin", "/bin"]
    claude = shutil.which("claude")
    if claude:
        dirs.insert(0, os.path.dirname(claude))
    expanded = [os.path.expanduser(d) for d in dirs]
    return ":".join(dict.fromkeys(expanded))


@deploy("system update watch")
def system_update_watch() -> None:
    if not is_manjaro():
        return
    deploy_timer(
        "system-update-watch",
        "Brief on new Manjaro stable-update announcements",
        f"{WATCH_SCRIPT} check",
        {"environment": f"PATH={service_path()}"},
        unit_dir=USER_UNIT_DIR,
        user=True,
        on_calendar="*-*-* 00/6:00:00",
    )
