"""
Baseline guard for main.py's ordered `run_step(...)` list (fleet-osctrl E2.0a).

The golden is derived statically with `ast`: `pyinfra --dry` still executes
root facts on this machine, so it must not be run to capture it.

Run directly: uv run test_main_baseline.py
"""

import ast
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
MAIN = HERE / "main.py"
GOLDEN = HERE / "golden" / "main-steps.txt"
GOLDEN_DRY = HERE / "golden" / "main-all.dry.txt"

# step name -> reason it is intentionally not in the golden (added by Epic E2+)
GOLDEN_ADDITIONS: dict[str, str] = {}


def extract_step_names(source: str) -> list[str]:
    """Names passed to `run_step(...)`, in source order, including conditional ones."""
    calls = [
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "run_step"
        and node.args
        and isinstance(node.args[0], ast.Name)
    ]
    calls.sort(key=lambda c: (c.lineno, c.col_offset))
    return [c.args[0].id for c in calls if isinstance(c.args[0], ast.Name)]


def read_golden() -> list[str]:
    return [line.strip() for line in GOLDEN.read_text().splitlines() if line.strip()]


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=HERE, capture_output=True, text=True, check=True
    ).stdout.strip()


def test_main_step_names_should_equal_golden_in_order_and_tier_allows_all_for_every_step() -> (
    None
):
    actual = [
        n for n in extract_step_names(MAIN.read_text()) if n not in GOLDEN_ADDITIONS
    ]
    golden = read_golden()

    assert actual == golden, f"main.py steps drifted from golden:\n{actual}\n{golden}"
    assert len(set(golden)) == len(golden)

    if (HERE / "fleet" / "tiers.py").exists():
        from fleet.tiers import tier_allows

        for name in extract_step_names(MAIN.read_text()):
            assert tier_allows(name, "all"), f"tier 'all' must allow step {name}"
    else:
        print("note: fleet/tiers.py absent (Task E2.2a); tier_allows check skipped")


def test_golden_files_should_exist_and_be_committed_before_any_e2_edit() -> None:
    assert GOLDEN.exists(), "golden/main-steps.txt missing"
    if not GOLDEN_DRY.exists():
        print("note: golden/main-all.dry.txt absent (OWNER STEP E2.0b pending)")

    added = _git(
        "log", "--diff-filter=A", "--format=%H", "--", str(GOLDEN)
    ).splitlines()
    if not added:
        print("SKIP: golden/main-steps.txt not yet committed")
        return
    golden_commit = added[-1]

    try:
        base = _git("merge-base", "HEAD", "master")
    except subprocess.CalledProcessError:
        print("SKIP: no master merge-base (squashed or shallow history)")
        return
    if base == _git("rev-parse", "HEAD"):
        print("SKIP: HEAD is on master; no branch range to check")
        return

    touching = _git(
        "log",
        "--format=%H",
        f"{base}..HEAD",
        "--",
        str(MAIN),
        str(HERE / "inventory.py"),
    ).splitlines()
    for sha in touching:
        ok = subprocess.run(
            ["git", "merge-base", "--is-ancestor", golden_commit, sha],
            cwd=HERE,
            check=False,
        ).returncode
        assert ok == 0, f"{sha} edits main.py/inventory.py before the golden commit"


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
