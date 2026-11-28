# Stage 10: TypeScript FastMCP (optional)

**Type:** lab (optional) · **Depends on:** 09 · **Status:** not started. Decide whether to run it after 09.

## Goal
Compare a TypeScript MCP server deployment with the Python one, locally and in opencode. Port one CSV tool, and maybe TS versions of the opencode builtin-tool wrappers (opencode itself is TS).

## What's known
- Python FastMCP (this project) is PrefectHQ's. The TypeScript "FastMCP" (`punkpeye/fastmcp` on npm) is a **separate project** with its own API and versioning. Confirm the current package and its docs before planning. The official `@modelcontextprotocol/sdk` is the other option.
- `node` (v25) and `npx` are on PATH. bun is not.
- The FastMCP Python client can call Node servers over stdio (`NodeStdioTransport`, `NpxStdioTransport` in `fastmcp.client`). That means our Python tests and the `fastmcp list/call` CLI can check TS servers.

## Experiments
1. Scaffold `ts/` (an npm project, kept apart from the Python package) with a hello server.
2. Port `count` and `search_by_name` from the CSV toolkit, reading the same `data/*.csv`.
3. Check it with `uv run fastmcp list` / `fastmcp call` against the TS server (stdio + HTTP).
4. Register it in opencode next to the Python server, and compare.
5. Optional: TS `read_file` / `write_file` wrappers next to stage 09's Python ones.

## Open questions for the deep session
- TS FastMCP or the official SDK?
- Package manager (npm, or pnpm via corepack)? Where should `node_modules` live, and how is it gitignored?

## Candidate deliverables
- `ts/` sub-project
- `docs/reference/typescript.md` (Python vs TS comparison)
- Host matrix rows for TS servers.

## Acceptance checks
- `uv run fastmcp call "node ts/dist/server.js" count ...`, or an equivalent command, returns the same result as the Python tool.
- The TS server works in opencode with a local model.

## Out of scope
Publishing to npm.

## Kickoff prompt
> Plan optional Stage 10 (TypeScript FastMCP) from `docs/plans/phase2/stage_10_typescript_fastmcp.md`. Confirm the current TS FastMCP package and docs versus the official SDK, then plan the `ts/` sub-project, the CSV tool port and the cross-checks from the Python client and opencode. Save the plan as `docs/plans/phase2/stage_10_typescript_fastmcp_plan.md`.
