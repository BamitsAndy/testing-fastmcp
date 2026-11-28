"""Probes P1, P2, P4, P7: protocol era, elicitation capability, and the guard pattern.

Run: uv run python experiments/08_hil/probe_eras.py
"""

import asyncio
import datetime
from typing import TypedDict

from fastmcp import Client, Context, FastMCP
from fastmcp.client.elicitation import ElicitResult
from fastmcp.server.elicitation import handle_elicit_accept, parse_elicit_response_type
from mcp.types import ElicitRequest, ElicitRequestFormParams, InputRequiredResult
from pydantic import BaseModel

mcp = FastMCP("probe")


class Out(TypedDict):
    action: str
    data: str


class Row(BaseModel):
    name: str
    hired: datetime.date
    city: str | None = None


@mcp.tool
def caps(ctx: Context) -> dict:
    rc = ctx.request_context
    session = ctx.session
    c = session.client_capabilities
    return {
        "protocol": rc.protocol_version if rc else None,
        "elicitation": c.elicitation.model_dump() if c and c.elicitation else None,
        "client": (session.client_params.client_info.name if session.client_params else None),
    }


@mcp.tool
async def guard(ctx: Context) -> Out | InputRequiredResult:
    config = parse_elicit_response_type(bool, response_title="OK?")
    responses = ctx.input_responses
    if responses is None or "ok" not in responses:
        req = ElicitRequest(
            method="elicitation/create",
            params=ElicitRequestFormParams(message="Proceed?", requested_schema=config.schema),
        )
        return InputRequiredResult(
            result_type="input_required", input_requests={"ok": req}, request_state="s1"
        )
    answer = responses["ok"]
    data = handle_elicit_accept(config, answer.content).data if answer.action == "accept" else None
    return Out(action=answer.action, data=f"{data!r} state={ctx.request_state}")


@mcp.tool
async def form_schema() -> dict:
    return parse_elicit_response_type(Row).schema


async def main() -> None:
    async def yes(message, response_type, params, context):
        return True

    async def no(message, response_type, params, context):
        return ElicitResult(action="decline")

    for mode in ("legacy", "auto"):
        for label, handler in (("handler", yes), ("none", None)):
            async with Client(mcp, mode=mode, elicitation_handler=handler) as c:
                print(f"P1 {mode:6} {label:7}", (await c.call_tool("caps")).data)
    print("P4 form schema:", (await Client(mcp).__aenter__()).protocol_version)
    async with Client(mcp) as c:
        print("P4", (await c.call_tool("form_schema")).data)
        tools = {t.name: t for t in await c.list_tools()}
        print("P2 output schema:", tools["guard"].output_schema)
    for handler in (yes, no):
        async with Client(mcp, elicitation_handler=handler) as c:
            r = await c.call_tool("guard")
            print("P2 guard", handler.__name__, r.data, r.structured_content)
    async with Client(mcp) as c:
        try:
            r = await c.call_tool("guard")
            print("P7 no handler:", r)
        except Exception as exc:  # noqa: BLE001 - probe output
            print("P7 no handler raises:", type(exc).__name__, exc)
    async with Client(mcp, mode="legacy", elicitation_handler=yes) as c:
        try:
            await c.call_tool("guard")
        except Exception as exc:  # noqa: BLE001 - probe output
            print("P2 guard on legacy:", type(exc).__name__, str(exc)[:120])


if __name__ == "__main__":
    asyncio.run(main())
