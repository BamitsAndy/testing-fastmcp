"""Experiment: a custom HTML app (no Prefab), using the MCP Apps extension directly.

Run: uv run fastmcp dev apps experiments/07_apps/custom_html.py --no-reload

``dataset_card`` returns plain data. Its ``ui://`` resource is hand-written HTML that loads the
``@modelcontextprotocol/ext-apps`` SDK from unpkg, receives the tool result through
``app.ontoolresult`` and can call tools back with ``app.callServerTool``. The CSP must list
unpkg, or the sandboxed iframe can't load the SDK.
"""

from typing import TypedDict

from fastmcp import FastMCP
from fastmcp.apps import AppConfig, ResourceCSP
from fastmcp.exceptions import ToolError

from oc_fastmcp.lib import csvtools
from oc_fastmcp.lib.csvtools import CsvToolsError

VIEW_URI = "ui://csv-lab/card.html"
EXT_APPS_URL = "https://unpkg.com/@modelcontextprotocol/ext-apps@1.0.1/dist/src/app-with-deps.js"

mcp = FastMCP("csv-custom-html")


class Card(TypedDict):
    dataset: str
    rows: int
    columns: list[str]


@mcp.tool(app=AppConfig(resource_uri=VIEW_URI))
def dataset_card(dataset: str) -> Card:
    """Show a dataset's row count and columns as a card.

    Args:
        dataset: Dataset name, e.g. "people".
    """
    try:
        schema = csvtools.describe(dataset)
    except CsvToolsError as exc:
        raise ToolError(str(exc)) from exc
    return Card(
        dataset=dataset, rows=schema["rows"], columns=[c["name"] for c in schema["columns"]]
    )


CARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Dataset card</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 0; padding: 16px; }
    .card { border: 1px solid #8884; border-radius: 8px; padding: 16px; max-width: 420px; }
    .rows { font-size: 2.5rem; font-weight: 600; }
    .cols { color: #666; font-size: 0.9rem; }
    button { margin-top: 12px; }
  </style>
</head>
<body>
  <div class="card">
    <div id="name">Waiting for the tool result…</div>
    <div class="rows" id="rows"></div>
    <div class="cols" id="cols"></div>
    <button id="refresh" disabled>Refresh</button>
  </div>
  <script type="module">
    import { App } from "__EXT_APPS_URL__";

    const app = new App({ name: "Dataset card", version: "1.0.0" });
    let current = null;

    function show(card) {
      current = card;
      document.getElementById("name").textContent = card.dataset;
      document.getElementById("rows").textContent = `${card.rows} rows`;
      document.getElementById("cols").textContent = card.columns.join(", ");
      document.getElementById("refresh").disabled = false;
    }

    app.ontoolresult = (result) => {
      if (result.structuredContent) show(result.structuredContent);
    };

    document.getElementById("refresh").onclick = async () => {
      const result = await app.callServerTool({
        name: "dataset_card",
        arguments: { dataset: current.dataset },
      });
      if (result.structuredContent) show(result.structuredContent);
    };

    await app.connect();
  </script>
</body>
</html>
""".replace("__EXT_APPS_URL__", EXT_APPS_URL)


@mcp.resource(VIEW_URI, app=AppConfig(csp=ResourceCSP(resource_domains=["https://unpkg.com"])))
def card_view() -> str:
    """The dataset card UI."""
    return CARD_HTML
