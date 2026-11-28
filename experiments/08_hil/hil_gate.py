"""Stage 08 lab, experiment 7: an "allow this tool call?" gate for any tool (middleware).

Run: uv run fastmcp list experiments/08_hil/hil_gate.py
     uv run python experiments/08_hil/hil_gate.py   (stdio, for an MCP config)

``ConfirmGate`` sits in front of every tool call. ``match(tool)`` picks the calls to gate. The
default gates anything not marked ``readOnlyHint`` and leaves tools tagged ``self-guarded``
alone, because they ask on their own. ``decide(ctx, name, arguments, tool)`` makes the call:
the default asks the human through ``hil_ask`` (both protocol eras). Stage 11 plugs a model in
here instead.

The approval is bound to the exact call: a digest of the name and arguments rides in the
(sealed) request state, and a later round with other arguments is refused.

Known limit (probe P3): on the 2026-07-28 era the client only sends the latest round's
answers, so a gate in front of a tool that *also* asks loops until the round cap. Hence the
``self-guarded`` tag.

``mcp`` is a demo gateway: the read-only CSV tools (``csv_*``) pass, while ``hello_*`` (no
annotations) are gated.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware
from fastmcp.tools import InputRequiredToolResult, Tool
from mcp.types import InputRequiredResult

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling lab modules under `fastmcp run`

from hil_ask import ask

from oc_fastmcp.servers.csv_server import mcp as csv_mcp
from oc_fastmcp.servers.hello import mcp as hello_mcp

GATE_KEY = "__gate"
SELF_GUARDED = "self-guarded"


@dataclass
class Verdict:
    allow: bool
    reason: str


Decide = Callable[[Context, str, dict[str, Any], Tool], Awaitable[Verdict | InputRequiredResult]]


def needs_gate(tool: Tool) -> bool:
    """Gate everything except read-only tools and tools that ask for themselves."""
    if SELF_GUARDED in tool.tags:
        return False
    return not (tool.annotations and tool.annotations.read_only_hint)


def call_digest(name: str, arguments: dict[str, Any]) -> str:
    payload = json.dumps([name, arguments], sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def describe_call(name: str, arguments: dict[str, Any]) -> str:
    shown = ", ".join(f"{k}={json.dumps(v, default=str)}" for k, v in arguments.items())
    return f"{name}({shown})"


async def ask_human(
    ctx: Context, name: str, arguments: dict[str, Any], tool: Tool
) -> Verdict | InputRequiredResult:
    """The default decision: ask the user to allow this exact call."""
    digest = call_digest(name, arguments)
    answer = await ask(
        ctx,
        GATE_KEY,
        f"Allow {describe_call(name, arguments)}?",
        bool,
        state=digest,
        response_title="Allow this tool call?",
    )
    if isinstance(answer, InputRequiredResult):
        return answer
    if answer.action == "accept" and answer.data:
        if answer.state != digest:
            return Verdict(False, "the arguments changed after the user allowed the call")
        return Verdict(True, "the user allowed it")
    reasons = {
        "accept": "the user answered no",
        "decline": "the user declined",
        "cancel": "the user cancelled",
        "unsupported": answer.note or "the client can't show prompts",
    }
    return Verdict(False, reasons[answer.action])


class ConfirmGate(Middleware):
    """Ask before matching tool calls run. Denied calls raise ToolError and never run."""

    def __init__(
        self,
        match: Callable[[Tool], bool] = needs_gate,
        decide: Decide = ask_human,
    ) -> None:
        self.match = match
        self.decide = decide

    async def on_call_tool(self, context, call_next):
        ctx = context.fastmcp_context
        name = context.message.name
        tool = await ctx.fastmcp.get_tool(name)  # None for an unknown name
        if tool is None or not self.match(tool):
            return await call_next(context)
        verdict = await self.decide(ctx, name, dict(context.message.arguments or {}), tool)
        if isinstance(verdict, InputRequiredResult):
            return InputRequiredToolResult(verdict)
        if not verdict.allow:
            raise ToolError(f"Call to {name} not allowed: {verdict.reason}.")
        return await call_next(context)


mcp = FastMCP(
    "gated",
    instructions=(
        "Demo gateway with a confirmation gate: csv_* tools are read-only and run at once; "
        "hello_* tools ask the user first. A 'not allowed' error means the user said no."
    ),
)
mcp.mount(csv_mcp, namespace="csv")
mcp.mount(hello_mcp, namespace="hello")
mcp.add_middleware(ConfirmGate())


if __name__ == "__main__":
    mcp.run()
