# Apps and dashboards (Stage 07 findings, fastmcp 4.2.6)

Plan: [stage_07_apps_dashboards_plan.md](../plans/phase2/stage_07_apps_dashboards_plan.md).
Code: `experiments/07_apps/` (lab, tests in `tests/experiments/test_apps.py`) and
`src/oc_fastmcp/servers/csv_dashboard.py` (core, tests in `tests/test_csv_dashboard.py`).

FastMCP Apps are tools whose result a host renders as an interactive UI in a sandboxed iframe (the MCP
Apps extension, `io.modelcontextprotocol/ui`). The extra is `fastmcp[apps]==4.2.6`, which pulls in
`prefab-ui` 0.21.1 (Prefab, the Python component library). It is combined with Code Mode as
`fastmcp[apps,code-mode]==4.2.6`.

## What we built
| File | Kind | Shows |
|---|---|---|
| `experiments/07_apps/quickstart.py` | `@mcp.tool(app=True)` → `PrefabApp` | The docs quickstart: pie chart, table, row click → detail card (client-side state) |
| `experiments/07_apps/csv_table.py` | `app=True` → `ToolResult` | `show_dataset(dataset, where, limit)`: a sortable, searchable, paged table, plus a text summary |
| `experiments/07_apps/csv_chart.py` | `app=True` → `ToolResult` | `chart_column(dataset, by, column, agg, kind)`: a bar chart, or a line chart in x order |
| `experiments/07_apps/custom_html.py` | `AppConfig(resource_uri=...)` + `ui://` resource | Hand-written HTML with the ext-apps SDK; `callServerTool` from a button |
| `experiments/07_apps/generative.py` | `GenerativeUI()` provider | `generate_prefab_ui` + `search_prefab_components` (structural only, see Stage 09) |
| `experiments/07_apps/host_check.py` | script + `apps_probe` UI tool | What a host gets back; which client and extensions the host declares |
| `src/oc_fastmcp/servers/csv_dashboard.py` | `FastMCPApp` | The dashboard: a tab per dataset with KPI tiles, group-by and metric pickers (→ backend tool), a bar chart and a table |

## Verified in `fastmcp dev apps` (2026-11-28)
Each app was launched in the dev preview and rendered. The screenshots come from headless Chrome
driving the dev UI (`/?token=` session cookie → `/api/launch` → `/launch?id=`); the clicks are real
mouse events.

| App | Result | Screenshot |
|---|---|---|
| `csv_table.py` `show_dataset(people, where=department eq Finance)` | **Acceptance check:** "people: 28 of 200 rows match; showing 28.", sortable headers, filter box, page 1 of 2 | [csv_table.png](images/apps/csv_table.png) |
| `quickstart.py` | Pie chart + table; clicking "Alice Chen" shows the detail card | [quickstart.png](images/apps/quickstart.png) |
| `csv_chart.py` line, sales by date, sum amount | 346 daily points, readable | [csv_chart_line.png](images/apps/csv_chart_line.png) |
| `csv_dashboard.py` | people tab: Rows 200, Mean 62349, Median 59800, Max 119700, chart by department, 10 pages of rows | [csv_dashboard.png](images/apps/csv_dashboard.png) |
| `csv_dashboard.py`, Group by → city | The picker called `dashboard_view` and the chart re-grouped by city: a **UI → backend round trip** | [csv_dashboard_by_city.png](images/apps/csv_dashboard_by_city.png) |
| `csv_dashboard.py`, sales tab | Rows 1000, mean amount 2272.6; group-by options region / product / category; metrics quantity / unit_price / amount | — |
| `custom_html.py` | The card renders; two Refresh clicks gave 3 `tools/call` in the dev UI's MCP log (launch + 2 `callServerTool`) | [custom_html.png](images/apps/custom_html.png) |
| `host_check.py` `apps_probe` | "Host advertises io.modelcontextprotocol/ui: False · client: fastmcp-dev 1.0.0; extensions: none" | — |

### Running the preview
```
uv run fastmcp dev apps experiments/07_apps/csv_table.py --no-reload
```
- It prints `FastMCP dev UI: http://127.0.0.1:8080/?token=...` and opens the browser. The picker lists
  every tool with `meta.ui.resourceUri` and builds a form from its input schema (lists and objects get a
  JSON textarea; type `[{"column":"department","op":"eq","value":"Finance"}]` for `where`).
- The user server runs on `:8000` as `fastmcp run <file> --transport http`, with the full environment,
  so `OC_FASTMCP_DATA_DIR` works.
- **Network:** the first run downloads `@modelcontextprotocol/ext-apps@1.0.1` from npm (cached in
  `%TEMP%`, mirror via `npm_config_registry`). The page loads the MCP SDK from esm.sh, and the Prefab
  renderer loads from jsDelivr.
- **Windows:** use `--no-reload`. Stopping the dev server kills only the top-level process, so with
  `--reload` the watcher's child can keep holding port 8000. With `--no-reload` both ports were free
  right after each stop.
- `BROWSER=true uv run fastmcp dev apps ...` stops it opening a browser (Python's `webbrowser` honours
  `BROWSER`), which is useful when driving it from a script.

### Re-running the screenshot checks (`experiments/07_apps/screenshot/`)
`devshot.sh` starts `fastmcp dev apps` (no reload, `BROWSER=true`), opens a session with the token,
creates a launch through `POST /api/launch`, then calls `cdp_shot.py`. That script drives headless Chrome
over the DevTools protocol: it sets the session cookie, opens `/launch?id=...`, sends optional mouse and
key steps, and saves a PNG. It then stops the dev server.
```
experiments/07_apps/screenshot/devshot.sh experiments/07_apps/csv_table.py '{"tool":"show_dataset","dataset":"people","where":"[{\"column\":\"department\",\"op\":\"eq\",\"value\":\"Finance\"}]"}' table.png
experiments/07_apps/screenshot/devshot.sh src/oc_fastmcp/servers/csv_dashboard.py '{"tool":"csv_dashboard"}' dash.png 12 "click:217,282;wait:1;click:163,344" 3  # Group by -> city
LOGS=1 experiments/07_apps/screenshot/devshot.sh ...   # also saves the dev UI's MCP log (count tools/call)
```
- Click coordinates are for the 1400 px window.
- Keyboard steps didn't drive the Prefab `Select` (Radix). Click the option instead.

### Re-running the Claude Code host check
```
# mcp.json holds only {"mcpServers": {"oc-csv-dashboard": <the .mcp.json entry>}}
# that entry is HTTP now: start the server first with `uv run oc-serve up csv-dashboard`
claude -p --model haiku --permission-mode default --strict-mcp-config --mcp-config mcp.json --allowedTools "mcp__oc-csv-dashboard__csv_dashboard" --output-format json "List your mcp__oc-csv-dashboard tools, call csv_dashboard, quote the first 300 chars of the raw result."
```
- `--permission-mode default` is needed: a nested `claude -p` inherited plan mode and refused the call.
- Read the transcript: the `system/init` message's `tools`, and the `tool_result` blocks. Each run
  cost about $0.01–0.08.

## What a host gets back
`uv run python experiments/07_apps/host_check.py` connects once as a plain client and once advertising the
UI extension, and prints what each app returns:

| App | `content` (text) | `structuredContent` |
|---|---|---|
| `quickstart.py` (returns `PrefabApp`) | `[Rendered Prefab UI]` | 2,703 chars |
| `csv_table.py` (`ToolResult`) | `people: 200 rows; showing 50.` | 7,506 chars |
| `csv_chart.py` | `people: mean salary by department over 6 groups. Top: ...` | 840 chars |
| `custom_html.py` | the JSON of the card | 149 chars |
| `csv_dashboard.py` | `CSV dashboard rendered for the user ...` + one line per dataset | 39,454 chars |

The server returns the same thing whether or not the client advertises the extension (nothing here
branches on it).

**Claude Code (2.1.328) passes `structuredContent` to the model, not `content`.** A headless
`claude -p` run with only `oc-csv-dashboard` connected:
- **Lists only `csv_dashboard`.** The app-only `dashboard_view` (`visibility: ["app"]`) is **hidden**,
  so Claude Code honours app visibility.
- **Calling `csv_dashboard` gave the model a 41,164-char JSON string** (`$prefab`, `view`, `state`,
  `_meta`). The text summary in `content` never reached it. `fastmcp call` does the same: it prints
  structured content when there is any.
- **`apps_probe` from Claude Code:** "client: claude-code 2.1.328; extensions: none".

Neither Claude Code nor the dev preview advertises `io.modelcontextprotocol/ui`, so
`ctx.client_supports_extension(UI_EXTENSION_ID)` **can't tell a rendering host from a non-rendering
one** today. Stripping the UI when the extension is missing would break the dev preview. So the
dashboard is fine in a rendering host, but costs ~10 K tokens per call in Claude Code. Mitigations
(not built, see the backlog): gate on the client name (`claude-code`), add a `text_only` argument, or
trim the initial state (the table rows are most of it).

## Gotchas
- **A. `ToolResult(structured_content=PrefabApp)` loses composition safety in a `FastMCPApp`.**
  `ToolResult.__init__` serializes the Prefab app *without* the app name (`tools/base.py:187`), so
  `CallTool("dashboard_view")` isn't addressed by identity. There's no `_meta.fastmcp.toolNames` map,
  and the name isn't rewritten when the server is mounted (`dash_dashboard_view`). Returning a bare
  `PrefabApp` works, but then the model only sees `[Rendered Prefab UI]`.
  - **Workaround:** `structured_content=fastmcp.tools.base._prefab_to_json(app, fastmcp_app_name=APP)`.
    It's a private API, kept in one helper (`csv_dashboard._app_result`) and guarded by
    `test_mounted_dashboard_calls_the_namespaced_tool`. Worth reporting upstream (backlog).
- **B. `CallTool(..., result_key="x")` is silently dropped** in prefab-ui 0.21.1, although the docs
  show it: the model only has `tool`, `arguments`, `on_success` and `on_error`. Use
  `on_success=SetState("x", RESULT)`.
- **C. A backend tool returning a list or a primitive comes back wrapped** (`{"result": [...]}`), so
  `RESULT` isn't the list. Return a TypedDict or object (`DashboardView`).
- **D. `DataTable.columns` is static.** Rows, chart data and metric values accept `Rx(...)`, but the
  columns don't, so one table can't switch datasets. The dashboard uses one `Tab` per dataset, each with
  its own table.
- **E. Visibility is a declaration, not access control.** The FastMCP `Client` and `fastmcp list` show
  the app-only `dashboard_view`, and it can be called directly. Claude Code hides it from the model.
- **F. Select → `CallTool` reads the new value.** A `Select(name="ds_people_by", on_change=CallTool(...,
  arguments={"by": Rx("ds_people_by")}))` sends the value just picked (verified by the city round trip),
  so `$event` isn't needed.
- **G. Null groups.** `str(None)` labels the null group "None" in a chart. Both apps label it `(blank)`.
- **H. Renderer delivery.** By default the renderer resource is a 471-char page loading
  `@prefecthq/prefab-ui@0.21.1` from jsDelivr (its CSP lists `https://cdn.jsdelivr.net`), so the iframe
  needs network. `PREFAB_BUNDLED_RENDERER=1` inlines it (~7 MB, empty CSP) for offline hosts.
  `PREFAB_RENDERER_URL` points at your own copy.
- **I. Custom HTML** needs the ext-apps SDK and its origin in the resource CSP:
  `ResourceCSP(resource_domains=["https://unpkg.com"])`, import
  `https://unpkg.com/@modelcontextprotocol/ext-apps@1.0.1/dist/src/app-with-deps.js` (the bare
  `/app-with-deps` URL is a 301 redirect).

## Dashboard design (`csv_dashboard.py`)
- `FastMCPApp("csv-dashboard")` with:
  - `@app.ui() csv_dashboard(dataset=None)`: entry point, model-visible. `dataset` picks the first tab.
  - `@app.tool() dashboard_view(dataset, by, column, agg)`: backend, app-only.
- One tab per dataset from `list_datasets()`.
  - **Group-by candidates:** text or bool columns with 2–20 distinct values, fewer than the row count.
    Unique keys like `name` are left out.
  - **Metric candidates:** numeric columns not ending in `id`.
  - **Defaults:** the first group-by column and the **last** metric column (totals tend to come last):
    people → department / salary, sales → region / amount.
- The initial state holds every tab's KPIs, groups and the first 100 rows, so the first paint needs no
  calls. A picker change calls `dashboard_view` and `SetState`s that tab. On an error it shows a toast.
- The model gets a text summary (row counts, the default KPI and the top group per dataset), but see
  "What a host gets back" for Claude Code.

## Host matrix rows
See [host_support.md](host_support.md): "Apps (Prefab)", "Apps (custom HTML)", "Generative UI",
"App-only tool visibility". Claude Desktop and claude.ai (rendering hosts) are untested. The Desktop
check is a stretch goal in the backlog.
