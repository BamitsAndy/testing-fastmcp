"""Stage 04 S6 (+ optional 04-6): local servers + the remote FastMCP docs in one gateway.

uv run python experiments/04_proxy/dev_gateway.py            # needs the network
uv run fastmcp run experiments/04_proxy/dev_gateway.py --transport http --port 8765

1. build_gateway(remote_docs=True): the remote docs proxied under docs_*, timed.
2. A curated variant (04-6): rename the remote tools and hide submit_feedback at the gateway,
   without touching the upstream.

Why not `OC_FASTMCP_GATEWAY_REMOTE=1 uv run fastmcp list src/.../gateway.py`? The CLI spawns
the file over stdio, and the MCP SDK passes only a few safe env vars to the child process, so the
flag never arrives. Run the gateway in-process (this script) or over HTTP instead.
"""

import asyncio
import time

from fastmcp import Client, FastMCP
from fastmcp.server import create_proxy

from oc_fastmcp.servers.gateway import REMOTE_DOCS_URL, build_gateway


def curated_gateway() -> FastMCP:
    """04-6: rename and hide upstream tools at the gateway (leads into Stage 05)."""
    gateway = build_gateway()
    docs = create_proxy(REMOTE_DOCS_URL)
    docs.disable(names={"submit_feedback"})
    gateway.mount(
        docs,
        namespace="docs",
        tool_names={"search_fast_mcp": "search", "query_docs_filesystem_fast_mcp": "read"},
    )
    return gateway


mcp = curated_gateway()


async def show(label: str, server: FastMCP) -> None:
    start = time.perf_counter()
    async with Client(server) as client:
        tools = [t.name for t in await client.list_tools()]
        first = time.perf_counter() - start
        remote = [t for t in tools if t.startswith("docs_")]
        print(f"{label}: {len(tools)} tools ({first:.2f}s to first listing), remote: {remote}")
        if remote:
            search = remote[0]
            start = time.perf_counter()
            result = await client.call_tool(search, {"query": "mount namespace"})
            took = time.perf_counter() - start
            text = result.content[0].text if result.content else str(result.data)
            print(f"  {search}('mount namespace') in {took:.2f}s: {text[:100]!r}...")


async def main() -> None:
    await show("build_gateway(remote_docs=True)", build_gateway(remote_docs=True))
    await show("curated (04-6)", curated_gateway())


if __name__ == "__main__":
    asyncio.run(main())
