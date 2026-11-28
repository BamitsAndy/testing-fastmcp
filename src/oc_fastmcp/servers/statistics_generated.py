"""The stdlib ``statistics`` module as MCP tools, generated with type hints filled in.

Run: uv run fastmcp call src/oc_fastmcp/servers/statistics_generated.py mean data='[1,2,3]'

``statistics`` has no type hints and several positional-only functions, so the generator
synthesises wrappers. The configuration below supplies the types it can't infer.
"""

from typing import TypedDict

from fastmcp import FastMCP

from oc_fastmcp.generator import ModuleProvider

Numbers = list[float]


class LinearRegression(TypedDict):
    slope: float
    intercept: float


provider = ModuleProvider(
    "statistics",
    exclude=["kde*"],  # kde / kde_random return functions
    type_hints={
        "data": Numbers,
        "x": Numbers,
        "y": Numbers,
        "weights": Numbers,
        "xbar": float,
        "mu": float,
    },
    default_return=float,
    overrides={
        "quantiles": {"returns": Numbers},
        "multimode": {"returns": Numbers},
        "linear_regression": {"returns": LinearRegression},
    },
    description="summary",
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
)

mcp = FastMCP(
    "statistics-generated",
    instructions="Descriptive statistics over lists of numbers (Python's statistics module).",
    providers=[provider],
)
