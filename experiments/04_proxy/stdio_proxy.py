"""Stage 04 S5: proxy stdio servers with create_proxy and record what passes through.

uv run python experiments/04_proxy/stdio_proxy.py

1. csv_server over stdio: tools, resources, templates, prompts, call parity, progress, logs.
2. The skills server over stdio: skills/list without and with skills=True.
3. upstream_lab.py over stdio: elicitation (modern vs legacy era), then the upstream dies.
"""

import asyncio
import sys
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.server import create_proxy
from fastmcp.skills import SkillsClientExtension

from oc_fastmcp.servers.csv_server import mcp as csv_mcp

HERE = Path(__file__).parent


def stdio_module(module: str) -> StdioTransport:
    return StdioTransport(command=sys.executable, args=["-m", module])


async def inventory(client: Client) -> str:
    tools = await client.list_tools()
    resources = await client.list_resources()
    templates = await client.list_resource_templates()
    prompts = await client.list_prompts()
    return (
        f"{len(tools)} tools, {len(resources)} resources, {len(templates)} templates, "
        f"{len(prompts)} prompts"
    )


async def csv_section() -> None:
    print("== 1. csv_server over stdio, proxied")
    progress, logs = [], []

    async def on_progress(value, total, message):
        progress.append(value)

    async def on_log(message):
        logs.append(message.data["msg"])

    proxy = create_proxy(stdio_module("oc_fastmcp.servers.csv_server"))
    async with (
        Client(proxy, progress_handler=on_progress, log_handler=on_log) as via,
        Client(csv_mcp) as direct,
    ):
        print(f"direct: {await inventory(direct)}")
        print(f"proxy:  {await inventory(via)}")
        for tool, args in [("count", {"dataset": "people"}), ("describe", {"dataset": "sales"})]:
            same = (await via.call_tool(tool, args)).data == (
                await direct.call_tool(tool, args)
            ).data
            print(f"{tool}: same result.data = {same}")
        schema = await via.read_resource("csv://people/schema")
        print(f"template read via proxy: {len(schema[0].text)} chars")
        prompt = await via.get_prompt("analyse_dataset", {"dataset": "people", "question": "?"})
        print(f"prompt via proxy: {len(prompt.messages)} message(s)")
        await via.call_tool("profile_dataset", {"dataset": "people"})
        print(f"progress events: {len(progress)}, logs: {logs}")


async def skills_section() -> None:
    print("\n== 2. skills server over stdio, proxied")
    for skills in (False, True):
        proxy = create_proxy(stdio_module("oc_fastmcp.servers.skills_server"), skills=skills)
        async with Client(proxy, extensions=[SkillsClientExtension()]) as client:
            files = len(await client.list_skill_resources())
            try:
                listed = [str(s.uri) for s in await client.list_skills()]
            except Exception as exc:  # noqa: BLE001 - the lab records whatever happens
                listed = f"{type(exc).__name__}: {exc}"
            print(f"skills={skills}: {files} skill resources; skills/list -> {listed}")


async def elicit_and_die_section() -> None:
    print("\n== 3. upstream_lab over stdio: elicitation, then a crash")
    upstream = StdioTransport(command=sys.executable, args=[str(HERE / "upstream_lab.py")])

    async def on_elicit(message, response_type, params, context):
        return "Ana"

    for mode in ("auto", "legacy"):
        proxy = create_proxy(upstream)
        async with Client(proxy, mode=mode, elicitation_handler=on_elicit) as client:
            try:
                result = (await client.call_tool("ask", {})).data
            except Exception as exc:  # noqa: BLE001
                result = f"{type(exc).__name__}: {exc}"
            print(f"mode={mode} (protocol {client.protocol_version}): ask -> {result}")

    proxy = create_proxy(upstream)
    async with Client(proxy) as client:
        print(f"ping -> {(await client.call_tool('ping', {})).data}")
        for tool in ("die", "ping", "ping"):
            try:
                print(f"{tool} -> {(await client.call_tool(tool, {})).data}")
            except Exception as exc:  # noqa: BLE001
                print(f"{tool} -> {type(exc).__name__}: {str(exc)[:120]}")


async def main() -> None:
    await csv_section()
    await skills_section()
    await elicit_and_die_section()


if __name__ == "__main__":
    asyncio.run(main())
