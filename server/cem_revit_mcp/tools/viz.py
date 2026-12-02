"""viz_*: materials and appearance (Autodesk.Revit.DB.Visual).

Each tool keeps the name, description and input schema the TS server published (tests/fixtures/ts-tools-list.json),
and the params and wording of its TS handler (tests/fixtures/ts-tool-calls.json).
"""

from .base import ArgOr, Params, RevitTool


TOOLS = [
    RevitTool(
        name='viz_assign_material',
        role='editor',
        description='Assign a material to elements. mode="parameter" (default) sets the element/type "Material" parameter; mode="paint" paints all faces of each element with the material. Material resolved by name or id. Per-element failures are reported in warnings, not fatal.',
        failure='viz_assign_material failed',
        input_schema={
            'type': 'object',
            'properties': {
                'material': {
                    'type': 'string',
                    'description': 'Material name or id to assign',
                },
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Element ids to assign the material to',
                },
                'mode': {
                    'type': 'string',
                    'enum': ['parameter', 'paint'],
                    'default': 'parameter',
                    'description': 'Assignment mode',
                },
            },
            'required': ['material', 'elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='viz_create_material',
        role='editor',
        description='Create a material (or update it if the name already exists — idempotent). Set shading color [r,g,b], transparency (0-100), shininess (0-128), smoothness (0-100), optional surface/cut fill patterns (by name/id) and an existing appearance asset (by name) for rendering. Returns the material id and what was applied.',
        failure='viz_create_material failed',
        input_schema={
            'type': 'object',
            'properties': {
                'name': {
                    'type': 'string',
                    'description': 'Material name (reused if it already exists)',
                },
                'colorRgb': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                        'minimum': 0,
                        'maximum': 255,
                    },
                    'minItems': 3,
                    'maxItems': 3,
                    'description': 'Shading color [r,g,b]',
                },
                'transparency': {
                    'type': 'integer',
                    'minimum': 0,
                    'maximum': 100,
                    'description': 'Transparency 0-100',
                },
                'shininess': {
                    'type': 'integer',
                    'minimum': 0,
                    'maximum': 128,
                    'description': 'Shininess 0-128',
                },
                'smoothness': {
                    'type': 'integer',
                    'minimum': 0,
                    'maximum': 100,
                    'description': 'Smoothness 0-100',
                },
                'surfacePatternName': {
                    'type': 'string',
                    'description': 'Surface foreground fill pattern name or id',
                },
                'cutPatternName': {
                    'type': 'string',
                    'description': 'Cut foreground fill pattern name or id',
                },
                'appearanceAssetName': {
                    'type': 'string',
                    'description': 'Existing appearance asset name to assign',
                },
            },
            'required': ['name'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='viz_list_materials',
        role='lector',
        description='List materials in the document with id, name, shading color [r,g,b], transparency and material class. Use this for discovery before assigning or editing materials. Optional case-insensitive name substring filter.',
        failure='viz_list_materials failed',
        params=Params(spread=False, nameFilter=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'nameFilter': {
                    'type': 'string',
                    'description': 'Case-insensitive substring to filter material names',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='viz_set_material_appearance',
        role='editor',
        description="Edit an EXISTING material's shading graphics: color [r,g,b], transparency (0-100), shininess (0-128), smoothness (0-100), surface/cut fill patterns (by name/id), and appearance asset (by name). Material resolved by name or id. Only the provided fields are changed.",
        failure='viz_set_material_appearance failed',
        input_schema={
            'type': 'object',
            'properties': {
                'material': {
                    'type': 'string',
                    'description': 'Material name or id to modify',
                },
                'colorRgb': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                        'minimum': 0,
                        'maximum': 255,
                    },
                    'minItems': 3,
                    'maxItems': 3,
                    'description': 'Shading color [r,g,b]',
                },
                'transparency': {
                    'type': 'integer',
                    'minimum': 0,
                    'maximum': 100,
                    'description': 'Transparency 0-100',
                },
                'shininess': {
                    'type': 'integer',
                    'minimum': 0,
                    'maximum': 128,
                    'description': 'Shininess 0-128',
                },
                'smoothness': {
                    'type': 'integer',
                    'minimum': 0,
                    'maximum': 100,
                    'description': 'Smoothness 0-100',
                },
                'surfacePatternName': {
                    'type': 'string',
                    'description': 'Surface foreground fill pattern name or id',
                },
                'cutPatternName': {
                    'type': 'string',
                    'description': 'Cut foreground fill pattern name or id',
                },
                'appearanceAssetName': {
                    'type': 'string',
                    'description': 'Existing appearance asset name to assign',
                },
            },
            'required': ['material'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
]
