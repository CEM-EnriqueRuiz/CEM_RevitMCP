"""One owner for each thing in the Python server (CEMENGAL/CEM_Workspace#68, fix batch, QA-1).

The shared core (cem_mcp_service) owns what it defines. Revit's package imports it from there: it keeps no module
that only hands a core name on, no class that nothing builds, no alias nothing reads and no second default of a number
the profile already gives. Each check is a function over text, proved on a synthetic violation.
"""

import ast
import re
from importlib.util import find_spec
from pathlib import Path

import pytest

from ..paths import REPO
from .source import RepoSource as S

REVIT = REPO / "server" / "cem_revit_mcp"
# The shared core is its own distribution since the move (CEM_PythonExtended/software_mcp), installed beside Revit's
# package: it is read where this environment has it.
CORE = Path(find_spec("cem_mcp_service").submodule_search_locations[0])
# The four modules that bind a core class to Revit's profile (test_revitauth_gate_pins.py, 6): X = core.X.of(REVIT).
BOUND = ("service.py", "hub_bridge.py", "cem_api_identity.py", "relay_connection.py")
RETIRED = ("RevitRegistry", "revit_tools", "_read_sharing_delete")


def sources(folder) -> dict[str, str]:
    return {
        f.relative_to(folder).as_posix(): f.read_text(encoding="utf-8")
        for f in sorted(folder.rglob("*.py"))
        if "__pycache__" not in f.parts
    }


class Owner:
    @staticmethod
    def hands_on_only(text: str) -> bool:
        """Whether a module does nothing but import names and list them: no class, function or value of its own."""
        body = [n for n in ast.parse(text).body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
        if not any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in body):
            return False
        for node in body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.Assign) and [getattr(t, "id", None) for t in node.targets] == ["__all__"]:
                continue
            return False
        return True

    @classmethod
    def pass_through(cls, revit: dict[str, str]) -> list[str]:
        return [
            f"{name} only hands other modules' names on"
            for name, text in revit.items()
            if not name.endswith("__init__.py") and cls.hands_on_only(text)
        ]

    @staticmethod
    def core_names_from_the_core(revit: dict[str, str], core: dict[str, str]) -> list[str]:
        """A class a core module defines is imported from that core module, never through another Revit module, except
        the classes the four bound modules bind to Revit's profile."""
        defined = {node.name for text in core.values() for node in ast.parse(text).body if isinstance(node, ast.ClassDef)}
        bound = set()
        for name in BOUND:
            for node in ast.parse(revit.get(name, "")).body:
                if isinstance(node, ast.Assign):
                    bound.update(getattr(t, "id", None) for t in node.targets)
                if isinstance(node, ast.ClassDef):
                    bound.add(node.name)
        wrong = []
        for name, text in revit.items():
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.ImportFrom) and node.level >= 1:
                    for alias in node.names:
                        if alias.name in defined and alias.name not in bound:
                            wrong.append(f"{name} imports the core's {alias.name} through .{node.module}, not from cem_mcp_service")
        return wrong

    @staticmethod
    def retired(texts: dict[str, str]) -> list[str]:
        return [f"{name} names {word}" for name, text in texts.items() for word in RETIRED if re.search(rf"\b{word}\b", text)]

    @staticmethod
    def one_cap(core: dict[str, str]) -> list[str]:
        """The cap of sessions per user is the profile's number: the registry has no default of its own."""
        registry = S.python_code(core.get("registry.py", ""))
        wrong = []
        if re.search(r"^\s*MAX_SESSIONS\s*=", registry, re.M):
            wrong.append("registry.py has a cap of its own")
        if not re.search(r"def __init__\(self, max_sessions: int\):", registry):
            wrong.append("registry.py does not take its cap from its caller")
        if not re.search(r"SessionRegistry\(profile\.max_sessions\)", S.python_code(core.get("service.py", ""))):
            wrong.append("service.py does not give the registry the profile's cap")
        return wrong


def test_revits_package_has_no_module_that_only_hands_names_on():
    assert Owner.pass_through(sources(REVIT)) == []
    assert not (REVIT / "loopback_owner.py").exists() and not (REVIT / "js_json.py").exists()


def test_a_core_name_is_imported_from_the_core():
    assert Owner.core_names_from_the_core(sources(REVIT), sources(CORE)) == []


def test_the_retired_names_are_gone_from_both_packages():
    assert Owner.retired({**sources(REVIT), **{"core/" + k: v for k, v in sources(CORE).items()}}) == []


def test_the_cap_of_sessions_has_one_owner():
    assert Owner.one_cap(sources(CORE)) == []
    from cem_revit_mcp.profile import REVIT as PROFILE
    from cem_revit_mcp.service import RevitMcpService

    assert RevitMcpService.MAX_SESSIONS == PROFILE.max_sessions == 8
    assert RevitMcpService(identity=None).registry.max_sessions == 8


def test_the_readme_says_what_revits_modules_are():
    readme = (REPO / "server" / "README.md").read_text(encoding="utf-8")
    assert "loopback_owner.py`, `js_json.py` | the core's classes bound" not in readme
    rows = [line for line in readme.splitlines() if line.startswith("| `cem_revit_mcp/")]
    assert rows and not any("loopback_owner" in row.split("|")[1] or "js_json" in row.split("|")[1] for row in rows)


# Each check catches a violation

GOOD_REVIT = {
    "service.py": "from cem_mcp_service.service import McpService\nclass RevitMcpService(McpService):\n    pass\n",
    "hub_bridge.py": "from cem_mcp_service.hub_bridge import HubBridge as _HubBridge\nHubBridge = _HubBridge.of(REVIT)\n__all__ = ['HubBridge']\n",
    "tools/core.py": "from cem_mcp_service.js_json import JsJson\nfrom ..hub_bridge import HubBridge\nX = JsJson.dumps(1)\n",
}
GOOD_CORE = {
    "js_json.py": "class JsJson:\n    pass\n",
    "hub_bridge.py": "class HubBridge:\n    pass\n",
    "registry.py": "class SessionRegistry:\n    def __init__(self, max_sessions: int):\n        self.max_sessions = max_sessions\n",
    "service.py": "class McpService:\n    def __init__(self, profile):\n        self.registry = SessionRegistry(profile.max_sessions)\n",
}


def test_the_synthetic_packages_pass():
    assert Owner.pass_through(GOOD_REVIT) == []
    assert Owner.core_names_from_the_core(GOOD_REVIT, GOOD_CORE) == []
    assert Owner.retired(GOOD_REVIT) == [] and Owner.one_cap(GOOD_CORE) == []


@pytest.mark.parametrize(
    "module",
    [
        '"""Doc."""\nfrom cem_mcp_service.js_json import JsJson\n\n__all__ = ["JsJson"]\n',
        "from cem_mcp_service.js_json import JsJson\n",
        "import cem_mcp_service.loopback_owner\nfrom cem_mcp_service.loopback_owner import A, B\n__all__ = ['A', 'B']\n",
    ],
    ids=["with-all", "bare", "two-names"],
)
def test_a_module_that_only_hands_names_on_is_caught(module):
    assert Owner.pass_through({**GOOD_REVIT, "js_json.py": module}) != []


def test_a_core_name_taken_through_a_revit_module_is_caught():
    bad = {**GOOD_REVIT, "tools/core.py": "from ..js_json import JsJson\n"}
    assert Owner.core_names_from_the_core(bad, GOOD_CORE) != []


@pytest.mark.parametrize(
    "line",
    ["class RevitRegistry(SessionRegistry):\n    pass\n", "self.revit_tools = self.service_tools\n", "def _read_sharing_delete(path):\n    return b''\n"],
    ids=["registry", "alias", "delegate"],
)
def test_a_retired_name_is_caught(line):
    assert Owner.retired({"x.py": line}) != []


@pytest.mark.parametrize(
    "core",
    [
        {**GOOD_CORE, "registry.py": "class SessionRegistry:\n    MAX_SESSIONS = 8\n    def __init__(self, max_sessions: int):\n        pass\n"},
        {**GOOD_CORE, "registry.py": "class SessionRegistry:\n    def __init__(self, max_sessions: int | None = None):\n        pass\n"},
        {**GOOD_CORE, "registry.py": "class SessionRegistry:\n    def __init__(self, max_sessions: int = 8):\n        pass\n"},
        {**GOOD_CORE, "service.py": "class McpService:\n    def __init__(self, profile):\n        self.registry = SessionRegistry(8)\n"},
    ],
    ids=["own-constant", "optional", "default", "service-own-number"],
)
def test_a_second_cap_is_caught(core):
    assert Owner.one_cap(core) != []
