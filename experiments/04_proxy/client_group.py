"""Stage 04 S8: one ClientGroup routing to hello, csv and the skills server on separate stdio
connections (no proxy server in between).

uv run python experiments/04_proxy/client_group.py
"""

import asyncio
import sys

from fastmcp import ClientGroup

CONFIG = {
    "mcpServers": {
        name: {"command": sys.executable, "args": ["-m", f"oc_fastmcp.servers.{module}"]}
        for name, module in [("hello", "hello"), ("csv", "csv_server"), ("skills", "skills_server")]
    }
}


async def main() -> None:
    group = ClientGroup.from_config(CONFIG)
    async with group:
        print(f"protocols: {group.protocol_versions}")
        tools = [t.name for t in await group.list_tools()]
        print(f"{len(tools)} tools: {', '.join(tools)}")
        print(f"hello_add(2, 3) -> {(await group.call_tool('hello_add', {'a': 2, 'b': 3})).data}")
        print(
            f"csv_count(people) -> {(await group.call_tool('csv_count', {'dataset': 'people'})).data}"
        )
        route = await group.resolve_tool("csv_count")
        print(
            f"csv_count routes to server {route.server_name!r}, upstream tool {route.upstream_name!r}"
        )

        # Resources and prompts aren't routed: use the member client.
        datasets = await group.clients["csv"].read_resource("csv://datasets")
        print(f"csv://datasets via group.clients['csv']: {datasets[0].text[:60]}...")

        # from_config clients don't declare the Skills extension, so list_skills skips them.
        print(f"list_skills (no extension declared): {await group.list_skills()}")
        skill = await group.read_skill("skills", "skill://csv-analysis/SKILL.md")
        print(f"read_skill('skills', ...) -> {skill.name}, files {sorted(skill.files)}")

        try:
            await group.call_tool("nope", {})
        except KeyError as exc:
            print(f"unknown tool -> KeyError: {exc}")


if __name__ == "__main__":
    asyncio.run(main())
