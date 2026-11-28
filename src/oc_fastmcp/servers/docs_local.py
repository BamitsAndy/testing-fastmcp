"""Offline FastMCP docs, version-matched to the installed fastmcp.

Fetch first: uv run python -m oc_fastmcp.scripts.fetch_docs
Run:         uv run fastmcp run src/oc_fastmcp/servers/docs_local.py

The docs root is ``$OC_FASTMCP_DOCS_DIR`` if set, else ``.cache/fastmcp-docs/v<fastmcp version>``.
"""

from __future__ import annotations

import os
from pathlib import Path

import fastmcp
from fastmcp import FastMCP
from fastmcp.exceptions import ResourceError, ToolError

from oc_fastmcp.lib.docs_index import DocsIndex, DocsNotFoundError, Hit, Section, default_docs_dir

ENV_VAR = "OC_FASTMCP_DOCS_DIR"
FETCH_HINT = "Run: uv run python -m oc_fastmcp.scripts.fetch_docs"

mcp = FastMCP(
    "fastmcp-docs-local",
    instructions=(
        f"Offline FastMCP documentation matched to fastmcp {fastmcp.__version__}. "
        "Use search_docs to find pages, then read_page (or the docs://{path} resource) "
        "to read one. Pages under python-sdk/ are the API reference; examples/ holds "
        "runnable example code. Prefer these docs over the website, which tracks main."
    ),
)

_indexes: dict[Path, DocsIndex] = {}


def docs_root() -> Path:
    env = os.environ.get(ENV_VAR)
    return Path(env) if env else default_docs_dir(fastmcp.__version__)


def get_index() -> DocsIndex:
    """The (cached) index for the current docs root. Raises DocsNotFoundError if missing."""
    root = docs_root().resolve()
    if root not in _indexes:
        if not (root / "docs").is_dir():
            raise DocsNotFoundError(f"Docs not fetched (no {root / 'docs'}). {FETCH_HINT}")
        _indexes[root] = DocsIndex(root)
    return _indexes[root]


def _index_or_tool_error() -> DocsIndex:
    try:
        return get_index()
    except DocsNotFoundError as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool
def search_docs(
    query: str, limit: int = 5, section: str | None = None, include_api: bool = False
) -> list[Hit]:
    """Search the FastMCP docs and examples (BM25 ranking).

    Args:
        query: Words to search for, e.g. "tool transformation".
        limit: Maximum number of results.
        section: Only search one section, e.g. "servers", "clients", "examples", "python-sdk".
        include_api: Also search the python-sdk API reference (skipped by default).
    """
    return _index_or_tool_error().search(query, limit, section, include_api)


@mcp.tool
def read_page(path: str, raw: bool = False) -> str:
    """Read one docs page as markdown.

    Args:
        path: A page path such as "servers/tools" or "examples/mount_example.py". Docs URLs
            (https://gofastmcp.com/docs/...) and .md/.mdx suffixes are accepted too.
        raw: Return the original MDX source instead of cleaned markdown.
    """
    index = _index_or_tool_error()
    try:
        return index.read(path, raw)
    except KeyError as exc:
        raise ToolError(exc.args[0]) from exc


@mcp.tool
def list_sections(include_api: bool = False) -> list[Section]:
    """List the docs navigation groups with their page paths and titles.

    Args:
        include_api: Also list the 200+ python-sdk API reference pages.
    """
    return _index_or_tool_error().sections(include_api)


@mcp.tool
def docs_version() -> dict:
    """Which FastMCP release the local docs come from (tag, commit, fetch time, counts)."""
    return _index_or_tool_error().manifest or {"version": "unknown"}


@mcp.resource("docs://{path*}", mime_type="text/markdown")
def docs_page(path: str) -> str:
    """A docs page as cleaned markdown, e.g. docs://servers/tools."""
    try:
        return get_index().read(path)
    except DocsNotFoundError as exc:
        raise ResourceError(str(exc)) from exc
    except KeyError as exc:
        raise ResourceError(exc.args[0]) from exc


if __name__ == "__main__":
    # Lets MCP configs launch with `uv run python -m oc_fastmcp.servers.docs_local`,
    # which works from any cwd (a relative file path for `fastmcp run` does not).
    mcp.run()
