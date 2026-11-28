# Stage 05 plan: discovery at scale (Tool Search, Code Mode, visibility)

Primer: [stage_05_discovery_at_scale.md](stage_05_discovery_at_scale.md) · Planned 2026-11-28

## Context
Small local models (Stage 09) suffer most from big tool lists. This lab compares four ways to expose one 84-tool catalog on the same scripted task set: plain listing, BM25 search, Regex search and Code Mode. It also covers visibility controls, so the findings turn into a per-host recommendation and a gateway setting that Stage 09 can just switch on.

## Findings from 4.2.6 source and probes (2026-11-28)
### Search transforms (`fastmcp.server.transforms.search`)
- `BM25SearchTransform` / `RegexSearchTransform(*, max_results=5, always_visible=None, search_tool_name="search_tools", call_tool_name="call_tool", search_result_serializer=None)`.
- `list_tools` becomes the pinned tools plus `search_tools` and `call_tool`.
  - The search output is the matching tools' full `list_tools` JSON.
  - `call_tool(name, arguments)` only reaches tools the caller could discover.
- **Hidden ≠ uncallable.** `get_tool` passes unknown names downstream, so calling a hidden tool directly by name still works. The client warns `Tool csv_count not listed by server, cannot validate any structured content`.
- Probe: BM25 `search_tools("mean salary statistics column")` with `max_results=3` → `csv_column_stats`, `csv_compare_groups`, `csv_profile_dataset`.

### Code Mode (`fastmcp.experimental.transforms.code_mode`, extra `code-mode` → `pydantic-monty` 1.7.0, added)
- `CodeMode(*, sandbox_provider=None, discovery_tools=None, execute_tool_name="execute", execute_description=None, max_tool_calls=50, wall_clock_timeout_secs=None)`.
  - The default discovery tools are `Search()` (BM25, `detail` brief/detailed/full, `limit`, `tags`) and `GetSchemas()`, giving 3 tools: `search`, `get_schema`, `execute`.
  - `GetTags` and `ListTools` are optional extras.
- `MontySandboxProvider(limits=...)`: the default is `max_feed_duration_secs=30`, `max_memory=100 MB`. `max_turn_duration_secs`, `max_recursion_depth` and `gc_interval` can also be set. Sandbox time **excludes** host tool calls, so `wall_clock_timeout_secs` bounds the whole run.
- **Sandbox probe** (limits 2 s and 50 MB, `max_tool_calls=3`):

  | Code | Result |
  |---|---|
  | `open('pyproject.toml')` | `PermissionError` (virtual FS) |
  | `import os; os.getcwd()` | `'/'` (works, but virtual) |
  | `__import__` | `NameError` |
  | `eval('1+1')` | `2` (works, inside the sandbox) |
  | `import json` / `import math`, classes, f-strings, comprehensions | work |
  | `asyncio.gather(call_tool(...), call_tool(...))` | works (parallel calls) |
  | 5 calls with a cap of 3 | `Tool call limit exceeded: at most 3` |
  | `while True: pass` | `TimeoutError: feed time limit exceeded` after 2.0 s |
  | `'a' * 10**9` | `MemoryError: memory limit exceeded` |
  | Unknown tool / bad args | a clear `ToolError` (`call_tool('csv_count') failed: Unknown dataset 'nope'...`), and `try/except` inside the code can catch it |
  | No `return` | `None` |
- **Gotcha:** `call_tool` returns *structured content*, so a primitive result comes back wrapped: `hello_add` → `{"result": 3}`.
- A chained `execute` gives the right answer: `csv_search_by_name` (95 matches) + `csv_column_stats` with `where` → mean salary 59746.32.
- `CodeModeClient(client_or_group, ...)` (`fastmcp.experimental.client.code_mode`) gives the same 3 meta-tools on the **client side** over a `ClientGroup`, with no server support needed. Probed: `execute` over hello + csv → `{'result': 5}`.
- `jev_search` ranks with TypeSafe's hosted model (API key, network). Noted only.

### Visibility
- `server.disable(names=, keys=, version=, tags=, components=)` / `enable(...)` (a `Visibility` transform). A disabled tool isn't listed and calls fail `Unknown tool`. A parent's `disable(tags={"workflow"})` applies to mounted children.
- Search and Code Mode respect visibility: a disabled tool is invisible to `search_tools` and to `execute` / `call_tool` (`Unknown tool`).
- **Per-session unlock** (`await ctx.enable_components(tags={"write"})`):

  | Connection | Result |
  |---|---|
  | Legacy (2025-11-25), in-memory or HTTP | Scoped correctly: session A unlocks, a fresh session B is still locked |
  | Modern (2026-07-28), in-memory, no auth | **Leaks:** B sees the unlocked tool (same anonymous client identity) |
  | Modern HTTP, no auth | **Raises** `Session visibility rules are scoped to a client, and this unauthenticated request carries no client identity: MCP 2026-07-28 HTTP connections have no session. Add authentication...` |

### Catalog sizes (84 tools = gateway 13 + `statistics_generated` 18 + `math_generated` 53)
| Mode | Listed tools | `list_tools` JSON |
|---|---|---|
| plain | 84 | 57,102 chars |
| BM25 | 2 | 1,203 |
| Regex | 2 | 1,359 |
| Code Mode | 3 | 2,360 |

## Decisions
| Question | Decision | Why |
|---|---|---|
| Catalog | `experiments/05_discovery/discovery_catalog.py`: `build_catalog()` = `build_gateway()` + `stats_*` (18) + `math_*` (53) = 84 tools. `build_mode(mode)` applies the transform. | It reuses Stage 03's generated servers, the "50+" target, and mixes CSV with numeric look-alikes (`mean`, `fmean`, `column_stats`), which makes search hard. |
| One server per mode | `plain_server.py`, `bm25_server.py`, `regex_server.py`, `code_mode_server.py`, each with `mcp = build_mode(...)`. | Primer deliverable and acceptance path. Probed: sibling imports work under `fastmcp list`. |
| Driving tasks without an LLM | A **scripted agent** per mode makes the calls an ideal model would make, over a real `Client`, and records every request and response. Every mode must give the same answers. | Deterministic, and it checks that each mode can do the task at all. LLM runs come in 09. |
| Metrics | Per task and mode: round trips; upfront listing chars; chars the model would read (requests + responses); approximate tokens = chars/4; whether search found the needed tool in its top 5. | chars/4 is enough to compare modes (an order of magnitude apart). No `tiktoken` dep. |
| Task set | T1 profile `people`. T2 mean salary where name contains "an". T3 = T1 then T2 (the primer task). T4 cross-server: salary of all `people` rows → `stats_median` + `stats_stdev` (data passes through the model in plain/search, stays in the sandbox in Code Mode). T5 numeric: `math_hypot` doesn't exist, so `math_sqrt(math_pow(3,2)+math_pow(4,2))`, showing chaining small tools. | Covers a single call, chaining, and moving bulky data. |
| Gateway discovery switch (core) | `build_gateway(*, remote_docs=False, discovery="plain")`, with `discovery` from `OC_FASTMCP_GATEWAY_DISCOVERY` (`plain` / `bm25` / `regex` / `code`). Add an `oc-gateway-code` entry to `.mcp.json` with `env`. | Needed to check Code Mode in Claude Code (a launch that works from any cwd plus an env var), and Stage 09 can pick a mode per model. Small, tested. |
| Visibility lab | `experiments/05_discovery/visibility_server.py`: a notes store with `list_notes` (read), `add_note` / `clear_notes` (write, disabled by default), `unlock_writes` (admin). | Primer experiment 5 ("hide write tools by default"); the CSV tools are all read-only. |
| `pytest-timeout` | **Adopt** (dev dep), global `timeout = 120`. | Sandbox and subprocess tests could hang. It closes the backlog item. |
| Tests | `tests/experiments/test_discovery.py` imports the lab modules (a conftest adds `experiments/05_discovery` to `sys.path`). Core gateway switch tests go in `tests/test_gateway.py`. | Skeleton convention for lab tests. |

## Deliverables
1. `pyproject.toml`: `fastmcp[code-mode]==4.2.6` (done), dev `pytest-timeout`, `timeout = 120`.
2. **Lab** `experiments/05_discovery/`:
   - `discovery_catalog.py`
   - the four mode servers
   - `benchmark.py`: the scripted agents, the task set and a markdown table (`--json` too)
   - `code_mode_demo.py`: experiment 3, one `execute` script chaining search → filter → stats; plus the safety cases (experiment 4)
   - `visibility_server.py`
   - `README.md`
3. **Core:** `servers/gateway.py` gets the `discovery` switch. `.mcp.json` gets `oc-gateway-code`.
4. **Tests** (offline):
   - `tests/experiments/test_discovery.py`:
     - The catalog has 84 tools; each mode lists the expected meta-tools only. **(acceptance)**
     - A scripted `execute` chaining 3 CSV tools (`search_by_name` → `filter_rows` → `column_stats`) gives the right answer. **(acceptance)**
     - Safety: call cap, CPU time, memory, `open`, `__import__`, wall-clock timeout with a slow tool, tool errors catchable.
     - Search finds the target tool for each benchmark task, and the benchmark answers agree across modes.
     - Visibility: hidden by default; disabled tools are invisible to search and Code Mode; legacy unlock is per-session; modern in-memory leaks (pinned).
   - `tests/test_gateway.py`: each `discovery` mode lists the right tools, and calls still work through the meta-tools.
5. **Docs:**
   - `docs/reference/discovery.md`: the template sections, the benchmark table, and a recommendation per host / model size.
   - Host matrix rows: Tool Search, Code Mode, visibility.
   - CLAUDE.md run commands, primer status, skeleton tick, backlog.

## Verification
- `uv run fastmcp list experiments/05_discovery/code_mode_server.py` shows only `search`, `get_schema`, `execute`. **(acceptance)**
- `uv run python experiments/05_discovery/benchmark.py` prints the table. **(acceptance: table filled in the note)**
- `uv run python experiments/05_discovery/code_mode_demo.py`.
- `uv run pytest`, `uv run ruff check .`.
- **Claude Code (manual, new session):** approve `oc-gateway-code`; check `/mcp` lists 3 tools; ask a T3 question and see whether the model writes an `execute` script. Record it in the matrix.

## Out of scope
LLM-in-the-loop evaluation (09). The decision gate (11). `jev_search` (hosted).

## Results (2026-11-28)
- **Tests:** `uv run pytest` → 194 passed (30 new: `tests/experiments/test_discovery.py` 24, `tests/test_gateway.py` 6). `uv run ruff check .` is clean. `pytest-timeout` is on (`timeout = 120`).
- **Acceptance:**
  - `uv run fastmcp list experiments/05_discovery/code_mode_server.py` → `search`, `get_schema`, `execute` only.
  - `test_execute_chains_three_csv_tools`: one `execute` chains `csv_search_by_name` → `csv_filter_rows` → `csv_column_stats`, matching `csvtools` (on people: 95 name matches, 18 engineers, mean salary 85,255.56).
  - The benchmark table is in `docs/reference/discovery.md`: listing 57,102 chars (plain) vs 1,203 / 1,359 / 2,360 (bm25 / regex / code). Code Mode takes 3 round trips on every task; all answers agree across modes.
- **Safety:** files, `__import__`, the call cap, CPU, memory and the wall clock are all blocked with clear errors. `import os` (virtual FS), `eval` and `asyncio.gather` work.
- **Visibility:** tag-disabled tools are invisible to listings, calls, search and Code Mode. The per-session unlock is scoped only on legacy connections; on modern ones it leaks in-memory and raises over HTTP (both pinned or recorded).
- **Gateway:** `discovery=plain|bm25|regex|code` (`OC_FASTMCP_GATEWAY_DISCOVERY`). `oc-gateway-code` was added to `.mcp.json` and verified from `docs/plans` through an MCP config with `env` → 3 tools.
- **Claude Code check (2026-11-28):** `oc-gateway-code` lists only `search`, `get_schema`, `execute`. For the T3 question ("profile people, then the mean salary for names containing 'an'") the model ran `search` → `get_schema` → one `execute` chaining `csv_profile_dataset`, `csv_column_stats` and `csv_count` (200 rows, mean 62,349; 95 matches, mean 59,746.32), matching plain `oc-gateway`. Its first script hit a new sandbox gotcha (generator expressions are lists, so `next(<genexpr>)` fails: discovery.md gotcha 7) and it recovered with a loop. Recorded in the host matrix (note 14).
- **Deviations from the plan:**
  - Regex patterns had to drop the `^...$` anchors (they match the joined text, not the name): gotcha 2.
  - Code Mode returns primitives as text only, so the benchmark parses the text: gotcha 4.
  - The benchmark runs on the committed `data/` (deterministic), not the test fixture.
