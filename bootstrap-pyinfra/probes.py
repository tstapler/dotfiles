"""Allowlisted read-only probes for new deploys.

`pyinfra --dry` still executes facts such as `common.shell_capture`, so a
fact that mutates breaks the dry-run promise. New deploys call `probe_ok` /
`probe_capture` instead, which run only commands whose argv matches
`ALLOWED_PROBES`. Pipelines, redirects and substitution are rejected outright;
parse output in Python instead.
"""

import shlex
from collections.abc import Callable
from typing import NamedTuple

import common

_FORBIDDEN_CHARS = frozenset(";|&<>$()`\n\r")
_SYSTEMCTL_FLAGS = frozenset({"--user", "--system", "--no-pager", "-q", "--quiet"})
_SYSTEMCTL_VERBS = ("is-", "show", "status")
_OSCTRL_VERBS = frozenset({"show", "list"})
_OSCTRL_NOUNS = frozenset({"node", "nodes", "user", "users", "env", "query", "queries"})


class MutatingProbeError(ValueError):
    """Raised before any process runs when a probe is not on the allowlist."""


class Delegate(NamedTuple):
    ok: Callable[..., bool]
    capture: Callable[..., tuple[int, str]]


def _real_delegate() -> Delegate:
    return Delegate(common.shell_ok, common.shell_capture)


# Tests replace this; production resolves to the pyinfra-fact-backed helpers.
_delegate: Callable[[], Delegate] = _real_delegate


def _pacman(argv: list[str]) -> bool:
    return len(argv) > 1 and argv[1].startswith("-Q")


def _systemctl(argv: list[str]) -> bool:
    rest = [a for a in argv[1:] if a not in _SYSTEMCTL_FLAGS]
    return bool(rest) and rest[0].startswith(_SYSTEMCTL_VERBS)


def _op(argv: list[str]) -> bool:
    if len(argv) < 2:
        return False
    return argv[1] in {"read", "whoami"} or argv[1:3] == ["item", "get"]


def _docker_compose(argv: list[str]) -> bool:
    return argv[1:3] == ["compose", "ps"]


def _osctrl_cli(argv: list[str]) -> bool:
    # `osctrl-cli [flags] show|list ...` or `osctrl-cli [flags] <noun> show|list ...`.
    positional = [a for a in argv[1:] if not a.startswith("-")]
    if not positional:
        return False
    if positional[0] in _OSCTRL_VERBS:
        return True
    return (
        positional[0] in _OSCTRL_NOUNS
        and len(positional) > 1
        and positional[1] in _OSCTRL_VERBS
    )


def _any_args(_argv: list[str]) -> bool:
    return True


# Keyed by argv[0]; each predicate sees the full argv.
ALLOWED_PROBES: dict[str, Callable[[list[str]], bool]] = {
    "pacman": _pacman,
    "checkupdates": _any_args,
    "arch-audit": _any_args,
    "ldd": _any_args,
    "systemctl": _systemctl,
    "op": _op,
    "docker": _docker_compose,
    "osctrl-cli": _osctrl_cli,
    "stat": _any_args,
    "test": _any_args,
}


def _check(command: str) -> None:
    if any(c in _FORBIDDEN_CHARS for c in command):
        raise MutatingProbeError(f"shell metacharacter in probe: {command!r}")
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        raise MutatingProbeError(f"unparseable probe {command!r}: {exc}") from exc
    if not argv:
        raise MutatingProbeError("empty probe")
    matcher = ALLOWED_PROBES.get(argv[0])
    if matcher is None or not matcher(argv):
        raise MutatingProbeError(f"probe not on allowlist: {command!r}")


def probe_ok(command: str, sudo: bool = False) -> bool:
    _check(command)
    return _delegate().ok(command, sudo=sudo)


def probe_capture(
    command: str, sudo: bool = False, secret: bool = False
) -> tuple[int, str]:
    """Run an allowlisted probe; `secret=True` registers the output for redaction."""
    _check(command)
    code, output = _delegate().capture(command, sudo=sudo)
    if secret:
        common.register_secret(output.strip())
    return code, output
