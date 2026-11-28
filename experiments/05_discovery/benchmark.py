"""Stage 05: deterministic discovery benchmark (no LLM).

uv run python experiments/05_discovery/benchmark.py [--json]

Each mode gets a scripted "ideal model" that solves the same tasks with the tools that mode offers:
- plain: calls the listed tools directly.
- bm25 / regex: searches the first time it needs a tool, then runs it through call_tool.
- code: one search, one get_schema for the tools it needs, then a single execute script.

Every request and response goes over a real Client. Measured per task and mode:
round trips, characters the model reads or writes (the listing once per session, requests and
responses), approximate tokens (chars / 4), and whether search surfaced each needed tool.
All modes must produce the same answers.
"""

import argparse
import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from discovery_catalog import MODES, build_mode
from fastmcp import Client

Call = Callable[[str, dict[str, Any]], Awaitable[Any]]

# --------------------------------------------------------------------------- tasks


async def t1_profile(call: Call) -> Any:
    p = await call("csv_profile_dataset", {"dataset": "people"})
    return {"rows": p["rows"], "columns": len(p["columns"])}


AN_FILTER = [{"column": "name", "op": "contains", "value": "an"}]


async def t2_mean_salary(call: Call) -> Any:
    s = await call(
        "csv_column_stats", {"dataset": "people", "column": "salary", "where": AN_FILTER}
    )
    return {"count": s["count"], "mean": s["mean"]}


async def t3_profile_then_mean(call: Call) -> Any:
    return {"profile": await t1_profile(call), "an_salary": await t2_mean_salary(call)}


async def t4_cross_server(call: Call) -> Any:
    rows = await call(
        "csv_filter_rows", {"dataset": "people", "columns": ["salary"], "limit": 1000}
    )
    salaries = [r["salary"] for r in rows["rows"]]
    median = await call("stats_median", {"data": salaries})
    stdev = await call("stats_stdev", {"data": salaries})
    return {"n": len(salaries), "median": median["result"], "stdev": round(stdev["result"], 2)}


async def t5_math_chain(call: Call) -> Any:
    a = await call("math_pow", {"x": 3, "y": 2})
    b = await call("math_pow", {"x": 4, "y": 2})
    return (await call("math_sqrt", {"x": a["result"] + b["result"]}))["result"]


# The same logic as sandbox code (Code Mode runs this inside execute).
CODE = {
    "T1": """
p = await call_tool("csv_profile_dataset", {"dataset": "people"})
return {"rows": p["rows"], "columns": len(p["columns"])}
""",
    "T2": """
s = await call_tool("csv_column_stats", {"dataset": "people", "column": "salary",
    "where": [{"column": "name", "op": "contains", "value": "an"}]})
return {"count": s["count"], "mean": s["mean"]}
""",
    "T3": """
p = await call_tool("csv_profile_dataset", {"dataset": "people"})
s = await call_tool("csv_column_stats", {"dataset": "people", "column": "salary",
    "where": [{"column": "name", "op": "contains", "value": "an"}]})
return {"profile": {"rows": p["rows"], "columns": len(p["columns"])},
        "an_salary": {"count": s["count"], "mean": s["mean"]}}
""",
    "T4": """
rows = await call_tool("csv_filter_rows", {"dataset": "people", "columns": ["salary"], "limit": 1000})
salaries = [r["salary"] for r in rows["rows"]]
median = await call_tool("stats_median", {"data": salaries})
stdev = await call_tool("stats_stdev", {"data": salaries})
return {"n": len(salaries), "median": median["result"], "stdev": round(stdev["result"], 2)}
""",
    "T5": """
a = await call_tool("math_pow", {"x": 3, "y": 2})
b = await call_tool("math_pow", {"x": 4, "y": 2})
return (await call_tool("math_sqrt", {"x": a["result"] + b["result"]}))["result"]
""",
}


@dataclass(frozen=True)
class Task:
    key: str
    description: str
    solve: Callable[[Call], Awaitable[Any]]
    # tool -> (BM25 query, regex pattern) the ideal model would search with
    searches: dict[str, tuple[str, str]]
    code_query: str  # the single Code Mode search


TASKS = [
    Task("T1", "profile people", t1_profile,
         {"csv_profile_dataset": ("profile a dataset", "profile")}, "profile dataset"),
    Task("T2", "mean salary, name contains 'an'", t2_mean_salary,
         {"csv_column_stats": ("statistics for one column with a filter", "column_stats")},
         "column statistics filter"),
    Task("T3", "T1 then T2", t3_profile_then_mean,
         {"csv_profile_dataset": ("profile a dataset", "profile"),
          "csv_column_stats": ("statistics for one column with a filter", "column_stats")},
         "profile dataset column statistics"),
    Task("T4", "people salaries -> median, stdev", t4_cross_server,
         {"csv_filter_rows": ("return rows matching a filter", "filter_rows"),
          # Regex runs over name + description + parameters joined, so ^...$ never matches a name.
          "stats_median": ("median of data", "stats_median"),
          "stats_stdev": ("sample standard deviation", "stdev")},
         "filter rows median standard deviation"),
    Task("T5", "sqrt(3^2 + 4^2)", t5_math_chain,
         {"math_pow": ("x raised to the power y", "math_pow"),
          "math_sqrt": ("square root", "sqrt")},
         "power square root"),
]  # fmt: skip

# --------------------------------------------------------------------------- measuring


def response_text(result: Any) -> str:
    """What the model reads from a tool result: its text content blocks."""
    return "".join(getattr(block, "text", "") for block in result.content)


@dataclass
class Run:
    mode: str
    task: str
    answer: Any = None
    round_trips: int = 0
    traffic_chars: int = 0
    missed: list[str] = field(default_factory=list)

    def record(self, name: str, args: dict[str, Any], result: Any) -> None:
        self.round_trips += 1
        self.traffic_chars += len(json.dumps({"name": name, "arguments": args}))
        self.traffic_chars += len(response_text(result))


async def listing_chars(client: Client) -> int:
    tools = await client.list_tools()
    return len(
        json.dumps([t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in tools])
    )


async def run_task(client: Client, mode: str, task: Task) -> Run:
    run = Run(mode, task.key)

    async def raw(name: str, args: dict[str, Any]) -> Any:
        result = await client.call_tool(name, args)
        run.record(name, args, result)
        return result

    if mode == "plain":

        async def call(name: str, args: dict[str, Any]) -> Any:
            return (await raw(name, args)).structured_content

        run.answer = await task.solve(call)
    elif mode in ("bm25", "regex"):
        found: set[str] = set()

        async def call(name: str, args: dict[str, Any]) -> Any:
            if name not in found:
                query, pattern = task.searches[name]
                search_args = {"query": query} if mode == "bm25" else {"pattern": pattern}
                hits = (await raw("search_tools", search_args)).data or []
                if name not in [h["name"] for h in hits]:
                    run.missed.append(name)
                found.add(name)
            result = await raw("call_tool", {"name": name, "arguments": args})
            return result.structured_content

        run.answer = await task.solve(call)
    else:  # code
        listing = response_text(await raw("search", {"query": task.code_query}))
        run.missed = [name for name in task.searches if name not in listing]
        await raw("get_schema", {"tools": list(task.searches)})
        result = await raw("execute", {"code": CODE[task.key]})
        # execute is typed `-> Any`: a dict comes back as structured content, but a primitive
        # (T5's 5.0) only as text.
        run.answer = (
            result.structured_content
            if result.structured_content is not None
            else json.loads(response_text(result))
        )
    return run


async def _ignore_logs(message: Any) -> None:
    """The csv workflow tools log via ctx.info; keep the benchmark output clean."""


async def benchmark() -> dict[str, Any]:
    listing: dict[str, int] = {}
    listed: dict[str, int] = {}
    runs: list[Run] = []
    for mode in MODES:
        async with Client(build_mode(mode), log_handler=_ignore_logs) as client:
            listed[mode] = len(await client.list_tools())
            listing[mode] = await listing_chars(client)
            for task in TASKS:
                runs.append(await run_task(client, mode, task))
    return {"listed": listed, "listing_chars": listing, "runs": runs}


def answers_agree(runs: list[Run]) -> dict[str, bool]:
    by_task: dict[str, list[Any]] = {}
    for run in runs:
        by_task.setdefault(run.task, []).append(json.dumps(run.answer, sort_keys=True))
    return {task: len(set(answers)) == 1 for task, answers in by_task.items()}


def markdown(results: dict[str, Any]) -> str:
    runs: list[Run] = results["runs"]
    lines = [
        "| Mode | Listed tools | Listing chars (~tokens) |",
        "|---|---|---|",
        *(
            f"| {m} | {results['listed'][m]} | {results['listing_chars'][m]:,} (~{results['listing_chars'][m] // 4:,}) |"
            for m in MODES
        ),
        "",
        "| Task | Mode | Round trips | Traffic chars | Listing + traffic (~tokens) | Search missed |",
        "|---|---|---|---|---|---|",
    ]
    for task in TASKS:
        for run in (r for r in runs if r.task == task.key):
            total = results["listing_chars"][run.mode] + run.traffic_chars
            missed = ", ".join(run.missed) if run.missed else "-"
            lines.append(
                f"| {task.key} {task.description} | {run.mode} | {run.round_trips} | "
                f"{run.traffic_chars:,} | {total:,} (~{total // 4:,}) | {missed} |"
            )
    agree = answers_agree(runs)
    lines += [
        "",
        "Answers agree across modes: "
        + ", ".join(f"{t} {'yes' if ok else 'NO'}" for t, ok in agree.items()),
    ]
    first = {r.task: r.answer for r in runs if r.mode == "plain"}
    lines += ["", "Answers: " + "; ".join(f"{t} = {json.dumps(a)}" for t, a in first.items())]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stage 05 discovery benchmark")
    parser.add_argument("--json", action="store_true", help="print raw JSON instead of markdown")
    args = parser.parse_args()
    results = asyncio.run(benchmark())
    if args.json:
        results["runs"] = [r.__dict__ for r in results["runs"]]
        print(json.dumps(results, indent=2))
    else:
        print(markdown(results))
