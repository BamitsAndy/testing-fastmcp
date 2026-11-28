# Phase 2: outcomes brainstorm

Source ideas: `docs/plans/original_idea_document.md` and `docs/plans/phase2_backlog.md`.
Decisions made 2026-11-28:
- **Outcome mix:** a reusable core plus time-boxed labs.
- **TypeScript:** a late, optional stage.
- **opencode + local LLMs:** one stage near the end.

## What Phase 2 should leave behind
1. **Reusable core servers** in `src/oc_fastmcp/`, tested with the in-memory `Client(mcp)`:
   - a local docs server
   - a CSV toolkit (library + server + client)
   - a library→MCP tool generator
   - a CSV dashboard app (promoted from the Apps lab if it works out)
2. **Lab findings:** one note per lab in `docs/reference/<topic>.md`, saying what works on 4.2.6, what surprised us, and snippets worth keeping. Lab code lives in `experiments/<stage>/`.
3. **Host-support matrix** (`docs/reference/host_support.md`): which features work in which host. Columns are FastMCP `Client`, Claude Code, and opencode with a local LLM. This is the biggest unknown in the project, so every lab adds rows to it.
4. **A working opencode + LM Studio setup** that uses the project's servers over stdio and HTTP, with model notes.
5. **A reference list** of the creation patterns we tried:
   - hand-written decorators
   - generated from a library
   - transformed tools
   - proxied servers
   - mounted servers
   - Code Mode

## Guiding principles
- **The CSV theme is the spine.** One synthetic dataset (stage 02) feeds the generator, proxy, discovery, skills, Apps, HIL and opencode stages. That lets us compare stages like for like.
- **Offline tests.** `uv run pytest` never touches the network. Network checks are manual commands listed in the stage notes.
- **Version-matched truth.** The installed source in `.venv/Lib/site-packages/fastmcp` (4.2.6) beats the docs, which track `main`. Stage 01 adds version-matched local docs.
- **Labs are time-boxed.** A lab is done when its findings note and matrix rows exist, even if the result is "doesn't work in host X".
- **Verify in Claude Code and the FastMCP client first.** opencode comes in stage 09, which re-checks earlier stages.

## Idea → stage mapping
| Idea (source) | Stage | Type |
|---|---|---|
| First FastMCP client (welcome-page example) | Done in Phase 1 (`clients/docs_client.py`). CSV client in [02](stage_02_csv_toolkit.md) | core |
| CSV MCP: search by name, count, stats | [02](stage_02_csv_toolkit.md) | core |
| CSV as workflow patterns + single tools for "code mode" calls | [02](stage_02_csv_toolkit.md) (workflows), [05](stage_05_discovery_at_scale.md) (Code Mode) | core / lab |
| Local FastMCP docs (OKF scrape vs repo clone) | [01](stage_01_local_docs.md) | core |
| Turn a Python library's functions into MCP tools | [03](stage_03_library_generator.md) | core |
| MCP proxy pattern | [04](stage_04_composition_proxy.md) | lab |
| Lazy load / tool discovery | [05](stage_05_discovery_at_scale.md) | lab |
| Skills through FastMCP | [06](stage_06_skills_over_mcp.md) | lab |
| FastMCP Apps, simple dashboards (CSV theme, then a dash) | [07](stage_07_apps_dashboards.md) | lab → core |
| Human in the loop: prompt the user to allow a tool call | [08](stage_08_human_in_the_loop.md) | lab |
| Test the servers in opencode with local LLMs | [09](stage_09_opencode_local_llms.md) | lab |
| FastMCP tools for opencode builtins (file read/write) | [09](stage_09_opencode_local_llms.md) (Python), [10](stage_10_typescript_fastmcp.md) (TS) | lab |
| Python **and** TypeScript FastMCP local deployments | [09](stage_09_opencode_local_llms.md) / [10](stage_10_typescript_fastmcp.md) (optional) | lab |
| Stretch: decision model as a Code Mode or tool-call gate | [11](stage_11_stretch.md) | stretch |
| Stretch: logging options | [11](stage_11_stretch.md) | stretch |
| Stretch: other capabilities (tasks, progress, auth, events) | [11](stage_11_stretch.md) | stretch |
| Backlog: test plugins (`pytest-timeout`, `xdist`, `inline-snapshot`) | Adopt on demand in any stage (most likely 05) | backlog |
| Backlog: network check for `docs_client` | [01](stage_01_local_docs.md) (manual check list) | core |

## Biggest risks and unknowns
- **Host support.** The Claude Code terminal can't render Apps UIs. Elicitation and skills support varies by host. opencode support for each is unverified. Mitigations: `fastmcp dev apps` preview, FastMCP `Client` handlers, and the matrix.
- **Small local models** may struggle with large tool catalogs or long schemas. Stage 05 (search/Code Mode) and stage 09 measure this.
- **Docs ahead of 4.2.6.** Mitigations: stage 01 version-matched docs, and source checks.
- **Deprecations.** The 4.2 skills providers under `fastmcp.server.providers.skills` are deprecated and removed in 4.3. Use `fastmcp.skills.provider`.
