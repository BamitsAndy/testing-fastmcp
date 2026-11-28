"""Stage 05 lab: the 84-tool catalog under each discovery mode, Code Mode safety, visibility."""

import json

import benchmark
import pytest
from code_mode_demo import SAFETY, safety_server
from discovery_catalog import MODES, build_catalog, build_mode
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.experimental.transforms.code_mode import CodeMode, MontySandboxProvider
from visibility_server import build_notes_server

from oc_fastmcp.lib import csvtools
from oc_fastmcp.servers.gateway import apply_discovery
from oc_fastmcp.servers.hello import mcp as hello_mcp


def text(result) -> str:
    return "".join(getattr(block, "text", "") for block in result.content)


async def listed(server) -> list[str]:
    async with Client(server) as client:
        return [t.name for t in await client.list_tools()]


# --------------------------------------------------------------------------- catalog and modes


async def test_catalog_has_84_tools():
    names = await listed(build_catalog())
    assert len(names) == 84
    assert sum(n.startswith("csv_") for n in names) == 11
    assert sum(n.startswith("stats_") for n in names) == 18
    assert sum(n.startswith("math_") for n in names) == 53


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("bm25", ["search_tools", "call_tool"]),
        ("regex", ["search_tools", "call_tool"]),
        ("code", ["search", "get_schema", "execute"]),
    ],
)
async def test_modes_list_only_meta_tools(mode, expected):
    """Acceptance (code): only the discovery tools + execute are listed."""
    assert await listed(build_mode(mode)) == expected


def test_mode_servers_match_modes():
    import bm25_server
    import code_mode_server
    import plain_server
    import regex_server

    assert [m.mcp.name for m in (plain_server, bm25_server, regex_server, code_mode_server)] == [
        "gateway"
    ] * 4
    assert MODES == ("plain", "bm25", "regex", "code")


async def test_execute_chains_three_csv_tools(csv_data):
    """Acceptance: one scripted execute call chains search -> filter -> stats correctly."""
    where = [
        {"column": "name", "op": "contains", "value": "an"},
        {"column": "dept", "op": "eq", "value": "Eng"},
    ]
    code = f"""
where = {json.dumps(where)}
found = await call_tool("csv_search_by_name", {{"dataset": "staff", "query": "an"}})
rows = await call_tool("csv_filter_rows", {{"dataset": "staff", "where": where, "columns": ["name"]}})
stats = await call_tool("csv_column_stats", {{"dataset": "staff", "column": "salary", "where": where}})
return {{"matches": found["total"], "names": [r["name"] for r in rows["rows"]], "mean": stats["mean"]}}
"""
    async with Client(build_mode("code")) as client:
        result = await client.call_tool("execute", {"code": code})
    assert result.structured_content == {
        "matches": csvtools.search_by_name("staff", "an")["total"],
        "names": [r["name"] for r in csvtools.filter_rows("staff", where=where)["rows"]],
        "mean": csvtools.column_stats("staff", "salary", where=where)["mean"],
    }
    assert result.structured_content["names"] == ["Dana Ito"]


async def test_primitive_results_are_wrapped_inside_execute():
    async with Client(build_mode("code")) as client:
        wrapped = await client.call_tool(
            "execute", {"code": "return await call_tool('hello_add', {'a': 2, 'b': 3})"}
        )
        primitive = await client.call_tool("execute", {"code": "return 5.0"})
    assert wrapped.structured_content == {"result": 5}
    assert primitive.structured_content is None and text(primitive) == "5.0"  # text only


# --------------------------------------------------------------------------- benchmark


async def test_benchmark_modes_agree_and_shrink_context():
    results = await benchmark.benchmark()
    runs = results["runs"]
    assert all(benchmark.answers_agree(runs).values())
    plain = {r.task: r.answer for r in runs if r.mode == "plain"}
    assert plain["T2"] == {"count": 95, "mean": 59746.32}
    assert plain["T4"] == {"n": 200, "median": 59800.0, "stdev": 23270.09}
    assert plain["T5"] == 5.0
    chars = results["listing_chars"]
    assert results["listed"] == {"plain": 84, "bm25": 2, "regex": 2, "code": 3}
    assert all(chars[m] * 20 < chars["plain"] for m in ("bm25", "regex", "code"))
    # Searches with one query per tool find everything. Code Mode's single combined query misses
    # stats_stdev (the model then names it to get_schema anyway).
    missed = {(r.mode, r.task): r.missed for r in runs if r.missed}
    assert missed == {("code", "T4"): ["stats_stdev"]}
    # Code Mode does every task in 3 round trips; the search modes need more for multi-tool tasks.
    trips = {(r.mode, r.task): r.round_trips for r in runs}
    assert {trips[("code", t.key)] for t in benchmark.TASKS} == {3}
    assert trips[("bm25", "T4")] == 6


# --------------------------------------------------------------------------- Code Mode safety


async def safety_case(label: str):
    async with Client(safety_server()) as client:
        return await client.call_tool("execute", {"code": SAFETY[label]}, raise_on_error=False)


@pytest.mark.parametrize(
    ("label", "error", "expected"),
    [
        ("open a file", True, "PermissionError"),
        ("__import__", True, "NameError"),
        ("call cap (4 calls, cap 3)", True, "Tool call limit exceeded: at most 3"),
        ("unknown tool", True, "Unknown tool: nope"),
        ("big allocation (50 MB limit)", True, "MemoryError"),
        ("slow tool (wall clock 1 s)", True, "wall-clock limit of 1 seconds"),
        ("import os", False, "/"),  # works, against a virtual filesystem
        ("eval", False, "2"),
        ("parallel calls", False, '[{"result":3},{"result":7}]'),
        ("tool error, caught", False, "caught: call_tool('csv_count') failed: Unknown dataset"),
    ],
)
async def test_sandbox_behaviour(label, error, expected):
    result = await safety_case(label)
    assert result.is_error is error
    assert expected in text(result)


async def test_cpu_limit_without_wall_clock():
    server = FastMCP("cpu")
    server.mount(hello_mcp)
    server.add_transform(
        CodeMode(sandbox_provider=MontySandboxProvider(limits={"max_feed_duration_secs": 0.5}))
    )
    async with Client(server) as client:
        with pytest.raises(ToolError, match="feed time limit exceeded"):
            await client.call_tool("execute", {"code": "while True:\n    pass"})


# --------------------------------------------------------------------------- visibility


async def test_write_tools_hidden_by_default():
    server = build_notes_server()
    assert await listed(server) == ["list_notes", "unlock_writes"]
    async with Client(server) as client:
        with pytest.raises(ToolError, match="Unknown tool"):
            await client.call_tool("add_note", {"text": "x"})


@pytest.mark.parametrize("mode", ["bm25", "code"])
async def test_disabled_tools_are_invisible_to_search_and_code_mode(mode):
    catalog = build_catalog()
    catalog.mount(build_notes_server(), namespace="notes")
    catalog.disable(tags={"write"})  # applies to mounted children too
    server = apply_discovery(catalog, mode)
    async with Client(server) as client:
        if mode == "bm25":
            hits = (await client.call_tool("search_tools", {"query": "add a note"})).data
            assert "notes_add_note" not in [h["name"] for h in hits]
            assert "notes_list_notes" in [h["name"] for h in hits]
        else:
            result = await client.call_tool(
                "execute",
                {"code": "return await call_tool('notes_add_note', {'text': 'x'})"},
                raise_on_error=False,
            )
            assert result.is_error and "Unknown tool: notes_add_note" in text(result)


async def test_unlock_is_per_session_in_legacy_mode():
    server = build_notes_server()
    async with Client(server, mode="legacy") as a:
        await a.call_tool("unlock_writes", {})
        assert (await a.call_tool("add_note", {"text": "x"})).data == 1
        async with Client(server, mode="legacy") as b:
            assert [t.name for t in await b.list_tools()] == ["list_notes", "unlock_writes"]


async def test_unlock_leaks_across_unauthenticated_modern_clients():
    """Pinned 4.2.6 behaviour: without auth, modern clients share one identity."""
    server = build_notes_server()
    async with Client(server) as a:
        assert a.protocol_version == "2026-07-28"
        await a.call_tool("unlock_writes", {})
    async with Client(server) as b:
        assert "add_note" in [t.name for t in await b.list_tools()]
