# Stage 04: Composition and proxy

**Type:** lab · **Depends on:** 02 · **Status:** done 2026-11-28 (combined with 06). Plan + results: [stage_04_06_composition_skills_plan.md](stage_04_06_composition_skills_plan.md). The gateway became core (`src/oc_fastmcp/servers/gateway.py`), so the acceptance check is `uv run fastmcp list src/oc_fastmcp/servers/gateway.py`.

## Goal
Learn the ways FastMCP combines servers, and when to use each one:
- in-process **mount** with namespaces
- **proxy** to another server (stdio subprocess or remote HTTP)
- CLI-level proxying
- client-side **ClientGroup**

## What's known
- `FastMCP.mount(...)` (`server/server.py:2634`) and `add_provider(provider, namespace=...)`. The `Namespace` transform is in `fastmcp.server.transforms`.
- `create_proxy(...)` is exported from `fastmcp.server` (`server/server.py:2839`). Also `FastMCPProxy` and `ProxyProvider` (`fastmcp.server.providers`).
- `fastmcp run <url>` can proxy a remote server as a local stdio server.
- `ClientGroup` (`fastmcp.ClientGroup`, `client/group.py`): several clients on separate connections, with namespaced routing.
- `fastmcp-remote` bridges remote servers into stdio-only hosts. This could matter for opencode.
- Docs:
  - https://gofastmcp.com/docs/servers/composition.md
  - https://gofastmcp.com/docs/servers/providers/proxy.md
  - https://gofastmcp.com/docs/servers/transforms/namespace.md
  - https://gofastmcp.com/docs/clients/client-groups.md
  - https://gofastmcp.com/docs/clients/fastmcp-remote.md
  - https://gofastmcp.com/docs/cli/running.md

## Experiments
1. **Gateway server:** mount `hello` + `csv_server` under namespaces `hello_` / `csv_`, and check the tool names and calls.
2. **Proxy a stdio server:** `create_proxy` to `uv run fastmcp run src/oc_fastmcp/servers/csv_server.py`. Check what's forwarded: tools, resources, prompts, logging, progress.
3. **Proxy a remote server:** `create_proxy("https://gofastmcp.com/mcp")`, then mount it beside the local servers to get one "dev gateway" (local CSV + remote docs).
4. **CLI proxy:** `uv run fastmcp run https://gofastmcp.com/mcp` and list it over stdio.
5. **ClientGroup:** one client, routing to hello and csv on separate connections.
6. Optional: proxy + Tool Transformation, i.e. rename or hide upstream tools at the gateway. This leads into 05.

## Open questions for the deep session
- Mount versus proxy semantics: lifespans, error propagation, latency, what happens when an upstream dies.
- Do elicitation, sampling and progress pass through a proxy? (This matters for 08.)
- Should a dev-gateway server be promoted to core (`servers/gateway.py`) for opencode in 09?

## Candidate deliverables
- `experiments/04_proxy/*.py`
- `docs/reference/composition_proxy.md` (findings, plus a decision table: mount vs proxy vs ClientGroup)
- Host matrix rows: "proxied server", "remote proxy".

## Acceptance checks
- `uv run fastmcp list experiments/04_proxy/gateway.py` shows the namespaced tools from all upstreams.
- Calls through the gateway return the same `result.data` as direct calls. Offline tests cover the local upstreams only.

## Out of scope
Auth on proxies. Production gateway concerns.

## Kickoff prompt
Can be combined with Stage 06. See "Combined session: 04 + 06" in [skeleton.md](skeleton.md).

> Plan Stage 04 (composition & proxy lab) from `docs/plans/phase2/stage_04_composition_proxy.md`. Check the `mount`, `create_proxy` and `ClientGroup` signatures in the installed 4.2.6 source, then plan experiments 1–5, with offline tests where possible and a findings note. Save the plan as `docs/plans/phase2/stage_04_composition_proxy_plan.md`.
