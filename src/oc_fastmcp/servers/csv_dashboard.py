"""CSV dashboard: a FastMCP App (Prefab UI) over the CSV toolkit (``oc_fastmcp.lib.csvtools``).

Preview: uv run fastmcp dev apps src/oc_fastmcp/servers/csv_dashboard.py --no-reload
stdio:   uv run python -m oc_fastmcp.servers.csv_dashboard   (``.mcp.json``: ``oc-csv-dashboard``)

- ``csv_dashboard`` (entry point, model-visible): one tab per dataset, each with KPI tiles,
  a group-by and a metric picker, a bar chart and a paged table. The model gets a text summary.
- ``dashboard_view`` (backend, app-only): what the pickers call to recompute a tab's KPIs and
  chart. Visibility is a declaration for hosts, not access control: any client can call it.

Datasets come from ``$OC_FASTMCP_DATA_DIR`` or ``<repo>/data``. See ``docs/reference/apps.md``.
"""

import re
from typing import Any, TypedDict

from fastmcp import FastMCP, FastMCPApp
from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult
from prefab_ui.actions import SetState, ShowToast
from prefab_ui.actions.mcp import CallTool
from prefab_ui.app import PrefabApp
from prefab_ui.components import (
    Column,
    DataTable,
    DataTableColumn,
    Grid,
    Heading,
    Muted,
    Row,
    Select,
    SelectOption,
    Tab,
    Tabs,
    Text,
)
from prefab_ui.components import Metric as MetricTile
from prefab_ui.components.charts import BarChart, ChartSeries
from prefab_ui.rx import ERROR, RESULT, Rx

from oc_fastmcp.lib import csvtools
from oc_fastmcp.lib.csvtools import Agg, CsvToolsError, DatasetSchema

APP = "csv-dashboard"
ROW_LIMIT = 100  # table rows per dataset sent with the UI
MAX_GROUP_VALUES = 20  # a group-by column needs 2..20 distinct values
BLANK = "(blank)"  # chart label for the group of null cells

app = FastMCPApp(APP)


class Kpis(TypedDict):
    rows: int
    mean: float | None
    median: float | None
    min: float | int | None
    max: float | int | None


class ChartPoint(TypedDict):
    group: str
    value: float | int | None


class DashboardView(TypedDict):
    dataset: str
    by: str
    column: str | None
    agg: Agg
    label: str
    kpis: Kpis
    groups: list[ChartPoint]


def _state_key(dataset: str) -> str:
    """A state key safe inside a Prefab expression (``{{ ds_people.kpis.mean }}``)."""
    return "ds_" + re.sub(r"\W", "_", dataset)


def _choices(dataset: str, schema: DatasetSchema) -> tuple[list[str], list[str]]:
    """The dataset's group-by candidates and numeric (metric) columns, in column order."""
    group_cols, numeric_cols = [], []
    for col in schema["columns"]:
        name = col["name"]
        if col["type"] in ("int", "float"):
            if not name.lower().endswith("id"):
                numeric_cols.append(name)
        elif col["type"] in ("str", "bool"):
            distinct = csvtools.column_stats(dataset, name)["distinct"]
            if 2 <= distinct <= MAX_GROUP_VALUES and distinct < schema["rows"]:
                group_cols.append(name)
    return group_cols, numeric_cols


def _label(group: object) -> str:
    """A chart label for a group value; null cells form their own group."""
    return BLANK if group is None else str(group)


def _view(dataset: str, by: str, column: str | None, agg: Agg = "mean") -> DashboardView:
    if column is None:
        agg = "count"
    groups = csvtools.group_by(dataset, by, agg=agg, column=column)
    rows = csvtools.count(dataset)
    if column is not None:
        stats = csvtools.column_stats(dataset, column)
        if stats["mean"] is None:
            raise CsvToolsError(f"Column {column!r} is not numeric")
        kpis = Kpis(rows=rows, mean=stats["mean"], median=stats["median"],
                    min=stats["min"], max=stats["max"])  # fmt: skip
        label = f"{agg} {column}"
    else:
        kpis = Kpis(rows=rows, mean=None, median=None, min=None, max=None)
        label = "rows"
    return DashboardView(
        dataset=dataset,
        by=by,
        column=column,
        agg=agg,
        label=label,
        kpis=kpis,
        groups=[ChartPoint(group=_label(g["group"]), value=g["value"]) for g in groups],
    )


@app.tool()
def dashboard_view(
    dataset: str, by: str, column: str | None = None, agg: Agg = "mean"
) -> DashboardView:
    """Recompute one dashboard tab: KPIs for `column`, and `agg` of `column` per `by` group.

    Args:
        dataset: Dataset name, e.g. "people".
        by: Column to group by, e.g. "department".
        column: Numeric column for the KPIs and chart, e.g. "salary". None charts row counts.
        agg: "sum", "mean", "median", "min" or "max" ("count" if `column` is None).
    """
    try:
        return _view(dataset, by, column, agg)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc


def _fmt(x: Any) -> str:
    if isinstance(x, float):
        return f"{x:,.2f}"
    if isinstance(x, int) and not isinstance(x, bool):
        return f"{x:,}"
    return str(x)


def _tab(dataset: str, schema: DatasetSchema, group_cols: list[str], numeric_cols: list[str]):
    """One dataset's tab. Must be called inside a ``Tabs`` context."""
    key = _state_key(dataset)
    refresh = CallTool(
        "dashboard_view",
        arguments={"dataset": dataset, "by": Rx(f"{key}_by"), "column": Rx(f"{key}_column")},
        on_success=SetState(key, RESULT),
        on_error=ShowToast(ERROR, variant="error"),
    )
    column = Rx(f"{key}.column")
    with Tab(dataset, value=dataset), Column(gap=4, css_class="pt-4"):
        with Grid(columns=4, gap=4):
            MetricTile(label="Rows", value=Rx(f"{key}.kpis.rows"))
            MetricTile(label="Mean", value=Rx(f"{key}.kpis.mean"), description=column)
            MetricTile(label="Median", value=Rx(f"{key}.kpis.median"), description=column)
            MetricTile(label="Max", value=Rx(f"{key}.kpis.max"), description=column)
        with Row(gap=4, align="center"):
            Text("Group by", css_class="text-sm text-muted-foreground")
            with Select(name=f"{key}_by", css_class="w-48", on_change=refresh):
                for col in group_cols:
                    SelectOption(value=col, label=col)
            if numeric_cols:
                Text("Metric", css_class="text-sm text-muted-foreground")
                with Select(name=f"{key}_column", css_class="w-48", on_change=refresh):
                    for col in numeric_cols:
                        SelectOption(value=col, label=col)
        Muted(Rx(f"{key}.label"))
        BarChart(
            data=Rx(f"{key}.groups"),
            series=[ChartSeries(data_key="value", label="value")],
            x_axis="group",
            show_legend=False,
        )
        DataTable(
            columns=[
                DataTableColumn(key=c["name"], header=c["name"], sortable=True)
                for c in schema["columns"]
            ],
            rows=Rx(f"{key}_rows"),
            search=True,
            paginated=True,
            page_size=10,
        )


def _app_result(prefab_app: PrefabApp, summary: str) -> ToolResult:
    """A UI result with a text summary for the model.

    ``ToolResult(structured_content=PrefabApp(...))`` serializes the UI *without* the app's
    name, so ``CallTool("dashboard_view")`` isn't addressed by identity and isn't renamed when
    this server is mounted under a namespace (fastmcp 4.2.6). Serializing it here with the app
    name fixes that. ``_prefab_to_json`` is private: ``tests/test_csv_dashboard.py`` has a mount
    test that fails if it changes.
    """
    from fastmcp.tools.base import _prefab_to_json

    return ToolResult(
        content=summary,
        structured_content=_prefab_to_json(prefab_app, fastmcp_app_name=APP),
    )


@app.ui(title="CSV dashboard")
def csv_dashboard(dataset: str | None = None) -> ToolResult:
    """Open an interactive dashboard over the CSV datasets: KPI tiles, a chart and a table per
    dataset, with pickers for the group-by and metric columns.

    Args:
        dataset: The dataset whose tab opens first (default: the first dataset).
    """
    try:
        datasets = [d["name"] for d in csvtools.list_datasets()]
        if not datasets:
            raise CsvToolsError(f"No datasets in {csvtools.data_dir()}")
        if dataset is not None and dataset not in datasets:
            raise CsvToolsError(f"Unknown dataset {dataset!r}. Datasets: {', '.join(datasets)}")

        state: dict[str, Any] = {}
        tabs: list[tuple[str, DatasetSchema, list[str], list[str]]] = []
        lines: list[str] = []
        for ds in datasets:
            schema = csvtools.describe(ds)
            group_cols, numeric_cols = _choices(ds, schema)
            if not group_cols:
                lines.append(f"- {ds}: {schema['rows']} rows (no column to group by; skipped)")
                continue
            by = group_cols[0]
            column = numeric_cols[-1] if numeric_cols else None  # totals tend to come last
            view = _view(ds, by, column)
            key = _state_key(ds)
            state[key] = view
            state[f"{key}_by"] = by
            state[f"{key}_column"] = column
            state[f"{key}_rows"] = csvtools.filter_rows(ds, limit=ROW_LIMIT)["rows"]
            tabs.append((ds, schema, group_cols, numeric_cols))
            top = view["groups"][0] if view["groups"] else None
            line = f"- {ds}: {schema['rows']} rows; {view['label']} by {by}"
            if column is not None:
                line += f" (overall mean {_fmt(view['kpis']['mean'])}"
                line += f"; top {top['group']} {_fmt(top['value'])})" if top else ")"
            lines.append(line)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc
    if not tabs:
        raise ToolError("No dataset has a column to group by")

    first = dataset if dataset in {t[0] for t in tabs} else tabs[0][0]
    with Column(gap=4, css_class="p-6") as view:
        Heading("CSV dashboard")
        with Tabs(value=first):
            for args in tabs:
                _tab(*args)

    summary = "CSV dashboard rendered for the user (one tab per dataset):\n" + "\n".join(lines)
    return _app_result(PrefabApp(title="CSV dashboard", view=view, state=state), summary)


mcp = FastMCP(
    "csv-dashboard",
    instructions=(
        "csv_dashboard opens an interactive dashboard over the CSV datasets for the user. The "
        "result text summarises what it shows. dashboard_view is called by the dashboard UI."
    ),
    providers=[app],
)


if __name__ == "__main__":
    mcp.run()
