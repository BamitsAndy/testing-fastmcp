# Stage 01 plan: local docs knowledge base

Primer: [stage_01_local_docs.md](stage_01_local_docs.md) · Planned 2026-11-28

## Context
Both of today's docs sources (the remote `fastmcp-docs` MCP and the `llms.txt` snapshot) track `main`, and `main` is already ahead of the installed **4.2.6**. This stage fetches the docs at the exact release tag into `.cache/` and serves them through our own FastMCP server, `docs_local`. It's also our first real dogfood server.

## Findings from research (2026-11-28)
- **Tag `v4.2.6` exists** in `PrefectHQ/fastmcp` (commit `f7d9a20`). Later tags: `v4.2.7a1`. `main` is 14 commits ahead.
- **Layout at the tag:** `docs/` has 616 `.mdx` files, of which 395 are v4 pages. The other 221 are under `docs/v2/` and `docs/v3/`, which we skip.
  - The v4 pages are about 150 prose pages plus 245 auto-generated API pages in `python-sdk/` (largest is 38 KB).
  - `snippets/` holds MDX components, not pages.
  - `docs/docs.json` is the Mintlify nav. Its `navigation.versions[0]` has `version: "v4"` with dropdowns "Documentation" and "SDK Reference", each made of nested `group` → `pages`.
  - Page path = URL path. `docs/servers/tools.mdx` ↔ `https://gofastmcp.com/docs/servers/tools`.
  - `examples/` has 133 `.py` and 32 `.md` files, 1.4 MB in total.
- **The page list on main matches the tag** (llms.txt ↔ tag: the same 386 pages, plus snippets, tutorials and a showcase page that are only in the tag). Content does differ, though. Files changed since the tag: `servers/skills.mdx` (+269/−120, rewritten), `clients/client.mdx`, `changelog.mdx`, `updates.mdx`, `getting-started/upgrading/from-fastmcp-4-1.mdx`.
  - **Version-match check:** 4.2.6 `servers/skills` uses the example `release_notes = Skill(name="release-notes", ...)` with `mcp.add_provider(SkillCatalogProvider(...))`. `main` uses `issue-triage`.
- **MDX in pages:** frontmatter (`title`, `sidebarTitle`, `description`, `icon`), then `import { VersionBadge } from '/snippets/version-badge.mdx'`. Top components: `<Icon>`, `<VersionBadge version="X" />` (275 uses, rendered as "New in version X"), `<Update>`, `<ParamField>`, `<Card>`, `<Note>`, `<Warning>`, `<Tip>`, `<Step(s)>`, `<CodeGroup>`, `<Expandable>`.
- **Fetching:** a shallow, blob-filtered sparse clone takes about 3 s.
  - **Gotcha:** from Git Bash, MSYS rewrites the non-cone pattern `/docs/` into `C:/Program Files/Git/docs/`. Running git from Python `subprocess` avoids that.
  - Cone mode `docs examples` also pulls about 48 MB of images and videos. Non-cone patterns for `.mdx` / `docs.json` / `examples/` avoid that.
- **BM25:** fastmcp ships a self-contained `_BM25Index` (`fastmcp/server/transforms/search/bm25.py`, about 50 lines, Okapi with k1=1.5, b=0.75, NFKC casefold tokenizer). It's private.
- **Resource templates** support wildcard path params `{var*}` (`fastmcp/resources/template.py`), so `docs://{path*}` works for nested paths.
- `pyyaml` 6.0.4 is already in the venv (a transitive dependency).

## Decisions
| Question (from the primer) | Decision | Why |
|---|---|---|
| Option A / B / C | **B: sparse clone at the tag** | Only B is version-matched, and the page list is identical to main's, so A and C add nothing but drift. Keep the remote MCP for questions about main. |
| Clone or tarball | **git sparse clone, run from Python** (`--depth 1 --filter=blob:none --sparse`, non-cone patterns) | Fetches only the needed blobs, records the commit SHA, avoids the MSYS gotcha. A tarball would download the whole repo. |
| Search method | **BM25, our own copy** in `lib/` (about 50 lines, modelled on fastmcp's `_BM25Index`), with title and description boosted by repetition | fastmcp's index is private (`_BM25Index`). Copying a tiny class beats depending on a private symbol that may move on a version bump. Substring search ranks poorly over 400 pages. |
| Strip MDX? | **Serve cleaned markdown by default, `raw=True` for the source** | Frontmatter becomes a `# Title` + description header, `import` lines are dropped, `<VersionBadge version="X" />` → `*New in version X*` (keeps the version info), callouts `<Tip>`/`<Note>`/`<Warning>`/`<Info>` → `> **Tip:** …`, other tags are unwrapped (inner text kept), `<Icon … />` is dropped. **Code fences are never touched.** |
| Index `examples/`? | **Yes**, as section `examples`, served raw | Small (1.4 MB) and useful to a coding agent. |
| API reference (`python-sdk/`) | Indexed as section `python-sdk`, **excluded from search by default**, included with `section="python-sdk"` or `include_api=True` | 245 near-duplicate pages would crowd out prose results. |
| Registration | **Add `fastmcp-docs-local` (stdio) to `.mcp.json`** beside `fastmcp-docs`, and **make local first** in the CLAUDE.md lookup order | Version-matched answers by default. Remote second, for questions about main. |

## Deliverables

### 1. Fetch module: `src/oc_fastmcp/scripts/fetch_docs.py`
Run: `uv run python -m oc_fastmcp.scripts.fetch_docs [VERSION] [--force]`. VERSION defaults to `fastmcp.__version__` (the installed one).
- Check the tag with `git ls-remote --tags <repo> v{VERSION}`. If it's missing, fail with a clear message.
- Clone into `.cache/fastmcp-docs/v{VERSION}.tmp/`: `git clone --depth 1 --branch v{VERSION} --filter=blob:none --sparse`, then `git sparse-checkout set --no-cone '/docs/**/*.mdx' '/docs/docs.json' '/examples/**'`. All git calls go through `subprocess.run([...], check=True)`.
- Write `MANIFEST.json`: version, tag, commit SHA (`git rev-parse HEAD`), fetched-at timestamp, page and example counts. Then rename the temp folder to `.cache/fastmcp-docs/v{VERSION}/`.
- If the target exists, skip it unless `--force` is passed. The `.git` folder is kept (allows `git diff` against other tags).
- Repo root: walk up from `__file__` to the folder that has `pyproject.toml`.

### 2. Library: `src/oc_fastmcp/lib/docs_index.py` (no FastMCP imports)
- `Page` dataclass: `path` (e.g. `servers/tools`, `examples/foo.py`), `section`, `title`, `description`, `url`, `source_file`.
- `load_pages(root) -> list[Page]`:
  - Include `docs/**/*.mdx`, skipping `v2/`, `v3/` and `snippets/`.
  - Include `examples/**/*.{py,md}`.
  - Parse frontmatter with `yaml.safe_load`. Add `pyyaml` as an explicit dependency (`uv add pyyaml`), since it's only transitive today.
- `clean_mdx(text) -> str`: the rules above. Fence-aware: split on ``` fences and only transform outside them.
- `normalize_path(p) -> str`: accept `servers/tools`, `servers/tools.mdx`, `/docs/servers/tools.md`, `https://gofastmcp.com/docs/servers/tools(.md)`, and `examples/...`.
- `DocsIndex(root)`:
  - `search(query, limit, section=None, include_api=False) -> list[Hit]`. `Hit` carries path, title, section, url, score, and a ~200-char snippet around the first query-token match.
  - `read(path, raw=False) -> str`. Rejects paths that resolve outside `root`, and anything not in the index.
  - `sections() -> list[Section]`. Built from `docs.json` v4 nav groups (group name → page paths + titles), plus a synthetic `examples` section. Falls back to grouping by top-level folder if `docs.json` is missing.
- `BM25` class: our own (see Decisions).

### 3. Server: `src/oc_fastmcp/servers/docs_local.py`
- Module-level `mcp = FastMCP("fastmcp-docs-local", instructions=...)`. The instructions say the docs are version-matched to `MANIFEST.version`.
- The docs root is resolved at call time:
  - from env `OC_FASTMCP_DOCS_DIR`, otherwise `<repo>/.cache/fastmcp-docs/v{fastmcp.__version__}`
  - the `DocsIndex` is cached per root
  - a missing root raises `ToolError("Docs not fetched. Run: uv run python -m oc_fastmcp.scripts.fetch_docs")`
- Tools, all returning structured data through `result.data`:
  - `search_docs(query: str, limit: int = 5, section: str | None = None, include_api: bool = False) -> list[Hit]`
  - `read_page(path: str, raw: bool = False) -> str`
  - `list_sections() -> list[Section]`
  - `docs_version() -> dict` (the manifest)
- Resource template `docs://{path*}` → cleaned page text, `text/markdown`.

### 4. Tests (offline)
- Fixture tree `tests/fixtures/docs_tree/`:
  - `docs/docs.json` (a minimal v4 nav)
  - about 5 `.mdx` pages: one with VersionBadge + Tip + a code fence containing `<T>` and `<Tip>` text that must survive cleaning, one in `python-sdk/`, one in `v3/` (must be skipped), one in `snippets/` (must be skipped)
  - `examples/demo.py`
  - `MANIFEST.json`
- `tests/test_docs_index.py`:
  - load and skip rules, frontmatter
  - `clean_mdx` rules, including the code-fence passthrough
  - `normalize_path` variants
  - search ranking (the title match ranks first), the default API exclusion and the section filter
  - path-traversal rejection (`../../pyproject.toml`)
  - sections from the nav and the fallback
- `tests/test_docs_local.py`:
  - through `Client(mcp)`, with `monkeypatch.setenv("OC_FASTMCP_DOCS_DIR", fixture)`
  - list tools and templates
  - each tool's `result.data`
  - a resource read of `docs://servers/tools`
  - a missing root → a `ToolError` message with the fetch command
- `tests/test_fetch_docs.py`: only the pure parts (default version, target paths, git argument lists, skip/force logic), with `subprocess.run` monkeypatched. No network.

### 5. Wiring and docs
- `.mcp.json`: add `"fastmcp-docs-local": {"type": "stdio", "command": "uv", "args": ["run", "fastmcp", "run", "src/oc_fastmcp/servers/docs_local.py"]}`. Claude Code will ask you to approve the new project server.
- CLAUDE.md:
  - "Docs lookup order": 1. `fastmcp-docs-local` (4.2.6-matched), 2. remote `fastmcp-docs` (for main / what's new), 3. `.md` URL fetch, 4. `llms.txt`
  - "Run commands": fetch, inspect, list and call for `docs_local`
  - phase line: Stage 01 done
- `docs/reference/README.md`: point to the local docs and add the observed differences (MSYS path mangling; `servers/skills` rewritten on main after 4.2.6).
- `docs/plans/phase2/stage_01_local_docs.md`: status → done. `skeleton.md`: tick row 01.

## Manual network checks (run once, recorded here when done)
1. `uv run python -m oc_fastmcp.scripts.fetch_docs` → `.cache/fastmcp-docs/v4.2.6/MANIFEST.json` shows SHA `f7d9a20…`, about 395 pages.
2. `uv run fastmcp call src/oc_fastmcp/servers/docs_local.py search_docs query="tool transformation"` → top hits include `servers/transforms/tool-transformation`.
3. `uv run fastmcp call src/oc_fastmcp/servers/docs_local.py read_page path=servers/skills` contains `release-notes` and not `issue-triage` (the version-match check).
4. `uv run python -m oc_fastmcp.clients.docs_client "skills"` (remote) shows main's version. This is the backlog's network check for `docs_client`.
5. After restarting Claude Code and approving the new server, `search_docs` works as an MCP tool in a session.

## Verification (stage exit)
- `uv run pytest` passes offline. `uv run ruff check .` is clean.
- Manual checks 1–5 above pass, with their results noted in this file.

## Results (2026-11-28)
- **Tests:** `uv run pytest` → 39 passed, offline (index 22, server 8, fetch 4, plus the existing hello tests). `uv run ruff check .` is clean.
- **Check 1:** the fetch takes about 12 s and the folder is 11 MB. `MANIFEST.json`: commit `f7d9a20a9b4e…`, **390 pages** (the plan's ~395 counted the 5 `snippets/` files, which are skipped) + 165 examples. `--force` refetch works, including removing the read-only `.git` files on Windows. A second run without `--force` skips.
- **Check 2:** `search_docs query="tool transformation"` → `servers/transforms/tool-transformation` (9.23), then `servers/transforms/transforms`.
- **Check 3:** `read_page path=servers/skills` contains `release-notes` and not `issue-triage`. Its description is the 4.2.6 one ("Serve agent skills from a FastMCP server so every agent reads the same copy.").
- **Check 4:** `docs_client "SkillCatalogProvider skill example"` (remote) returns main's content, including `issue-triage`.
- **Check 5:** still to do. Restart Claude Code, approve `fastmcp-docs-local`, then call `search_docs`.
- **Deviations from the plan:**
  - Callouts become an inline `**Tip:**` label, not a `>` blockquote. A blockquote would need the open and close tags in the same chunk, and fences inside callouts split them.
  - `clean_mdx` also strips the `<sup>` GitHub source links on API pages.
  - API page titles come from the page's `` # `module` `` heading.
- **Index build** on the real tree: about 1.5 s, on the first call only (cached per root).

## Out of scope
Embeddings / vector search (backlog). TS docs. Auto-refresh on a fastmcp version bump: the fetch command is re-run by hand.
