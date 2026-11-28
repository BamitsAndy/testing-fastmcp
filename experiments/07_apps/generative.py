"""Experiment 5: Generative UI, where the model writes Prefab code and the host renders it.

List: uv run fastmcp list experiments/07_apps/generative.py
Search components: uv run fastmcp call experiments/07_apps/generative.py search_prefab_components query=chart

``generate_prefab_ui`` runs the model's Prefab code in a Pyodide sandbox. Using it for real
needs an LLM host that renders Apps, so Stage 07 only checks the tools are there (see Stage 09).
"""

from fastmcp import FastMCP
from fastmcp.apps.generative import GenerativeUI

mcp = FastMCP("csv-generative", providers=[GenerativeUI()])
