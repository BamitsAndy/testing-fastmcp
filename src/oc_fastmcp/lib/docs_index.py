"""Offline index over a version-matched FastMCP docs checkout.

The checkout (made by ``oc_fastmcp.scripts.fetch_docs``) is a sparse clone of the
FastMCP repo at a release tag: ``docs/**/*.mdx``, ``docs/docs.json`` and ``examples/``.
This module loads the v4 pages, cleans Mintlify MDX into plain markdown and ranks
pages with BM25. It has no FastMCP imports, so it can be used and tested on its own.
"""

from __future__ import annotations

import difflib
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

DOCS_URL = "https://gofastmcp.com/docs/"
REPO_BLOB_URL = "https://github.com/PrefectHQ/fastmcp/blob/{ref}/examples/"
SKIP_DIRS = {"v2", "v3", "snippets"}
API_SECTION = "python-sdk"
EXAMPLES_SECTION = "examples"
EXAMPLE_SUFFIXES = {".py", ".md"}
CALLOUTS = {"Tip", "Note", "Warning", "Info", "Check", "Danger"}
FIELD_TAGS = {"ParamField", "ResponseField"}
FIELD_NAME_ATTRS = ("body", "path", "query", "header", "name", "param", "field")


class DocsNotFoundError(FileNotFoundError):
    """The docs checkout is missing; it needs fetching first."""


@dataclass(frozen=True)
class Page:
    path: str
    section: str
    title: str
    description: str
    url: str
    source_file: Path = field(repr=False, compare=False)


@dataclass
class Hit:
    path: str
    title: str
    section: str
    url: str
    score: float
    snippet: str


@dataclass
class PageRef:
    path: str
    title: str


@dataclass
class Section:
    name: str
    pages: list[PageRef]


# --------------------------------------------------------------------------- paths


def find_repo_root(start: Path | None = None) -> Path:
    """Return the nearest ancestor of ``start`` (default: this file) holding pyproject.toml."""
    here = (start or Path(__file__)).resolve()
    for candidate in (here, *here.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    raise FileNotFoundError(f"No pyproject.toml above {here}")


def default_docs_dir(version: str, repo_root: Path | None = None) -> Path:
    """Where the fetch script puts the docs for ``version``."""
    return (repo_root or find_repo_root()) / ".cache" / "fastmcp-docs" / f"v{version}"


def normalize_path(path: str) -> str:
    """Turn a page reference (path, .md/.mdx file, docs URL, GitHub URL) into an index key.

    >>> normalize_path("https://gofastmcp.com/docs/servers/tools.md#tool")
    'servers/tools'
    """
    s = path.strip()
    s = re.sub(r"^https?://(www\.)?gofastmcp\.com", "", s)
    s = re.sub(r"^https?://github\.com/PrefectHQ/fastmcp/blob/[^/]+/", "", s)
    s = s.split("#", 1)[0].split("?", 1)[0]
    s = s.replace("\\", "/").strip("/")
    s = s.removeprefix("docs/")
    if not s.startswith(f"{EXAMPLES_SECTION}/"):
        for suffix in (".mdx", ".md"):
            if s.endswith(suffix):
                s = s[: -len(suffix)]
                break
    return s


# --------------------------------------------------------------------------- MDX

_FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_FENCE = re.compile(r"^\s*(```|~~~)")
_INLINE_CODE = re.compile(r"(`[^`\n]*`)")
_IMPORT_EXPORT = re.compile(r"^(import\s.+\sfrom\s+['\"].+['\"];?|export\s+const\s.*)$")
_VERSION_BADGE = re.compile(r"<VersionBadge\s+version=[\"']([^\"']+)[\"']\s*/>")
_SUP = re.compile(r"<sup>.*?</sup>", re.DOTALL)
_COMPONENT = re.compile(r"<(/?)([A-Z][A-Za-z0-9]*)\b((?:[^>\"'{]|\"[^\"]*\"|'[^']*'|\{[^}]*\})*)>")
_ATTR = re.compile(r"(\w+)=(?:\"([^\"]*)\"|'([^']*)'|\{([^}]*)\})")
_BLANKS = re.compile(r"\n{3,}")


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Split YAML frontmatter from the body. Bad or missing frontmatter gives ``{}``."""
    match = _FRONTMATTER.match(text)
    if not match:
        return {}, text
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        meta = {}
    return (meta if isinstance(meta, dict) else {}), text[match.end() :]


def _attrs(raw: str) -> dict[str, str]:
    return {
        m.group(1): next(g for g in m.groups()[1:] if g is not None) for m in _ATTR.finditer(raw)
    }


def _component(match: re.Match) -> str:
    closing, tag, raw_attrs = match.group(1), match.group(2), match.group(3)
    if closing:
        return ""
    if tag in CALLOUTS:
        return f"**{tag}:** "
    attrs = _attrs(raw_attrs)
    if tag in FIELD_TAGS:
        name = next((attrs[a] for a in FIELD_NAME_ATTRS if a in attrs), "")
        kind = attrs.get("type")
        return f"**{name}**" + (f" (`{kind}`)" if kind else "") + ": "
    label = attrs.get("title") or attrs.get("label")
    return f"**{label}**" if label else ""


def _clean_prose(chunk: str) -> str:
    lines = [ln for ln in chunk.split("\n") if not _IMPORT_EXPORT.match(ln.strip())]
    chunk = "\n".join(lines)
    parts = _INLINE_CODE.split(chunk)
    for i in range(0, len(parts), 2):  # even parts are outside inline code
        part = _VERSION_BADGE.sub(r"*New in version \1*", parts[i])
        part = _SUP.sub("", part)
        parts[i] = _COMPONENT.sub(_component, part)
    return "".join(parts)


def clean_mdx(body: str) -> str:
    """Turn a Mintlify MDX body into plain markdown. Code fences pass through untouched."""
    out: list[str] = []
    prose: list[str] = []
    fence: str | None = None
    for line in body.split("\n"):
        marker = _FENCE.match(line)
        if fence is None:
            if marker:
                out.append(_clean_prose("\n".join(prose)))
                prose = []
                fence = marker.group(1)
                out.append(line)
            else:
                prose.append(line)
        else:
            out.append(line)
            if marker and marker.group(1) == fence:
                fence = None
    out.append(_clean_prose("\n".join(prose)))
    text = "\n".join(part for part in out if part is not None)
    return _BLANKS.sub("\n\n", text).strip() + "\n"


# --------------------------------------------------------------------------- BM25


def tokenize(text: str) -> list[str]:
    """NFKC-casefolded alphanumeric tokens of 2+ chars (same rule as FastMCP's tool search)."""
    return re.findall(r"[^\W_]{2,}", unicodedata.normalize("NFKC", text).casefold())


class BM25:
    """Okapi BM25 over pre-tokenized documents (modelled on fastmcp's private ``_BM25Index``)."""

    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.n = len(documents)
        self.lengths = [len(d) for d in documents]
        self.avg_len = sum(self.lengths) / self.n if self.n else 0.0
        self.tf: list[dict[str, int]] = []
        self.df: dict[str, int] = {}
        for doc in documents:
            counts: dict[str, int] = {}
            for token in doc:
                counts[token] = counts.get(token, 0) + 1
            for token in counts:
                self.df[token] = self.df.get(token, 0) + 1
            self.tf.append(counts)

    def scores(self, query: str) -> list[float]:
        result = [0.0] * self.n
        for token in set(tokenize(query)):
            df = self.df.get(token)
            if not df:
                continue
            idf = math.log((self.n - df + 0.5) / (df + 0.5) + 1.0)
            for i, counts in enumerate(self.tf):
                tf = counts.get(token)
                if tf:
                    norm = self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg_len)
                    result[i] += idf * tf * (self.k1 + 1) / (tf + norm)
        return result


# --------------------------------------------------------------------------- loading


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _api_title(body: str, fallback: str) -> str:
    match = re.search(r"^#\s+`([^`]+)`", body, re.MULTILINE)
    return match.group(1) if match else fallback


def load_manifest(root: Path) -> dict:
    manifest = root / "MANIFEST.json"
    if manifest.is_file():
        return json.loads(_read(manifest))
    return {}


def load_pages(root: Path) -> list[Page]:
    """All v4 doc pages and examples under a checkout, sorted by path."""
    docs_dir = root / "docs"
    if not docs_dir.is_dir():
        raise DocsNotFoundError(f"No docs/ folder in {root}")
    version = load_manifest(root).get("version")
    ref = f"v{version}" if version else "main"
    pages: list[Page] = []
    for file in docs_dir.rglob("*.mdx"):
        rel = file.relative_to(docs_dir).with_suffix("").as_posix()
        top = rel.split("/", 1)[0]
        if top in SKIP_DIRS:
            continue
        meta, body = split_frontmatter(_read(file))
        section = top if "/" in rel else "general"
        title = str(meta.get("title") or rel.rsplit("/", 1)[-1])
        if section == API_SECTION:
            title = _api_title(body, title)
        pages.append(
            Page(
                path=rel,
                section=section,
                title=title,
                description=str(meta.get("description") or ""),
                url=DOCS_URL + rel,
                source_file=file,
            )
        )
    examples_dir = root / EXAMPLES_SECTION
    if examples_dir.is_dir():
        for file in examples_dir.rglob("*"):
            if file.is_file() and file.suffix in EXAMPLE_SUFFIXES:
                rel = file.relative_to(examples_dir).as_posix()
                pages.append(
                    Page(
                        path=f"{EXAMPLES_SECTION}/{rel}",
                        section=EXAMPLES_SECTION,
                        title=rel,
                        description="",
                        url=REPO_BLOB_URL.format(ref=ref) + rel,
                        source_file=file,
                    )
                )
    return sorted(pages, key=lambda p: p.path)


def _snippet(text: str, query: str, width: int = 200) -> str:
    flat = " ".join(text.split())
    lower = flat.casefold()
    positions = [p for t in tokenize(query) if (p := lower.find(t)) >= 0]
    start = max(0, min(positions) - width // 3) if positions else 0
    snippet = flat[start : start + width]
    return ("…" if start else "") + snippet + ("…" if start + width < len(flat) else "")


class DocsIndex:
    """Searchable, readable view of one docs checkout."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.manifest = load_manifest(self.root)
        self.pages = load_pages(self.root)
        self.by_path = {p.path: p for p in self.pages}
        self._bodies = {p.path: self._body(p) for p in self.pages}
        self._bm25 = BM25([tokenize(self._search_text(p)) for p in self.pages])

    def _body(self, page: Page) -> str:
        text = _read(page.source_file)
        if page.section == EXAMPLES_SECTION:
            return text
        return clean_mdx(split_frontmatter(text)[1])

    def _search_text(self, page: Page) -> str:
        # Repeat title and description so they weigh more than body text.
        boost = f"{page.title} {page.path.replace('/', ' ').replace('-', ' ')}"
        return f"{boost} {boost} {boost} {page.description} {page.description} {self._bodies[page.path]}"

    def search(
        self, query: str, limit: int = 5, section: str | None = None, include_api: bool = False
    ) -> list[Hit]:
        """Top pages for ``query``. API reference pages are skipped unless asked for."""
        scores = self._bm25.scores(query)
        ranked = sorted(range(len(self.pages)), key=lambda i: scores[i], reverse=True)
        hits: list[Hit] = []
        for i in ranked:
            page = self.pages[i]
            if scores[i] <= 0 or len(hits) >= limit:
                break
            if section is not None and page.section != section:
                continue
            if section is None and not include_api and page.section == API_SECTION:
                continue
            hits.append(
                Hit(
                    path=page.path,
                    title=page.title,
                    section=page.section,
                    url=page.url,
                    score=round(scores[i], 3),
                    snippet=_snippet(self._bodies[page.path], query),
                )
            )
        return hits

    def resolve(self, path: str) -> Page:
        """The page for a reference, or a KeyError naming close matches."""
        key = normalize_path(path)
        page = self.by_path.get(key)
        if page is None:
            close = difflib.get_close_matches(key, self.by_path, n=3)
            hint = f" Did you mean: {', '.join(close)}?" if close else ""
            raise KeyError(f"Unknown page {path!r}.{hint}")
        return page

    def read(self, path: str, raw: bool = False) -> str:
        """Cleaned markdown for a page (with a title header), or its raw source."""
        page = self.resolve(path)
        if raw or page.section == EXAMPLES_SECTION:
            return _read(page.source_file)
        header = f"# {page.title}\n\n" + (f"{page.description}\n\n" if page.description else "")
        return header + f"Source: {page.url}\n\n" + self._bodies[page.path]

    def sections(self, include_api: bool = False) -> list[Section]:
        """Nav groups from docs.json (v4), plus examples (and the API reference if asked)."""
        result = self._nav_sections()
        if not result:  # no usable docs.json: group by top-level folder
            groups: dict[str, list[PageRef]] = {}
            for p in self.pages:
                if p.section not in (API_SECTION, EXAMPLES_SECTION):
                    groups.setdefault(p.section, []).append(PageRef(p.path, p.title))
            result = [Section(name, refs) for name, refs in groups.items()]
        extra = [EXAMPLES_SECTION] + ([API_SECTION] if include_api else [])
        for name in extra:
            refs = [PageRef(p.path, p.title) for p in self.pages if p.section == name]
            if refs:
                result.append(Section(name, refs))
        return result

    def _nav_sections(self) -> list[Section]:
        nav_file = self.root / "docs" / "docs.json"
        if not nav_file.is_file():
            return []
        versions = json.loads(_read(nav_file)).get("navigation", {}).get("versions", [])
        nav = next(
            (v for v in versions if v.get("version") == "v4"), versions[0] if versions else {}
        )
        sections: list[Section] = []

        def collect(items: list) -> list[PageRef]:
            refs: list[PageRef] = []
            for item in items:
                if isinstance(item, str) and item in self.by_path:
                    refs.append(PageRef(item, self.by_path[item].title))
                elif isinstance(item, dict) and isinstance(item.get("pages"), list):
                    refs.extend(collect(item["pages"]))
            return refs

        for dropdown in nav.get("dropdowns", []):
            for group in dropdown.get("groups", []):
                refs = collect(group.get("pages", []))
                if refs:
                    sections.append(Section(group.get("group", "?"), refs))
        return sections
