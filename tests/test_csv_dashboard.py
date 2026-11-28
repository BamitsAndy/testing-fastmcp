"""Tests for the CSV dashboard App: visibility, the UI payload, the backend tool, and mounting."""

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError

from oc_fastmcp.lib import csvtools
from oc_fastmcp.servers.csv_dashboard import ROW_LIMIT, mcp


def find_nodes(node, predicate) -> list[dict]:
    found = []
    if isinstance(node, dict):
        if predicate(node):
            found.append(node)
        for value in node.values():
            found.extend(find_nodes(value, predicate))
    elif isinstance(node, list):
        for item in node:
            found.extend(find_nodes(item, predicate))
    return found


def of_type(type_: str):
    return lambda node: node.get("type") == type_


def tool_calls(payload) -> list[dict]:
    return find_nodes(payload, lambda node: node.get("action") == "toolCall")


def text(result) -> str:
    return "".join(getattr(block, "text", "") for block in result.content)


async def open_dashboard(server=mcp, tool: str = "csv_dashboard", **args):
    async with Client(server) as client:
        listed = {t.name for t in await client.list_tools()}
        result = await client.call_tool(tool, args)
    return listed, result


async def test_visibility():
    async with Client(mcp) as client:
        tools = {t.name: t.meta["ui"] for t in await client.list_tools()}
    assert tools["csv_dashboard"]["visibility"] == ["model"]
    assert tools["csv_dashboard"]["resourceUri"].startswith("ui://prefab/renderer/")
    assert tools["dashboard_view"] == {"visibility": ["app"]}


async def test_dashboard_payload():
    _, result = await open_dashboard()
    summary = text(result)
    assert summary.startswith("CSV dashboard rendered for the user")
    assert "people: 200 rows; mean salary by department" in summary
    assert "sales: 1000 rows; mean amount by region" in summary

    payload = result.structured_content
    tabs = find_nodes(payload["view"], of_type("Tab"))
    assert [t["value"] for t in tabs] == ["people", "sales"]
    (tabs_node,) = find_nodes(payload["view"], of_type("Tabs"))
    assert tabs_node["value"] == "people"

    state = payload["state"]
    assert (state["ds_people_by"], state["ds_people_column"]) == ("department", "salary")
    assert (state["ds_sales_by"], state["ds_sales_column"]) == ("region", "amount")
    assert len(state["ds_people_rows"]) == ROW_LIMIT
    people = state["ds_people"]
    stats = csvtools.column_stats("people", "salary")
    assert people["kpis"] == {
        "rows": 200,
        "mean": stats["mean"],
        "median": stats["median"],
        "min": stats["min"],
        "max": stats["max"],
    }
    assert people["groups"][0] == {"group": "Engineering", "value": 89534.78}

    # Each tab: 4 KPI tiles, a chart and a table bound to that dataset's state.
    for tab, key in zip(tabs, ["ds_people", "ds_sales"], strict=True):
        assert len(find_nodes(tab, of_type("Metric"))) == 4
        (chart,) = find_nodes(tab, of_type("BarChart"))
        assert chart["data"] == f"{{{{ {key}.groups }}}}"
        (table,) = find_nodes(tab, of_type("DataTable"))
        assert table["rows"] == f"{{{{ {key}_rows }}}}"


async def test_tool_calls_target_listed_tools():
    listed, result = await open_dashboard()
    calls = tool_calls(result.structured_content["view"])
    assert len(calls) == 4  # group-by + metric picker, per dataset
    for action in calls:
        assert action["tool"] in listed
        assert action["onSuccess"]["action"] == "setState"
    names = result.structured_content["_meta"]["fastmcp"]["toolNames"]
    assert set(names) == {"dashboard_view"}


async def test_mounted_dashboard_calls_the_namespaced_tool():
    """Guards ``_app_result``: plain ``ToolResult(structured_content=PrefabApp)`` breaks this."""
    outer = FastMCP("outer")
    outer.mount(mcp, namespace="dash")
    listed, result = await open_dashboard(outer, "dash_csv_dashboard")
    assert {"dash_csv_dashboard", "dash_dashboard_view"} <= listed
    assert {a["tool"] for a in tool_calls(result.structured_content)} == {"dash_dashboard_view"}


async def test_initial_tab():
    _, result = await open_dashboard(dataset="sales")
    (tabs_node,) = find_nodes(result.structured_content["view"], of_type("Tabs"))
    assert tabs_node["value"] == "sales"
    with pytest.raises(ToolError, match="Unknown dataset"):
        await open_dashboard(dataset="nope")


async def test_dashboard_view():
    args = {"dataset": "sales", "by": "category", "column": "quantity", "agg": "sum"}
    async with Client(mcp) as client:
        result = await client.call_tool("dashboard_view", args)
    view = result.structured_content  # an object, not {"result": ...}
    assert view["label"] == "sum quantity"
    expected = csvtools.group_by("sales", "category", agg="sum", column="quantity")
    assert view["groups"] == [{"group": g["group"], "value": g["value"]} for g in expected]
    assert view["kpis"]["mean"] == csvtools.column_stats("sales", "quantity")["mean"]


async def test_dashboard_view_errors():
    async with Client(mcp) as client:
        with pytest.raises(ToolError, match="not numeric"):
            await client.call_tool(
                "dashboard_view", {"dataset": "people", "by": "city", "column": "name"}
            )
        with pytest.raises(ToolError, match="Unknown column"):
            await client.call_tool("dashboard_view", {"dataset": "people", "by": "nope"})


async def test_tabs_follow_the_data_dir(csv_data):
    _, result = await open_dashboard()
    tabs = find_nodes(result.structured_content["view"], of_type("Tab"))
    assert [t["value"] for t in tabs] == ["staff"]
    state = result.structured_content["state"]
    # name is unique per row (not a grouping), so dept is the first group-by column
    assert (state["ds_staff_by"], state["ds_staff_column"]) == ("dept", "rate")


async def test_null_group_is_labelled_blank():
    async with Client(mcp) as client:
        result = await client.call_tool(
            "dashboard_view", {"dataset": "people", "by": "city", "column": "salary"}
        )
    groups = [g["group"] for g in result.structured_content["groups"]]
    assert "(blank)" in groups and "None" not in groups
