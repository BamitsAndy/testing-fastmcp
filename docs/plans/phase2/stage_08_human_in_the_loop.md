# Stage 08: Human in the loop

**Type:** lab · **Depends on:** 02, 07 (for the app-based providers) · **Status:** done 2026-11-28 (offline tests in both protocol eras; dev-apps screenshots; CLI and headless Claude Code host checks done; the interactive Claude Code check is pending the user). Plan + results: [stage_08_human_in_the_loop_plan.md](stage_08_human_in_the_loop_plan.md). Findings: `docs/reference/hil.md`.

## Goal
Have the server ask the user before or during a tool call ("allow this write?", "pick one", "fill in these fields"). Compare protocol-level **elicitation** with the UI-based **Approval / Choice / FormInput** app providers, and record which hosts honour each.

## What's known
- **Elicitation:**
  - `ctx.elicit(...)` (`server/context.py:998+`, several overloads) supports a response type (scalar, enum or dataclass/Pydantic) and returns accept / decline / cancel.
  - Schema helpers live in `server/elicitation.py`.
  - The client side is an `elicitation_handler` on `Client` (`client/elicitation.py`). That's how we test without a host.
- **App providers** (need `fastmcp[apps]`), all in `fastmcp/apps/`:
  - `Approval` (`apps/approval.py`)
  - `Choice` (`apps/choice.py`)
  - `FormInput` (`apps/form.py`) — note the class name is `FormInput`
  - `FileUpload` (`apps/file_upload.py`)
- Background tasks can also ask questions mid-run (`clients/tasks.md`). That's for stage 11.
- Docs:
  - https://gofastmcp.com/docs/servers/elicitation.md
  - https://gofastmcp.com/docs/clients/elicitation.md
  - https://gofastmcp.com/docs/apps/providers/approval.md
  - https://gofastmcp.com/docs/apps/providers/choice.md
  - https://gofastmcp.com/docs/apps/providers/form.md
  - https://gofastmcp.com/docs/apps/providers/file-upload.md

## Experiments
1. **Guarded write:** add `delete_rows(dataset, where)` / `append_row` to a lab copy of the CSV server. Elicit a confirmation that shows the matched row count, and act only on accept.
2. **Missing-argument elicitation:** `search_by_name` without a column asks which column, as an enum.
3. **Structured form:** elicit a Pydantic model (a new row's fields).
4. **App providers:** Approval in front of the delete, Choice for picking a dataset, FormInput for a new row. Preview with `fastmcp dev apps`.
5. **Client handler:** a scripted `elicitation_handler` covering accept / decline / cancel. These are the offline tests.
6. **Hosts:** does Claude Code show elicitation prompts? Do they pass through a proxy (from stage 04)? opencode is checked in 09.
7. A middleware-based "allow tool call?" gate for *any* tool (a generic HIL wrapper). It leads into stage 11's decision-model gate.

## Open questions for the deep session
- Should the guarded write tools go into the core `csv_server` (with elicitation) or stay in the lab?
- What should happen when the host doesn't support elicitation: refuse, use a safe default, or fall back to Approval?

## Candidate deliverables
- `experiments/08_hil/` (elicit server, app-provider server, generic gate middleware)
- `tests/experiments/test_hil.py` (handler-driven)
- `docs/reference/hil.md`
- Host matrix rows: "Elicitation", "Approval app", "Choice/FormInput app".

## Acceptance checks
- Tests: accept deletes the rows; decline and cancel leave the file unchanged. The tests use a temp copy of the CSV.
- `fastmcp dev apps` shows the Approval UI in front of the delete.
- The host results are recorded.

## Out of scope
LLM-based approval (11). Auth-based authorization.

## Kickoff prompt
> Plan Stage 08 (human-in-the-loop lab) from `docs/plans/phase2/stage_08_human_in_the_loop.md`. Read `Context.elicit` overloads, `client/elicitation.py` and `fastmcp/apps/{approval,choice,form}.py` in 4.2.6. Plan experiments 1–7, with handler-driven offline tests and the findings note. Save the plan as `docs/plans/phase2/stage_08_human_in_the_loop_plan.md`.
