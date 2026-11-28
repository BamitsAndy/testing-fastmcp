# Tool creation patterns: hand-wired, generated, transformed

From Stage 03 (2026-11-28, fastmcp 4.2.6). Each snippet below is exercised by `tests/test_generator.py` or the servers it tests.

## The three patterns
| | Hand-wired (`servers/csv_server.py`) | Generated (`oc_fastmcp.generator`) | Transformed (`ToolTransform`) |
|---|---|---|---|
| What you write | One `@mcp.tool` (or `mcp.tool(fn)`) per tool | A `ModuleProvider(module, …)` config | A rename/reshape map over existing tools |
| Schema comes from | Signature + docstring | The same, or a synthesised signature for untyped / positional-only code | The upstream tool's schema, edited |
| MCP features (`ctx`: progress, logging, elicitation) | ✅ | ❌ The library knows nothing about MCP | Inherits the upstream tool's |
| Effort per new tool | High | ~0 for typed code; a type-hint map for untyped code | Low, but only for reshaping |
| Best for | A small curated surface, workflow tools | Wrapping a whole library, big catalogs (Stage 05) | Adapting someone else's tools: names, hidden args, descriptions |

**Parity check:** the generated CSV server matches the hand-wired one exactly (description, input schema, output schema, annotations, results) for all 8 single tools. The workflow tools have identical inputs and outputs. Only the hand-wired versions report progress.

## Generated
```python
from oc_fastmcp.generator import ModuleProvider, build_server

# Typed library: nothing to configure.
mcp = build_server(csvtools, errors=(csvtools.CsvToolsError,),
                   annotations={"readOnlyHint": True})

# Untyped stdlib module: supply types the generator can't infer.
provider = ModuleProvider(
    "statistics",
    exclude=["kde*"],                                   # these return callables
    type_hints={"data": list[float], "x": list[float], "y": list[float]},
    default_return=float,
    overrides={"linear_regression": {"returns": LinearRegression}},  # TypedDict
    description="summary",                              # first docstring paragraph
)
mcp = FastMCP("statistics-generated", providers=[provider])
```
- **Inspect first:** `uv run python -m oc_fastmcp.generator statistics` lists the tools (and which are synthesised), the skipped functions with reasons, and the warnings (`Any` types, no return type).
- **Type resolution:** per-function `overrides[name]["params"]` → annotation → `type_hints[param]` → type of a primitive default → `default_type` → `Any` (warned). A `None` default makes it `T | None`.
- **Return type:** `overrides[name]["returns"]` → `returns[name]` → annotation → `default_return` → `Any` (warned). Without a return type there's no output schema, so `result.data` is `None`.
- **Results:** namedtuple / dataclass → dict, tuple / set → list, `Fraction` / `Decimal` → float.
- **Errors:** exceptions in `errors` (default `ValueError`, `TypeError`) → `ToolError` with the message, and no server traceback.
- **Skipped, never guessed:** `*args` / `**kwargs` (`math.gcd`), builtins with no signature (`math.log`, `math.hypot`), classes (`statistics.NormalDist`).

## Transformed
```python
from fastmcp.server.transforms import ToolTransform
from fastmcp.tools.tool_transform import ArgTransformConfig, ToolTransformConfig

mcp.add_transform(ToolTransform({
    "mean": ToolTransformConfig(
        name="average",
        description="Average of a list of numbers.",
        arguments={"data": ArgTransformConfig(name="numbers")},
    )
}))
# the client sees average(numbers=[...]); the call still runs statistics.mean
```

## 4.2.6 behaviour that shaped the generator
- `Tool.from_function` **rejects positional-only parameters** ("MCP passes tool arguments by name"), plus `*args` / `**kwargs`. Most of `statistics` and nearly all of `math` are positional-only, so the generator re-exposes them as named parameters and passes them back positionally.
- A wrapper's synthesised `__signature__` and `__annotations__` are honoured for the schema.
- Untyped functions register with **no parameter types** (`data: {}`) and **no output schema**. That's the main reason not to register stdlib functions raw.
- Google-style `Args:` sections become parameter descriptions. `statistics` has none, so its descriptions are summaries only.
- Tool schemas inline `$defs`.

## Follow-ups (in the backlog)
- Class methods (an instance per server).
- Agentic enrichment: have an LLM write the descriptions and parameter docs for weakly documented modules.
- A config file (`tools.toml`) for generator options, instead of Python.
