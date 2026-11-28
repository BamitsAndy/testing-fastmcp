"""Fetch version-matched FastMCP docs into .cache/ with a sparse, shallow git clone.

Run: uv run python -m oc_fastmcp.scripts.fetch_docs [VERSION] [--force]

VERSION defaults to the installed fastmcp. The result lands in
``.cache/fastmcp-docs/v<VERSION>/`` with a ``MANIFEST.json`` recording the commit.
Git is called through ``subprocess`` with argument lists, which also avoids Git Bash
(MSYS) rewriting patterns such as ``/docs/`` into Windows paths.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import fastmcp

from oc_fastmcp.lib.docs_index import default_docs_dir, load_pages

REPO_URL = "https://github.com/PrefectHQ/fastmcp"
SPARSE_PATTERNS = ["/docs/**/*.mdx", "/docs/docs.json", "/examples/**"]

Runner = Callable[..., subprocess.CompletedProcess]


def tag_for(version: str) -> str:
    return version if version.startswith("v") else f"v{version}"


def tag_check_command(version: str) -> list[str]:
    return ["git", "ls-remote", "--tags", REPO_URL, f"refs/tags/{tag_for(version)}"]


def clone_commands(version: str, dest: Path) -> list[list[str]]:
    clone = ["git", "-c", "advice.detachedHead=false", "clone", "--quiet", "--depth", "1"]
    clone += ["--branch", tag_for(version)]
    clone += ["--filter=blob:none", "--sparse", REPO_URL, str(dest)]
    sparse = ["git", "-C", str(dest), "sparse-checkout", "set", "--no-cone", *SPARSE_PATTERNS]
    return [clone, sparse]


def build_manifest(version: str, commit: str, root: Path) -> dict:
    counts = Counter(p.section for p in load_pages(root))
    examples = counts.pop("examples", 0)
    return {
        "version": version.removeprefix("v"),
        "tag": tag_for(version),
        "commit": commit,
        "repo": REPO_URL,
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "pages": sum(counts.values()),
        "examples": examples,
        "sections": dict(sorted(counts.items())),
    }


def _rmtree(path: Path) -> None:
    # Git pack files are read-only on Windows; clear the bit and retry.
    def onexc(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)

    shutil.rmtree(path, onexc=onexc)


def fetch(
    version: str,
    *,
    force: bool = False,
    repo_root: Path | None = None,
    run: Runner = subprocess.run,
) -> Path:
    """Clone the docs for ``version`` unless already present. Returns the docs root."""
    version = version.removeprefix("v")
    target = default_docs_dir(version, repo_root)
    if target.exists() and not force:
        print(f"Already fetched: {target} (use --force to refetch)")
        return target

    found = run(tag_check_command(version), check=True, capture_output=True, text=True)
    if not found.stdout.strip():
        raise SystemExit(f"Tag {tag_for(version)} not found in {REPO_URL}")

    tmp = target.with_name(target.name + ".tmp")
    if tmp.exists():
        _rmtree(tmp)
    tmp.parent.mkdir(parents=True, exist_ok=True)
    for command in clone_commands(version, tmp):
        run(command, check=True)
    head = run(
        ["git", "-C", str(tmp), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    )

    manifest = build_manifest(version, head.stdout.strip(), tmp)
    (tmp / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    if target.exists():
        _rmtree(target)
    tmp.rename(target)
    print(f"Fetched {manifest['pages']} pages + {manifest['examples']} examples into {target}")
    return target


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version", nargs="?", default=fastmcp.__version__)
    parser.add_argument("--force", action="store_true", help="refetch even if present")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    fetch(args.version, force=args.force)


if __name__ == "__main__":
    main()
