# Reference

- **Local, version-matched docs:** the `fastmcp-docs-local` MCP server (`src/oc_fastmcp/servers/docs_local.py`) serves the FastMCP repo's `docs/` and `examples/` at tag `v4.2.6`, from `.cache/fastmcp-docs/v4.2.6/`. Fetch with `uv run python -m oc_fastmcp.scripts.fetch_docs`. See the [stage 01 plan](../plans/phase2/stage_01_local_docs_plan.md).
- **Findings notes:** [composition_proxy.md](composition_proxy.md) (Stage 04), [discovery.md](discovery.md) (Stage 05), [apps.md](apps.md) (Stage 07), [hil.md](hil.md) (Stage 08), [skills_over_mcp.md](skills_over_mcp.md) (Stage 06), [creation_patterns.md](creation_patterns.md) (Stage 03).
- **Phase 2 review (2026-11-28):** [../reports/2026-11-28_phase2_review.md](../reports/2026-11-28_phase2_review.md): delivered components with guides, an assessment of which approach to use when, remaining work, and toolkit candidates and gaps.
- **Host-support matrix:** [host_support.md](host_support.md): which features work in the FastMCP Client, Claude Code and opencode.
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
- **MCP logging is deprecated:** `ctx.info(...)` etc. emits `MCPDeprecationWarning: The logging capability is deprecated as of 2026-07-28 (SEP-2577)`. Log messages still reach a client `log_handler` over stdio and HTTP in 4.2.6.
- `Client("path/to/server.py")` (a string) triggers `FastMCPDeprecationWarning`: inferring stdio from a string is removed in FastMCP 5. Pass a `pathlib.Path` or an explicit `StdioTransport`.
- Tool input schemas have **`$defs` inlined**: a `list[TypedDict] | None` parameter shows its full object schema in place, with no `$ref`.
- A plain exception raised in a tool still reaches the client as `ToolError("Error calling tool 'x': <msg>")`, but the server logs a full traceback. Raise `fastmcp.exceptions.ToolError` for expected input errors.
- `fastmcp call` parses array/object arguments as JSON from the tool schema (`where='[{...}]'`). `fastmcp list --resources` lists static resources only, not templates.
- Log messages reach a `log_handler` directly and through an in-process mount or proxy, but **not** through a proxy to a stdio upstream (Stage 04).
- The stdio client forwards only a safe list of env vars, so `fastmcp list/call file.py` never passes `OC_FASTMCP_*` to the server (Stage 04).
- Git Bash (MSYS) rewrites git arguments that start with `/`, e.g. the sparse pattern `/docs/` becomes `C:/Program Files/Git/docs/`. Run git from Python `subprocess` (as `fetch_docs` does) or set `MSYS_NO_PATHCONV=1`.
