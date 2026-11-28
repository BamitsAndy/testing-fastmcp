# Stage 06: Skills over MCP

**Type:** lab · **Depends on:** 02 · **Status:** done 2026-11-28 (combined with 04). Claude Code reads MCP-served skills as resources, not as skills (S10). Plan + results: [stage_04_06_composition_skills_plan.md](stage_04_06_composition_skills_plan.md). The skills server is core (`src/oc_fastmcp/servers/skills_server.py`), so the acceptance check is `uv run fastmcp list src/oc_fastmcp/servers/skills_server.py --skills`.

## Goal
Serve agent skills (SKILL.md folders) from a FastMCP server, so any MCP host can discover and load them. Find out how this compares to installing skills locally in `.claude/skills/`.

## What's known
- **Use `fastmcp.skills.provider.SkillsDirectoryProvider`** (`skills/provider.py:275`):
  - `SkillsDirectoryProvider(roots, reload=False)` serves every folder with a `SKILL.md` as `skill://<path>/SKILL.md`.
  - It enforces the Agent Skills spec: frontmatter `name` (lowercase-hyphen, matching the folder) and `description`. An invalid folder raises at startup.
- The older providers in `fastmcp.server.providers.skills` (`SkillProvider`, `ClaudeSkillsProvider`, vendor providers) are **deprecated in 4.2 and removed in 4.3** (`server/providers/skills/_deprecation.py`). Avoid them.
- The `fastmcp.skills` package also has `Skill`, `SkillFile`, `SkillManifest` and `SkillsClientExtension`. Those cover skills defined in Python, dynamic per-user skills, and the client side.
- CLI: `fastmcp list --skills` (new in 4.2.0).
- Docs:
  - https://gofastmcp.com/docs/servers/skills.md
  - https://gofastmcp.com/docs/cli/client.md

## Experiments
1. Write a `csv-analysis` skill (SKILL.md plus a helper file) describing how to use the stage 02 CSV server's tools well. Serve it with `SkillsDirectoryProvider` from `skills_served/` (a separate folder, so Claude Code's own skills aren't touched).
2. Serve the project's existing `.claude/skills/` read-only, as a "re-publish local skills" demo.
3. A dynamic skill defined in Python (`Skill(...)`), e.g. generated from the CSV dataset schema at runtime.
4. Combine: the CSV server + its skill in one server (tools + matching instructions).
5. Client: list and read skills with `fastmcp list --skills` and with the `Client` / `SkillsClientExtension`.
6. Host check: does Claude Code surface MCP-served skills, or only read them as resources? What about opencode (later, 09)?

## Open questions for the deep session
- Is the skill bundled into `csv_server` (core) or kept as a separate lab server?
- What's the best `reload=True` dev workflow?

## Candidate deliverables
- `experiments/06_skills/` (server, `skills_served/csv-analysis/SKILL.md`)
- `docs/reference/skills_over_mcp.md`
- Host matrix row: "MCP-served skills".

## Acceptance checks
- `uv run fastmcp list experiments/06_skills/skills_server.py --skills` lists `csv-analysis`.
- A test reads `skill://csv-analysis/SKILL.md` through `Client(mcp)`.
- An invalid skill folder fails fast (tested).

## Out of scope
Publishing skills to the `npx skills` registry.

## Kickoff prompt
Can be combined with Stage 04. See "Combined session: 04 + 06" in [skeleton.md](skeleton.md).

> Plan Stage 06 (skills over MCP lab) from `docs/plans/phase2/stage_06_skills_over_mcp.md`. Read `fastmcp/skills/` in 4.2.6 (not the deprecated `server/providers/skills`) and the skills docs page, then plan experiments 1–6 with tests and the findings note. Save the plan as `docs/plans/phase2/stage_06_skills_over_mcp_plan.md`.
