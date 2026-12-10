"""The built plugin DLL, for the runtime tests that load it (CEMENGAL/CEM_Workspace#47, QA-7).

The user's rule (2026-12-08): «A skip is only for a live service, and names it». A plugin that is not built, or is
older than its sources, is not one: `built_plugin` builds it (plugin Debug R24, x64), once per session, and the test
fails with the build's output when the build fails. The build never deploys: -p:DeployRevitAddin=false and
-p:CemRibbonHostBuild=true, so nothing lands in Revit's Addins folder, which holds the person's own install. It needs the
sibling repos the project references (CEM_RevitAPI's CEM_RevitAuth, CEM_CSharpExtended), as any build of the plugin does.
"""

import subprocess

import pytest

from ..paths import REPO
from .test_runtime import DLL

PROJECT = REPO / "plugin" / "CEM_RevitMCP.csproj"
BUILD = [
    "dotnet", "build", str(PROJECT), "-c", "Debug R24", "-p:Platform=x64", "-p:DeployRevitAddin=false",
    "-p:CemRibbonHostBuild=true", "-nologo", "-v:minimal",
]


def stale_sources() -> list[str]:
    """The plugin's sources newer than its built DLL (all of them when it is not built)."""
    sources = [PROJECT, *(f for f in (REPO / "plugin").rglob("*.cs") if not {"bin", "obj"} & set(f.relative_to(REPO).parts))]
    if not DLL.exists():
        return [str(f.relative_to(REPO)) for f in sources]
    built = DLL.stat().st_mtime
    return [str(f.relative_to(REPO)) for f in sources if f.stat().st_mtime > built]


@pytest.fixture(scope="session")
def built_plugin():
    stale = stale_sources()
    if stale:
        done = subprocess.run(BUILD, cwd=REPO, capture_output=True, text=True, errors="replace", timeout=900)
        if done.returncode != 0 or not DLL.exists():
            pytest.fail(
                f"the plugin is not built and its build failed (exit {done.returncode}): {' '.join(BUILD)}\n"
                f"{done.stdout[-8000:]}\n{done.stderr[-2000:]}",
                pytrace=False,
            )
        still = stale_sources()
        assert still == [], f"the build left the plugin older than: {still}"
    return DLL
