# Stage 03: Library → MCP tool generator

**Type:** core · **Depends on:** 02 · **Status:** done 2026-11-28 ([plan and results](stage_03_library_generator_plan.md))

## Goal
A reusable function or CLI that takes a Python module (or a subset of it) and produces a FastMCP server whose tools are that module's functions. Names, descriptions and parameter schemas come from signatures, type hints and docstrings.

## What's known
- `mcp.tool(fn)` and `Tool.from_function` (`fastmcp.tools`, `FunctionTool`) already build schemas from type hints. The generator's job is mostly discovery, filtering, naming and patching docstrings.
- Tool Transformation reshapes tools after the fact: renaming, hiding or defaulting arguments, rewriting descriptions. Relevant pieces:
  - `fastmcp.server.transforms.ToolTransform`
  - `fastmcp.tools.forward` / `forward_raw`
- Related built-ins to note, not rebuild:
  - `OpenAPIProvider` (`fastmcp.server.providers`): generates tools from an OpenAPI spec. Same idea, for HTTP APIs.
  - `fastmcp generate-cli`: the reverse direction (MCP server → typed CLI).
  - `FileSystemProvider`: discovers decorated components from files.
- Docs:
  - https://gofastmcp.com/docs/servers/tools.md
  - https://gofastmcp.com/docs/servers/transforms/tool-transformation.md
  - https://gofastmcp.com/docs/servers/providers/custom.md
  - https://gofastmcp.com/docs/servers/providers/filesystem.md
  - https://gofastmcp.com/docs/integrations/openapi.md
  - https://gofastmcp.com/docs/cli/generate-cli.md

## Targets
1. `oc_fastmcp.lib.csvtools` (stage 02). Compare the generated server with the hand-wired `csv_server`: tool names, schemas, descriptions, `result.data`.
2. The stdlib `statistics` module. It has no type hints (`*args` / iterables), so it tests the fallbacks: override maps, or a typed wrapper layer.
3. Optional: a larger module, to produce a **big catalog** for stage 05.

## Open questions for the deep session
- Should the generator be a **custom Provider** (dynamic, built at list time) or a builder that registers tools once? A Provider is the more "FastMCP 4" way. Check `providers/custom.md` against 4.2.6.
- Filtering API: include/exclude globs, `__all__`, a decorator marker, or a config file such as `tools.toml`?
- Naming and namespacing: `module_function` versus the Namespace transform.
- Non-JSON-able parameters and returns (iterables, `*args`, custom classes): skip, wrap or coerce?
- Should it also generate wrappers for **class methods** (an instance per server)?
- Both programmatic and agentic creation? For example, have Claude write tool descriptions as an optional enrichment step. That would be the "agentic creation pattern" from the idea doc.

## Candidate deliverables
- `src/oc_fastmcp/generator/` with `build_server(module, include=..., exclude=..., overrides=...) -> FastMCP` and/or `ModuleProvider`.
- `src/oc_fastmcp/servers/csv_generated.py` and `servers/statistics_generated.py`.
- `tests/test_generator.py`: schema parity with the hand-wired server; `statistics` calls return the right values.
- `docs/reference/creation_patterns.md`: hand-wired vs generated vs transformed, with trade-offs.

## Acceptance checks
- `uv run fastmcp list src/oc_fastmcp/servers/statistics_generated.py` shows the expected tools.
- `uv run fastmcp call src/oc_fastmcp/servers/statistics_generated.py mean data='[1,2,3]'` returns 2, or the equivalent call for whatever argument shape we pick.
- The parity test passes.

## Out of scope
Search / Code Mode over the catalog (05). OpenAPI generation beyond a note.

## Kickoff prompt
> Plan Stage 03 (library → MCP generator) from `docs/plans/phase2/stage_03_library_generator.md`. Read `fastmcp/tools/function_tool.py`, `server/transforms/tool_transform.py` and the custom-provider docs for 4.2.6, then choose between a provider and a builder. Plan the generator, the two generated servers (csvtools, statistics) and the parity tests. Save the plan as `docs/plans/phase2/stage_03_library_generator_plan.md`.
