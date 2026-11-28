# Phase 1 Plan — FastMCP local dev scaffold (`oc_fastmcp`)

## Context
An empty folder (only `phase1_planning_prompt.md`) needs a verified uv + FastMCP foundation, agent tooling (skills, docs MCP, CLAUDE.md), and a smoke-test server/client, so Phase 2 sessions can start building straight away. Scope is fixed by `phase1_planning_prompt.md`.

## 1. Investigation findings
1. **Env:** Windows 11 Pro, PowerShell + Git Bash. uv 0.13.10, node v25.6.1, npx 11.9.0, git 2.56.0, Python 3.14.3 (system) and 3.13.18 (uv-managed). No global installs are needed.
2. **FastMCP on PyPI:** 4.2.6 (latest, not yanked). This is **v4**, so the unversioned docs pages apply.
3. **Python required:** `>=3.11`. Classifiers cover 3.11–3.15.
4. **Skills CLI:** `npx skills` (skills@1.9.1, vercel-labs) has project and global scopes (`-p` / `-g`) and an `-a/--agent` option. Project scope for Claude Code should write `.claude/skills/<name>/SKILL.md`. I'll confirm this with `npx skills add --help` and a `--dry-run` run (if supported) before installing, then check the files exist. The skills index lists exactly `fastmcp-server` and `fastmcp-client-cli`.
5. **Docs MCP registration:** `claude mcp add --help` confirms `-s/--scope local|user|project` and `-t/--transport http`. Command: `claude mcp add --transport http fastmcp-docs https://gofastmcp.com/mcp --scope project`, which writes `.mcp.json`. The FastMCP docs give no Claude Code command for the docs server, so this command comes from the CLI help.
6. **Gaps and conflicts:**
   - The docs track `main` and may run ahead of 4.2.6.
   - Some features are tagged "New in 4.2.0", such as `fastmcp list --skills`. Those are fine on 4.2.6.
   - The v3 and v4 docs disagree on the default HTTP path: v4 uses `/mcp`, v3 uses `/mcp/`.
   - The testing guide recommends `asyncio_mode = "auto"`. It also mentions pytest-xdist, pytest-timeout and inline-snapshot, but those are for FastMCP's own repo, so I'll skip them here.
   - `fastmcp run` ignores `if __name__ == "__main__"`.
   - The AI-assisted guide doesn't say where skills install.

## 2. Decisions
- **Python 3.13** (`.python-version`): uv-managed and well inside the supported range. Choosing it avoids depending on the Windows Store / pythoncore 3.14 install.
- **fastmcp==4.2.6**: the latest stable release, exact pin, matching the unversioned (v4) docs.
- **Package `oc_fastmcp`** in a src layout (`uv init --package`): it matches the folder name, and the src layout makes `python -m oc_fastmcp.clients.docs_client` work.
- **Layout:** as specified, plus `src/oc_fastmcp/__init__.py` and `servers/__init__.py`/`clients/__init__.py`. `data/`, `experiments/` and `docs/reference/` get a `.gitkeep` or README so they survive in git.
- **Dev deps:** `pytest`, `pytest-asyncio`, `ruff`. Config: `[tool.pytest.ini_options] asyncio_mode="auto"`.

## 3. Steps (each followed by its check)
1. **Init project:** `uv init --package --name oc_fastmcp --python 3.13 .`, then `uv python pin 3.13`. Files: `pyproject.toml`, `.python-version`, `src/oc_fastmcp/`. Check: `uv run python -V` reports 3.13.x.
2. **Add deps:** `uv add fastmcp==4.2.6` and `uv add --dev pytest pytest-asyncio ruff`. Files: `uv.lock`, `.venv/`. Check: `uv run python -c "import fastmcp; print(fastmcp.__version__)"` prints `4.2.6`.
3. **Skeleton:** create the directories and `.gitignore` (`.venv/ __pycache__/ .pytest_cache/ .ruff_cache/ data/local/ .cache/ *.log`). Check: `ls` the tree.
4. **Hello server:** `src/oc_fastmcp/servers/hello.py` with `mcp = FastMCP("hello")` and tools `greet(name)` and `add(a,b)`. Check: `uv run fastmcp inspect src/oc_fastmcp/servers/hello.py` and `uv run fastmcp list src/oc_fastmcp/servers/hello.py` both show 2 tools.
5. **Tests:** `tests/test_hello.py` uses the in-memory `Client(mcp)` pattern from the testing guide (asserting `result.data`), plus a list_tools test. Check: `uv run pytest` passes.
6. **Docs client:** `src/oc_fastmcp/clients/docs_client.py`, the welcome-page example extended to list tools, call `search_fast_mcp`, and print the results. Check: `uv run python -m oc_fastmcp.clients.docs_client` prints the tool names and search hits.
7. **HTTP run:** start `uv run fastmcp run src/oc_fastmcp/servers/hello.py --transport http --port 8000` in the background, then run `uv run fastmcp list http://127.0.0.1:8000/mcp --auth none` and `fastmcp call ... greet name=World`, then stop the server. The stdio path is already covered by step 4, because `fastmcp list <file>` spawns the server over stdio.
8. **Skills:** run `npx skills add https://gofastmcp.com --skill fastmcp-server -a claude-code -p -y` and the same with `--skill fastmcp-client-cli` (I'll adjust the flags to what `--help` shows). Check: `.claude/skills/fastmcp-server/SKILL.md` and `.claude/skills/fastmcp-client-cli/SKILL.md` exist, and `npx skills list` shows both. Claude Code only sees them in a new session, which is noted under risks.
9. **Docs MCP:** `claude mcp add --transport http fastmcp-docs https://gofastmcp.com/mcp --scope project`. Check: `.mcp.json` exists, and `claude mcp list` shows `fastmcp-docs` as connected.
10. **Reference docs:**
    - Fetch `https://gofastmcp.com/docs/llms.txt` with curl into `docs/reference/llms.txt`.
    - Write `docs/reference/README.md` with the fetch date (2026-11-28) and the v3/v4 version mapping.
    - Write `docs/plans/phase1_plan.md`, a copy of this plan.
    - Write `docs/plans/phase2_backlog.md` with deferred items: local docs strategy, CSV tools, proxy, apps, HIL, opencode, skills-over-MCP, and test plugins (xdist/timeout/inline-snapshot).
11. **CLAUDE.md:** the sections required by the prompt: purpose and phase, uv-only rules, FastMCP 4.2.6 with the docs version mapping, docs lookup order (MCP → `.md` → llms.txt, never llms-full whole), when to use each skill, layout, the exact run commands (stdio and HTTP), and the definition of done.
12. **Final checks + git:** `uv run ruff check .` (and `ruff format`), `uv run pytest`, then `git init`, `git add -A`, and a commit with the attribution line. Check: `git status` is clean.

## 4. Risks / fallbacks
- **Skills CLI flags differ or the install goes to the wrong directory.** Fix with `--help` and rerun. If it still fails, copy `skills/<name>/SKILL.md` from `PrefectHQ/fastmcp` (sparse git clone into scratchpad) into `.claude/skills/`.
- **Skills don't show up in this session.** Report them as installed on disk. You confirm in a new session, or I check with `claude -p "/skills"`-style listing if one is available.
- **The docs MCP needs OAuth or fails to connect.** Report this and keep the client test as the proof that the server is reachable.
- **`fastmcp list` on HTTP prompts for OAuth.** Pass `--auth none`.
- **Port 8000 is busy.** Use 8765.
- **The 4.2.6 API differs from the main-branch docs.** Check the installed source under `.venv/Lib/site-packages/fastmcp` and record any differences in the backlog/CLAUDE.md.

## 5. Questions
None that block. Defaults: Python 3.13 and package name `oc_fastmcp`. Tell me if you want either changed.

## Verification
Run the 8 acceptance criteria from the prompt and report pass/fail with output. Then give the depth-3 tree (excluding `.venv`), any deviations, the backlog contents, and the handoff note.
