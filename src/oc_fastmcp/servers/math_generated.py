"""The stdlib ``math`` module as MCP tools: a large generated catalog (for Stage 05).

Run: uv run fastmcp list src/oc_fastmcp/servers/math_generated.py

``math`` is C builtins with positional-only parameters and no annotations. Everything
defaults to float; the integer, boolean and sequence functions are overridden. ``gcd`` /
``lcm`` (``*integers``) and ``hypot`` / ``log`` (no signature) are skipped.
"""

from fastmcp import FastMCP

from oc_fastmcp.generator import ModuleProvider, ToolOverride

Numbers = list[float]


def ints(*params: str, returns: object = int) -> ToolOverride:
    return {"params": dict.fromkeys(params, int), "returns": returns}


provider = ModuleProvider(
    "math",
    type_hints={"iterable": Numbers, "p": Numbers, "q": Numbers},
    default_type=float,
    default_return=float,
    overrides={
        "comb": ints("n", "k"),
        "perm": ints("n", "k"),
        "factorial": ints("n"),
        "isqrt": ints("n"),
        "ldexp": {"params": {"i": int}},
        "ceil": {"returns": int},
        "floor": {"returns": int},
        "trunc": {"returns": int},
        "isclose": {"returns": bool},
        "isfinite": {"returns": bool},
        "isinf": {"returns": bool},
        "isnan": {"returns": bool},
        "frexp": {"returns": list[float]},
        "modf": {"returns": list[float]},
        "nextafter": {"params": {"steps": int | None}},
    },
    description="summary",
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
)

mcp = FastMCP(
    "math-generated",
    instructions="Python's math module: one tool per function.",
    providers=[provider],
)
