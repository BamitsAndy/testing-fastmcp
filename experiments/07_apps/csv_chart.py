"""Experiment 3: a CSV chart app. ``chart_column`` renders a bar or line chart of a group-by.

Run: uv run fastmcp dev apps experiments/07_apps/csv_chart.py --no-reload
"""

from typing import Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult
from prefab_ui.components import Column, Muted
from prefab_ui.components.charts import BarChart, ChartSeries, LineChart

from oc_fastmcp.lib import csvtools
from oc_fastmcp.lib.csvtools import Agg, Condition, CsvToolsError

mcp = FastMCP("csv-chart")


@mcp.tool(app=True)
def chart_column(
    dataset: str,
    by: str,
    column: str | None = None,
    agg: Agg = "mean",
    kind: Literal["bar", "line"] = "bar",
    where: list[Condition] | None = None,
) -> ToolResult:
    """Chart one column aggregated per group, as a bar or line chart.

    Args:
        dataset: Dataset name, e.g. "people".
        by: Column to group by (the x axis), e.g. "department".
        column: Numeric column to aggregate, e.g. "salary". Not needed for agg="count".
        agg: "count", "sum", "mean", "median", "min" or "max".
        kind: "bar" (groups ranked by value) or "line" (groups in x order, e.g. dates).
        where: Optional conditions selecting the rows to include.
    """
    if column is None:
        agg = "count"
    try:
        groups = csvtools.group_by(dataset, by, agg=agg, column=column, where=where)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc

    if kind == "line":
        groups = sorted(groups, key=lambda g: (g["group"] is None, str(g["group"])))
    label = "count" if agg == "count" else f"{agg} {column}"
    data = [
        {"group": "(blank)" if g["group"] is None else str(g["group"]), "value": g["value"]}
        for g in groups
    ]

    ranked = sorted(groups, key=lambda g: -(g["value"] or 0))[:3]
    top = ", ".join(f"{g['group']} {g['value']}" for g in ranked)
    summary = f"{dataset}: {label} by {by} over {len(groups)} groups. Top: {top}."

    chart_cls = LineChart if kind == "line" else BarChart
    with Column(gap=2, css_class="p-4") as view:
        Muted(summary)
        chart_cls(
            data=data,
            series=[ChartSeries(data_key="value", label=label)],
            x_axis="group",
            show_legend=False,
        )
    return ToolResult(content=summary, structured_content=view)
