"""cem_*: Cemengal's own add-ins reached through the MCP (CEM Swap, CEM Rules, opening a tool) (decision 0025).

Each tool keeps the name, description and input schema the TS server published (tests/fixtures/ts-tools-list.json),
and the params and wording of its TS handler (tests/fixtures/ts-tool-calls.json).
"""

from .base import Arg, ArgOr, Params, RevitTool, js_truthy


class CemSwapRunTool(RevitTool):
    """cem_swap_run needs a preset or an inline swap; without either it answers at once, as its TS handler did."""

    def refusal(self, args: dict) -> str | None:
        if not js_truthy(args.get("preset")) and not js_truthy(args.get("swap")):
            return "cem_swap_run needs 'preset' (see cem_swap_list_presets) or 'swap' (sources + target)."
        return None


TOOLS = [
    RevitTool(
        name='cem_open_tool',
        role='editor',
        description="CEMENGAL TOOL — press a button of the Cemengal ribbon tab for the user, exactly as if they clicked it: Filter Manager, Nested Manager, CopyValueTo, Convert Inventor, Numerate, Renamer (materials), Place Pipes, Review Fabrication, Sections Visibility, Export SAT files, CEM Rules, CEM Swap… Call it without 'tool' to list the buttons (label, add-in, enabled). The tool opens when this call returns; most Cemengal windows are modal, so further MCP calls time out until the user closes it (CEM Swap is modeless). Select the elements first when the tool works on the selection. It never presses CEM_RevitMCP (that would cut this connection).",
        failure='cem_open_tool failed',
        params=Params(spread=False, tool=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'tool': {
                    'type': 'string',
                    'description': "Button label ('CEM Swap', 'Nested Manager') or add-in name ('CEM_SwapManager', 'SwapManager'); case and spaces ignored. Omit to list the buttons",
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='cem_rules_apply',
        role='editor',
        description="CEMENGAL TOOL (CEM Rules) — run every CEM_Rules rule stored in the model (Project Information, then each type/instance) over the WHOLE model, exactly as the CEM Rules button does, and return its report: errors, failed passes, failed elements, elements owned by other users (skipped), types missing parameters, unique values suffixed _N. It writes parameters across the model: ask the user first. Some rules raise their own error dialogs in Revit, which the user must close. Editing rules is Nested Manager's job (cem_open_tool).",
        failure='cem_rules_apply failed',
        params=Params(spread=False, maxDetails=ArgOr(30)),
        input_schema={
            'type': 'object',
            'properties': {
                'maxDetails': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'description': 'Cap on the errors, missing-parameter and duplicate lines returned. Default 30',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='cem_swap_find_types',
        role='lector',
        description="CEMENGAL TOOL (CEM Swap, read-only) — the element types of the open model as CEM Swap lists them: category, family, type, how many are placed, and whether CEM Swap can place one (creatable, with the reason when not). Use it to name the 'sources' (types to replace, placed > 0) and the 'target' (creatable) of a cem_swap_run.",
        failure='cem_swap_find_types failed',
        params=Params(spread=False, text=ArgOr(''), placedOnly=ArgOr(False), max=ArgOr(100)),
        input_schema={
            'type': 'object',
            'properties': {
                'text': {
                    'type': 'string',
                    'description': "Text contained in 'Category Family Type' (case-insensitive). Omit for all types",
                },
                'placedOnly': {
                    'type': 'boolean',
                    'description': 'Only types with placed elements (candidates to replace). Default false',
                },
                'max': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'description': 'Cap on the types returned. Default 100',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='cem_swap_list_presets',
        role='lector',
        description="CEMENGAL TOOL (CEM Swap, read-only) — the office's saved swaps in SwapPresets.json (the shared ACC file the CEM Swap window reads and writes): name, types to replace, new type, parameter map, offset, placement, conditions and watches. Prefer running a preset with cem_swap_run: it is what the users already validated.",
        failure='cem_swap_list_presets failed',
        params=Params(spread=False),
        input_schema={
            '$schema': 'http://json-schema.org/draft-07/schema#',
            'type': 'object',
            'properties': {},
        },
    ),
    RevitTool(
        name='cem_swap_remove_trial',
        role='editor',
        description="CEMENGAL TOOL (CEM Swap) — take away the CEM Swap trial standing in the model (from cem_swap_run mode 'trial', or left by the window) and put back the type values it changed. Running cem_swap_run again already replaces the trial; use this to drop it without another.",
        failure='cem_swap_remove_trial failed',
        params=Params(spread=False),
        input_schema={
            '$schema': 'http://json-schema.org/draft-07/schema#',
            'type': 'object',
            'properties': {},
        },
    ),
    CemSwapRunTool(
        name='cem_swap_run',
        role='editor',
        description="CEMENGAL TOOL (CEM Swap) — replace the placed elements of some types by another type, in the same position (level, host, work plane, flips, optional offset or one per hole) and carrying parameter values, through CEM Swap's own engine. Prefer this to placing + copying + deleting with generic tools. Give a 'preset' (cem_swap_list_presets) or an inline 'swap'. mode 'trial' (default) replaces ONE element (the selected one if it is a candidate), selects it and replaces any earlier trial: screenshot and check it, then run mode 'all' (removes the trial, replaces every candidate in one transaction = one Ctrl+Z) or cem_swap_remove_trial. Old elements are NEVER deleted: the user reviews the pairs and deletes them in the CEM Swap window (cem_open_tool 'CEM Swap'). Group members, nested components and already-replaced elements are skipped and counted.",
        failure='cem_swap_run failed',
        params=Params(spread=False, preset=ArgOr(''), swap=Arg(), mode=ArgOr('trial'), maxPairs=ArgOr(50)),
        input_schema={
            'type': 'object',
            'properties': {
                'preset': {
                    'type': 'string',
                    'description': 'Name of a preset in SwapPresets.json. Either this or swap',
                },
                'swap': {
                    'type': 'object',
                    'properties': {
                        'name': {
                            'type': 'string',
                            'description': "Label for the report. Default 'MCP'",
                        },
                        'sources': {
                            'type': 'array',
                            'items': {
                                'type': 'object',
                                'properties': {
                                    'family': {
                                        'type': 'string',
                                        'description': 'Family name, exactly as cem_swap_find_types returns it',
                                    },
                                    'type': {
                                        'type': 'string',
                                        'description': 'Type name, exactly as cem_swap_find_types returns it',
                                    },
                                },
                                'required': ['family', 'type'],
                                'additionalProperties': False,
                            },
                            'minItems': 1,
                            'description': 'Types whose placed elements are replaced',
                        },
                        'target': {
                            'type': 'object',
                            'properties': {
                                'family': {
                                    '$ref': '#/properties/swap/properties/sources/items/properties/family',
                                },
                                'type': {
                                    '$ref': '#/properties/swap/properties/sources/items/properties/type',
                                },
                            },
                            'required': ['family', 'type'],
                            'additionalProperties': False,
                            'description': 'The type placed instead (must be creatable)',
                        },
                        'links': {
                            'type': 'array',
                            'items': {
                                'type': 'object',
                                'properties': {
                                    'target': {
                                        'type': 'string',
                                        'description': 'Parameter written on the new element',
                                    },
                                    'targetScope': {
                                        'type': 'string',
                                        'enum': ['Instance', 'Type'],
                                        'description': 'Instance (default) or Type. A Type target is shared by every element of the type: written once, disagreements reported',
                                    },
                                    'source': {
                                        'type': 'string',
                                        'description': 'Parameter read on the old element',
                                    },
                                    'sourceScope': {
                                        '$ref': '#/properties/swap/properties/links/items/properties/targetScope',
                                        'description': 'Instance (default) or Type of the old element',
                                    },
                                    'constant': {
                                        'type': 'string',
                                        'description': 'Fixed value, as the user would type it (instead of source)',
                                    },
                                    'expression': {
                                        'type': 'string',
                                        'description': 'CEM_Rules expression with {source parameter} tokens in project units (instead of source)',
                                    },
                                },
                                'required': ['target'],
                                'additionalProperties': False,
                            },
                            'description': 'Parameter map. Same-name instance parameters are added automatically, as in the window',
                        },
                        'offset': {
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
                                'rotationDegrees': {
                                    'type': 'number',
                                },
                            },
                            'additionalProperties': False,
                            'description': "Shift of the new element in the OLD element's own axes, in mm, and a turn about its Z in degrees",
                        },
                        'conditions': {
                            'type': 'array',
                            'items': {
                                'type': 'object',
                                'properties': {
                                    'parameter': {
                                        'type': 'string',
                                    },
                                    'scope': {
                                        '$ref': '#/properties/swap/properties/links/items/properties/targetScope',
                                    },
                                    'action': {
                                        'type': 'string',
                                        'enum': ['Include', 'Exclude'],
                                        'description': 'Default Include',
                                    },
                                    'comparison': {
                                        'type': 'string',
                                        'enum': ['Equal', 'NotEqual', 'Contains', 'GreaterThan', 'LessThan'],
                                        'description': 'Default Equal',
                                    },
                                    'value': {
                                        'type': 'string',
                                    },
                                },
                                'required': ['parameter', 'value'],
                                'additionalProperties': False,
                            },
                            'description': 'Which old elements to take, read on the old element',
                        },
                        'placement': {
                            'type': 'object',
                            'properties': {
                                'mode': {
                                    'type': 'string',
                                    'enum': ['Single', 'OpeningCentres'],
                                    'description': "Single (default): at the old element's origin. OpeningCentres: one new element on each hole of the old one (markers)",
                                },
                                'expectedCount': {
                                    'type': 'integer',
                                    'exclusiveMinimum': 0,
                                    'description': 'Holes expected per old element (OpeningCentres)',
                                },
                            },
                            'additionalProperties': False,
                        },
                        'watches': {
                            'type': 'array',
                            'items': {
                                'type': 'object',
                                'properties': {
                                    'source': {
                                        'type': 'string',
                                    },
                                    'message': {
                                        'type': 'string',
                                    },
                                },
                                'required': ['source', 'message'],
                                'additionalProperties': False,
                            },
                            'description': 'Old parameters worth a warning when set: the swap loses something the map cannot express',
                        },
                    },
                    'required': ['sources', 'target'],
                    'additionalProperties': False,
                    'description': 'A swap written inline, in the SwapPresets.json shape',
                },
                'mode': {
                    'type': 'string',
                    'enum': ['trial', 'all'],
                    'description': 'trial (default): one element; all: every candidate',
                },
                'maxPairs': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'description': 'Cap on the pairs detailed in the report. Default 50',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
]
