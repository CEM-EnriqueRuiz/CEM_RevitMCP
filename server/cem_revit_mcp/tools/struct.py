"""struct_*: structure (Autodesk.Revit.DB.Structure): beams, braces, columns, foundations.

Each tool keeps the name, description and input schema the TS server published (tests/fixtures/ts-tools-list.json),
and the params and wording of its TS handler (tests/fixtures/ts-tool-calls.json).
"""

from .base import ArgOr, Params, RevitTool


TOOLS = [
    RevitTool(
        name='struct_create_beam',
        role='editor',
        description='Create a single structural beam (line-based) from start to end (mm) on a level, using a Structural Framing family type (by name/id; first available if omitted). For a grid of beams use create_structural_framing_system instead.',
        failure='struct_create_beam failed',
        params=Params(typeName=ArgOr(''), level=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'start': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            'type': 'number',
                        },
                        'y': {
                            'type': 'number',
                        },
                        'z': {
                            'type': 'number',
                            'default': 0,
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Beam start (mm)',
                },
                'end': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            '$ref': '#/properties/start/properties/x',
                        },
                        'y': {
                            '$ref': '#/properties/start/properties/y',
                        },
                        'z': {
                            '$ref': '#/properties/start/properties/z',
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Beam end (mm)',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Structural Framing type name or id',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
            },
            'required': ['start', 'end'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='struct_create_brace',
        role='editor',
        description='Create a structural brace (line-based) from start to end (mm) on a level, using a Structural Framing family type (by name/id; first available if omitted). Braces are typically diagonal between levels.',
        failure='struct_create_brace failed',
        params=Params(typeName=ArgOr(''), level=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'start': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            'type': 'number',
                        },
                        'y': {
                            'type': 'number',
                        },
                        'z': {
                            'type': 'number',
                            'default': 0,
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Brace start (mm)',
                },
                'end': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            '$ref': '#/properties/start/properties/x',
                        },
                        'y': {
                            '$ref': '#/properties/start/properties/y',
                        },
                        'z': {
                            '$ref': '#/properties/start/properties/z',
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Brace end (mm)',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Structural Framing type name or id',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
            },
            'required': ['start', 'end'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='struct_create_column',
        role='editor',
        description='Create a structural column at a point (mm) on a base level, using a Structural Columns family type (by name/id; first available if omitted). Optionally set a top level by name/id so the column spans between levels.',
        failure='struct_create_column failed',
        params=Params(typeName=ArgOr(''), baseLevel=ArgOr(''), topLevel=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'location': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            'type': 'number',
                        },
                        'y': {
                            'type': 'number',
                        },
                        'z': {
                            'type': 'number',
                            'default': 0,
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Column location (mm)',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Structural Columns type name or id',
                },
                'baseLevel': {
                    'type': 'string',
                    'description': 'Base level name or id; omit for lowest level',
                },
                'topLevel': {
                    'type': 'string',
                    'description': 'Top level name or id (optional)',
                },
            },
            'required': ['location'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='struct_create_foundation',
        role='editor',
        description='Create an isolated structural foundation (footing) at a point (mm) on a level, using a Structural Foundation family type (by name/id; first available if omitted). For footing under a column, place at the column location.',
        failure='struct_create_foundation failed',
        params=Params(typeName=ArgOr(''), level=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'location': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            'type': 'number',
                        },
                        'y': {
                            'type': 'number',
                        },
                        'z': {
                            'type': 'number',
                            'default': 0,
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Footing location (mm)',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Structural Foundation type name or id',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
            },
            'required': ['location'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
]
