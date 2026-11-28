# Stage 07 plan: Apps and dashboards lab

Primer: [stage_07_apps_dashboards.md](stage_07_apps_dashboards.md) · Planned 2026-11-28

## Context
Stage 02 gave us CSV tools that return JSON. Stage 07 tries **FastMCP Apps**, which are interactive UIs (tables, charts, dashboards) that a host renders in a sandboxed iframe. We build them in steps: quickstart, then a table, then a chart, then a promoted CSV dashboard. Each step is verified in the `fastmcp dev apps` browser preview, because the Claude Code terminal can't render UIs. Structural tests run offline through `Client(mcp)`. We also record what non-rendering hosts (Claude Code, opencode) get back, so the host matrix gains Apps rows.

**User decisions (2026-11-28):**
- No rendering host is available for a manual check. A Claude Desktop check is a **stretch goal**.
- The dashboard is **standalone**. It is not mounted into `oc-gateway`.

## Findings from 4.2.6 source and probes (2026-11-28)
The probes ran in a throwaway overlay env (`uv run --with "prefab-ui>=0.18"`). The project venv was not touched.

- **Extra:** `fastmcp[apps]` → `fastmcp-slim[apps]` → `prefab-ui>=0.18.0`. Resolves to **prefab-ui 0.21.1**, which emits payload `$prefab.version 0.3`.
- **Two ways to build an app:**
  - `@mcp.tool(app=True)` on a tool that returns a Prefab component or `PrefabApp`. A Prefab return type alone also sets `app=True`.
  - `FastMCPApp(name)` as a provider: `@app.ui()` is the entry point (`visibility=["model"]`) and `@app.tool()` is a backend tool (`visibility=["app"]`, `model=True` adds the model).
- **Tool metadata:**
  - `meta.ui.resourceUri = ui://prefab/renderer/<sha>/renderer.html`. One shared renderer resource is synthesized lazily (`server/providers/prefab_synthesis.py`).
  - App tools also carry `meta.fastmcp.app` and `tool_hash`.
  - The renderer resource has MIME `text/html;profile=mcp-app` and `meta.ui.csp.resourceDomains = ["https://cdn.jsdelivr.net"]`.
- **Renderer delivery:**
  - The default HTML (471 chars) loads `@prefecthq/prefab-ui@0.21.1` from jsDelivr, so the iframe needs network.
  - `PREFAB_BUNDLED_RENDERER=1` inlines it instead: about 7 MB, with an empty CSP. Use this offline.
  - `PREFAB_RENDERER_URL` overrides the source.
- **Call result:**
  - `content` = `"[Rendered Prefab UI]"`.
  - `structuredContent` = `{"$prefab": {...}, "view": {...}, "state"?, "_meta"?}`.
  - `ToolResult(content=summary, structured_content=view)` gives the model a real summary.
- **CallTool addressing:**
  - Inside a `FastMCPApp`, `CallTool("x")` or `CallTool(fn)` is serialized by identity, and `_meta.fastmcp.toolNames` maps it.
  - Each server layer rewrites the name on the way out. Probed: mounted under `namespace="csv"`, the payload calls `csv_backend`.
- **Gotcha A (upstream bug candidate):**
  - In an `@app.ui()` tool, `ToolResult(structured_content=PrefabApp(...))` calls `_prefab_to_json` **without the app name** (`tools/base.py:187`). The payload then has no `toolNames` map, and the call isn't rewritten when the app is mounted.
  - Workaround (probed, works): `structured_content=fastmcp.tools.base._prefab_to_json(app, fastmcp_app_name=APP)`. This is a private API, so isolate it in one helper and guard it with a mount test.
- **Gotcha B:** `CallTool(..., result_key=...)`, which the docs describe, is **silently dropped** in prefab-ui 0.21.1 (the fields are only `tool`, `arguments`, `on_success`, `on_error`). Use `on_success=SetState(key, RESULT)`.
- **Gotcha C:** a backend tool that returns a list or primitive comes back wrapped: `{"result": [...]}`. Backend tools should return a TypedDict or object so that `RESULT` is the object itself.
- **Reactive bindings:**
  - `Rx("people.groups")` compiles to `"{{ people.groups }}"`.
  - `DataTable.rows`, `BarChart.data` and `Metric.value` accept `Rx`.
  - **`DataTable.columns` is static**, so one table can't change its columns per dataset. We use one `Tab` per dataset instead.
- **Visibility is metadata only.** The in-memory `Client` lists `backend` and can call it. Hosts are expected to filter. So does Claude Code show app-only tools to the model? That's a host-check question.
- **Extension check:**
  - `ctx.client_supports_extension(UI_EXTENSION_ID)` (`"io.modelcontextprotocol/ui"`) is **False** for the default `Client`.
  - `Client(extensions=...)` can declare it.
  - `cli/apps_dev.py` never mentions extensions, so whether the dev preview declares it is unknown. **Decision: don't strip the UI based on it.** Only log it (host_check).
- **`fastmcp dev apps` (`cli/apps_dev.py`):**
  - Spawns `sys.executable -m fastmcp.cli run <spec> --transport http --port 8000 [--reload]`. It passes the full `os.environ`, so `OC_FASTMCP_DATA_DIR` works.
  - Serves the picker on `:8080` with a token URL printed to stderr, and opens a browser.
  - The picker lists tools where `_has_ui_resource(tool)` is true and builds forms with `_model_from_schema`. Object and array arguments become a JSON textarea.
  - **Needs network:** the npm `@modelcontextprotocol/ext-apps@1.0.1` tarball (cached in `%TEMP%`), plus esm.sh and jsDelivr.
  - **Windows:** cleanup calls `user_proc.kill()` on the top-level process only. With `--reload`, the watcher's child may keep port 8000. Use `--no-reload` if the next run reports the port in use.
- **GenerativeUI** (`apps/generative.py`) registers `generate_prefab_ui` (a Pyodide sandbox) and `search_prefab_components`, plus a generative renderer resource. Exercising it needs an LLM host (deferred to 09).
- **Custom HTML apps:** `@mcp.tool(app=AppConfig(resource_uri="ui://..."))` plus `@mcp.resource("ui://...")`. The HTML imports `@modelcontextprotocol/ext-apps` (`App`, `ontoolresult`, `callServerTool`) from unpkg, which must be listed in `ResourceCSP(resource_domains=[...])`.

## Decisions
| Question | Decision | Why |
|---|---|---|
| Prefab or custom HTML for the dashboard | **Prefab** (`FastMCPApp`). One tiny custom HTML lab file only fills the host-matrix row. | Python-only, testable as JSON, and the CSP and renderer are handled. |
| Model-facing text | Every entry tool returns `ToolResult(content=<text summary>, structured_content=<prefab>)` | Non-rendering hosts and the model get useful text instead of `[Rendered Prefab UI]`. |
| Payload size | The table caps rows (`limit` default 50, max 200), paginated and searchable | `structuredContent` may reach the model in hosts that don't render. The size is recorded in findings. |
| Dashboard layout | `Tabs`, one `Tab` per dataset from `list_datasets()`. Each tab has KPI `Metric` tiles, a "group by" Select, a "metric column" Select, a `BarChart` and a `DataTable` (static columns, `Rx` rows). | Tabs are the dataset picker, and they work around static table columns. |
| Dashboard data flow | The initial state holds every dataset's default view (people + sales, about 1.2 K rows in total, rows capped). Changing a Select → `CallTool("dashboard_view", ...)` → `on_success=SetState(ds, RESULT)`, `on_error=ShowToast`. | It shows a real UI→backend round trip through Stage 02 code, and the first paint needs no calls. |
| Defaults per dataset | group-by = the first text column with 2–20 distinct values. Metric = the first numeric column not ending in `id`. | Generic: people → department/salary, sales → region/amount (check by test). |
| Private API workaround (gotcha A) | One helper, `_app_result(prefab_app, summary)` in `csv_dashboard.py`, plus a mount test that fails if upstream changes. A backlog note covers reporting it upstream. | Composition safety is the point of `FastMCPApp`. |
| Gateway | Standalone. The `.mcp.json` entry `oc-csv-dashboard` uses `python -m`. A test still mounts it under a namespace. | User decision. Keeps the Stage 05 counts. |
| Host check | Rows for FastMCP Client, Claude Code and opencode (text fallback, and whether app-only tools are visible). Claude Desktop is a stretch goal. | User decision. |
| Generative UI | Structural only: list its tools and call `search_prefab_components`. The real run goes to 09 (backlog). | It needs an LLM host. |

## Deliverables
1. `pyproject.toml` / `uv.lock`: `uv add "fastmcp[apps,code-mode]==4.2.6"`. Check that `prefab-ui` is 0.21.x.
2. **Lab** `experiments/07_apps/` (with a README listing every run command):
   - `quickstart.py`: the docs quickstart (the reactive `team_directory`), unchanged.
   - `csv_table.py`: `show_dataset(dataset, where: list[Condition] | None = None, limit: int = 50) -> ToolResult`. It uses `csvtools.describe` for the columns (`DataTableColumn(sortable=True)`) and `csvtools.filter_rows` for the rows, with `search=True, paginated=True, page_size=15`. Summary: `"people: 95 of 200 rows match; showing 50."`. A `CsvToolsError` becomes a `ToolError` (reuse the `_tool_errors` pattern from `servers/csv_server.py`).
   - `csv_chart.py`: `chart_column(dataset, by, column: str | None = None, agg: Agg = "mean", kind: Literal["bar","line"] = "bar", where=None)`. It uses `csvtools.group_by` → `BarChart` or `LineChart` (`x_axis="group"`, `ChartSeries(data_key="value", label=f"{agg} {column}")`). A line chart is sorted by group, not by value. The summary lists the top groups.
   - `custom_html.py`: a minimal ext-apps HTML app (`dataset_card` shows a `count` result). It uses `AppConfig(resource_uri="ui://csv-lab/card.html")` and a resource with `ResourceCSP(resource_domains=["https://unpkg.com"])`.
   - `generative.py`: `FastMCP(..., providers=[GenerativeUI()])`.
   - `host_check.py`: connects with a plain `Client` and with `Client(extensions={UI_EXTENSION_ID: ...})` (check the exact shape in `client/client.py:349`). It prints, per tool, the `content` text, the `structuredContent` size and the visibility, plus an `apps_probe` tool that reports `ctx.client_supports_extension`. The same probe tool is called from dev apps and from Claude Code.
3. **Core** `src/oc_fastmcp/servers/csv_dashboard.py`:
   - `APP = "csv-dashboard"`, `app = FastMCPApp(APP)`, `mcp = FastMCP("csv-dashboard", instructions=..., providers=[app])`, and `if __name__ == "__main__": mcp.run()`.
   - `@app.tool() dashboard_view(dataset, by, column=None, agg="mean") -> DashboardView` (TypedDict: `kpis` {rows, mean, median, min, max}, `groups: list[GroupValue]`, `label`). It is built from `csvtools.column_stats` + `csvtools.group_by`.
   - `@app.ui(title="CSV dashboard") csv_dashboard(dataset: str | None = None) -> ToolResult`. `dataset` picks the initial tab. The summary gives row counts and the default KPIs for each dataset.
   - The helpers `_defaults(schema)`, `_tab(ds)` and `_app_result(...)`.
4. `.mcp.json`: an `oc-csv-dashboard` stdio entry (`uv run python -m oc_fastmcp.servers.csv_dashboard`).
5. Tests (see below). Add `experiments/07_apps` to `LAB_DIRS` in `tests/experiments/conftest.py`.
6. `docs/reference/apps.md`: findings, gotchas A–C, the dev-apps procedure, offline mode (`PREFAB_BUNDLED_RENDERER`), what non-rendering hosts see, and screenshots or notes.
7. `docs/reference/host_support.md`: rows "Apps (Prefab)", "Apps (custom HTML)", "Generative UI" and "App-only tool visibility", plus notes.
8. `CLAUDE.md`: run commands for the lab and the dashboard, the phase line (07 done → 08 next), and `fastmcp[apps,code-mode]`. Stage primer status → done. Backlog: the gotcha-A upstream report, Generative UI with an LLM (09), the Claude Desktop render check (stretch), and the dashboard filters (`where` UI).

## Steps (each ends with a `fastmcp dev apps` check)
1. **Extra + quickstart.** Run `uv add`, write `quickstart.py`, then run `uv run fastmcp dev apps experiments/07_apps/quickstart.py --no-reload`. Confirm the picker lists `team_directory`, the pie chart and table render, and a row click shows the card. Record the network needs and Windows port behaviour. Also call `apps_probe` here (from `host_check.py`, launched separately) to learn whether the dev host declares the UI extension.
2. **Table.** `csv_table.py`. Dev apps: run `show_dataset` with `dataset=people`, then with `where=[{"column":"department","op":"eq","value":"Finance"}]` in the JSON textarea. Check sorting, searching and paging. This is the **acceptance check**: write a note or screenshot to `docs/reference/apps.md`.
3. **Chart.** `csv_chart.py`. Dev apps: bar `people` by department mean salary; line `sales` by date sum amount (or by month if there are too many points; decide after looking at it).
4. **Dashboard.** `csv_dashboard.py`. Dev apps: `uv run fastmcp dev apps src/oc_fastmcp/servers/csv_dashboard.py`. Switch tabs, change group-by and metric (the inspector panel shows the `dashboard_view` call), and force an error (a non-numeric metric) to check the toast. Check whether the Select `on_change` sees the new value through `Rx(key)` or needs `Rx("$event")`, and fix it accordingly.
5. **Custom HTML + Generative.** Dev-apps render the custom card. For Generative, only list its tools and call `search_prefab_components`.
6. **Host check.**
   - Run `host_check.py`.
   - In Claude Code, connect `oc-csv-dashboard` (after `/mcp` reconnect) and record: is `dashboard_view` (app-only) listed to the model as `mcp__oc-csv-dashboard__dashboard_view`? What does calling `csv_dashboard` return (summary text and/or JSON)? What does `apps_probe` report?
   - opencode stays "untested (09)". Desktop is stretch.
7. **Docs + backlog + CLAUDE.md.** Then run the full DoD.

## Tests
`tests/experiments/test_apps.py` (lab):
- Every UI tool in quickstart, table, chart and custom HTML has `meta.ui.resourceUri`. `fastmcp.cli.apps_dev._has_ui_resource(tool.model_dump(by_alias=True))` is true and `_model_from_schema(name, inputSchema)` builds, so the picker will list it and make a form.
- The renderer resource: MIME `text/html;profile=mcp-app`, and the CSP contains `https://cdn.jsdelivr.net`. With `monkeypatch.setenv("PREFAB_BUNDLED_RENDERER", "1")`, the HTML is > 1 MB.
- `show_dataset`:
  - The summary text has the counts. `structured_content["$prefab"]` is present.
  - The `DataTable` node's column keys equal `describe()`'s columns.
  - A `where` filter changes the row count to match `csvtools.count`. `limit` is respected.
  - An unknown dataset → `ToolError`.
- `chart_column`: the chart `type` follows `kind`, the data equals `csvtools.group_by(...)`, and a line chart is sorted by group.
- Custom HTML: reading the resource gives HTML that contains `ext-apps`, and the CSP meta has unpkg.
- Generative: lists `generate_prefab_ui` and `search_prefab_components`.
- A small `find_nodes(payload, type)` helper walks `view` (in `tests/experiments/` or a shared `tests/prefab_utils.py`).

`tests/test_csv_dashboard.py` (core):
- Visibility: `csv_dashboard` is `["model"]` with a resourceUri. `dashboard_view` is `["app"]` with no resourceUri.
- The entry result: there's summary text, one `Tab` per dataset, the state has each dataset's `kpis`/`groups`/rows, and the defaults are people → department/salary and sales → region/amount.
- Every `toolCall` in the payload targets a tool that `list_tools` returns, and `_meta.fastmcp.toolNames` is present.
- **Mount guard (gotcha A):** `FastMCP("outer").mount(mcp, namespace="dash")` → the payload's `toolCall.tool == "dash_dashboard_view"`.
- `dashboard_view` returns a plain object (no `result` wrapper) whose values equal `csvtools.column_stats` / `group_by`. A bad column → `ToolError`.
- `OC_FASTMCP_DATA_DIR` pointing to `tests/fixtures` (if datasets exist there; reuse the existing fixture pattern) → tabs follow the datasets.

## Verification (DoD)
- `uv run pytest` passes with the extra installed. `uv run ruff check .` is clean.
- Manual: steps 1–5 render in `fastmcp dev apps`. The `csv_table.py` render is recorded in `docs/reference/apps.md` (the primer's acceptance check).
- `uv run fastmcp list src/oc_fastmcp/servers/csv_dashboard.py` and `uv run python experiments/07_apps/host_check.py` give the expected output.
- Claude Code calls `oc-csv-dashboard`, and the result is recorded in the host matrix.
- Commit on `master` (no push).

## Out of scope
Approval / Choice / Form / FileUpload providers (08). Deployment and claude.ai. Running Generative UI with an LLM (09). The Claude Desktop render check (stretch, backlog).

## Results (2026-11-28)
Built as planned. The details and screenshots are in [docs/reference/apps.md](../../reference/apps.md).

- **Rendering, in `fastmcp dev apps`:** the quickstart, table (the acceptance check), chart, dashboard and custom HTML all render.
  - Headless Chrome drove the dev UI and took the screenshots in `docs/reference/images/apps/`.
  - The dashboard's picker → `dashboard_view` → `SetState` round trip works. So does custom HTML's `callServerTool`.
- **Host check:**
  - Neither the dev preview (`fastmcp-dev 1.0.0`) nor Claude Code (`claude-code 2.1.328`) advertises `io.modelcontextprotocol/ui`. So "don't strip the UI on the extension check" was the right call.
  - Claude Code hides the app-only `dashboard_view`, but hands the model the `structuredContent` (41 K chars of Prefab JSON) instead of the text summary. This is in the backlog.
- **Changes from the plan:**
  - The metric default is the **last** numeric non-id column (sales → amount; the first would be quantity).
  - Group-by candidates must also have fewer distinct values than rows (this leaves out unique keys).
  - Null groups are labelled `(blank)`.
  - `apps_probe` also reports the client name and its extensions.
  - Claude Code was checked with a headless `claude -p` run limited to the one server.
- **Deferred:** the Claude Desktop render check (stretch goal), Generative UI with a model (09), and the upstream report for gotchas A and B. All three are in the backlog.
