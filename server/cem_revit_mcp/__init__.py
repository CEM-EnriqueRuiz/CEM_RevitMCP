"""Cemengal's Revit MCP server (the CEM_RevitMCP plugin's client)."""

import sys
from importlib.util import find_spec

# The shared service core is not on PyPI, so pyproject.toml cannot name it (CEMENGAL/CEM_Workspace#68): say how to
# install it, before any import of this package needs it.
if find_spec("cem_mcp_service") is None:
    sys.exit("cem_revit_mcp needs cem-mcp-service, which is not on PyPI. Install it in this environment: "
             "python -m pip install -e <CEM_PythonExtended>/software_mcp -e .")

__version__ = "2.0.0"
