# Serving the servers over HTTP (`oc-serve`)

Code: `src/oc_fastmcp/scripts/serve.py`, registry `serve.toml`, wrappers `serve.ps1` / `serve.sh`,
tests `tests/test_serve.py`.

## Why
`oc-serve` starts servers over **HTTP** ahead of time, so the harness doesn't launch a stdio copy
of each one. One running process can serve Claude Code and opencode together, start-up cost is
paid once, and each server's env (`OC_FASTMCP_*`) lives in one registry. Since 2026-11-29 the
project `.mcp.json` points at these HTTP servers (`fastmcp-docs-local`, `oc-gateway`,
`oc-gateway-code`, `oc-csv-dashboard`), so **run `uv run oc-serve up` before starting Claude
Code**, or those entries fail to connect. The old stdio commands are in git history (b61d887).

## Commands
```sh
uv run oc-serve up                 # servers with default = true (all but skills)
uv run oc-serve up --all           # every registry entry; or name them: up gateway-code skills
uv run oc-serve status             # NAME PORT PID STATE URL   (--json for scripts)
uv run oc-serve logs gateway -f    # .cache/run/gateway.log (-n N lines)
uv run oc-serve down               # stops everything that is running (or name them)
uv run oc-serve fg hello csv       # foreground, [name]-prefixed logs, Ctrl-C stops all
uv run oc-serve config claude      # HTTP entries for Claude Code   (names to limit, --prefix)
uv run oc-serve config opencode    # `remote` entries for opencode
```
From any folder: `.\serve.ps1 status` (PowerShell; works under the default RemoteSigned policy) or
`./serve.sh status` (Linux / macOS / Git Bash). Both run `uv run --project <repo> oc-serve ...` and
leave the caller's cwd alone.

States: `up` (process alive, MCP connect works), `starting` (alive, not answering yet), `dead`
(state file but no process: `down NAME` clears it), `stopped`, `external` (something answers on the
port but `oc-serve` didn't start it). `up` refuses a port that is already taken.

## Registry (`serve.toml`)
| Name | Port | Target | Default | Env |
|---|---|---|---|---|
| hello | 8765 | `oc_fastmcp.servers.hello` | yes | |
| csv | 8766 | `oc_fastmcp.servers.csv_server` | yes | `OC_FASTMCP_DATA_DIR=data` |
| docs-local | 8767 | `oc_fastmcp.servers.docs_local` | yes | |
| gateway | 8768 | `oc_fastmcp.servers.gateway` | yes | `OC_FASTMCP_DATA_DIR=data` |
| gateway-code | 8769 | `oc_fastmcp.servers.gateway` | yes | `+ OC_FASTMCP_GATEWAY_DISCOVERY=code` |
| csv-dashboard | 8770 | `oc_fastmcp.servers.csv_dashboard` | yes | `OC_FASTMCP_DATA_DIR=data` |
| skills | 8771 | `oc_fastmcp.servers.skills_server` | | |

Keys per `[servers.NAME]`: `target` (`pkg.mod`, `pkg.mod:attr`, or `path/file.py[:attr]`, attr
defaults to `mcp`), `port`, optional `host` / `path` (override `[defaults]`), `default`, `env`.
Relative `env` values for keys ending `_DIR`, `_PATH`, `_FILE` resolve against the registry's folder.
Unknown keys and duplicate ports are errors. To serve a lab server, add an entry such as
`target = "experiments/08_hil/hil_server.py"` (its folder goes on `sys.path`, so sibling imports work).
`--registry` / `OC_FASTMCP_SERVE_REGISTRY` and `--state-dir` / `OC_FASTMCP_SERVE_STATE` override the
defaults (`serve.toml`, `.cache/run/`).

## Using them from a harness
- Claude Code: `uv run oc-serve config claude > .cache/mcp-http.json`, then
  `claude --strict-mcp-config --mcp-config .cache/mcp-http.json`. Or paste the entries into
  `.mcp.json`. Names get the prefix `oc-http-` (`--prefix ""` drops it). The project `.mcp.json`
  already holds the docs-local, gateway, gateway-code and csv-dashboard entries under their old
  names, so tool names such as `mcp__oc-gateway__csv_count` didn't change.
  Verified 2026-11-29: a headless `claude -p --permission-mode default ...` called
  `mcp__oc-http-hello__greet` ("Hello, HTTP!") and `mcp__oc-http-gateway__csv_count` (200).
- opencode: paste the `mcp` block from `config opencode` into `opencode.json(c)`. Entries are
  `{"type": "remote", "url": ..., "enabled": true, "oauth": false}`, the shape of
  `McpRemoteConfig` in `@opencode-ai/sdk` 1.15.13. `oauth: false` stops OAuth auto-detection on these
  unauthenticated local servers. Not yet tried in opencode (Stage 09).
- CLI: `uv run fastmcp list http://127.0.0.1:8768/mcp --auth none`.

## How it works / gotchas
- Each child is `python -m oc_fastmcp.scripts.serve run-one NAME`, which imports the target and calls
  `mcp.run(transport="http", host, port, path, show_banner=False)` with the registry env merged in,
  cwd = repo root. Unlike `fastmcp run`/`list <file.py>`, the env vars reach the server.
- Readiness is "an MCP `Client` can connect", **not** `client.ping()`: on a 2026-07-28 HTTP
  connection fastmcp 4.2.6 answers `ping` with "Method not found".
- Windows: children start with `CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW | CREATE_BREAKAWAY_FROM_JOB`.
  Breakaway matters: `uv run` holds its children in a kill-on-close job, so without it the servers
  die when `oc-serve up` returns. If a job forbids breakaway, it falls back to no breakaway.
- POSIX: `start_new_session=True`.
- Stopping uses psutil: terminate the tree (the venv `python.exe` launcher plus the real interpreter),
  then kill after 5 s. State files store the PID's `create_time`, so a reused PID is never killed.
  `os.kill(pid, 0)` is not used as a liveness check, because on Windows it terminates the process.
- Binding to `0.0.0.0` / `::` works (`host = "0.0.0.0"`), and URLs and checks then use 127.0.0.1. There
  is no auth: keep the default loopback host unless the network is trusted.

## Verified (2026-11-29, Windows 11)
`up --all` (7 servers, about 3 s), `status`, `fastmcp list`/`call` over HTTP (gateway, csv, and
gateway-code in Code Mode), `down --all` (no listeners left on 8765–8771), `serve.ps1` and
`serve.sh` from `C:\`, `fg` stopped by `down`, Claude Code over HTTP (above).
Not verified: Ctrl-C in `fg` (needs a real console) and a real Linux run (WSL Ubuntu has no `uv`).
The POSIX branches are small (`start_new_session`, SIGTERM via psutil) but untested.
