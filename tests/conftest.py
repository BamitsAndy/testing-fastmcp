"""Shared fixtures."""

from pathlib import Path

import pytest

from oc_fastmcp.lib import csvtools

STAFF_CSV = """\
id,name,dept,salary,rate,start,active,city
1,Ana Lopez,Sales,50000,1.5,2020-01-01,true,Leeds
2,Brian Tan,Sales,70000,2.0,2021-06-01,false,
3,Chen Wong,Eng,90000,2.5,2019-03-15,true,London
4,Dana Ito,Eng,110000,,2022-11-30,true,london
5,Ethan Kai,HR,40000,1.0,2018-07-07,TRUE,Leeds
"""


@pytest.fixture
def csv_data(tmp_path, monkeypatch) -> Path:
    """A data folder with one small dataset, ``staff``, selected via the env var."""
    (tmp_path / "staff.csv").write_text(STAFF_CSV, encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a dataset", encoding="utf-8")
    (tmp_path / "local").mkdir()
    (tmp_path / "local" / "big.csv").write_text("a\n1\n", encoding="utf-8")  # not top-level
    monkeypatch.setenv(csvtools.DATA_DIR_ENV, str(tmp_path))
    return tmp_path
