# Stage 03 plan: library → MCP tool generator

Primer: [stage_03_library_generator.md](stage_03_library_generator.md) · Planned 2026-11-28

## Context
Stage 02 hand-wired `csv_server` from `lib/csvtools.py`. This stage builds a reusable generator that turns a module's functions into FastMCP tools, so new libraries (and stage 05's big catalog) need no hand-wiring. The generator is proven in two ways: it must reproduce the hand-wired CSV tools exactly (parity), and it must cope with an untyped stdlib module (`statistics`).

## Findings from 4.2.6 source and probes (2026-11-28)
- **Provider interface** (`server/providers/base.py`, docs `servers/providers/custom`): override `async _list_tools() -> Sequence[Tool]`. `_get_tool` defaults to filtering the list. Register with `FastMCP(providers=[...])` or `mcp.add_provider(p, namespace="")`. Execution never goes through the provider: the returned `Tool` must work on its own.
- **`Tool.from_function`** builds the schema from `inspect.signature` + annotations, and parses Google-style `Args:` docstrings into parameter descriptions.
  - A synthesised `__signature__` / `__annotations__` on a wrapper is respected (probe: a wrapped `statistics.correlation` got `x`/`y` as `array of number`).
- **Rejected:** positional-only parameters ("MCP passes tool arguments by name"), plus `*args` / `**kwargs`. Much of `statistics` (`correlation(x, y, /)`, `linear_regression`, `covariance`) and almost all of `math` are positional-only, so the wrapper has to re-expose them as named parameters.
- **Untyped functions register, but badly:** raw `statistics.mean` becomes `data: {}` (no type) with **no output schema**, so `result.data` is `None` and only text content comes back. An unannotated parameter with a default gets no type either (`method: {default: "linear"}`).
  - So the generator must supply parameter and return types, and coerce results (namedtuple → dict).
- `statistics`: 20 public functions, of which `kde` and `kde_random` return callables (excluded). `StatisticsError` is a `ValueError`. Its `__all__` also lists classes, so the generator filters to routines.

## Decisions
| Question | Decision | Why |
|---|---|---|
| Provider or builder | **`ModuleProvider(Provider)`**, which builds its tools eagerly in `__init__` and returns them from `_list_tools`. `build_server(module, **opts) -> FastMCP` is a convenience wrapper. | It's the FastMCP 4 way, it composes with `add_provider(namespace=…)` and transforms, and building eagerly fails fast and exposes a `skipped` report. |
| Discovery and filtering | Default: the module's `__all__` filtered to routines, otherwise public routines defined in the module. `include` / `exclude` take `fnmatch` globs. | `csvtools.__all__` is already the tool list. Globs cover `exclude=["kde*"]`. |
| Naming | Function name, optional `prefix`, per-function `overrides[name]["name"]`. Namespacing is left to `add_provider(namespace=…)`. | Don't duplicate the Namespace transform. |
| Untyped / awkward signatures | Typed functions without positional-only parameters → `functools.wraps` error wrapper (the signature is unchanged, so parity holds). Anything else → **synthesised wrapper**: every parameter becomes a named parameter, positional-only ones are passed back positionally. | Covers `statistics` and `math` without hand-written stubs. |
| Parameter type resolution | Per-function override → annotation → `type_hints[param_name]` → type of a primitive default (`n=4` → `int`) → `default_type` → `Any` (logged in `warnings`). A `None` default makes the type `T \| None`. | Most of `statistics` is covered by `{"data", "x", "y": list[float]}`. |
| Return type | Per-function override → `returns[name]` → annotation → `default_return` → `Any` (warned: no structured output). | Needed for `result.data`. |
| Results | Coerce namedtuple → dict, tuple → list, `Fraction` / `Decimal` → float, recursively. | `linear_regression` → `{slope, intercept}`. |
| Errors | `errors=(ValueError, TypeError)` by default → `ToolError` with the message. | Clean client errors, with no server tracebacks (the Stage 02 finding). |
| `*args` / `**kwargs`, no signature, classes | **Skipped**, and recorded in `provider.skipped[name] = reason`. | Visible rather than silent. |
| Class methods | Out of scope → backlog. | — |
| Agentic description enrichment | Out of scope → backlog. | — |
| Big catalog (target 3) | **`math`**, with `default_type=float` / `default_return=float` and a few int/bool overrides. | It gives stage 05 roughly 50 more tools, and exercises builtins plus skipping (`gcd(*integers)`, functions with no signature). |

## Deliverables
1. **`src/oc_fastmcp/generator/`:**
   - `core.py`: discovery, type resolution, wrapper synthesis, result coercion, `ToolOverride` TypedDict (`name`, `description`, `params`, `returns`)
   - `provider.py`: `ModuleProvider`, `build_server`
   - `__init__.py`: re-exports
   - `__main__.py`: CLI `uv run python -m oc_fastmcp.generator MODULE [--include G ...] [--exclude G ...] [--prefix P]`, which prints the generated tools (name + parameters with types), skipped functions with reasons, and warnings.
   - Options: `description="full" | "summary"` (summary = first docstring paragraph), plus `tags` / `annotations` applied to every tool.
2. **Servers:**
   - `servers/csv_generated.py`: `build_server(csvtools, annotations=READ_ONLY)`.
   - `servers/statistics_generated.py`: `exclude=["kde*"]`, data/x/y/weights hints, `default_return=float`, overrides for `quantiles`, `multimode` (`list[float]`) and `linear_regression` (a `{slope, intercept}` TypedDict), summary descriptions.
   - `servers/math_generated.py`: the catalog server.
3. **Tests (`tests/test_generator.py`):**
   - discovery / include / exclude / prefix on a synthetic module
   - skip reasons
   - type resolution order
   - positional-only rewrap
   - result coercion
   - errors → `ToolError`
   - **parity:** the generated CSV server vs `csv_server`. The 8 single tools must have the same name, description, input schema and output schema, and the same `result.data` for sample calls. The workflow tools must have equal input schemas.
   - statistics: `mean`, `linear_regression`, `quantiles`, `correlation` give the right values; `kde` is excluded; a `StatisticsError` arrives as `ToolError`
   - math: `sqrt`, `factorial`, `isclose`; `gcd` is skipped
   - a CLI smoke test
   - a `ToolTransform` rename on a generated server (the "transformed" pattern)
4. **`docs/reference/creation_patterns.md`:** hand-wired vs generated vs transformed, with trade-offs and snippets taken from the tests.
5. **Docs:** CLAUDE.md run commands; backlog entries (class methods, agentic descriptions); primer status; skeleton tick.

## Verification
- `uv run fastmcp list src/oc_fastmcp/servers/statistics_generated.py` shows 18 typed tools.
- `uv run fastmcp call src/oc_fastmcp/servers/statistics_generated.py mean data='[1,2,3]'` → `2`.
- `uv run python -m oc_fastmcp.generator statistics` prints tools + skipped.
- Parity test passes. `uv run pytest` and `uv run ruff check .` are clean.

## Results (2026-11-28)
- **Tests:** `uv run pytest` → 133 passed (Stage 03 added 34 in `tests/test_generator.py`). `uv run ruff check .` is clean.
- **Parity:** the generated CSV server equals `csv_server` for all 8 single tools (description, input / output schema, annotations, `structured_content` for sample calls, error messages). The 3 workflow tools have identical input and output schemas. Only the hand-wired ones report progress and log.
- **statistics:** 18 tools, 0 warnings (`NormalDist` and `StatisticsError` are skipped as classes; `kde*` is excluded).
  - `fastmcp call ... mean data='[1,2,3]'` → `{"result": 2.0}`. It returns `2.0`, not `2`, because `data: list[float]` coerces the ints.
  - `linear_regression` → `{"slope": 2.0, "intercept": 0.0}`.
  - `stdev data='[1]'` → `Error: stdev requires at least two data points`.
- **math (optional target 3):** 53 tools, 0 warnings. Skipped: `gcd` and `lcm` (`*integers`), `hypot` and `log` (no inspectable signature).
- **CLI:** `uv run python -m oc_fastmcp.generator statistics` lists the tools, which ones are synthesised, the skips and the warnings.
- **Deviations from the plan:**
  - Type resolution puts a real annotation **before** the name-based `type_hints` (a guess shouldn't override a declared type). The plan table was updated.
  - The test fixture module is written to `tmp_path` and imported (ruff S102 flags `exec`).
