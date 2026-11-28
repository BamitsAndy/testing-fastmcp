"""Tests for the docs fetch script with git stubbed out (no network)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from oc_fastmcp.scripts import fetch_docs

FIXTURE = Path(__file__).parent / "fixtures" / "docs_tree"


class FakeGit:
    """Records git calls; 'clones' by copying the fixture tree."""

    def __init__(self, tag_exists: bool = True):
        self.calls: list[list[str]] = []
        self.tag_exists = tag_exists

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        out = ""
        if cmd[:2] == ["git", "ls-remote"]:
            out = "f7d9a20\trefs/tags/v4.2.6\n" if self.tag_exists else ""
        elif "clone" in cmd:
            shutil.copytree(FIXTURE / "docs", Path(cmd[-1]) / "docs")
            shutil.copytree(FIXTURE / "examples", Path(cmd[-1]) / "examples")
        elif "rev-parse" in cmd:
            out = "f7d9a20deadbeef\n"
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")


def test_commands_use_tag_and_non_cone_patterns(tmp_path):
    clone, sparse = fetch_docs.clone_commands("4.2.6", tmp_path)
    assert clone[clone.index("--branch") + 1] == "v4.2.6"
    assert {"--depth", "--filter=blob:none", "--sparse"} <= set(clone)
    assert sparse[-4:] == ["--no-cone", "/docs/**/*.mdx", "/docs/docs.json", "/examples/**"]
    assert fetch_docs.tag_check_command("v4.2.6")[-1] == "refs/tags/v4.2.6"


def test_fetch_writes_manifest_and_renames(tmp_path):
    git = FakeGit()
    target = fetch_docs.fetch("4.2.6", repo_root=tmp_path, run=git)
    assert target == tmp_path / ".cache" / "fastmcp-docs" / "v4.2.6"
    assert not target.with_name("v4.2.6.tmp").exists()
    manifest = json.loads((target / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "4.2.6"
    assert manifest["tag"] == "v4.2.6"
    assert manifest["commit"] == "f7d9a20deadbeef"
    assert manifest["pages"] == 5 and manifest["examples"] == 1
    assert manifest["sections"]["python-sdk"] == 1


def test_fetch_skips_existing_unless_forced(tmp_path):
    fetch_docs.fetch("4.2.6", repo_root=tmp_path, run=FakeGit())
    again = FakeGit()
    fetch_docs.fetch("4.2.6", repo_root=tmp_path, run=again)
    assert again.calls == []
    forced = FakeGit()
    fetch_docs.fetch("4.2.6", repo_root=tmp_path, run=forced, force=True)
    assert any("clone" in c for c in forced.calls)


def test_missing_tag_exits(tmp_path):
    with pytest.raises(SystemExit, match="v0.0.0 not found"):
        fetch_docs.fetch("0.0.0", repo_root=tmp_path, run=FakeGit(tag_exists=False))
