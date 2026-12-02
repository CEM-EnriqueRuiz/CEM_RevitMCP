"""mep_*: MEP (Autodesk.Revit.DB.Mechanical, .Plumbing, .Electrical): ducts, pipes, conduit, cable tray, equipment, spaces, systems.

Each tool keeps the name, description and input schema the TS server published (tests/fixtures/ts-tools-list.json),
and the params and wording of its TS handler (tests/fixtures/ts-tool-calls.json).
"""

from .base import Arg, ArgOr, Params, RevitTool


TOOLS = [
    RevitTool(
        name='mep_create_cable_tray',
        role='editor',
        description='Create straight cable trays between points (mm). Cable tray type and level are resolved by name (or defaulted). Optional width/height per segment (mm).',
        failure='mep_create_cable_tray failed',
        params=Params(spread=False, segments=Arg(), typeName=ArgOr(''), level=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'segments': {
                    'type': 'array',
                    'items': {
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
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Run start (mm)',
                            },
                            'end': {
                                'type': 'object',
                                'properties': {
                                    'x': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/x',
                                    },
                                    'y': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/y',
                                    },
                                    'z': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/z',
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Run end (mm)',
                            },
                            'width': {
                                'type': 'number',
                                'description': 'Cable tray width in mm',
                            },
                            'height': {
                                'type': 'number',
                                'description': 'Cable tray height in mm',
                            },
                        },
                        'required': ['start', 'end'],
                        'additionalProperties': False,
                    },
                    'minItems': 1,
                    'description': 'Cable tray runs to create',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Cable tray type name or id',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
            },
            'required': ['segments'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='mep_create_conduit',
        role='editor',
        description='Create straight conduits between points (mm). Conduit type and level are resolved by name (or defaulted). Optional diameter per segment (mm).',
        failure='mep_create_conduit failed',
        params=Params(spread=False, segments=Arg(), typeName=ArgOr(''), level=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'segments': {
                    'type': 'array',
                    'items': {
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
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Run start (mm)',
                            },
                            'end': {
                                'type': 'object',
                                'properties': {
                                    'x': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/x',
                                    },
                                    'y': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/y',
                                    },
                                    'z': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/z',
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Run end (mm)',
                            },
                            'diameter': {
                                'type': 'number',
                                'description': 'Conduit diameter in mm',
                            },
                        },
                        'required': ['start', 'end'],
                        'additionalProperties': False,
                    },
                    'minItems': 1,
                    'description': 'Conduit runs to create',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Conduit type name or id',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
            },
            'required': ['segments'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='mep_create_duct',
        role='editor',
        description='Create straight ducts between points (mm). System type, duct type and level are resolved by name (or defaulted). Per segment, set either a round diameter or rectangular width/height (mm).',
        failure='mep_create_duct failed',
        params=Params(spread=False, segments=Arg(), typeName=ArgOr(''), systemTypeName=ArgOr(''), level=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'segments': {
                    'type': 'array',
                    'items': {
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
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Run start (mm)',
                            },
                            'end': {
                                'type': 'object',
                                'properties': {
                                    'x': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/x',
                                    },
                                    'y': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/y',
                                    },
                                    'z': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/z',
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Run end (mm)',
                            },
                            'diameter': {
                                'type': 'number',
                                'description': 'Round duct diameter in mm',
                            },
                            'width': {
                                'type': 'number',
                                'description': 'Rectangular duct width in mm',
                            },
                            'height': {
                                'type': 'number',
                                'description': 'Rectangular duct height in mm',
                            },
                        },
                        'required': ['start', 'end'],
                        'additionalProperties': False,
                    },
                    'minItems': 1,
                    'description': 'Duct runs to create',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Duct type name or id',
                },
                'systemTypeName': {
                    'type': 'string',
                    'description': 'Mechanical system type name or id',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
            },
            'required': ['segments'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='mep_create_pipe',
        role='editor',
        description='Create straight pipes between points (mm). Piping system type, pipe type and level are resolved by name (or defaulted). Optional diameter per segment (mm).',
        failure='mep_create_pipe failed',
        params=Params(spread=False, segments=Arg(), typeName=ArgOr(''), systemTypeName=ArgOr(''), level=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'segments': {
                    'type': 'array',
                    'items': {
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
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Run start (mm)',
                            },
                            'end': {
                                'type': 'object',
                                'properties': {
                                    'x': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/x',
                                    },
                                    'y': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/y',
                                    },
                                    'z': {
                                        '$ref': '#/properties/segments/items/properties/start/properties/z',
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Run end (mm)',
                            },
                            'diameter': {
                                'type': 'number',
                                'description': 'Pipe diameter in mm',
                            },
                        },
                        'required': ['start', 'end'],
                        'additionalProperties': False,
                    },
                    'minItems': 1,
                    'description': 'Pipe runs to create',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Pipe type name or id',
                },
                'systemTypeName': {
                    'type': 'string',
                    'description': 'Piping system type name or id',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
            },
            'required': ['segments'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='mep_create_space',
        role='editor',
        description='Create MEP spaces. Provide points (mm) to place a space at each, or omit points to auto-place spaces in all enclosed regions on the level. Optionally tag each created space.',
        failure='mep_create_space failed',
        params=Params(spread=False, points=ArgOr([]), level=ArgOr(''), tag=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'points': {
                    'type': 'array',
                    'items': {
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
                            },
                        },
                        'required': ['x', 'y', 'z'],
                        'additionalProperties': False,
                        'description': 'Point in mm',
                    },
                    'description': 'Points (mm) to place spaces; omit to auto-place in all enclosed regions',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
                'tag': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Tag each created space',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='mep_get_system_info',
        role='lector',
        description='Read the MEP system that an element belongs to (or that the id itself is): system name, type, member element ids, and flow. Read-only — use it to review duct/pipe/electrical system topology before editing.',
        failure='mep_get_system_info failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementId': {
                    'type': 'integer',
                    'description': 'An element id in the system, or a system element id',
                },
            },
            'required': ['elementId'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='mep_place_equipment',
        role='editor',
        description='Place a loadable family (MEP equipment, fixture, terminal or device — resolved by type name) at one or more points (mm) on a level, with an optional Z-axis rotation in degrees. Works for any family type, not just MEP.',
        failure='mep_place_equipment failed',
        params=Params(spread=False, typeName=Arg(), points=Arg(), level=ArgOr(''), rotation=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'typeName': {
                    'type': 'string',
                    'description': 'Family type name or id, e.g. "VAV Box" or "Family : Type"',
                },
                'points': {
                    'type': 'array',
                    'items': {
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
                            },
                        },
                        'required': ['x', 'y', 'z'],
                        'additionalProperties': False,
                        'description': 'Point in mm',
                    },
                    'minItems': 1,
                    'description': 'Placement points (mm)',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
                'rotation': {
                    'type': 'number',
                    'default': 0,
                    'description': 'Rotation about Z in degrees',
                },
            },
            'required': ['typeName', 'points'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
]
