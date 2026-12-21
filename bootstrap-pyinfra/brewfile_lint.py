"""Static checks for Brewfiles, runnable standalone or imported by the deploy.

    uv run brewfile_lint.py [--online] ../Brewfile ../Brewfile.linux

Offline checks (always): unparseable lines, unknown directives, duplicate
formulae/casks/taps (counting `user/homebrew-tap/foo` and `user/tap/foo` and a
bare `foo` as the same package), formulae from taps with no `tap` line, and
non-allowlisted casks in Brewfile.linux. `--online` also asks brew whether each
name exists and whether it is deprecated or disabled.

Exit status is 1 if any error is found; warnings don't fail the run.
"""

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

KNOWN_KINDS = frozenset(
    (
        "tap",
        "brew",
        "cask",
        "mas",
        "whalebrew",
        "vscode",
        "go",
        "cargo",
        "krew",
        "npm",
        "uv",
        "flatpak",
    )
)
# Casks that are CLI-only and so safe on Linuxbrew; GUI casks don't work there.
LINUX_CLI_CASKS = frozenset({"1password-cli"})

_DIRECTIVE = re.compile(r'^(?P<kind>[a-z_]+)\s+"(?P<name>[^"]+)"(?P<rest>.*)$')


@dataclass(frozen=True)
class Entry:
    kind: str
    name: str
    line: int


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    severity: str  # "error" | "warning"
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.severity}: {self.message}"


def _strip_comment(line: str) -> str:
    # Quoted names never contain '#', so the first '#' outside quotes ends it.
    out, quoted = [], False
    for char in line:
        if char == '"':
            quoted = not quoted
        if char == "#" and not quoted:
            break
        out.append(char)
    return "".join(out).strip()


def parse_brewfile(
    text: str, path: str = "Brewfile"
) -> tuple[list[Entry], list[Finding]]:
    entries: list[Entry] = []
    findings: list[Finding] = []
    continuation = False
    for number, raw in enumerate(text.splitlines(), start=1):
        line = _strip_comment(raw)
        if not line:
            continue
        if continuation:  # arguments of the previous directive
            continuation = line.endswith(",")
            continue
        match = _DIRECTIVE.match(line)
        if not match:
            findings.append(
                Finding(path, number, "error", f"cannot parse: {raw.strip()!r}")
            )
            continue
        kind = match["kind"]
        if kind not in KNOWN_KINDS:
            findings.append(
                Finding(path, number, "error", f"unknown directive {kind!r}")
            )
            continue
        entries.append(Entry(kind, match["name"], number))
        continuation = line.endswith(",")
    return entries, findings


def _canonical(name: str) -> str:
    """`User/homebrew-Tap/foo` and `user/tap/foo` name the same tap."""
    parts = name.lower().split("/")
    if len(parts) >= 2 and parts[1].startswith("homebrew-"):
        parts[1] = parts[1][len("homebrew-") :]
    return "/".join(parts)


def _tap_of(name: str) -> str | None:
    parts = _canonical(name).split("/")
    return "/".join(parts[:2]) if len(parts) == 3 else None


def lint_text(
    text: str, path: str = "Brewfile", *, linux: bool = False
) -> list[Finding]:
    entries, findings = parse_brewfile(text, path)

    # Duplicate detection keys on the short package name so a bare and a
    # tap-qualified spelling of the same formula still collide.
    seen: dict[tuple[str, str], Entry] = {}
    for entry in entries:
        key = (entry.kind, _canonical(entry.name).rsplit("/", 1)[-1])
        if entry.kind == "tap":
            key = (entry.kind, _canonical(entry.name))
        first = seen.get(key)
        if first is None:
            seen[key] = entry
            continue
        findings.append(
            Finding(
                path,
                entry.line,
                "error",
                f"duplicate {entry.kind} {entry.name!r} (first at line {first.line}"
                + (f" as {first.name!r})" if first.name != entry.name else ")"),
            )
        )

    declared = {_canonical(e.name) for e in entries if e.kind == "tap"}
    for entry in entries:
        tap = _tap_of(entry.name) if entry.kind in {"brew", "cask"} else None
        if tap and tap not in declared:
            findings.append(
                Finding(
                    path,
                    entry.line,
                    "warning",
                    f"{entry.name!r} is from tap {tap!r} with no `tap` line",
                )
            )
        if linux and entry.kind == "cask" and entry.name not in LINUX_CLI_CASKS:
            findings.append(
                Finding(
                    path,
                    entry.line,
                    "warning",
                    f"cask {entry.name!r} on Linux: GUI casks don't work; "
                    "add to LINUX_CLI_CASKS in brewfile_lint.py if it is CLI-only",
                )
            )
    return sorted(findings, key=lambda f: f.line)


def lint_online(entries: list[Entry], path: str, brew: str = "brew") -> list[Finding]:
    """Ask brew whether each formula/cask exists and isn't deprecated/disabled."""
    findings: list[Finding] = []
    for kind, flag in (("brew", "--formula"), ("cask", "--cask")):
        for entry in (e for e in entries if e.kind == kind):
            result = subprocess.run(
                [brew, "info", "--json=v2", flag, entry.name],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                findings.append(
                    Finding(
                        path,
                        entry.line,
                        "error",
                        f"{kind} {entry.name!r} not found by brew",
                    )
                )
                continue
            info = json.loads(result.stdout)
            for item in info.get("formulae", []) + info.get("casks", []):
                if item.get("disabled"):
                    findings.append(
                        Finding(
                            path,
                            entry.line,
                            "error",
                            f"{entry.name!r} is disabled upstream",
                        )
                    )
                elif item.get("deprecated"):
                    findings.append(
                        Finding(
                            path,
                            entry.line,
                            "warning",
                            f"{entry.name!r} is deprecated upstream",
                        )
                    )
    return findings


def main(argv: list[str]) -> int:
    online = "--online" in argv
    paths = [Path(a) for a in argv if not a.startswith("--")]
    if not paths:
        print(__doc__, file=sys.stderr)
        return 2
    errors = 0
    for path in paths:
        text = path.read_text()
        findings = lint_text(text, str(path), linux=path.name.endswith(".linux"))
        if online:
            entries, _ = parse_brewfile(text, str(path))
            findings += lint_online(entries, str(path))
        for finding in findings:
            print(finding)
        errors += sum(f.severity == "error" for f in findings)
    print(f"brewfile-lint: {errors} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
