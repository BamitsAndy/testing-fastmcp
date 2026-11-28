"""Skills over MCP: serves agent skills (SKILL.md folders) through FastMCP 4.2's Skills extension.

Run: uv run fastmcp list src/oc_fastmcp/servers/skills_server.py --skills
     uv run python -m oc_fastmcp.servers.skills_server   (stdio, from any cwd)

- Static skills: every folder below ``src/oc_fastmcp/skills_served/`` (``csv-analysis``), served
  by ``SkillsDirectoryProvider`` as ``skill://<name>/<file>`` resources and ``skills/list`` entries.
- Dynamic skill: ``csv-datasets``, rebuilt on every request from the datasets in
  ``$OC_FASTMCP_DATA_DIR`` (or ``<repo>/data``) by ``DatasetSkillsProvider``.
- ``OC_FASTMCP_SKILLS_RELOAD=1`` re-reads the skill folders on every request while you edit them.
"""

import json
import os
from collections.abc import Sequence
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.skills import Skill
from fastmcp.skills.provider import SkillCatalogProvider, SkillsDirectoryProvider

from oc_fastmcp.lib import csvtools

SKILLS_DIR = Path(__file__).resolve().parents[1] / "skills_served"
RELOAD_ENV = "OC_FASTMCP_SKILLS_RELOAD"


class DatasetSkillsProvider(SkillCatalogProvider):
    """Serve a ``csv-datasets`` skill describing the CSV datasets that exist right now.

    ``load_skills`` runs once per MCP request, so adding a CSV to the data folder shows up on the
    next request without a restart.
    """

    async def load_skills(self) -> Sequence[Skill]:
        schemas = [csvtools.describe(info["name"]) for info in csvtools.list_datasets()]
        lines = [
            "# Available CSV datasets",
            "",
            "Generated from the data folder when this skill is read. Use it with the",
            "`csv-analysis` skill. Full schemas are in `schemas.json`.",
            "",
            "| Dataset | Rows | Columns (type) |",
            "|---|---|---|",
        ]
        for schema in schemas:
            cols = ", ".join(f"{c['name']} ({c['type']})" for c in schema["columns"])
            lines.append(f"| {schema['name']} | {schema['rows']} | {cols} |")
        if not schemas:
            lines.append("| (none) | 0 | |")
        return [
            Skill(
                name="csv-datasets",
                description=(
                    "Which CSV datasets the csv MCP server can query, with row counts and "
                    "column types. Read before choosing a dataset or column."
                ),
                instructions="\n".join(lines) + "\n",
                files={"schemas.json": json.dumps(schemas, indent=2) + "\n"},
            )
        ]


def build_skills_server(
    root: str | os.PathLike[str] = SKILLS_DIR, *, reload: bool = False, dynamic: bool = True
) -> FastMCP:
    """Build a server for the skill folders below ``root``, plus the dynamic dataset skill.

    Raises ``FileNotFoundError`` if ``root`` is not a directory: ``SkillsDirectoryProvider`` would
    silently serve no skills. An invalid skill folder raises ``ValueError`` (from the provider).
    """
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"Skills root {root} is not a directory")
    providers = [SkillsDirectoryProvider(root, reload=reload)]
    if dynamic:
        providers.append(DatasetSkillsProvider())
    return FastMCP(
        "skills",
        instructions=(
            "Agent skills for this project's MCP servers. Read skill://csv-analysis/SKILL.md "
            "before using the csv tools, and skill://csv-datasets/SKILL.md for the datasets."
        ),
        providers=providers,
    )


mcp = build_skills_server(reload=os.environ.get(RELOAD_ENV) == "1")


if __name__ == "__main__":
    mcp.run()
