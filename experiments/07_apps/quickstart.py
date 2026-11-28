"""Experiment 1: the FastMCP Apps quickstart (reactive team directory), as in the docs.

Run: uv run fastmcp dev apps experiments/07_apps/quickstart.py --no-reload
Source: https://gofastmcp.com/docs/apps/quickstart ("Make it reactive"). The docs elide most
members; the seven from the first quickstart version are filled in with email and projects.
"""

from collections import Counter

from fastmcp import FastMCP
from prefab_ui.actions import SetState
from prefab_ui.app import PrefabApp
from prefab_ui.components import (
    H3,
    Badge,
    Card,
    CardContent,
    CardHeader,
    Column,
    DataTable,
    DataTableColumn,
    Grid,
    Row,
    Small,
    Text,
)
from prefab_ui.components.charts import PieChart
from prefab_ui.components.control_flow import If
from prefab_ui.rx import STATE, Rx

mcp = FastMCP("My First App")


def _member(name: str, role: str, office: str, projects: int) -> dict:
    email = name.split()[0].lower() + "@company.com"
    return {"name": name, "role": role, "office": office, "email": email, "projects": projects}


MEMBERS = [
    _member("Alice Chen", "Staff Engineer", "San Francisco", 3),
    _member("Bob Martinez", "Lead Designer", "New York", 5),
    _member("Carol Johnson", "Senior Engineer", "London", 2),
    _member("David Kim", "Product Manager", "San Francisco", 4),
    _member("Eva Mueller", "Engineer", "Berlin", 1),
    _member("Frank Lee", "Data Scientist", "San Francisco", 2),
    _member("Grace Park", "Engineering Manager", "New York", 6),
]

OFFICE_COUNTS = [
    {"office": o, "count": c} for o, c in Counter(m["office"] for m in MEMBERS).items()
]


@mcp.tool(app=True)
def team_directory() -> PrefabApp:
    """Browse the team directory."""
    with PrefabApp(state={"selected": None}) as app, Column(gap=4, css_class="p-6"):
        with Grid(columns=[1, 2], gap=4):
            PieChart(
                data=OFFICE_COUNTS,
                data_key="count",
                name_key="office",
                show_legend=True,
            )
            DataTable(
                columns=[
                    DataTableColumn(key="name", header="Name", sortable=True),
                    DataTableColumn(key="role", header="Role", sortable=True),
                    DataTableColumn(key="office", header="Office", sortable=True),
                ],
                rows=MEMBERS,
                search=True,
                on_row_click=SetState("selected", Rx("$event")),
            )

        with If(STATE.selected), Card():
            with CardHeader(), Row(gap=2, align="center"):
                H3(Rx("selected.name"))
                Badge(Rx("selected.office"))
            with CardContent(), Grid(columns=3, gap=4):
                with Column(gap=0):
                    Small("Role")
                    Text(Rx("selected.role"))
                with Column(gap=0):
                    Small("Email")
                    Text(Rx("selected.email"))
                with Column(gap=0):
                    Small("Active Projects")
                    Text(Rx("selected.projects"))

    return app
