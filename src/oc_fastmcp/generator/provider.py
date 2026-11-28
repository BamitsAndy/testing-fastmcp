"""``ModuleProvider``: a FastMCP provider that serves a module's functions as tools."""

import importlib
import types
from collections.abc import Mapping, Sequence
from typing import Any

from fastmcp import FastMCP
from fastmcp.server.providers import Provider
from fastmcp.tools import Tool
from mcp.types import ToolAnnotations

from oc_fastmcp.generator.core import DescriptionMode, ToolOverride, generate_tools


class ModuleProvider(Provider):
    """Serve the functions of a Python module as MCP tools.

    Tools are built once, when the provider is created, so problems surface at startup and
    ``skipped`` / ``warnings`` can be inspected straight away.

    Args:
        module: A module or its import path, e.g. ``"statistics"``.
        include: fnmatch globs of function names to keep (default: all candidates, i.e.
            ``__all__`` or the module's public functions).
        exclude: fnmatch globs of function names to drop.
        prefix: Prepended to every tool name (or use ``add_provider(namespace=...)``).
        type_hints: Parameter name → type, for unannotated parameters (e.g. ``{"data":
            list[float]}``).
        default_type: Type for unannotated parameters with no hint or primitive default.
        returns: Function name → return type, for unannotated functions.
        default_return: Return type for unannotated functions with no entry in ``returns``.
        overrides: Function name → ``ToolOverride`` (name, description, params, returns).
        errors: Exception types reported to the client as ToolError.
        description: "full" docstring or its first paragraph ("summary").
        tags: Tags added to every tool.
        annotations: MCP tool annotations for every tool, e.g. ``{"readOnlyHint": True}``.
    """

    def __init__(
        self,
        module: types.ModuleType | str,
        *,
        include: Sequence[str] | None = None,
        exclude: Sequence[str] = (),
        prefix: str = "",
        type_hints: Mapping[str, Any] | None = None,
        default_type: Any = None,
        returns: Mapping[str, Any] | None = None,
        default_return: Any = None,
        overrides: Mapping[str, ToolOverride] | None = None,
        errors: tuple[type[BaseException], ...] = (ValueError, TypeError),
        description: DescriptionMode = "full",
        tags: set[str] | None = None,
        annotations: ToolAnnotations | Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__()
        self.module = importlib.import_module(module) if isinstance(module, str) else module
        result = generate_tools(
            self.module,
            include=include,
            exclude=exclude,
            prefix=prefix,
            type_hints=type_hints,
            default_type=default_type,
            returns=returns,
            default_return=default_return,
            overrides=overrides,
            errors=errors,
            description=description,
            tags=tags,
            annotations=annotations,
        )
        self.tools = result.tools
        self.plans = result.plans
        self.skipped = result.skipped
        self.warnings = result.warnings

    def __repr__(self) -> str:
        return f"ModuleProvider({self.module.__name__!r}, tools={len(self.tools)})"

    async def _list_tools(self) -> list[Tool]:
        return self.tools


def build_server(
    module: types.ModuleType | str,
    *,
    name: str | None = None,
    instructions: str | None = None,
    **options: Any,
) -> FastMCP:
    """A FastMCP server whose only provider is ``ModuleProvider(module, **options)``."""
    provider = ModuleProvider(module, **options)
    return FastMCP(
        name or f"{provider.module.__name__}-generated",
        instructions=instructions,
        providers=[provider],
    )
