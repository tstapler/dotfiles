"""Static scan: new deploys use `probes`, not raw `common.shell_capture`/`shell_ok`.

`pyinfra --dry` still runs facts, so a mutating shell fact breaks the dry-run
promise. Only the frozen `LEGACY_SHELL_USERS` may keep the raw helpers; the
list may shrink but never grow.

Run directly: uv run test_no_mutating_facts.py
"""

import ast
from pathlib import Path

DEPLOYS_DIR = Path(__file__).parent / "deploys"
FORBIDDEN_NAMES = frozenset({"shell_capture", "shell_ok"})

# Frozen baseline: deploys that used the raw helpers when the probes
# allowlist landed. Remove entries as they migrate; never add one.
LEGACY_SHELL_USERS = frozenset(
    {
        "ai_tools.py",
        "asdf.py",
        "claude.py",
        "claude_desktop.py",
        "dotfiles.py",
        "fbg.py",
        "fonts.py",
        "github.py",
        "homebrew.py",
        "llm_sync.py",
        "local_repo.py",
        "memory_optimizer.py",
        "nix.py",
        "overlays.py",
        "pi.py",
        "secrets.py",
        "ssh_bastion_client.py",
        "tymuxd.py",
        "zerobrew.py",
    }
)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
            ):
                ids.add(id(body[0].value))
    return ids


def scan_source(source: str, filename: str) -> list[str]:
    """Return `file:line: reason` for each raw-shell or `-Sy` use in `source`."""
    tree = ast.parse(source, filename=filename)
    docstrings = _docstring_nodes(tree)
    found: list[str] = []

    def add(node: ast.AST, reason: str) -> None:
        found.append(f"{filename}:{getattr(node, 'lineno', 0)}: {reason}")

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "common":
            for alias in node.names:
                if alias.name in FORBIDDEN_NAMES or alias.name == "*":
                    add(node, f"imports common.{alias.name}")
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_NAMES:
            add(node, f"attribute access .{node.attr}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            add(node, f"name {node.id}")
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "getattr" and node.args:
                arg = node.args[1] if len(node.args) > 1 else None
                if isinstance(arg, ast.Constant) and arg.value in FORBIDDEN_NAMES:
                    add(node, f"getattr form for {arg.value}")
                elif (
                    arg is not None
                    and not isinstance(arg, ast.Constant)
                    and isinstance(node.args[0], ast.Name)
                    and node.args[0].id == "common"
                ):
                    add(node, "dynamic getattr(common, ...)")
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
            and "-Sy" in node.value
        ):
            add(node, "-Sy string (partial upgrade on Arch)")
    return sorted(set(found), key=lambda s: int(s.split(":")[1]))


def _scan_deploys() -> dict[str, list[str]]:
    return {
        path.name: scan_source(path.read_text(), path.name)
        for path in sorted(DEPLOYS_DIR.glob("*.py"))
    }


def test_new_deploys_should_import_only_probes_and_legacy_list_should_only_shrink() -> (
    None
):
    results = _scan_deploys()
    new_offenders = {
        name: hits
        for name, hits in results.items()
        if hits and name not in LEGACY_SHELL_USERS
    }
    assert not new_offenders, f"use probes instead of raw shell facts: {new_offenders}"
    stale = sorted(n for n in LEGACY_SHELL_USERS if not results.get(n))
    assert not stale, f"stale LEGACY_SHELL_USERS entries (remove them): {stale}"


def test_legacy_baseline_should_have_nineteen_entries() -> None:
    assert len(LEGACY_SHELL_USERS) == 19


def test_scan_should_fail_on_new_deploy_using_shell_capture_directly() -> None:
    hits = scan_source(
        "from common import shell_capture\n\nshell_capture('id')\n", "new_deploy.py"
    )
    assert any("new_deploy.py:1:" in h and "shell_capture" in h for h in hits), hits


def test_scan_should_flag_attribute_getattr_and_sy_forms() -> None:
    source = (
        "import common\n"
        "common.shell_ok('x')\n"
        "getattr(common, 'shell_capture')\n"
        "getattr(common, name)\n"
        "cmd = 'pacman -Sy foo'\n"
    )
    hits = scan_source(source, "x.py")
    for expected in ("x.py:2:", "x.py:3:", "x.py:4:", "x.py:5:"):
        assert any(h.startswith(expected) for h in hits), (expected, hits)


def test_scan_should_ignore_sy_in_docstrings_and_probe_imports() -> None:
    source = '"""Never `pacman -Sy`."""\nfrom probes import probe_ok\nprobe_ok("pacman -Q x")\n'
    assert scan_source(source, "ok.py") == []


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
