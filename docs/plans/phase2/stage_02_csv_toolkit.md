# Stage 02: CSV toolkit (library + server + client)

**Type:** core · **Depends on:** — · **Status:** done 2026-11-28 ([plan and results](stage_02_csv_toolkit_plan.md))

## Goal
A CSV toolkit that later stages all build on. A plain Python library holds the logic, and a hand-wired FastMCP server exposes it in two styles:
- **single tools** that are easy to compose (good for Code Mode later)
- **workflow tools** for common multi-step tasks

A client and a seeded sample dataset go with it.

## What's known
- Patterns:
  - `@mcp.tool` with typed parameters, which gives structured output through `result.data`.
  - Resources and resource templates for dataset listing and schema.
  - Prompts for analysis recipes.
  - The in-memory `Client(mcp)` for tests (see `tests/test_hello.py`).
  - `ctx` for logging and progress on longer workflows (`fastmcp.Context`).
- Keeping the library separate (`lib/csvtools.py`) is deliberate. Stage 03 generates a server from the same library and compares it with this one.
- Docs:
  - https://gofastmcp.com/docs/servers/tools.md
  - https://gofastmcp.com/docs/servers/resources.md
  - https://gofastmcp.com/docs/servers/prompts.md
  - https://gofastmcp.com/docs/servers/context.md
  - https://gofastmcp.com/docs/servers/progress.md
  - https://gofastmcp.com/docs/servers/testing.md
  - https://gofastmcp.com/docs/clients/tools.md

## Candidate tool set
- **Single tools:**
  - `list_datasets()`
  - `describe(dataset)`, which returns the schema and row count
  - `search_by_name(dataset, column, query, mode=contains|exact|regex)`
  - `count(dataset, where)`
  - `column_stats(dataset, column)`, which returns min/max/mean/median/distinct
  - `filter_rows(dataset, where, limit)`
  - `group_by(dataset, by, agg, column)`
  - `top_n(dataset, column, n)`
- **Workflow tools:**
  - `profile_dataset(dataset)`: schema, stats for every column, nulls, sample rows.
  - `find_and_summarise(dataset, column, query)`: search, then stats on the matches.
  - `compare_groups(dataset, by, column)`.
- **Resources:** `csv://datasets`, `csv://{dataset}/schema`, `csv://{dataset}/sample`.
- **Prompts:** `analyse_dataset(dataset, question)`.

## Open questions for the deep session
- **Engine:** stdlib `csv` + `statistics` (no deps, and pairs with stage 03's `statistics` target) or `polars`/`pandas` (more capable)? Default: stdlib for the library; revisit later if it's too slow.
- **Dataset theme and size:** for example people/employees (names make "search by name" natural), sales or products. A seeded generator script makes it reproducible. Should one dataset be deliberately messy (nulls, odd types)?
- How is the `where` filter expressed: a structured list of `{column, op, value}` or a mini expression string? Structured is safer and easier for small LLMs.
- Write tools such as `append_row` and `delete_rows`? They'd give stage 08 (HIL) something to guard. Possibly defer them to 08.
- Should the dataset root be configurable (env var or settings) for the opencode stage?

## Candidate deliverables
- `scripts/make_sample_data.py` → `data/people.csv`, `data/sales.csv` (small, committed).
- `src/oc_fastmcp/lib/csvtools.py`: pure, typed, docstringed functions. Stage 03's generator relies on the docstrings.
- `src/oc_fastmcp/servers/csv_server.py`
- `src/oc_fastmcp/clients/csv_client.py`: a scripted demo of a workflow, also usable as an example.
- `tests/test_csvtools.py` (library) and `tests/test_csv_server.py` (via `Client(mcp)`).
- CLAUDE.md run commands for the CSV server.

## Acceptance checks
- `uv run fastmcp list src/oc_fastmcp/servers/csv_server.py` shows the expected tools, resources and prompts.
- `uv run fastmcp call src/oc_fastmcp/servers/csv_server.py profile_dataset dataset=people` works over stdio, and the same call works over HTTP on port 8765.
- `uv run python -m oc_fastmcp.clients.csv_client` runs end to end.
- `uv run pytest` passes and ruff is clean.
- Also try in opencode: after stage 09.

## Out of scope
Apps UI (07), elicitation (08), Code Mode (05), generator (03).

## Kickoff prompt
> Plan Stage 02 (CSV toolkit) from `docs/plans/phase2/stage_02_csv_toolkit.md`. Decide the engine, the dataset theme and the filter shape (ask me if unsure), then plan the library, server, client, sample-data generator and tests. Keep the library free of FastMCP imports so Stage 03 can generate tools from it. Save the plan as `docs/plans/phase2/stage_02_csv_toolkit_plan.md`.
