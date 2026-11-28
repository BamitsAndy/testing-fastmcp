"""Stage 05: the 84-tool catalog with discovery mode `regex`.

uv run fastmcp list experiments/05_discovery/regex_server.py
"""

from discovery_catalog import build_mode

mcp = build_mode("regex")
