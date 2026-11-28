"""Stage 06 S9a: re-publish the project's own Claude Code skills (.claude/skills/) over MCP.

uv run fastmcp list experiments/06_skills/republish_local.py --skills
uv run python experiments/06_skills/republish_local.py --check

Read-only: SkillsDirectoryProvider only serves files as resources and never writes. The folder
is snapshotted at startup (no reload), so edits need a restart.
"""

import asyncio
import sys

from fastmcp import Client, FastMCP
from fastmcp.skills import SkillsClientExtension
from fastmcp.skills.provider import SkillsDirectoryProvider

from oc_fastmcp.lib.paths import find_repo_root
from oc_fastmcp.servers.skills_server import SKILLS_DIR

LOCAL_SKILLS = find_repo_root() / ".claude" / "skills"

# Two roots: the project's Claude Code skills, then the served csv skills. On a duplicate path
# the first root wins.
mcp = FastMCP("local-skills", providers=[SkillsDirectoryProvider([LOCAL_SKILLS, SKILLS_DIR])])


async def check() -> None:
    async with Client(mcp, extensions=[SkillsClientExtension()]) as client:
        for entry in await client.list_skills():
            skill = await client.read_skill(entry.uri)
            print(f"{entry.uri}: {len(skill.files)} file(s), {skill.description[:70]}...")


if __name__ == "__main__":
    if "--check" in sys.argv:
        asyncio.run(check())
    else:
        mcp.run()
