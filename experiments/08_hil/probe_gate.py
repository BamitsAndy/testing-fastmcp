"""Probes P3, P5: a middleware that asks (guard pattern), composed with a tool that also asks.

Run: uv run python experiments/08_hil/probe_gate.py
"""

import asyncio

from fastmcp import Client, Context, FastMCP
from fastmcp.server.elicitation import parse_elicit_response_type
from fastmcp.server.middleware import Middleware
from fastmcp.tools import InputRequiredToolResult
from mcp.types import ElicitRequest, ElicitRequestFormParams, InputRequiredResult

CONFIG = parse_elicit_response_type(bool)


def asking(key: str, message: str, state: str | None = None) -> InputRequiredResult:
    req = ElicitRequest(
        method="elicitation/create",
        params=ElicitRequestFormParams(message=message, requested_schema=CONFIG.schema),
    )
    return InputRequiredResult(
        result_type="input_required", input_requests={key: req}, request_state=state
    )


class ProbeGate(Middleware):
    async def on_call_tool(self, context, call_next):
        ctx = context.fastmcp_context
        tool = await ctx.fastmcp.get_tool(context.message.name)
        print(
            f"  gate sees: tool={context.message.name} tags={tool.tags} "
            f"ann={tool.annotations} responses={list(ctx.input_responses or {})} "
            f"state={ctx.request_state!r}"
        )
        responses = ctx.input_responses or {}
        if "__gate" not in responses and ctx.request_state != "gate-ok":
            return InputRequiredToolResult(asking("__gate", f"Allow {context.message.name}?"))
        result = await call_next(context)
        print(f"  gate got: {type(result).__name__}")
        return result


inner = FastMCP("inner")


@inner.tool(tags={"x"}, annotations={"destructiveHint": True})
async def self_guarded(ctx: Context) -> str:
    responses = ctx.input_responses or {}
    print(f"  tool sees: responses={list(responses)} state={ctx.request_state!r}")
    if "confirm" not in responses:
        return asking("confirm", "Tool asks: confirm?", state="tool-state")
    return f"done state={ctx.request_state}"


@inner.tool
def plain() -> str:
    return "plain ran"


async def main() -> None:
    async def yes(message, response_type, params, context):
        print(f"  handler: {message}")
        return True

    for label, server in (("direct", inner), ("mounted", None)):
        if server is None:
            server = FastMCP("outer")
            server.mount(inner, namespace="in")
            prefix = "in_"
        else:
            prefix = ""
        server.add_middleware(ProbeGate())
        for name in ("plain", "self_guarded"):
            print(f"P3/P5 {label} {prefix}{name}")
            async with Client(server, elicitation_handler=yes, input_required_max_rounds=4) as c:
                try:
                    print("  ->", (await c.call_tool(prefix + name)).data)
                except Exception as exc:  # noqa: BLE001 - probe output
                    print("  -> raises", type(exc).__name__, str(exc)[:150])


if __name__ == "__main__":
    asyncio.run(main())
