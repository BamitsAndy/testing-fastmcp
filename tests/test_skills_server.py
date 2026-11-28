"""Skills server (Stage 06): static and dynamic skills, failure modes, reload."""

import json
import logging
from pathlib import Path

import pytest
from fastmcp import Client, FastMCP
from fastmcp.skills import SkillsClientExtension
from fastmcp.skills.provider import SkillsDirectoryProvider

from oc_fastmcp.lib.paths import find_repo_root
from oc_fastmcp.servers.skills_server import SKILLS_DIR, build_skills_server, mcp

SKILL_MD = "skill://csv-analysis/SKILL.md"


def write_skill(root: Path, folder: str, name: str | None = None, description: str = "Does X."):
    """Write a minimal skill folder; ``name`` defaults to the folder name."""
    path = root / folder
    path.mkdir(parents=True, exist_ok=True)
    (path / "SKILL.md").write_text(
        f"---\nname: {name or folder}\ndescription: {description}\n---\n# {folder}\n",
        encoding="utf-8",
    )
    return path


def skills_client(server: FastMCP) -> Client:
    return Client(server, extensions=[SkillsClientExtension()])


async def test_list_skills():
    async with skills_client(mcp) as client:
        skills = {str(s.uri): s for s in await client.list_skills()}
    assert set(skills) == {SKILL_MD, "skill://csv-datasets/SKILL.md"}
    files = {str(r.uri) for r in skills[SKILL_MD].resources}
    assert files == {SKILL_MD, "skill://csv-analysis/filters.md"}


async def test_read_skill_md_resource():
    """Acceptance: a plain Client(mcp) reads the SKILL.md resource."""
    async with Client(mcp) as client:
        contents = await client.read_resource(SKILL_MD)
    text = contents[0].text
    assert text.startswith("---\nname: csv-analysis\n")
    assert "profile_dataset" in text


@pytest.mark.parametrize("extension", [True, False], ids=["skills-extension", "manifest-fallback"])
async def test_read_skill_whole(extension):
    client = skills_client(mcp) if extension else Client(mcp)
    async with client:
        skill = await client.read_skill(SKILL_MD)
    assert skill.name == "csv-analysis"
    assert sorted(skill.files) == ["SKILL.md", "filters.md"]
    assert skill.files["SKILL.md"] == (SKILLS_DIR / "csv-analysis" / "SKILL.md").read_bytes()


async def test_dynamic_dataset_skill_follows_data_dir(csv_data):
    async with skills_client(mcp) as client:
        skill = await client.read_skill("skill://csv-datasets/SKILL.md")
    text = skill.files["SKILL.md"].decode()
    assert "| staff | 5 |" in text
    assert "salary (int)" in text
    assert "people" not in text  # only the fixture's data folder
    schemas = json.loads(skill.files["schemas.json"])
    assert [s["name"] for s in schemas] == ["staff"]

    (csv_data / "extra.csv").write_text("a,b\n1,x\n", encoding="utf-8")
    async with Client(mcp) as client:  # next request sees the new dataset
        contents = await client.read_resource("skill://csv-datasets/SKILL.md")
    assert "| extra | 1 |" in contents[0].text


@pytest.mark.parametrize(
    ("folder", "name", "description"),
    [("bad-name", "other-name", "Does X."), ("no-desc", None, "")],
    ids=["name-mismatch", "missing-description"],
)
def test_invalid_skill_folder_fails_fast(tmp_path, folder, name, description):
    """Acceptance: an invalid folder raises at construction, naming the fix."""
    write_skill(tmp_path, "good")
    write_skill(tmp_path, folder, name, description)
    with pytest.raises(ValueError, match="Fix:"):
        build_skills_server(tmp_path)


def test_missing_root_raises(tmp_path):
    missing = tmp_path / "nope"
    # The raw provider serves nothing, silently. That's why build_skills_server checks.
    assert dict(SkillsDirectoryProvider(missing)._static) == {}
    with pytest.raises(FileNotFoundError, match="not a directory"):
        build_skills_server(missing)


async def test_reload_picks_up_edits_and_survives_breakage(tmp_path, caplog):
    write_skill(tmp_path, "first")
    server = build_skills_server(tmp_path, reload=True, dynamic=False)

    async def names() -> set[str]:
        async with skills_client(server) as client:
            return {s.frontmatter.name for s in await client.list_skills()}

    assert await names() == {"first"}
    write_skill(tmp_path, "second")
    assert await names() == {"first", "second"}
    write_skill(tmp_path, "broken", name="wrong")
    with caplog.at_level(logging.ERROR):
        assert await names() == {"first", "second"}  # last good scan keeps serving
    assert "Keeping the last valid skills" in caplog.text


def test_project_claude_skills_are_valid():
    """Stage 06 S9 re-publishes .claude/skills/; keep those folders valid Agent Skills."""
    provider = SkillsDirectoryProvider(find_repo_root() / ".claude" / "skills")
    assert {"fastmcp-server", "fastmcp-client-cli"} <= set(provider._static)
