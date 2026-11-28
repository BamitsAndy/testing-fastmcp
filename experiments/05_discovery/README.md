# Stage 05 lab: discovery at scale

Findings: [docs/reference/discovery.md](../../docs/reference/discovery.md). The discovery switch is core:
`build_gateway(discovery=...)` / `OC_FASTMCP_GATEWAY_DISCOVERY` in `src/oc_fastmcp/servers/gateway.py`.

| File | Run | Shows |
|---|---|---|
| `discovery_catalog.py` | (imported) | `build_catalog()` (84 tools) and `build_mode(mode)` |
| `plain_server.py`, `bm25_server.py`, `regex_server.py`, `code_mode_server.py` | `uv run fastmcp list experiments/05_discovery/<file>` | The catalog under each mode |
| `benchmark.py` | `uv run python experiments/05_discovery/benchmark.py [--json]` | Round trips and context size for 5 scripted tasks per mode |
| `code_mode_demo.py` | `uv run python experiments/05_discovery/code_mode_demo.py` | One chained `execute` (experiment 3); sandbox limits (experiment 4) |
| `visibility_server.py` | `uv run python experiments/05_discovery/visibility_server.py --check` | Write tools hidden by tag, unlocked per session (experiment 5) |

Tests: `tests/experiments/test_discovery.py` (the conftest there puts this folder on `sys.path`).
