"""Tests for the probes allowlist.

Run directly: uv run test_probes.py
"""

import common
import probes
from probes import MutatingProbeError, probe_capture, probe_ok

_REJECTED = [
    "pacman -S osquery",
    "sh -c 'rm -rf x'",
    "bash -c 'id'",
    "python -c 'print(1)'",
    "docker exec c rm x",
    "op item create --title x",
    "sed -i s/a/b/ f",
    "systemctl --user daemon-reload",
    "pacman -Q; touch x",
    "cat a > b",
    "echo $(id)",
    "pacman -Q | grep x",
    "pacman -Q `id`",
    "pacman -Q\ntouch x",
    "osctrl-cli delete node",
    "osctrl-cli delete show",
    "",
]

_ACCEPTED = [
    "pacman -Q",
    "pacman -Qi osquery",
    "checkupdates",
    "arch-audit",
    "ldd /usr/bin/osqueryd",
    "systemctl is-active x",
    "systemctl --user show x",
    "systemctl status x",
    "op read op://v/i/f",
    "op whoami",
    "op item get foo",
    "docker compose ps",
    "osctrl-cli node list",
    "osctrl-cli --json show node",
    "stat /etc/hosts",
    "test -f /etc/hosts",
]


class _Fake:
    def __init__(self, output: str = "out") -> None:
        self.calls: list[str] = []
        self.output = output

    def delegate(self) -> probes.Delegate:
        def ok(command: str, **_kw: object) -> bool:
            self.calls.append(command)
            return True

        def capture(command: str, **_kw: object) -> tuple[int, str]:
            self.calls.append(command)
            return 0, self.output

        return probes.Delegate(ok, capture)


def _install(fake: _Fake) -> None:
    probes._delegate = fake.delegate


def test_probe_capture_should_delegate_when_argv_matches_allowlist() -> None:
    fake = _Fake()
    _install(fake)
    for command in _ACCEPTED:
        assert probe_capture(command) == (0, "out"), command
        assert probe_ok(command) is True, command
    assert fake.calls == [c for c in _ACCEPTED for _ in range(2)]


def test_probe_capture_should_raise_mutating_probe_error_for_sh_c_pipes_redirects_and_substitution() -> (
    None
):
    fake = _Fake()
    _install(fake)
    for command in _REJECTED:
        for fn in (probe_capture, probe_ok):
            try:
                fn(command)
            except MutatingProbeError:
                continue
            raise AssertionError(f"{fn.__name__} accepted {command!r}")
    assert fake.calls == []


def test_probe_capture_should_register_output_when_secret_true() -> None:
    _install(_Fake(output="hunter2-value\n"))
    common._secret_forms.clear()
    probe_capture("op read op://v/i/f", secret=True)
    assert common.redact("x hunter2-value y") == "x *** y"


def test_probe_capture_should_not_register_output_when_secret_false() -> None:
    _install(_Fake(output="plain-value"))
    common._secret_forms.clear()
    probe_capture("op read op://v/i/f")
    assert common.redact("plain-value") == "plain-value"


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
