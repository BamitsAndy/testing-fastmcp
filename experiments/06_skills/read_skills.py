"""Stage 06 S4: list and read MCP-served skills from a client, optionally install them to a folder.

uv run python experiments/06_skills/read_skills.py                  # gateway over stdio
uv run python experiments/06_skills/read_skills.py --url http://127.0.0.1:8765/mcp
uv run python experiments/06_skills/read_skills.py --install <scratch dir>

It never writes into .claude/skills unless you pass that as --install.
"""

import argparse
import asyncio
import sys
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.skills import SkillsClientExtension


def target(url: str | None):
    if url:
        return url
    return StdioTransport(command=sys.executable, args=["-m", "oc_fastmcp.servers.gateway"])


async def main(url: str | None, install: Path | None) -> None:
    print("== Skills extension (skills/list, skills/get)")
    async with Client(target(url), extensions=[SkillsClientExtension()]) as client:
        print(f"protocol {client.protocol_version}")
        entries = await client.list_skills()
        for entry in entries:
            skill = await client.read_skill(entry.uri)
            files = ", ".join(f"{p} ({len(b)} B)" for p, b in sorted(skill.files.items()))
            print(f"- {entry.uri}\n  {skill.description}\n  files: {files}")
            if install:
                dest = install / skill.name
                skill.to_directory(dest, overwrite=True)
                print(f"  installed -> {dest}")

    print("\n== No extension (skill:// resources + _manifest fallback)")
    async with Client(target(url)) as client:
        resources = await client.list_skill_resources()
        for resource in resources:
            skill = await client.read_skill(str(resource.uri))
            print(f"- {resource.uri}: {skill.name}, {len(skill.files)} files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", help="HTTP server URL (default: spawn the gateway over stdio)")
    parser.add_argument("--install", type=Path, help="write each skill into this folder")
    args = parser.parse_args()
    asyncio.run(main(args.url, args.install))
