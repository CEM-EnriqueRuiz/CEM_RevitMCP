"""parent_*: the linked-model (IFC) to native reconstruction pipeline.

Each tool keeps the name, description and input schema the TS server published (tests/fixtures/ts-tools-list.json),
and the params and wording of its TS handler (tests/fixtures/ts-tool-calls.json).
"""

from .base import Arg, ArgOr, Params, RevitTool


TOOLS = [
    RevitTool(
        name='parent_link_extract_geometry',
        role='lector',
        description='PARENT TOOL — read-only first step of the linked-model → native pipeline. Inspect a loaded Revit/IFC link: returns element counts by category and (optionally) per-element geometry summaries (bbox min/max and volume in mm, with the link transform applied). Use this instead of hand-writing a send_code_to_revit recipe to read a link.',
        failure='parent_link_extract_geometry failed',
        params=Params(spread=False, linkName=ArgOr(''), categories=ArgOr([]), includeGeometry=ArgOr(False), maxElements=ArgOr(500)),
        input_schema={
            'type': 'object',
            'properties': {
                'linkName': {
                    'type': 'string',
                    'description': 'Revit link name or id; omit for the first loaded link',
                },
                'categories': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': 'Restrict to these categories (BuiltInCategory names like OST_Walls, or display names). Omit for all model categories',
                },
                'includeGeometry': {
                    'type': 'boolean',
                    'description': 'Also extract per-element bbox/volume summaries (heavier). Default false',
                },
                'maxElements': {
                    'type': 'integer',
                    'description': 'Cap on elements in the geometry list. Default 500',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='parent_reconstruct_native',
        role='editor',
        description="PARENT TOOL — write. Rebuild a linked model's elements of one category as native Revit elements (robust DirectShape copy of the source solids). Idempotent: each rebuild is tagged with a CEMAI app-id and carries a back-pointer to its source element, so re-running with clearPrevious removes the prior pass first. This replaces the hand-written link→native send_code_to_revit recipes. Validate the result with parent_validate_deviation.",
        failure='parent_reconstruct_native failed',
        params=Params(spread=False, linkName=ArgOr(''), category=Arg(), mode=ArgOr('directshape'), clearPrevious=ArgOr(True), roundMm=ArgOr(5), maxElements=ArgOr(2000)),
        input_schema={
            'type': 'object',
            'properties': {
                'linkName': {
                    'type': 'string',
                    'description': 'Revit link name or id; omit for the first loaded link',
                },
                'category': {
                    'type': 'string',
                    'description': 'Source category to reconstruct (e.g. OST_Walls, OST_StructuralFraming, OST_StructuralColumns)',
                },
                'mode': {
                    'type': 'string',
                    'enum': ['directshape', 'native'],
                    'description': "'directshape' (robust generic solid copy, default) or 'native' (reserved; currently falls back to directshape)",
                },
                'clearPrevious': {
                    'type': 'boolean',
                    'description': 'Delete the prior CEMAI-tagged reconstruction for this category before rebuilding. Default true (idempotent)',
                },
                'roundMm': {
                    'type': 'number',
                    'description': 'Rounding step in mm for any derived sizing. Default 5',
                },
                'maxElements': {
                    'type': 'integer',
                    'description': 'Cap on source elements processed. Default 2000',
                },
            },
            'required': ['category'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='parent_solid_to_member_params',
        role='lector',
        description="PARENT TOOL — read-only. Derive linear-member parameters from a linked element's geometry: best-fit centerline start/end, cross-section breadth×height, length and nearest level (all mm). Supply explicit linkElementIds or a category. Feed the result into struct_create_beam / struct_create_column / arch_create_wall to place fully-typed native elements.",
        failure='parent_solid_to_member_params failed',
        params=Params(spread=False, linkName=ArgOr(''), linkElementIds=ArgOr([]), category=ArgOr(''), roundMm=ArgOr(5), maxElements=ArgOr(500)),
        input_schema={
            'type': 'object',
            'properties': {
                'linkName': {
                    'type': 'string',
                    'description': 'Revit link name or id; omit for the first loaded link',
                },
                'linkElementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'description': 'Specific link element ids to measure',
                },
                'category': {
                    'type': 'string',
                    'description': 'Category to measure when no ids given (e.g. OST_StructuralFraming)',
                },
                'roundMm': {
                    'type': 'number',
                    'description': 'Round derived section/length to this step in mm (0 = none). Default 5',
                },
                'maxElements': {
                    'type': 'integer',
                    'description': 'Cap on elements measured. Default 500',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='parent_validate_deviation',
        role='lector',
        description="PARENT TOOL — read-only QC for parent_reconstruct_native. For every CEMAI-tagged native rebuild, sample the source link's surfaces and measure the distance to the nearest native face. Returns per-item avg/worst deviation (mm), the count over tolerance, and overall avg/worst. Use after reconstructing to confirm the native model matches the linked source.",
        failure='parent_validate_deviation failed',
        params=Params(spread=False, linkName=ArgOr(''), appId=ArgOr('CEMAI'), toleranceMm=ArgOr(300), maxElements=ArgOr(1000)),
        input_schema={
            'type': 'object',
            'properties': {
                'linkName': {
                    'type': 'string',
                    'description': 'Revit link name or id holding the source geometry; omit for the first loaded link',
                },
                'appId': {
                    'type': 'string',
                    'description': "App-id tag used on the native rebuild. Default 'CEMAI'",
                },
                'toleranceMm': {
                    'type': 'number',
                    'description': 'Flag an item when its worst surface distance exceeds this (mm). Default 300',
                },
                'maxElements': {
                    'type': 'integer',
                    'description': 'Cap on items validated. Default 1000',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
]
