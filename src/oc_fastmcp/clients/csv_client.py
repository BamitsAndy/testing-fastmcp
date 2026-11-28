"""Scripted demo of the CSV server: single tools, workflow tools, resources and a prompt.

Run: uv run python -m oc_fastmcp.clients.csv_client            # spawns the server over stdio
     uv run python -m oc_fastmcp.clients.csv_client --url http://127.0.0.1:8765/mcp
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from fastmcp import Client
from fastmcp.client.logging import LogMessage

from oc_fastmcp.lib.paths import find_repo_root

SERVER_FILE = find_repo_root() / "src" / "oc_fastmcp" / "servers" / "csv_server.py"


async def on_log(message: LogMessage) -> None:
    print(f"  [server {message.level}] {message.data}")


async def on_progress(progress: float, total: float | None, message: str | None) -> None:
    print(f"  [progress {progress:g}/{total:g}] {message or ''}")


def show(title: str, value: object) -> None:
    print(f"\n== {title}")
    print(json.dumps(value, indent=2, default=str)[:1200])


async def main(target: str | Path) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    async with Client(target, log_handler=on_log, progress_handler=on_progress) as client:
        tools = await client.list_tools()
        print(f"Connected to {target}: {len(tools)} tools")

        datasets = await client.call_tool("list_datasets", {})
        show("list_datasets", datasets.structured_content)

        print("\n== profile_dataset people (workflow, with progress)")
        profile = await client.call_tool("profile_dataset", {"dataset": "people", "sample": 2})
        salary = next(c for c in profile.structured_content["columns"] if c["column"] == "salary")
        print(f"  rows={profile.structured_content['rows']}  salary mean={salary['mean']}")

        where = [{"column": "name", "op": "contains", "value": "an"}]
        stats = await client.call_tool(
            "column_stats", {"dataset": "people", "column": "salary", "where": where}
        )
        show("column_stats salary where name contains 'an' (single tool)", stats.structured_content)

        summary = await client.call_tool("find_and_summarise", {"dataset": "people", "query": "an"})
        print(f"\n== find_and_summarise 'an' → {summary.structured_content['matches']} matches")

        compare = await client.call_tool(
            "compare_groups", {"dataset": "sales", "by": "region", "column": "amount"}
        )
        show("compare_groups sales by region (amount)", compare.structured_content["groups"])

        sample = await client.read_resource("csv://people/sample")
        print("\n== resource csv://people/sample")
        print(sample[0].text)

        prompt = await client.get_prompt(
            "analyse_dataset", {"dataset": "sales", "question": "Which product earns most?"}
        )
        print("== prompt analyse_dataset")
        print(prompt.messages[0].content.text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CSV server demo client")
    parser.add_argument("--url", help="HTTP server URL (default: spawn the server over stdio)")
    args = parser.parse_args()
    # A Path means stdio; inferring stdio from a plain string is deprecated in FastMCP 4.2.
    asyncio.run(main(args.url or SERVER_FILE))
