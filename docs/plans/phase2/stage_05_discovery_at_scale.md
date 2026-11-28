# Stage 05: Discovery at scale (Tool Search, Code Mode, visibility)

**Type:** lab · **Depends on:** 03 (large generated catalog), 02 · **Status:** done 2026-11-28 (including the Claude Code check of Code Mode, `oc-gateway-code`). Plan + results: [stage_05_discovery_at_scale_plan.md](stage_05_discovery_at_scale_plan.md). Findings: `docs/reference/discovery.md`.

## Goal
Work out how to expose big tool catalogs without flooding the model's context:
- **lazy discovery** (search tools)
- **Code Mode** (the model writes Python that calls tools in a sandbox)
- **visibility** control

Compare them on the same catalog. The results feed stage 09, where small local models are most sensitive to tool count.

## What's known
- **Tool Search:** `BM25SearchTransform`, `RegexSearchTransform` (`fastmcp.server.transforms.search`). Both replace the catalog with search meta-tools.
- **Code Mode:** `CodeMode` (`fastmcp.experimental.transforms.code_mode`). It collapses tools into discovery tools (`Search`, `GetSchemas`) plus `execute`, which runs sandboxed Python with `call_tool(name, params)`.
  - Constructor options: `sandbox_provider` (default `MontySandboxProvider`), `discovery_tools`, `max_tool_calls=50`, `wall_clock_timeout_secs`.
  - Client side: `CodeModeClient` (`fastmcp.experimental.client.code_mode`).
  - **Needs the extra:** `uv add "fastmcp[code-mode]==4.2.6"` (pulls pydantic-monty).
  - **Experimental:** expect its API to change.
- **Visibility:** `Visibility` transform and component enable/disable (`fastmcp.server.transforms`). `contrib/component_manager` is also relevant.
- `jev_search` (`experimental/transforms/jev_search.py`, extra `jev`) is another search option to note.
- Related: `ResourcesAsTools` / `PromptsAsTools`, for tool-only clients (possibly opencode).
- Docs:
  - https://gofastmcp.com/docs/servers/transforms/tool-search.md
  - https://gofastmcp.com/docs/servers/transforms/code-mode.md
  - https://gofastmcp.com/docs/servers/visibility.md
  - https://gofastmcp.com/docs/servers/transforms/transforms.md
  - https://gofastmcp.com/docs/servers/transforms/resources-as-tools.md

## Experiments
1. A catalog of 50+ tools (stage 03's generator, or the csv + statistics + hello servers mounted together).
2. The same catalog under: plain listing / BM25 search / Regex search / Code Mode. Measure:
   - listed tool count
   - token size of `list_tools`
   - number of calls needed for a fixed task set, such as "profile people.csv then the mean salary for name contains 'an'"
3. Code Mode on the CSV single tools: write one `execute` script that chains search → filter → stats. This is the "code mode style calls" idea from the original doc.
4. Code Mode safety: `max_tool_calls`, timeouts, what the sandbox blocks. This sets up stage 11's decision gate.
5. Visibility: tag-based enable/disable (e.g. hide write tools by default).

## Open questions for the deep session
- How do we drive the task set without an LLM? A scripted `Client`, so it stays deterministic. LLM-driven runs come in stage 09.
- How should token size be measured? A rough count is fine: chars/4, or `tiktoken` as a dev dep.
- Does Code Mode work through Claude Code as a host? Record it in the matrix.
- Adopt `pytest-timeout` here for sandbox tests? (From the backlog.)

## Candidate deliverables
- `experiments/05_discovery/` (catalog builder, one server per mode, a benchmark script)
- `docs/reference/discovery.md` (a comparison table and a recommendation per host/model size)
- Host matrix rows: "Tool Search", "Code Mode".

## Acceptance checks
- `uv run fastmcp list experiments/05_discovery/code_mode_server.py` shows only the discovery tools + `execute`.
- A scripted `execute` call that chains three CSV tools returns the right answer (tested).
- The benchmark table is filled in.

## Out of scope
LLM-in-the-loop evaluation (09). The decision-model gate (11).

## Kickoff prompt
> Plan Stage 05 (discovery at scale lab) from `docs/plans/phase2/stage_05_discovery_at_scale.md`. Read `experimental/transforms/code_mode.py` and `server/transforms/search/` in 4.2.6, add the code-mode extra, and plan the catalog, the four modes, the deterministic benchmark and the findings note. Save the plan as `docs/plans/phase2/stage_05_discovery_at_scale_plan.md`.
