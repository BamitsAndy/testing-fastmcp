"""Stage 08 lab: CSV tools that ask the user (elicitation), on both MCP protocol eras.

Run (writes need a scratch copy, see hil_seed.py):
    uv run python experiments/08_hil/hil_seed.py --reset
    OC_FASTMCP_DATA_DIR=.cache/hil_data uv run fastmcp run experiments/08_hil/hil_server.py \
        --transport http --port 8765

Experiments:
1. delete_rows: confirm (bool) showing the match count; act only on accept + yes.
2. search_by_name without `column`: ask which text column (titled options).
3. append_row without `row`: ask for the new row's fields (a Pydantic model form).
hil_probe reports the era and elicitation capability the client negotiated.

When the client can't be asked, writes fail closed: nothing changes and the result is a dry run.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict

from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import InputRequiredResult

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling lab modules under `fastmcp run`

import hil_write
from hil_ask import Answer, ask, client_can_elicit, is_modern, protocol_version

from oc_fastmcp.lib import csvtools
from oc_fastmcp.lib.csvtools import Condition, CsvToolsError, Row, SearchMode
from oc_fastmcp.servers.csv_server import READ_ONLY, _tool_errors

Outcome = Literal["done", "declined", "cancelled", "rejected", "dry_run", "stale", "no_match"]


class WriteResult(TypedDict):
    outcome: Outcome
    dataset: str
    matched: int
    changed: int
    note: str
    row: NotRequired[Row]


class ColumnSearch(TypedDict):
    column: str
    total: int
    rows: list[Row]


mcp = FastMCP(
    "hil",
    instructions=(
        "Lab server for human-in-the-loop CSV edits. delete_rows and append_row ask the user to "
        "confirm before changing anything; report their outcome to the user as is. If the outcome "
        "is dry_run, the client can't show prompts: tell the user, don't retry."
    ),
)

for _fn in (csvtools.list_datasets, csvtools.count):
    mcp.tool(_tool_errors(_fn), annotations=READ_ONLY)


def _csv(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc


def where_text(where: list[Condition]) -> str:
    return " and ".join(f"{c['column']} {c['op']} {c.get('value')!r}" for c in where)


def _label(row: Row) -> str:
    """A short label for a sample row: its first text value, else the whole row."""
    text = next((v for v in row.values() if isinstance(v, str)), None)
    return text if text is not None else json.dumps(row, default=str)


def _refusal(answer: Answer) -> tuple[Outcome, str] | None:
    """The outcome for anything except accept + yes, or None to go ahead."""
    if answer.action == "unsupported":
        return "dry_run", f"Nothing changed: {answer.note}."
    if answer.action == "decline":
        return "declined", "Nothing changed: the user declined."
    if answer.action == "cancel":
        return "cancelled", "Nothing changed: the user cancelled."
    if answer.data is False:
        return "rejected", "Nothing changed: the user answered no."
    return None


@mcp.tool(
    tags={"self-guarded"},
    annotations={"destructiveHint": True, "readOnlyHint": False, "idempotentHint": False},
)
async def delete_rows(
    dataset: str, where: list[Condition], ctx: Context
) -> WriteResult | InputRequiredResult:
    """Delete the rows matching every condition, after the user confirms.

    The user sees how many rows match and a few examples. Nothing is deleted unless they
    accept; if the data changes while they decide, nothing is deleted either.

    Args:
        dataset: Dataset name, e.g. "people".
        where: Conditions that must all hold, e.g. [{"column": "department", "op": "eq",
            "value": "Finance"}]. At least one is required.
    """
    preview = _csv(hil_write.preview_delete, dataset, where)
    matched, total = preview["matched"], preview["total"]

    def result(outcome: Outcome, note: str, changed: int = 0) -> WriteResult:
        return WriteResult(
            outcome=outcome, dataset=dataset, matched=matched, changed=changed, note=note
        )

    if matched == 0:
        return result("no_match", "No rows match; nothing to delete.")
    examples = ", ".join(_label(r) for r in preview["sample"])
    message = (
        f"Delete {matched} of {total} rows from {dataset} where {where_text(where)}? "
        f"e.g. {examples}{', ...' if matched > len(preview['sample']) else ''}"
    )
    answer = await ask(
        ctx,
        "confirm_delete",
        message,
        bool,
        state=hil_write.fingerprint(dataset, where),
        response_title="Delete these rows?",
    )
    if isinstance(answer, InputRequiredResult):
        return answer
    if refusal := _refusal(answer):
        outcome, note = refusal
        if outcome == "dry_run":
            note += f" Would delete {matched} of {total} rows."
        return result(outcome, note)
    if hil_write.fingerprint(dataset, where) != answer.state:
        return result("stale", "Nothing changed: the data changed while waiting for the user.")
    deleted = _csv(hil_write.delete_rows, dataset, where)
    return result("done", f"Deleted {deleted} rows; {total - deleted} remain.", deleted)


@mcp.tool(annotations=READ_ONLY)
async def search_by_name(
    dataset: str,
    query: str,
    ctx: Context,
    column: str | None = None,
    mode: SearchMode = "contains",
    limit: int = csvtools.DEFAULT_LIMIT,
) -> ColumnSearch | InputRequiredResult:
    """Find rows whose text column matches a query (case-insensitive).

    Leave `column` out to have the user pick one of the dataset's text columns.

    Args:
        dataset: Dataset name, e.g. "people".
        query: Text to look for, e.g. "an".
        column: Column to search in. Omit it to ask the user.
        mode: "contains" (substring), "exact" (whole value) or "regex".
        limit: Maximum rows to return; `total` still counts every match.
    """
    if column is None:
        schema = _csv(csvtools.describe, dataset)
        text = [c["name"] for c in schema["columns"] if c["type"] == "str"]
        if not text:
            raise ToolError(f"{dataset!r} has no text columns to search.")
        if len(text) == 1:
            column = text[0]
        else:
            example = _csv(csvtools.filter_rows, dataset, limit=1)["rows"]
            options = {c: {"title": f"{c} (e.g. {example[0][c]})" if example else c} for c in text}
            answer = await ask(
                ctx,
                "column",
                f"Search {dataset} for {query!r} in which column?",
                options,
                response_title="Column",
            )
            if isinstance(answer, InputRequiredResult):
                return answer
            if answer.action == "cancel":
                raise ToolError("Search cancelled by the user.")
            if answer.action == "accept":
                column = answer.data
            elif "name" in text:
                column = "name"  # declined or can't ask: the usual default
            else:
                raise ToolError(f"No column chosen. Pass column= one of: {', '.join(text)}")
    rows = _csv(csvtools.search_by_name, dataset, query, column, mode, limit)
    return ColumnSearch(column=column, total=rows["total"], rows=rows["rows"])


@mcp.tool(
    tags={"self-guarded"},
    annotations={"destructiveHint": False, "readOnlyHint": False, "idempotentHint": False},
)
async def append_row(
    dataset: str, ctx: Context, row: dict[str, Any] | None = None
) -> WriteResult | InputRequiredResult:
    """Append one row, with the user's consent.

    Without `row`, the user fills in a form with the dataset's fields. With `row`, the values
    are validated and the user confirms them. The id column is assigned automatically.

    Args:
        dataset: Dataset name, e.g. "people".
        row: Column values for the new row, e.g. {"name": "Ana Lopez", ...}. Omit to ask.
    """

    def result(outcome: Outcome, note: str, stored: Row | None = None) -> WriteResult:
        out = WriteResult(
            outcome=outcome, dataset=dataset, matched=0, changed=int(stored is not None), note=note
        )
        if stored is not None:
            out["row"] = stored
        return out

    auto = _csv(hil_write.auto_column, dataset)
    if row is None:
        model = _csv(hil_write.row_model, dataset)
        answer = await ask(
            ctx,
            "new_row",
            f"New row for {dataset}" + (f" ({auto} is assigned automatically)." if auto else "."),
            model,
        )
        if isinstance(answer, InputRequiredResult):
            return answer
        if refusal := _refusal(answer):
            outcome, note = refusal
            if outcome == "dry_run":
                note += " Pass `row` with the values instead."
            return result(outcome, note)
        values = answer.data
    else:
        values = _csv(hil_write.validate_row, dataset, row)
        shown = json.dumps(values, default=str)
        answer = await ask(
            ctx,
            "confirm_append",
            f"Append this row to {dataset}? {shown}",
            bool,
            response_title="Append this row?",
        )
        if isinstance(answer, InputRequiredResult):
            return answer
        if refusal := _refusal(answer):
            outcome, note = refusal
            if outcome == "dry_run":
                note += f" Would append {shown}."
            return result(outcome, note)
    stored = _csv(hil_write.append_row, dataset, values)
    key = f" as {auto}={stored[auto]}" if auto else ""
    return result("done", f"Appended 1 row to {dataset}{key}.", stored)


@mcp.tool(annotations=READ_ONLY)
def hil_probe(ctx: Context) -> dict[str, Any]:
    """Report how this client can be asked questions: protocol era, elicitation capability,
    and which path the write tools would take."""
    session = ctx.session if ctx.request_context else None
    caps = session.client_capabilities if session else None
    info = session.client_params.client_info if session and session.client_params else None
    if not client_can_elicit(ctx):
        path = "none: writes return dry runs"
    elif is_modern(ctx):
        path = "guard pattern (InputRequiredResult rounds)"
    else:
        path = "push (ctx.elicit)"
    elicitation = caps.elicitation if caps else None
    return {
        "protocol_version": protocol_version(ctx),
        "client": f"{info.name} {info.version}" if info else None,
        "elicitation": elicitation.model_dump(exclude_none=True) if elicitation else None,
        "path": path,
    }


if __name__ == "__main__":
    mcp.run()
