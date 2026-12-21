"""
Entrypoint. Mirrors bootstrap/playbook.yml's `roles:` list — deploys are
called in the same order so behavior is easy to eyeball against the Ansible
original during the migration. Roles get removed from this list (and from
playbook.yml's roles: list) one at a time as they're ported and trusted.

Run with: uv run pyinfra inventory.py main.py [--dry] [-y]
"""

from pyinfra import host  # type: ignore[attr-defined]  # pyinfra/#439

from common import is_fbg_machine, is_macos, is_wsl, print_step_summary, run_step
from deploys.ai_tools import ai_tools
from deploys.asdf import asdf
from deploys.btrfs_maintenance import btrfs_maintenance
from deploys.claude import claude
from deploys.claude_desktop import claude_desktop
from deploys.dotfiles import dotfiles
from deploys.fbg import fbg
from deploys.fonts import fonts
from deploys.github import github
from deploys.google_chrome import google_chrome
from deploys.homebrew import homebrew
from deploys.llm_sync import llm_sync
from deploys.local_repo import local_repo
from deploys.memory_optimizer import memory_optimizer
from deploys.nix import nix
from deploys.overlays import overlays
from deploys.pi import pi
from deploys.sccache import sccache
from deploys.secrets import secrets
from deploys.security_updates import security_updates
from deploys.shell import shell
from deploys.ssh_bastion_client import ssh_bastion_client
from deploys.sudo_mfa import sudo_mfa
from deploys.system_update_watch import system_update_watch
from deploys.tymuxd import tymuxd
from deploys.zerobrew import zerobrew

run_step(claude)
run_step(homebrew)
run_step(ai_tools)
run_step(pi)
run_step(local_repo)
run_step(claude_desktop)
run_step(google_chrome)
run_step(security_updates)
run_step(system_update_watch)
run_step(sccache)

if host.data.get("zerobrew_enabled"):
    run_step(zerobrew)

run_step(dotfiles)
run_step(overlays)
run_step(llm_sync)
run_step(shell)
run_step(asdf)
run_step(nix)
run_step(secrets)
run_step(fonts)
run_step(github)
run_step(tymuxd)

if is_fbg_machine():
    run_step(fbg)

run_step(ssh_bastion_client)

if host.data.get("sudo_mfa_enabled"):
    run_step(sudo_mfa)

if host.data.get("memory_optimizer_enabled") and not is_wsl() and not is_macos():
    run_step(memory_optimizer)

run_step(btrfs_maintenance)

print_step_summary()
