"""arch_*: architecture (Autodesk.Revit.DB.Architecture): walls, floors, ceilings, roofs, rooms, areas, stairs, railings, openings.

Each tool keeps the name, description and input schema the TS server published (tests/fixtures/ts-tools-list.json),
and the params and wording of its TS handler (tests/fixtures/ts-tool-calls.json).
"""

from .base import Arg, ArgOr, Fixed, Params, RevitTool


TOOLS = [
    RevitTool(
        name='arch_create_area',
        role='editor',
        description='Place areas at points (mm) in an area plan view.',
        failure='arch_create_area failed',
        params=Params(spread=False, areaViewId=Arg(), points=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'areaViewId': {
                    'type': 'integer',
                    'description': 'Area plan view id',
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
                    'description': 'Points (mm)',
                },
            },
            'required': ['areaViewId', 'points'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_area_plan',
        role='editor',
        description='Create an area plan view for an area scheme and level (resolved by name).',
        failure='arch_create_area_plan failed',
        params=Params(spread=False, level=ArgOr(''), schemeName=ArgOr(''), name=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'level': {
                    'type': 'string',
                },
                'schemeName': {
                    'type': 'string',
                    'description': 'Area scheme name',
                },
                'name': {
                    'type': 'string',
                    'description': 'View name',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_ceiling',
        role='editor',
        description='Create a ceiling from a closed boundary of points (mm). The loop auto-closes. Ceiling type and level are resolved by name (or defaulted). Requires Revit 2022 or newer.',
        failure='arch_create_ceiling failed',
        params=Params(spread=False, boundary=Arg(), typeName=ArgOr(''), level=ArgOr(''), structural=Fixed(False)),
        input_schema={
            'type': 'object',
            'properties': {
                'boundary': {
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
                    'minItems': 3,
                    'description': 'Closed boundary points (mm); auto-closed',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Ceiling type name or id',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
            },
            'required': ['boundary'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_curtain_wall',
        role='editor',
        description='Create a curtain wall along a line (mm). Uses a curtain wall type (resolved by name, or the first curtain type) and a level.',
        failure='arch_create_curtain_wall failed',
        params=Params(spread=False, start=Arg(), end=Arg(), height=Arg(), typeName=ArgOr(''), level=ArgOr('')),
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
                        },
                    },
                    'required': ['x', 'y', 'z'],
                    'additionalProperties': False,
                    'description': 'Point in mm',
                },
                'end': {
                    '$ref': '#/properties/start',
                },
                'height': {
                    'type': 'number',
                    'default': 3000,
                    'description': 'Height in mm',
                },
                'typeName': {
                    'type': 'string',
                },
                'level': {
                    'type': 'string',
                },
            },
            'required': ['start', 'end'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_floor',
        role='editor',
        description='Create a floor from a closed boundary of points (mm). The loop auto-closes. Floor type and level are resolved by name (or defaulted).',
        failure='arch_create_floor failed',
        params=Params(spread=False, boundary=Arg(), typeName=ArgOr(''), level=ArgOr(''), structural=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'boundary': {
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
                    'minItems': 3,
                    'description': 'Closed boundary points (mm); auto-closed',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Floor type name or id',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
                'structural': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Mark as structural',
                },
            },
            'required': ['boundary'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_opening',
        role='editor',
        description='Create an opening in a host element. If the host is a wall, a rectangular opening is made between the two extreme corners of the boundary. For floors/roofs/ceilings, a vertical shaft-style opening is cut using the boundary profile (mm).',
        failure='arch_create_opening failed',
        input_schema={
            'type': 'object',
            'properties': {
                'hostId': {
                    'type': 'integer',
                    'description': 'Host element id (wall, floor, roof, ceiling)',
                },
                'boundary': {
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
                    'minItems': 2,
                    'description': 'Boundary points in mm (2 corners for a wall; a closed loop for a shaft)',
                },
            },
            'required': ['hostId', 'boundary'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_railing',
        role='editor',
        description='Create railings on an existing stairs/ramp host. position: Treads or Stringer. Railing type resolved by name.',
        failure='arch_create_railing failed',
        params=Params(spread=False, hostId=Arg(), typeName=ArgOr(''), position=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'hostId': {
                    'type': 'integer',
                    'description': 'Stairs/ramp host id',
                },
                'typeName': {
                    'type': 'string',
                },
                'position': {
                    'type': 'string',
                    'enum': ['Treads', 'Stringer'],
                    'default': 'Treads',
                },
            },
            'required': ['hostId'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_roof',
        role='editor',
        description='Create a footprint roof from a closed boundary of points (mm). Roof type and level resolved by name (or defaulted).',
        failure='arch_create_roof failed',
        params=Params(spread=False, boundary=Arg(), typeName=ArgOr(''), level=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'boundary': {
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
                    'minItems': 3,
                    'description': 'Closed boundary (mm)',
                },
                'typeName': {
                    'type': 'string',
                },
                'level': {
                    'type': 'string',
                },
            },
            'required': ['boundary'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_room',
        role='editor',
        description='Create rooms at points (mm) on a level, or omit points to auto-place rooms in all enclosed regions. Optional parallel names and tagging. Rooms require bounding elements (walls/separators) to enclose the point.',
        failure='arch_create_room failed',
        params=Params(spread=False, points=ArgOr([]), level=ArgOr(''), tag=Arg(), names=ArgOr([])),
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
                    'description': 'Points (mm) to place rooms; omit to auto-place in all enclosed regions',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
                'tag': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Tag each created room',
                },
                'names': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': 'Optional names parallel to points',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_separator',
        role='editor',
        description='Create room/area/space separation lines from a polyline (mm) in a view. kind: room|area|space.',
        failure='arch_create_separator failed',
        params=Params(spread=False, kind=Arg(), points=Arg(), viewId=Arg(), closed=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'kind': {
                    'type': 'string',
                    'enum': ['room', 'area', 'space'],
                    'default': 'room',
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
                    'minItems': 2,
                    'description': 'Polyline points (mm)',
                },
                'viewId': {
                    'type': 'integer',
                    'default': -1,
                    'description': '-1 = active view',
                },
                'closed': {
                    'type': 'boolean',
                    'default': True,
                },
            },
            'required': ['points'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_stairs',
        role='editor',
        description='Create a straight-run stair between two levels. Provide the run start/end (mm) defining direction and length, plus width. Type and levels resolved by name.',
        failure='arch_create_stairs failed',
        params=Params(spread=False, baseLevel=ArgOr(''), topLevel=ArgOr(''), runStart=Arg(), runEnd=Arg(), width=Arg(), typeName=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'baseLevel': {
                    'type': 'string',
                },
                'topLevel': {
                    'type': 'string',
                },
                'runStart': {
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
                'runEnd': {
                    '$ref': '#/properties/runStart',
                },
                'width': {
                    'type': 'number',
                    'default': 1000,
                    'description': 'Run width mm',
                },
                'typeName': {
                    'type': 'string',
                },
            },
            'required': ['runStart', 'runEnd'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_create_wall',
        role='editor',
        description='Create straight walls between points (mm). Wall type and level are resolved by name (or defaulted). Height comes from the segment or the request default. Optional base offset (mm), flip, and structural flag.',
        failure='arch_create_wall failed',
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
                                'description': 'Wall start (mm)',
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
                                'description': 'Wall end (mm)',
                            },
                            'height': {
                                'type': 'number',
                                'description': "This wall's height in mm (overrides default)",
                            },
                        },
                        'required': ['start', 'end'],
                        'additionalProperties': False,
                    },
                    'minItems': 1,
                    'description': 'Wall runs to create',
                },
                'typeName': {
                    'type': 'string',
                    'description': 'Wall type name or id',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id; omit for lowest level',
                },
                'height': {
                    'type': 'number',
                    'default': 3000,
                    'description': 'Default wall height in mm',
                },
                'baseOffset': {
                    'type': 'number',
                    'default': 0,
                    'description': 'Base offset from level in mm',
                },
                'flip': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Flip the wall orientation',
                },
                'structural': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Create as a structural wall',
                },
            },
            'required': ['segments'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_join_geometry',
        role='editor',
        description='Join geometry between two elements (e.g. wall and floor).',
        failure='arch_join_geometry failed',
        input_schema={
            'type': 'object',
            'properties': {
                'firstId': {
                    'type': 'integer',
                },
                'secondId': {
                    'type': 'integer',
                },
            },
            'required': ['firstId', 'secondId'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='arch_unjoin_geometry',
        role='editor',
        description='Unjoin geometry between two previously-joined elements.',
        failure='arch_unjoin_geometry failed',
        input_schema={
            'type': 'object',
            'properties': {
                'firstId': {
                    'type': 'integer',
                },
                'secondId': {
                    'type': 'integer',
                },
            },
            'required': ['firstId', 'secondId'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
]
