# Phase 2 review: progress, guides, assessment and toolkit candidates

Reviewed 2026-11-28 at commit `d47d5b2` (Stage 08), FastMCP **4.2.6**, Claude Code 2.1.328, Windows 11.
This file is the source of truth. A visual version is published as a private Artifact page.

Contents: [1 Summary](#1-summary) · [2 Delivered components](#2-delivered-components-and-how-to-use-them) ·
[3 Assessment](#3-assessment-which-approach-when) · [4 Remaining work](#4-remaining-work-as-staged) ·
[5 Futures](#5-futures) · [6 Toolkit candidates](#6-toolkit-candidates) · [7 Gaps](#7-gaps-and-shortcomings-for-the-toolkit)

---

## 1. Summary

| | |
|---|---|
| Phase 1 (scaffold) | ✅ done |
| Phase 2 stages | ✅ 01–08 done · ⏳ 09 next · 10 optional · 11 stretch |
| Core servers | 10 in `src/oc_fastmcp/servers/` (4 registered in `.mcp.json`, plus the remote docs server) |
| Labs | 5 (`experiments/04`–`08`), each with a README and a findings note |
| Tests | **297 passed** offline in ~35 s · `ruff check` clean (re-run for this review) |
| Findings notes | 6 notes + the host-support matrix in [`docs/reference/`](../reference/README.md) |

**Headline findings** (these shape everything that follows):
1. **Claude Code negotiates the 2026-07-28 protocol**, so `ctx.elicit()` doesn't work there. Human-in-the-loop
   has to use the guard pattern (`InputRequiredResult`). The lab's `ask()` helper covers both eras.
2. **Claude Code doesn't treat MCP-served skills as skills.** It reads them only as resources. Server
   `instructions` pointing at `skill://…` are the practical way to steer it.
3. **Apps don't render in Claude Code**, and the model gets the whole UI JSON (~41 K chars, ~10 K tokens for the
   dashboard) in place of the text summary. Apps only pay off in rendering hosts.
4. **Code Mode keeps cost flat on a big catalog:** 3 round trips per task, whatever the number of tools, and the listing is ~24× smaller than
   plain listing on 84 tools. Plain listing is still best for ≲20 tools with a frontier model.
5. The **opencode column of the host matrix is empty**. Everything above is true for Claude Code and the
   FastMCP `Client` only.

---

## 2. Delivered components and how to use them

Commands run from the repo root. Add `PYTHONIOENCODING=utf-8` on Windows when output has non-ASCII.
Every `fastmcp call` shown here was re-run for this review.

### 2.0 Foundation (Phase 1)
| Component | Where | Use it |
|---|---|---|
| uv project, Python 3.13, `fastmcp[apps,code-mode]==4.2.6` exact pin | [`pyproject.toml`](../../pyproject.toml) | `uv sync`, `uv run pytest`, `uv run ruff check .` |
| Smoke server `hello` (`greet`, `add`) | [`servers/hello.py`](../../src/oc_fastmcp/servers/hello.py) | `uv run fastmcp call src/oc_fastmcp/servers/hello.py add a=2 b=3` |
| Remote docs client (the welcome-page example) | [`clients/docs_client.py`](../../src/oc_fastmcp/clients/docs_client.py) | `uv run python -m oc_fastmcp.clients.docs_client "query"` |
| Upstream skills `fastmcp-server`, `fastmcp-client-cli` | [`.claude/skills/`](../../.claude/skills/fastmcp-server/SKILL.md), [`skills-lock.json`](../../skills-lock.json) | Auto-loaded by Claude Code. Reinstall: `npx skills add https://gofastmcp.com --skill <name> -a claude-code --copy` |
| Remote docs MCP `fastmcp-docs` (tracks `main`) | [`.mcp.json`](../../.mcp.json) | `search_fast_mcp` in Claude Code |
| Agent rules: CLAUDE.md, auto-memory | [`CLAUDE.md`](../../CLAUDE.md) | Loaded every session |

### 2.1 Stage 01: local, version-matched docs (core)
**What:** a sparse clone of the FastMCP repo at tag `v4.2.6` (390 pages + 165 examples, ~11 MB), indexed with
BM25 and cleaned of MDX, served as `fastmcp-docs-local`.

| Piece | Where |
|---|---|
| Fetch script (git sparse clone run from Python, `MANIFEST.json` with the commit SHA) | [`scripts/fetch_docs.py`](../../src/oc_fastmcp/scripts/fetch_docs.py) |
| Index library: `DocsIndex`, `clean_mdx`, `normalize_path`, own `BM25` (no FastMCP imports) | [`lib/docs_index.py`](../../src/oc_fastmcp/lib/docs_index.py) |
| Server: `search_docs`, `read_page`, `list_sections`, `docs_version`, resource `docs://{path*}` | [`servers/docs_local.py`](../../src/oc_fastmcp/servers/docs_local.py) |

```
uv run python -m oc_fastmcp.scripts.fetch_docs [VERSION] [--force]     # once per fastmcp version
uv run fastmcp call src/oc_fastmcp/servers/docs_local.py search_docs query="tool transformation"
uv run fastmcp call src/oc_fastmcp/servers/docs_local.py read_page path=servers/skills
```
In Claude Code: `mcp__fastmcp-docs-local__search_docs` → `read_page` (first in the CLAUDE.md lookup order).
The API reference (`python-sdk/`, 245 pages) is left out of search unless you pass `include_api=True`. Tests: `test_docs_index.py`, `test_docs_local.py`, `test_fetch_docs.py`.

### 2.2 Stage 02: CSV toolkit (core, the project's "spine")
**What:** a plain-Python CSV library, an MCP server with 8 single tools and 3 workflow tools plus resources, templates and a
prompt, a demo client, and seeded sample data.

| Piece | Where |
|---|---|
| Library (filters, stats, grouping; `CsvToolsError`) | [`lib/csvtools.py`](../../src/oc_fastmcp/lib/csvtools.py) |
| Server. Single tools: `list_datasets`, `describe`, `count`, `search_by_name`, `filter_rows`, `column_stats`, `group_by`, `top_n`. Workflow tools: `profile_dataset`, `find_and_summarise`, `compare_groups`. Plus `csv://datasets`, the templates `csv://{dataset}/schema\|sample` and the prompt `analyse_dataset` | [`servers/csv_server.py`](../../src/oc_fastmcp/servers/csv_server.py) |
| Demo client (stdio or `--url`) | [`clients/csv_client.py`](../../src/oc_fastmcp/clients/csv_client.py) |
| Data `people.csv` (200 rows), `sales.csv` (1000) + generator | [`data/`](../../data), [`scripts/make_sample_data.py`](../../src/oc_fastmcp/scripts/make_sample_data.py) |

```
uv run fastmcp call src/oc_fastmcp/servers/csv_server.py profile_dataset dataset=people
uv run fastmcp call src/oc_fastmcp/servers/csv_server.py column_stats dataset=people column=salary \
  'where=[{"column":"name","op":"contains","value":"an"}]'
uv run python -m oc_fastmcp.clients.csv_client [--url http://127.0.0.1:8765/mcp]
```
`OC_FASTMCP_DATA_DIR` picks another data folder (set it in the MCP config `env`, or use HTTP: the CLI's stdio
client doesn't pass it on). Tests: `test_csvtools.py`, `test_csv_server.py`, `test_sample_data.py`.

### 2.3 Stage 03: library → MCP generator (core)
**What:** `ModuleProvider`, a FastMCP provider that turns a module's functions into tools. It builds signatures
for untyped and positional-only code, maps result types, turns listed exceptions into `ToolError`, and skips
what it can't type safely (it never guesses).

| Piece | Where |
|---|---|
| `generate_tools`, type and return resolution | [`generator/core.py`](../../src/oc_fastmcp/generator/core.py) |
| `ModuleProvider`, `build_server` | [`generator/provider.py`](../../src/oc_fastmcp/generator/provider.py) |
| Preview CLI | [`generator/__main__.py`](../../src/oc_fastmcp/generator/__main__.py) |
| Generated servers: `csv_generated` (matches `csv_server`), `statistics_generated` (18), `math_generated` (53) | [`servers/`](../../src/oc_fastmcp/servers/) |
| Pattern guide | [`creation_patterns.md`](../reference/creation_patterns.md) |

```
uv run python -m oc_fastmcp.generator statistics [--include G] [--exclude G]   # preview, skips, warnings
uv run fastmcp call src/oc_fastmcp/servers/statistics_generated.py mean data='[1,2,3]'   # -> 2.0
```
```python
from oc_fastmcp.generator import build_server
mcp = build_server(csvtools, errors=(csvtools.CsvToolsError,), annotations={"readOnlyHint": True})
```
Tests: `test_generator.py` (including the parity check against the hand-wired server).

### 2.4 Stage 04: composition and proxy (gateway core, rest lab)
**What:** `gateway` mounts hello (`hello_*`), csv (`csv_*`) and the skills server (no namespace). Optionally it adds
a proxy of the remote docs (`docs_*`). The labs cover stdio, remote and CLI proxies and `ClientGroup`.

```
uv run fastmcp list src/oc_fastmcp/servers/gateway.py --resources --prompts --skills
uv run fastmcp call src/oc_fastmcp/servers/gateway.py csv_count dataset=people          # -> 200
uv run python experiments/04_proxy/stdio_proxy.py      # what crosses a stdio proxy
uv run python experiments/04_proxy/dev_gateway.py      # + remote docs proxy, rename/hide (network)
uv run python experiments/04_proxy/client_group.py     # one ClientGroup over 3 stdio servers
```
In Claude Code: the `.mcp.json` entry `oc-gateway` → `mcp__oc-gateway__csv_*`. Findings and the mount/proxy/ClientGroup
decision table: [`composition_proxy.md`](../reference/composition_proxy.md). Tests: `test_gateway.py`, `test_composition.py`.

### 2.5 Stage 05: discovery at scale (switch core, rest lab)
**What:** the gateway's `discovery=plain|bm25|regex|code` switch (`apply_discovery`), an 84-tool catalog, a
benchmark of context cost per mode, the Code Mode sandbox limits and tag-based visibility.

```
OC_FASTMCP_GATEWAY_DISCOVERY=code   # in an MCP config env; .mcp.json entry `oc-gateway-code`
uv run python experiments/05_discovery/benchmark.py [--json]
uv run python experiments/05_discovery/code_mode_demo.py
uv run python experiments/05_discovery/visibility_server.py --check
```
In Claude Code, `oc-gateway-code` exposes only `search`, `get_schema` and `execute`. Findings: [`discovery.md`](../reference/discovery.md).
Tests: `tests/experiments/test_discovery.py`, plus the discovery tests in `test_gateway.py`.

### 2.6 Stage 06: skills over MCP (server core, rest lab)
**What:** `skills_server` serves `csv-analysis` (static folder) and `csv-datasets` (dynamic, rebuilt from the
data folder on every request), through FastMCP 4.2's Skills extension and as `skill://` resources.

```
uv run fastmcp list src/oc_fastmcp/servers/skills_server.py --skills
OC_FASTMCP_SKILLS_RELOAD=1 uv run fastmcp run src/oc_fastmcp/servers/skills_server.py --transport http --port 8765
uv run python experiments/06_skills/read_skills.py --install .claude/skills    # MCP skill -> local folder
uv run python experiments/06_skills/csv_with_skill.py --check                  # ResourcesAsTools
```
In Claude Code: `@oc-gateway:skill://csv-analysis/SKILL.md`, or rely on the gateway `instructions`.
Findings: [`skills_over_mcp.md`](../reference/skills_over_mcp.md). Tests: `test_skills_server.py` (it also checks that
`.claude/skills/` stays valid).

### 2.7 Stage 07: Apps and dashboards (dashboard core, rest lab)
**What:** `csv_dashboard`, a `FastMCPApp` with a tab per dataset (KPIs, group-by and metric pickers → app-only
`dashboard_view`, a chart and a table). Labs: quickstart, table, chart, custom HTML (ext-apps SDK), GenerativeUI,
a host probe, and a headless-Chrome screenshot harness.

```
uv run fastmcp dev apps src/oc_fastmcp/servers/csv_dashboard.py --no-reload     # open the printed ?token= URL
uv run python experiments/07_apps/host_check.py                                 # what a host gets back
experiments/07_apps/screenshot/devshot.sh SERVER LAUNCH_JSON OUT.png [WAIT] [STEPS]
```
In Claude Code: the `oc-csv-dashboard` entry works, but nothing renders (see 3.7). Findings, screenshots and
gotchas A–I: [`apps.md`](../reference/apps.md). Tests: `test_csv_dashboard.py`, `tests/experiments/test_apps.py`.

### 2.8 Stage 08: human in the loop (lab)
**What:** `ask()` (one question on either protocol era), guarded CSV writes (fail closed, stale-check by
fingerprint, never touch `data/`), an elicitation server, app cards (stock and enforced), the `ConfirmGate`
middleware with a pluggable `decide` hook, `ScriptedHandler`, and probes P1–P7.

```
uv run python experiments/08_hil/hil_seed.py --reset                 # scratch copy in .cache/hil_data
uv run python experiments/08_hil/hil_client.py                       # accept/decline/cancel, both eras
OC_FASTMCP_DATA_DIR=.cache/hil_data uv run fastmcp run experiments/08_hil/hil_server.py --transport http --port 8765
printf 'true\n' | uv run fastmcp call http://127.0.0.1:8765/mcp delete_rows dataset=people \
  'where=[{"column":"department","op":"eq","value":"Finance"}]' --auth none
claude --strict-mcp-config --mcp-config experiments/08_hil/claude_hil.json      # interactive check
```
Findings: [`hil.md`](../reference/hil.md). Tests: `tests/experiments/test_hil.py` (76, handler-driven, both eras).

### 2.9 Process artefacts
| Artefact | Where | Why it matters |
|---|---|---|
| Outcomes → skeleton → primer → deep plan → findings note | [`phase2/`](../plans/phase2/skeleton.md) | Each stage started in plan mode from a kickoff prompt; plans record results and deviations |
| Findings-note template, stage-exit checklist | [`skeleton.md`](../plans/phase2/skeleton.md) "Shared conventions" | Every lab ends with commands that work, gotchas, docs-vs-4.2.6 differences, matrix rows, follow-ups |
| Host-support matrix | [`host_support.md`](../reference/host_support.md) | Feature × host, with 22 dated notes |
| Backlog discipline | [`phase2_backlog.md`](../plans/phase2_backlog.md) | Out-of-scope ideas parked, tagged with their source stage |
| Upstream-bug pin tests | e.g. `test_stock_form_input_submits_no_values` | They fail when upstream fixes the bug, which is the cue to remove the workaround |

---

## 3. Assessment: which approach when

These are opinions, grounded in what was measured here. "Host" means the MCP client application.

### 3.1 Knowledge retrieval for a library's docs
| Method | Strength | Weakness | Use when |
|---|---|---|---|
| **Version-matched local docs MCP** (Stage 01) | Exact match to the pinned version; offline; ranked search + full page read; also serves the examples | One-off build; refetch after each version bump; BM25 misses synonyms | **Default** for a pinned dependency that changes fast (FastMCP's `main` had rewritten `servers/skills` within 14 commits) |
| Remote vendor docs MCP | Zero setup, always current | Tracks `main`, which may describe features you don't have | "What's new", or when the local docs have no answer |
| `.md` page fetch / `llms.txt` index | No server at all | Manual navigation; tracks `main`; `llms-full.txt` is too big to load | Ad hoc lookups; hosts without MCP |
| Grep the installed source (`.venv/.../fastmcp`) | The ground truth for behaviour | No prose, no "why" | Settling a disagreement between the docs and behaviour; private details |
| Embeddings / vector search | Semantic recall | Model dependency, index upkeep | Only if BM25 falls short. It hasn't yet (backlog) |

**Verdict:** a docs MCP is worth it when the docs move faster than your pin. The pattern (sparse-clone at the tag
→ clean → BM25 → `search` + `read` tools) generalises to any library whose docs live in its repo, and it's the strongest
toolkit candidate. Two tools (search, read) beat one "ask the docs" tool: the agent decides how deep to read.

### 3.2 Delivering guidance to an agent (skills, instructions, prompts)
| Method | Reaches | Dynamic? | In Claude Code | Use when |
|---|---|---|---|---|
| Installed skill (`.claude/skills/`) | Agents that scan the folder | No (a copy, it drifts) | ✅ auto-listed, loaded on demand | Guidance you want used by default in this host |
| **MCP-served skill** (`SkillsDirectoryProvider`, `SkillCatalogProvider`) | Any client that reads resources or speaks SEP-2640 | ✅ (`load_skills` per request) | ⚠️ readable resource only, not a skill | The server owns the guidance (one source of truth), the content is generated (dataset schemas), or several hosts share it |
| Server `instructions` | Every host tested | Per server start | ✅ shown as "MCP Server Instructions" | **Always:** a 1–3 line pointer ("read skill://… first") |
| Tool descriptions | Every host | Per server start | ✅ | The contract of one tool. Keep workflows out of them |
| MCP prompts | Hosts that surface prompts | Templated | untested | User-started recipes (e.g. `analyse_dataset`) |
| CLAUDE.md / memory | One host and repo | No | ✅ | Project rules, toolchain, run commands |

**Verdict:** for Claude Code today, combine **MCP-served skills** (the source of truth, dynamic data) with
**server `instructions`** that point at them, and **install them locally** (`read_skills.py --install`) when you
want them auto-used. MCP skills are the better long-term bet because they travel with the server, but they don't
make the host load them yet.

### 3.3 Resources vs tools for reading data
Resources suit addressable, cacheable content (schemas, skill files), and Claude Code reads them. But Claude Code
doesn't *list* resource templates, and tools-only hosts can't read resources at all. **Use tools for anything
the model must find for itself**, and resources for content you point it to. `ResourcesAsTools` bridges
tools-only hosts at almost no cost.

### 3.4 Tool creation patterns
| Pattern | Use when | Avoid when |
|---|---|---|
| Hand-wired `@mcp.tool` | A small curated surface; workflow tools; anything that needs `ctx` (progress, elicitation) | Wrapping 50 functions by hand |
| **Generated** (`ModuleProvider`) | Wrapping a typed library or a whole module; big catalogs for discovery | Untyped code without a type-hint map (schemas come out empty); anything needing `ctx` |
| Transformed (`ToolTransform`) | Reshaping someone else's tools: rename, hide args, rewrite descriptions | Adding behaviour |

**Workflow tools vs single tools:** workflow tools (`profile_dataset`, `find_and_summarise`) give the best
results with a plain listing and weaker models: one call, the right shape. Single tools are the building blocks for
Code Mode. Ship both, and say which is which in the server's skill.

### 3.5 Composition
| | Mount | Proxy | ClientGroup |
|---|---|---|---|
| Use when | Composing your own Python servers into one host entry | Wrapping another process or URL; curating (rename, hide) someone else's server | A script or agent that wants several servers without building a server |
| Watch out | Namespaces rewrite resource and skill URIs | Logs and push elicitation don't cross a stdio upstream; a dead upstream is silent unless you set `provider_error_strategy="raise"` | Routes tools only; can't declare client extensions from config |

**Verdict:** a **mounted gateway is the right default** for local development. It's one `.mcp.json` entry, and discovery
modes and gates apply in one place. Proxy only what you don't own.

### 3.6 Tool discovery at scale (84-tool benchmark, scripted "ideal model")
| Situation | Mode | Evidence |
|---|---|---|
| Frontier model, ≲20 tools | **plain** | 13-tool gateway ≈ 4.8 K tokens up front; no extra round trips |
| Frontier model, 50+ tools | **code** (or BM25) | Listing 590 vs 14,275 tokens; flat 3 round trips; cheapest on every multi-tool task |
| Small local model | **BM25 first**, then try code | The simplest protocol; Code Mode needs correct async Python (untested with real local models, Stage 09) |
| Risky tools | A separate server, or `disable` + auth | Per-session unlock leaks (in-memory) or raises (HTTP) without auth |

Note: BM25 search returns full schemas (~8 K chars per search), while Code Mode's `search` defaults to brief
names + descriptions. **A slimmer BM25 serializer** is the cheapest improvement available (backlog).

### 3.7 UI: Apps vs alternatives
| Approach | Value | Use when |
|---|---|---|
| Prefab Apps (`app=True`, `FastMCPApp`) | Real interactive UI, UI → backend round trips, app-only tools | The host renders Apps (Claude Desktop / claude.ai: untested here). **Not** Claude Code: no render, and ~10 K tokens of UI JSON reach the model |
| Custom HTML (`ui://`) | Full control | You need something Prefab can't do; you accept the CSP and SDK plumbing |
| Structured output + a text summary | Works in every host | The default for data tools |
| Host-native rendering (e.g. Claude Artifacts, a generated HTML file) | Rich output with no MCP UI extension | The agent can turn structured data into a page itself |

**Verdict:** Apps are promising but host-limited. Hosts don't advertise `io.modelcontextprotocol/ui` (nor does Claude Code,
nor the dev preview), so a server can't tell whether to send UI. Until that's fixed, give App tools a lean `structuredContent`
or a `text_only` switch.

### 3.8 Human in the loop
| Method | Enforced? | Works in Claude Code | Use when |
|---|---|---|---|
| Host permission prompts (Claude Code's per-tool allow/deny) | ✅ by the host | ✅ | Coarse "may this tool run at all": you get it for free |
| **Elicitation, guard pattern** (`ask()`) | ✅ by the server | ✅ protocol (interactive UI check pending) | Argument-level confirmation, choosing between options, collecting missing input; anything the server must enforce |
| `ctx.elicit` (push) | ✅ | ❌ (wrong era) | Legacy-era clients only. Prefer `ask()` |
| `ConfirmGate` middleware | ✅ | ✅ | One policy across many tools; hosts without a permission UI; the seam for a decision model (Stage 11A) |
| App cards (Approval / Choice) | ❌ advisory | ❌ not rendered | Never as a safeguard. Enforced cards (single-use token) only in rendering hosts that hide app-only tools |

**Verdict:** in Claude Code, `ConfirmGate` overlaps with the host's own permission prompt, but it adds what that
prompt can't do: **argument-aware** decisions, a stale check, and a dry run when the client can't be asked. Always fail closed.

### 3.9 Testing and verification
| Method | Proves | Cost |
|---|---|---|
| In-memory `Client(mcp)` | Schemas, results, errors, both eras (with `mode=`) | ms, offline: the backbone (297 tests) |
| `fastmcp list` / `call` | Real stdio/HTTP transport and the CLI user's view | Seconds. Doesn't pass project env vars over stdio |
| Headless `claude -p --strict-mcp-config` | What the real host lists, negotiates and hands the model | ~$0.01–0.08 a run. Answers every elicitation with cancel |
| `devshot.sh` (headless Chrome over `fastmcp dev apps`) | That an App renders and clicks round-trip | Network on the first run |
| Scripted benchmark | Context cost per mode | Not model success. Needs a real-model harness |

---

## 4. Remaining work (as staged)

### 4.1 Open checks from finished stages
| Item | Where | Effort |
|---|---|---|
| 08: interactive Claude Code elicitation script (accept / decline / cancel / form / choice; expected counts 200 → 172 → 172 → 172 → 173) | [`hil.md`](../reference/hil.md) "Interactive check" | 10 min, you |
| 07: Claude Desktop rendering of the dashboard and cards (stretch) | backlog | 30 min |
| 01: check 5 (local docs as an MCP tool in a session). **Effectively done:** `fastmcp-docs-local` answered `search_docs` in this session | [`stage_01_local_docs_plan.md`](../plans/phase2/stage_01_local_docs_plan.md) | Update the note |
| Doc hygiene: `skeleton.md` row 07 isn't ticked (its primer says done) | [`skeleton.md`](../plans/phase2/skeleton.md) | 1 line |

### 4.2 Stage 09: opencode + local LLMs (next)
[`stage_09_opencode_local_llms.md`](../plans/phase2/stage_09_opencode_local_llms.md)
1. Bring-up: LM Studio with 2–3 tool-calling models; opencode pointed at it; hello over stdio, then HTTP.
2. The core servers (csv, docs_local, the generated servers) on the Stage 05 task list, recording **success per model**.
3. Re-check labs 04–08 in opencode: gateway, BM25 vs Code Mode with small models, `skill://` resources vs
   `ResourcesAsTools`, the Apps fallback, the elicitation era and prompts.
4. `fs_tools` wrappers (`read_file`, `write_file`, `list_dir`, `grep`), jailed to a root, with guarded writes via 08.
5. Optional: sampling from LM Studio (`OpenAISamplingHandler`).

Open questions: models and VRAM; project-local vs global opencode config (a sibling lab folder is likely); Windows stdio quoting; how strict the root jail is.
Exit: the opencode column has no "untested" cells for stages 02–08.

### 4.3 Stage 10: TypeScript (optional, decide after 09)
[`stage_10_typescript_fastmcp.md`](../plans/phase2/stage_10_typescript_fastmcp.md). A `ts/` sub-project; port `count` +
`search_by_name`; check it from the Python client (`NodeStdioTransport`) and from opencode. First choose between TS FastMCP
(`punkpeye/fastmcp`, a separate project) and the official SDK.

### 4.4 Stage 11: stretch (pick one per session)
[`stage_11_stretch.md`](../plans/phase2/stage_11_stretch.md)
- **A. Decision-model gate:** plug a small LM Studio model into `ConfirmGate(decide=...)`. Measure latency and
  false allow/deny rates on a labelled set. The seam exists and is tested.
- **B. Observability:** logging/timing/error middleware, OpenTelemetry, a JSONL tool-call log for comparing model runs.
  First find out what replaces `ctx.info` (deprecated by SEP-2577).
- **C. Other capabilities:** background tasks, session state, rate/response limiting, `fastmcp.json`, bearer auth,
  `bulk_tool_caller`, events, tool fingerprinting.

### 4.5 Backlog, by theme ([`phase2_backlog.md`](../plans/phase2_backlog.md))
| Theme | Items |
|---|---|
| Generator | Class methods; LLM-written descriptions stored as `overrides`; a `tools.toml` config |
| Discovery | Slim BM25 serializer; real-model success rates (→ 09); auth-scoped session visibility |
| Skills | Sync MCP skills → `.claude/skills/`; `SkillManifestProvider` over SQLite |
| Composition | `fastmcp-remote` bridge for opencode; an `oc-gateway-remote` entry |
| Apps | Lean `structuredContent` / a `text_only` switch for Claude Code; a filter builder in the dashboard; generative UI with a real model |
| HIL | Elicitation in opencode (→ 09); `fastmcp call` doesn't list choices; promote the row-matching helper if writes go core |
| Upstream reports (not yet filed) | `ToolResult(PrefabApp)` loses the app name; `CallTool(result_key=)` dropped; stock `FormInput` submits `{}` |
| Tests | `pytest-xdist`, `inline-snapshot` on demand; embeddings for docs search if BM25 falls short |

---

## 5. Futures

**Where the project goes after Phase 2:**
1. **Host coverage beyond Claude Code.** Stage 09 is the first real test of the original idea ("opencode with local
   LLMs"). Until it runs, every recommendation in section 3 is Claude-Code-shaped.
2. **Model-aware server design.** The benchmark measured cost, not success. With real local models, the questions
   become: which discovery mode, how big a catalog, which workflow tools each model size needs.
3. **Policy and safety layer.** `ConfirmGate` + `ask()` + the decision-model seam are the start of a reusable
   "guarded tools" layer (human or model as the judge, fail closed, a stale check).
4. **Observability** to compare model runs and debug hosts (Stage 11B).
5. **The rapid-development toolkit** (sections 6 and 7): turning what was learnt into something you install into the next
   project, not something you rediscover.

**Risks carried forward:**
- **Version churn:** 4.3 removes `fastmcp.server.providers.skills`; Code Mode and Generative UI are experimental;
  the docs already run ahead of 4.2.6. Many findings carry a version stamp and must be re-validated.
- **The protocol-era split** (handshake vs 2026-07-28) affects elicitation, session visibility and the Skills extension. One connection
  can't use both `ctx.elicit` and skills.
- **Host fragmentation:** each host supports a different slice (skills, templates, Apps, elicitation UI). The matrix is the
  answer, and it needs to stay alive.
- **Private API and upstream bugs** (`_prefab_to_json`, the FormInput workaround) can break silently on upgrade. The pin tests catch some of this.

---

## 6. Toolkit candidates

Readiness: **ready** = lift as is · **generalise** = remove project specifics (CSV, paths, names) · **promote** =
move from `experiments/` into a package with tests · **write** = the knowledge exists only as notes.
Priority: **P1** = the first toolkit release · **P2** = soon after · **P3** = nice to have.

### 6.1 Knowledge and retrieval
| Artefact | Source | Gives | Readiness | Priority |
|---|---|---|---|---|
| Version-matched docs pipeline (fetch at tag → clean MDX → BM25 → search/read server) | `scripts/fetch_docs.py`, `lib/docs_index.py`, `servers/docs_local.py` | Offline docs that match the installed version, for any FastMCP version | generalise (repo URL, tag pattern, docs layout as config; maybe a second docs set such as prefab-ui) | **P1** |
| Docs lookup-order rule (local → remote → `.md` → `llms.txt`, never `llms-full`) | CLAUDE.md | Agents read the right docs first | ready | **P1** |
| Docs-vs-version differences log | [`reference/README.md`](../reference/README.md), each note's "4.2.6 versus docs" | Known traps | write (as a skill) | P2 |

### 6.2 Agent instructions and skills
| Artefact | Source | Gives | Readiness | Priority |
|---|---|---|---|---|
| CLAUDE.md template (uv-only rules, version mapping, docs order, layout, run-command catalogue, definition of done) | [`CLAUDE.md`](../../CLAUDE.md) | A new project is agent-ready on day 1 | generalise | **P1** |
| Upstream skills `fastmcp-server`, `fastmcp-client-cli` + `skills-lock.json` | `.claude/skills/` | Vendor-maintained authoring guidance | ready (reinstall, don't copy) | **P1** |
| **New skill: `fastmcp-4-gotchas`** (Windows, env vars not reaching stdio, `:` in sources, `python -m` for `.mcp.json`, `$defs` inlined, `fastmcp run` ignores `__main__`, logging deprecated…) | Gotcha sections of all 6 notes + `reference/README.md` | Saves the hours each gotcha cost | write | **P1** |
| **New skill: `fastmcp-hil`** (era split, `ask()`, outcome semantics, fail closed, gate rules) | [`hil.md`](../reference/hil.md) | Correct HIL the first time | write | **P1** |
| **New skills: `fastmcp-discovery`, `fastmcp-apps`, `fastmcp-composition`, `fastmcp-testing`** | The matching notes | Decision tables as on-demand guidance | write | P2 |
| Memory rules (test the MCP, not the CLI; commit reminders) | auto-memory | Working agreements | generalise | P3 |

### 6.3 Libraries (code to package)
| Artefact | Source | Gives | Readiness | Priority |
|---|---|---|---|---|
| `ModuleProvider` / `build_server` + preview CLI | `generator/` | Any typed module → tools; untyped with a hint map | ready (already free of the CSV domain) | **P1** |
| `ask()` dual-era elicitation | `experiments/08_hil/hil_ask.py` | One HIL call that works in every era and host | promote | **P1** |
| `ConfirmGate` middleware + `Verdict` / `decide` seam | `experiments/08_hil/hil_gate.py` | A policy gate for any server | promote (drop the demo gateway) | **P1** |
| `ScriptedHandler` | `experiments/08_hil/hil_scripted.py` | Testing elicitation without a person | promote (to a test helper) | **P1** |
| `apply_discovery()` + gateway builder | `servers/gateway.py` | One switch for plain/bm25/regex/code | generalise (take a list of servers to mount) | P2 |
| Skills-server builder (resolves the root from `__file__`, raises on a missing root) + a dynamic `SkillCatalogProvider` example | `servers/skills_server.py` | Avoids the "silently empty" gotcha | generalise | P2 |
| MCP skill → local install (`read_skill` + `to_directory`) | `experiments/06_skills/read_skills.py` | The bridge for hosts that don't load MCP skills | promote into a CLI command | P2 |
| App result helper (`_app_result` workaround) and lean-payload pattern | `servers/csv_dashboard.py` | Apps that survive mounting | generalise; drop it once fixed upstream | P3 |
| Guarded-write pattern (fingerprint, stale, dry run) | `experiments/08_hil/hil_write.py` | A template for safe destructive tools | generalise (an example, not a library) | P3 |

### 6.4 Test boilerplate
| Artefact | Source | Readiness | Priority |
|---|---|---|---|
| In-memory `Client(mcp)` patterns, `asyncio_mode=auto`, `pytest-timeout`, the env-var fixture pattern | `tests/conftest.py`, `pyproject.toml` | ready | **P1** |
| Both-era test fixtures (`mode="legacy"` vs auto) | `tests/experiments/test_hil.py` | generalise | **P1** |
| "Served skills are valid", "generated data matches its generator", "mounted names/URIs are right" tests | `test_skills_server.py`, `test_sample_data.py`, `test_csv_dashboard.py` | generalise | P2 |
| Upstream-bug pin test convention | e.g. `test_stock_form_input_submits_no_values` | ready (a convention) | P2 |

### 6.5 Host-check and measurement tooling
| Artefact | Source | Gives | Readiness | Priority |
|---|---|---|---|---|
| Probe tools: `hil_probe` (era, client, capabilities), `apps_probe` (extensions) | `experiments/08_hil/hil_server.py`, `experiments/07_apps/host_check.py` | Learn what any host really negotiates, in one call | promote (a mountable "probe" server) | **P1** |
| Headless Claude Code check recipe (`claude -p --permission-mode default --strict-mcp-config --mcp-config one.json --output-format stream-json`) | `apps.md`, `hil.md` | Host checks you can script and repeat | write (a script + a one-server config generator) | **P1** |
| `devshot.sh` + `cdp_shot.py` | `experiments/07_apps/screenshot/` | Automated App render checks with clicks | generalise (it's bash + Windows-tested) | P2 |
| Context-cost benchmark | `experiments/05_discovery/benchmark.py` | Listing and traffic cost per discovery mode | generalise (any server, any task list) | P2 |

### 6.6 Templates and process
| Artefact | Source | Readiness | Priority |
|---|---|---|---|
| Server skeleton: `servers/<name>.py` with module-level `mcp` + `tests/test_<name>.py` + `.mcp.json` entry using `python -m` | conventions in `skeleton.md` | write (as a scaffold command) | **P1** |
| Host-support matrix template (feature × host, dated notes) | [`host_support.md`](../reference/host_support.md) | generalise (keep the rows as a starting checklist) | **P1** |
| Findings-note template + stage primer/plan workflow + stage-exit checklist | `skeleton.md` | ready | P2 |
| Seeded sample-data generator pattern | `scripts/make_sample_data.py` | generalise | P3 |

---

## 7. Gaps and shortcomings for the toolkit

**What the work so far hasn't covered, so a toolkit built today would lack it:**
1. **No real-model evaluation harness.** The benchmark uses a scripted "ideal model". The upstream
   `fastmcp-server` skill itself says that protocol tests aren't usability tests. The toolkit needs a task-based agent
   eval (known start state, user-level request, independent check of the outcome, trace review), runnable against Claude Code
   headless and against local models.
2. **Single-host, single-OS evidence.** Every verified cell is the FastMCP `Client` or Claude Code, on Windows. The opencode
   column is empty, and macOS/Linux are untested (the scripts include bash-on-Windows assumptions). Stage 09 fills part of this.
3. **No version-bump playbook.** The findings are stamped 4.2.6. There's no routine for "upgrade fastmcp → refetch the docs → diff the
   docs between tags → re-run the probes and pin tests → update the notes". The pieces exist (`fetch_docs` keeps `.git`, pin
   tests, probes). They need wiring into one command.
4. **No scaffolding.** Every server, test and `.mcp.json` entry is written by hand following the conventions. A `new-server`
   command (or a copier/cookiecutter template) is the obvious first toolkit feature.
5. **Lab code isn't packaged.** The HIL helpers, probes and screenshot harness sit in `experiments/` and use `sys.path`
   inserts. They need a package, public APIs and their own tests before reuse.
6. **Production concerns are absent:** no auth (which also blocks safe per-session visibility), no deployment beyond
   localhost HTTP, no observability (and the logging API is deprecated), no rate or response limiting.
7. **No CI or pre-commit.** The repo is local-only by choice. A toolkit repo would benefit from at least a pre-commit hook
   running `ruff` and `pytest`.
8. **Fragile dependencies:** one private API (`_prefab_to_json`), three unreported upstream bugs, experimental features
   (Code Mode, GenerativeUI). File the upstream reports before building on them.
9. **Docs retrieval limits:** BM25 only (no synonyms: "standard deviation" didn't find `stats_stdev`), FastMCP docs only.
   A toolkit would want docs sets for adjacent libraries (prefab-ui, MCP spec) and possibly hybrid search.
10. **The skills bridge isn't built:** there's no sync from MCP-served skills into `.claude/skills/`, and no check that a host
    actually *uses* a skill (discovery isn't activation).
11. **Apps payload problem unsolved:** no lean-payload or `text_only` pattern yet. App tools are costly in non-rendering hosts.
12. **Generator limits:** no class methods, no config file, no description enrichment for weakly documented modules.
13. **No TypeScript path.** Decide in Stage 10 whether the toolkit is Python-only.
14. **Knowledge is in notes, not skills.** The most valuable output of Phase 2 (decision tables, gotchas) can't yet be loaded
    on demand by an agent. Turning the notes into skills (6.2) is the cheapest, highest-value step.

**Suggested toolkit core (for when you plan the new repo):** the docs pipeline, the CLAUDE.md template, the upstream
+ distilled skills, `ModuleProvider`, `ask()` / `ConfirmGate` / `ScriptedHandler`, the probe server, the headless
host-check script, the server scaffold and the host-matrix template. Everything else follows once Stage 09 adds a
second host.

---

*Verified for this review (2026-11-28): `uv run pytest` 297 passed; `ruff check` clean; `fastmcp list gateway --skills`
(13 tools, 2 skills); `fastmcp call` on csv_server `count` (200) and statistics_generated `mean` (2.0); `docs_version`;
the generator preview; `benchmark.py` (same table as `discovery.md`); `hil_client.py` (all outcomes, both eras); and
live MCP calls from this session to `fastmcp-docs-local.search_docs`, `oc-gateway.csv_count` (Finance → 28) and
`oc-gateway-code.search`.*
