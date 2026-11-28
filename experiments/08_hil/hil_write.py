"""Guarded CSV writes for the Stage 08 lab: delete matching rows, append one row.

Plain Python, no MCP. The tools in hil_server.py / hil_apps.py ask the user first; this module
only refuses to touch the seeded datasets in ``<repo>/data`` (a test checks they match their
generator). Point ``OC_FASTMCP_DATA_DIR`` at a scratch copy instead: ``hil_seed.py`` makes one
in ``.cache/hil_data``.

Rows are matched with csvtools' own filter (two private helpers, isolated in
``_matching_indexes``), so a delete removes exactly what ``count``/``filter_rows`` report.
Files are rewritten atomically (temp file + ``os.replace``) with the generator's CSV dialect
(LF line endings), so rows that stay are byte-identical.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import io
import json
import os
from pathlib import Path
from typing import Any, TypedDict

import pydantic

from oc_fastmcp.lib import csvtools
from oc_fastmcp.lib.csvtools import Condition, CsvToolsError, Row
from oc_fastmcp.lib.paths import find_repo_root

SAMPLE = 3
_TYPES: dict[str, type] = {
    "int": int,
    "float": float,
    "bool": bool,
    "date": datetime.date,
    "str": str,
}


class Preview(TypedDict):
    dataset: str
    matched: int
    total: int
    sample: list[Row]


def seeded_dir() -> Path:
    """The generator-checked datasets, which writes must never touch."""
    return find_repo_root() / "data"


def _writable(dataset: str) -> Path:
    """The dataset's file, or CsvToolsError if it's unknown or lives in the seeded data/ folder."""
    if csvtools.data_dir().resolve() == seeded_dir().resolve():
        raise CsvToolsError(
            "Writes are disabled on the seeded datasets in data/. Set OC_FASTMCP_DATA_DIR to a "
            "scratch copy (uv run python experiments/08_hil/hil_seed.py makes .cache/hil_data)."
        )
    csvtools.describe(dataset)  # raises CsvToolsError for an unknown dataset
    return csvtools._datasets()[dataset]


def _path(dataset: str) -> Path:
    csvtools.describe(dataset)
    return csvtools._datasets()[dataset]


def fingerprint(dataset: str, where: Any = None) -> str:
    """A short digest of the file's bytes and the request, to detect stale confirmations."""
    digest = hashlib.sha256(_path(dataset).read_bytes())
    digest.update(json.dumps(where, sort_keys=True, default=str).encode())
    return digest.hexdigest()[:16]


def preview_delete(dataset: str, where: list[Condition]) -> Preview:
    """What delete_rows would remove: match count, total rows and a few sample rows."""
    _require_where(where)
    rows = csvtools.filter_rows(dataset, where, limit=SAMPLE)
    return Preview(
        dataset=dataset,
        matched=rows["total"],
        total=csvtools.count(dataset),
        sample=rows["rows"],
    )


def _require_where(where: list[Condition] | None) -> None:
    if not where:
        raise CsvToolsError("A delete needs at least one condition in `where`.")


def _matching_indexes(dataset: str, where: list[Condition]) -> set[int]:
    """Positions (in file order, blank lines skipped) of the rows csvtools' filter matches."""
    table = csvtools._load(dataset)
    matched = {id(row) for row in csvtools._filter(table, where)}
    return {i for i, row in enumerate(table.rows) if id(row) in matched}


def _read_raw(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        return header, [row for row in reader if row]  # the same rows csvtools._load keeps


def _write_raw(path: Path, header: list[str], rows: list[list[str]]) -> None:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(buffer.getvalue(), encoding="utf-8", newline="")
    os.replace(tmp, path)
    csvtools._cache.pop(path, None)  # don't trust mtime granularity


def delete_rows(dataset: str, where: list[Condition]) -> int:
    """Delete every row matching all conditions. Returns the number of rows deleted."""
    path = _writable(dataset)
    _require_where(where)
    drop = _matching_indexes(dataset, where)
    if not drop:
        return 0
    header, raw = _read_raw(path)
    _write_raw(path, header, [row for i, row in enumerate(raw) if i not in drop])
    return len(drop)


def auto_column(dataset: str) -> str | None:
    """The first column, if it's an integer key with unique values (filled in on append)."""
    schema = csvtools.describe(dataset)
    first = schema["columns"][0]
    if first["type"] != "int" or first["nulls"]:
        return None
    stats = csvtools.column_stats(dataset, first["name"])
    return first["name"] if stats["distinct"] == schema["rows"] else None


def row_model(dataset: str) -> type[pydantic.BaseModel]:
    """A flat Pydantic model for a new row: one field per column except the auto key.

    Columns that have blanks are optional. Descriptions show an example value from the data.
    """
    schema = csvtools.describe(dataset)
    auto = auto_column(dataset)
    first = csvtools.filter_rows(dataset, limit=1)["rows"]
    example = first[0] if first else {}
    fields: dict[str, Any] = {}
    for col in schema["columns"]:
        name = col["name"]
        if name == auto:
            continue
        kind = _TYPES[col["type"]]
        info = pydantic.Field(
            default=None if col["nulls"] else ...,
            description=f"e.g. {example.get(name)!r}" if example.get(name) is not None else None,
        )
        fields[name] = (kind | None, info) if col["nulls"] else (kind, info)
    model_name = "".join(part.title() for part in dataset.replace("-", "_").split("_")) + "Row"
    return pydantic.create_model(model_name, **fields)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime.date):
        return value.isoformat()
    return str(value)


def validate_row(dataset: str, values: dict[str, Any] | pydantic.BaseModel) -> dict[str, Any]:
    """Check a new row's values against row_model; CsvToolsError on bad or unknown fields."""
    data = values.model_dump() if isinstance(values, pydantic.BaseModel) else dict(values)
    model = row_model(dataset)
    unknown = set(data) - set(model.model_fields)
    if unknown:
        raise CsvToolsError(
            f"Unknown column(s) for {dataset!r}: {', '.join(sorted(unknown))}. "
            f"Columns: {', '.join(model.model_fields)}"
        )
    try:
        return model.model_validate(data).model_dump()
    except pydantic.ValidationError as exc:
        raise CsvToolsError(f"Invalid row for {dataset!r}: {exc}") from exc


def append_row(dataset: str, values: dict[str, Any] | pydantic.BaseModel) -> Row:
    """Validate and append one row (the auto key gets max + 1). Returns the row as stored."""
    path = _writable(dataset)
    row = validate_row(dataset, values)
    auto = auto_column(dataset)
    if auto:
        stats = csvtools.column_stats(dataset, auto)
        row[auto] = int(stats["max"] or 0) + 1
    header, raw = _read_raw(path)
    raw.append([_cell(row.get(col)) for col in header])
    _write_raw(path, header, raw)
    return dict(csvtools._load(dataset).rows[-1])  # as csvtools reads it back
