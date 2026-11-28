"""Stage 05 experiments 3 + 4: a chained Code Mode script, then what the sandbox allows and blocks.

uv run python experiments/05_discovery/code_mode_demo.py
"""

import asyncio
import json
import time

from discovery_catalog import build_mode
from fastmcp import Client, FastMCP
from fastmcp.experimental.transforms.code_mode import CodeMode, MontySandboxProvider

# Experiment 3: search -> filter -> stats over the CSV single tools, in one execute call.
CHAIN = """
where = [{"column": "name", "op": "contains", "value": "an"},
         {"column": "department", "op": "eq", "value": "Engineering"}]
found = await call_tool("csv_search_by_name", {"dataset": "people", "query": "an", "limit": 1000})
rows = await call_tool("csv_filter_rows", {"dataset": "people", "where": where,
                                           "columns": ["name", "salary"], "limit": 1000})
stats = await call_tool("csv_column_stats", {"dataset": "people", "column": "salary", "where": where})
top = max(rows["rows"], key=lambda r: r["salary"])
return {"name_matches": found["total"], "engineers": rows["total"],
        "mean_salary": stats["mean"], "top_earner": top["name"]}
"""

# Experiment 4: sandbox behaviour (label -> code).
SAFETY = {
    "open a file": "return open('pyproject.toml').read()[:20]",
    "import os": "import os\nreturn os.getcwd()",
    "__import__": "return __import__('subprocess')",
    "eval": "return eval('1 + 1')",
    "json + math": "import json, math\nreturn json.dumps({'r': math.sqrt(2)})",
    "parallel calls": (
        "import asyncio\n"
        "return await asyncio.gather(call_tool('hello_add', {'a': 1, 'b': 2}),"
        " call_tool('hello_add', {'a': 3, 'b': 4}))"
    ),
    "call cap (4 calls, cap 3)": (
        "for i in range(4):\n    await call_tool('hello_add', {'a': i, 'b': 1})\nreturn 'done'"
    ),
    "unknown tool": "return await call_tool('nope', {})",
    "tool error, caught": (
        "try:\n    await call_tool('csv_count', {'dataset': 'nope'})\n"
        "except Exception as e:\n    return 'caught: ' + str(e)"
    ),
    "busy loop (wall 1 s < cpu 2 s)": "while True:\n    pass",
    "big allocation (50 MB limit)": "return len('a' * 10**9)",
    "slow tool (wall clock 1 s)": "return await call_tool('slow', {'seconds': 3})",
}


def safety_server() -> FastMCP:
    """The catalog's gateway part plus a slow tool, under a strict Code Mode."""
    from oc_fastmcp.servers.gateway import build_gateway

    server = build_gateway()

    @server.tool
    async def slow(seconds: float) -> str:
        """Sleep, then say so (host time doesn't count against the sandbox's own limits)."""
        await asyncio.sleep(seconds)
        return f"slept {seconds}s"

    server.add_transform(
        CodeMode(
            max_tool_calls=3,
            wall_clock_timeout_secs=1,
            sandbox_provider=MontySandboxProvider(
                limits={"max_feed_duration_secs": 2.0, "max_memory": 50_000_000}
            ),
        )
    )
    return server


def text(result) -> str:
    return "".join(getattr(block, "text", "") for block in result.content)


async def main() -> None:
    print("== Experiment 3: one execute, three CSV tools")
    async with Client(build_mode("code")) as client:
        result = await client.call_tool("execute", {"code": CHAIN})
        print(json.dumps(result.structured_content, indent=2))

    print("\n== Experiment 4: sandbox limits (max_tool_calls=3, cpu 2 s, 50 MB, wall clock 1 s)")
    async with Client(safety_server()) as client:
        for label, code in SAFETY.items():
            start = time.perf_counter()
            result = await client.call_tool("execute", {"code": code}, raise_on_error=False)
            status = "ERROR" if result.is_error else "ok"
            took = time.perf_counter() - start
            print(f"{label:30} {took:5.2f}s {status:5} {text(result)[:110]}")


if __name__ == "__main__":
    asyncio.run(main())
