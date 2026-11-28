# Phase 2 backlog

Ideas deferred from Phase 1. None of these are built.

- Brainstorm project outcomes and write stage plans.
- Local docs knowledge base strategy (OKF, repo clone, indexed llms-full.txt and so on). Only an `llms.txt` snapshot exists now.
- CSV tools over `data/` sample datasets.
- Proxy / composition patterns (mounting, `fastmcp run <url>` proxying).
- Apps / dashboards; human-in-the-loop (elicitation).
- opencode integration with locally hosted LLMs (register servers in opencode config, test over stdio and HTTP).
- Skills-over-MCP (`SkillsDirectoryProvider`, `fastmcp list --skills`), see https://gofastmcp.com/docs/servers/skills.md.
- Optional test plugins the FastMCP repo uses: `pytest-timeout`, `pytest-xdist`, `inline-snapshot`.
- Network-dependent check for `docs_client` (currently a manual run, not a pytest test, so `uv run pytest` stays offline).
- TypeScript (out of scope until decided).
