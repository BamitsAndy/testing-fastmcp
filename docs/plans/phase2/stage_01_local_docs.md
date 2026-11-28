# Stage 01: Local docs knowledge base

**Type:** core · **Depends on:** — · **Status:** done 2026-11-28 ([plan and results](stage_01_local_docs_plan.md))

## Goal
Give agents (Claude Code now, opencode later) offline FastMCP docs that match the installed **4.2.6**, and serve them through a small FastMCP server we own. That server is our first real dogfood server.

## What's known
- Today: the remote docs MCP `fastmcp-docs` (`search_fast_mcp`, `query_docs_filesystem_fast_mcp`) and a `docs/reference/llms.txt` snapshot. Both track `main` and can run ahead of 4.2.6.
- The FastMCP repo (`PrefectHQ/fastmcp`) has its Mintlify docs under `docs/` as `.mdx`. A sparse clone at a release tag gives docs matching that version, but **check that the tag `v4.2.6` exists** first.
- CLAUDE.md rule: never load `llms-full.txt` whole. It may still be fine to index it in chunks.
- Building blocks:
  - The `FileSystemProvider` (`fastmcp.server.providers`) is for discovering *components* from Python files, not docs. Docs search would be a plain tool or resource template.
  - Resource templates (`docs://{path}`) suit page reads.
- Docs:
  - https://gofastmcp.com/docs/servers/resources.md
  - https://gofastmcp.com/docs/servers/tools.md
  - https://gofastmcp.com/docs/servers/providers/custom.md
  - https://gofastmcp.com/docs/getting-started/ai-assisted-development.md

## Options to compare
| Option | Version-matched | Effort | Notes |
|---|---|---|---|
| A. Web scrape into an OKF-style index (`.md` per page from llms.txt) | No (main) | Medium | Easy refresh; needs a network fetch per page |
| B. Sparse clone of repo `docs/` at tag `v4.2.6` | **Yes** | Low | `.mdx` with Mintlify components; also gives `examples/` |
| C. Chunk-indexed `llms-full.txt` | No (main) | Low | Single file; chunking needed |

Recommendation to test first: **B**, cloned into a gitignored `.cache/fastmcp-docs-v4.2.6/`, with a refresh script that takes the version as an argument. Keep the remote MCP for "what's new on main" questions.

## Open questions for the deep session
- Clone or download a tarball? (A git sparse checkout avoids a full clone.)
- Search method: plain substring/regex, BM25 (does fastmcp already ship a BM25 we can reuse? see `server/transforms/search/bm25.py`), or something else?
- Strip MDX components (`<Tip>`, `<CodeGroup>`, and so on) when serving pages, or serve them raw?
- Also index the `examples/` folder from the repo?
- Register the server for Claude Code in `.mcp.json` next to `fastmcp-docs`, or swap the lookup order in CLAUDE.md?

## Candidate deliverables
- `scripts/fetch_fastmcp_docs.py` (or `uv run python -m oc_fastmcp.tools.fetch_docs 4.2.6`): fetches into `.cache/`.
- `src/oc_fastmcp/servers/docs_local.py` with these tools and resources:
  - `search_docs(query, limit)`
  - `read_page(path)`
  - `list_sections()`
  - resource `docs://{path}`
- `tests/test_docs_local.py`: runs against a tiny fixture docs tree in `tests/fixtures/`, so tests stay offline.
- A manual network-check list (from the backlog), covering `docs_client` against the remote server.
- Updates to CLAUDE.md "Docs lookup order" and `docs/reference/README.md`.

## Acceptance checks
- `uv run fastmcp call src/oc_fastmcp/servers/docs_local.py search_docs query="tool transformation"` returns 4.2.6 pages.
- A page known to differ between main and 4.2.6, if one can be found, shows the 4.2.6 version.
- `uv run pytest` passes offline.

## Out of scope
Embeddings / vector DB (backlog if wanted). TS docs.

## Kickoff prompt
> Plan Stage 01 (local docs knowledge base) from `docs/plans/phase2/stage_01_local_docs.md`. Check that tag v4.2.6 exists in PrefectHQ/fastmcp and look at its `docs/` layout. Compare options A/B/C briefly, then plan the fetch script and the `docs_local` server with offline tests. Save the plan as `docs/plans/phase2/stage_01_local_docs_plan.md`.
