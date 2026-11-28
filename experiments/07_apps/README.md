# Stage 07 lab: Apps and dashboards

Findings: [docs/reference/apps.md](../../docs/reference/apps.md). The dashboard is core:
`src/oc_fastmcp/servers/csv_dashboard.py` (`.mcp.json` entry `oc-csv-dashboard`).

Preview any app in the browser with `uv run fastmcp dev apps <file> --no-reload`. It needs network on the
first run (npm, esm.sh, jsDelivr). Open the printed `http://127.0.0.1:8080/?token=...` URL, pick a tool,
fill in the form and launch. On Windows keep `--no-reload` so that stopping it frees port 8000.

| File | Run | Shows |
|---|---|---|
| `quickstart.py` | `uv run fastmcp dev apps experiments/07_apps/quickstart.py --no-reload` | The docs quickstart: pie chart, table, row click → detail card |
| `csv_table.py` | `uv run fastmcp dev apps experiments/07_apps/csv_table.py --no-reload` | `show_dataset(dataset, where, limit)`: a sortable, searchable, paged table plus a text summary |
| `csv_chart.py` | `uv run fastmcp dev apps experiments/07_apps/csv_chart.py --no-reload` | `chart_column(dataset, by, column, agg, kind)`: bar (ranked) or line (x order) |
| `custom_html.py` | `uv run fastmcp dev apps experiments/07_apps/custom_html.py --no-reload` | A hand-written `ui://` HTML app using the ext-apps SDK (`ontoolresult`, `callServerTool`) |
| `generative.py` | `uv run fastmcp list experiments/07_apps/generative.py` | `GenerativeUI`: `generate_prefab_ui` + `search_prefab_components` (real use needs an LLM host, Stage 09) |
| `host_check.py` | `uv run python experiments/07_apps/host_check.py` | Per app: tool visibility, the text a model gets, the UI payload size; `apps_probe` reports the host's client and extensions |
| dashboard | `uv run fastmcp dev apps src/oc_fastmcp/servers/csv_dashboard.py --no-reload` | A tab per dataset: KPI tiles, group-by and metric pickers (→ `dashboard_view`), chart, table |
| `screenshot/devshot.sh` + `cdp_shot.py` | `experiments/07_apps/screenshot/devshot.sh SERVER LAUNCH_JSON OUT.png [WAIT] [STEPS]` | Headless-Chrome screenshot of a dev-apps launch, with optional clicks (see apps.md) |

Tests: `tests/experiments/test_apps.py` (the conftest there puts this folder on `sys.path`) and
`tests/test_csv_dashboard.py`.
