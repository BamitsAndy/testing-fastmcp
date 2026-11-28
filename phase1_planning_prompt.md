# Phase 1 Planning Prompt — FastMCP Local Development Project

> Paste into a fresh Claude Code session at the root of an empty project folder. Start in **plan mode**.

---

## Role and objective

You are setting up a local Python development project for exploring **FastMCP**. The long-term goal is to build and test FastMCP servers and clients from Claude Code, then use them from **opencode** with locally hosted LLMs. 

**This session covers Phase 1 only: preparation and scaffolding.** Your output is a working, verified project foundation that later agentic sessions can build on without redoing setup.

Do this in two steps:
1. **Plan.** Investigate, then present a written plan for approval. Do not create or modify files until I approve.
2. **Implement.** Carry out the approved plan, check each acceptance criterion, and report the results.

## Hard scope boundaries

- IN SCOPE: environment, dependencies, agent tooling (skills, docs access, CLAUDE.md), directory skeleton, one smoke-test server and client, verification.
- OUT OF SCOPE: brainstorming project outcomes, stage plans, CSV tools, proxy patterns, apps/dashboards, HIL, opencode integration, TypeScript, building a local docs knowledge base. Those come in Phase 2 and later. If you think something out of scope is needed, add it to `docs/plans/phase2_backlog.md` and do not build it.
- Do not install anything globally except `uv`, and only if it is missing. Ask before you do.

## Rules

- IF `uv` is available → use it for every Python operation (`uv init`, `uv add`, `uv run`, `uv sync`). Never call `pip` directly.
- IF `uv` is unavailable AND I decline to install it → fall back to `python -m venv .venv` + `pip`, and record the fallback in CLAUDE.md.
- The venv lives in the project folder (`.venv/`). Pin the Python version with `.python-version`.
- Pin `fastmcp` to the exact version resolved at install time. Record that version in CLAUDE.md.
- FastMCP docs follow the `main` branch and may be ahead of the PyPI release. Unversioned doc pages describe FastMCP 4; FastMCP 3 pages are under `/v3/`. **Before you rely on a docs page, check that it matches the installed major version.** Record the mapping in CLAUDE.md.
- Fetch information from the sources below. Do not rely on memory for FastMCP APIs, CLI flags or skill install commands.
- Every deliverable must have a check that can be run. "Looks right" does not count as verification.

## Starting resources (fetch, don't assume)

| Resource | Location |
|---|---|
| AI-assisted development guide | https://gofastmcp.com/docs/getting-started/ai-assisted-development.md |
| Welcome / LLM-friendly docs section | https://gofastmcp.com/docs/getting-started/welcome.md#llm-friendly-docs |
| Docs MCP server (search tool `search_fast_mcp`) | https://gofastmcp.com/mcp |
| Full docs index (versioned) | https://gofastmcp.com/docs/llms.txt |
| llms.txt / llms-full.txt | https://gofastmcp.com/llms.txt · https://gofastmcp.com/llms-full.txt (full file may exceed context, so don't load it whole) |
| Any page as markdown | append `.md` to the page URL |
| Skill: `fastmcp-server` | `npx skills add https://gofastmcp.com --skill fastmcp-server` (or `PrefectHQ/fastmcp --skill fastmcp-server`) |
| Skill: `fastmcp-client-cli` | https://github.com/PrefectHQ/fastmcp/tree/main/skills/fastmcp-client-cli |
| Skill index | https://gofastmcp.com/.well-known/skills/index.json |
| Testing guide (in-memory client) | https://gofastmcp.com/docs/development/tests.md#test-through-an-in-memory-client |
| Skills-over-MCP (read only; Phase 2 topic) | https://gofastmcp.com/docs/servers/skills.md |

## Investigation before planning

Find out the following and report it in the plan:
1. OS, shell, whether `uv`, `node`/`npx` and `git` are present, with their versions.
2. The latest stable `fastmcp` version on PyPI, and whether it is v3 or v4.
3. The Python version that FastMCP requires.
4. How the `skills` CLI installs into a Claude Code project: target directory, and project vs user scope. Confirm that it installs into `.claude/skills/` at project scope.
5. The correct command to register the docs MCP server at **project scope** (expected: `claude mcp add --transport http <name> https://gofastmcp.com/mcp --scope project`, writing `.mcp.json`). Check this against `claude mcp add --help`.
6. Any conflicts or gaps among these sources, such as the docs describing features that are not in the stable release.

## Required deliverables

1. **uv project**
   - `pyproject.toml`, `.python-version`, `uv.lock`, `.venv/`
   - Runtime deps: `fastmcp` (pinned)
   - Dev deps (`uv add --dev`): `pytest`, `pytest-asyncio` (or whatever the FastMCP testing guide recommends), `ruff`
   - `.gitignore` covering `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, and local data/cache dirs
   - `git init` with an initial commit after verification passes

2. **Directory skeleton** (propose changes if you have a better layout, and give reasons)
   ```
   .claude/skills/          # fastmcp-server, fastmcp-client-cli
   .mcp.json                # fastmcp-docs MCP server, project scope
   CLAUDE.md
   src/<package>/servers/   # FastMCP servers
   src/<package>/clients/   # FastMCP clients
   tests/
   data/                    # sample datasets (empty for now; CSV work is Phase 2)
   experiments/             # throwaway scripts
   docs/plans/              # phase plans + phase2_backlog.md
   docs/reference/          # notes, version mapping, snapshot of llms.txt
   ```

3. **Agent tooling**
   - Both skills installed at project scope and visible to Claude Code
   - Docs MCP server registered in `.mcp.json` and callable from this session
   - `docs/reference/llms.txt` snapshot plus fetch date. This is a snapshot only. Choosing a local-docs strategy (OKF, repo clone and so on) is a Phase 2 decision.

4. **CLAUDE.md** (concise, imperative, rules-first). It must cover:
   - Project purpose (one paragraph) and current phase
   - Toolchain rules: uv-only commands, how to add deps, how to run servers/tests
   - Installed FastMCP version, and the rule for mapping docs versions to it
   - Docs lookup order: (1) docs MCP `search_fast_mcp` → (2) `.md` page fetch → (3) `llms.txt` index. Never load `llms-full.txt` whole.
   - When to use each skill
   - Layout conventions: where servers, clients, tests and experiments go
   - The definition of done: tests pass, `ruff check` is clean, and the behaviour is verified by a run, not by inspection

5. **Smoke test**
   - `src/<package>/servers/hello.py`: a minimal FastMCP server with 1–2 trivial tools (e.g. `greet`, `add`)
   - `tests/test_hello.py`: tests the server through FastMCP's **in-memory client**, following the testing guide
   - `src/<package>/clients/docs_client.py`: a minimal client that connects to `https://gofastmcp.com/mcp`, lists its tools and runs one `search_fast_mcp` query. This is the "first client" example from the welcome page.
   - The hello server also runs standalone over stdio and HTTP via the `fastmcp` CLI. Record the exact commands in CLAUDE.md.

## Acceptance criteria (run each one and report pass/fail with output)

- [ ] `uv run python -c "import fastmcp; print(fastmcp.__version__)"` prints the pinned version
- [ ] `uv run pytest` passes
- [ ] `uv run ruff check .` is clean
- [ ] `uv run python -m <package>.clients.docs_client` returns search results
- [ ] The hello server starts via the `fastmcp` CLI (stdio and HTTP) and can be inspected or listed with the FastMCP CLI or client
- [ ] `claude mcp list` (or `/mcp`) shows the docs server connected
- [ ] Both skills appear in Claude Code's available skills
- [ ] `git status` is clean after the initial commit

## Plan format (what I want to approve)

1. Investigation findings (the six items above)
2. Decisions with a one-line rationale each: Python version, FastMCP version, package name, layout changes
3. An ordered step list. Each step has the exact command(s), the files it touches and its verification check.
4. Risks or unknowns, each with a fallback (e.g. skills CLI fails → copy skill folders manually from the repo)
5. Up to 3 questions for me, only where the answer changes what you build

## Closing report (after implementation)

- Acceptance checklist with pass/fail
- Final tree (depth 3, excluding `.venv`)
- Deviations from the approved plan, and why
- Contents of `docs/plans/phase2_backlog.md`
- A one-paragraph handoff note for the Phase 2 brainstorming session: what exists, what's verified, and what Phase 2 should decide first
