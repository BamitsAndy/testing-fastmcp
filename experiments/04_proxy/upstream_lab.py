"""A tiny upstream for proxy experiments: elicitation, progress, sampling-free, and a way to die.

Spawned over stdio by stdio_proxy.py: python experiments/04_proxy/upstream_lab.py
"""

import os

from fastmcp import Context, FastMCP

mcp = FastMCP("upstream_lab")


@mcp.tool
def ping() -> str:
    """Return "pong" and the upstream's process id."""
    return f"pong from pid {os.getpid()}"


@mcp.tool
async def ask(ctx: Context) -> str:
    """Report progress, then ask the client for a name (elicitation)."""
    await ctx.report_progress(1, 2, "asking")
    answer = await ctx.elicit("Name?", response_type=str)
    await ctx.report_progress(2, 2, "done")
    return f"{answer.action}:{getattr(answer, 'data', None)}"


@mcp.tool
def die() -> str:
    """Exit the upstream process at once (simulates a crash)."""
    os._exit(1)


if __name__ == "__main__":
    mcp.run()
