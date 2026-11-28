# Reference

- **Local, version-matched docs:** the `fastmcp-docs-local` MCP server (`src/oc_fastmcp/servers/docs_local.py`) serves the FastMCP repo's `docs/` and `examples/` at tag `v4.2.6`, from `.cache/fastmcp-docs/v4.2.6/`. Fetch with `uv run python -m oc_fastmcp.scripts.fetch_docs`. See the [stage 01 plan](../plans/phase2/stage_01_local_docs_plan.md).
- `llms.txt`: snapshot of https://gofastmcp.com/docs/llms.txt, fetched **2026-11-28** (598 lines). Tracks `main`.

## Docs version mapping

| Installed | Use docs pages |
|---|---|
| fastmcp 4.x (this project: **4.2.6**) | Unversioned pages, e.g. `https://gofastmcp.com/docs/cli/running.md` |
| fastmcp 3.x | Pages under `/docs/v3/` |

The docs track FastMCP's `main` branch and may describe features newer than 4.2.6. Check any "New in version X" note against 4.2.6 (or the installed source in `.venv/Lib/site-packages/fastmcp`) before relying on it.

## Observed differences (2026-11-28)

- `fastmcp run --path`: v4 default `/mcp`, v3 default `/mcp/`.
- `fastmcp run` ignores the `if __name__ == "__main__"` block.
- The docs MCP server exposes `search_fast_mcp`, `query_docs_filesystem_fast_mcp` and `submit_feedback`.
- On Windows, printing docs results needs UTF-8 stdout (cp1252 crashes on `→`).
- `main` was 14 commits ahead of `v4.2.6`. Rewritten on main since the tag: `servers/skills` (the 4.2.6 example is `release-notes`, main's is `issue-triage`). Small edits to `clients/client`, `changelog`, `updates`, `getting-started/upgrading/from-fastmcp-4-1`. The v4 page list is the same.
- Git Bash (MSYS) rewrites git arguments that start with `/`, e.g. the sparse pattern `/docs/` becomes `C:/Program Files/Git/docs/`. Run git from Python `subprocess` (as `fetch_docs` does) or set `MSYS_NO_PATHCONV=1`.
