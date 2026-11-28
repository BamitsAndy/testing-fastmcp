# Stage 08 plan: Human-in-the-loop lab

Primer: [stage_08_human_in_the_loop.md](stage_08_human_in_the_loop.md) · Planned 2026-11-28

## Context
Every tool so far has been read-only. Stage 08 adds tools that **ask the user before or during a call**: "delete these 12 rows?", "which column?", "fill in this new row". It compares two ways of asking:
- **Protocol elicitation**: `ctx.elicit`, or the modern-era guard pattern.
- **UI app providers**: `Approval`, `Choice` and `FormInput`.

It also adds a generic "allow this tool call?" middleware, which is the seed for Stage 11's decision-model gate. Everything is tested offline with scripted client handlers, and the host behaviour (FastMCP Client, `fastmcp call`, proxies, Claude Code) goes into the host matrix.

**User decisions (2026-11-28):**
- The guarded write tools stay **in the lab**. Core `csv_server` stays read-only. The writes refuse the repo `data/` folder, because `test_sample_data` checks it matches the generator. They need `OC_FASTMCP_DATA_DIR` pointing at a scratch copy.
- **No elicitation available means refuse plus a dry run.** The tool changes nothing and returns a preview, e.g. "would delete 12 of 200 rows; this client can't confirm".
- **The user will do a ~5-minute interactive Claude Code check.** It follows a script in this plan. Before that, I run a headless `claude -p` check.

## Findings from the 4.2.6 source (2026-11-28)
- **Two protocol eras, and they don't mix:**
  - **Handshake era (≤ 2025-11-25):** `ctx.elicit(message, response_type, *, response_title, response_description)` sends a request over the back-channel and blocks.
  - **2026-07-28 era:** `ctx.elicit` raises `ToolError("elicitation via server-initiated requests is unavailable on 2026-07-28 connections.")` (`server/context.py:69,1128`). The tool must **return** an `mcp.types.InputRequiredResult(result_type="input_required", input_requests={key: ElicitRequest(...)}, request_state=...)`. It then runs again from the top and reads `ctx.input_responses[key]` (an `ElicitResult`) and `ctx.request_state`. The framework seals and unseals `request_state`.
  - `Client(mode="auto")` (the default) negotiates the modern era against FastMCP. `mode="legacy"` forces the handshake. Stage 04 already pinned "ctx.elicit needs legacy" (host matrix note 7).
  - Returning an `InputRequiredResult` on a handshake connection raises an era error. A dual-era tool branches on `ctx.request_context.protocol_version`.
  - The client drives guard rounds automatically (`_drive_input_required`, `input_required_max_rounds=10`) through the same `elicitation_handler`.
- **`ctx.elicit` overloads (`context.py:997–1056`):** `type[T]` (scalar, Literal, Enum, dataclass, TypedDict or BaseModel; a scalar is wrapped as `{"value": ...}`), `list[str]` (single choice), `dict[str, {"title"}]` (titled choice), `list[list[str]]` (multi-select) and `list[dict]` (titled multi-select). They return `AcceptedElicitation[T] | DeclinedElicitation | CancelledElicitation`. `response_type` is required: use `bool` for a confirmation. `response_title` with a model raises `TypeError`. Schemas are built by `fastmcp.server.elicitation.parse_elicit_response_type`, and answers are decoded by `handle_elicit_accept`. The guard path reuses both.
- **Client handler (`client/elicitation.py`):**
  - Signature: `handler(message, response_type, params, context)`. `response_type` is a dataclass built from the schema, or `None` for an empty schema or URL mode.
  - Returning plain data means accept. Return `ElicitResult(action="decline"|"cancel")` to say no.
  - A scalar is auto-wrapped. `None`-valued optional fields are dropped. Accepted content is **validated against the schema with jsonschema**.
  - Handler exceptions become `ErrorData`.
- **`fastmcp call` has a terminal handler** (`cli/client.py:199`). It prompts per field, and you type `decline` or `cancel` to refuse. Over stdio it doesn't forward `OC_FASTMCP_*`, so the lab writes would correctly refuse `data/`. Use HTTP. `fastmcp run --reload` over HTTP is stateless and has **no elicitation** (`cli/run.py:433`).
- **Proxies (`server/providers/proxy.py`):** `default_proxy_elicitation_handler` forwards push-elicitation. `_mirror_front_era_mode` makes the backend speak the front's era, so in principle a modern front leads to modern guard rounds at the backend. This is untested, and it's the Stage 04 → 08 backlog item.
- **App providers (`fastmcp/apps/`):**
  - `Approval(name, *, title, approve_text, reject_text, approve_variant, reject_variant)` → UI tool `request_approval(summary, details, ...)`. Its buttons do `SendMessage('"<summary>" — I selected: Approve')` plus `SetState("decided")`. **Advisory only:** the server never learns the decision, and the model has to wait and then call the action.
  - `Choice(name, *, title, variant)` → `choose(prompt, options: list[str], title)`. Same `SendMessage` pattern.
  - `FormInput(model, *, name, title, submit_text, tool_name, on_submit, send_message)` → UI tool `collect_<model>` (`Form.from_model`, with `default=` prefill) plus app-only backend `submit_form(data)`. The backend validates the model and calls **`on_submit(validated) -> str` server-side**, so it can enforce. Backend names are hashed (`__<hash>_submit_form`), so several FormInputs don't collide.
  - The dev-apps bridge swallows `ui/message` (`bridge.onmessage = async () => ({})`), so a click on an `Approval`/`Choice` button shows only in the message log.
- **Middleware:** `on_call_tool(context, call_next)`. It may return `InputRequiredToolResult(InputRequiredResult(...))` to ask (`tools/base.py:297`), and each guard round runs the full chain.
- **csvtools:** the cache is keyed on mtime. `_load` skips blank lines, so row order = the non-empty data lines. Types are `int|float|bool|date|str`.

## Decisions
| Question | Decision | Why |
|---|---|---|
| Era support | One dual-era helper, `hil_ask.ask(ctx, key, message, response_type, *, state=None) -> Answer \| InputRequiredResult`. **Modern:** return the guard ask, or decode `ctx.input_responses[key]` with `handle_elicit_accept`. **Legacy:** `await ctx.elicit(...)`. `Answer(action: accept/decline/cancel/unsupported, data, state)`. | Claude Code probably uses the handshake era, while `Client`/`fastmcp call` use the modern one. One tool body works in both. |
| No elicitation | `unsupported` when the client declared no elicitation capability (check in both eras, probe P1), or the elicit call errors. The guarded tool returns a dry run and changes nothing. | User decision: fail closed. |
| Stale confirmation | The confirmation carries a fingerprint, sha256 of the file bytes plus the normalised `where`. It travels in `request_state` (sealed) for modern, and is re-checked after the answer in legacy. If the file changed, nothing is written and the tool says so. | The modern era re-runs the tool, and the file may change while the user thinks. |
| Write safety | `hil_write` refuses when `data_dir()` resolves to `<repo>/data` (`CsvToolsError` → `ToolError`). `hil_seed.py [--reset]` copies `data/*.csv` to `.cache/hil_data/`. Writes go to a temp file, then `os.replace`, then `csvtools._cache.pop(path)`. Untouched lines stay byte-identical (raw csv rewrite, LF). | Protects the generator-checked datasets. Atomic. |
| Row matching | `hil_write` uses `csvtools._load` and `_filter` (by row identity) to get the indexes to drop. Both are private, isolated in one function and covered by tests. | Keeps core unchanged (lab decision). Backlog: promote to a public helper if writes ever move to core. |
| New-row model | `row_model(dataset) -> type[BaseModel]` via `pydantic.create_model` from `describe()`: int/float/bool/`datetime.date`/str. Columns with nulls are optional. The first column, if it's int and unique, is auto-numbered and left out (people → `id`, sales → `order_id`). `FormInput` needs a static class, so it uses a hand-written `NewPerson`, and a test pins its fields to `row_model("people")`. | Generic for exp 3, static where the provider needs one. |
| Approval semantics | Two variants, compared in the findings note: (a) **stock `Approval`**, advisory, as the primer asks; (b) a small **enforced card**, `FastMCPApp("guarded-delete")`. In (b), `review_delete(dataset, where)` shows the count and sample rows. Approve → `CallTool(confirm_delete, {"token": ...})`, an app-only backend that deletes. The token is single use, expires in 10 minutes and is bound to the fingerprint. | Stock Approval can't gate a server action. The comparison is the point of the stage. |
| Gate scope | `hil_gate.ConfirmGate(Middleware)`. `match(tool)` defaults to "not `readOnlyHint`", and it skips tools tagged `self-guarded`. `decide` is a pluggable async hook (default: ask the human through `hil_ask` with key `__gate`). Stage 11 plugs in a model there. | Generic, and avoids double prompts with the self-guarded write tools. Gate × guard-tool composition on the modern era is probed (P3) and documented. |
| Lab module names | All prefixed `hil_`, because every lab dir sits on one `sys.path` in tests. | Avoids clashes with `host_check` and similar. |

## Deliverables
**Lab `experiments/08_hil/`** (README lists every run command):
- `hil_seed.py`: copy `data/*.csv` → `.cache/hil_data/` (`--reset` overwrites).
- `hil_write.py`: plain Python. `preview_delete(dataset, where) -> (matched, total, sample)`, `delete_rows(dataset, where) -> int`, `append_row(dataset, row) -> Row` (validated by `row_model`, auto id), `fingerprint(dataset, where)`, `row_model(dataset)`, and the `data/` guard.
- `hil_ask.py`: `Answer`, `ask(...)`, `client_can_elicit(ctx)` and `is_modern(ctx)`.
- `hil_server.py` (experiments 1–3, plus the probe). Tools: `list_datasets`, `count` (re-registered from csvtools), and:
  1. `delete_rows(dataset, where)` (`destructiveHint`, tag `self-guarded`). It asks `bool` with "Delete N of M rows from <ds> where …? e.g. <3 names>" and `response_title="Delete these rows?"`. Accept + True deletes. Accept + False, decline and cancel each give a distinct "nothing deleted (…)". `unsupported` gives the dry run. 0 matches returns without asking. Returns a `WriteResult` TypedDict (`action`, `matched`, `changed`, `dataset`, `note`).
  2. `search_by_name(dataset, query, column=None, mode, limit)`. If `column` is missing, it elicits a titled choice of the text columns (`dict[str, {"title"}]`). Decline → use `name` if it exists. Cancel → ToolError "cancelled". Unsupported → `name` default, or a ToolError listing the columns.
  3. `append_row(dataset, row: dict | None = None)`. If `row` is None, it elicits `row_model(dataset)` (the form counts as consent). If `row` is given, it validates, then asks for a `bool` confirmation showing the row. Same outcomes as `delete_rows`.
  - `hil_probe()`: reports the protocol version, client name and version, whether the client declared elicitation (form/url), and which path `ask` would take.
- `hil_apps.py` (experiment 4): `FastMCP("hil-apps", providers=[Approval(title="Delete rows?", approve_variant="destructive"), Choice(title="Pick a dataset"), FormInput(NewPerson, title="New person", on_submit=_append_person), guarded_delete_app])`, plus `delete_rows` (the unconfirmed write, which the stock Approval sits in front of) and `list_datasets`. All writes still go through the `hil_write` guard.
- `hil_gate.py` (experiment 7): `ConfirmGate`, plus `gated = FastMCP("gated")`, which mounts core `csv_server` (read-only, so it passes) and `hello` (gated) with the middleware. Message: `Allow hello_add(a=2, b=3)?`. Decline, cancel or unsupported → `ToolError("call not allowed: …")`, and the tool doesn't run.
- `hil_scripted.py` (experiment 5): `ScriptedHandler(*answers)`. Each answer is data, an `ElicitResult` or a callable. It records `(message, requested_schema)` per call, can run a side effect (used to change the file mid-confirmation), and fails if it's called more often than scripted.
- `hil_client.py`: a demo runner. For `mode in (legacy, auto)`, it runs accept, decline, cancel and no-handler scenarios against a temp copy, and prints each outcome and the resulting row counts.
- `claude_hil.json`: a one-server MCP config (`uv run python experiments/08_hil/hil_server.py` with `env: {OC_FASTMCP_DATA_DIR: ".cache/hil_data"}`; check the cwd behaviour, host note 1). Plus `claude_hil_apps.json` for the apps server.
- Throwaway probes P1–P7 as `probe_*.py` (kept, referenced from the findings note).

**Tests** `tests/experiments/test_hil.py`. Add `08_hil` to `LAB_DIRS` in `tests/experiments/conftest.py`. Fixture `hil_data`: copy `data/people.csv` and `data/sales.csv` into `tmp_path` and monkeypatch `OC_FASTMCP_DATA_DIR`. Most tests are parametrised over `mode ∈ {"legacy", "auto"}`:
- **Acceptance:** accept → the rows are gone (`csvtools.count` with `where` = 0, total drops by N). Decline, cancel and accept-False → the file is **byte-identical**.
- No handler → dry run, file unchanged, `action == "unsupported"`. 0 matches → the handler is never called.
- Stale: the handler's side effect appends a row → "data changed", file holds only the side-effect row.
- The handler sees the count in the message and a boolean `value` schema with the custom title.
- Writes with `OC_FASTMCP_DATA_DIR` unset → `ToolError`, and `data/` is unchanged (its sha is checked before and after).
- Exp 2: the enum lists only str columns. Decline falls back to `name`. Cancel → ToolError.
- Exp 3: the `row_model` schema per dataset (auto id left out, date format, optional fields). A form accept appends a row with the next id. Invalid content is rejected by client-side validation, and the file is unchanged.
- Exp 4: each UI tool has `meta.ui.resourceUri` and passes `_has_ui_resource`/`_model_from_schema` (reuse the Stage 07 pattern; move `find_nodes` to a shared `tests/prefab_utils.py`). `request_approval` → two Buttons whose `SendMessage` texts contain the summary. `choose` → one button per option. `collect_newperson` → Form fields == `NewPerson` fields. The `submit_form` backend (found by its `_submit_form` suffix) appends to the temp copy, and bad data → error with the file unchanged. Enforced card: `confirm_delete(token)` deletes; reuse → error; unknown → error; file changed after review → refused. `NewPerson` fields == `row_model("people")`.
- Exp 6 (pinned outcomes, like Stage 04): a guard tool through a **mount**, an in-process **`create_proxy(FastMCP)`** and a **stdio-backed proxy** in `auto` mode. Each outcome is pinned as found.
- Exp 7: the gate prompts for `hello_add` and passes `csv_count` with no prompt (handler call count 0). Decline → ToolError and the tool body isn't run (a counter). Accept → result. No handler → refused. `self-guarded` tools are prompted once, not twice.

**Docs:**
- `docs/reference/hil.md`: the era split, `ask` design, outcome semantics (decline vs cancel vs unsupported), stale-check, the probe results P1–P7, elicitation vs apps comparison table (enforced? needs rendering host? what the model sees?), gate design + Stage 11 hook, host results, screenshots.
- `docs/reference/host_support.md`: rows **"Elicitation (`ctx.elicit`, handshake era)"**, **"Elicitation (guard pattern, 2026-07-28)"**, **"Approval app"**, **"Choice/FormInput app"** and **"Confirm-gate middleware"**. Update the "Elicitation through a proxy" row and note 7.
- `README.md` index entry, `CLAUDE.md` (phase line 08 done → 09 next, lab run commands, the `.cache/hil_data` scratch rule), primer status → done. Backlog: resolve the Stage 04 → 08 item, and add any new items (e.g. a public `csvtools` matching helper, opencode elicitation → 09).

## Steps
0. Copy this plan to `docs/plans/phase2/stage_08_human_in_the_loop_plan.md`.
1. **Probes** (`experiments/08_hil/probe_*.py`), with the results written into the findings section of `hil.md` before any building:
   - P1: era and `client_capabilities.elicitation` for `Client(mcp)` with and without a handler, in each mode.
   - P2: a tool annotated `-> WriteResult | InputRequiredResult`. Is the output schema OK, and is `structured_content` right on the final round?
   - P3: middleware returning `InputRequiredToolResult`. Do `input_responses` accumulate across rounds, and how do the gate and a guard tool share `request_state`?
   - P4: reusing `parse_elicit_response_type`/`handle_elicit_accept` on the guard path; a `date` field and optional fields in the schema.
   - P5: looking up the `Tool` (tags and annotations) inside middleware, also through a mount.
   - P6: a guard result across a mount, an in-process proxy and a stdio proxy.
   - P7: a modern client with no handler receiving an `InputRequiredResult`.
   Adjust the decisions above if a probe contradicts them.
2. **`hil_seed`, `hil_write`, `hil_ask`, `hil_scripted`** with their unit tests (writer guard, byte-identical rewrite, fingerprint).
3. **`hil_server` exp 1–3 + `hil_probe`** with the both-mode handler tests. Run `hil_client.py`.
4. **`hil_apps` (exp 4).** Tests, then `uv run python experiments/08_hil/hil_seed.py --reset` and `OC_FASTMCP_DATA_DIR=.cache/hil_data uv run fastmcp dev apps experiments/08_hil/hil_apps.py --no-reload`. Screenshots with `experiments/07_apps/screenshot/devshot.sh` → `docs/reference/images/hil/`: the Approval card in front of the delete (**acceptance check**), Choice, the NewPerson form, and the enforced card before and after the Approve click. Confirm the row count dropped in `.cache/hil_data`.
5. **`hil_gate` (exp 7)** with tests.
6. **Hosts (exp 6):**
   - CLI over HTTP (modern era): `OC_FASTMCP_DATA_DIR=.cache/hil_data uv run fastmcp run experiments/08_hil/hil_server.py --transport http --port 8765`, then `uv run fastmcp call http://127.0.0.1:8765/mcp delete_rows dataset=people 'where=[...]' --auth none`. Try piping the answer on stdin. If that fails, give the user a `!` command.
   - Proxy outcomes from the P6 tests.
   - Claude Code headless: `claude -p --permission-mode default --strict-mcp-config --mcp-config experiments/08_hil/claude_hil.json "call hil_probe, then delete people rows where department = Finance"`. Record the era, the capability and what happens without a person. Do the same for `claude_hil_apps.json` (what `request_approval` returns).
   - **Interactive script for the user**: run `hil_seed --reset`, then start `claude --strict-mcp-config --mcp-config experiments/08_hil/claude_hil.json` and:
     (1) "call hil_probe";
     (2) "delete people rows where department is Finance" → accept;
     (3) repeat with Sales → decline;
     (4) repeat with HR → cancel (Esc);
     (5) "append a row to people" (no values) → fill the form;
     (6) "search people for 'an'" without a column → pick one.
     Report what each prompt looked like. I then check `.cache/hil_data` counts.
   - opencode stays "untested (09)".
7. **Docs, matrix, backlog, CLAUDE.md**, then the full DoD.

## Verification (DoD)
- `uv run pytest` passes (including `test_sample_data`: `data/` untouched). `uv run ruff check .` is clean.
- `uv run python experiments/08_hil/hil_client.py` prints the expected outcomes for both eras.
- `uv run fastmcp list experiments/08_hil/hil_apps.py` lists `request_approval`, `choose`, `collect_newperson` and `review_delete`. The dev-apps screenshots exist (acceptance check).
- Host rows are filled in from the CLI, headless and interactive Claude Code runs.
- No auto-commit. End with a pending-commit reminder, and commit on `master` when asked.

## Out of scope
LLM-based approval (Stage 11; only the `decide` hook is defined). Auth-based authorization. Elicitation inside background tasks (Stage 11). URL-mode elicitation. `FileUpload`. opencode (Stage 09). Moving the writes into core `csv_server`.

## Results (2026-11-28)
Built as planned. Details, probe results and screenshots are in [docs/reference/hil.md](../../reference/hil.md).

- **Tests:** `tests/experiments/test_hil.py`, 76 tests, handler-driven in both eras (`legacy` / `auto`) on temp copies of the data. Acceptance: accept deletes the rows, and decline / cancel / answer-no leave the file byte-identical. Full suite 297 passed, ruff clean.
- **Dev apps (acceptance check):** the Approval card renders in front of the delete (`images/hil/approval.png`). Its click only sends `ui/message`. The enforced `review_delete` card deleted 28 rows from the scratch copy, and the NewPerson form appended row 201.
- **Probes:** answers don't carry over between rounds (P3, hence the `self-guarded` tag). The guard pattern crosses a stdio-backed proxy, but push elicitation doesn't (P6, resolves the Stage 04 backlog item).
- **Hosts:** `fastmcp call` answers prompts on the terminal, and stdin can be piped. Headless Claude Code 2.1.328 negotiates **2026-07-28**, declares form + URL elicitation and answers every prompt with **cancel**. It doesn't render the cards, and the model gets their JSON.
- **Changes from the plan:**
  - Claude Code uses the modern era, not the handshake one the plan guessed. `ask()` covers both anyway.
  - **Stock `FormInput` is broken in 4.2.6** (gotcha D: it submits `{}`), so `hil_apps.py` uses its own form app (`collect_newperson` → `add_person`). A test pins the stock bug. `submit_form` isn't hashed (the plan said it was).
  - `get_tool` returns `None` for unknown names, so the gate needs no `try`.
  - `find_nodes` wasn't moved into a shared module. The two existing helpers have different signatures, so `test_hil.py` has its own small `nodes()`.
- **Pending:** the user's interactive Claude Code check (script in hil.md). Its rows in `host_support.md` say "pending".
