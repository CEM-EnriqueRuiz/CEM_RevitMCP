"""A Connection (tools/base.py) to one user's Revit, over the WebSocket its add-in keeps open to the service (#21).

cem_mcp_service's RelayConnection with Revit's profile: one call at a time per Revit, 120 s per call, as connection.py
does on the local socket; a RevitError with Revit's message; the session id and label of #59.
"""

from cem_mcp_service.relay_connection import RelayConnection as _RelayConnection

from .profile import REVIT

RelayConnection = _RelayConnection.of(REVIT)

__all__ = ["RelayConnection"]
