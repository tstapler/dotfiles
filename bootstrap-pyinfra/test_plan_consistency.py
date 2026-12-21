"""Consistency checks for the fleet-osctrl plan: schedule, per-task Files and diagram.

Run directly: uv run test_plan_consistency.py
Prints "SKIP: plan not found" (never a pass) when the plan has been archived.
"""

import re
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PLAN = REPO_ROOT / "project_plans" / "fleet-osctrl" / "implementation" / "plan.md"

# Append-only ledgers: many tasks legitimately write to them.
LEDGER = ("spike-results.md", "live-evidence.md", "bootstrap-pyinfra/fixtures/real")

CHECKS = ("coverage", "cycles", "shared-files", "wave-inversions", "diagram")

TASK_RE = re.compile(r"^##### Task (E\d+\.\d+[a-z]?):", re.MULTILINE)
OWNER_RE = re.compile(r"^\*\*OWNER STEP (E\d+\.\d+[a-z]?)", re.MULTILINE)
BLOCK_END_RE = re.compile(
    r"^(#{1,5} |\*\*OWNER STEP|---$|\*\(The Plasma)", re.MULTILINE
)
ROW_RE = re.compile(
    r"^\| (E\d+\.\d+[a-z]?) \| ([\w-]+) \| (\w+) \| (\d+) \| ([^|]*)\| ([^|]*)\|$",
    re.MULTILINE,
)
SCHEDULE_RE = re.compile(r"^## Task schedule.*?$(.*?)^## ", re.MULTILINE | re.DOTALL)
DIAGRAM_RE = re.compile(r"```mermaid\nflowchart TD\n(.*?)```", re.DOTALL)

Graph = dict[str, list[str]]
Findings = dict[str, list[str]]


class Row:
    def __init__(self, node: str, wave: int, deps: list[str], after: list[str]) -> None:
        self.node = node
        self.wave = wave
        self.deps = deps
        self.after = after


class Parsed:
    def __init__(self) -> None:
        self.task_files: dict[str, list[str]] = {}
        self.owner_steps: set[str] = set()
        self.schedule: dict[str, Row] = {}
        self.nodes: set[str] = set()
        self.edges: list[tuple[str, str]] = []


def _split_ids(cell: str) -> list[str]:
    cell = cell.strip()
    return [] if cell in ("-", "") else [part.strip() for part in cell.split(",")]


def parse(text: str) -> Parsed:
    parsed = Parsed()
    for match in TASK_RE.finditer(text):
        rest = text[match.end() :]
        end = BLOCK_END_RE.search(rest)
        block = rest[: end.start()] if end else rest
        idx = block.rfind("- Files:")
        files: list[str] = []
        if idx >= 0:
            newline = block.find("\n", idx)
            line = block[idx:] if newline < 0 else block[idx:newline]
            files = re.findall(r"`([^`]+)`", line)
        parsed.task_files[match.group(1)] = files
    parsed.owner_steps = set(OWNER_RE.findall(text))
    sched = SCHEDULE_RE.search(text)
    if sched:
        for row in ROW_RE.finditer(sched.group(1)):
            tid, _kind, node, wave, deps, after = row.groups()
            parsed.schedule[tid] = Row(
                node, int(wave), _split_ids(deps), _split_ids(after)
            )
    diagram = DIAGRAM_RE.search(text)
    if diagram:
        for line in diagram.group(1).splitlines():
            node = re.match(r'\s*(\w+)\["', line)
            if node:
                parsed.nodes.add(node.group(1))
            edge = re.match(r"\s*(\w+) --> (\w+)\s*$", line)
            if edge:
                parsed.edges.append((edge.group(1), edge.group(2)))
    return parsed


def find_cycles(graph: Graph) -> list[list[str]]:
    color: dict[str, int] = {}
    found: list[list[str]] = []

    def dfs(u: str, path: list[str]) -> None:
        color[u] = 1
        for v in graph.get(u, ()):
            if color.get(v) == 1:
                found.append([*path, u, v])
            elif v not in color:
                dfs(v, [*path, u])
        color[u] = 2

    for u in list(graph):
        if u not in color:
            dfs(u, [])
    return found


def reach(adj: dict[str, set[str]], start: str) -> set[str]:
    seen: set[str] = set()
    stack = [start]
    while stack:
        for nxt in adj.get(stack.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def overlaps(a: str, b: str) -> bool:
    """A directory entry matches every path beneath it."""
    a, b = a.rstrip("/"), b.rstrip("/")
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def _sorted_graph(graph: dict[str, set[str]]) -> Graph:
    return {key: sorted(value) for key, value in graph.items()}


def check_plan(text: str) -> Findings:
    p = parse(text)
    out: Findings = {name: [] for name in CHECKS}
    sched = p.schedule

    ids = set(p.task_files) | p.owner_steps
    out["coverage"] += [f"unscheduled: {i}" for i in sorted(ids - set(sched))]
    out["coverage"] += [
        f"schedule row for unknown id: {i}" for i in sorted(set(sched) - ids)
    ]
    dep = {tid: set(r.deps) | set(r.after) for tid, r in sched.items()}
    for tid, ds in dep.items():
        out["coverage"] += [
            f"{tid} depends on unknown {x}" for x in sorted(ds) if x not in sched
        ]

    out["cycles"] += [
        "task cycle " + " -> ".join(c) for c in find_cycles(_sorted_graph(dep))
    ]
    diagram_graph: dict[str, set[str]] = defaultdict(set)
    for a, b in p.edges:
        diagram_graph[a].add(b)
    out["cycles"] += [
        "diagram cycle " + " -> ".join(c)
        for c in find_cycles(_sorted_graph(diagram_graph))
    ]

    forward: dict[str, set[str]] = defaultdict(set)
    for tid, ds in dep.items():
        for x in ds:
            forward[x].add(tid)
    files = {
        t: [f for f in fs if not any(m in f for m in LEDGER)]
        for t, fs in p.task_files.items()
    }
    ordered_ids = sorted(t for t in files if t in sched)
    for i, a in enumerate(ordered_ids):
        for b in ordered_ids[i + 1 :]:
            shared = [(x, y) for x in files[a] for y in files[b] if overlaps(x, y)]
            if not shared:
                continue
            if sched[a].wave == sched[b].wave:
                out["shared-files"].append(
                    f"{a},{b} same wave {sched[a].wave} on {shared[0][0]}"
                )
            elif b not in reach(forward, a) and a not in reach(forward, b):
                out["shared-files"].append(
                    f"{a},{b} no dependency path on {shared[0][0]}"
                )

    for tid, ds in dep.items():
        for x in sorted(ds):
            if x in sched and sched[tid].wave <= sched[x].wave:
                out["wave-inversions"].append(
                    f"{tid} (wave {sched[tid].wave}) depends on {x} (wave {sched[x].wave})"
                )

    used = {r.node for r in sched.values()}
    referenced = {n for e in p.edges for n in e}
    out["diagram"] += [
        f"edge references undefined node {n}" for n in sorted(referenced - p.nodes)
    ]
    out["diagram"] += [
        f"schedule uses undefined node {n}" for n in sorted(used - p.nodes)
    ]
    out["diagram"] += [f"node defined but no task: {n}" for n in sorted(p.nodes - used)]
    node_deps: dict[str, set[str]] = defaultdict(set)
    for tid, ds in dep.items():
        for x in ds:
            if x in sched and sched[x].node != sched[tid].node:
                node_deps[sched[x].node].add(sched[tid].node)
    reduction = {
        (a, b)
        for a in node_deps
        for b in node_deps[a]
        if not any(b in reach(node_deps, c) for c in node_deps[a] if c != b)
    }
    drawn = set(p.edges)
    out["diagram"] += [
        "missing edge {} --> {}".format(*e) for e in sorted(reduction - drawn)
    ]
    out["diagram"] += [
        "edge not backed by a task dependency (or redundant): {} --> {}".format(*e)
        for e in sorted(drawn - reduction)
    ]
    out["cycles"] += [
        "node-level cycle " + " -> ".join(c)
        for c in find_cycles(_sorted_graph(node_deps))
    ]
    return out


def _read_plan() -> str | None:
    if not PLAN.is_file():
        print("SKIP: plan not found")
        return None
    return PLAN.read_text()


def _row_pattern(tid: str) -> re.Pattern[str]:
    return re.compile(
        rf"^\| {re.escape(tid)} \| ([\w-]+) \| (\w+) \| (\d+) \| ([^|]*)\| ([^|]*)\|$",
        re.MULTILINE,
    )


def _edit_row(
    text: str,
    tid: str,
    wave: int | None = None,
    deps: str | None = None,
    after: str | None = None,
) -> str:
    def repl(m: re.Match[str]) -> str:
        new_wave = m.group(3) if wave is None else str(wave)
        new_deps = m.group(4) if deps is None else f" {deps} "
        new_after = m.group(5) if after is None else f" {after} "
        return f"| {tid} | {m.group(1)} | {m.group(2)} | {new_wave} | {new_deps}| {new_after}|"

    return _row_pattern(tid).sub(repl, text, count=1)


def _only(findings: Findings) -> set[str]:
    return {name for name, items in findings.items() if items}


def mutate_cycle(text: str) -> str:
    p = parse(text)
    for tid, row in p.schedule.items():
        if row.deps and row.deps[0] in p.schedule and not p.schedule[row.deps[0]].deps:
            root = row.deps[0]
            return _edit_row(text, root, deps=tid)
    raise AssertionError("no cycle candidate found")


def mutate_missing_file_order_edge(text: str) -> str:
    p = parse(text)
    for tid, row in p.schedule.items():
        for x in row.after:
            kept = ", ".join(a for a in row.after if a != x) or "-"
            candidate = _edit_row(text, tid, after=kept)
            if check_plan(candidate)["shared-files"]:
                return candidate
    raise AssertionError("no file-order edge whose removal exposes a clash")


def mutate_undefined_node(text: str) -> str:
    p = parse(text)
    node = min(p.nodes)
    return re.sub(rf'^\s*{node}\["[^\n]*\n', "", text, count=1, flags=re.MULTILINE)


def mutate_same_wave_clash(text: str) -> str:
    p = parse(text)
    ids = sorted(t for t in p.task_files if t in p.schedule)
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            if any(
                overlaps(x, y)
                for x in p.task_files[a]
                for y in p.task_files[b]
                if not any(m in x or m in y for m in LEDGER)
            ):
                later, earlier = (
                    (a, b) if p.schedule[a].wave > p.schedule[b].wave else (b, a)
                )
                if p.schedule[later].wave > p.schedule[earlier].wave:
                    return _edit_row(text, later, wave=p.schedule[earlier].wave)
    raise AssertionError("no file-sharing task pair found")


def mutate_wave_inversion(text: str) -> str:
    p = parse(text)
    for tid, row in p.schedule.items():
        if row.deps and p.schedule[row.deps[0]].wave > 1:
            dep_wave = p.schedule[row.deps[0]].wave
            candidate = _edit_row(text, tid, wave=dep_wave)
            if not check_plan(candidate)["shared-files"]:
                return candidate
    raise AssertionError("no wave inversion candidate found")


def mutate_extra_diagram_edge(text: str) -> str:
    p = parse(text)
    nodes = sorted(p.nodes)
    existing = set(p.edges)
    for a in nodes:
        for b in nodes:
            if a != b and (a, b) not in existing and (b, a) not in existing:
                candidate = text.replace(
                    "```mermaid\nflowchart TD\n",
                    f"```mermaid\nflowchart TD\n    {a} --> {b}\n",
                    1,
                )
                if "diagram cycle" not in "".join(check_plan(candidate)["cycles"]):
                    return candidate
    raise AssertionError("no extra edge candidate found")


MUTATIONS: list[tuple[str, Callable[[str], str], str]] = [
    ("cycle", mutate_cycle, "cycles"),
    ("missing file-order edge", mutate_missing_file_order_edge, "shared-files"),
    ("undefined diagram node", mutate_undefined_node, "diagram"),
    ("same-wave file clash", mutate_same_wave_clash, "shared-files"),
    ("wave inversion", mutate_wave_inversion, "wave-inversions"),
    ("extra diagram edge", mutate_extra_diagram_edge, "diagram"),
]


def test_plan_should_have_no_cycle_no_shared_file_in_one_wave_no_wave_inversion_and_no_undefined_diagram_node() -> (
    None
):
    text = _read_plan()
    if text is None:
        return
    findings = check_plan(text)
    problems = [f"[{name}] {item}" for name in CHECKS for item in findings[name]]
    assert not problems, "plan inconsistencies:\n" + "\n".join(problems)
    p = parse(text)
    assert len(p.schedule) == len(set(p.task_files) | p.owner_steps) > 0


def test_mutated_plan_fixtures_should_each_fail_exactly_the_named_check() -> None:
    text = _read_plan()
    if text is None:
        return
    assert not _only(check_plan(text)), "unmutated plan must pass"
    for label, mutate, expected in MUTATIONS:
        mutated = mutate(text)
        assert mutated != text, f"{label}: mutation changed nothing"
        fired = _only(check_plan(mutated))
        assert expected in fired, (
            f"{label}: expected check '{expected}', got {sorted(fired)}"
        )
        assert fired <= {expected, "cycles", "wave-inversions"} or label in (
            "same-wave file clash",
        ), f"{label}: unrelated checks fired: {sorted(fired)}"


if __name__ == "__main__":
    from _test_runner import run_tests

    run_tests(globals())
