"""The CSV toolkit, generated from ``oc_fastmcp.lib.csvtools`` (compare with csv_server.py).

Run: uv run fastmcp run src/oc_fastmcp/servers/csv_generated.py

Every function in ``csvtools.__all__`` becomes a tool; nothing is wired by hand. The single
tools match ``csv_server`` exactly (tests/test_generator.py checks it). The workflow tools
have the same inputs but no progress reporting, since the library knows nothing about MCP.
"""

from oc_fastmcp.generator import build_server
from oc_fastmcp.lib import csvtools

mcp = build_server(
    csvtools,
    name="csv-generated",
    instructions="CSV analysis tools generated from oc_fastmcp.lib.csvtools.",
    errors=(csvtools.CsvToolsError,),
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
)
