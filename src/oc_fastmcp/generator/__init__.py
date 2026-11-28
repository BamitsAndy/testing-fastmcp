"""Turn a Python module's functions into FastMCP tools.

    from oc_fastmcp.generator import ModuleProvider, build_server

    mcp = build_server("statistics", type_hints={"data": list[float]}, default_return=float)

Inspect what would be generated: ``uv run python -m oc_fastmcp.generator statistics``.
"""

from oc_fastmcp.generator.core import GenerationResult, ToolOverride, ToolPlan, coerce_result
from oc_fastmcp.generator.provider import ModuleProvider, build_server

__all__ = [
    "GenerationResult",
    "ModuleProvider",
    "ToolOverride",
    "ToolPlan",
    "build_server",
    "coerce_result",
]
