"""Experiment 2: a CSV table app. ``show_dataset`` renders a sortable, searchable table.

Run: uv run fastmcp dev apps experiments/07_apps/csv_table.py --no-reload
The model (or a non-rendering host) gets a one-line text summary; the UI gets the table.
"""

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult
from prefab_ui.components import Column, DataTable, DataTableColumn, Muted

from oc_fastmcp.lib import csvtools
from oc_fastmcp.lib.csvtools import Condition, CsvToolsError

MAX_ROWS = 200

mcp = FastMCP("csv-table")


@mcp.tool(app=True)
def show_dataset(dataset: str, where: list[Condition] | None = None, limit: int = 50) -> ToolResult:
    """Show a CSV dataset as an interactive table (sortable, searchable, paged).

    Args:
        dataset: Dataset name, e.g. "people".
        where: Optional conditions that must all hold, e.g.
            [{"column": "department", "op": "eq", "value": "Finance"}].
        limit: Maximum rows to put in the table (1-200).
    """
    limit = max(1, min(limit, MAX_ROWS))
    try:
        schema = csvtools.describe(dataset)
        result = csvtools.filter_rows(dataset, where=where, limit=limit)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc

    shown = len(result["rows"])
    if where:
        summary = f"{dataset}: {result['total']} of {schema['rows']} rows match; showing {shown}."
    else:
        summary = f"{dataset}: {schema['rows']} rows; showing {shown}."

    with Column(gap=2, css_class="p-4") as view:
        Muted(summary)
        DataTable(
            columns=[
                DataTableColumn(key=c["name"], header=c["name"], sortable=True)
                for c in schema["columns"]
            ],
            rows=result["rows"],
            search=True,
            paginated=True,
            page_size=15,
        )
    return ToolResult(content=summary, structured_content=view)
