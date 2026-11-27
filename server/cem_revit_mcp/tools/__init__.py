"""The tools, one module per domain (decisions 0003/0004: the prefix is the domain). Listed here, statically: this
replaces the TS server's runtime directory scan (register.ts) and the bundle's generated registry (0015)."""

from . import arch, cem, coord, core, family, mep, parent, struct, viz
from .base import RevitTool

ALL_TOOLS: list[RevitTool] = sorted(
    [*core.TOOLS, *arch.TOOLS, *mep.TOOLS, *struct.TOOLS, *family.TOOLS, *viz.TOOLS, *coord.TOOLS, *parent.TOOLS, *cem.TOOLS],
    key=lambda tool: tool.name,
)
