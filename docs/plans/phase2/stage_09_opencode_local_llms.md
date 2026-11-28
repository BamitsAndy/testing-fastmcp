# Stage 09: opencode + local LLMs

**Type:** lab · **Depends on:** 02–08 (checks them again) · **Status:** not started

## Goal
Leave Claude Code and use the project's servers from **opencode**, driven by **locally hosted models in LM Studio**. Fill in the opencode column of the host matrix. Build Python FastMCP tools that mirror opencode's builtin tools (file read/write and so on).

## What's known
- `opencode` and LM Studio's `lms` CLI are on PATH. Ollama is not installed. LM Studio serves an OpenAI-compatible API, by default at `http://127.0.0.1:1234/v1`.
- opencode registers MCP servers in its config, as `local` (command, so stdio) or `remote` (URL, so HTTP) entries. Check the exact schema against opencode's own docs for the installed version.
- `fastmcp install` writes host configs for several clients (`cli/install`): claude-code, claude-desktop, cursor, gemini-cli, goose, mcp-json and stdio. **opencode isn't one of them**, so write its config by hand, maybe starting from `fastmcp install mcp-json` output. `mcp-json-configuration` generates standard config.
- `fastmcp-remote` bridges HTTP servers into stdio-only hosts.
- `OpenAISamplingHandler(default_model, client=AsyncOpenAI(base_url="http://127.0.0.1:1234/v1", api_key="lm-studio"))` (`client/sampling/handlers/openai.py`, extra `openai`) can point at LM Studio's endpoint. That lets servers *sample* from a local model, and it's useful for stage 11.
- Docs:
  - https://gofastmcp.com/docs/cli/install-mcp.md
  - https://gofastmcp.com/docs/integrations/mcp-json-configuration.md
  - https://gofastmcp.com/docs/deployment/http.md
  - https://gofastmcp.com/docs/clients/fastmcp-remote.md
  - https://gofastmcp.com/docs/clients/sampling.md
  - https://gofastmcp.com/docs/servers/sampling.md

## Steps
1. **Bring-up:** LM Studio with a tool-calling model (shortlist 2–3 sizes), opencode pointed at it, and the hello server over stdio. Then over HTTP.
2. **Core servers:** csv_server, docs_local and the generated servers. Record tool-call success per model on a small fixed task list, the same tasks as stage 05.
3. **Re-check the labs:** proxy gateway (04), Tool Search versus Code Mode with small models (05), skills (06), Apps fallback (07), elicitation / Approval (08). Fill in the matrix.
4. **Builtin-tool wrappers (Python):** `read_file`, `write_file`, `list_dir`, `grep`, scoped to a configured root using `Client Roots` or settings. Compare them with opencode's builtins and decide when an MCP copy is worth having (e.g. guarded writes via 08).
5. Optional: sampling from LM Studio via `OpenAISamplingHandler`.

## Open questions for the deep session
- Which LM Studio models? This depends on GPU/VRAM. Ask the user.
- Does opencode config go project-local (an opencode project folder per test) or global? The idea doc says "separate opencode projects/sessions", so a sibling folder like `../oc_fastmcp_opencode_lab/` is likely.
- Windows stdio quirks: launching `uv run fastmcp run ...` from opencode (cwd, paths, quoting).
- Security scope of the file-tool wrappers: root jail and write confirmation.

## Candidate deliverables
- `docs/reference/opencode.md` (setup, config snippets, model notes, gotchas)
- An opencode lab project folder with its config (outside this repo, or under `experiments/09_opencode/`)
- `src/oc_fastmcp/servers/fs_tools.py` (if it gets promoted) with tests on a temp dir
- The host matrix's opencode column fully filled in.

## Acceptance checks
- opencode with a local model calls `csv_server.profile_dataset` successfully over stdio and over HTTP.
- The matrix opencode column has no "untested" cells for features from stages 02–08.
- The `fs_tools` tests pass, including the root-jail escape test.

## Out of scope
TypeScript (10). Cloud-hosted models.

## Kickoff prompt
> Plan Stage 09 (opencode + local LLMs) from `docs/plans/phase2/stage_09_opencode_local_llms.md`. Check opencode's MCP config schema for the installed version and LM Studio's server/CLI (`lms`). Ask me about models and VRAM. Plan the bring-up, the core-server checks, the lab re-checks, the fs_tools wrappers and the matrix updates. Save the plan as `docs/plans/phase2/stage_09_opencode_local_llms_plan.md`.
