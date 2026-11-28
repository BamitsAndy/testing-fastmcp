"""Tests for the offline docs index, against the tiny fixture tree (no network)."""

import json
from pathlib import Path

import pytest

from oc_fastmcp.lib.docs_index import (
    DocsIndex,
    DocsNotFoundError,
    clean_mdx,
    load_pages,
    normalize_path,
    split_frontmatter,
)

FIXTURE = Path(__file__).parent / "fixtures" / "docs_tree"


@pytest.fixture(scope="module")
def index() -> DocsIndex:
    return DocsIndex(FIXTURE)


def test_load_skips_v3_and_snippets_and_adds_examples():
    paths = {p.path for p in load_pages(FIXTURE)}
    assert paths == {
        "changelog",
        "clients/client",
        "python-sdk/fastmcp-tools",
        "servers/resources",
        "servers/tools",
        "examples/demo.py",
    }


def test_page_metadata(index):
    tools = index.by_path["servers/tools"]
    assert tools.title == "Tools"
    assert tools.description == "Expose functions as executable capabilities."
    assert tools.section == "servers"
    assert tools.url == "https://gofastmcp.com/docs/servers/tools"
    assert index.by_path["changelog"].section == "general"
    api = index.by_path["python-sdk/fastmcp-tools"]
    assert api.title == "fastmcp.tools"  # taken from the H1, not the bare frontmatter title
    demo = index.by_path["examples/demo.py"]
    assert demo.url == "https://github.com/PrefectHQ/fastmcp/blob/v9.9.9/examples/demo.py"


def test_missing_root_raises(tmp_path):
    with pytest.raises(DocsNotFoundError):
        load_pages(tmp_path)


def test_split_frontmatter_handles_missing_and_bad_yaml():
    assert split_frontmatter("no frontmatter") == ({}, "no frontmatter")
    meta, body = split_frontmatter("---\ntitle: [unclosed\n---\nBody")
    assert meta == {} and body == "Body"


def test_clean_mdx_rules():
    body = split_frontmatter((FIXTURE / "docs/servers/tools.mdx").read_text(encoding="utf-8"))[1]
    out = clean_mdx(body)
    assert "import { VersionBadge }" not in out
    assert "*New in version 4.1.0*" in out
    assert "**Tip:** \nFunctions with `*args` are not supported." in out
    assert "</Tip>" not in out
    assert "`<Note>`" in out  # inline code untouched
    assert "class Box(Generic[T]):  # <T> and <Tip> must survive inside fences" in out
    assert "**name** (`str`): \nThe tool name." in out
    assert "**Read more**" in out and "<Card" not in out
    assert "<Icon" not in out


def test_clean_mdx_strips_api_source_links():
    raw = '### `run` <sup><a href="x"><Icon icon="github" /></a></sup>\n'
    assert clean_mdx(raw) == "### `run`\n"


@pytest.mark.parametrize(
    "ref",
    [
        "servers/tools",
        "servers/tools.mdx",
        "/docs/servers/tools.md",
        "docs\\servers\\tools",
        "https://gofastmcp.com/docs/servers/tools.md#section",
        "https://gofastmcp.com/docs/servers/tools",
    ],
)
def test_normalize_path(ref):
    assert normalize_path(ref) == "servers/tools"


def test_normalize_keeps_example_suffix():
    gh = "https://github.com/PrefectHQ/fastmcp/blob/v4.2.6/examples/demo.py"
    assert normalize_path(gh) == "examples/demo.py"
    assert normalize_path("examples/notes.md") == "examples/notes.md"


def test_search_ranks_title_match_first(index):
    hits = index.search("resource templates")
    assert hits[0].path == "servers/resources"
    assert hits[0].title == "Resources"
    assert hits[0].score > 0
    assert "template" in hits[0].snippet


def test_search_excludes_api_and_v3_by_default(index):
    paths = [h.path for h in index.search("tool transformation", limit=10)]
    assert "python-sdk/fastmcp-tools" not in paths
    assert not any(p.startswith("v3/") for p in paths)
    with_api = [h.path for h in index.search("tool transformation", include_api=True)]
    assert with_api[0] == "python-sdk/fastmcp-tools"


def test_search_section_filter_and_limit(index):
    assert [h.path for h in index.search("elicitation", section="examples")] == ["examples/demo.py"]
    api = index.search("transformation", section="python-sdk")
    assert [h.path for h in api] == ["python-sdk/fastmcp-tools"]
    assert len(index.search("the", limit=1)) <= 1
    assert index.search("zzzunknownzzz") == []


def test_read_cleaned_raw_and_example(index):
    text = index.read("https://gofastmcp.com/docs/servers/tools.md")
    assert text.startswith("# Tools\n\nExpose functions as executable capabilities.\n\n")
    assert "Source: https://gofastmcp.com/docs/servers/tools" in text
    raw = index.read("servers/tools", raw=True)
    assert raw.startswith("---\ntitle: Tools")
    assert index.read("examples/demo.py").startswith('"""Demo example')


@pytest.mark.parametrize("ref", ["../../pyproject.toml", "../MANIFEST", "v3/servers/tools"])
def test_read_rejects_unindexed_paths(index, ref):
    with pytest.raises(KeyError, match="Unknown page"):
        index.read(ref)


def test_read_suggests_close_matches(index):
    with pytest.raises(KeyError, match="Did you mean: servers/tools"):
        index.read("servers/tool")


def test_sections_from_nav(index):
    sections = {s.name: [p.path for p in s.pages] for s in index.sections()}
    assert sections == {
        "Servers": ["servers/tools", "servers/resources"],  # nested group flattened
        "Clients": ["clients/client"],  # nav entries without a page are dropped
        "examples": ["examples/demo.py"],
    }
    with_api = [s.name for s in index.sections(include_api=True)]
    assert with_api[-1] == "python-sdk"


def test_sections_fallback_without_nav(tmp_path):
    (tmp_path / "docs" / "servers").mkdir(parents=True)
    (tmp_path / "docs" / "servers" / "a.mdx").write_text("---\ntitle: A\n---\nx", encoding="utf-8")
    sections = DocsIndex(tmp_path).sections()
    assert [(s.name, [p.title for p in s.pages]) for s in sections] == [("servers", ["A"])]


def test_manifest_loaded(index):
    assert index.manifest["version"] == "9.9.9"
    assert json.loads((FIXTURE / "MANIFEST.json").read_text())["commit"] == "abc123"
