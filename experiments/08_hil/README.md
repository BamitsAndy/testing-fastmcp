# Stage 08 lab: Human in the loop

Findings: [docs/reference/hil.md](../../docs/reference/hil.md). Plan:
[stage_08_human_in_the_loop_plan.md](../../docs/plans/phase2/stage_08_human_in_the_loop_plan.md).

**Writes never touch `data/`** (a test checks it matches its generator). Make a scratch copy first and
point the servers at it:

```
uv run python experiments/08_hil/hil_seed.py --reset      # data/*.csv -> .cache/hil_data/
export OC_FASTMCP_DATA_DIR=.cache/hil_data
```

| File | Run | Shows |
|---|---|---|
| `hil_server.py` | `uv run fastmcp run experiments/08_hil/hil_server.py --transport http --port 8765` | Exp 1–3: `delete_rows` (confirm), `search_by_name` without `column` (pick one), `append_row` without `row` (form); `hil_probe` (era + capability) |
| `hil_apps.py` | `uv run fastmcp dev apps experiments/08_hil/hil_apps.py --no-reload` | Exp 4: stock `Approval` / `Choice`, a `NewPerson` form, and the enforced `review_delete` card |
| `hil_gate.py` | `uv run fastmcp list experiments/08_hil/hil_gate.py` | Exp 7: `ConfirmGate` middleware over csv (read-only, passes) + hello (gated) |
| `hil_client.py` | `uv run python experiments/08_hil/hil_client.py` | Exp 5: scripted accept / decline / cancel / no / no-handler in both eras, on a temp copy |
| `hil_ask.py` | (library) | `ask()`: one question on either protocol era (push `ctx.elicit` or the guard pattern) |
| `hil_write.py` | (library) | Guarded CSV writes: `preview_delete`, `delete_rows`, `append_row`, `row_model`, `fingerprint` |
| `hil_scripted.py` | (library) | `ScriptedHandler`: a scripted `elicitation_handler` for tests and demos |
| `hil_seed.py` | `uv run python experiments/08_hil/hil_seed.py [--reset]` | Makes the scratch copy |
| `probe_eras.py`, `probe_gate.py`, `probe_proxy.py` | `uv run python experiments/08_hil/<file>` | Probes P1–P7 (see hil.md) |
| `claude_hil*.json` | `claude --strict-mcp-config --mcp-config experiments/08_hil/claude_hil.json` | One-server MCP configs for Claude Code (start it from the repo root) |

Answer prompts from the CLI: `fastmcp call` asks on the terminal (type a value, `decline` or `cancel`),
and you can pipe the answers in. Over stdio it doesn't pass `OC_FASTMCP_DATA_DIR`, so use HTTP:

```
printf 'true\n' | uv run fastmcp call http://127.0.0.1:8765/mcp delete_rows dataset=people \
  'where=[{"column":"department","op":"eq","value":"Finance"}]' --auth none
```

Screenshots of the apps: `experiments/07_apps/screenshot/devshot.sh experiments/08_hil/hil_apps.py
'{"tool":"review_delete",...}' out.png 12 "click:X,Y"` (images in `docs/reference/images/hil/`).

Tests: `tests/experiments/test_hil.py` (handler-driven, both eras, temp copies of the data).
