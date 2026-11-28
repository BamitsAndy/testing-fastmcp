"""A scripted elicitation handler: plays back fixed answers and records what it was asked.

    handler = ScriptedHandler(True)                   # accept with value True
    handler = ScriptedHandler(DECLINE)                # or CANCEL
    handler = ScriptedHandler(lambda msg, rt, params: {"name": "Ana"})  # computed, side effects
    async with Client(mcp, elicitation_handler=handler) as client: ...
    handler.calls[0].message, handler.calls[0].schema

Plain data means accept (the FastMCP client wraps scalars in {"value": ...}). A callable may
also return an ElicitResult or be async. Asking more often than scripted fails the call.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any

from fastmcp.client.elicitation import ElicitResult

DECLINE = ElicitResult(action="decline")
CANCEL = ElicitResult(action="cancel")


@dataclass
class Call:
    message: str
    schema: dict[str, Any]


@dataclass
class ScriptedHandler:
    answers: list[Any] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)

    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.calls = []

    async def __call__(self, message, response_type, params, context):
        self.calls.append(Call(message, dict(getattr(params, "requested_schema", {}) or {})))
        if not self.answers:
            raise AssertionError(f"Unexpected elicitation (script exhausted): {message!r}")
        answer = self.answers.pop(0)
        if callable(answer):
            answer = answer(message, response_type, params)
            if inspect.isawaitable(answer):
                answer = await answer
        return answer

    @property
    def done(self) -> bool:
        return not self.answers
