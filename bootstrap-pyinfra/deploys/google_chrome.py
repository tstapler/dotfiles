"""Google Chrome stable via the local pacman repo.

arch-packages/google-chrome repackages Google's .deb and the daily local-repo
rebuild tracks Google's apt index, so security releases reach pamac within a
day instead of waiting on an AUR maintainer. `pacman -U --needed` upgrades an
existing AUR-built google-chrome in place (same package name). Requires
local_repo() to have run first (main.py does this).
"""

from pyinfra.api import deploy  # type: ignore[attr-defined]  # pyinfra/#439

from common import arch, is_archlinux
from deploys.local_repo import install_from_local_repo


@deploy("google chrome")
def google_chrome() -> None:
    if not is_archlinux() or arch() != "x86_64":
        return
    install_from_local_repo("google-chrome")
