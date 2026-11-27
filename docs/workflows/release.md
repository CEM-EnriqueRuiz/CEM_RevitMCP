---
title: Release (none for the fork)
type: workflow
updated: 2026-11-27
sources: [https://github.com/CEMENGAL/CEM_Workspace/issues/10, d9054d2, 84325a8, 1849891, 75ae424, 47ddda2, a61a0d8]
related: [../concepts/upstream-and-fork.md, ../concepts/doc-drift.md, build-and-deploy.md]
tags: [release, upstream]
---

# Release (none for the fork)

CEM_RevitMCP has **no tag release**. The add-in is built and deployed through **CEM_RibbonUI**
([build and deploy](build-and-deploy.md)); the MCP server runs from `server/`, installed in its venv
([server](../modules/server.md)).

## History

Upstream's machinery (2026-02-25 commits `d9054d2`…`47ddda2`, version `1.0.0` in `a61a0d8`) was deleted on
2026-11-27 ([CEM_Workspace#10](../sources/issues/CEMENGAL-CEM_Workspace-10.md), pass 2):

- `scripts/release.ps1` discarded all uncommitted changes after a y/N prompt, wrote the version into
  `server/package.json` and `plugin/Properties/AssemblyInfo.cs`, then committed and tagged.
- `.github/workflows/release.yml` built the Node server on tag, msbuilt `mcp-servers-for-revit.sln` for R20–R26,
  zipped per Revit version, and published the npm package through OIDC.

It had been broken for the fork since `aa88b96` (the solution renamed to `CEM_RevitMCP.sln`, Node 18 below the
server's `>=20`, upstream's npm identity, no sibling `CEM_RevitAPI` in CI), and the Python server
([0028](../decisions/0028-python-mcp-server.md)) left it nothing to publish. The guard
`server/tests/guards/test_no_node_server.py` fails if an npm command or the old build path comes back outside `docs/`.
