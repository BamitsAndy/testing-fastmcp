"""Stage 07 lab: App tools carry UI metadata, and their results carry the expected Prefab UI.

These are structural checks through the in-memory client (no browser, no network). Rendering
is checked by hand in ``fastmcp dev apps`` (see docs/reference/apps.md).
"""

import json

import csv_chart
import csv_table
import custom_html
import generative
import host_check
import pytest
import quickstart
from fastmcp import Client
from fastmcp.apps import UI_EXTENSION_ID, UI_MIME_TYPE
from fastmcp.cli.apps_dev import _has_ui_resource, _model_from_schema
from fastmcp.exceptions import ToolError
from mcp.client import advertise

from oc_fastmcp.lib import csvtools

UI_SERVERS = [quickstart.mcp, csv_table.mcp, csv_chart.mcp, custom_html.mcp, host_check.mcp]


def find_nodes(node, type_: str) -> list[dict]:
    """Every component of one type in a Prefab payload tree."""
    found = []
    if isinstance(node, dict):
        if node.get("type") == type_:
            found.append(node)
        for value in node.values():
            found.extend(find_nodes(value, type_))
    elif isinstance(node, list):
        for item in node:
            found.extend(find_nodes(item, type_))
    return found


def text(result) -> str:
    return "".join(getattr(block, "text", "") for block in result.content)


async def call(server, tool: str, args: dict | None = None):
    async with Client(server) as client:
        return await client.call_tool(tool, args or {})


# --------------------------------------------------------------------------- metadata


@pytest.mark.parametrize("server", UI_SERVERS, ids=lambda s: s.name)
async def test_ui_tools_are_listed_by_the_dev_picker(server):
    """``fastmcp dev apps`` lists tools with a UI resource and builds a form from the schema."""
    async with Client(server) as client:
        tools = await client.list_tools()
    assert tools
    for tool in tools:
        wire = tool.model_dump(by_alias=True)
        assert _has_ui_resource(wire), tool.name
        _model_from_schema(tool.name, tool.input_schema)  # raises if the form can't be built


async def test_prefab_renderer_resource():
    async with Client(csv_table.mcp) as client:
        (tool,) = await client.list_tools()
        uri = tool.meta["ui"]["resourceUri"]
        assert uri.startswith("ui://prefab/renderer/")
        (resource,) = await client.list_resources()
        assert str(resource.uri) == uri
        assert resource.mime_type == UI_MIME_TYPE == "text/html;profile=mcp-app"
        assert "https://cdn.jsdelivr.net" in resource.meta["ui"]["csp"]["resourceDomains"]
        (html,) = await client.read_resource(uri)
    assert "prefab-ui" in html.text and len(html.text) < 5_000  # the CDN loader page


async def test_bundled_renderer_works_offline(monkeypatch):
    monkeypatch.setenv("PREFAB_BUNDLED_RENDERER", "1")
    async with Client(csv_table.mcp) as client:
        (resource,) = await client.list_resources()
        (html,) = await client.read_resource(resource.uri)
    assert len(html.text) > 1_000_000
    assert "csp" not in resource.meta["ui"]  # nothing to fetch


# --------------------------------------------------------------------------- csv_table


async def test_show_dataset_table():
    result = await call(csv_table.mcp, "show_dataset", {"dataset": "people"})
    assert text(result) == "people: 200 rows; showing 50."
    payload = result.structured_content
    assert "$prefab" in payload
    (table,) = find_nodes(payload["view"], "DataTable")
    schema = csvtools.describe("people")
    assert [c["key"] for c in table["columns"]] == [c["name"] for c in schema["columns"]]
    assert all(c["sortable"] for c in table["columns"])
    assert table["search"] and table["paginated"] and table["pageSize"] == 15
    assert len(table["rows"]) == 50


async def test_show_dataset_where_and_limit():
    where = [{"column": "department", "op": "eq", "value": "Finance"}]
    result = await call(csv_table.mcp, "show_dataset", {"dataset": "people", "where": where})
    total = csvtools.count("people", where=where)
    assert text(result).startswith(f"people: {total} of 200 rows match")
    (table,) = find_nodes(result.structured_content["view"], "DataTable")
    assert len(table["rows"]) == min(total, 50)
    assert {r["department"] for r in table["rows"]} == {"Finance"}

    result = await call(csv_table.mcp, "show_dataset", {"dataset": "sales", "limit": 1000})
    (table,) = find_nodes(result.structured_content["view"], "DataTable")
    assert len(table["rows"]) == csv_table.MAX_ROWS


async def test_show_dataset_unknown_dataset():
    with pytest.raises(ToolError, match="Unknown dataset"):
        await call(csv_table.mcp, "show_dataset", {"dataset": "nope"})


# --------------------------------------------------------------------------- csv_chart


async def test_chart_column_bar():
    args = {"dataset": "people", "by": "department", "column": "salary"}
    result = await call(csv_chart.mcp, "chart_column", args)
    (chart,) = find_nodes(result.structured_content["view"], "BarChart")
    expected = csvtools.group_by("people", "department", agg="mean", column="salary")
    assert chart["data"] == [{"group": g["group"], "value": g["value"]} for g in expected]
    assert chart["xAxis"] == "group"
    assert chart["series"] == [{"dataKey": "value", "label": "mean salary"}]
    assert "mean salary by department" in text(result)


async def test_chart_column_line_is_in_x_order():
    args = {"dataset": "sales", "by": "date", "column": "amount", "agg": "sum", "kind": "line"}
    result = await call(csv_chart.mcp, "chart_column", args)
    (chart,) = find_nodes(result.structured_content["view"], "LineChart")
    dates = [p["group"] for p in chart["data"]]
    assert dates == sorted(dates)
    assert not find_nodes(result.structured_content["view"], "BarChart")


async def test_chart_column_without_column_counts_rows():
    result = await call(csv_chart.mcp, "chart_column", {"dataset": "sales", "by": "region"})
    (chart,) = find_nodes(result.structured_content["view"], "BarChart")
    assert sum(p["value"] for p in chart["data"]) == 1000


async def test_chart_column_errors():
    with pytest.raises(ToolError, match="not numeric"):
        await call(
            csv_chart.mcp, "chart_column", {"dataset": "people", "by": "city", "column": "name"}
        )


# --------------------------------------------------------------------------- custom HTML


async def test_custom_html_app():
    async with Client(custom_html.mcp) as client:
        (tool,) = await client.list_tools()
        assert tool.meta["ui"]["resourceUri"] == custom_html.VIEW_URI
        (resource,) = await client.list_resources()
        assert resource.mime_type == UI_MIME_TYPE
        assert resource.meta["ui"]["csp"]["resourceDomains"] == ["https://unpkg.com"]
        (html,) = await client.read_resource(custom_html.VIEW_URI)
        result = await client.call_tool("dataset_card", {"dataset": "sales"})
    assert custom_html.EXT_APPS_URL in html.text and "ontoolresult" in html.text
    assert result.structured_content == {
        "dataset": "sales",
        "rows": 1000,
        "columns": [c["name"] for c in csvtools.describe("sales")["columns"]],
    }


# --------------------------------------------------------------------------- generative + host


async def test_generative_ui_tools():
    async with Client(generative.mcp) as client:
        names = {t.name for t in await client.list_tools()}
        result = await client.call_tool("search_prefab_components", {"query": "chart"})
    assert names == {"generate_prefab_ui", "search_prefab_components"}
    assert "BarChart" in json.dumps(result.structured_content or text(result))


async def test_apps_probe_sees_the_ui_extension():
    plain = text(await call(host_check.mcp, "apps_probe"))
    assert plain.splitlines()[0].endswith(": False")
    assert "extensions:" in plain
    ui = [advertise(UI_EXTENSION_ID, {"mimeTypes": [UI_MIME_TYPE]})]
    async with Client(host_check.mcp, extensions=ui) as client:
        ui_text = text(await client.call_tool("apps_probe", {}))
    assert ui_text.splitlines()[0].endswith(": True")
    assert UI_EXTENSION_ID in ui_text.splitlines()[1]


async def test_default_text_fallback():
    """With no ToolResult, the model only sees a placeholder."""
    assert text(await call(quickstart.mcp, "team_directory")) == "[Rendered Prefab UI]"
