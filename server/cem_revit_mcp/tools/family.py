"""family_*: families: load, place, types, and authoring geometry and parameters on the family document.

Each tool keeps the name, description and input schema the TS server published (tests/fixtures/ts-tools-list.json),
and the params and wording of its TS handler (tests/fixtures/ts-tool-calls.json).
"""

from .base import Arg, ArgOr, Params, RevitTool


TOOLS = [
    RevitTool(
        name='family_add_parameter',
        role='editor',
        description='Add a parameter to the family currently open in the Family Editor (an .rfa). Fails clearly if the active document is a project, not a family. Optional formula. Works across Revit versions.',
        failure='family_add_parameter failed',
        params=Params(spread=False, name=Arg(), dataType=Arg(), group=Arg(), isInstance=Arg(), formula=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'name': {
                    'type': 'string',
                    'description': 'Parameter name',
                },
                'dataType': {
                    'type': 'string',
                    'enum': ['Text', 'Integer', 'Number', 'Length', 'Area', 'Volume', 'Angle', 'YesNo', 'Material'],
                    'default': 'Text',
                    'description': 'Parameter data type',
                },
                'group': {
                    'type': 'string',
                    'enum': ['Data', 'Text', 'IdentityData', 'Dimensions', 'Construction', 'General', 'Materials'],
                    'default': 'Data',
                    'description': 'UI group in the properties palette',
                },
                'isInstance': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Instance parameter (else type)',
                },
                'formula': {
                    'type': 'string',
                    'description': 'Optional formula to set on the new parameter',
                },
            },
            'required': ['name'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_add_reference_plane',
        role='editor',
        description='FAMILY EDITOR ONLY (fails clearly in a project): add a named reference plane defined by bubbleEnd, freeEnd and a cutVectorPoint (all mm). Reference planes are the dimensioning/constraint backbone for parametric families.',
        failure='family_add_reference_plane failed',
        params=Params(name=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'bubbleEnd': {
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
                    'description': 'Bubble end (mm)',
                },
                'freeEnd': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            '$ref': '#/properties/bubbleEnd/properties/x',
                        },
                        'y': {
                            '$ref': '#/properties/bubbleEnd/properties/y',
                        },
                        'z': {
                            '$ref': '#/properties/bubbleEnd/properties/z',
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Free end (mm)',
                },
                'cutVectorPoint': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            '$ref': '#/properties/bubbleEnd/properties/x',
                        },
                        'y': {
                            '$ref': '#/properties/bubbleEnd/properties/y',
                        },
                        'z': {
                            '$ref': '#/properties/bubbleEnd/properties/z',
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': "Third point giving the plane's cut vector (mm)",
                },
                'name': {
                    'type': 'string',
                    'description': 'Optional reference plane name',
                },
            },
            'required': ['bubbleEnd', 'freeEnd', 'cutVectorPoint'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_add_type',
        role='editor',
        description='Add a new type to the family currently open in the Family Editor (an .rfa). Fails clearly if the active document is a project, not a family.',
        failure='family_add_type failed',
        input_schema={
            'type': 'object',
            'properties': {
                'typeName': {
                    'type': 'string',
                    'description': 'Name for the new family type',
                },
            },
            'required': ['typeName'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_associate_parameter',
        role='editor',
        description="FAMILY EDITOR ONLY (fails clearly in a project): make a family parametric by associating an element's instance parameter to a family parameter. Create the family parameter first with family_add_parameter. This is what lets a family type drive its geometry/dimensions.",
        failure='family_associate_parameter failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementId': {
                    'type': 'integer',
                    'description': 'Element id (in the family) whose parameter is driven',
                },
                'elementParameter': {
                    'type': 'string',
                    'description': "Name of the element's parameter to associate",
                },
                'familyParameter': {
                    'type': 'string',
                    'description': 'Name of the family parameter that will drive it',
                },
            },
            'required': ['elementId', 'elementParameter', 'familyParameter'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_create_extrusion',
        role='editor',
        description='FAMILY EDITOR ONLY (open one with family_open_session first): create a solid or void extrusion in the active family, extruded by height (mm). Profile may have multiple loops (first = outer boundary, the rest = holes) built from straight lines and/or arcs; the sketch plane can be XY/XZ/YZ or an arbitrary {normal,origin} (use planeDef for sloped panels); an optional material (name or id) is assigned to the form. The backbone of modeling loadable family geometry.',
        failure='family_create_extrusion failed',
        params=Params(spread=False, loops=ArgOr([]), profile=ArgOr([]), height=Arg(), plane=ArgOr('XY'), planeDef=ArgOr(None), isSolid=Arg(), material=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'loops': {
                    'type': 'array',
                    'items': {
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
                                            'default': 0,
                                        },
                                    },
                                    'required': ['x', 'y'],
                                    'additionalProperties': False,
                                },
                                'description': 'Polyline vertices (mm), auto-closed with straight segments',
                            },
                            'segments': {
                                'type': 'array',
                                'items': {
                                    'type': 'object',
                                    'properties': {
                                        'start': {
                                            'type': 'object',
                                            'properties': {
                                                'x': {
                                                    '$ref': '#/properties/loops/items/properties/points/items/properties/x',
                                                },
                                                'y': {
                                                    '$ref': '#/properties/loops/items/properties/points/items/properties/y',
                                                },
                                                'z': {
                                                    '$ref': '#/properties/loops/items/properties/points/items/properties/z',
                                                },
                                            },
                                            'required': ['x', 'y'],
                                            'additionalProperties': False,
                                            'description': 'Segment start (mm)',
                                        },
                                        'end': {
                                            'type': 'object',
                                            'properties': {
                                                'x': {
                                                    '$ref': '#/properties/loops/items/properties/points/items/properties/x',
                                                },
                                                'y': {
                                                    '$ref': '#/properties/loops/items/properties/points/items/properties/y',
                                                },
                                                'z': {
                                                    '$ref': '#/properties/loops/items/properties/points/items/properties/z',
                                                },
                                            },
                                            'required': ['x', 'y'],
                                            'additionalProperties': False,
                                            'description': 'Segment end (mm)',
                                        },
                                        'isArc': {
                                            'type': 'boolean',
                                            'default': False,
                                            'description': 'True = arc through mid; false = straight line',
                                        },
                                        'mid': {
                                            '$ref': '#/properties/loops/items/properties/points/items',
                                            'description': 'Arc mid/through point (mm), required when isArc is true',
                                        },
                                    },
                                    'required': ['start', 'end'],
                                    'additionalProperties': False,
                                },
                                'description': 'Explicit segments (lines + arcs); takes precedence over points',
                            },
                        },
                        'additionalProperties': False,
                    },
                    'description': 'Profile loops: first = outer, rest = holes. Each loop uses points or segments',
                },
                'profile': {
                    'type': 'array',
                    'items': {
                        '$ref': '#/properties/loops/items/properties/points/items',
                    },
                    'description': 'LEGACY single closed polygon (mm, >=3). Prefer loops for holes/arcs',
                },
                'height': {
                    'type': 'number',
                    'description': 'Extrusion height in mm (signed: direction along the plane normal)',
                },
                'plane': {
                    'type': 'string',
                    'enum': ['XY', 'XZ', 'YZ'],
                    'description': 'LEGACY sketch-plane normal through the first point. Default XY',
                },
                'planeDef': {
                    'type': 'object',
                    'properties': {
                        'normal': {
                            'type': 'array',
                            'items': {
                                'type': 'number',
                            },
                            'minItems': 3,
                            'maxItems': 3,
                            'description': 'Plane normal [x,y,z] (need not be unit length)',
                        },
                        'origin': {
                            'type': 'object',
                            'properties': {
                                'x': {
                                    '$ref': '#/properties/loops/items/properties/points/items/properties/x',
                                },
                                'y': {
                                    '$ref': '#/properties/loops/items/properties/points/items/properties/y',
                                },
                                'z': {
                                    '$ref': '#/properties/loops/items/properties/points/items/properties/z',
                                },
                            },
                            'required': ['x', 'y'],
                            'additionalProperties': False,
                            'description': 'A point on the plane (mm)',
                        },
                    },
                    'required': ['normal', 'origin'],
                    'additionalProperties': False,
                    'description': 'Arbitrary sketch plane (normal + origin, mm). Takes precedence over plane',
                },
                'isSolid': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'Solid (true) or void cut (false)',
                },
                'material': {
                    'type': 'string',
                    'description': 'Material name or ElementId (as a string) to assign to the form. Optional',
                },
            },
            'required': ['height'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_create_revolution',
        role='editor',
        description='FAMILY EDITOR ONLY (fails clearly in a project): create a solid or void revolution from a closed profile (mm) revolved about an axis (axisStart→axisEnd, mm, on the sketch plane) through start/end angles (degrees, default 0..360).',
        failure='family_create_revolution failed',
        input_schema={
            'type': 'object',
            'properties': {
                'profile': {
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
                                'default': 0,
                            },
                        },
                        'required': ['x', 'y'],
                        'additionalProperties': False,
                    },
                    'minItems': 3,
                    'description': 'Closed profile vertices (mm)',
                },
                'axisStart': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            '$ref': '#/properties/profile/items/properties/x',
                        },
                        'y': {
                            '$ref': '#/properties/profile/items/properties/y',
                        },
                        'z': {
                            '$ref': '#/properties/profile/items/properties/z',
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Revolve axis start (mm)',
                },
                'axisEnd': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            '$ref': '#/properties/profile/items/properties/x',
                        },
                        'y': {
                            '$ref': '#/properties/profile/items/properties/y',
                        },
                        'z': {
                            '$ref': '#/properties/profile/items/properties/z',
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Revolve axis end (mm)',
                },
                'startAngle': {
                    'type': 'number',
                    'default': 0,
                    'description': 'Start angle (deg)',
                },
                'endAngle': {
                    'type': 'number',
                    'default': 360,
                    'description': 'End angle (deg)',
                },
                'plane': {
                    'type': 'string',
                    'enum': ['XY', 'XZ', 'YZ'],
                    'default': 'XZ',
                    'description': 'Sketch-plane normal',
                },
                'isSolid': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'Solid (true) or void cut (false)',
                },
            },
            'required': ['profile', 'axisStart', 'axisEnd'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_create_type',
        role='editor',
        description='Duplicate a loaded family type to a new named type and apply parameter overrides. Project context (works on loaded families, not the family editor). Length/angle values are mm/deg.',
        failure='family_create_type failed',
        params=Params(spread=False, sourceTypeName=Arg(), newTypeName=Arg(), parameters=ArgOr([])),
        input_schema={
            'type': 'object',
            'properties': {
                'sourceTypeName': {
                    'type': 'string',
                    'description': 'Source type name or id to duplicate',
                },
                'newTypeName': {
                    'type': 'string',
                    'description': 'Name for the new type',
                },
                'parameters': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'name': {
                                'type': 'string',
                                'description': 'Parameter name',
                            },
                            'value': {
                                'type': ['string', 'number', 'boolean'],
                                'description': 'Value; mm/deg for length/angle params',
                            },
                        },
                        'required': ['name', 'value'],
                        'additionalProperties': False,
                    },
                    'description': 'Parameter overrides to apply to the new type',
                },
            },
            'required': ['sourceTypeName', 'newTypeName'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_get_types',
        role='lector',
        description="List loaded family types (FamilySymbols) with their family name, type name, category and id. Optionally filter by BuiltInCategory and/or family-name substring, and include each type's parameter names. Read-only — use it to discover what to place.",
        failure='family_get_types failed',
        params=Params(spread=False, category=ArgOr(''), familyName=ArgOr(''), includeParameters=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'category': {
                    'type': 'string',
                    'description': 'BuiltInCategory filter, e.g. "OST_Doors"',
                },
                'familyName': {
                    'type': 'string',
                    'description': 'Family name substring filter',
                },
                'includeParameters': {
                    'type': 'boolean',
                    'default': False,
                    'description': "Include each type's parameter names",
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_load',
        role='editor',
        description='Load a family (.rfa) from an absolute file path into the current project, overwriting an existing family (and its parameter values) by default. Returns the family id followed by its type ids.',
        failure='family_load failed',
        input_schema={
            'type': 'object',
            'properties': {
                'path': {
                    'type': 'string',
                    'description': 'Absolute path to the .rfa file',
                },
                'overwrite': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'Overwrite the family and parameter values if it already exists',
                },
            },
            'required': ['path'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_open_session',
        role='editor',
        description="Open a family for editing — the entry point for authoring family geometry. Give familyName to EditFamily a family loaded in a project (the host defaults to the active document if it is a project, else the open project, else the active document; the result's hostTitle names it) (or, with hostDocument, in another open document such as a container family, for a nested family), or familyPath to open a standalone .rfa from disk; omit both to use the already-active family document. The family becomes Revit's active document, which family_create_extrusion and the other family editor tools act on. Revit can only activate a document that has a file, so a family opened by familyName (it has none) is first saved to a local temp copy, in a new folder, %TEMP%\\Cemengal\\RevitMCP\\Families\\<name>_<stamp>\\<name>.rfa (never overwritten), and activated there; the result's warnings name the copy. Finish with family_save_session.",
        failure='family_open_session failed',
        params=Params(spread=False, familyName=ArgOr(''), familyPath=ArgOr(''), hostDocument=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'familyName': {
                    'type': 'string',
                    'description': 'Name of a family loaded in the project (opened with EditFamily)',
                },
                'familyPath': {
                    'type': 'string',
                    'description': 'Absolute path to an .rfa file (opened from disk). Used when familyName is omitted',
                },
                'hostDocument': {
                    'type': 'string',
                    'description': 'With familyName: the title of the open document the family is loaded in (a family, to edit a nested one). Default: the active document if it is a project, else the open project, else the active document. With two projects open, make the right one active or name it',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_place_instance',
        role='editor',
        description='Place instances of a loaded family type (resolved by name) at one or more points (mm). Level-based by default, or hosted when hostId is given. Optional Z rotation (degrees) and structural type.',
        failure='family_place_instance failed',
        params=Params(spread=False, typeName=Arg(), points=Arg(), level=ArgOr(''), hostId=Arg(), rotation=Arg(), structuralType=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'typeName': {
                    'type': 'string',
                    'description': 'Family type name or id, e.g. "Family : Type"',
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
                'hostId': {
                    'type': 'integer',
                    'default': 0,
                    'description': 'Host element id (wall/face); 0 = level-based',
                },
                'rotation': {
                    'type': 'number',
                    'default': 0,
                    'description': 'Rotation about Z in degrees',
                },
                'structuralType': {
                    'type': 'string',
                    'enum': ['NonStructural', 'Beam', 'Column', 'Brace', 'Footing'],
                    'default': 'NonStructural',
                    'description': 'Structural role of the instance',
                },
            },
            'required': ['typeName', 'points'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_save_session',
        role='editor',
        description="Finish a family-edit session: save the open family (Save in place on the user's own path; SaveAs to a local temp .rfa, %TEMP%\\Cemengal\\RevitMCP\\Families, if it has no path or its file is on ACC, which is never written from here), optionally load it back into the project overwriting the existing one, and optionally close it. Pair with family_open_session.",
        failure='family_save_session failed',
        params=Params(spread=False, familyTitle=ArgOr(''), save=ArgOr(True), loadIntoProject=ArgOr(False), close=ArgOr(False)),
        input_schema={
            'type': 'object',
            'properties': {
                'familyTitle': {
                    'type': 'string',
                    'description': 'Title of the open family to act on; omit if only one family is open',
                },
                'save': {
                    'type': 'boolean',
                    'description': 'Save the family before loading/closing. Default true',
                },
                'loadIntoProject': {
                    'type': 'boolean',
                    'description': 'Load the saved family back into the project, overwriting. Default false',
                },
                'close': {
                    'type': 'boolean',
                    'description': 'Close the family document after saving/loading. Default false',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='family_set_formula',
        role='editor',
        description='Set or clear a formula on a parameter of the family open in the Family Editor (an .rfa). Pass an empty formula to clear it. Fails clearly if the active document is a project, not a family.',
        failure='family_set_formula failed',
        params=Params(spread=False, parameterName=Arg(), formula=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'parameterName': {
                    'type': 'string',
                    'description': 'Family parameter name',
                },
                'formula': {
                    'type': 'string',
                    'description': 'Formula expression; empty to clear',
                },
            },
            'required': ['parameterName'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
]
