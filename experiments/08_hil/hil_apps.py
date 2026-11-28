"""Stage 08 lab, experiment 4: human-in-the-loop through App UIs instead of elicitation.

Preview (writes go to the scratch copy):
    uv run python experiments/08_hil/hil_seed.py --reset
    OC_FASTMCP_DATA_DIR=.cache/hil_data uv run fastmcp dev apps experiments/08_hil/hil_apps.py --no-reload

- Stock ``Approval`` (``request_approval``) in front of ``delete_rows``. **Advisory:** the
  buttons only post "... — I selected: Approve" into the chat. The server never sees the
  decision, so ``delete_rows`` itself deletes at once and relies on the model having waited.
- Stock ``Choice`` (``choose``) for picking a dataset. Also just a chat message.
- A ``NewPerson`` form (``collect_newperson``). **Enforced:** its app-only ``add_person``
  backend validates the form and appends the row server-side. This is our own small app: the
  stock ``FormInput`` submits **no values** in fastmcp 4.2.6 + prefab-ui 0.21.1 (it passes
  ``on_submit=[CallTool(...)]``, a list, so prefab-ui never auto-fills the form fields;
  gotcha D in docs/reference/hil.md, pinned by a test).
- ``review_delete`` (our ``guarded-delete`` app). **Enforced:** the card shows the matching
  rows, and only its Delete button can delete, by calling the app-only ``confirm_delete`` with a
  single-use token bound to the data it showed.
"""

from __future__ import annotations

import datetime
import secrets
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from fastmcp import FastMCP, FastMCPApp
from fastmcp.apps.approval import Approval
from fastmcp.apps.choice import Choice
from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult
from prefab_ui.actions import SetState, ShowToast
from prefab_ui.actions.mcp import CallTool
from prefab_ui.app import PrefabApp
from prefab_ui.components import (
    H3,
    Button,
    Card,
    CardContent,
    CardFooter,
    CardHeader,
    Column,
    DataTable,
    DataTableColumn,
    Form,
    Muted,
    Row,
    Text,
)
from prefab_ui.components.control_flow import If
from prefab_ui.rx import ERROR, RESULT, STATE, Rx
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling lab modules under `fastmcp run`

import hil_write

from oc_fastmcp.lib import csvtools
from oc_fastmcp.lib.csvtools import Condition, CsvToolsError
from oc_fastmcp.servers.csv_server import READ_ONLY, _tool_errors

GUARD_APP = "guarded-delete"
TOKEN_TTL = 600.0  # seconds a review card's Delete button stays valid
SAMPLE_ROWS = 10


class NewPerson(BaseModel):
    """A new row for the people dataset (the id is assigned on append)."""

    name: str = Field(description="Full name, e.g. Ana Lopez")
    department: str = Field(description="e.g. Finance")
    city: str | None = Field(default=None, description="e.g. Leeds")
    salary: int = Field(description="Yearly salary, e.g. 50000")
    hired: datetime.date = Field(description="Start date")
    active: bool = Field(default=True, description="Still employed?")


# --------------------------------------------------------------------------- new-person form

person_form = FastMCPApp("new-person")


@person_form.tool()
def add_person(data: dict[str, Any]) -> str:
    """Validate a submitted NewPerson form and append it to people. Called by the form only."""
    values = {k: (None if v == "" else v) for k, v in data.items()}  # blank optional inputs
    for name, field in NewPerson.model_fields.items():
        if field.annotation is bool and name not in values:
            values[name] = False  # unchecked checkboxes are left out of the submission
    try:
        stored = hil_write.append_row("people", NewPerson.model_validate(values))
    except (CsvToolsError, ValueError) as exc:
        raise ToolError(str(exc)) from exc
    return f"Appended {stored['name']} to people as id={stored['id']}."


@person_form.ui(name="collect_newperson", title="New person")
def collect_newperson(prompt: str, default: dict[str, Any] | None = None) -> PrefabApp:
    """Ask the user for a new person via a form; the row is added when they submit it.

    After calling this, stop and wait for the user to submit the form.

    Args:
        prompt: Tell the user what you need and why.
        default: Suggested values keyed by field name, pre-filled in the form.
    """
    with Card(css_class="max-w-lg mx-auto") as view:
        with CardHeader():
            H3("New person")
        with CardContent(), Column(gap=4):
            Muted(prompt)
            Form.from_model(
                NewPerson,
                submit_label="Add person",
                # A single CallTool without arguments: prefab-ui fills in {"data": {field: ...}}.
                on_submit=CallTool(
                    add_person,
                    on_success=[SetState("result", RESULT), SetState("submitted", True)],
                ),
                defaults=default or None,
            )
        with CardFooter(), If(STATE.submitted):
            Muted(Rx("result"))
    return PrefabApp(view=view, state={"submitted": False, "result": ""})


# --------------------------------------------------------------------------- enforced review card


@dataclass
class _Pending:
    dataset: str
    where: list[Condition]
    fingerprint: str
    expires: float


_pending: dict[str, _Pending] = {}


class DeleteConfirmation(TypedDict):
    deleted: int
    note: str


guarded = FastMCPApp(GUARD_APP)


def _where_text(where: list[Condition]) -> str:
    return " and ".join(f"{c['column']} {c['op']} {c.get('value')!r}" for c in where)


@guarded.tool()
def confirm_delete(token: str) -> DeleteConfirmation:
    """Delete the rows a review card showed. Called by the card's Delete button only."""
    pending = _pending.pop(token, None)
    if pending is None:
        raise ToolError("Unknown or already used confirmation; review the delete again.")
    if time.monotonic() > pending.expires:
        raise ToolError("This confirmation expired; review the delete again.")
    try:
        if hil_write.fingerprint(pending.dataset, pending.where) != pending.fingerprint:
            raise ToolError("The data changed since the review; nothing was deleted.")
        deleted = hil_write.delete_rows(pending.dataset, pending.where)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc
    return DeleteConfirmation(
        deleted=deleted, note=f"Deleted {deleted} rows from {pending.dataset}."
    )


@guarded.tool()
def cancel_delete(token: str) -> DeleteConfirmation:
    """Discard a review card's confirmation. Called by the card's Cancel button."""
    _pending.pop(token, None)
    return DeleteConfirmation(deleted=0, note="Cancelled; nothing was deleted.")


@guarded.ui(title="Review delete")
def review_delete(dataset: str, where: list[Condition]) -> ToolResult:
    """Show the user the rows a delete would remove, with Delete and Cancel buttons.

    Nothing is deleted unless the user clicks Delete in the card. Don't call anything else to
    delete these rows; tell the user to use the card.

    Args:
        dataset: Dataset name, e.g. "people".
        where: Conditions that must all hold. At least one is required.
    """
    try:
        preview = hil_write.preview_delete(dataset, where)
        rows = csvtools.filter_rows(dataset, where, limit=SAMPLE_ROWS)["rows"]
        columns = [c["name"] for c in csvtools.describe(dataset)["columns"]]
        fingerprint = hil_write.fingerprint(dataset, where)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc
    matched, total = preview["matched"], preview["total"]
    token = secrets.token_urlsafe(16)
    _pending[token] = _Pending(dataset, where, fingerprint, time.monotonic() + TOKEN_TTL)
    question = f"Delete {matched} of {total} rows from {dataset} where {_where_text(where)}?"

    with Card(css_class="max-w-3xl mx-auto") as view:
        with CardHeader():
            H3("Delete rows?")
        with CardContent(), Column(gap=3):
            Text(question, css_class="font-medium")
            if matched > len(rows):
                Muted(f"Showing the first {len(rows)}.")
            DataTable(
                columns=[DataTableColumn(key=c, header=c) for c in columns],
                rows=rows,
                paginated=False,
            )
        with CardFooter():
            with If(STATE.decided):
                Muted(Rx("outcome.note"))
            with If(~STATE.decided), Row(gap=2, css_class="w-full justify-end"):
                Button(
                    "Cancel",
                    variant="outline",
                    on_click=CallTool(
                        cancel_delete,
                        arguments={"token": token},
                        on_success=[SetState("outcome", RESULT), SetState("decided", True)],
                    ),
                )
                Button(
                    f"Delete {matched} rows",
                    variant="destructive",
                    disabled=matched == 0,
                    on_click=CallTool(
                        confirm_delete,
                        arguments={"token": token},
                        on_success=[SetState("outcome", RESULT), SetState("decided", True)],
                        on_error=ShowToast(ERROR, variant="error"),
                    ),
                )
    summary = (
        f"Showing the user a review card: {question} Nothing is deleted unless they click "
        "Delete in the card; ask them to use it."
    )
    from fastmcp.tools.base import _prefab_to_json  # see csv_dashboard._app_result (gotcha A)

    return ToolResult(
        content=summary,
        structured_content=_prefab_to_json(
            PrefabApp(view=view, state={"decided": False, "outcome": {"note": ""}}),
            fastmcp_app_name=GUARD_APP,
        ),
    )


# --------------------------------------------------------------------------- server

mcp = FastMCP(
    "hil-apps",
    instructions=(
        "Human-in-the-loop CSV lab with UI cards. Before delete_rows, call request_approval and "
        "wait for the user's 'I selected: ...' reply. Or use review_delete, where the user "
        "deletes from the card. Use choose to let the user pick a dataset and collect_newperson "
        "to add a person."
    ),
    providers=[
        Approval(title="Delete rows?", approve_text="Delete", approve_variant="destructive"),
        Choice(title="Pick a dataset"),
        person_form,
        guarded,
    ],
)
mcp.tool(_tool_errors(csvtools.list_datasets), annotations=READ_ONLY)


@mcp.tool(annotations={"destructiveHint": True, "readOnlyHint": False})
def delete_rows(dataset: str, where: list[Condition]) -> int:
    """Delete the rows matching every condition, immediately and without asking.

    Only call this after request_approval and the user's 'I selected: Delete' reply.

    Args:
        dataset: Dataset name, e.g. "people".
        where: Conditions that must all hold. At least one is required.
    """
    try:
        return hil_write.delete_rows(dataset, where)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc


if __name__ == "__main__":
    mcp.run()
