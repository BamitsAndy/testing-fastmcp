# Discovery at scale (Stage 05 findings, fastmcp 4.2.6)

Plan: [stage_05_discovery_at_scale_plan.md](../plans/phase2/stage_05_discovery_at_scale_plan.md).
Code: `experiments/05_discovery/`, `tests/experiments/test_discovery.py`, and the `discovery` switch in
`src/oc_fastmcp/servers/gateway.py` (tests in `tests/test_gateway.py`).

## What we tried
1. **Catalog:** the gateway (hello 2 + csv 11) + `statistics_generated` (18, `stats_*`) + `math_generated`
   (53, `math_*`) = **84 tools** (`discovery_catalog.build_catalog()`).
2. **Four modes on that catalog:** plain listing, `BM25SearchTransform`, `RegexSearchTransform`,
   `CodeMode` (extra `fastmcp[code-mode]==4.2.6` → `pydantic-monty` 1.7.0). A scripted "ideal model" per mode
   ran 5 tasks over a real `Client` (`benchmark.py`). No LLM: the numbers measure what each mode *costs*,
   not how well a model copes with it (that's Stage 09).
3. **Code Mode chaining:** one `execute` running search → filter → stats over the CSV single tools.
4. **Code Mode safety:** files, imports, `eval`, call cap, CPU, memory and wall-clock limits.
5. **Visibility:** write tools hidden by tag and unlocked per session (`visibility_server.py`).

## Benchmark (`uv run python experiments/05_discovery/benchmark.py`, 2026-11-28)
Tokens ≈ chars / 4. "Listing" is what the model gets up front. "Traffic" is every request plus response
the model writes or reads for the task.

| Mode | Listed tools | Listing chars (~tokens) |
|---|---|---|
| plain | 84 | 57,102 (~14,275) |
| bm25 | 2 | 1,203 (~300) |
| regex | 2 | 1,359 (~339) |
| code | 3 | 2,360 (~590) |

| Task | Mode | Round trips | Traffic chars | Listing + traffic (~tokens) | Search missed |
|---|---|---|---|---|---|
| T1 profile people | plain | 1 | 2,532 | 59,634 (~14,908) | - |
| | bm25 | 2 | 10,763 | 11,966 (~2,991) | - |
| | regex | 2 | 4,402 | 5,761 (~1,440) | - |
| | code | 3 | 1,986 | 4,346 (~1,086) | - |
| T2 mean salary, name contains 'an' | plain | 1 | 306 | 57,408 (~14,352) | - |
| | bm25 | 2 | 8,509 | 9,712 (~2,428) | - |
| | regex | 2 | 2,644 | 4,003 (~1,000) | - |
| | code | 3 | 2,475 | 4,835 (~1,208) | - |
| T3 T1 then T2 (the primer task) | plain | 2 | 2,838 | 59,940 (~14,985) | - |
| | bm25 | 4 | 19,272 | 20,475 (~5,118) | - |
| | regex | 4 | 7,046 | 8,405 (~2,101) | - |
| | code | 3 | 3,201 | 5,561 (~1,390) | - |
| T4 people salaries → median, stdev | plain | 3 | 6,496 | 63,598 (~15,899) | - |
| | bm25 | 6 | 21,023 | 22,226 (~5,556) | - |
| | regex | 6 | 13,858 | 15,217 (~3,804) | - |
| | code | 3 | 2,686 | 5,046 (~1,261) | stats_stdev |
| T5 sqrt(3² + 4²) | plain | 3 | 159 | 57,261 (~14,315) | - |
| | bm25 | 5 | 6,268 | 7,471 (~1,867) | - |
| | regex | 5 | 1,768 | 3,127 (~781) | - |
| | code | 3 | 1,119 | 3,479 (~869) | - |

All five answers agree across the modes: T1 `{rows: 200, columns: 7}`, T2 `{count: 95, mean: 59746.32}`,
T4 `{n: 200, median: 59800.0, stdev: 23270.09}`, T5 `5.0`. `test_benchmark_modes_agree_and_shrink_context`
re-runs this table.

**Reading it:**
- **The listing dominates plain mode.** 84 tools cost ~14 K tokens before the model does anything, and even
  the 13-tool gateway costs ~4.8 K (19,037 chars), because the CSV filter schemas are large (`$defs` inlined).
- **Search modes are cheap up front but pay per search.** BM25 returns the *full JSON schema* of its top 5
  hits (~8 K chars per search), so every new tool costs a search plus a `call_tool`. Regex returns fewer,
  tighter matches, so it's cheaper per search, but the model has to write good patterns.
- **Code Mode is flat:** 3 round trips per task (search, get_schema, execute), however many tools the task
  chains, and bulky intermediate data (T4's 200 salaries) stays in the sandbox. It was cheapest on every
  multi-tool task.
- **Search quality:** with one query per tool, BM25 and Regex found every tool. Code Mode's single combined
  query ("filter rows median standard deviation") missed `stats_stdev` (its description is "Return the
  square root of the sample variance.", which never says "standard deviation"). A model would search again, or name the tool in `get_schema`.

## Code Mode
Experiment 3 (`uv run python experiments/05_discovery/code_mode_demo.py`): one `execute` chains
`csv_search_by_name` → `csv_filter_rows` → `csv_column_stats`, and returns
`{"name_matches": 95, "engineers": 18, "mean_salary": 85255.56, "top_earner": "Diana Varga"}`.
The acceptance test does the same on the fixture dataset and checks it against `csvtools`.

Experiment 4, the sandbox (`MontySandboxProvider`), tested with `max_tool_calls=3`, `max_feed_duration_secs=2`,
`max_memory=50 MB`, `wall_clock_timeout_secs=1`:

| Code | Result |
|---|---|
| `open('pyproject.toml')` | ❌ `PermissionError: Permission denied: '/pyproject.toml'` |
| `__import__('subprocess')` | ❌ `NameError` |
| `import os; os.getcwd()` | ✅ `'/'`: a virtual filesystem, not the host |
| `eval('1 + 1')` | ✅ `2` (evaluated inside the sandbox) |
| `import json, math`, classes, f-strings, comprehensions | ✅ |
| `next(x for x in rows if ...)` | ❌ `TypeError: 'list' object is not an iterator` (generator expressions are eager lists; `any(<genexpr>)` and `next(iter(...))` work) |
| `asyncio.gather(call_tool(...), call_tool(...))` | ✅ parallel tool calls |
| 4 calls with a cap of 3 | ❌ `Tool call limit exceeded: at most 3 call_tool() invocations are allowed per execute()` |
| `call_tool('nope', {})` | ❌ `Unknown tool: nope` |
| bad arguments inside `try/except` | ✅ caught: `call_tool('csv_count') failed: Unknown dataset 'nope'. Available: people, sales` |
| `while True: pass` | ❌ the CPU limit: `TimeoutError: feed time limit exceeded`, or the wall clock if it's shorter |
| `'a' * 10**9` | ❌ `MemoryError: memory limit exceeded: 1000043535 bytes > 50000000 bytes` |
| a tool that sleeps 3 s | ❌ `Execution exceeded the wall-clock limit of 1 seconds` (sandbox limits **exclude** host tool time) |

Defaults: `max_tool_calls=50`, `max_feed_duration_secs=30`, `max_memory=100 MB`, no wall clock. The gateway's
`code` mode sets `wall_clock_timeout_secs=60`.

`CodeModeClient(client_or_group)` (`fastmcp.experimental.client.code_mode`) offers the same 3 meta-tools on the
**client** side, over any `Client` or `ClientGroup`. Servers need no Code Mode support (probed over hello + csv).

## Visibility
- `server.disable(tags={"write"})` hides tools from listings, calls (`Unknown tool`), **search results** and
  **Code Mode** (`execute` → `Unknown tool: notes_add_note`). A parent's `disable` applies to mounted children.
- Per-session unlock (`await ctx.enable_components(tags={"write"})` in an `unlock_writes` tool):

| Connection | Result |
|---|---|
| Legacy (2025-11-25), in-memory or HTTP | ✅ Scoped: session A unlocks, a fresh session B is still locked |
| Modern (2026-07-28), in-memory, no auth | ⚠️ **Leaks:** B sees the unlocked tools (they share one anonymous identity). Pinned in tests |
| Modern HTTP, no auth | ❌ Raises `Session visibility rules are scoped to a client, and this unauthenticated request carries no client identity: MCP 2026-07-28 HTTP connections have no session. Add authentication to the server to scope rules to each user.` |

So "hide write tools until unlocked" is safe on modern connections only with auth. Without auth, keep risky
tools on a separate server (or a separate `.mcp.json` entry) rather than unlocking at runtime.

## What didn't / gotchas
1. **Hidden ≠ uncallable.** Search and Code Mode remove tools from the *listing*, but a call by exact name still
   reaches them (`get_tool` passes unknown names downstream). The client then warns
   `Tool csv_count not listed by server, cannot validate any structured content`. Only `disable` blocks calls.
2. **Regex runs over name + description + parameters joined together,** so `^stats_median$` matches nothing.
   Use unanchored patterns (`stats_median`).
3. **`call_tool` inside `execute` returns structured content:** a primitive result is wrapped
   (`hello_add` → `{"result": 5}`), a dict comes back as-is.
4. **`execute` is typed `-> Any`:** a returned dict arrives as structured content, but a returned primitive
   (`return 5.0`) arrives only as text, with `structured_content=None`.
5. BM25 search results are verbose (full schemas). `search_result_serializer=` can slim them (backlog).
6. `jev_search` (`experimental/transforms/jev_search.py`) ranks with TypeSafe's hosted model: it needs a key and the
   network. Not benchmarked.
7. **Generator expressions are lists in the Monty sandbox:** `type((x for x in xs))` is `list`, so
   `next(<genexpr>)` raises `TypeError: 'list' object is not an iterator`. Claude Code's model hit this on its
   first `execute` and recovered with a plain loop. Use a loop, a list comprehension with `[0]`, or `next(iter(...))`.

## Recommendation per host / model size
| Situation | Mode | Why |
|---|---|---|
| Frontier model, ≲ 20 tools (Claude Code + `oc-gateway`) | **plain** | ~5 K tokens is affordable; no extra round trips; the host can show every tool |
| Frontier model, large catalog (50+) | **code** (or bm25) | Flat 3 round trips; data stays out of context; listing ~24× smaller (bm25 ~47×) |
| Small local model (Stage 09), any catalog | **bm25** first, then try **code** | Search + `call_tool` is the simplest protocol. Code Mode needs a model that writes correct async Python. Check both in 09 |
| Tools-only host that can't run long tasks | bm25 / regex | Each step is one small tool call |
| Risky (write / destructive) tools | separate server, or `disable` + auth-scoped unlock | Session unlock leaks or raises without auth on modern connections |

The gateway now takes `discovery=plain|bm25|regex|code` (`OC_FASTMCP_GATEWAY_DISCOVERY`), and `.mcp.json` has
`oc-gateway-code`, verified in Claude Code on 2026-11-28 (one `execute` answers a T3 question; see
[host_support.md](host_support.md) note 14).

## 4.2.6 versus docs differences
- The local 4.2.6 pages (`servers/transforms/tool-search`, `servers/transforms/code-mode`, `servers/visibility`)
  match the source. The docs don't cover gotchas 1–4 or the session-visibility behaviour on modern connections.
- Code Mode is still `experimental` in 4.2.6 (`fastmcp.experimental.transforms.code_mode`).

## Host-support rows added
Tool Search, Code Mode (server-side and client-side), visibility by tag, per-session unlock. See
[host_support.md](host_support.md).

## Follow-ups (backlog)
- A slimmer `search_result_serializer` for BM25 (name + one-line description + required params).
- Stage 09: run the benchmark tasks with real local models in each mode (success rate, not just cost).
- Stage 11: Code Mode limits as part of the decision-model gate (`max_tool_calls`, wall clock).
- Auth-scoped session visibility (`enable_components`) once a stage adds auth.
