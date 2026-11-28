"""Tests for the hello server via FastMCP's in-memory client."""

from fastmcp import Client

from oc_fastmcp.servers.hello import mcp


async def test_lists_tools():
    async with Client(mcp) as client:
        tools = await client.list_tools()
    assert {t.name for t in tools} == {"greet", "add"}


async def test_greet():
    async with Client(mcp) as client:
        result = await client.call_tool("greet", {"name": "World"})
    assert result.data == "Hello, World!"


async def test_add_returns_sum():
    async with Client(mcp) as client:
        result = await client.call_tool("add", {"a": 2, "b": 3})
    assert result.data == 5
    assert type(result.data) is int
