# Phase 2: skeleton plan

Each stage has a primer, `stage_NN_<slug>.md`. To start one, open a new Claude Code session in plan mode at the repo root and paste the primer's **Kickoff prompt**. The deep plan for a stage is saved as `docs/plans/phase2/stage_NN_<slug>_plan.md` before you build anything.

## Stages
| # | Stage | Type | Depends on | Main output | Done when |
|---|---|---|---|---|---|
| 01 ✅ | [Local docs knowledge base](stage_01_local_docs.md) | core | — | Version-matched docs in `.cache/`, `servers/docs_local.py` | Searching local docs returns 4.2.6 pages; tests pass |
| 02 ✅ | [CSV toolkit](stage_02_csv_toolkit.md) | core | — | `lib/csvtools.py`, `servers/csv_server.py`, `clients/csv_client.py`, `data/*.csv` | Single and workflow tools work over stdio + HTTP; tests pass |
| 03 ✅ | [Library → MCP generator](stage_03_library_generator.md) | core | 02 | `generator/` module that turns a module's functions into tools | The generated `csvtools` server matches the hand-wired one; `statistics` works too |
| 04 ✅ | [Composition and proxy](stage_04_composition_proxy.md) | lab | 02 | `servers/gateway.py`, `experiments/04_proxy/`, `docs/reference/composition_proxy.md` | Mount, proxy (stdio + remote) and ClientGroup all shown working |
| 05 ✅ | [Discovery at scale](stage_05_discovery_at_scale.md) | lab | 03 | `experiments/05_discovery/`, `docs/reference/discovery.md` | Tool Search and Code Mode compared on a large catalog |
| 06 ✅ | [Skills over MCP](stage_06_skills_over_mcp.md) | lab | 02 | A skills server, `docs/reference/skills_over_mcp.md` | `fastmcp list --skills` shows the CSV skill; Claude Code use recorded |
| 07 ✅ | [Apps and dashboards](stage_07_apps_dashboards.md) | lab → core | 02 | CSV table/chart app, then a dashboard | Renders in `fastmcp dev apps`; host matrix updated |
| 08 ✅ | [Human in the loop](stage_08_human_in_the_loop.md) | lab | 02, 07 | Elicitation and Approval demos, `docs/reference/hil.md` | Accept, decline and cancel paths tested via a client handler |
| 09 | [opencode + local LLMs](stage_09_opencode_local_llms.md) | lab | 02–08 | opencode config, LM Studio notes, builtin-tool wrappers | Core servers work in opencode with a local model |
| 10 | [TypeScript FastMCP](stage_10_typescript_fastmcp.md) (optional) | lab | 09 | `ts/` sub-project, one TS CSV tool | Runs locally and in opencode |
| 11 | [Stretch](stage_11_stretch.md) | stretch | varies | Pick-list of ideas | Picked per session |

## Dependencies and suggested order
```
01 docs ─────────────┐ (helps every stage)
02 csv ──┬─ 03 gen ── 05 discovery ──┐
         ├─ 04 proxy ────────────────┤
         ├─ 06 skills ───────────────┼─ 09 opencode ── 10 TS (optional)
         └─ 07 apps ── 08 HIL ───────┘
11 stretch: any time after its prerequisites (the decision gate needs 05 + 09's LM Studio setup)
```
Suggested order: **01 → 02 → 03 → 04+06 → 05 → 07 → 08 → 09 → (10) → 11**.
- 01 and 02 are independent, so they can run in parallel sessions.
- 04, 06 and 07 only need 02, so they can be reordered to suit your interest.
- 04 and 06 can run as one combined session: both need only 02, both are thin labs over built-ins, and 06's "CSV server + skill" experiment is a mount. Use the combined kickoff prompt below. The plan is saved as `stage_04_06_composition_skills_plan.md`.

### Combined session: 04 + 06
Each stage is still ticked on its own in the table above.

Kickoff prompt:
> Plan Stages 04 (composition & proxy) and 06 (skills over MCP) together, from `docs/plans/phase2/stage_04_composition_proxy.md` and `stage_06_skills_over_mcp.md`. Check the `mount`, `create_proxy` and `ClientGroup` signatures and `fastmcp/skills/` (not the deprecated `server/providers/skills`) in the installed 4.2.6 source. Plan 04's experiments 1–5 and 06's experiments 1–6 as one sequence, with a shared gateway that mounts hello, csv and the skills server. Create `docs/reference/host_support.md`, write both findings notes, and add offline tests where possible. Save the plan as `docs/plans/phase2/stage_04_06_composition_skills_plan.md`.

## Shared conventions
- **Core code:**
  - `src/oc_fastmcp/servers/<name>.py` with a module-level `mcp`.
  - `src/oc_fastmcp/clients/<name>.py`.
  - Libraries in `src/oc_fastmcp/lib/`.
  - Tests in `tests/test_<name>.py`.
- **Lab code:** `experiments/NN_<slug>/`. `src/` never imports it. Labs may have their own small tests under `tests/experiments/` if they're useful.
- **Extras:** install with uv and keep the exact pin. For example, `uv add "fastmcp[apps]==4.2.6"` or `"fastmcp[apps,code-mode]==4.2.6"` (extras combine in one requirement).
- **Sample data:** `data/` holds small, committed, seeded synthetic CSVs. Anything large or downloaded goes in `data/local/`, which is gitignored.
- **Findings note template** (`docs/reference/<topic>.md`):
  - What we tried
  - What worked (with commands)
  - What didn't / gotchas
  - 4.2.6 versus docs differences
  - Host-support rows added
  - Follow-ups (these go to the backlog)
- **Host-support matrix:** `docs/reference/host_support.md`. Rows are features, columns are `FastMCP Client`, `Claude Code`, `opencode + LM Studio`. Cells are ✅ / ⚠️ (with a note) / ❌ / untested.

## Stage-exit checklist
1. `uv run pytest` passes and `uv run ruff check .` is clean.
2. The behaviour was verified by running it (test, CLI call or client run). Record the commands in the stage plan or findings note.
3. Labs: the findings note is written and the host matrix updated.
4. New ideas go to `docs/plans/phase2_backlog.md`, not into the current stage.
5. CLAUDE.md "Run commands" gets an entry for each new core server.
6. Tick the stage in this file's table, or note it as done in the primer.
