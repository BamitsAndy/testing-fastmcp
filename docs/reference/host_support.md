# Host-support matrix

Which FastMCP features work in which host. Every lab adds rows. Started in Stages 04 + 06
(2026-11-28); earlier rows come from Stages 01–03.

✅ works · ⚠️ works with a caveat (see note) · ❌ doesn't work · untested · n/a

| Feature | FastMCP Client (4.2.6) | Claude Code | opencode + LM Studio | Source |
|---|---|---|---|---|
| stdio server via `python -m <module>` | ✅ | ✅ `fastmcp-docs-local` | untested | 01 |
| stdio server via cwd-relative file path | ✅ | ⚠️ [1] | untested | 01 |
| Remote HTTP server | ✅ | ✅ `fastmcp-docs` | untested | 01 |
| Tools with structured output | ✅ | ✅ | untested | 02 |
| Static resources | ✅ | ✅ [2] | untested | 02 |
| Resource templates | ✅ | ⚠️ [8] | untested | 02 |
| Prompts | ✅ | untested | untested | 02 |
| Progress notifications | ✅ | untested | untested | 02 |
| Logging (`ctx.info`) | ⚠️ [3] | untested | untested | 02 |
| Env vars reach a stdio server | ⚠️ [4] | ✅ via `env` in `.mcp.json` (documented, untested) | untested | 04 |
| Mounted servers (namespaced gateway) | ✅ | ✅ `oc-gateway`: 13 tools as `mcp__oc-gateway__csv_*` | untested | 04 |
| Proxied server (stdio upstream) | ⚠️ [5] | — | untested | 04 |
| Remote proxy (`create_proxy(url)` mounted) | ✅ | untested (opt-in, needs network) | untested | 04 |
| CLI proxy (`fastmcp run <url>`) | ✅ | untested | untested | 04 |
| ClientGroup | ✅ [6] | n/a (client-side) | n/a | 04 |
| Server `instructions` | ✅ | ✅ [10] | untested | 06 |
| Elicitation through a proxy | ⚠️ [7] guard pattern ✅ everywhere; push not via a stdio-backed proxy | n/a (Claude Code connects directly) | untested | 04, 08 |
| MCP-served skills (`skills/list`, SEP-2640) | ✅ | ❌ [9] | untested | 06 |
| Skill files as `skill://` resources | ✅ | ✅ [9] | untested | 06 |
| `ResourcesAsTools` (skills for tools-only hosts) | ✅ | not needed (resources work) | untested | 06 |
| Tool Search (BM25 / Regex transforms) | ✅ [11] | untested | untested | 05 |
| Code Mode (server `CodeMode` transform) | ✅ [12] | ✅ [14] `oc-gateway-code` | untested | 05 |
| Code Mode (client `CodeModeClient`) | ✅ | n/a (client-side) | n/a | 05 |
| Visibility by tag (`disable(tags=...)`) | ✅ | untested | untested | 05 |
| Per-session unlock (`ctx.enable_components`) | ⚠️ [13] | untested | untested | 05 |
| Apps (Prefab: `app=True`, `FastMCPApp`) | ✅ [15] structure only | ⚠️ [16] no rendering; model reads the UI JSON | untested (09) | 07 |
| Apps (custom HTML, `ui://` resource) | ✅ [15] | untested (expect as [16]) | untested (09) | 07 |
| App-only tool visibility (`visibility: ["app"]`) | ⚠️ [17] listed and callable | ✅ hidden from the model | untested (09) | 07 |
| Elicitation (`ctx.elicit`, handshake era) | ✅ with `mode="legacy"` | n/a: Claude Code negotiates 2026-07-28 [18] | untested (09) | 08 |
| Elicitation (guard pattern, 2026-07-28) | ✅ [19] | ⚠️ [18] headless answers `cancel`; interactive pending | untested (09) | 08 |
| `fastmcp call` answering elicitation | ✅ [20] terminal prompts | n/a | n/a | 08 |
| Approval app (stock, advisory) | ✅ [21] structure; renders in dev apps | ❌ [22] not rendered; model gets the card JSON | untested (09) | 08 |
| Choice / FormInput apps | ⚠️ [21] Choice ✅; stock FormInput submits no values | ❌ [22] not rendered | untested (09) | 08 |
| Confirm-gate middleware (`ConfirmGate`) | ✅ both eras | ⚠️ [18] gate asks; headless answers `cancel` | untested (09) | 08 |
| Generative UI (`GenerativeUI` provider) | ✅ tools listed; `search_prefab_components` works | untested | untested (09) | 07 |

## Notes
1. Claude Code starts stdio servers from the session's cwd, so `fastmcp run src/...py` fails
   when the session isn't at the repo root (`CONNECTION_CLOSED`). Use `python -m` (commit 0c9b43e).
2. Verified 2026-11-28 (S10): `ListMcpResourcesTool` lists the gateway's 7 static resources (`csv://csv/datasets` + 6 `skill://` files), `ReadMcpResourceTool` reads them, and an `@oc-gateway:skill://csv-analysis/SKILL.md` mention attaches the full file to the prompt.
3. `ctx.info` works but emits `MCPDeprecationWarning` (logging is deprecated by SEP-2577).
   Messages cross an in-process mount and an in-process proxy, but **not** a proxy to a stdio upstream.
4. The MCP SDK's stdio client passes only a few safe variables (`DEFAULT_INHERITED_ENV_VARS`) to
   the child. So `OC_FASTMCP_DATA_DIR=... fastmcp call file.py ...` doesn't reach the server. Pass
   `env=` to `StdioTransport`, use `env` in an MCP config, or run over HTTP.
5. Tools, resources, templates, prompts and progress pass through. Logs don't (note 3). The
   proxy reconnects after the upstream crashes: the call in flight fails with `Connection closed`,
   and the next call starts a new upstream process. Skills discovery needs `skills=True`.
6. Routes tools only (`<server>_<tool>`). For resources and prompts, use `group.clients[name]`.
   `from_config` clients don't declare the Skills extension, so `list_skills()` returns `{}`
   (but `read_skill(server, uri)` works).
7. `ctx.elicit` needs `mode="legacy"`. It fails on 2026-07-28 connections even without a proxy.
   In legacy mode it crosses an in-process proxy (`create_proxy(FastMCP)`), but **not** a proxy to
   a stdio upstream (`no back-channel for server-initiated requests`), whatever the mode.
   **Stage 08:** the 2026-07-28 guard pattern (`InputRequiredResult`) crosses a mount, an
   in-process proxy **and** a stdio-backed proxy. See [hil.md](hil.md) probe P6.
8. Claude Code doesn't list resource templates (`ListMcpResourcesTool` showed only static resources), but `ReadMcpResourceTool` reads a templated URI you already know (`csv://csv/people/schema` worked).
9. Claude Code doesn't surface MCP-served skills as skills: after connecting `oc-gateway`, `/skills` reported "No changes" and `csv-analysis` didn't join the session's skill list. It only sees the skill files as ordinary resources. To make the model use one, point it there (server `instructions`, an `@`-mention), or install the skill locally (`read_skill` + `to_directory`, `experiments/06_skills/read_skills.py --install .claude/skills`).
10. Claude Code shows the server's `instructions` to the model under "MCP Server Instructions". The gateway's text ("read skill://csv-analysis/SKILL.md first") is the effective way to steer the model to an MCP-served skill.
11. Hidden tools stay callable by exact name. The search results are full tool schemas (BM25: ~8 K chars for 5 hits). See [discovery.md](discovery.md).
12. Needs the `fastmcp[code-mode]` extra (pydantic-monty). Experimental in 4.2.6. `call_tool` inside `execute` returns structured content (`{"result": x}` for primitives).
13. Scoped per session only on legacy (2025-11-25) connections. On modern connections without auth it leaks to every client in-memory and raises over HTTP.
14. Verified 2026-11-28: `oc-gateway-code` lists only `search`, `get_schema`, `execute` (`mcp__oc-gateway-code__*`). For the T3 question ("profile people, then the mean salary for names containing 'an'") the model ran `search` → `get_schema` → one `execute` chaining `csv_profile_dataset`, `csv_column_stats` and `csv_count`: 200 rows, mean salary 62,349; 95 matches, mean 59,746.32, the same as plain `oc-gateway`. The model's first script hit the sandbox's generator-expression gotcha ([discovery.md](discovery.md) gotcha 7) and recovered with a loop. With both entries connected and no mention of Code Mode, the model chose the plain `oc-gateway` tools.
15. Rendering verified in the `fastmcp dev apps` browser preview (2026-11-28) for the quickstart, table, chart, dashboard (including a picker → backend `CallTool` round trip) and the custom HTML card (`callServerTool`). Screenshots and details in [apps.md](apps.md). The FastMCP `Client` sees the structure only. Claude Desktop / claude.ai (rendering hosts) are untested; the Desktop check is a stretch goal in the backlog.
16. Verified 2026-11-28 with a headless `claude -p` (Claude Code 2.1.328, only `oc-csv-dashboard` connected): Claude Code doesn't render Apps, and it hands the model the tool's `structuredContent` (the Prefab JSON: 41 K chars for `csv_dashboard`), not the `content` text summary. It identifies as `claude-code` and advertises no extensions, and neither does the dev preview (`fastmcp-dev`), so `ctx.client_supports_extension("io.modelcontextprotocol/ui")` can't tell them apart.
17. `visibility` is metadata. The FastMCP `Client` and `fastmcp list` show app-only tools, and they stay callable directly. Hosts are expected to filter them, and Claude Code does.
18. Verified 2026-11-28 with a headless `claude -p` (Claude Code 2.1.328, one-server config `experiments/08_hil/claude_hil.json`). `hil_probe` reports protocol `2026-07-28`, client `claude-code 2.1.328` and elicitation `{form, url}`, so Claude Code drives the guard pattern. With no person there, every prompt was answered **cancel**: `delete_rows` → `cancelled` (file unchanged), and the gate → `Call to hello_add not allowed: the user cancelled.` The interactive prompt UI is pending the user's check ([hil.md](hil.md)).
19. The client drives the rounds automatically through the same `elicitation_handler`. Answers don't carry over between rounds, so one ask per round, and a gate in front of a tool that also asks loops until the round cap (hence the `self-guarded` tag). Without a handler there's no `elicitation` capability. See [hil.md](hil.md).
20. `fastmcp call` (2026-07-28) prompts per field on the terminal (`decline`/`cancel` refuse), and answers can be piped on stdin. It doesn't list the choices for option fields. Use HTTP so that `OC_FASTMCP_*` reaches the server, and no `--reload` (stateless HTTP has no elicitation).
21. Rendered in `fastmcp dev apps` (screenshots in `images/hil/`). `Approval`/`Choice` clicks send `ui/message` (role user), which the dev preview only logs: the server never learns the decision. Stock `FormInput` passes `on_submit` as a list, so prefab-ui 0.21.1 doesn't fill in the form values and `submit_form` gets `{}` (gotcha D in [hil.md](hil.md)). The lab's own form app and the enforced `review_delete` card work end to end.
22. As with note 16: Claude Code doesn't render the cards, so the user can't click them, and the model gets the Prefab JSON (1.2 K chars for `request_approval`, 3.3 K for `review_delete`, token included). App-only backends (`confirm_delete`, `add_person`) are hidden from the model. Use elicitation in Claude Code.
