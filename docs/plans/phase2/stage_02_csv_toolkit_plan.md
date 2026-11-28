# Stage 02 plan: CSV toolkit

Primer: [stage_02_csv_toolkit.md](stage_02_csv_toolkit.md) · Planned 2026-11-28

## Context
The CSV toolkit is the backbone of Phase 2: stages 03–09 all build on it. Its logic lives in a plain library, kept free of FastMCP so Stage 03 can generate a server from the same functions and compare it with this hand-wired one.

## Decisions (agreed 2026-11-28)
| Question | Decision |
|---|---|
| Engine | **stdlib** `csv` + `statistics`. No new dependencies. |
| Datasets | **`people.csv`** (200 rows) + **`sales.csv`** (1000 rows, linked by `person_id`). Seeded, committed. No deliberately messy file, though `people.city` has a few blanks so null counts are visible. |
| Filter shape | **Structured list** `where=[{column, op, value}]`, combined with AND. Ops: `eq ne lt le gt ge contains startswith in is_null not_null`. Text comparisons ignore case. |
| Write tools | **Deferred to Stage 08** (guarded with elicitation there). Stage 02 is read-only. |
| Dataset root | Env `OC_FASTMCP_DATA_DIR`, defaulting to `<repo>/data`. Read at call time, so tests and opencode (09) can point elsewhere. Only `*.csv` directly in the root counts as a dataset, so `data/local/` is ignored. |

## Verified in 4.2.6 source
- `fastmcp call` coerces `key=value` arguments from the tool's input schema. Array and object parameters (including nullable ones such as `list[Condition] | None`) are parsed as JSON (`cli/client.py: coerce_value`). So this works: `where='[{"column":"department","op":"eq","value":"Sales"}]'`.
- `Context.report_progress(progress, total, message)` and `ctx.info/debug/warning` exist.

## Deliverables
1. **`src/oc_fastmcp/lib/paths.py`:** a shared `find_repo_root()`, moved out of `docs_index.py` (which imports it from here).
2. **`src/oc_fastmcp/scripts/make_sample_data.py`** (`uv run python -m oc_fastmcp.scripts.make_sample_data`): `random.Random(42)`.
   - `people`: `id, name, department, city, salary, hired, active`
   - `sales`: `order_id, person_id, date, region, product, category, quantity, unit_price, amount`
   - Written to `data/`.
3. **`src/oc_fastmcp/lib/csvtools.py`:** no FastMCP imports. Google-style docstrings with an `Args:` section, because Stage 03 reads them. `__all__` lists exactly the tool functions, which gives Stage 03 its filter.
   - Loading: types are inferred per column (int / float / bool / date / str), blanks become `None`, and results are cached by (path, mtime). Dataset names are checked against the listing (no path traversal). Errors raise `CsvToolsError(ValueError)` with a helpful message (e.g. listing the valid columns).
   - Single tools:
     - `list_datasets()`
     - `describe(dataset)`
     - `search_by_name(dataset, query, column="name", mode="contains"|"exact"|"regex", limit=20)`
     - `count(dataset, where=None)`
     - `column_stats(dataset, column, where=None)`, returning count, nulls, distinct, min, max, plus mean, median and stdev for numeric columns
     - `filter_rows(dataset, where=None, columns=None, limit=20)`
     - `group_by(dataset, by, agg="count"|"sum"|"mean"|"median"|"min"|"max", column=None, where=None)`
     - `top_n(dataset, column, n=5, ascending=False, where=None)`
   - Workflow tools:
     - `profile_dataset(dataset, sample=5)`: schema + stats for every column + sample rows
     - `find_and_summarise(dataset, query, column="name", mode="contains")`: matches + stats for each numeric column
     - `compare_groups(dataset, by, column)`: per-group count, mean, median, min and max, plus overall
   - Return types are `TypedDict`s, so the schemas carry structure.
4. **`src/oc_fastmcp/servers/csv_server.py`:** hand-wired `mcp = FastMCP("csv")`.
   - Each library function is exposed under the same name.
   - The workflow tools take `ctx` for `info` logging and `report_progress` (`profile_dataset` reports per column).
   - `CsvToolsError` → `ToolError`.
   - Resources: `csv://datasets`, `csv://{dataset}/schema`, `csv://{dataset}/sample`.
   - Prompt: `analyse_dataset(dataset, question)`.
5. **`src/oc_fastmcp/clients/csv_client.py`** (`uv run python -m oc_fastmcp.clients.csv_client [--url URL]`): scripted demo.
   - Steps: list datasets → profile people → find_and_summarise "an" → compare_groups sales by region → a resource read.
   - Shows progress and log messages through client handlers.
   - Default: the stdio server file. `--url` targets HTTP.
6. **Tests:**
   - `tests/test_csvtools.py`: a small handwritten CSV in `tmp_path` for exact numbers. Covers type inference, nulls, every filter op, errors, and traversal rejection.
   - `tests/test_csv_server.py`: through `Client(mcp)`. Covers the listing (tools, resources, templates, prompt), `result.data`, progress and log handlers firing, and errors arriving as `ToolError`.
   - `tests/test_sample_data.py`: regenerating into `tmp_path` reproduces the committed `data/*.csv` row for row.
7. **Docs:** CLAUDE.md run commands + layout; primer status; skeleton tick.

## Verification
- `uv run fastmcp list src/oc_fastmcp/servers/csv_server.py` shows 11 tools, 1 resource + 2 templates, and 1 prompt.
- stdio: `uv run fastmcp call src/oc_fastmcp/servers/csv_server.py profile_dataset dataset=people`.
- HTTP: `uv run fastmcp run src/oc_fastmcp/servers/csv_server.py --transport http --port 8765`, then `uv run fastmcp call http://127.0.0.1:8765/mcp profile_dataset dataset=people --auth none`.
- `uv run python -m oc_fastmcp.clients.csv_client` runs end to end, over stdio and with `--url`.
- `uv run pytest` passes and `uv run ruff check .` is clean.

## Results (2026-11-28)
- **Tests:** `uv run pytest` → 99 passed (Stage 02 added 60: library 41, server 15, sample data 2, plus parametrised cases). `uv run ruff check .` is clean.
- **Listing:** `fastmcp list` shows 11 tools, `csv://datasets` and the prompt. The two templates are checked in tests, because `--resources` doesn't list templates.
- **stdio:** `profile_dataset dataset=people` and `column_stats` with a JSON `where` both work over the CLI. Bad input gives a clean error, e.g. `Error: Unknown dataset 'nope'. Available: people, sales`.
- **HTTP (port 8765):** `profile_dataset` and `group_by` work through `fastmcp call ... --auth none`. The server was stopped afterwards.
- **Client:** `csv_client` runs end to end over stdio and with `--url`. Progress (`0/7 … 7/7 done`) and `ctx.info` messages arrive over both transports.
- **Sample data:** people 200 rows (6 blank cities), sales 1000 rows (Sales staff only, order ids in date order). Mean salary where name contains "an": 59,746.32 over 95 people (the Stage 05 benchmark task).
- **Findings** (recorded in `docs/reference/README.md`):
  - MCP logging is deprecated (SEP-2577) but still works.
  - Passing the stdio server as a plain string is deprecated, so the client passes a `Path`.
  - Tool schemas inline their `$defs`.
  - Plain exceptions log a traceback, so the server converts `CsvToolsError` to `ToolError`.
- **Deviations from the plan:**
  - The single tools are registered straight from the library through a small `functools.wraps` error wrapper. Their names, signatures and docstrings come from `csvtools`. That makes the Stage 03 parity comparison about discovery and naming, not hand-written schemas.
  - `csvtools.py` doesn't use `from __future__ import annotations`. Annotations are evaluated eagerly, so wrapped functions resolve their types regardless of the module they're registered from.
  - Search and filter tools return `{total, rows}`, so a model knows when results were cut off.
