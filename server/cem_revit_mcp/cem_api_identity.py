"""Who a service caller is: cem_mcp_service's CemApiIdentity, the only caller of CEM_API, with the RevitMCP service's
logger name.

On NES, run_service.sh sets CEM_API_PORT=7443; a developer's PC asks the dev CEM_API on 443, the one an add-in signed
in with «Este equipo» uses.
"""

from cem_mcp_service.cem_api_identity import CemApiIdentity as _CemApiIdentity
from cem_mcp_service.cem_api_identity import CemUser, IdentityRefused

from .profile import REVIT

CemApiIdentity = _CemApiIdentity.of(REVIT)

__all__ = ["CemApiIdentity", "CemUser", "IdentityRefused"]
