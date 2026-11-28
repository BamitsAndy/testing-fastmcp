"""Dev gateway: one server that mounts the project's servers (Stages 04 + 06).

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
"""

import os

from fastmcp import FastMCP
from fastmcp.server import create_proxy

from oc_fastmcp.servers.csv_server import mcp as csv_mcp
from oc_fastmcp.servers.hello import mcp as hello_mcp
from oc_fastmcp.servers.skills_server import mcp as skills_mcp

REMOTE_ENV = "OC_FASTMCP_GATEWAY_REMOTE"
REMOTE_DOCS_URL = "https://gofastmcp.com/mcp"


def build_gateway(*, remote_docs: bool = False) -> FastMCP:
    """Mount hello, csv and the skills server, plus (optionally) a proxy of the remote docs."""
    gateway = FastMCP(
        "gateway",
        instructions=(
            "Gateway over the project's servers. hello_* are smoke tests. csv_* query CSV "
            "datasets: read skill://csv-analysis/SKILL.md first, and skill://csv-datasets/SKILL.md "
            "for the datasets."
            + (" docs_* search the FastMCP docs (remote)." if remote_docs else "")
        ),
    )
    gateway.mount(hello_mcp, namespace="hello")
    gateway.mount(csv_mcp, namespace="csv")
    gateway.mount(skills_mcp)
    if remote_docs:
        # Lazy: no connection is made until a client lists or calls something.
        gateway.mount(create_proxy(REMOTE_DOCS_URL, skills=True), namespace="docs")
    return gateway


mcp = build_gateway(remote_docs=os.environ.get(REMOTE_ENV) == "1")


if __name__ == "__main__":
    mcp.run()
