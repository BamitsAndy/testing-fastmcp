# Stage 07: Apps and dashboards

**Type:** lab → core (dashboard) · **Depends on:** 02 · **Status:** done 2026-11-28 (dev-apps rendering verified with screenshots; Claude Code host check done; Claude Desktop check deferred as a stretch goal). Plan + results: [stage_07_apps_dashboards_plan.md](stage_07_apps_dashboards_plan.md). Findings: `docs/reference/apps.md`.

## Goal
Try FastMCP Apps, which are interactive UIs rendered in the host conversation:
1. a simple CSV table/chart tool
2. a small CSV **dashboard** as the follow-on

Find out which hosts can render them.

## What's known
- **Needs the extra:** `uv add "fastmcp[apps]==4.2.6"` (pulls `prefab-ui>=0.18`).
- `FastMCPApp` (`fastmcp.FastMCPApp`, `apps/app.py`) wires a UI to backend tools, with managed visibility.
- `fastmcp.apps` exports `AppConfig`, `PrefabAppConfig`, `ResourceCSP`, `ResourcePermissions` and `UI_MIME_TYPE`.
- Prefab "Interactive Tools" give tables, charts and dashboards from Python. "Generative UI" (`apps/generative.py`) lets the LLM build Prefab UIs. Custom HTML apps use the MCP Apps extension directly.
- **Local preview:** `uv run fastmcp dev apps <server>` (`cli/apps_dev.py`). This is how we verify, because the Claude Code terminal can't render the UI.
- Docs:
  - https://gofastmcp.com/docs/apps/overview.md
  - https://gofastmcp.com/docs/apps/quickstart.md
  - https://gofastmcp.com/docs/apps/prefab.md
  - https://gofastmcp.com/docs/apps/fastmcp-app.md
  - https://gofastmcp.com/docs/apps/generative.md
  - https://gofastmcp.com/docs/apps/low-level.md
  - https://gofastmcp.com/docs/apps/development.md
  - https://gofastmcp.com/docs/apps/examples.md
  - https://gofastmcp.com/docs/apps/architecture.md

## Experiments
1. Run the Apps quickstart as-is with `fastmcp dev apps`.
2. **CSV table app:** `show_dataset(dataset, where)` renders a sortable table.
3. **CSV chart app:** `chart_column(dataset, column, by)` renders a bar/line chart.
4. **Dashboard:** one FastMCPApp with a dataset picker + KPI tiles + chart + table, backed by the stage 02 tools. Candidate for promotion to `servers/csv_dashboard.py`.
5. Generative UI: let the model build a view (needs an LLM host, so possibly deferred to 09).
6. Host check: which hosts render Apps (Claude Desktop / claude.ai, Claude Code, opencode)? What does a non-rendering host get back (the text fallback)?

## Open questions for the deep session
- Prefab components versus custom HTML for the dashboard?
- How do we test UI tools offline? Assert on the returned structure and metadata through `Client(mcp)`, not on pixels.
- Is Claude Desktop available as a rendering host for a manual check?

## Candidate deliverables
- `experiments/07_apps/` (quickstart, table, chart)
- `src/oc_fastmcp/servers/csv_dashboard.py` (if it gets promoted)
- `docs/reference/apps.md`
- Host matrix rows: "Apps (Prefab)", "Apps (custom HTML)", "Generative UI".

## Acceptance checks
- `uv run fastmcp dev apps experiments/07_apps/csv_table.py` renders the table in the browser preview. This is a manual check; record it with a screenshot or note.
- Tests assert that the tool results carry UI resources / metadata.
- `uv run pytest` passes with the extra installed.

## Out of scope
Approval / Choice / Form providers (08). Deployment.

## Kickoff prompt
> Plan Stage 07 (Apps & dashboards lab) from `docs/plans/phase2/stage_07_apps_dashboards.md`. Add the apps extra, read `fastmcp/apps/` and `cli/apps_dev.py` in 4.2.6, and plan the quickstart → table → chart → dashboard steps, verified with `fastmcp dev apps`, plus structural tests. Save the plan as `docs/plans/phase2/stage_07_apps_dashboards_plan.md`.
