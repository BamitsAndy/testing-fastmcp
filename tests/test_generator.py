"""Tests for the module → MCP tool generator (offline)."""

import importlib.util
import math
import statistics
import types
from collections import namedtuple
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.transforms import ToolTransform
from fastmcp.tools.tool_transform import ArgTransformConfig, ToolTransformConfig

from oc_fastmcp.generator import ModuleProvider, build_server, coerce_result
from oc_fastmcp.generator.__main__ import main as cli_main
from oc_fastmcp.servers import csv_generated, csv_server, math_generated, statistics_generated

SAMPLE_SOURCE = '''
"""A synthetic module for generator tests."""

def add(a: int, b: int = 1) -> int:
    """Add two numbers.

    Args:
        a: First number.
        b: Second number.
    """
    return a + b

def scale(values, factor=2.0, *, offset=None):
    """Scale values.

    More detail here.
    """
    return [v * factor + (offset or 0) for v in values]

def diff(x, y, /):
    """x minus y."""
    return x - y

def pick(a, b=10, /, c=0):
    return [a, b, c]

def total(*numbers):
    return sum(numbers)

def fail(n: int) -> int:
    """Always fails."""
    raise ValueError(f"bad n: {n}")

def _private():
    pass

class Thing:
    pass
'''


@pytest.fixture
def sample(tmp_path) -> types.ModuleType:
    path = tmp_path / "sample_mod.py"
    path.write_text(SAMPLE_SOURCE, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("sample_mod", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def tools_of(mcp: FastMCP) -> dict:
    async with Client(mcp) as client:
        return {t.name: t for t in await client.list_tools()}


async def call(mcp: FastMCP, name: str, args: dict):
    async with Client(mcp) as client:
        return await client.call_tool(name, args)


# --------------------------------------------------------------------------- discovery


def test_discovery_skips_private_classes_and_variadics(sample):
    provider = ModuleProvider(sample)
    assert [p.name for p in provider.plans] == ["add", "scale", "diff", "pick", "fail"]
    assert provider.skipped == {"total": "variadic parameter *numbers (MCP needs named arguments)"}


def test_all_is_used_and_non_functions_are_reported(sample):
    sample.__all__ = ["add", "Thing"]
    provider = ModuleProvider(sample)
    assert [p.name for p in provider.plans] == ["add"]
    assert provider.skipped == {"Thing": "not a function (type)"}


def test_include_exclude_prefix(sample):
    provider = ModuleProvider(sample, include=["a*", "s*", "d*"], exclude=["sc*"], prefix="m_")
    assert [p.name for p in provider.plans] == ["m_add", "m_diff"]
    assert [p.source for p in provider.plans] == ["add", "diff"]


def test_bad_overrides_fail_fast(sample):
    with pytest.raises(ValueError, match="not generated"):
        ModuleProvider(sample, overrides={"nope": {"name": "x"}})
    with pytest.raises(ValueError, match="unknown parameters"):
        ModuleProvider(sample, overrides={"add": {"params": {"zzz": int}}})


def test_module_by_import_path():
    assert ModuleProvider("statistics", include=["mean"]).plans[0].source == "mean"


# --------------------------------------------------------------------------- types


def test_typed_function_is_not_synthesised(sample):
    plan = ModuleProvider(sample, include=["add"]).plans[0]
    assert not plan.synthesised
    assert plan.params == {"a": int, "b": int} and plan.returns is int


def test_type_resolution_order(sample):
    provider = ModuleProvider(
        sample,
        include=["scale"],
        type_hints={"values": list[float]},
        overrides={"scale": {"params": {"factor": int}}},
    )
    plan = provider.plans[0]
    assert plan.synthesised
    assert plan.params == {"values": list[float], "factor": int, "offset": Any}
    assert plan.returns is Any
    assert provider.warnings == [
        "scale(offset): no type found, using Any",
        "scale: no return type, so no structured output",
    ]


def test_primitive_default_and_none_default(sample):
    plan = ModuleProvider(sample, include=["scale"], default_type=float).plans[0]
    assert plan.params["factor"] is float  # from the default 2.0
    assert plan.params["offset"] == float | None  # None default makes it optional
    assert plan.params["values"] is float  # default_type fallback


async def test_schema_and_descriptions(sample):
    mcp = build_server(sample, include=["add", "scale"], type_hints={"values": list[float]})
    tools = await tools_of(mcp)
    add = tools["add"].input_schema
    assert add["properties"]["a"] == {"type": "integer", "description": "First number."}
    assert tools["scale"].description.startswith("Scale values.\n\nMore detail here.")
    assert tools["scale"].input_schema["properties"]["values"]["type"] == "array"
    summary = await tools_of(build_server(sample, include=["scale"], description="summary"))
    assert summary["scale"].description == "Scale values."


async def test_positional_only_become_named(sample):
    mcp = build_server(sample, include=["diff", "pick"], default_type=int, default_return=Any)
    assert (await call(mcp, "diff", {"x": 10, "y": 3})).content[0].text == "7"
    pick = await call(mcp, "pick", {"a": 1, "c": 5})  # b's default fills the gap
    assert pick.content[0].text == "[1,10,5]"


async def test_errors_become_tool_errors(sample):
    mcp = build_server(sample, include=["fail"])
    with pytest.raises(ToolError, match="bad n: 3"):
        await call(mcp, "fail", {"n": 3})


def test_coerce_result():
    Point = namedtuple("Point", "x y")
    assert coerce_result(Point(1, (2, 3))) == {"x": 1, "y": [2, 3]}
    assert coerce_result([Fraction(1, 2), Decimal("0.25"), {1}]) == [0.5, 0.25, [1]]


def test_cli_prints_tools_and_skips(capsys):
    cli_main(["math", "--include", "sqrt", "--include", "gcd"])
    out = capsys.readouterr().out
    assert "math: 1 tools, 1 skipped" in out
    assert "sqrt(x: Any) -> Any  [synthesised]" in out
    assert "gcd: variadic parameter *integers" in out


# --------------------------------------------------------------------------- parity

SINGLE = ["list_datasets", "describe", "search_by_name", "count", "column_stats", "filter_rows",
          "group_by", "top_n"]  # fmt: skip
WORKFLOW = ["profile_dataset", "find_and_summarise", "compare_groups"]


async def test_generated_csv_matches_hand_wired_schemas():
    generated = await tools_of(csv_generated.mcp)
    hand = await tools_of(csv_server.mcp)
    assert set(generated) == set(hand)
    for name in SINGLE:
        g, h = generated[name], hand[name]
        assert g.description == h.description, name
        assert g.input_schema == h.input_schema, name
        assert g.output_schema == h.output_schema, name
        assert g.annotations == h.annotations, name
    for name in WORKFLOW:  # same inputs; the hand-wired ones add ctx (hidden) and progress
        assert generated[name].input_schema == hand[name].input_schema, name
        assert generated[name].output_schema == hand[name].output_schema, name


@pytest.mark.usefixtures("csv_data")
@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("list_datasets", {}),
        ("count", {"dataset": "staff", "where": [{"column": "dept", "op": "eq", "value": "Eng"}]}),
        ("column_stats", {"dataset": "staff", "column": "salary"}),
        ("search_by_name", {"dataset": "staff", "query": "an", "limit": 2}),
        ("group_by", {"dataset": "staff", "by": "dept", "agg": "mean", "column": "salary"}),
        ("top_n", {"dataset": "staff", "column": "salary", "n": 2}),
        ("profile_dataset", {"dataset": "staff", "sample": 1}),
        ("compare_groups", {"dataset": "staff", "by": "dept", "column": "salary"}),
    ],
)
async def test_generated_csv_matches_hand_wired_results(tool, args):
    generated = await call(csv_generated.mcp, tool, args)
    hand = await call(csv_server.mcp, tool, args)
    assert generated.structured_content == hand.structured_content


@pytest.mark.usefixtures("csv_data")
async def test_generated_csv_errors_match():
    for mcp in (csv_generated.mcp, csv_server.mcp):
        with pytest.raises(ToolError, match="Unknown dataset 'missing'"):
            await call(mcp, "describe", {"dataset": "missing"})


# --------------------------------------------------------------------------- statistics / math


async def test_statistics_catalog():
    provider = statistics_generated.provider
    assert len(provider.tools) == 18 and provider.warnings == []
    tools = await tools_of(statistics_generated.mcp)
    assert "kde" not in tools and "kde_random" not in tools
    assert tools["mean"].input_schema["properties"]["data"] == {
        "type": "array",
        "items": {"type": "number"},
    }
    assert tools["mean"].description == "Return the sample arithmetic mean of data."


@pytest.mark.parametrize(
    ("tool", "args", "expected"),
    [
        ("mean", {"data": [1, 2, 3]}, 2.0),
        ("median", {"data": [3, 1, 2]}, 2.0),
        ("stdev", {"data": [2, 4, 4, 4, 5, 5, 7, 9]}, statistics.stdev([2, 4, 4, 4, 5, 5, 7, 9])),
        ("quantiles", {"data": [1, 2, 3, 4, 5, 6, 7, 8], "n": 4}, [2.25, 4.5, 6.75]),
        (
            "correlation",
            {"x": [1, 2, 3], "y": [2, 4, 7]},
            statistics.correlation([1, 2, 3], [2, 4, 7]),
        ),
        ("multimode", {"data": [1, 1, 2, 2, 3]}, [1.0, 2.0]),
        ("fmean", {"data": [1, 2], "weights": [1, 3]}, 1.75),
    ],
)
async def test_statistics_values(tool, args, expected):
    result = await call(statistics_generated.mcp, tool, args)
    assert result.data == pytest.approx(expected)


async def test_statistics_namedtuple_and_errors():
    result = await call(
        statistics_generated.mcp, "linear_regression", {"x": [1, 2, 3], "y": [2, 4, 6]}
    )
    assert result.structured_content == {"slope": 2.0, "intercept": 0.0}
    with pytest.raises(ToolError, match="at least two data points"):
        await call(statistics_generated.mcp, "stdev", {"data": [1]})


async def test_math_catalog():
    provider = math_generated.provider
    assert len(provider.tools) >= 50 and provider.warnings == []
    assert set(provider.skipped) == {"gcd", "lcm", "hypot", "log"}
    mcp = math_generated.mcp
    assert (await call(mcp, "sqrt", {"x": 16})).data == 4.0
    assert (await call(mcp, "factorial", {"n": 5})).data == 120
    assert (await call(mcp, "isclose", {"a": 1.0, "b": 1.0 + 1e-12})).data is True
    assert (await call(mcp, "dist", {"p": [0, 0], "q": [3, 4]})).data == 5.0
    assert (await call(mcp, "frexp", {"x": 8.0})).data == [0.5, 4]
    assert (await call(mcp, "perm", {"n": 5})).data == math.perm(5)
    with pytest.raises(ToolError, match="math domain error"):
        await call(mcp, "sqrt", {"x": -1})


# --------------------------------------------------------------------------- transformed


async def test_tool_transform_on_generated_server():
    mcp = build_server(
        "statistics", include=["mean"], type_hints={"data": list[float]}, default_return=float
    )
    mcp.add_transform(
        ToolTransform(
            {
                "mean": ToolTransformConfig(
                    name="average",
                    description="Average of a list of numbers.",
                    arguments={"data": ArgTransformConfig(name="numbers")},
                )
            }
        )
    )
    tools = await tools_of(mcp)
    assert set(tools) == {"average"}
    assert tools["average"].description == "Average of a list of numbers."
    assert list(tools["average"].input_schema["properties"]) == ["numbers"]
    assert (await call(mcp, "average", {"numbers": [2, 4]})).data == 3.0
