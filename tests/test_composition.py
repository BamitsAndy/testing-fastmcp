"""Composition behaviour on 4.2.6 (Stage 04): proxies, proxied/mounted skills, ClientGroup.

Several tests pin surprising behaviour recorded in docs/reference/composition_proxy.md. If one
starts failing after a FastMCP upgrade, the behaviour changed: update the note, not just the test.
"""

import os
import sys

import pytest
from fastmcp import Client, ClientGroup, Context, FastMCP
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError
from fastmcp.server import create_proxy
from fastmcp.skills import SkillsClientExtension

from oc_fastmcp.lib.paths import find_repo_root
from oc_fastmcp.servers.csv_server import mcp as csv_mcp
from oc_fastmcp.servers.hello import mcp as hello_mcp
from oc_fastmcp.servers.skills_server import mcp as skills_mcp

pytestmark = pytest.mark.usefixtures("csv_data")

SKILL_URIS = ["skill://csv-analysis/SKILL.md", "skill://csv-datasets/SKILL.md"]


def stdio_module(module: str) -> StdioTransport:
    # Pass the env explicitly: the stdio transport otherwise only forwards a few safe variables,
    # and the csv_data fixture points OC_FASTMCP_DATA_DIR at a temp folder.
    return StdioTransport(command=sys.executable, args=["-m", module], env=dict(os.environ))


def elicit_server() -> FastMCP:
    up = FastMCP("up")

    @up.tool
    async def ask(ctx: Context) -> str:
        await ctx.report_progress(1, 2, "asking")
        answer = await ctx.elicit("Name?", response_type=str)
        return f"{answer.action}:{answer.data}"

    return up


async def answer_ana(message, response_type, params, context):
    return "Ana"


async def skill_uris(server: FastMCP) -> list[str]:
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        return sorted(str(s.uri) for s in await client.list_skills())


# --------------------------------------------------------------------------- proxies


async def test_in_process_proxy_forwards_everything():
    proxy = create_proxy(csv_mcp)
    progress, logs = [], []

    async def on_progress(value, total, message):
        progress.append(value)

    async def on_log(message):
        logs.append(message.data["msg"])

    async with (
        Client(csv_mcp) as direct,
        Client(proxy, progress_handler=on_progress, log_handler=on_log) as via,
    ):
        assert [t.name for t in await via.list_tools()] == [
            t.name for t in await direct.list_tools()
        ]
        assert [str(r.uri) for r in await via.list_resources()] == ["csv://datasets"]
        assert [p.name for p in await via.list_prompts()] == ["analyse_dataset"]
        args = {"dataset": "staff", "column": "salary"}
        assert (await via.call_tool("column_stats", args)).data == (
            await direct.call_tool("column_stats", args)
        ).data
        assert (await via.read_resource("csv://staff/schema"))[0].text == (
            await direct.read_resource("csv://staff/schema")
        )[0].text
        await via.call_tool("profile_dataset", {"dataset": "staff"})
    assert progress and progress[-1] == 8
    assert logs == ["Profiling staff: 5 rows, 8 columns"]


async def test_stdio_proxy_forwards_tools_and_progress_but_not_logs():
    proxy = create_proxy(stdio_module("oc_fastmcp.servers.csv_server"))
    progress, logs = [], []

    async def on_progress(value, total, message):
        progress.append(value)

    async def on_log(message):
        logs.append(message.data["msg"])

    async with Client(proxy, progress_handler=on_progress, log_handler=on_log) as client:
        assert (await client.call_tool("count", {"dataset": "staff"})).data == 5
        assert "staff" in (await client.read_resource("csv://datasets"))[0].text
        await client.call_tool("profile_dataset", {"dataset": "staff"})
    assert progress and progress[-1] == 8
    assert logs == []  # pinned: log messages are dropped by a stdio-backed proxy in 4.2.6


async def test_dead_upstream_is_dropped_with_a_warning():
    """The default provider_error_strategy="warn": local tools still list, dead ones vanish."""
    dead = StdioTransport(command=sys.executable, args=["-c", "import sys; sys.exit(1)"])
    gateway = FastMCP("gw")
    gateway.mount(hello_mcp, namespace="hello")
    gateway.mount(create_proxy(dead), namespace="dead")
    async with Client(gateway) as client:
        assert [t.name for t in await client.list_tools()] == ["hello_greet", "hello_add"]
        with pytest.raises(ToolError, match="Unknown tool"):
            await client.call_tool("dead_anything", {})


# --------------------------------------------------------------------------- elicitation


async def test_elicitation_needs_legacy_mode_even_without_a_proxy():
    async with Client(elicit_server(), elicitation_handler=answer_ana) as client:
        assert client.protocol_version == "2026-07-28"
        with pytest.raises(ToolError, match="unavailable on 2026-07-28 connections"):
            await client.call_tool("ask", {})


async def test_elicitation_and_progress_cross_an_in_process_proxy_in_legacy_mode():
    progress = []

    async def on_progress(value, total, message):
        progress.append(value)

    proxy = create_proxy(elicit_server())
    async with Client(
        proxy, mode="legacy", elicitation_handler=answer_ana, progress_handler=on_progress
    ) as client:
        assert client.protocol_version == "2025-11-25"
        assert (await client.call_tool("ask", {})).data == "accept:Ana"
    assert progress == [1]


async def test_elicitation_does_not_cross_a_stdio_backed_proxy():
    """Pinned: direct stdio elicitation works in legacy mode, but not through a proxy to it."""
    upstream = StdioTransport(
        command=sys.executable,
        args=["-c", "from tests.test_composition import elicit_server; elicit_server().run()"],
        env=dict(os.environ),
        cwd=str(find_repo_root()),
    )
    async with Client(upstream, mode="legacy", elicitation_handler=answer_ana) as client:
        assert (await client.call_tool("ask", {})).data == "accept:Ana"
    async with Client(
        create_proxy(upstream), mode="legacy", elicitation_handler=answer_ana
    ) as client:
        with pytest.raises(ToolError, match="no back-channel"):
            await client.call_tool("ask", {})


# --------------------------------------------------------------------------- skills


async def test_proxied_skills_need_opt_in():
    async with Client(create_proxy(skills_mcp), extensions=[SkillsClientExtension()]) as client:
        assert len(await client.list_skill_resources()) == 2  # files still pass through
        with pytest.raises(RuntimeError, match="does not advertise the Skills extension"):
            await client.list_skills()
    assert await skill_uris(create_proxy(skills_mcp, skills=True)) == SKILL_URIS


async def test_mounted_skills_follow_the_namespace():
    gateway = FastMCP("gw")
    gateway.mount(skills_mcp, namespace="team")
    gateway.mount(
        create_proxy(stdio_module("oc_fastmcp.servers.skills_server"), skills=True), "remote"
    )
    uris = await skill_uris(gateway)
    assert uris == sorted(
        [u.replace("skill://", "skill://team/") for u in SKILL_URIS]
        + [u.replace("skill://", "skill://remote/") for u in SKILL_URIS]
    )
    async with Client(gateway) as client:  # and they read back without the extension
        skill = await client.read_skill("skill://team/csv-analysis/SKILL.md")
    assert skill.name == "csv-analysis"


# --------------------------------------------------------------------------- ClientGroup


def group() -> ClientGroup:
    return ClientGroup(
        {
            "hello": Client(hello_mcp),
            "csv": Client(csv_mcp),
            "skills": Client(skills_mcp, extensions=[SkillsClientExtension()]),
        }
    )


async def test_client_group_routes_tools_by_server_name():
    async with group() as g:
        names = [t.name for t in await g.list_tools()]
        assert names[:2] == ["hello_greet", "hello_add"]
        assert len(names) == 13
        assert (await g.call_tool("hello_add", {"a": 2, "b": 3})).data == 5
        assert (await g.call_tool("csv_count", {"dataset": "staff"})).data == 5
        route = await g.resolve_tool("csv_count")
        assert (route.server_name, route.upstream_name) == ("csv", "count")
        with pytest.raises(KeyError, match="Unknown tool"):
            await g.call_tool("nope", {})


async def test_client_group_skills_are_keyed_by_server():
    async with group() as g:
        skills = await g.list_skills()  # only members that declared the extension
        assert list(skills) == ["skills"]
        assert sorted(str(s.uri) for s in skills["skills"]) == SKILL_URIS
        skill = await g.read_skill("skills", SKILL_URIS[0])
    assert skill.name == "csv-analysis"


async def test_client_group_name_collision():
    a, b = FastMCP("a"), FastMCP("b")
    a.tool(lambda: 1, name="b_c")
    b.tool(lambda: 2, name="c")
    async with ClientGroup({"a": Client(a), "a_b": Client(b)}) as g:
        with pytest.raises(ValueError, match="collision"):
            await g.list_tools()
