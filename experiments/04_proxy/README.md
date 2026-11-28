# Stage 04 lab: composition and proxy

Findings: [docs/reference/composition_proxy.md](../../docs/reference/composition_proxy.md). The shared
gateway is core: `src/oc_fastmcp/servers/gateway.py`.

| Script | Run | Shows |
|---|---|---|
| `stdio_proxy.py` | `uv run python experiments/04_proxy/stdio_proxy.py` | What passes through a stdio proxy: csv_server, the skills server (`skills=True`), elicitation by protocol mode, an upstream crash |
| `upstream_lab.py` | spawned by `stdio_proxy.py` | Tools `ping`, `ask` (progress + elicitation), `die` |
| `dev_gateway.py` | `uv run python experiments/04_proxy/dev_gateway.py` (network) | Local servers + remote FastMCP docs, timed; the curated rename/hide variant (04-6) |
| `client_group.py` | `uv run python experiments/04_proxy/client_group.py` | One `ClientGroup` over three stdio servers |

CLI proxy (S7): `uv run fastmcp list --command "uv run fastmcp run https://gofastmcp.com/mcp"`.
