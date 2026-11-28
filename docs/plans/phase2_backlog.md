# Phase 2 backlog

Ideas deferred from Phase 1. Most are now promoted to Phase 2 stages: see `docs/plans/phase2/skeleton.md`. New out-of-scope ideas found during a stage go at the bottom.

## Promoted to stages (2026-11-28)
- Brainstorm project outcomes and write stage plans: done in `phase2/outcomes.md` and `phase2/skeleton.md`, one primer per stage.
- Local docs knowledge base strategy (OKF, repo clone, indexed llms-full.txt and so on): [stage 01](phase2/stage_01_local_docs.md).
- CSV tools over `data/` sample datasets: [stage 02](phase2/stage_02_csv_toolkit.md).
- Proxy / composition patterns (mounting, `fastmcp run <url>` proxying): [stage 04](phase2/stage_04_composition_proxy.md).
- Apps / dashboards: [stage 07](phase2/stage_07_apps_dashboards.md). Human-in-the-loop (elicitation): [stage 08](phase2/stage_08_human_in_the_loop.md).
- opencode integration with locally hosted LLMs: [stage 09](phase2/stage_09_opencode_local_llms.md).
- Skills-over-MCP (`SkillsDirectoryProvider`, `fastmcp list --skills`): [stage 06](phase2/stage_06_skills_over_mcp.md).
- Network-dependent check for `docs_client`: manual check list in [stage 01](phase2/stage_01_local_docs.md).
- TypeScript: late optional [stage 10](phase2/stage_10_typescript_fastmcp.md).
- Stretch (decision-model gate, logging, other capabilities): [stage 11](phase2/stage_11_stretch.md).

## Still backlog
- Optional test plugins the FastMCP repo uses: `pytest-xdist`, `inline-snapshot`. Adopt on demand. (`pytest-timeout` was adopted in Stage 05.)
- Embeddings / vector search over the docs (if stage 01's plain search falls short).

## New ideas (add below)
- (Stage 03) Generator: wrap **class methods**, with one instance per server or per session.
- (Stage 03) Generator: **agentic enrichment**, where an LLM writes tool and parameter descriptions for weakly documented modules (e.g. `statistics` has no `Args:` sections). Store the results as `overrides`.
- (Stage 03) Generator: a declarative config file (`tools.toml`) instead of Python options.
- (Stage 02) MCP logging (`ctx.info`) is deprecated by SEP-2577. Find out what replaces it before Stage 11B (observability).
- (Stage 04 → 09) `fastmcp-remote` (`uvx fastmcp-remote <url>`) as the stdio bridge to remote servers for opencode.
- (Stage 04 → 05) Gateway-level visibility and renames over large proxied catalogs (`experiments/04_proxy/dev_gateway.py` is the seed).
- (Stage 04 → 08) `ctx.elicit` only works in legacy mode, and never through a proxy to a stdio upstream. Try the modern-era `InputRequiredResult` pattern and see whether it crosses proxies. **Done in Stage 08:** it crosses a mount, an in-process proxy and a stdio-backed proxy (`docs/reference/hil.md` P6).
- (Stage 04) An `oc-gateway-remote` `.mcp.json` entry with `env: {OC_FASTMCP_GATEWAY_REMOTE: "1"}`, if a host needs the docs proxy.
- (Stage 06) A sync script that installs MCP-served skills into `.claude/skills/` (`read_skill` + `to_directory`), because Claude Code doesn't surface MCP skills natively (confirmed in S10). `experiments/06_skills/read_skills.py --install` is the seed.
- (Stage 06) `SkillManifestProvider` over a non-file store (SQLite).
- (Stage 05) A slimmer BM25 `search_result_serializer` (name + one-line description + required params): a search currently returns ~8 K chars of full schemas.
- (Stage 05 → 09) Run the benchmark tasks with real local models in each discovery mode and record the success rate, not just the cost.
- (Stage 05) Auth-scoped session visibility (`ctx.enable_components`): without auth it leaks (in-memory) or raises (HTTP) on modern connections.
- (Stage 07) Report upstream: in a `FastMCPApp` UI tool, `ToolResult(structured_content=PrefabApp(...))` serializes without the app name, so `CallTool` references aren't rewritten when mounted (`tools/base.py:187`). Also `CallTool(result_key=...)` is silently dropped in prefab-ui 0.21.1. Repro in `docs/reference/apps.md` gotchas A/B.
- (Stage 07) Claude Code hands App tools' `structuredContent` (the Prefab JSON, ~40 K chars for `csv_dashboard`) to the model instead of the `content` summary, and no host advertises `io.modelcontextprotocol/ui`. Options: gate on client name (`claude-code`), a `text_only` argument, or a slimmer initial state (lazy-load table rows with `on_mount` → `CallTool`).
- (Stage 07, stretch) Render check in Claude Desktop (stdio entry in `claude_desktop_config.json` → `uv run --directory <repo> python -m oc_fastmcp.servers.csv_dashboard`), and record the Apps rows for it in `host_support.md`.
- (Stage 07 → 09) Generative UI with a real model: `experiments/07_apps/generative.py` (`generate_prefab_ui` runs model-written Prefab code in a Pyodide sandbox).
- (Stage 07) Dashboard filters: a `where` builder in the UI (column / op / value) passed through `dashboard_view`.
- (Stage 08) Report upstream: stock `FormInput` passes `on_submit` as a list, so prefab-ui doesn't fill in the form values and `submit_form` gets `{}` (gotcha D in `docs/reference/hil.md`; pinned by `test_stock_form_input_submits_no_values`). Switch the lab back to `FormInput` once it's fixed.
- (Stage 08) If guarded writes ever move into core `csv_server`, promote the row-matching helper (`hil_write._matching_indexes` uses `csvtools._load` / `_filter`) to a public `csvtools` function.
- (Stage 08 → 09) Elicitation and the confirm gate in opencode: which era does it negotiate, and does it show prompts?
- (Stage 08 → 11) The decision-model gate: plug a model into `ConfirmGate(decide=...)` (`experiments/08_hil/hil_gate.py`). Background tasks must use the guard pattern too (`ctx.elicit` raises inside a task).
- (Stage 08) `fastmcp call`'s terminal elicitation prompt doesn't list the choices for option fields (`value (string)`). Possible upstream improvement.
