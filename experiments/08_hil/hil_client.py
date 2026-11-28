"""Experiment 5: drive hil_server with scripted answers, in both protocol eras.

Run: uv run python experiments/08_hil/hil_client.py
Works on a temp copy of data/ (the seeded files are never touched). For each era it runs
accept / decline / cancel / answer-no / no-handler against delete_rows, then the column choice
and the new-row form, and prints each outcome with the row counts.
"""

import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastmcp import Client
from hil_scripted import CANCEL, DECLINE, ScriptedHandler

from oc_fastmcp.lib import csvtools
from oc_fastmcp.lib.paths import find_repo_root

FINANCE = [{"column": "department", "op": "eq", "value": "Finance"}]
PERSON = {
    "name": "Zed Test",
    "department": "Finance",
    "city": "Leeds",
    "salary": 50000,
    "hired": "2024-02-03",
    "active": True,
}
SCENARIOS = [
    ("accept", True),
    ("decline", DECLINE),
    ("cancel", CANCEL),
    ("answer no", False),
    ("no handler", None),
]


def reset(folder: Path) -> None:
    for src in (find_repo_root() / "data").glob("*.csv"):
        shutil.copyfile(src, folder / src.name)


async def run(mode: str, label: str, answer, tool: str, args: dict) -> None:
    handler = None if answer is None else ScriptedHandler(answer)
    async with Client(_server(), mode=mode, elicitation_handler=handler) as client:
        try:
            out = (await client.call_tool(tool, args)).structured_content
            shown = out.get("outcome", out.get("column"))
            note = out.get("note", f"{out.get('total')} matches")
        except Exception as exc:  # noqa: BLE001 - demo output
            shown, note = "error", str(exc).splitlines()[0]
    asked = len(handler.calls) if handler else 0
    rows = csvtools.count("people")
    print(f"  {label:11} {tool:15} -> {shown:10} asked={asked} people={rows:3}  {note}")


def _server():
    import hil_server

    return hil_server.mcp


async def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        os.environ[csvtools.DATA_DIR_ENV] = str(folder)
        for mode in ("legacy", "auto"):
            print(f"== mode={mode}")
            for label, answer in SCENARIOS:
                reset(folder)
                await run(
                    mode, label, answer, "delete_rows", {"dataset": "people", "where": FINANCE}
                )
            reset(folder)
            for label, answer in (("pick city", "city"), ("decline", DECLINE)):
                await run(
                    mode, label, answer, "search_by_name", {"dataset": "people", "query": "lon"}
                )
            for label, answer in (("fill form", dict(PERSON)), ("cancel", CANCEL)):
                await run(mode, label, answer, "append_row", {"dataset": "people"})


if __name__ == "__main__":
    asyncio.run(main())
