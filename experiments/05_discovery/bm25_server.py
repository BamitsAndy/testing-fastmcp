"""Stage 05: the 84-tool catalog with discovery mode `bm25`.

uv run fastmcp list experiments/05_discovery/bm25_server.py
"""

from discovery_catalog import build_mode

mcp = build_mode("bm25")
