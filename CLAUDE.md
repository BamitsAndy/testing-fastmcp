# oc_fastmcp — CLAUDE.md

## Purpose and phase
Local Python sandbox for building and testing **FastMCP** servers and clients from Claude Code, then using them from **opencode** with locally hosted LLMs. **Current phase: Phase 2. Stages 01–08 are done (08's interactive Claude Code check is pending); next is 09.** Start with `docs/plans/phase2/skeleton.md`. Each stage gets its own plan-mode session, kicked off with the prompt at the bottom of its `stage_NN_*.md` primer. Put out-of-scope ideas in `docs/plans/phase2_backlog.md`; do not build them unasked.

## Toolchain rules
- Use **uv** for every Python operation. Never call `pip` directly. The venv is `.venv/`, Python is pinned to **3.13** in `.python-version`.
- Add a runtime dep: `uv add <pkg>`. Add a dev dep: `uv add --dev <pkg>`. Sync: `uv sync`.
- Run anything through `uv run ...`.
- Tests: `uv run pytest`. Lint: `uv run ruff check .` (format: `uv run ruff format .`).
- Do not install anything globally.

## FastMCP version
- Installed: **fastmcp==4.2.6** (exact pin in `pyproject.toml`, extras `apps,code-mode`; `prefab-ui` 0.21.1). This is **FastMCP 4**.
- Docs mapping: unversioned pages = FastMCP 4 (use these). `/docs/v3/` pages = FastMCP 3 (ignore). The docs follow `main` and may be ahead of 4.2.6: check "New in version X" notes, and when unsure read the installed source in `.venv/Lib/site-packages/fastmcp`.
- Use the standalone `fastmcp` package, not `mcp.server.fastmcp`.

## Docs lookup order
1. Local docs MCP server `fastmcp-docs-local` (`.mcp.json`, **matched to 4.2.6**) → `search_docs`, then `read_page`. Needs the one-time fetch (see Run commands).
2. Remote docs MCP server `fastmcp-docs` → `search_fast_mcp`. Tracks `main`: use it for "what's new" or when the local docs have no answer.
3. Fetch the page as markdown by appending `.md` to its URL.
4. Index: `https://gofastmcp.com/docs/llms.txt` (snapshot in `docs/reference/llms.txt`, fetched 2026-11-28).
- **Never load `llms-full.txt` whole.**

## Skills (`.claude/skills/`, installed with `npx skills add https://gofastmcp.com --skill <name> -a claude-code --copy`)
- `fastmcp-server`: writing, extending or reviewing a FastMCP server.
- `fastmcp-client-cli`: discovering or calling tools on any MCP server with `fastmcp list` / `fastmcp call`.

## Layout
- `src/oc_fastmcp/servers/`: FastMCP servers. Each module exposes a module-level `mcp = FastMCP(...)`.
- `src/oc_fastmcp/clients/`: FastMCP clients, runnable as `uv run python -m oc_fastmcp.clients.<name>`.
- `src/oc_fastmcp/generator/`: turns a module's functions into tools (`ModuleProvider`).
- `src/oc_fastmcp/skills_served/`: agent skill folders served over MCP by `servers/skills_server.py`.
- `src/oc_fastmcp/lib/`: plain-Python libraries used by servers. `src/oc_fastmcp/scripts/`: maintenance scripts (`python -m oc_fastmcp.scripts.<name>`).
- `.cache/` (gitignored): fetched docs.
- `tests/`: pytest. Test servers through the in-memory `Client(mcp)` (no network). `asyncio_mode = "auto"`, so no `@pytest.mark.asyncio`.
- `data/`: seeded sample datasets `people.csv` and `sales.csv` (regenerate with `uv run python -m oc_fastmcp.scripts.make_sample_data`, and don't hand-edit them: a test checks they match the generator). `experiments/`: throwaway scripts (never imported by `src/`).
- `.claude/skills/sync-fmcp-builder/`: syncs findings, helpers and the docs snapshot into the offline builder kit `D:\git\fmcp-builder` (only what changed since the last sync; source map and `scripts/delta.py`).
- `docs/plans/`: phase plans and backlog. `docs/plans/phase2/` holds the outcomes, the skeleton plan and the stage primers. `docs/reference/`: notes, version mapping, llms.txt snapshot, findings notes, host matrix (`host_support.md`).

## Run commands (verified 2026-11-28)
- Inspect: `uv run fastmcp inspect src/oc_fastmcp/servers/hello.py`
- stdio (default): `uv run fastmcp run src/oc_fastmcp/servers/hello.py`
- HTTP: `uv run fastmcp run src/oc_fastmcp/servers/hello.py --transport http --port 8765` → `http://127.0.0.1:8765/mcp`
- List / call via stdio: `uv run fastmcp list src/oc_fastmcp/servers/hello.py` · `uv run fastmcp call src/oc_fastmcp/servers/hello.py add a=2 b=3`
- List / call via HTTP: `uv run fastmcp list http://127.0.0.1:8765/mcp --auth none` · `uv run fastmcp call http://127.0.0.1:8765/mcp greet name=World --auth none`
- Docs client: `uv run python -m oc_fastmcp.clients.docs_client ["query"]`
- Local docs (`docs_local`):
  - Fetch once (network, about 12 s): `uv run python -m oc_fastmcp.scripts.fetch_docs [VERSION] [--force]` → `.cache/fastmcp-docs/v4.2.6/`. Re-run after bumping fastmcp.
  - Search: `uv run fastmcp call src/oc_fastmcp/servers/docs_local.py search_docs query="tool transformation"`
  - Read: `uv run fastmcp call src/oc_fastmcp/servers/docs_local.py read_page path=servers/tools`
  - Other tools: `list_sections`, `docs_version`; resource `docs://{path*}`. `OC_FASTMCP_DOCS_DIR` overrides the docs root.
- CSV server (`csv_server`, library `lib/csvtools.py`, datasets from `OC_FASTMCP_DATA_DIR` or `data/`):
  - stdio: `uv run fastmcp call src/oc_fastmcp/servers/csv_server.py profile_dataset dataset=people`
  - Filters are JSON: `uv run fastmcp call src/oc_fastmcp/servers/csv_server.py column_stats dataset=people column=salary 'where=[{"column":"name","op":"contains","value":"an"}]'`
  - HTTP: `uv run fastmcp run src/oc_fastmcp/servers/csv_server.py --transport http --port 8765`, then `uv run fastmcp call http://127.0.0.1:8765/mcp profile_dataset dataset=people --auth none`
  - Demo client: `uv run python -m oc_fastmcp.clients.csv_client [--url http://127.0.0.1:8765/mcp]`
- Generator (`oc_fastmcp.generator`: `ModuleProvider`, `build_server`; see `docs/reference/creation_patterns.md`):
  - Preview a module: `uv run python -m oc_fastmcp.generator statistics [--include G] [--exclude G]`
  - Generated servers: `csv_generated.py` (same tools as `csv_server`), `statistics_generated.py` (18 tools), `math_generated.py` (53 tools, a catalog for Stage 05)
  - `uv run fastmcp call src/oc_fastmcp/servers/statistics_generated.py mean data='[1,2,3]'` → `2.0`
- Skills server (`skills_server`, skills in `src/oc_fastmcp/skills_served/`; see `docs/reference/skills_over_mcp.md`):
  - `uv run fastmcp list src/oc_fastmcp/servers/skills_server.py --skills` → `csv-analysis`, `csv-datasets` (dynamic)
  - Dev reload: `OC_FASTMCP_SKILLS_RELOAD=1 uv run fastmcp run src/oc_fastmcp/servers/skills_server.py --transport http --port 8765`
- Gateway (`gateway`: mounts hello → `hello_*`, csv → `csv_*`, skills un-namespaced; `.mcp.json` entry `oc-gateway`; see `docs/reference/composition_proxy.md`):
  - `uv run fastmcp list src/oc_fastmcp/servers/gateway.py --skills` · `uv run fastmcp call src/oc_fastmcp/servers/gateway.py csv_count dataset=people`
  - Remote docs under `docs_*`: `OC_FASTMCP_GATEWAY_REMOTE=1`, which only works in-process or with `fastmcp run` (try `uv run python experiments/04_proxy/dev_gateway.py`)
  - Discovery mode: `OC_FASTMCP_GATEWAY_DISCOVERY=plain|bm25|regex|code` (`.mcp.json` entry `oc-gateway-code` = Code Mode: `search`, `get_schema`, `execute`). Code Mode needs the `fastmcp[code-mode]` extra (installed).
- Discovery lab (`experiments/05_discovery/`, see `docs/reference/discovery.md`):
  - Benchmark: `uv run python experiments/05_discovery/benchmark.py` · Code Mode demo + sandbox limits: `uv run python experiments/05_discovery/code_mode_demo.py`
  - `uv run fastmcp list experiments/05_discovery/code_mode_server.py` → only `search`, `get_schema`, `execute` (84-tool catalog)
- CSV dashboard App (`csv_dashboard`: `FastMCPApp`, entry `csv_dashboard` + app-only backend `dashboard_view`; `.mcp.json` entry `oc-csv-dashboard`; see `docs/reference/apps.md`):
  - Browser preview (network on first run): `uv run fastmcp dev apps src/oc_fastmcp/servers/csv_dashboard.py --no-reload` → open the printed `http://127.0.0.1:8080/?token=...` URL. On Windows always pass `--no-reload` (with reload, port 8000 can stay taken after stopping).
  - Claude Code doesn't render Apps and passes the tool's `structuredContent` (the ~40 K-char UI JSON) to the model, not the text summary.
- Apps lab (`experiments/07_apps/`): `quickstart.py`, `csv_table.py` (`show_dataset`), `csv_chart.py` (`chart_column`), `custom_html.py`, `generative.py`; preview any with `uv run fastmcp dev apps experiments/07_apps/<file> --no-reload`. What hosts get back: `uv run python experiments/07_apps/host_check.py`.
  - Verify rendering without a person: `experiments/07_apps/screenshot/devshot.sh SERVER LAUNCH_JSON OUT.png [WAIT] [STEPS]` (headless Chrome, clicks allowed). Host check in Claude Code: a headless `claude -p --permission-mode default --strict-mcp-config --mcp-config <one-server.json> ...` run (see `docs/reference/apps.md`).
- HIL lab (`experiments/08_hil/`, see `docs/reference/hil.md`): elicitation tools, app cards, a confirm-gate middleware.
  - **Writes never touch `data/`** (refused). Scratch copy: `uv run python experiments/08_hil/hil_seed.py --reset` → `.cache/hil_data/`, then `OC_FASTMCP_DATA_DIR=.cache/hil_data`.
  - Both eras: `uv run python experiments/08_hil/hil_client.py` (scripted accept/decline/cancel). `ctx.elicit` only works on handshake (`mode="legacy"`) connections; the `Client` default, `fastmcp call` and Claude Code use 2026-07-28 (the guard pattern, `InputRequiredResult`). Use `hil_ask.ask()` for both.
  - Answer from the CLI over HTTP: `printf 'true
' | uv run fastmcp call http://127.0.0.1:8765/mcp delete_rows dataset=people 'where=[...]' --auth none`.
  - Apps: `uv run fastmcp dev apps experiments/08_hil/hil_apps.py --no-reload`. Claude Code: `claude --strict-mcp-config --mcp-config experiments/08_hil/claude_hil.json` from the repo root; headless `claude -p` answers every prompt with cancel.
- HTTP launcher (`oc-serve`, registry `serve.toml`, pids and logs in `.cache/run/`; see `docs/reference/serving_http.md`):
  - **`.mcp.json` points at these HTTP servers** (docs-local, gateway, gateway-code, csv-dashboard): run `uv run oc-serve up` before starting Claude Code.
  - `uv run oc-serve up [NAMES|--all]` · `status` · `logs NAME [-f]` · `down [NAMES]` · `fg [NAMES]` (Ctrl-C stops all). Ports: hello 8765, csv 8766, docs-local 8767, gateway 8768, gateway-code 8769, csv-dashboard 8770, skills 8771.
  - Harness config: `uv run oc-serve config claude|opencode [NAMES]` (names prefixed `oc-http-`). From any cwd: `.\serve.ps1 ...` / `./serve.sh ...`.
  - Readiness is a `Client` connect: `client.ping()` gets "Method not found" over 2026-07-28 HTTP.
- Labs: `experiments/04_proxy/`, `experiments/05_discovery/`, `experiments/06_skills/`, `experiments/07_apps/` and `experiments/08_hil/` (each has a README). Lab tests live in `tests/experiments/` (its conftest puts the lab folders on `sys.path`).
- `pytest-timeout` is on: `timeout = 120` per test (`pyproject.toml`).
- `fastmcp list/call <file.py>` does **not** pass project env vars (`OC_FASTMCP_*`) to the server: the stdio client forwards only a safe list. Use HTTP, an MCP config `env`, or `StdioTransport(env=...)`.
- A source containing `:` (e.g. `"uv run fastmcp run https://..."`) needs `fastmcp list --command "..."`.
- Windows: `fastmcp call` output garbles non-ASCII (e.g. `…`) unless `PYTHONIOENCODING=utf-8` is set.
- `fastmcp run` ignores `if __name__ == "__main__"`.

## Definition of done
- `uv run pytest` passes.
- `uv run ruff check .` is clean.
- The behaviour is verified by actually running it (test, CLI call or client run), not by inspection.
