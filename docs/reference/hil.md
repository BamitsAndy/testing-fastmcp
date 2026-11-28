# Human in the loop (Stage 08)

How a FastMCP 4.2.6 server asks the user before or during a tool call, and which hosts let it.
Lab: [`experiments/08_hil/`](../../experiments/08_hil/README.md). Tests: `tests/experiments/test_hil.py`
(76 tests, handler-driven, both protocol eras). Verified 2026-11-28.

## Summary
- **Use elicitation for anything that must be enforced.** The server asks, waits for the answer
  and acts only on accept. It works in the FastMCP `Client`, `fastmcp call` and **Claude Code**.
- **There are two protocol eras, and each has its own API.** `ctx.elicit()` only works on
  handshake-era connections (≤ 2025-11-25). On 2026-07-28 connections, the tool *returns* an
  `InputRequiredResult` and runs again with the answer (the guard pattern). The `Client` default
  (`mode="auto"`), `fastmcp call` **and Claude Code 2.1.328** all negotiate 2026-07-28. The lab's
  `hil_ask.ask()` handles both eras.
- **The stock `Approval` and `Choice` apps are advisory.** Their buttons post a chat message
  ("… — I selected: Approve"), the server never sees the decision, and a non-rendering host
  (Claude Code) can't show them at all. **Stock `FormInput` is broken in 4.2.6** (gotcha D).
- **Fail closed.** When the client can't be asked (no capability, or the request fails), the
  write tools change nothing and return a dry run. Headless `claude -p` answers every prompt with
  **cancel**.

## The two eras
| | Handshake (≤ 2025-11-25) | Modern (2026-07-28) |
|---|---|---|
| Server API | `await ctx.elicit(msg, response_type)` blocks | `return InputRequiredResult(input_requests={key: ElicitRequest}, request_state=...)`; the next round reads `ctx.input_responses[key]`, `ctx.request_state` |
| The other API | returning `InputRequiredResult` → era error | `ctx.elicit` → `ToolError("…unavailable on 2026-07-28 connections.")` |
| Client | `Client(mode="legacy", elicitation_handler=h)` | `Client(elicitation_handler=h)`: the round driver calls `h` and retries (max 10 rounds) |
| Who negotiates it | Forced only (`mode="legacy"`) | `Client` default, `fastmcp call`, **Claude Code 2.1.328** |
| Server state between rounds | The call stays open | None. The tool re-runs from the top; `request_state` is sealed by the framework |

### `ask()` (experiments/08_hil/hil_ask.py)
`ask(ctx, key, message, response_type, *, state=None, response_title=None) -> Answer | InputRequiredResult`
- It takes every `ctx.elicit` response type: `bool`, scalars, `Literal`/Enum, `list[str]`,
  titled options `{"value": {"title": ...}}`, multi-select `[[...]]`, a dataclass or a Pydantic
  model. It builds the schema with `fastmcp.server.elicitation.parse_elicit_response_type`, and
  on the modern era decodes the answer with `handle_elicit_accept`, so both eras return the same
  typed `data`.
- `Answer.action` is `accept`, `decline`, `cancel` or **`unsupported`**. `unsupported` means the
  client declared no `elicitation` capability (checked from `ctx.session.client_capabilities`,
  which works in both eras), or the push failed.
- `Answer.state` is the `state` you passed. On the modern era it comes back sealed through
  `request_state`, so **re-check whatever the question was about**. The write tools pass a
  fingerprint (sha256 of the file plus the request) and refuse with `stale` if it changed while
  the user was deciding.
- Use one `ask` per round: the client sends only the latest round's answers (probe P3).

### Outcome semantics (the write tools)
| Answer | `delete_rows` / `append_row` | `search_by_name` (column) |
|---|---|---|
| accept + yes / values | `done` (after the stale check) | uses the chosen column |
| accept + no | `rejected`, nothing changed | n/a |
| decline | `declined`, nothing changed | falls back to `name` |
| cancel | `cancelled`, nothing changed | `ToolError("cancelled")` |
| unsupported | `dry_run`: "Would delete 28 of 200 rows" | falls back to `name` |
| data changed meanwhile | `stale`, nothing changed | n/a |

Decline means "not this", and cancel means "stop the whole thing". The column search shows why
both exist.

## Probe results (P1–P7)
- **P1:** the protocol is `2025-11-25` with `mode="legacy"` and `2026-07-28` with `auto`. The
  capability is `{"form": {}, "url": {}}` with a handler and `None` without one, in both eras.
- **P2:** `-> WriteResult | InputRequiredResult` works. The output schema is just `WriteResult`,
  and the final round's `structured_content` is right.
- **P3:** middleware can ask by returning `InputRequiredToolResult(InputRequiredResult(...))`.
  **Answers don't carry over between rounds**, and the tool also sees the middleware's key. So a
  gate in front of a tool that also asks loops (gate → tool asks → gate asks again → …) until the
  client's round cap (`InputRequiredRoundsExceededError`). Fix: the gate skips tools tagged
  `self-guarded`.
- **P4:** a Pydantic `datetime.date` field becomes `{"type": "string", "format": "date"}`, and
  `X | None = None` becomes a non-required field.
- **P5:** `await ctx.fastmcp.get_tool(name)` inside middleware returns the tool with tags and
  annotations, also under a mount (namespaced name). It returns `None` for an unknown name.
- **P6 (resolves the Stage 04 backlog item):** the guard pattern crosses a mount, an in-process
  proxy **and a proxy to a stdio upstream**. Push `ctx.elicit` crosses everything except the
  stdio-backed proxy ("no back-channel"). Through that proxy, the lab's `delete_rows` dry-runs.
  Pinned in `test_elicitation_through_composition`.
- **P7:** on the modern era, a client without an `elicitation_handler` that receives an
  `InputRequiredResult` raises `MCPError: Elicitation not supported`. It never gets that far in
  the lab, because `ask` checks the capability first.

## Client side (experiment 5)
- `elicitation_handler(message, response_type, params, context)`. Plain data means accept
  (scalars are wrapped as `{"value": ...}`). `ElicitResult(action="decline"|"cancel")` refuses.
  `response_type` is a dataclass built from the schema.
- **The client validates accepted content against the schema** (jsonschema), so bad data never
  reaches the server. The eras differ in what happens next. Legacy: the server's `ctx.elicit`
  raises, and the tool dry-runs. Modern: the client's round driver raises, and round 2 is never
  sent.
- `hil_scripted.ScriptedHandler(*answers)` plays back answers, records `(message, schema)`, can
  run a side effect (used to edit the file mid-question for the stale test) and fails if asked too
  often. `hil_client.py` prints the whole matrix for both eras.
- **`fastmcp call` has a terminal handler.** It prompts per field (`decline`/`cancel` refuse), and
  stdin can be piped (`printf 'true\n' | fastmcp call …`). It doesn't list the choices for
  options (it shows `value (string)`). Over stdio it doesn't pass `OC_FASTMCP_*`, so use HTTP.
  `fastmcp run --reload` over HTTP is stateless and has no elicitation.

## App providers (experiment 4)
Screenshots from `fastmcp dev apps` (headless Chrome, `devshot.sh`), in `images/hil/`:

| App | Enforced? | What a click does | Screenshot |
|---|---|---|---|
| `Approval` (`request_approval`) | **No** | `ui/message` (role user): `"<summary>" — I selected: Delete`. The model must wait, then call `delete_rows` | `approval.png` (**acceptance check**: the card in front of the delete), `approval_clicked.png` |
| `Choice` (`choose`) | No | Same, with the option text | `choice.png` |
| `NewPerson` form (`collect_newperson` → `add_person`) | **Yes** | Calls the app-only `add_person`, which validates and appends | `form.png`, `form_submitted.png` (row 201 appended) |
| `review_delete` (our `guarded-delete` app) | **Yes** | Delete calls the app-only `confirm_delete` with a single-use token (10-minute TTL, bound to the data's fingerprint) | `review_delete.png`, `review_delete_done.png` (200 → 172 rows) |

![Approval card](images/hil/approval.png)
![Review card after Delete](images/hil/review_delete_done.png)

- The dev preview's bridge accepts `ui/message` and only logs it, so an `Approval` click goes
  nowhere there.
- **Gotcha D (upstream bug candidate): stock `FormInput` submits no values.** It passes
  `Form.from_model(..., on_submit=[CallTool("submit_form", ...)])`, a list, and prefab-ui 0.21.1
  only auto-fills `arguments={"data": {field: "{{ field }}"}}` for a *single* `CallTool`
  (`prefab_ui/components/form.py:_maybe_enrich_tool_call`). So `submit_form` gets `{}` and fails
  validation. The failure is silent, because there's no `on_error`. The lab uses its own
  ~30-line form app with a single `CallTool`. `test_stock_form_input_submits_no_values` pins the
  bug, so it fails once upstream fixes it.
- Browser form values arrive as strings (`"50000"`), with the checkbox as `"on"` or left out
  when unchecked. Pydantic coerces them, and the backend fills a missing bool with `False` and
  turns `""` into `None`.
- The enforced card relies on the host hiding app-only tools. The model sees the card's
  `structuredContent`, **including the token**, in hosts that don't render it (Claude Code). A
  host that also listed `confirm_delete` would let the model approve itself.

## Generic gate (experiment 7)
`hil_gate.ConfirmGate(match=needs_gate, decide=ask_human)`:
- `match` defaults to "not `readOnlyHint` and not tagged `self-guarded`". So the CSV tools pass,
  and the un-annotated `hello_*` tools are asked: `Allow hello_add(a=2, b=3)?`
- A denied call raises `ToolError("Call to X not allowed: <reason>.")`, and the tool never runs.
- The approval is bound to a digest of the name and arguments, carried in the sealed state.
- **`decide` is the Stage 11 seam:** an async `(ctx, name, arguments, tool) -> Verdict |
  InputRequiredResult`. `test_custom_decide_hook_is_the_stage_11_seam` plugs in a static policy.

## Hosts (experiment 6)
| Host | Era | Elicitation | Notes |
|---|---|---|---|
| FastMCP `Client` (4.2.6) | auto → 2026-07-28 (or `legacy`) | ✅ both eras, with a handler | No handler → no capability → dry run |
| `fastmcp call` (CLI) | 2026-07-28 | ✅ terminal prompts, stdin can be piped | Doesn't list option choices. HTTP only for env vars |
| Proxies | follow the front | ✅ guard pattern everywhere; push not through a stdio-backed proxy | P6 |
| Claude Code 2.1.328, headless `claude -p` | **2026-07-28** | declares `form` + `url`; **every prompt answered `cancel`** | `delete_rows` → `cancelled`, gate → "not allowed: the user cancelled". File unchanged |
| Claude Code 2.1.328, interactive | | *pending the user's check (script below)* | |
| Claude Code + apps | | n/a | Cards don't render. The model gets the Prefab JSON (1.2 K chars for `request_approval`, 3.3 K for `review_delete`). App-only backends are hidden |
| `fastmcp dev apps` | | not used | Renders all the cards. `ui/message` is only logged |
| opencode | | untested (Stage 09) | |

Headless command (from the repo root, after `hil_seed.py --reset`):
```
claude -p --model haiku --permission-mode default --strict-mcp-config \
  --mcp-config experiments/08_hil/claude_hil.json \
  --allowedTools "mcp__oc-hil__hil_probe,mcp__oc-hil__delete_rows" --output-format stream-json --verbose \
  "Call mcp__oc-hil__hil_probe ... then mcp__oc-hil__delete_rows ..." < /dev/null
```
`hil_probe` from Claude Code: `{"protocol_version": "2026-07-28", "client": "claude-code 2.1.328",
"elicitation": {"form": {}, "url": {}}, "path": "guard pattern (InputRequiredResult rounds)"}`.

### Interactive check (for the user)
1. `uv run python experiments/08_hil/hil_seed.py --reset`
2. From the repo root: `claude --strict-mcp-config --mcp-config experiments/08_hil/claude_hil.json`
3. Ask, in turn:
   1. "call hil_probe"
   2. "delete people rows where department is Finance" → **accept**
   3. "delete people rows where department is Sales" → **decline**
   4. "delete people rows where department is HR" → **cancel** (Esc)
   5. "append a row to people" (give no values) → fill in the form
   6. "search people for 'an'" (no column) → pick a column
4. For each step, note what the prompt looked like and what the model said. Then the expected
   counts: `people` 200 → 172 → 172 → 172 → 173.
