"""Gateway (Stage 04 S3): mounted hello + csv + skills, compared with direct calls."""

import pytest
from fastmcp import Client, FastMCP
from fastmcp.server.providers.fastmcp_provider import FastMCPProvider
from fastmcp.server.providers.proxy import FastMCPProxy
from fastmcp.skills import SkillsClientExtension

from oc_fastmcp.servers import gateway as gateway_module
from oc_fastmcp.servers.csv_server import mcp as csv_mcp
from oc_fastmcp.servers.gateway import build_gateway, mcp
from oc_fastmcp.servers.hello import mcp as hello_mcp
from oc_fastmcp.servers.skills_server import mcp as skills_mcp

pytestmark = pytest.mark.usefixtures("csv_data")


async def names(server: FastMCP) -> dict[str, list[str]]:
    async with Client(server) as client:
        return {
            "tools": [t.name for t in await client.list_tools()],
            "resources": [str(r.uri) for r in await client.list_resources()],
            "templates": [t.uri_template for t in await client.list_resource_templates()],
            "prompts": [p.name for p in await client.list_prompts()],
        }


async def test_names_are_the_namespaced_upstream_names():
    hello, csv, skills, gw = [await names(s) for s in (hello_mcp, csv_mcp, skills_mcp, mcp)]
    assert gw["tools"] == [f"hello_{n}" for n in hello["tools"]] + [
        f"csv_{n}" for n in csv["tools"]
    ]
    assert (
        gw["resources"]
        == [u.replace("csv://", "csv://csv/") for u in csv["resources"]] + (skills["resources"])
    )
    assert gw["templates"] == [u.replace("csv://", "csv://csv/") for u in csv["templates"]]
    assert gw["prompts"] == [f"csv_{n}" for n in csv["prompts"]]
    assert "csv://csv/{dataset}/schema" in gw["templates"]


@pytest.mark.parametrize(
    ("upstream", "tool", "args"),
    [
        (hello_mcp, "add", {"a": 2, "b": 3}),
        (hello_mcp, "greet", {"name": "World"}),
        (
            csv_mcp,
            "count",
            {"dataset": "staff", "where": [{"column": "dept", "op": "eq", "value": "Eng"}]},
        ),
        (csv_mcp, "column_stats", {"dataset": "staff", "column": "salary"}),
        (csv_mcp, "profile_dataset", {"dataset": "staff", "sample": 2}),
    ],
)
async def test_calls_match_direct(upstream, tool, args):
    """Acceptance: the same result.data through the gateway as from the upstream."""
    prefix = "hello" if upstream is hello_mcp else "csv"
    async with Client(upstream) as direct, Client(mcp) as gw:
        want = await direct.call_tool(tool, args)
        got = await gw.call_tool(f"{prefix}_{tool}", args)
    assert got.data == want.data
    assert got.structured_content == want.structured_content


async def test_resources_and_prompts_through_gateway():
    async with Client(csv_mcp) as direct, Client(mcp) as gw:
        assert (await gw.read_resource("csv://csv/staff/schema"))[0].text == (
            await direct.read_resource("csv://staff/schema")
        )[0].text
        args = {"dataset": "staff", "question": "Who earns most?"}
        got = await gw.get_prompt("csv_analyse_dataset", args)
        want = await direct.get_prompt("analyse_dataset", args)
    assert got.messages == want.messages


async def test_progress_and_logs_pass_through_mount():
    progress, logs = [], []

    async def on_progress(value, total, message):
        progress.append((value, total, message))

    async def on_log(message):
        logs.append(message.data["msg"])

    async with Client(mcp, progress_handler=on_progress, log_handler=on_log) as client:
        await client.call_tool("csv_profile_dataset", {"dataset": "staff"})
    assert progress[0] == (0, 8, "column id") and progress[-1] == (8, 8, "done")
    assert logs == ["Profiling staff: 5 rows, 8 columns"]


async def test_skills_keep_their_direct_uris():
    async with Client(mcp, extensions=[SkillsClientExtension()]) as client:
        uris = sorted(str(s.uri) for s in await client.list_skills())
        skill = await client.read_skill("skill://csv-analysis/SKILL.md")
    assert uris == ["skill://csv-analysis/SKILL.md", "skill://csv-datasets/SKILL.md"]
    assert sorted(skill.files) == ["SKILL.md", "filters.md"]


def test_remote_docs_is_opt_in_and_lazy():
    """Building with the remote proxy makes no connection (listing it would)."""
    assert len(mcp.providers) == len(build_gateway().providers)
    remote = build_gateway(remote_docs=True)
    assert len(remote.providers) == len(mcp.providers) + 1
    mounted = remote.providers[-1]._inner  # namespaced mounts are wrapped in a Namespace
    assert isinstance(mounted, FastMCPProvider)
    assert isinstance(mounted.server, FastMCPProxy)
    assert gateway_module.REMOTE_DOCS_URL == "https://gofastmcp.com/mcp"


# --------------------------------------------------------------------------- discovery (Stage 05)


@pytest.mark.parametrize(
    ("discovery", "listed"),
    [
        ("bm25", ["search_tools", "call_tool"]),
        ("regex", ["search_tools", "call_tool"]),
        ("code", ["search", "get_schema", "execute"]),
    ],
)
async def test_discovery_modes_list_only_meta_tools(discovery, listed):
    async with Client(build_gateway(discovery=discovery)) as client:
        assert [t.name for t in await client.list_tools()] == listed
        # Hidden tools stay callable by name in every mode.
        assert (await client.call_tool("hello_add", {"a": 2, "b": 3})).data == 5


async def test_search_modes_find_and_call_tools():
    async with Client(build_gateway(discovery="bm25")) as client:
        found = (await client.call_tool("search_tools", {"query": "count rows dataset"})).data
        assert "csv_count" in [t["name"] for t in found]
        result = await client.call_tool(
            "call_tool", {"name": "csv_count", "arguments": {"dataset": "staff"}}
        )
        assert result.structured_content == {"result": 5}
    async with Client(build_gateway(discovery="regex")) as client:
        found = (await client.call_tool("search_tools", {"pattern": "^csv_top"})).data
        assert [t["name"] for t in found] == ["csv_top_n"]


async def test_code_mode_execute_through_gateway():
    code = (
        "n = await call_tool('csv_count', {'dataset': 'staff'})\n"
        "s = await call_tool('csv_column_stats', {'dataset': 'staff', 'column': 'salary'})\n"
        "return {'rows': n['result'], 'max': s['max']}"
    )
    async with Client(build_gateway(discovery="code")) as client:
        result = await client.call_tool("execute", {"code": code})
    assert result.structured_content == {"rows": 5, "max": 110000}


def test_unknown_discovery_mode():
    with pytest.raises(ValueError, match="Unknown discovery mode 'fast'"):
        build_gateway(discovery="fast")
