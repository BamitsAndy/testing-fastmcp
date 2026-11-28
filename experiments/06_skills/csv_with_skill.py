"""Stage 06 S9b: one server with the CSV tools and their matching skill, readable by tools-only hosts.

uv run fastmcp list experiments/06_skills/csv_with_skill.py --skills
uv run python experiments/06_skills/csv_with_skill.py --check

- csv_server mounted with no namespace: the same tool names as csv_server.
- The csv-analysis skill (and csv-datasets) from the skills server, also mounted.
- ResourcesAsTools adds list_resources / read_resource tools, so a host that never shows MCP
  resources to the model can still read skill://csv-analysis/SKILL.md through a tool call.
"""

import asyncio
import json
import sys

from fastmcp import Client, FastMCP
from fastmcp.server.transforms import ResourcesAsTools
from fastmcp.skills import SkillsClientExtension

from oc_fastmcp.servers.csv_server import mcp as csv_mcp
from oc_fastmcp.servers.skills_server import mcp as skills_mcp

mcp = FastMCP(
    "csv-with-skill",
    instructions=(
        "CSV tools. Before using them, read skill://csv-analysis/SKILL.md (via read_resource "
        "if your host has no resource support)."
    ),
)
mcp.mount(csv_mcp)
mcp.mount(skills_mcp)
mcp.add_transform(ResourcesAsTools(mcp))


async def check() -> None:
    async with Client(mcp, extensions=[SkillsClientExtension()]) as client:
        tools = [t.name for t in await client.list_tools()]
        print(f"{len(tools)} tools, incl. resource tools: {[t for t in tools if 'resource' in t]}")
        print(f"skills: {[str(s.uri) for s in await client.list_skills()]}")
        listed = (await client.call_tool("list_resources", {})).data
        print(f"list_resources tool -> {json.dumps(listed)[:160]}...")
        read = await client.call_tool("read_resource", {"uri": "skill://csv-analysis/SKILL.md"})
        print(f"read_resource tool -> {str(read.data)[:120]!r}...")


if __name__ == "__main__":
    if "--check" in sys.argv:
        asyncio.run(check())
    else:
        mcp.run()
