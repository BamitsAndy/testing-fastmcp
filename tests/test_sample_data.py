"""The committed sample data is exactly what the seeded generator produces."""

import csv

from oc_fastmcp.lib.paths import find_repo_root
from oc_fastmcp.scripts.make_sample_data import N_PEOPLE, N_SALES, generate

DATA = find_repo_root() / "data"


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.reader(f))  # compare parsed rows, not bytes (line endings may differ)


def test_generator_reproduces_committed_files(tmp_path):
    for name, path in generate(tmp_path).items():
        assert read(path) == read(DATA / f"{name}.csv"), f"{name}.csv is out of date"


def test_shape_and_links(tmp_path):
    paths = generate(tmp_path)
    people, sales = read(paths["people"]), read(paths["sales"])
    assert len(people) == N_PEOPLE + 1 and len(sales) == N_SALES + 1
    sellers = {row[0] for row in people[1:] if row[2] == "Sales"}
    assert {row[1] for row in sales[1:]} <= sellers  # every order made by a Sales person
    assert [row[0] for row in sales[1:]] == [str(i) for i in range(1, N_SALES + 1)]
    assert any(row[3] == "" for row in people[1:])  # some blank cities
