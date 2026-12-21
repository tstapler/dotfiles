"""Tests for failure-output summarising in common.py.

Run directly: uv run test_diagnostics.py
"""

from common import summarize_output

_BREW_FAILURE = "\n".join(
    ["Using ansible"] * 30
    + [
        "Warning: Formulae dependency graph sorting found a circular dependency:",
        "Installing tstapler/tap/kibitzer has failed!",
        "Error: Could not symlink bin/kibitzer",
        "Target /home/linuxbrew/.linuxbrew/bin/kibitzer",
        "already exists. You may want to remove it:",
        "Installing tstapler/tap/kibitzer has failed!",
        "`brew bundle` failed! 2 Brewfile dependencies failed to install",
    ]
)


def test_short_output_is_returned_unchanged() -> None:
    assert summarize_output("one\ntwo\n") == "one\ntwo"


def test_long_output_surfaces_the_root_cause_and_saves_full_log() -> None:
    summary = summarize_output(_BREW_FAILURE, step="brew bundle")

    assert "Error: Could not symlink bin/kibitzer" in summary
    assert "already exists" in summary
    assert summary.count("Installing tstapler/tap/kibitzer has failed!") == 1
    assert "Using ansible" not in summary
    log_line = summary.splitlines()[-1]
    assert log_line.startswith("full output (")
    with open(log_line.split(": ", 1)[1]) as f:
        assert f.read() == _BREW_FAILURE


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
