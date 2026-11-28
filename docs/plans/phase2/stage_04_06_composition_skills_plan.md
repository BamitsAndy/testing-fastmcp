# Stages 04 + 06 plan: composition, proxy and skills over MCP

Primers: [stage_04_composition_proxy.md](stage_04_composition_proxy.md), [stage_06_skills_over_mcp.md](stage_06_skills_over_mcp.md) · Planned 2026-11-28

## Context
Both stages are thin labs over FastMCP built-ins that only need Stage 02. They share one artefact: a **gateway** that mounts `hello`, `csv_server` and a new **skills server**. Stage 04 asks how servers combine (mount, proxy, CLI proxy, ClientGroup). Stage 06 asks how skills are served, read and surfaced by hosts. Running them as one sequence means the skills server gets built first, the gateway mounts it, and every later proxy and client experiment exercises tools, resources, prompts and skills together.

## Findings from 4.2.6 source and probes (2026-11-28)
Probes were scratch scripts run against the installed package. The tests in this plan turn each one into a regression check.

### Signatures
- `FastMCP.mount(server, namespace: str | None = None, tool_names: dict[str, str] | None = None)` (`server/server.py:2634`).
  - It wraps the child in a `FastMCPProvider` and calls `add_provider(provider, namespace=namespace or "")`. `tool_names` renames are applied **before** the namespace (`foo → bar` with `namespace="baz"` gives `baz_bar`).
  - The child's lifespan runs when the parent starts, and the child's middleware runs on every forwarded call.
  - It warns if the parent sets `mask_error_details=True` but the child doesn't.
- `create_proxy(target, *, mode=None, **settings) -> FastMCPProxy` (`server/server.py:2839`).
  - `target` can be a `Client`, a `ClientTransport`, a `FastMCP` instance, a URL, a `Path`, an `MCPConfig` / dict, or a string.
  - `mode=None` makes the backend **mirror the front connection's protocol era** for each request.
  - `**settings` go to `FastMCPProxy(..., provider_error_strategy="warn", identity="proxy", skills=False)` (`server/providers/proxy.py:1694`).
  - `ProxyProvider(client_factory, cache_ttl=None, *, identity="proxy", skills=False)` caches component lists for 300 s.
- `ClientGroup(clients: Mapping[str, Client])` and `ClientGroup.from_config(config, *, default_mode="auto")` (`client/group.py`).
  - It routes **tools only**, as `f"{server_name}_{tool}"`. A name collision raises `ValueError`. An unknown name raises `KeyError`, which tells you to call `list_tools()` to refresh.
  - `list_skills()` returns results keyed by server name, and only includes clients that negotiated the Skills extension. `get_skill` / `read_skill` take `(server_name, uri)`.
  - There's no resource or prompt routing: use `group.clients["csv"]` for those.
- `fastmcp run <url>` goes through `cli/run.py:create_client_server`, which calls `create_proxy(url)` (protocol mirroring is preserved).

### `fastmcp.skills` (SEP-2640 Skills extension)
- Providers live in `skills/provider.py`:
  - `SkillManifestProvider`: manifests plus lazy `read_file`.
  - `SkillCatalogProvider(skills)`: override `load_skills()`, which runs once per MCP request, for dynamic skills.
  - `SkillsDirectoryProvider(roots, *, reload=False)`.
- Any of these auto-registers `SkillsExtension`, which adds the `skills/list` and `skills/get` methods.
- Each skill is served as resources `skill://<path>/<file>`, plus a `skill://<path>/_manifest` JSON listing.
- `Skill(name=, description=, instructions=, files=, frontmatter=)` is immutable. Alternatives are `Skill.from_directory(path)`, `from_files` and `from_package`, and `skill.to_directory(path, overwrite=)` writes one out.
- Client side:
  - `Client(..., extensions=[SkillsClientExtension()])` enables `list_skills()` and `get_skill()`.
  - `read_skill(uri)` works **with or without** the extension, falling back to `_manifest`. It verifies sizes and SHA-256 digests.
  - `list_skill_resources()` works on any server.
- **Mounted skills** are rewritten to the parent's URIs: `mount(skills, namespace="skills")` gives `skill://skills/csv-analysis/SKILL.md`. Probed: this works whether the child registered its provider through `FastMCP(providers=[...])` or `add_provider`.
- **Proxied skills** need opt-in. `create_proxy(skills_server)` passes the `skill://` resources through, but `list_skills()` raises `The server does not advertise the Skills extension`. `create_proxy(..., skills=True)` fixes that.
  - Probed: a **stdio** proxy with `skills=True`, mounted under `remote`, lists `skill://remote/csv-analysis/SKILL.md`.
- `fastmcp list <server.py> --skills` prints each skill's URI, description and files (probed).
- Docs limits (`servers/skills.mdx`, matched to 4.2.6):
  - A provider added with a namespace or a transform isn't discoverable: mount a server instead.
  - A server-level `Namespace` transform hides skills.
  - A proxied skill with `"dynamic"` resources is dropped.
  - `ResourcesAsTools` adds `list_resources` / `read_resource` tools, for hosts that only call tools.

### Gotchas found
1. **A missing skills root is silently empty.** `SkillsDirectoryProvider(Path("sk"))` with a cwd-relative path that doesn't exist serves 0 skills with no error. Only an *invalid* folder raises. Always resolve the root from `__file__` and check that it exists ourselves.
2. **The gateway swallows a dead upstream.** A gateway that mounts `create_proxy("http://127.0.0.1:9/mcp")` still lists the local tools, with only a WARNING from `aggregate.py`. A call to the dead tool gives `ToolError: Unknown tool`. That's the `provider_error_strategy="warn"` default on plain `FastMCP` too.
3. **`ctx.elicit()` fails on modern (2026-07-28) connections, even without a proxy:** `ToolError: elicitation via server-initiated requests is unavailable on 2026-07-28 connections.`
   - With `Client(..., mode="legacy")` (protocol 2025-11-25), elicitation **and** progress pass through `create_proxy(...)` fine.
   - The Skills extension needs the modern era, so one connection can't have both. This is a key input for Stage 08.
4. ClientGroup over in-process `hello` / `csv` / skills clients: it routes 13 tools, `hello_add` returns 5, `list_skills()` returns `{"skills": [...]}`, and every member negotiated `2026-07-28`.
5. Both committed `.claude/skills/*` folders (`fastmcp-server`, `fastmcp-client-cli`) are valid under the new provider.

## Decisions
| Question | Decision | Why |
|---|---|---|
| Where does the gateway live? (04 open question) | **Core: `src/oc_fastmcp/servers/gateway.py`**, with `build_gateway(*, remote_docs=False) -> FastMCP` and a module-level `mcp`. Remote docs are opt-in via `OC_FASTMCP_GATEWAY_REMOTE=1`. | Claude Code (S10) and opencode (09) launch it from `.mcp.json`, which needs `python -m` from any cwd (the 0c9b43e lesson). Default-offline keeps tests and host startup network-free. |
| Gateway namespaces | `hello_*`, `csv_*`; the skills server is mounted **without a namespace**; remote docs go under `docs_*`. | The skills server has no tools, so there's nothing to clash with, and `skill://csv-analysis/SKILL.md` keeps the same URI direct and through the gateway. Namespaced skill URIs are tested separately. |
| Where does the skills server live? | **Core: `src/oc_fastmcp/servers/skills_server.py`**, serving `src/oc_fastmcp/skills_served/`. `build_skills_server(root=SKILLS_DIR, *, reload=False)` raises if `root` isn't a directory. | Same launch reason. The fail-fast check covers gotcha 1. |
| Bundle the skill into `csv_server`? (06 open question) | **No.** Keep `csv_server` unchanged and compose by mounting. The single-server "tools + skill" variant is a lab (S9). | `csv_server` stays equal to `csv_generated` (Stage 03 parity), and its tests assert its exact resource list. |
| Dynamic skill (06-3) | `DatasetSkillsProvider(SkillCatalogProvider)` in `skills_server.py`. Its `load_skills()` builds a `csv-datasets` skill from `csvtools.list_datasets()` + `describe()` on every request: a dataset table in SKILL.md, plus `schemas.json`. | It shows per-request skills that follow `OC_FASTMCP_DATA_DIR`, and it can be tested with the `csv_data` fixture. |
| `reload` dev workflow (06 open question) | `OC_FASTMCP_SKILLS_RELOAD=1` → `reload=True`. Edits to SKILL.md show up on the next request without a restart. A broken edit keeps the last good scan and logs an error. | It's the built-in mechanism. It gets tested. |
| Skill text vs namespaced tool names | `csv-analysis/SKILL.md` names the tools bare (`count`) and says that a gateway may prefix them (`csv_count`). | The same skill is read both direct and through the gateway. |
| Lab code | `experiments/04_proxy/` and `experiments/06_skills/`. They import from `src/`, never the other way round. | Skeleton convention. |
| Tests | Core tests in `tests/test_gateway.py` and `tests/test_skills_server.py`. Proxy and ClientGroup behaviour goes in `tests/test_composition.py`, using only `src/` servers. All offline. | Tests don't import `experiments/`, and the network stays out of `pytest`. |
| Remote checks | Manual commands, recorded in the findings notes. | Offline-tests principle. |
| 04-6 (proxy + tool transformation) | **Optional, last:** in `experiments/04_proxy/dev_gateway.py`, rename `search_fast_mcp` → `docs_search` with `mount(..., tool_names=...)` and hide `submit_feedback`. | It's cheap and leads into 05. Skip it if the session runs long. |

## Sequence (one pass, 11 experiments)
| Step | Source | What | Output |
|---|---|---|---|
| S1 | 06-1 | Write the `csv-analysis` skill: SKILL.md (when to use which tool, the start sequence `list_datasets → describe → profile_dataset`, the filter JSON shape, workflow vs single tools, the prefix note) plus a helper `filters.md` (ops and examples). Serve it with `SkillsDirectoryProvider`. | `src/oc_fastmcp/skills_served/csv-analysis/`, `servers/skills_server.py` |
| S2 | 06-3 | Add the dynamic `csv-datasets` skill with `DatasetSkillsProvider`. | `skills_server.py` |
| S3 | 04-1 | Gateway: mount `hello` (`hello`), `csv_server` (`csv`) and the skills server (no namespace). Compare tool, resource, template and prompt names and call parity against direct calls. | `servers/gateway.py` |
| S4 | 06-5 | Clients: `fastmcp list ... --skills` on the skills server and on the gateway. A demo client lists skills with `SkillsClientExtension`, reads them with `read_skill` with and without the extension, and with `--install DIR` writes `to_directory` into a scratch folder (never `.claude/skills`). | `experiments/06_skills/read_skills.py` |
| S5 | 04-2 | stdio proxy: `create_proxy(StdioTransport("uv", ["run", "python", "-m", "oc_fastmcp.servers.csv_server"]))`. Record what passes through (tools, resources, templates, prompts, logging, progress) and what doesn't: elicitation in modern vs legacy mode, and skills with and without `skills=True`. Also kill the upstream mid-session and record what happens. | `experiments/04_proxy/stdio_proxy.py` |
| S6 | 04-3 | Remote proxy: `build_gateway(remote_docs=True)` mounts `create_proxy("https://gofastmcp.com/mcp")` as `docs`, giving one dev gateway with local CSV + remote docs. Record the latency of the first `list_tools`, and the behaviour when offline (gotcha 2). | `gateway.py` (opt-in), `experiments/04_proxy/dev_gateway.py` (+ optional 04-6) |
| S7 | 04-4 | CLI proxy: `uv run fastmcp run https://gofastmcp.com/mcp` as a stdio server, listed with `uv run fastmcp list` over a stdio config, or with a small client spawning it. Compare with S6 and note `fastmcp-remote` for 09. | commands in the findings note |
| S8 | 04-5 | ClientGroup: `hello`, `csv` and skills as separate stdio connections (`ClientGroup.from_config` with `python -m` entries). Route calls, read resources via `group.clients[...]`, list skills by server, and record what happens when one member dies. | `experiments/04_proxy/client_group.py` |
| S9 | 06-2 + 06-4 | Re-publish the project's `.claude/skills/` read-only as a second root. Then build one "csv + skill" server: `csv_server` mounted with no namespace, plus the csv-analysis provider, plus `ResourcesAsTools`, so tools-only hosts can still read the skill. | `experiments/06_skills/republish_local.py`, `experiments/06_skills/csv_with_skill.py` |
| S10 | 06-6 | Host check in Claude Code. Add `oc-gateway` (`uv run python -m oc_fastmcp.servers.gateway`) to `.mcp.json`, then **start a new session** (the user approves the server). Check: `/mcp` lists the 13 tools; whether `csv-analysis` shows up as a Claude Code skill; whether `ListMcpResourcesTool` / `ReadMcpResourceTool` see and read `skill://csv-analysis/SKILL.md`; an `@`-mention of the resource; whether the model follows the skill when asked to profile `people`. opencode is left untested until 09. | `host_support.md` rows |
| S11 | — | Write the findings notes and the host matrix, update the docs, run the exit checklist. | see Deliverables |

## Deliverables
1. **Core code**
   - `src/oc_fastmcp/skills_served/csv-analysis/SKILL.md` and `filters.md`.
   - `src/oc_fastmcp/servers/skills_server.py`:
     - `SKILLS_DIR`, `DatasetSkillsProvider`, `build_skills_server(root=SKILLS_DIR, *, reload=False)`.
     - Module-level `mcp`. `OC_FASTMCP_SKILLS_RELOAD` sets `reload`.
     - A `__main__` block.
   - `src/oc_fastmcp/servers/gateway.py`:
     - `build_gateway(*, remote_docs=False)` and module-level `mcp`. `OC_FASTMCP_GATEWAY_REMOTE` sets `remote_docs`.
     - A docstring listing the namespaces.
     - A `__main__` block.
   - `.mcp.json`: an `oc-gateway` entry (S10).
2. **Lab code**
   - `experiments/04_proxy/`: `stdio_proxy.py`, `dev_gateway.py`, `client_group.py`, `README.md` (how to run each).
   - `experiments/06_skills/`: `read_skills.py`, `republish_local.py`, `csv_with_skill.py`, `README.md`.
3. **Tests (offline)**
   - `tests/test_skills_server.py`:
     - `list_skills()` (with the extension) returns `csv-analysis` and `csv-datasets`.
     - A `Client(mcp)` reads `skill://csv-analysis/SKILL.md` with the frontmatter and `filters.md` present. **(acceptance)**
     - `read_skill` works without the extension.
     - The `csv-datasets` content follows the `csv_data` fixture (`staff` dataset, its columns).
     - An invalid folder (name mismatch, missing description) raises `ValueError` containing `Fix:`. **(acceptance)**
     - A missing root: our builder raises, while the raw provider is silently empty (this pins gotcha 1).
     - `reload=True` picks up a skill added after construction and keeps the last good scan after a broken edit.
     - The repo's `.claude/skills/` loads cleanly (S9 guard).
   - `tests/test_gateway.py`:
     - The tool set equals `{hello_*} ∪ {csv_*}` built from the direct listings.
     - Resources and templates are namespaced (`csv://csv/datasets`, `csv://csv/{dataset}/schema`); the prompt is `csv_analyse_dataset`.
     - Gateway calls return the same `result.data` as direct calls (`hello_add`, `csv_count`, `csv_column_stats`, `csv_profile_dataset`). **(acceptance)**
     - Progress and log messages from `csv_profile_dataset` reach the client through the mount.
     - The skills keep their direct URIs.
     - `build_gateway(remote_docs=True)` builds without touching the network (no listing call).
   - `tests/test_composition.py`:
     - An in-process `create_proxy(csv mcp)` forwards tools, resources and prompts with equal `result.data`.
     - A stdio proxy over `sys.executable -m oc_fastmcp.servers.csv_server`: one test, with `OC_FASTMCP_DATA_DIR` passed in the env.
     - Proxied skills: listing raises without `skills=True` and works with it. A mounted proxy under `remote` rewrites the URIs. A namespaced mount rewrites `skill://` URIs.
     - Elicitation: the legacy mode passes through the proxy; the modern mode raises the documented error (pins gotcha 3 for 08).
     - A dead upstream still lists the local tools, and calling the missing tool gives `ToolError` (pins gotcha 2; use a stdio transport that exits at once so it fails fast).
     - ClientGroup: namespaced routing, `KeyError` for an unknown tool, `list_skills` keyed by server, `ValueError` on a collision.
4. **Docs**
   - `docs/reference/host_support.md` (new, seeded below).
   - `docs/reference/composition_proxy.md`: the template sections, plus a **mount vs proxy vs ClientGroup decision table** (lifespan, error propagation, latency, what's forwarded, when an upstream dies, protocol era).
   - `docs/reference/skills_over_mcp.md`: the template sections, plus "MCP-served vs `.claude/skills/` installed", and the `reload` workflow.
   - Updates:
     - `docs/reference/README.md`: links to the new notes.
     - CLAUDE.md Run commands: gateway and skills server.
     - Skeleton: tick 04 and 06.
     - Primers: status, plus the moved acceptance paths.
     - Backlog: new entries.

### Host-support matrix seed (`docs/reference/host_support.md`)
Columns: `FastMCP Client` · `Claude Code` · `opencode + LM Studio`. Rows marked (prior) come from Stages 01–03 and this session. The rest get filled in by S3–S10.

| Feature | FastMCP Client | Claude Code | opencode + LM Studio |
|---|---|---|---|
| stdio server via `python -m` (prior) | ✅ | ✅ (`fastmcp-docs-local`) | untested |
| stdio server via cwd-relative file path (prior) | ✅ | ⚠️ fails when the session cwd isn't the repo root | untested |
| Remote HTTP server (prior) | ✅ | ✅ (`fastmcp-docs`) | untested |
| Tools, structured output (prior) | ✅ | ✅ | untested |
| Resources, templates, prompts (prior) | ✅ | untested (S10) | untested |
| Progress, logging (prior) | ✅ (⚠️ logging deprecated, SEP-2577) | untested | untested |
| Mounted server (namespaced) | S3 | S10 | untested |
| Proxied server (stdio) | S5 | — | untested |
| Remote proxy (dev gateway) | S6 | optional in S10 | untested |
| ClientGroup | S8 | n/a (client-side) | n/a |
| MCP-served skills (`skills/list`) | S4 | S10 | untested |
| Skill files as resources | S4 | S10 | untested |
| `ResourcesAsTools` skill fallback | S9 | S10 (optional) | untested |
| Elicitation through a proxy | ⚠️ legacy mode only | untested (08) | untested |

## Verification (record the output in the notes)
- `uv run fastmcp list src/oc_fastmcp/servers/skills_server.py --skills` lists `csv-analysis` and `csv-datasets`. (This replaces the primer's `experiments/06_skills/skills_server.py` path.)
- `uv run fastmcp list src/oc_fastmcp/servers/gateway.py` (also with `--resources --prompts --skills`) shows the `hello_*` / `csv_*` tools and the skills. (This replaces `experiments/04_proxy/gateway.py`.)
- `uv run fastmcp call src/oc_fastmcp/servers/gateway.py csv_count dataset=people` equals `uv run fastmcp call src/oc_fastmcp/servers/csv_server.py count dataset=people`.
- `uv run python experiments/04_proxy/stdio_proxy.py`, `client_group.py`, `uv run python experiments/06_skills/read_skills.py [--install <scratch dir>]`.
- **Network (manual):**
  - `OC_FASTMCP_GATEWAY_REMOTE=1 uv run fastmcp list src/oc_fastmcp/servers/gateway.py` shows `docs_search_fast_mcp`.
  - `uv run python experiments/04_proxy/dev_gateway.py`.
  - `uv run fastmcp run https://gofastmcp.com/mcp` (S7).
- **Claude Code (manual, new session):** the S10 checklist.
- `uv run pytest` and `uv run ruff check .` are clean.

## Backlog candidates (add when confirmed)
- (04) A `fastmcp-remote` bridge for stdio-only hosts. Check it in 09 with opencode.
- (04→05) Gateway-level visibility and tool transforms over proxied catalogs.
- (04→08) Modern-era elicitation (the `InputRequiredResult` guard pattern) vs legacy `ctx.elicit`, and how each crosses a proxy.
- (06) A sync script that installs MCP-served skills into `.claude/skills/`, if Claude Code doesn't surface MCP skills natively (S10).
- (06) `SkillManifestProvider` over a non-file store.

## Results (2026-11-28)
- **Tests:** `uv run pytest` → 164 passed (31 new: `test_skills_server.py` 10, `test_gateway.py` 10, `test_composition.py` 11). `uv run ruff check .` is clean. Offline: the stdio tests spawn local subprocesses only.
- **S1–S2:** `uv run fastmcp list src/oc_fastmcp/servers/skills_server.py --skills` → `csv-analysis` (SKILL.md, filters.md) and `csv-datasets` (SKILL.md, schemas.json; rebuilt per request).
- **S3:** the gateway lists 13 tools, 7 resources, 2 templates, 1 prompt and 2 skills. `csv_count dataset=people` → `200` via the gateway and directly. It launches from `docs/plans` with `python -m` (`oc-gateway` added to `.mcp.json`).
- **S4:** `read_skills.py` lists and reads with the extension (2026-07-28) and without it (`_manifest`). `--install` writes verified folders to a scratch dir.
- **S5:** stdio proxy inventories match the direct server. Progress passes; **logs don't**. `skills=True` is needed for `skills/list`. Elicitation: modern mode → "unavailable on 2026-07-28"; legacy → "no back-channel" (works directly over stdio and through an in-process proxy). After `die`, the call fails `Connection closed` and the next call gets a new upstream pid.
- **S6 + 04-6:** remote docs under `docs_*` (16 tools, ~0.8 s first listing, ~0.65 s per search). The curated variant renames to `docs_search` / `docs_read` and hides `submit_feedback`.
- **S7:** `uv run fastmcp list --command "uv run fastmcp run https://gofastmcp.com/mcp"` → 3 tools in ~6 s.
- **S8:** `ClientGroup.from_config` over 3 stdio servers routes 13 tools. `list_skills()` → `{}`, because `from_config` can't declare client extensions; `read_skill("skills", uri)` works.
- **S9:** `republish_local.py --check` serves 3 skills from two roots. `csv_with_skill.py --check` → 13 tools including `list_resources` / `read_resource`, which return the SKILL.md.
- **S10 (Claude Code, resumed session):** `oc-gateway` connected (13 tools). `ListMcpResourcesTool` lists all 7 static resources (no templates; a known templated URI still reads). `ReadMcpResourceTool` reads the skills, including the live dynamic one. `@oc-gateway:skill://csv-analysis/SKILL.md` attaches the file. With the skill in context, "profile people" went straight to `csv_profile_dataset`. **But MCP-served skills are not Claude Code skills:** `/skills` reported "No changes". The server `instructions` do reach the model, so they are the way to point it at a skill. Results are in `host_support.md` notes 2 and 8–10 and in `skills_over_mcp.md`.
- **Deviations from the plan:**
  - The ClientGroup lab uses `from_config` (stdio), which surfaced the extension gotcha. The tests use hand-built in-process clients with the extension.
  - New gotchas not in the plan: the CLI drops env vars (so `OC_FASTMCP_GATEWAY_REMOTE=1 fastmcp list file.py` silently shows no remote tools), and a `:` in a positional source needs `--command`.
  - The stdio-proxy elicitation failure in legacy mode wasn't predicted (the in-process probe passed).
