# Reference

- `llms.txt`: snapshot of https://gofastmcp.com/docs/llms.txt, fetched **2026-11-28** (598 lines). Snapshot only. Version-matched local docs are planned in Phase 2 [stage 01](../plans/phase2/stage_01_local_docs.md).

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
