"""Stage 05: the 84-tool catalog with discovery mode `plain`.

uv run fastmcp list experiments/05_discovery/plain_server.py
"""

from discovery_catalog import build_mode

mcp = build_mode("plain")
