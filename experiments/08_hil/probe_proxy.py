"""Probe P6: does a guard-pattern (InputRequiredResult) tool work through a mount or a proxy?

Run: uv run python experiments/08_hil/probe_proxy.py
Also re-checks push elicitation (ctx.elicit) in legacy mode for comparison.
"""

import asyncio
import os
import sys
from pathlib import Path

from fastmcp import Client, Context, FastMCP
from fastmcp.client.transports import StdioTransport
from fastmcp.server import create_proxy
from fastmcp.server.elicitation import parse_elicit_response_type
from mcp.types import ElicitRequest, ElicitRequestFormParams, InputRequiredResult

HERE = Path(__file__).resolve().parent
CONFIG = parse_elicit_response_type(bool)


def upstream() -> FastMCP:
    mcp = FastMCP("upstream")

    @mcp.tool
    async def guarded(ctx: Context) -> str | InputRequiredResult:
        responses = ctx.input_responses or {}
        if "ok" not in responses:
            req = ElicitRequest(
                method="elicitation/create",
                params=ElicitRequestFormParams(message="OK?", requested_schema=CONFIG.schema),
            )
            return InputRequiredResult(
                result_type="input_required", input_requests={"ok": req}, request_state="st"
            )
        return f"{responses['ok'].action}:{responses['ok'].content} state={ctx.request_state}"

    @mcp.tool
    async def pushed(ctx: Context) -> str:
        answer = await ctx.elicit("OK?", response_type=bool)
        return f"{answer.action}:{getattr(answer, 'data', None)}"

    return mcp


def stdio() -> StdioTransport:
    return StdioTransport(
        command=sys.executable,
        args=["-c", "import probe_proxy; probe_proxy.upstream().run()"],
        env=dict(os.environ),
        cwd=str(HERE),
    )


async def yes(message, response_type, params, context):
    return True


async def attempt(label: str, target, mode: str, tool: str) -> str:
    try:
        async with Client(target, mode=mode, elicitation_handler=yes) as c:
            return f"{label:22} {mode:6} {tool:8} -> {(await c.call_tool(tool)).data}"
    except Exception as exc:  # noqa: BLE001 - probe output
        return f"{label:22} {mode:6} {tool:8} -> {type(exc).__name__}: {str(exc)[:110]}"


async def main() -> None:
    for mode, tool in (("auto", "guarded"), ("legacy", "pushed")):
        outer = FastMCP("outer")
        outer.mount(upstream(), namespace="up")
        targets = [
            ("direct", upstream()),
            ("mount", outer),
            ("in-process proxy", create_proxy(upstream())),
            ("stdio direct", stdio()),
            ("stdio-backed proxy", create_proxy(stdio())),
        ]
        for label, target in targets:
            name = f"up_{tool}" if label == "mount" else tool
            print(await attempt(label, target, mode, name))


if __name__ == "__main__":
    asyncio.run(main())
