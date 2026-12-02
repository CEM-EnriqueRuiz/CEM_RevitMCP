"""coord_*: coordination: links, worksets, phases, purge and audit (Core by namespace, its own prefix).

Each tool keeps the name, description and input schema the TS server published (tests/fixtures/ts-tools-list.json),
and the params and wording of its TS handler (tests/fixtures/ts-tool-calls.json).
"""

from .base import Arg, ArgOr, Params, RevitTool


TOOLS = [
    RevitTool(
        name='coord_audit_model',
        role='lector',
        description='Read-only model-health audit: warning count + top recurring warnings, group type/instance counts, in-place family count, link count, design option count, unused-element count (Revit 2024+), and worksharing status. Use to triage a model before cleanup.',
        failure='coord_audit_model failed',
        params=Params(spread=False),
        input_schema={
            '$schema': 'http://json-schema.org/draft-07/schema#',
            'type': 'object',
            'properties': {},
        },
    ),
    RevitTool(
        name='coord_link_model',
        role='editor',
        description='Manage linked models. action=list returns all Revit/CAD links with status and instances; load links a file by absolute path (.rvt creates a RevitLink type+instance; .dwg/.dxf/.dgn as a CAD link); reload/unload/remove act on an existing Revit link by id or name. IFC: open+link the resulting .rvt instead.',
        failure='coord_link_model failed',
        params=Params(path=ArgOr(''), linkId=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'action': {
                    'type': 'string',
                    'enum': ['list', 'load', 'reload', 'unload', 'remove'],
                    'default': 'list',
                    'description': 'Operation',
                },
                'path': {
                    'type': 'string',
                    'description': 'Absolute file path (load): .rvt, .dwg, .dxf, .dgn',
                },
                'linkId': {
                    'type': 'string',
                    'description': 'Link id or name (reload/unload/remove)',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='coord_manage_phases',
        role='editor',
        description="Manage phases. action=list returns phases and phase filters. action=set_element_phase sets Phase Created and/or Phase Demolished on the given elementIds (phase by name or id; pass phaseDemolished='None' to clear demolition). Per-element failures are reported, not fatal.",
        failure='coord_manage_phases failed',
        params=Params(spread=False, action=Arg(), elementIds=ArgOr([]), phaseCreated=ArgOr(''), phaseDemolished=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'action': {
                    'type': 'string',
                    'enum': ['list', 'set_element_phase'],
                    'default': 'list',
                    'description': 'Operation',
                },
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'description': 'Elements to update (set_element_phase)',
                },
                'phaseCreated': {
                    'type': 'string',
                    'description': 'Phase name/id to set as Phase Created',
                },
                'phaseDemolished': {
                    'type': 'string',
                    'description': "Phase name/id to set as Phase Demolished; 'None' clears it",
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='coord_manage_worksets',
        role='editor',
        description='Manage worksets in a WORKSHARED model (fails clearly otherwise). action=list returns user worksets; create makes one (idempotent by name); set_active sets the active workset; assign moves the given elementIds into the named workset.',
        failure='coord_manage_worksets failed',
        params=Params(name=ArgOr(''), elementIds=ArgOr([])),
        input_schema={
            'type': 'object',
            'properties': {
                'action': {
                    'type': 'string',
                    'enum': ['list', 'create', 'set_active', 'assign'],
                    'default': 'list',
                    'description': 'Operation',
                },
                'name': {
                    'type': 'string',
                    'description': 'Workset name (create/set_active/assign)',
                },
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'description': 'Elements to assign (assign mode)',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='coord_purge_unused',
        role='editor',
        description='Purge unused elements (unused types, patterns, materials, etc.). Requires Revit 2024+. Optionally limit to BuiltInCategory names. Set dryRun=true to report candidates (with a sample) without deleting. Returns candidate and deleted counts.',
        failure='coord_purge_unused failed',
        params=Params(spread=False, categories=ArgOr([]), dryRun=ArgOr(False)),
        input_schema={
            'type': 'object',
            'properties': {
                'categories': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': 'Limit to categories, e.g. ["OST_Walls"]; omit for all',
                },
                'dryRun': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Report only, do not delete',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
]
