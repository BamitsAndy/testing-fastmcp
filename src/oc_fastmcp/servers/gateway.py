"""Dev gateway: one server that mounts the project's servers (Stages 04 + 06, discovery from 05).

Run: uv run fastmcp list src/oc_fastmcp/servers/gateway.py [--resources --prompts --skills]
     uv run python -m oc_fastmcp.servers.gateway   (stdio, from any cwd; used by .mcp.json)

Mounted in-process, with these namespaces:
- ``hello``  -> tools ``hello_greet``, ``hello_add``
- ``csv``    -> tools ``csv_*``, resources ``csv://csv/...``, prompt ``csv_analyse_dataset``
- skills server, no namespace -> ``skill://csv-analysis/...``, ``skill://csv-datasets/...``
  (it has no tools, so nothing clashes, and skill URIs match the direct server's)
- ``docs`` (only with ``OC_FASTMCP_GATEWAY_REMOTE=1``) -> a proxy of https://gofastmcp.com/mcp,
  tools ``docs_*``. It needs the network. If it's unreachable, the gateway still serves the local
  servers and logs a warning.

Tool discovery (``OC_FASTMCP_GATEWAY_DISCOVERY``, see docs/reference/discovery.md):
- ``plain`` (default): every tool is listed.
- ``bm25`` / ``regex``: only ``search_tools`` + ``call_tool`` are listed.
- ``code``: only ``search``, ``get_schema`` + ``execute`` (sandboxed Python calling the tools).
Hidden tools stay callable by name in every mode.
"""

import os
from typing import Literal, get_args

from fastmcp import FastMCP
from fastmcp.server import create_proxy
from fastmcp.server.transforms.search import BM25SearchTransform, RegexSearchTransform

from oc_fastmcp.servers.csv_server import mcp as csv_mcp
from oc_fastmcp.servers.hello import mcp as hello_mcp
from oc_fastmcp.servers.skills_server import mcp as skills_mcp

REMOTE_ENV = "OC_FASTMCP_GATEWAY_REMOTE"
DISCOVERY_ENV = "OC_FASTMCP_GATEWAY_DISCOVERY"
REMOTE_DOCS_URL = "https://gofastmcp.com/mcp"

Discovery = Literal["plain", "bm25", "regex", "code"]
DISCOVERY_MODES: tuple[str, ...] = get_args(Discovery)

_DISCOVERY_HINTS = {
    "plain": "",
    "bm25": " Tools are found with search_tools(query) and run with call_tool(name, arguments).",
    "regex": " Tools are found with search_tools(pattern) and run with call_tool(name, arguments).",
    "code": (
        " Find tools with search / get_schema, then run them from execute: Python where "
        "`await call_tool(name, params)` returns structured content (primitive results come "
        'back as {"result": value}). Chain several calls in one execute block.'
    ),
}


def apply_discovery(server: FastMCP, discovery: str) -> FastMCP:
    """Add the transform for a discovery mode to ``server`` (in place) and return it."""
    if discovery not in DISCOVERY_MODES:
        raise ValueError(
            f"Unknown discovery mode {discovery!r}. Modes: {', '.join(DISCOVERY_MODES)}"
        )
    if discovery == "bm25":
        server.add_transform(BM25SearchTransform())
    elif discovery == "regex":
        server.add_transform(RegexSearchTransform())
    elif discovery == "code":
        # Imported lazily: experimental, and it needs the fastmcp[code-mode] extra.
        from fastmcp.experimental.transforms.code_mode import CodeMode

        server.add_transform(CodeMode(wall_clock_timeout_secs=60))
    return server


def build_gateway(*, remote_docs: bool = False, discovery: str = "plain") -> FastMCP:
    """Mount hello, csv and the skills server, plus (optionally) a proxy of the remote docs."""
    gateway = FastMCP(
        "gateway",
        instructions=(
            "Gateway over the project's servers. hello_* are smoke tests. csv_* query CSV "
            "datasets: read skill://csv-analysis/SKILL.md first, and skill://csv-datasets/SKILL.md "
            "for the datasets."
            + (" docs_* search the FastMCP docs (remote)." if remote_docs else "")
            + _DISCOVERY_HINTS.get(discovery, "")
        ),
    )
    gateway.mount(hello_mcp, namespace="hello")
    gateway.mount(csv_mcp, namespace="csv")
    gateway.mount(skills_mcp)
    if remote_docs:
        # Lazy: no connection is made until a client lists or calls something.
        gateway.mount(create_proxy(REMOTE_DOCS_URL, skills=True), namespace="docs")
    return apply_discovery(gateway, discovery)


mcp = build_gateway(
    remote_docs=os.environ.get(REMOTE_ENV) == "1",
    discovery=os.environ.get(DISCOVERY_ENV, "plain"),
)


if __name__ == "__main__":
    mcp.run()
