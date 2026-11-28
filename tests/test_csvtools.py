"""Tests for the CSV toolkit library against a small hand-made dataset."""

import os

import pytest

from oc_fastmcp.lib import csvtools as t
from oc_fastmcp.lib.csvtools import CsvToolsError
from oc_fastmcp.lib.paths import find_repo_root

pytestmark = pytest.mark.usefixtures("csv_data")


def where(*conds):
    return [dict(zip(("column", "op", "value"), c, strict=False)) for c in conds]


def test_list_datasets_only_top_level_csv():
    assert t.list_datasets() == [
        {
            "name": "staff",
            "rows": 5,
            "columns": ["id", "name", "dept", "salary", "rate", "start", "active", "city"],
        }
    ]


def test_describe_infers_types_and_nulls():
    cols = {c["name"]: (c["type"], c["nulls"]) for c in t.describe("staff")["columns"]}
    assert cols == {
        "id": ("int", 0),
        "name": ("str", 0),
        "dept": ("str", 0),
        "salary": ("int", 0),
        "rate": ("float", 1),
        "start": ("date", 0),
        "active": ("bool", 0),
        "city": ("str", 1),
    }


@pytest.mark.parametrize(
    ("conds", "expected"),
    [
        ((("city", "eq", "LONDON"),), 2),  # text compare ignores case
        ((("city", "ne", "Leeds"),), 2),  # the null city fails ne
        ((("salary", "gt", "70000"),), 2),  # string value coerced to int
        ((("salary", "ge", 70000),), 3),
        ((("salary", "lt", 50000),), 1),
        ((("salary", "le", 50000),), 2),
        ((("rate", "gt", 1.5),), 2),  # the null rate fails gt
        ((("start", "ge", "2021-01-01"),), 2),  # ISO dates compare as text
        ((("name", "contains", "AN"),), 4),
        ((("name", "startswith", "b"),), 1),
        ((("dept", "in", ["sales", "HR"]),), 3),
        ((("active", "eq", "true"),), 4),  # TRUE / true both parse as bools
        ((("active", "eq", False),), 1),
        ((("city", "is_null"),), 1),
        ((("rate", "not_null"),), 4),
        ((("dept", "eq", "Eng"), ("salary", "gt", 100000)), 1),  # AND
    ],
)
def test_count_filter_ops(conds, expected):
    assert t.count("staff", where(*conds)) == expected


def test_count_without_filter():
    assert t.count("staff") == 5
    assert t.count("staff", []) == 5


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda: t.describe("missing"), "Unknown dataset 'missing'. Available: staff"),
        (lambda: t.describe("../staff"), "Unknown dataset"),
        (lambda: t.describe("local/big"), "Unknown dataset"),
        (lambda: t.count("staff", where(("nope", "eq", 1))), "Columns: id, name"),
        (lambda: t.count("staff", where(("id", "like", 1))), "Unknown op 'like'"),
        (lambda: t.count("staff", [{"column": "id", "op": "eq"}]), "needs a 'value'"),
        (lambda: t.count("staff", [{"column": "id"}]), "needs 'column' and 'op'"),
        (lambda: t.count("staff", where(("dept", "in", "Sales"))), "needs a list"),
        (lambda: t.count("staff", where(("salary", "gt", "lots"))), "does not fit int"),
        (lambda: t.count("staff", where(("active", "eq", "maybe"))), "does not fit bool"),
        (lambda: t.group_by("staff", "dept", "mean"), "needs a numeric `column`"),
        (lambda: t.group_by("staff", "dept", "mean", "name"), "Numeric columns: id, salary, rate"),
        (lambda: t.compare_groups("staff", "dept", "city"), "not numeric"),
        (lambda: t.search_by_name("staff", "(", mode="regex"), "Invalid regex"),
        (lambda: t.search_by_name("staff", "a", mode="fuzzy"), "Unknown mode"),
        (lambda: t.filter_rows("staff", columns=["nope"]), "Unknown column 'nope'"),
    ],
)
def test_errors_are_helpful(call, message):
    with pytest.raises(CsvToolsError, match=message.replace("(", r"\(")):
        call()


def test_column_stats_numeric_and_text():
    salary = t.column_stats("staff", "salary")
    assert salary == {
        "column": "salary",
        "type": "int",
        "count": 5,
        "nulls": 0,
        "distinct": 5,
        "min": 40000,
        "max": 110000,
        "mean": 72000.0,
        "median": 70000,
        "stdev": 28635.64,
        "most_common": [],
    }
    rate = t.column_stats("staff", "rate")
    assert (rate["count"], rate["nulls"], rate["mean"]) == (4, 1, 1.75)
    dept = t.column_stats("staff", "dept")
    assert dept["mean"] is None and dept["most_common"][0] in (
        {"value": "Sales", "count": 2},
        {"value": "Eng", "count": 2},
    )
    sales_only = t.column_stats("staff", "salary", where(("dept", "eq", "sales")))
    assert (sales_only["count"], sales_only["mean"]) == (2, 60000.0)


def test_search_by_name_modes_and_limit():
    found = t.search_by_name("staff", "an")
    assert found["total"] == 4
    assert [r["name"] for r in found["rows"]] == ["Ana Lopez", "Brian Tan", "Dana Ito", "Ethan Kai"]
    assert t.search_by_name("staff", "chen wong", mode="exact")["rows"][0]["id"] == 3
    assert t.search_by_name("staff", "^[ab]", mode="regex")["total"] == 2
    assert t.search_by_name("staff", "leeds", column="city")["total"] == 2
    limited = t.search_by_name("staff", "an", limit=1)
    assert limited["total"] == 4 and len(limited["rows"]) == 1


def test_filter_rows_columns_and_limit():
    result = t.filter_rows("staff", where(("dept", "eq", "Eng")), columns=["name", "salary"])
    assert result == {
        "total": 2,
        "rows": [{"name": "Chen Wong", "salary": 90000}, {"name": "Dana Ito", "salary": 110000}],
    }
    assert len(t.filter_rows("staff", limit=2)["rows"]) == 2
    row = t.filter_rows("staff", limit=1)["rows"][0]
    assert row == {
        "id": 1,
        "name": "Ana Lopez",
        "dept": "Sales",
        "salary": 50000,
        "rate": 1.5,
        "start": "2020-01-01",
        "active": True,
        "city": "Leeds",
    }


def test_group_by():
    assert t.group_by("staff", "dept") == [
        {"group": "Eng", "value": 2},
        {"group": "Sales", "value": 2},
        {"group": "HR", "value": 1},
    ]
    assert t.group_by("staff", "dept", "mean", "salary") == [
        {"group": "Eng", "value": 100000.0},
        {"group": "Sales", "value": 60000.0},
        {"group": "HR", "value": 40000.0},
    ]
    assert t.group_by("staff", "city", "sum", "salary")[-1] == {"group": None, "value": 70000}
    leeds = t.group_by("staff", "dept", "max", "salary", where(("city", "eq", "leeds")))
    assert leeds == [{"group": "Sales", "value": 50000}, {"group": "HR", "value": 40000}]


def test_top_n():
    assert [r["id"] for r in t.top_n("staff", "salary", 2)] == [4, 3]
    assert [r["id"] for r in t.top_n("staff", "salary", 2, ascending=True)] == [5, 1]
    assert [r["id"] for r in t.top_n("staff", "rate", 10)] == [3, 2, 1, 5]  # null skipped


def test_profile_dataset():
    profile = t.profile_dataset("staff", sample=2)
    assert profile["name"] == "staff" and profile["rows"] == 5
    assert [c["column"] for c in profile["columns"]] == [
        "id", "name", "dept", "salary", "rate", "start", "active", "city",
    ]  # fmt: skip
    assert profile["columns"][3] == t.column_stats("staff", "salary")
    assert len(profile["sample"]) == 2


def test_find_and_summarise():
    summary = t.find_and_summarise("staff", "an")
    assert summary["matches"] == 4 and len(summary["sample"]) == 4
    stats = {s["column"]: s for s in summary["stats"]}
    assert set(stats) == {"id", "salary", "rate"}
    assert stats["salary"]["mean"] == 67500.0  # 50k, 70k, 110k, 40k


def test_compare_groups():
    result = t.compare_groups("staff", "dept", "salary")
    assert [g["group"] for g in result["groups"]] == ["Eng", "Sales", "HR"]
    assert result["groups"][0] == {
        "group": "Eng",
        "count": 2,
        "mean": 100000.0,
        "median": 100000.0,
        "min": 90000,
        "max": 110000,
    }
    assert result["overall"]["count"] == 5 and result["overall"]["mean"] == 72000.0


def test_reload_when_file_changes(csv_data):
    assert t.count("staff") == 5
    path = csv_data / "staff.csv"
    path.write_text(path.read_text() + "6,Fay Ng,HR,45000,1.2,2023-01-01,true,Leeds\n")
    stat = path.stat()
    os.utime(path, (stat.st_atime, stat.st_mtime + 5))
    assert t.count("staff") == 6


def test_default_data_dir(monkeypatch):
    monkeypatch.delenv(t.DATA_DIR_ENV)
    assert t.data_dir() == find_repo_root() / "data"


def test_all_lists_the_tool_functions():
    assert all(callable(getattr(t, name)) for name in t.__all__)
    assert len(t.__all__) == 11
    assert "data_dir" not in t.__all__ and "CsvToolsError" not in t.__all__
