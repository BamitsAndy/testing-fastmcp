"""Tests for the docs_local server through the in-memory client (fixture docs, no network)."""

from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from oc_fastmcp.servers import docs_local
from oc_fastmcp.servers.docs_local import mcp

FIXTURE = Path(__file__).parent / "fixtures" / "docs_tree"


@pytest.fixture(autouse=True)
def fixture_docs(monkeypatch):
    monkeypatch.setenv(docs_local.ENV_VAR, str(FIXTURE))
    docs_local._indexes.clear()
    yield
    docs_local._indexes.clear()


async def test_lists_tools_and_template():
    async with Client(mcp) as client:
        tools = {t.name for t in await client.list_tools()}
        templates = [t.uri_template for t in await client.list_resource_templates()]
    assert tools == {"search_docs", "read_page", "list_sections", "docs_version"}
    assert templates == ["docs://{path*}"]


async def test_search_docs():
    async with Client(mcp) as client:
        result = await client.call_tool("search_docs", {"query": "resource templates", "limit": 2})
    hits = result.structured_content["result"]
    assert hits[0]["path"] == "servers/resources"
    assert set(hits[0]) == {"path", "title", "section", "url", "score", "snippet"}
    assert len(hits) <= 2


async def test_search_docs_api_opt_in():
    async with Client(mcp) as client:
        default = await client.call_tool("search_docs", {"query": "transformation"})
        api = await client.call_tool(
            "search_docs", {"query": "transformation", "section": "python-sdk"}
        )
    assert "python-sdk/fastmcp-tools" not in [
        h["path"] for h in default.structured_content["result"]
    ]
    assert api.structured_content["result"][0]["path"] == "python-sdk/fastmcp-tools"


async def test_read_page_and_raw():
    async with Client(mcp) as client:
        cleaned = await client.call_tool("read_page", {"path": "/docs/servers/tools.md"})
        raw = await client.call_tool("read_page", {"path": "servers/tools", "raw": True})
    assert cleaned.data.startswith("# Tools")
    assert "*New in version 4.1.0*" in cleaned.data
    assert raw.data.startswith("---\ntitle: Tools")


async def test_read_page_unknown_is_tool_error():
    async with Client(mcp) as client:
        with pytest.raises(ToolError, match="Unknown page"):
            await client.call_tool("read_page", {"path": "../../pyproject.toml"})


async def test_list_sections_and_version():
    async with Client(mcp) as client:
        sections = await client.call_tool("list_sections", {})
        version = await client.call_tool("docs_version", {})
    names = [s["name"] for s in sections.structured_content["result"]]
    assert names == ["Servers", "Clients", "examples"]
    assert version.data["version"] == "9.9.9"


async def test_resource_template_read():
    async with Client(mcp) as client:
        contents = await client.read_resource("docs://servers/tools")
    assert contents[0].text.startswith("# Tools")
    assert contents[0].mime_type == "text/markdown"


async def test_missing_docs_gives_fetch_hint(monkeypatch, tmp_path):
    monkeypatch.setenv(docs_local.ENV_VAR, str(tmp_path / "nowhere"))
    async with Client(mcp) as client:
        with pytest.raises(ToolError, match="fetch_docs"):
            await client.call_tool("search_docs", {"query": "tools"})
