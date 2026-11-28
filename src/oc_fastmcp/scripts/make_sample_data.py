"""Generate the seeded synthetic sample datasets in data/.

Run: uv run python -m oc_fastmcp.scripts.make_sample_data [OUT_DIR]

The output is deterministic (fixed seed), so re-running reproduces the committed files.
- people.csv: 200 employees (a few blank cities, so null counts show up).
- sales.csv: 1000 orders in 2025, each made by someone in the Sales department.
"""

from __future__ import annotations

import csv
import random
import sys
from datetime import date, timedelta
from pathlib import Path

from oc_fastmcp.lib.paths import find_repo_root

SEED = 42
N_PEOPLE = 200
N_SALES = 1000

FIRST = [
    "Aaliyah",
    "Adrian",
    "Aiden",
    "Alana",
    "Alex",
    "Amara",
    "Ana",
    "Andre",
    "Anika",
    "Brian",
    "Caleb",
    "Chen",
    "Chloe",
    "Daniel",
    "Diana",
    "Elena",
    "Ethan",
    "Fatima",
    "Grace",
    "Hana",
    "Ian",
    "Isabel",
    "Jonah",
    "Jordan",
    "Kai",
    "Lena",
    "Liam",
    "Maya",
    "Mei",
    "Nathan",
    "Noah",
    "Olivia",
    "Omar",
    "Priya",
    "Ravi",
    "Sara",
    "Sean",
    "Sofia",
    "Tomas",
    "Zoe",
]
LAST = [
    "Abbott",
    "Brennan",
    "Castillo",
    "Chandra",
    "Dawson",
    "Evans",
    "Fischer",
    "Garcia",
    "Hansen",
    "Ito",
    "Jensen",
    "Khan",
    "Larsen",
    "Lopez",
    "Martin",
    "Nakamura",
    "Novak",
    "Okafor",
    "Patel",
    "Quinn",
    "Rossi",
    "Santos",
    "Schmidt",
    "Silva",
    "Tan",
    "Turner",
    "Ueda",
    "Varga",
    "Walker",
    "Wong",
]
CITIES = ["London", "Manchester", "Leeds", "Bristol", "Glasgow", "Cardiff", "Belfast"]
DEPARTMENTS = {  # name: (weight, salary low, salary high)
    "Engineering": (5, 55_000, 120_000),
    "Sales": (4, 32_000, 85_000),
    "Marketing": (2, 35_000, 80_000),
    "Finance": (2, 40_000, 95_000),
    "Support": (3, 26_000, 48_000),
    "HR": (1, 30_000, 65_000),
}
REGIONS = ["North", "South", "East", "West"]
PRODUCTS = [  # (product, category, unit price)
    ("Laptop", "Hardware", 1199.0),
    ("Monitor", "Hardware", 249.0),
    ("Keyboard", "Accessories", 59.0),
    ("Mouse", "Accessories", 29.0),
    ("Headset", "Accessories", 89.0),
    ("Docking Station", "Hardware", 179.0),
    ("Cloud Backup", "Software", 120.0),
    ("Office Suite", "Software", 99.0),
    ("Antivirus", "Software", 45.0),
    ("Support Plan", "Services", 300.0),
]

PEOPLE_COLUMNS = ["id", "name", "department", "city", "salary", "hired", "active"]
SALES_COLUMNS = [
    "order_id",
    "person_id",
    "date",
    "region",
    "product",
    "category",
    "quantity",
    "unit_price",
    "amount",
]


def people_rows(rng: random.Random) -> list[dict]:
    names = list(DEPARTMENTS)
    weights = [w for w, _, _ in DEPARTMENTS.values()]
    start, span = date(2015, 1, 1), (date(2025, 12, 31) - date(2015, 1, 1)).days
    rows = []
    for i in range(1, N_PEOPLE + 1):
        dept = rng.choices(names, weights)[0]
        _, low, high = DEPARTMENTS[dept]
        rows.append(
            {
                "id": i,
                "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
                "department": dept,
                "city": "" if rng.random() < 0.04 else rng.choice(CITIES),
                "salary": round(rng.randint(low, high), -2),
                "hired": (start + timedelta(days=rng.randrange(span))).isoformat(),
                "active": "true" if rng.random() < 0.88 else "false",
            }
        )
    return rows


def sales_rows(rng: random.Random, people: list[dict]) -> list[dict]:
    sellers = [p["id"] for p in people if p["department"] == "Sales"]
    start = date(2025, 1, 1)
    rows = []
    for i in range(1, N_SALES + 1):
        product, category, price = rng.choice(PRODUCTS)
        quantity = rng.randint(1, 20)
        rows.append(
            {
                "order_id": i,
                "person_id": rng.choice(sellers),
                "date": (start + timedelta(days=rng.randrange(365))).isoformat(),
                "region": rng.choice(REGIONS),
                "product": product,
                "category": category,
                "quantity": quantity,
                "unit_price": f"{price:.2f}",
                "amount": f"{quantity * price:.2f}",
            }
        )
    rows.sort(key=lambda r: (r["date"], r["order_id"]))
    for i, row in enumerate(rows, start=1):  # order ids follow date order
        row["order_id"] = i
    return rows


def _write(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def generate(out_dir: Path) -> dict[str, Path]:
    """Write people.csv and sales.csv into ``out_dir`` and return their paths."""
    rng = random.Random(SEED)
    people = people_rows(rng)
    sales = sales_rows(rng, people)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {"people": out_dir / "people.csv", "sales": out_dir / "sales.csv"}
    _write(paths["people"], PEOPLE_COLUMNS, people)
    _write(paths["sales"], SALES_COLUMNS, sales)
    return paths


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    out_dir = Path(args[0]) if args else find_repo_root() / "data"
    for name, path in generate(out_dir).items():
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()
