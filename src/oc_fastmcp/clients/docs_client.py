"""Minimal client for the FastMCP docs MCP server.

Run: uv run python -m oc_fastmcp.clients.docs_client ["query"]
"""

import asyncio
import sys

from fastmcp import Client

DOCS_URL = "https://gofastmcp.com/mcp"


async def main(query: str) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    async with Client(DOCS_URL) as client:
        tools = await client.list_tools()
        print("Tools:", ", ".join(t.name for t in tools))
        result = await client.call_tool("search_fast_mcp", {"query": query})
        for block in result.content:
            print(getattr(block, "text", block))


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or "deploy a FastMCP server"))
