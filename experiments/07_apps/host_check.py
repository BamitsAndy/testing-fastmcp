"""Experiment 6: what does a host get back from an App tool, and does it declare the UI extension?

Script: uv run python experiments/07_apps/host_check.py
  For each lab app (and the core dashboard) it connects twice, once with a plain ``Client`` and
  once advertising the MCP Apps extension (``io.modelcontextprotocol/ui``), and prints the
  tool list with each tool's visibility, plus what one call returns: the text the model reads
  and the size of the UI payload (``structuredContent``).

Server: uv run fastmcp dev apps experiments/07_apps/host_check.py --no-reload
  ``apps_probe`` is a UI tool that reports whether the *calling* host advertised the extension,
  so running it in a host (here the dev preview) shows what that host declares.
"""

import asyncio
import json
import sys
from pathlib import Path

from fastmcp import Client, Context, FastMCP
from fastmcp.apps import UI_EXTENSION_ID
from fastmcp.tools import ToolResult
from mcp.client import advertise
from prefab_ui.components import Column, Text

mcp = FastMCP("apps-host-check")


@mcp.tool(app=True)
async def apps_probe(ctx: Context) -> ToolResult:
    """Report whether the connected host advertised the MCP Apps (UI) extension."""
    supported = ctx.client_supports_extension(UI_EXTENSION_ID)
    client, extensions = "unknown", []
    try:
        params = ctx.session.client_params
        if params is not None and params.client_info is not None:
            client = f"{params.client_info.name} {params.client_info.version}"
        caps = ctx.session.client_capabilities
        extensions = sorted((caps.extensions or {}) if caps is not None else {})
    except (RuntimeError, AttributeError):
        pass
    detail = f"client: {client}; extensions: {extensions or 'none'}"
    text = f"Host advertises {UI_EXTENSION_ID}: {supported}"
    with Column(gap=2, css_class="p-4") as view:
        Text(text)
        Text(detail)
    return ToolResult(content=f"{text}\n{detail}", structured_content=view)


# (module file, tool, arguments) for one sample call per app
CASES = [
    ("csv_table.py", "show_dataset", {"dataset": "people", "limit": 50}),
    ("csv_chart.py", "chart_column", {"dataset": "people", "by": "department", "column": "salary"}),
    ("custom_html.py", "dataset_card", {"dataset": "sales"}),
    ("quickstart.py", "team_directory", {}),
    ("host_check.py", "apps_probe", {}),
]


def _load(file: str) -> FastMCP:
    import importlib

    return importlib.import_module(Path(file).stem).mcp


async def _report(server: FastMCP, tool: str, args: dict, *, ui: bool) -> None:
    extensions = [advertise(UI_EXTENSION_ID, {"mimeTypes": ["text/html;profile=mcp-app"]})]
    client = Client(server, extensions=extensions) if ui else Client(server)
    async with client:
        listed = {
            t.name: (t.meta or {}).get("ui", {}).get("visibility", ["model", "app"])
            for t in await client.list_tools()
        }
        result = await client.call_tool(tool, args)
    text = " | ".join(getattr(c, "text", "?") for c in result.content).replace("\n", " ")
    size = len(json.dumps(result.structured_content)) if result.structured_content else 0
    label = "UI client   " if ui else "plain client"
    print(f"  {label} tools={listed}")
    print(f"  {label} {tool}: text={text[:110]!r} structuredContent={size:,} chars")


async def main() -> None:
    sys.path.insert(0, str(Path(__file__).parent))
    from oc_fastmcp.servers.csv_dashboard import mcp as dashboard

    targets = [(f, _load(f), t, a) for f, t, a in CASES]
    targets.append(("servers/csv_dashboard.py", dashboard, "csv_dashboard", {}))
    for file, server, tool, args in targets:
        print(file)
        for ui in (False, True):
            await _report(server, tool, args, ui=ui)


if __name__ == "__main__":
    asyncio.run(main())
