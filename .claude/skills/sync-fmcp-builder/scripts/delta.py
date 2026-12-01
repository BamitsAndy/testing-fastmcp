"""List what changed in oc_fastmcp since the last sync, grouped by the source map.

Run from anywhere: uv run python .claude/skills/sync-fmcp-builder/scripts/delta.py [--since SHA]
                   [--inventory] [--json]

Reads ``sync-state.toml`` (``source_path``, ``target_path``, ``last_source_commit``) and
``source-map.md`` (tables ``## Code``, ``## Tests``, ``## Knowledge sources``, ``## Excluded``; the
first column holds backticked paths or globs, ``*`` matches ``/`` too, the most specific pattern
wins). Changed files (``git diff --name-status <last>..HEAD``) are grouped as **mapped code**,
**knowledge sources**, **excluded** and **unmapped**. ``--inventory`` classifies every tracked file
instead (the map must leave nothing unmapped).

It refuses to run while a file that isn't excluded has uncommitted changes. This skill's own folder
and the build plan are left out of both the delta and the dirty check. It also warns about concept
ids in the map that don't exist in fmcp-builder's ``knowledge/``.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
SELF = (".claude/skills/sync-fmcp-builder/*", "docs/plans/fmcp_builder_plan.md")
SECTIONS = {
    "## Code": "mapped code",
    "## Tests": "mapped code",
    "## Knowledge sources": "knowledge sources",
    "## Excluded": "excluded",
}
GROUPS = ["mapped code", "knowledge sources", "excluded", "unmapped"]
TICKS = re.compile(r"`([^`]+)`")
CONCEPT = re.compile(r"`([a-z0-9-]+)/([a-z0-9*-]+)`")


@dataclass
class Rule:
    pattern: str
    group: str
    target: str

    @property
    def specificity(self) -> tuple[int, int]:
        """Fewer wildcards first, then longer patterns."""
        return (sum(self.pattern.count(c) for c in "*?["), -len(self.pattern))


@dataclass
class Change:
    status: str
    path: str
    group: str
    target: str
    old_path: str | None = None


def load_rules(map_file: Path) -> list[Rule]:
    rules, group = [], None
    for line in map_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            group = SECTIONS.get(line.strip())
            continue
        if group is None or not line.startswith("|") or set(line) <= set("|- "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells[0] in ("Source", ""):
            continue
        target = cells[1] if len(cells) > 1 else ""
        for pattern in TICKS.findall(cells[0]):
            rules.append(Rule(pattern, group, target))
    return rules


def classify(path: str, rules: list[Rule]) -> tuple[str, str]:
    matches = [r for r in rules if fnmatch.fnmatchcase(path, r.pattern)]
    if not matches:
        return "unmapped", ""
    best = min(matches, key=lambda r: r.specificity)
    return best.group, best.target


def is_self(path: str) -> bool:
    return any(fnmatch.fnmatchcase(path, p) for p in SELF)


def git(repo: Path, *args: str) -> str:
    run = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if run.returncode:
        raise SystemExit(f"git {' '.join(args)} failed: {run.stderr.strip()}")
    return run.stdout


def dirty_files(repo: Path, rules: list[Rule]) -> list[str]:
    out = []
    for line in git(repo, "status", "--porcelain=v1", "--untracked-files=all").splitlines():
        path = line[3:].split(" -> ")[-1].strip('"')
        if not is_self(path) and classify(path, rules)[0] != "excluded":
            out.append(path)
    return out


def changes_since(repo: Path, since: str, rules: list[Rule]) -> list[Change]:
    changes = []
    for line in git(repo, "diff", "--name-status", "-M", f"{since}..HEAD").splitlines():
        parts = line.split("\t")
        status, paths = parts[0], parts[1:]
        path, old = paths[-1], (paths[0] if len(paths) > 1 else None)
        if is_self(path):
            continue
        group, target = classify(path, rules)
        changes.append(Change(status[0], path, group, target, old))
    return changes


def inventory(repo: Path, rules: list[Rule]) -> list[Change]:
    files = git(repo, "ls-files").splitlines()
    return [Change("T", p, *classify(p, rules)) for p in files if not is_self(p)]


def missing_concepts(map_file: Path, knowledge: Path) -> list[str]:
    """Concept ids (or topic/* globs) named in the map that don't exist in the bundle."""
    if not knowledge.is_dir():
        return [f"(no knowledge bundle at {knowledge})"]
    topics = {p.name for p in knowledge.iterdir() if p.is_dir()}
    missing = set()
    for topic, slug in CONCEPT.findall(map_file.read_text(encoding="utf-8")):
        if topic not in topics:
            continue
        if slug == "*" or (knowledge / topic / f"{slug}.md").is_file():
            continue
        missing.add(f"{topic}/{slug}")
    return sorted(missing)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", help="commit to diff from (default: last_source_commit)")
    parser.add_argument("--inventory", action="store_true", help="classify every tracked file")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    state = tomllib.loads((SKILL_DIR / "sync-state.toml").read_text(encoding="utf-8"))
    repo = Path(state["source_path"])
    map_file = SKILL_DIR / "source-map.md"
    rules = load_rules(map_file)

    dirty = dirty_files(repo, rules)
    if dirty and not args.inventory:
        print("Commit or stash these first (not excluded by the source map):", file=sys.stderr)
        print("\n".join(f"  {p}" for p in dirty), file=sys.stderr)
        return 2

    since = args.since or state["last_source_commit"]
    head = git(repo, "rev-parse", "HEAD").strip()
    changes = inventory(repo, rules) if args.inventory else changes_since(repo, since, rules)
    missing = missing_concepts(map_file, Path(state["target_path"]) / "knowledge")
    counts = {g: sum(c.group == g for c in changes) for g in GROUPS}

    if args.json:
        payload = {"since": since, "head": head, "counts": counts, "missing_concepts": missing}
        payload["changes"] = [asdict(c) for c in changes]
        print(json.dumps(payload, indent=2))
        return 0
    scope = "every tracked file" if args.inventory else f"{since[:10]}..{head[:10]}"
    print(f"oc_fastmcp delta: {scope}")
    for group in GROUPS:
        members = [c for c in changes if c.group == group]
        print(f"\n## {group} ({len(members)})")
        for c in members:
            moved = f" (from {c.old_path})" if c.old_path else ""
            arrow = f"  ->  {c.target}" if c.target and group != "excluded" else ""
            print(f"  {c.status} {c.path}{moved}{arrow}")
    print("\nSummary: " + ", ".join(f"{g}: {n}" for g, n in counts.items()))
    print(f"HEAD: {head}  (write it to sync-state.toml as last_source_commit after the sync)")
    if missing:
        print(
            "Warning: concept ids in source-map.md not found in fmcp-builder: " + ", ".join(missing)
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
