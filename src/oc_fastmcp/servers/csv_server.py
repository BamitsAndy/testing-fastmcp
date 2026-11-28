"""Hand-wired FastMCP server over the CSV toolkit (``oc_fastmcp.lib.csvtools``).

Run: uv run fastmcp run src/oc_fastmcp/servers/csv_server.py [--transport http --port 8765]

- Single tools: the library functions, registered one by one (read-only, tagged "single").
- Workflow tools: multi-step wrappers with logging and progress (tagged "workflow").
- Resources: csv://datasets, csv://{dataset}/schema, csv://{dataset}/sample.
- Prompt: analyse_dataset.
Datasets come from ``$OC_FASTMCP_DATA_DIR`` or ``<repo>/data``.
"""

import csv
import functools
import io
from collections.abc import Callable

from fastmcp import Context, FastMCP
from fastmcp.exceptions import ResourceError, ToolError

from oc_fastmcp.lib import csvtools
from oc_fastmcp.lib.csvtools import (
    CsvToolsError,
    DatasetInfo,
    DatasetSchema,
    GroupComparison,
    Profile,
    SearchMode,
    SearchSummary,
)

READ_ONLY = {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}

mcp = FastMCP(
    "csv",
    instructions=(
        "Query and summarise CSV datasets. Start with list_datasets or describe. Single tools "
        "(count, filter_rows, column_stats, group_by, top_n, search_by_name) compose; workflow "
        "tools (profile_dataset, find_and_summarise, compare_groups) do common multi-step jobs "
        "in one call. Filters are lists of {column, op, value} conditions that must all hold."
    ),
)


def _tool_errors(fn: Callable) -> Callable:
    """Report CsvToolsError to the client as a clean ToolError (no server traceback)."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except CsvToolsError as exc:
            raise ToolError(str(exc)) from exc

    return wrapper


for _fn in (
    csvtools.list_datasets,
    csvtools.describe,
    csvtools.search_by_name,
    csvtools.count,
    csvtools.column_stats,
    csvtools.filter_rows,
    csvtools.group_by,
    csvtools.top_n,
):
    mcp.tool(_tool_errors(_fn), tags={"single"}, annotations=READ_ONLY)


@mcp.tool(tags={"workflow"}, annotations=READ_ONLY)
async def profile_dataset(dataset: str, ctx: Context, sample: int = 5) -> Profile:
    """Profile a whole dataset in one call: row count, statistics for every column, and
    the first few rows. Reports progress per column.

    Args:
        dataset: Dataset name, e.g. "people".
        sample: Number of sample rows to include.
    """
    try:
        schema = csvtools.describe(dataset)
        columns = [c["name"] for c in schema["columns"]]
        await ctx.info(f"Profiling {dataset}: {schema['rows']} rows, {len(columns)} columns")
        stats = []
        for i, column in enumerate(columns):
            await ctx.report_progress(i, len(columns), f"column {column}")
            stats.append(csvtools.column_stats(dataset, column))
        await ctx.report_progress(len(columns), len(columns), "done")
        rows = csvtools.filter_rows(dataset, limit=sample)["rows"]
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc
    return Profile(name=dataset, rows=schema["rows"], columns=stats, sample=rows)


@mcp.tool(tags={"workflow"}, annotations=READ_ONLY)
async def find_and_summarise(
    dataset: str, query: str, ctx: Context, column: str = "name", mode: SearchMode = "contains"
) -> SearchSummary:
    """Search a text column, then summarise every numeric column over the matching rows.

    Args:
        dataset: Dataset name, e.g. "people".
        query: Text to look for, e.g. "an".
        column: Column to search in.
        mode: "contains" (substring), "exact" (whole value) or "regex".
    """
    try:
        result = csvtools.find_and_summarise(dataset, query, column, mode)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc
    await ctx.info(f"{result['matches']} rows of {dataset} match {column} {mode} {query!r}")
    return result


@mcp.tool(tags={"workflow"}, annotations=READ_ONLY)
async def compare_groups(dataset: str, by: str, column: str, ctx: Context) -> GroupComparison:
    """Compare a numeric column across the groups of another column (count, mean, median,
    min, max per group, highest mean first), with the overall figures for reference.

    Args:
        dataset: Dataset name, e.g. "sales".
        by: Column to group by, e.g. "region".
        column: Numeric column to compare, e.g. "amount".
    """
    try:
        result = csvtools.compare_groups(dataset, by, column)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc
    await ctx.info(f"Compared {column} across {len(result['groups'])} {by} groups")
    return result


# --------------------------------------------------------------------------- resources


@mcp.resource("csv://datasets", mime_type="application/json")
def datasets_resource() -> list[DatasetInfo]:
    """All datasets with row counts and columns."""
    return csvtools.list_datasets()


@mcp.resource("csv://{dataset}/schema", mime_type="application/json")
def schema_resource(dataset: str) -> DatasetSchema:
    """A dataset's columns, inferred types and null counts."""
    try:
        return csvtools.describe(dataset)
    except CsvToolsError as exc:
        raise ResourceError(str(exc)) from exc


@mcp.resource("csv://{dataset}/sample", mime_type="text/csv")
def sample_resource(dataset: str) -> str:
    """The header and first 5 rows of a dataset, as CSV."""
    try:
        schema = csvtools.describe(dataset)
        rows = csvtools.filter_rows(dataset, limit=5)["rows"]
    except CsvToolsError as exc:
        raise ResourceError(str(exc)) from exc
    out = io.StringIO()
    writer = csv.DictWriter(
        out, fieldnames=[c["name"] for c in schema["columns"]], lineterminator="\n"
    )
    writer.writeheader()
    for row in rows:  # write bools as the source files do
        writer.writerow({k: str(v).lower() if isinstance(v, bool) else v for k, v in row.items()})
    return out.getvalue()


# --------------------------------------------------------------------------- prompts


@mcp.prompt
def analyse_dataset(dataset: str, question: str) -> str:
    """A recipe for answering a question about one dataset with the CSV tools."""
    return (
        f"Answer this question about the {dataset!r} dataset: {question}\n\n"
        "Steps:\n"
        f"1. Call describe(dataset={dataset!r}) to learn the columns and their types.\n"
        "2. Pick the smallest set of tools that answers it: count / filter_rows for selections, "
        "column_stats for one column, group_by or compare_groups for breakdowns, top_n for "
        "rankings, search_by_name for text lookups.\n"
        '3. Express filters as where=[{"column": ..., "op": ..., "value": ...}] '
        "(ops: eq ne lt le gt ge contains startswith in is_null not_null).\n"
        "4. Answer with the numbers you found and say which tool calls produced them."
    )


if __name__ == "__main__":
    mcp.run()
