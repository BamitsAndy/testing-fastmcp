"""Stage 05 experiment 5: hide write tools by default, unlock them per session.

uv run fastmcp list experiments/05_discovery/visibility_server.py     -> list_notes, unlock_writes
uv run python experiments/05_discovery/visibility_server.py --check

Tools are tagged read / write / admin. ``mcp.disable(tags={"write"})`` hides the write tools from
listings, search and Code Mode, and calls to them fail with ``Unknown tool``. ``unlock_writes``
re-enables them for the calling session only (``ctx.enable_components``). On 4.2.6 that scoping
needs a legacy (2025-11-25) connection or auth. See docs/reference/discovery.md.
"""

import asyncio
import sys

from fastmcp import Client, Context, FastMCP

READ, WRITE, ADMIN = "read", "write", "admin"


def build_notes_server() -> FastMCP:
    notes: list[str] = []
    server = FastMCP("notes", instructions="Notes. Write tools are locked until unlock_writes.")

    @server.tool(tags={READ}, annotations={"readOnlyHint": True})
    def list_notes() -> list[str]:
        """Return every note."""
        return list(notes)

    @server.tool(tags={WRITE})
    def add_note(text: str) -> int:
        """Add a note and return how many there are."""
        notes.append(text)
        return len(notes)

    @server.tool(tags={WRITE}, annotations={"destructiveHint": True})
    def clear_notes() -> int:
        """Delete every note and return how many were deleted."""
        count = len(notes)
        notes.clear()
        return count

    @server.tool(tags={ADMIN})
    async def unlock_writes(ctx: Context) -> str:
        """Enable the write tools for this session only."""
        await ctx.enable_components(tags={WRITE})
        return "write tools enabled for this session"

    server.disable(tags={WRITE})
    return server


mcp = build_notes_server()


async def check() -> None:
    server = build_notes_server()
    for mode in ("legacy", "auto"):
        async with Client(server, mode=mode) as a:
            version = a.protocol_version
            before = [t.name for t in await a.list_tools()]
            await a.call_tool("unlock_writes", {})
            after = [t.name for t in await a.list_tools()]
            async with Client(server, mode=mode) as b:
                other = [t.name for t in await b.list_tools()]
        print(f"mode={mode} ({version})")
        print(f"  session A before unlock: {before}\n  session A after unlock:  {after}")
        print(f"  fresh session B:         {other}")
        server = build_notes_server()  # reset the global rules between modes


if __name__ == "__main__":
    if "--check" in sys.argv:
        asyncio.run(check())
    else:
        mcp.run()
