"""CSV analysis toolkit over the datasets in a data folder.

Plain Python (stdlib ``csv`` + ``statistics``), no FastMCP imports: ``csv_server`` wires
these functions up by hand, and Stage 03 generates a server from them automatically.
``__all__`` lists exactly the functions meant to become tools.

A *dataset* is a ``<name>.csv`` file directly inside the data folder: ``$OC_FASTMCP_DATA_DIR``
if set, else ``<repo>/data``. Column types are inferred (int, float, bool, date, str); blank
cells are nulls. Dates stay ISO ``YYYY-MM-DD`` strings, which sort correctly.

Row filters (``where``) are a list of conditions, all of which must hold, e.g.
``[{"column": "department", "op": "eq", "value": "Sales"}, {"column": "salary", "op": "gt",
"value": 50000}]``. Text comparisons ignore case. A null cell fails every op except
``is_null``.
"""

import csv
import os
import re
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict

from oc_fastmcp.lib.paths import find_repo_root

__all__ = [
    "column_stats",
    "compare_groups",
    "count",
    "describe",
    "filter_rows",
    "find_and_summarise",
    "group_by",
    "list_datasets",
    "profile_dataset",
    "search_by_name",
    "top_n",
]

DATA_DIR_ENV = "OC_FASTMCP_DATA_DIR"
DEFAULT_LIMIT = 20

Op = Literal[
    "eq", "ne", "lt", "le", "gt", "ge", "contains", "startswith", "in", "is_null", "not_null"
]
Scalar = str | int | float | bool
ColumnType = Literal["int", "float", "bool", "date", "str"]
Agg = Literal["count", "sum", "mean", "median", "min", "max"]
SearchMode = Literal["contains", "exact", "regex"]
Row = dict[str, Any]


class Condition(TypedDict):
    """One row filter: column, op, value. The value is a list for "in" and is omitted for
    "is_null" / "not_null"."""

    column: str
    op: Op
    value: NotRequired[Scalar | list[Scalar] | None]


class DatasetInfo(TypedDict):
    name: str
    rows: int
    columns: list[str]


class ColumnInfo(TypedDict):
    name: str
    type: ColumnType
    nulls: int


class DatasetSchema(TypedDict):
    name: str
    rows: int
    columns: list[ColumnInfo]


class ValueCount(TypedDict):
    value: Scalar
    count: int


class ColumnStats(TypedDict):
    column: str
    type: ColumnType
    count: int
    nulls: int
    distinct: int
    min: Scalar | None
    max: Scalar | None
    mean: float | None
    median: float | None
    stdev: float | None
    most_common: list[ValueCount]


class RowsResult(TypedDict):
    total: int
    rows: list[Row]


class GroupValue(TypedDict):
    group: Scalar | None
    value: float | int | None


class GroupStats(TypedDict):
    group: Scalar | None
    count: int
    mean: float | None
    median: float | None
    min: float | int | None
    max: float | int | None


class Profile(TypedDict):
    name: str
    rows: int
    columns: list[ColumnStats]
    sample: list[Row]


class SearchSummary(TypedDict):
    query: str
    column: str
    matches: int
    sample: list[Row]
    stats: list[ColumnStats]


class GroupComparison(TypedDict):
    by: str
    column: str
    groups: list[GroupStats]
    overall: GroupStats


class CsvToolsError(ValueError):
    """Bad input: unknown dataset or column, wrong filter, wrong column type."""


# --------------------------------------------------------------------------- loading


def data_dir() -> Path:
    """The folder holding the datasets (read from the environment on every call)."""
    env = os.environ.get(DATA_DIR_ENV)
    return Path(env) if env else find_repo_root() / "data"


@dataclass
class _Table:
    name: str
    columns: list[str]
    types: dict[str, ColumnType]
    rows: list[Row]


_cache: dict[Path, tuple[float, _Table]] = {}
_INT = re.compile(r"^[+-]?\d+$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_BOOLS = {"true": True, "false": False}


def _infer(values: list[str]) -> ColumnType:
    present = [v for v in values if v != ""]
    if not present:
        return "str"
    if all(_INT.match(v) for v in present):
        return "int"
    try:
        for v in present:
            float(v)
        return "float"
    except ValueError:
        pass
    if all(v.lower() in _BOOLS for v in present):
        return "bool"
    if all(_DATE.match(v) for v in present):
        return "date"
    return "str"


def _convert(value: str, kind: ColumnType) -> Scalar | None:
    if value == "":
        return None
    if kind == "int":
        return int(value)
    if kind == "float":
        return float(value)
    if kind == "bool":
        return _BOOLS[value.lower()]
    return value


def _datasets() -> dict[str, Path]:
    root = data_dir()
    return {p.stem: p for p in sorted(root.glob("*.csv"))} if root.is_dir() else {}


def _load(dataset: str) -> _Table:
    files = _datasets()
    path = files.get(dataset)
    if path is None:
        raise CsvToolsError(
            f"Unknown dataset {dataset!r}. Available: {', '.join(files) or '(none)'}"
        )
    mtime = path.stat().st_mtime
    cached = _cache.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        raw = [row + [""] * (len(header) - len(row)) for row in reader if row]
    types = {col: _infer([r[i] for r in raw]) for i, col in enumerate(header)}
    rows = [{col: _convert(r[i], types[col]) for i, col in enumerate(header)} for r in raw]
    table = _Table(dataset, header, types, rows)
    _cache[path] = (mtime, table)
    return table


def _check_column(table: _Table, column: str) -> ColumnType:
    if column not in table.types:
        raise CsvToolsError(
            f"Unknown column {column!r} in {table.name!r}. Columns: {', '.join(table.columns)}"
        )
    return table.types[column]


def _numeric(table: _Table, column: str) -> None:
    if _check_column(table, column) not in ("int", "float"):
        raise CsvToolsError(
            f"Column {column!r} is {table.types[column]}, not numeric. Numeric columns: "
            + ", ".join(c for c in table.columns if table.types[c] in ("int", "float"))
        )


# --------------------------------------------------------------------------- filtering


def _coerce(table: _Table, column: str, value: Any) -> Any:
    kind = table.types[column]
    if value is None or kind in ("str", "date"):
        return value if value is None else str(value)
    try:
        if kind == "bool":
            return value if isinstance(value, bool) else _BOOLS[str(value).lower()]
        return int(value) if kind == "int" else float(value)
    except (KeyError, ValueError):
        raise CsvToolsError(f"Value {value!r} does not fit {kind} column {column!r}") from None


def _fold(v: Any) -> Any:
    return v.casefold() if isinstance(v, str) else v


def _predicate(table: _Table, cond: Condition):
    if not isinstance(cond, dict) or "column" not in cond or "op" not in cond:
        raise CsvToolsError(f"Each condition needs 'column' and 'op', got {cond!r}")
    column, op = cond["column"], cond["op"]
    _check_column(table, column)
    if op == "is_null":
        return lambda row: row[column] is None
    if op == "not_null":
        return lambda row: row[column] is not None
    if "value" not in cond:
        raise CsvToolsError(f"Op {op!r} needs a 'value' (column {column!r})")
    raw = cond["value"]
    if op == "in":
        if not isinstance(raw, list):
            raise CsvToolsError(f"Op 'in' needs a list value, got {raw!r}")
        wanted = {_fold(_coerce(table, column, v)) for v in raw}
        return lambda row: row[column] is not None and _fold(row[column]) in wanted
    if op in ("contains", "startswith"):
        needle = str(raw).casefold()
        test = str.__contains__ if op == "contains" else str.startswith
        return lambda row: row[column] is not None and test(str(row[column]).casefold(), needle)
    value = _fold(_coerce(table, column, raw))
    compare = {
        "eq": lambda a: a == value,
        "ne": lambda a: a != value,
        "lt": lambda a: a < value,
        "le": lambda a: a <= value,
        "gt": lambda a: a > value,
        "ge": lambda a: a >= value,
    }.get(op)
    if compare is None:
        raise CsvToolsError(f"Unknown op {op!r}. Ops: {', '.join(Op.__args__)}")
    return lambda row: row[column] is not None and compare(_fold(row[column]))


def _filter(table: _Table, where: list[Condition] | None) -> list[Row]:
    if not where:
        return table.rows
    predicates = [_predicate(table, c) for c in where]
    return [row for row in table.rows if all(p(row) for p in predicates)]


# --------------------------------------------------------------------------- stats


def _round(x: float | None) -> float | None:
    return None if x is None else round(x, 2)


def _stats(table: _Table, column: str, rows: list[Row]) -> ColumnStats:
    kind = table.types[column]
    values = [r[column] for r in rows if r[column] is not None]
    numeric = kind in ("int", "float") and values
    common = [] if numeric else Counter(values).most_common(5)
    return ColumnStats(
        column=column,
        type=kind,
        count=len(values),
        nulls=len(rows) - len(values),
        distinct=len(set(values)),
        min=min(values) if values else None,
        max=max(values) if values else None,
        mean=_round(statistics.fmean(values)) if numeric else None,
        median=_round(statistics.median(values)) if numeric else None,
        stdev=_round(statistics.stdev(values)) if numeric and len(values) > 1 else None,
        most_common=[ValueCount(value=v, count=n) for v, n in common],
    )


def _group_stats(group: Scalar | None, values: list[float | int]) -> GroupStats:
    return GroupStats(
        group=group,
        count=len(values),
        mean=_round(statistics.fmean(values)) if values else None,
        median=_round(statistics.median(values)) if values else None,
        min=min(values) if values else None,
        max=max(values) if values else None,
    )


def _matches(table: _Table, column: str, query: str, mode: SearchMode) -> list[Row]:
    _check_column(table, column)
    if mode == "regex":
        try:
            pattern = re.compile(query, re.IGNORECASE)
        except re.error as exc:
            raise CsvToolsError(f"Invalid regex {query!r}: {exc}") from None
        return [r for r in table.rows if r[column] is not None and pattern.search(str(r[column]))]
    q = query.casefold()
    if mode == "exact":
        return [r for r in table.rows if r[column] is not None and str(r[column]).casefold() == q]
    if mode == "contains":
        return [r for r in table.rows if r[column] is not None and q in str(r[column]).casefold()]
    raise CsvToolsError(f"Unknown mode {mode!r}. Modes: contains, exact, regex")


# --------------------------------------------------------------------------- single tools


def list_datasets() -> list[DatasetInfo]:
    """List the available CSV datasets with their row counts and column names."""
    result = []
    for name in _datasets():
        table = _load(name)
        result.append(DatasetInfo(name=name, rows=len(table.rows), columns=table.columns))
    return result


def describe(dataset: str) -> DatasetSchema:
    """Describe a dataset's schema: row count, and each column's inferred type and null count.

    Args:
        dataset: Dataset name, e.g. "people" (see list_datasets).
    """
    table = _load(dataset)
    columns = [
        ColumnInfo(name=c, type=table.types[c], nulls=sum(r[c] is None for r in table.rows))
        for c in table.columns
    ]
    return DatasetSchema(name=dataset, rows=len(table.rows), columns=columns)


def search_by_name(
    dataset: str,
    query: str,
    column: str = "name",
    mode: SearchMode = "contains",
    limit: int = DEFAULT_LIMIT,
) -> RowsResult:
    """Find rows whose text column matches a query (case-insensitive).

    Args:
        dataset: Dataset name, e.g. "people".
        query: Text to look for, e.g. "an".
        column: Column to search in.
        mode: "contains" (substring), "exact" (whole value) or "regex".
        limit: Maximum rows to return; `total` still counts every match.
    """
    rows = _matches(_load(dataset), column, query, mode)
    return RowsResult(total=len(rows), rows=rows[:limit])


def count(dataset: str, where: list[Condition] | None = None) -> int:
    """Count the rows of a dataset, optionally only those matching a filter.

    Args:
        dataset: Dataset name, e.g. "sales".
        where: Conditions that must all hold, e.g. [{"column": "region", "op": "eq", "value": "North"}].
    """
    return len(_filter(_load(dataset), where))


def column_stats(dataset: str, column: str, where: list[Condition] | None = None) -> ColumnStats:
    """Summary statistics for one column: count, nulls, distinct, min, max, and mean, median and
    stdev for numeric columns (most common values for the others).

    Args:
        dataset: Dataset name, e.g. "people".
        column: Column to summarise, e.g. "salary".
        where: Optional conditions selecting the rows to include.
    """
    table = _load(dataset)
    _check_column(table, column)
    return _stats(table, column, _filter(table, where))


def filter_rows(
    dataset: str,
    where: list[Condition] | None = None,
    columns: list[str] | None = None,
    limit: int = DEFAULT_LIMIT,
) -> RowsResult:
    """Return the rows matching a filter, optionally only some columns.

    Args:
        dataset: Dataset name, e.g. "people".
        where: Conditions that must all hold, e.g. [{"column": "salary", "op": "gt", "value": 90000}].
        columns: Columns to include (default: all).
        limit: Maximum rows to return; `total` still counts every match.
    """
    table = _load(dataset)
    for c in columns or []:
        _check_column(table, c)
    rows = _filter(table, where)
    picked = [{c: r[c] for c in columns} for r in rows[:limit]] if columns else rows[:limit]
    return RowsResult(total=len(rows), rows=picked)


def group_by(
    dataset: str,
    by: str,
    agg: Agg = "count",
    column: str | None = None,
    where: list[Condition] | None = None,
) -> list[GroupValue]:
    """Group rows by a column and aggregate each group, largest value first.

    Args:
        dataset: Dataset name, e.g. "sales".
        by: Column to group by, e.g. "region".
        agg: "count" (rows per group) or "sum", "mean", "median", "min", "max" of `column`.
        column: Numeric column to aggregate (required unless agg is "count").
        where: Optional conditions selecting the rows to include.
    """
    table = _load(dataset)
    _check_column(table, by)
    if agg != "count":
        if column is None:
            raise CsvToolsError(f"agg={agg!r} needs a numeric `column`")
        _numeric(table, column)
    groups: dict[Any, list[Row]] = {}
    for row in _filter(table, where):
        groups.setdefault(row[by], []).append(row)
    funcs = {
        "sum": sum,
        "mean": statistics.fmean,
        "median": statistics.median,
        "min": min,
        "max": max,
    }
    if agg != "count" and agg not in funcs:
        raise CsvToolsError(f"Unknown agg {agg!r}. Aggs: count, {', '.join(funcs)}")
    result = []
    for key, rows in groups.items():
        if agg == "count":
            value: float | int | None = len(rows)
        else:
            values = [r[column] for r in rows if r[column] is not None]
            value = _round(funcs[agg](values)) if values else None
        result.append(GroupValue(group=key, value=value))
    return sorted(result, key=lambda g: (g["value"] is None, -(g["value"] or 0), str(g["group"])))


def top_n(
    dataset: str,
    column: str,
    n: int = 5,
    ascending: bool = False,
    where: list[Condition] | None = None,
) -> list[Row]:
    """The rows with the largest (or smallest) values in a column; nulls are skipped.

    Args:
        dataset: Dataset name, e.g. "people".
        column: Column to rank by, e.g. "salary".
        n: Number of rows to return.
        ascending: True for the smallest values instead.
        where: Optional conditions selecting the rows to rank.
    """
    table = _load(dataset)
    _check_column(table, column)
    rows = [r for r in _filter(table, where) if r[column] is not None]
    return sorted(rows, key=lambda r: r[column], reverse=not ascending)[:n]


# --------------------------------------------------------------------------- workflow tools


def profile_dataset(dataset: str, sample: int = 5) -> Profile:
    """Profile a whole dataset in one call: row count, statistics for every column, and
    the first few rows.

    Args:
        dataset: Dataset name, e.g. "people".
        sample: Number of sample rows to include.
    """
    table = _load(dataset)
    return Profile(
        name=dataset,
        rows=len(table.rows),
        columns=[_stats(table, c, table.rows) for c in table.columns],
        sample=table.rows[:sample],
    )


def find_and_summarise(
    dataset: str, query: str, column: str = "name", mode: SearchMode = "contains"
) -> SearchSummary:
    """Search a text column, then summarise every numeric column over the matching rows.

    Args:
        dataset: Dataset name, e.g. "people".
        query: Text to look for, e.g. "an".
        column: Column to search in.
        mode: "contains" (substring), "exact" (whole value) or "regex".
    """
    table = _load(dataset)
    rows = _matches(table, column, query, mode)
    numeric = [c for c in table.columns if table.types[c] in ("int", "float")]
    return SearchSummary(
        query=query,
        column=column,
        matches=len(rows),
        sample=rows[:5],
        stats=[_stats(table, c, rows) for c in numeric],
    )


def compare_groups(dataset: str, by: str, column: str) -> GroupComparison:
    """Compare a numeric column across the groups of another column (count, mean, median,
    min, max per group, highest mean first), with the overall figures for reference.

    Args:
        dataset: Dataset name, e.g. "sales".
        by: Column to group by, e.g. "region".
        column: Numeric column to compare, e.g. "amount".
    """
    table = _load(dataset)
    _check_column(table, by)
    _numeric(table, column)
    groups: dict[Any, list[float | int]] = {}
    for row in table.rows:
        groups.setdefault(row[by], [])
        if row[column] is not None:
            groups[row[by]].append(row[column])
    stats = [_group_stats(key, values) for key, values in groups.items()]
    stats.sort(key=lambda g: (g["mean"] is None, -(g["mean"] or 0), str(g["group"])))
    everything = [v for values in groups.values() for v in values]
    return GroupComparison(
        by=by, column=column, groups=stats, overall=_group_stats(None, everything)
    )
