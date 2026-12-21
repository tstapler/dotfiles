"""Tests for the Brewfile linter and the brew link-conflict preflight.

Run directly: uv run test_brewfile_lint.py
"""

import tempfile
from pathlib import Path

from brewfile_lint import lint_text
from deploys.homebrew import find_link_conflicts


def _messages(text: str, *, linux: bool = False) -> list[str]:
    findings = lint_text(text, linux=linux)
    return [f"{f.severity}:{f.line}:{f.message}" for f in findings]


def test_tap_spellings_and_bare_name_count_as_duplicates() -> None:
    text = (
        'tap "tstapler/homebrew-tap"\n'
        'brew "tstapler/homebrew-tap/kibitzer"\n'
        'brew "tstapler/tap/kibitzer"\n'
        'brew "kibitzer"\n'
    )

    msgs = _messages(text)

    assert len(msgs) == 2
    assert all(m.startswith("error:") and "duplicate brew" in m for m in msgs)
    assert "first at line 2" in msgs[0]


def test_same_name_different_kinds_is_not_a_duplicate() -> None:
    assert _messages('brew "docker"\ncask "docker"\n') == []


def test_comments_continuations_and_blank_lines_are_ignored() -> None:
    text = (
        "# header\n\n"
        'brew "foo", args: ["a",\n'
        '    "b"]  # trailing\n'
        'brew "bar" # note with # hash\n'
    )

    assert _messages(text) == []


def test_unparseable_and_unknown_directives_are_errors() -> None:
    msgs = _messages('brew foo\nbogus "x"\n')

    assert any("cannot parse" in m for m in msgs)
    assert any("unknown directive 'bogus'" in m for m in msgs)


def test_untapped_qualified_formula_warns() -> None:
    msgs = _messages('brew "acme/tools/thing"\n')

    assert msgs and msgs[0].startswith("warning:") and "acme/tools" in msgs[0]


def test_linux_gui_cask_warns_but_cli_cask_does_not() -> None:
    assert _messages('cask "1password-cli"\n', linux=True) == []
    assert "GUI casks" in _messages('cask "slack"\n', linux=True)[0]


def test_real_brewfiles_have_no_errors() -> None:
    root = Path(__file__).parent.parent
    for name in ("Brewfile", "Brewfile.linux"):
        findings = lint_text(
            (root / name).read_text(), name, linux=name.endswith(".linux")
        )
        assert [f for f in findings if f.severity == "error"] == []


def test_link_conflict_detects_foreign_symlink_over_keg_binary() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp)
        (prefix / "Cellar/kibitzer/0.1.30/bin").mkdir(parents=True)
        (prefix / "Cellar/kibitzer/0.1.30/bin/kibitzer").write_text("")
        (prefix / "bin").mkdir()
        cargo = prefix / "cargo-kibitzer"
        cargo.write_text("")
        (prefix / "bin/kibitzer").symlink_to(cargo)

        problems = find_link_conflicts(prefix, ["tstapler/homebrew-tap/kibitzer"])

    assert len(problems) == 1
    assert "brew link --overwrite kibitzer" in problems[0]


def test_link_into_cellar_is_not_a_conflict() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp)
        exe = prefix / "Cellar/jq/1.7/bin/jq"
        exe.parent.mkdir(parents=True)
        exe.write_text("")
        (prefix / "bin").mkdir()
        (prefix / "bin/jq").symlink_to(exe)

        assert find_link_conflicts(prefix, ["jq"]) == []


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
