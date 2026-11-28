# Stage 06 lab: skills over MCP

Findings: [docs/reference/skills_over_mcp.md](../../docs/reference/skills_over_mcp.md). The skills server
and the `csv-analysis` skill are core: `src/oc_fastmcp/servers/skills_server.py`,
`src/oc_fastmcp/skills_served/`.

| Script | Run | Shows |
|---|---|---|
| `read_skills.py` | `uv run python experiments/06_skills/read_skills.py [--url URL] [--install DIR]` | List and read skills with and without `SkillsClientExtension`; install them to a folder |
| `republish_local.py` | `uv run python experiments/06_skills/republish_local.py --check` | `.claude/skills/` + the served skills from two roots |
| `csv_with_skill.py` | `uv run python experiments/06_skills/csv_with_skill.py --check` | CSV tools + their skill in one server, plus `ResourcesAsTools` for tools-only hosts |
