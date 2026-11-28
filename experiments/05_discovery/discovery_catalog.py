"""Stage 05: one 84-tool catalog, and the same catalog under each discovery mode.

- gateway (hello 2 + csv 11 tools, plus the skills)
- stats_*: statistics_generated (18 tools)
- math_*: math_generated (53 tools)

The numeric look-alikes (stats_mean, stats_fmean, csv_column_stats ...) make search non-trivial.
"""

from fastmcp import FastMCP

from oc_fastmcp.servers.gateway import DISCOVERY_MODES, apply_discovery, build_gateway
from oc_fastmcp.servers.math_generated import mcp as math_mcp
from oc_fastmcp.servers.statistics_generated import mcp as stats_mcp

MODES = DISCOVERY_MODES  # ("plain", "bm25", "regex", "code")


def build_catalog() -> FastMCP:
    """The plain 84-tool catalog: the gateway plus the generated statistics and math servers."""
    catalog = build_gateway()
    catalog.mount(stats_mcp, namespace="stats")
    catalog.mount(math_mcp, namespace="math")
    return catalog


def build_mode(mode: str) -> FastMCP:
    """The catalog under one discovery mode."""
    return apply_discovery(build_catalog(), mode)
