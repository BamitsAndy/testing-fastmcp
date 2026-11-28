"""Stage 05: the 84-tool catalog with discovery mode `code`.

uv run fastmcp list experiments/05_discovery/code_mode_server.py
"""

from discovery_catalog import build_mode

mcp = build_mode("code")
