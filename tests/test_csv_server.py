"""Tests for the hand-wired CSV server through the in-memory client."""

import json

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from oc_fastmcp.lib import csvtools
from oc_fastmcp.servers.csv_server import mcp

pytestmark = pytest.mark.usefixtures("csv_data")

SINGLE = {
    "list_datasets",
    "describe",
    "search_by_name",
    "count",
    "column_stats",
    "filter_rows",
    "group_by",
    "top_n",
}
WORKFLOW = {"profile_dataset", "find_and_summarise", "compare_groups"}


def jsonable(value):
    return json.loads(json.dumps(value))


async def test_listing():
    async with Client(mcp) as client:
        tools = await client.list_tools()
        resources = [str(r.uri) for r in await client.list_resources()]
        templates = sorted(t.uri_template for t in await client.list_resource_templates())
        prompts = [p.name for p in await client.list_prompts()]
    by_name = {t.name: t for t in tools}
    assert set(by_name) == SINGLE | WORKFLOW
    assert all(t.annotations.read_only_hint for t in tools)
    assert all(t.meta["fastmcp"]["tags"] == ["single"] for n, t in by_name.items() if n in SINGLE)
    assert all(
        t.meta["fastmcp"]["tags"] == ["workflow"] for n, t in by_name.items() if n in WORKFLOW
    )
    assert resources == ["csv://datasets"]
    assert templates == ["csv://{dataset}/sample", "csv://{dataset}/schema"]
    assert prompts == ["analyse_dataset"]


async def test_where_schema_is_structured():
    async with Client(mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
    schema = tools["count"].input_schema
    assert schema["required"] == ["dataset"]
    assert "Conditions that must all hold" in schema["properties"]["where"]["description"]
    assert "$defs" not in schema  # FastMCP 4.2.6 inlines definitions
    condition = schema["properties"]["where"]["anyOf"][0]["items"]
    assert condition["required"] == ["column", "op"]
    assert "contains" in condition["properties"]["op"]["enum"]


async def test_single_tool_results():
    where = [{"column": "dept", "op": "eq", "value": "sales"}]
    async with Client(mcp) as client:
        count = await client.call_tool("count", {"dataset": "staff", "where": where})
        stats = await client.call_tool("column_stats", {"dataset": "staff", "column": "salary"})
        top = await client.call_tool("top_n", {"dataset": "staff", "column": "salary", "n": 1})
    assert count.data == 2
    assert stats.structured_content == jsonable(csvtools.column_stats("staff", "salary"))
    assert top.structured_content["result"][0]["name"] == "Dana Ito"


async def test_profile_reports_progress_and_logs_and_matches_library():
    progress, logs = [], []

    async def on_progress(value, total, message):
        progress.append((value, total, message))

    async def on_log(message):
        logs.append(message.data["msg"])

    async with Client(mcp, progress_handler=on_progress, log_handler=on_log) as client:
        result = await client.call_tool("profile_dataset", {"dataset": "staff", "sample": 2})
    assert result.structured_content == jsonable(csvtools.profile_dataset("staff", sample=2))
    assert progress[0] == (0, 8, "column id") and progress[-1] == (8, 8, "done")
    assert logs == ["Profiling staff: 5 rows, 8 columns"]


async def test_other_workflows_match_library():
    async with Client(mcp) as client:
        found = await client.call_tool("find_and_summarise", {"dataset": "staff", "query": "an"})
        compared = await client.call_tool(
            "compare_groups", {"dataset": "staff", "by": "dept", "column": "salary"}
        )
    assert found.structured_content == jsonable(csvtools.find_and_summarise("staff", "an"))
    assert compared.structured_content == jsonable(
        csvtools.compare_groups("staff", "dept", "salary")
    )


@pytest.mark.parametrize(
    ("tool", "args", "message"),
    [
        ("describe", {"dataset": "missing"}, "Unknown dataset 'missing'"),
        ("profile_dataset", {"dataset": "missing"}, "Unknown dataset 'missing'"),
        ("count", {"dataset": "staff", "where": [{"column": "x", "op": "eq", "value": 1}]}, "x"),
        ("compare_groups", {"dataset": "staff", "by": "dept", "column": "city"}, "not numeric"),
    ],
)
async def test_errors_are_tool_errors(tool, args, message):
    async with Client(mcp) as client:
        with pytest.raises(ToolError, match=message):
            await client.call_tool(tool, args)


async def test_resources():
    async with Client(mcp) as client:
        datasets = await client.read_resource("csv://datasets")
        schema = await client.read_resource("csv://staff/schema")
        sample = await client.read_resource("csv://staff/sample")
    assert json.loads(datasets[0].text)[0]["name"] == "staff"
    assert json.loads(schema[0].text)["rows"] == 5
    lines = sample[0].text.splitlines()
    assert lines[0] == "id,name,dept,salary,rate,start,active,city"
    assert lines[2] == "2,Brian Tan,Sales,70000,2.0,2021-06-01,false,"
    assert len(lines) == 6 and sample[0].mime_type == "text/csv"


async def test_unknown_dataset_resource_errors():
    async with Client(mcp) as client:
        with pytest.raises(Exception, match="Unknown dataset"):
            await client.read_resource("csv://missing/schema")


async def test_prompt():
    async with Client(mcp) as client:
        prompt = await client.get_prompt(
            "analyse_dataset", {"dataset": "staff", "question": "Who earns most?"}
        )
    text = prompt.messages[0].content.text
    assert "'staff'" in text and "Who earns most?" in text and "describe(dataset='staff')" in text
