"""Ask the user one question from inside a tool, on either MCP protocol era.

- Handshake era (<= 2025-11-25): ``ctx.elicit`` pushes a request and blocks for the answer.
- 2026-07-28 era: there's no back-channel, so the tool *returns* an ``InputRequiredResult``
  (the guard pattern); the client answers and calls the tool again, which then finds the
  answer in ``ctx.input_responses[key]``.

``ask`` hides the difference. Use it like this::

    answer = await ask(ctx, "confirm", "Delete 3 rows?", bool, state=fingerprint)
    if isinstance(answer, InputRequiredResult):
        return answer          # modern era, first round: hand the question to the client
    if answer.action == "accept" and answer.data: ...

``answer.state`` is the ``state`` you passed when asking. On the modern era it comes back
from the (framework-sealed) ``request_state``, so re-check anything that may have changed while
the user was deciding. A tool should call ``ask`` at most once per round, and it must not need
earlier rounds' answers: the client only sends the latest round's answers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from fastmcp import Context
from fastmcp.exceptions import ToolError
from fastmcp.server.elicitation import (
    AcceptedElicitation,
    CancelledElicitation,
    DeclinedElicitation,
    handle_elicit_accept,
    parse_elicit_response_type,
)
from mcp.types import ElicitRequest, ElicitRequestFormParams, InputRequiredResult
from mcp_types.version import MODERN_PROTOCOL_VERSIONS

Action = Literal["accept", "decline", "cancel", "unsupported"]


@dataclass
class Answer:
    action: Action
    data: Any = None
    state: str | None = None
    note: str = ""


def protocol_version(ctx: Context) -> str | None:
    rc = ctx.request_context
    return rc.protocol_version if rc is not None else None


def is_modern(ctx: Context) -> bool:
    return protocol_version(ctx) in MODERN_PROTOCOL_VERSIONS


def client_can_elicit(ctx: Context) -> bool:
    """Whether the client declared the elicitation capability (form or URL mode)."""
    if ctx.request_context is None:
        return False
    caps = ctx.session.client_capabilities
    return bool(caps and caps.elicitation)


async def ask(
    ctx: Context,
    key: str,
    message: str,
    response_type: Any,
    *,
    state: str | None = None,
    response_title: str | None = None,
    response_description: str | None = None,
) -> Answer | InputRequiredResult:
    """Ask once. Returns an Answer, or (modern era, first round) the InputRequiredResult to return.

    ``response_type`` takes everything ``ctx.elicit`` does (bool, str, a Literal, a list of
    options, a titled-options dict, a dataclass or a Pydantic model). ``unsupported`` means the
    client can't be asked (no capability, or the request failed): callers should fail closed.
    """
    config = parse_elicit_response_type(
        response_type, response_title=response_title, response_description=response_description
    )
    if not client_can_elicit(ctx):
        return Answer("unsupported", state=state, note="the client can't show prompts")

    if is_modern(ctx):
        responses = ctx.input_responses or {}
        if key not in responses:
            request = ElicitRequest(
                method="elicitation/create",
                params=ElicitRequestFormParams(message=message, requested_schema=config.schema),
            )
            return InputRequiredResult(
                result_type="input_required", input_requests={key: request}, request_state=state
            )
        reply = responses[key]
        action = getattr(reply, "action", None)
        if action not in ("accept", "decline", "cancel"):
            return Answer(
                "unsupported", state=ctx.request_state, note=f"unexpected reply {reply!r}"
            )
        data = None
        if action == "accept":
            try:
                data = handle_elicit_accept(config, reply.content).data
            except Exception as exc:  # the content didn't fit the schema we asked for
                raise ToolError(f"Invalid answer to {message!r}: {exc}") from exc
        return Answer(action, data, ctx.request_state)

    try:
        result = await ctx.elicit(
            message,
            response_type,
            response_title=response_title,
            response_description=response_description,
        )
    except Exception as exc:  # noqa: BLE001 - any failure to ask means fail closed
        return Answer("unsupported", state=state, note=f"elicitation failed: {exc}")
    match result:
        case AcceptedElicitation(data=data):
            return Answer("accept", data, state)
        case DeclinedElicitation():
            return Answer("decline", state=state)
        case CancelledElicitation():
            return Answer("cancel", state=state)
    return Answer("unsupported", state=state, note=f"unexpected result {result!r}")
