# Composition and proxy (Stage 04 findings, fastmcp 4.2.6)

Plan: [stage_04_06_composition_skills_plan.md](../plans/phase2/stage_04_06_composition_skills_plan.md).
Code: `src/oc_fastmcp/servers/gateway.py`, `experiments/04_proxy/`, `tests/test_gateway.py`, `tests/test_composition.py`.

## What we tried
1. **Gateway (mount):** `servers/gateway.py` mounts `hello` (`hello_*`), `csv_server` (`csv_*`) and the
   skills server (no namespace) in-process.
2. **stdio proxy:** `create_proxy(StdioTransport(sys.executable, ["-m", "oc_fastmcp.servers.csv_server"]))`,
   plus a lab upstream (`upstream_lab.py`) for elicitation and crashes.
3. **Remote proxy:** `create_proxy("https://gofastmcp.com/mcp")` mounted as `docs` (`build_gateway(remote_docs=True)`).
4. **CLI proxy:** `fastmcp run https://gofastmcp.com/mcp` as a stdio server.
5. **ClientGroup:** hello, csv and skills over three stdio connections.
6. **(04-6) Proxy + transformation:** rename and hide remote tools at the gateway.

## What worked (with commands)
- Gateway listing: `uv run fastmcp list src/oc_fastmcp/servers/gateway.py --resources --prompts --skills`
  → 13 tools (`hello_greet`, `hello_add`, `csv_list_datasets` … `csv_compare_groups`), resources
  `csv://csv/datasets` + 6 `skill://` files, templates `csv://csv/{dataset}/schema|sample`, prompt
  `csv_analyse_dataset`, 2 skills.
- Parity: `uv run fastmcp call src/oc_fastmcp/servers/gateway.py csv_count dataset=people` → `200`,
  the same as `... csv_server.py count dataset=people`. `tests/test_gateway.py` checks `result.data` and
  `structured_content` for 5 calls, plus resources, prompts, progress and logs.
- From any cwd: `cd docs/plans && uv run fastmcp list --command "uv run python -m oc_fastmcp.servers.gateway"`
  → 13 tools. This is the form `.mcp.json` uses (`oc-gateway`).
- stdio proxy: `uv run python experiments/04_proxy/stdio_proxy.py`. The direct and proxied
  inventories match (11 tools, 1 resource, 2 templates, 1 prompt), `count` / `describe` give the same
  `result.data`, and template reads, prompts and 8 progress events come through.
- Remote proxy: `uv run python experiments/04_proxy/dev_gateway.py` → 16 tools, the first listing in
  about 0.8 s, `docs_search_fast_mcp('mount namespace')` in about 0.65 s.
- 04-6: `docs.disable(names={"submit_feedback"})` on the proxy, then
  `mount(docs, namespace="docs", tool_names={"search_fast_mcp": "search", "query_docs_filesystem_fast_mcp": "read"})`
  → `docs_search`, `docs_read` (15 tools).
- CLI proxy: `uv run fastmcp list --command "uv run fastmcp run https://gofastmcp.com/mcp"` → 3 tools
  in about 6 s (mostly the uv spawn). `fastmcp call --command "..." search_fast_mcp query="client groups"` works.
- ClientGroup: `uv run python experiments/04_proxy/client_group.py`. 13 routed tools, all members on
  protocol `2026-07-28`, `resolve_tool("csv_count")` → `("csv", "count")`.

## Decision table: mount vs proxy vs ClientGroup
| | `mount(server, namespace)` | `create_proxy(target)` (+ mount) | `ClientGroup({...})` |
|---|---|---|---|
| Where it runs | One process, in-memory | The front server runs the proxy; the upstream is any process or URL | Client-side only, no server |
| What a host sees | One server | One server | Nothing (it's not a server) |
| What's forwarded | Tools, resources, templates, prompts, progress, logs, skills (URIs rewritten) | Tools, resources, templates, prompts, progress. Logs only from an in-process upstream. Skills need `skills=True` | **Tools only** (`<server>_<tool>`); skills via `list_skills` / `read_skill(server, uri)`; the rest via `group.clients[name]` |
| Lifespan | The child's lifespan runs when the parent starts | The upstream manages its own; a new client per request (stdio subprocess kept alive) | Each client connects concurrently on `__aenter__` |
| Upstream fails | n/a (same process) | Default `provider_error_strategy="warn"`: dropped from listings with a WARNING, and its tools become `Unknown tool`. A crash mid-session: that call fails `Connection closed`, the next starts a new process | Per the `resolve_tool` docstring (not tested): one dead member doesn't break calls routed to healthy ones, but a fresh catalog needs all of them |
| Latency | ~0 | in-process ~0; stdio = a subprocess per proxy; remote ~0.5–0.8 s a call | One connection per server |
| Protocol era | Shared | Mirrors the front connection per request (`mode=None`); pin with `mode=` | Each client negotiates its own |
| Use when | Composing your own Python servers | Wrapping a server in another process or on the network, or curating one (rename / hide) | A script or agent that wants several servers without building a gateway |

## What didn't / gotchas
1. **A dead upstream is silent.** A gateway mounting an unreachable proxy lists only its local
   tools and logs a WARNING (`aggregate.py`). Set `gateway.provider_error_strategy = "raise"` to fail instead.
   (`test_dead_upstream_is_dropped_with_a_warning`)
2. **Logs don't cross a proxy to a stdio upstream** (progress does). An in-process mount or proxy forwards them.
   (`test_stdio_proxy_forwards_tools_and_progress_but_not_logs`)
3. **Elicitation:** `ctx.elicit` raises `elicitation via server-initiated requests is unavailable on 2026-07-28 connections`
   on a modern connection, even without a proxy. With `Client(mode="legacy")` it works directly over stdio
   and through an **in-process** proxy, but through a proxy to a **stdio** upstream it fails:
   `Cannot send 'elicitation/create': this transport context has no back-channel for server-initiated requests`.
   That's a key input for Stage 08. (Three tests in `test_composition.py`.)
4. **The CLI drops project env vars.** `OC_FASTMCP_GATEWAY_REMOTE=1 uv run fastmcp list src/.../gateway.py`
   shows no `docs_*` tools: the MCP SDK stdio client passes only `DEFAULT_INHERITED_ENV_VARS` to the
   child. The same goes for `OC_FASTMCP_DATA_DIR`. Use `StdioTransport(env=...)`, an MCP config `env`,
   HTTP, or an in-process script.
5. `fastmcp list "uv run fastmcp run https://..."` fails (`No server named '//gofastmcp.com/mcp'`):
   a positional source is split on `:`. Use `--command "..."`.
6. A namespaced mount is a `_WrappedProvider` (Namespace transform) around a `FastMCPProvider`, so
   `gateway.providers[-1].server` doesn't exist. Use `._inner.server`.
7. Mounting a namespace prefixes resource URIs after the scheme: `csv://datasets` → `csv://csv/datasets`.

## 4.2.6 versus docs differences
- None found for mount, proxy or ClientGroup. The local 4.2.6 pages (`servers/composition`,
  `servers/providers/proxy`, `clients/client-groups`) match the source. The docs don't mention
  gotchas 2–4.

## Host-support rows added
Mounted servers, proxied server (stdio), remote proxy, CLI proxy, ClientGroup, elicitation through a
proxy, env vars reach a stdio server. See [host_support.md](host_support.md).

## Follow-ups (backlog)
- `fastmcp-remote` (`uvx fastmcp-remote <url>`) as the stdio bridge for opencode (09).
- Stage 05: gateway-level visibility and renames over large proxied catalogs (04-6 is the seed).
- Stage 08: the modern-era elicitation pattern (`InputRequiredResult`), and whether it crosses stdio proxies.
- Promote `remote_docs` to a `.mcp.json` entry with `env` once a host needs it.
