"""Core (Autodesk.Revit.DB), the flat verb_noun tools: elements, parameters, views, sheets, schedules, annotation, send_code_to_revit and the eyes (take_screenshot, export_view_image).

Each tool keeps the name, description and input schema the TS server published (tests/fixtures/ts-tools-list.json),
and the params and wording of its TS handler (tests/fixtures/ts-tool-calls.json).
"""

from typing import Any

from mcp import types

from cem_mcp_service.js_json import JsJson
from .base import Arg, ArgOr, ArgOrIfFalsy, Params, RevitTool, js_truthy


class ColorSplashTool(RevitTool):
    """color_splash reports the colored groups in words, as its TS handler did, instead of the raw JSON."""

    def content(self, result: Any) -> list[types.ContentBlock]:
        if not js_truthy(result.get("success")):
            return [self.text(f"Color operation failed: {self._field(result, 'message')}")]
        text = (
            f"Successfully colored {self._field(result, 'totalElements')} elements across "
            f"{self._field(result, 'coloredGroups')} groups.\n\n"
        )
        text += "Parameter Value Groups:\n"
        for group in result.get("results") or []:
            rgb = group["color"]
            text += (
                f'- "{self._field(group, "parameterValue")}": {self._field(group, "count")} elements colored with '
                f"RGB({self._field(rgb, 'r')}, {self._field(rgb, 'g')}, {self._field(rgb, 'b')})\n"
            )
        return [self.text(text)]

    @staticmethod
    def _field(values: dict, key: str) -> str:
        """The value as a JavaScript template string printed it: "undefined" when it is absent."""
        return JsJson.string(values[key]) if key in values else "undefined"


class SendCodeToRevitTool(RevitTool):
    """send_code_to_revit prefixes its result, as its TS handler did."""

    def content(self, result: Any) -> list[types.ContentBlock]:
        return [self.text(f"Code execution successful!\nResult: {JsJson.dumps(result, indent=2)}")]


class TakeScreenshotTool(RevitTool):
    """take_screenshot returns the Revit window as an image block, after a line with its size and saved copy."""

    def content(self, result: Any) -> list[types.ContentBlock]:
        result = result or {}
        if not js_truthy(result.get("success")) or not js_truthy(result.get("imageBase64")):
            reason = result.get("errorMessage") if js_truthy(result.get("errorMessage")) else "Revit returned no image data."
            return [self.text(f"Screenshot failed: {JsJson.string(reason)}")]
        saved = f"\nSaved copy: {JsJson.string(result['savedPath'])}" if js_truthy(result.get("savedPath")) else ""
        width = result.get("width") if result.get("width") is not None else "?"
        height = result.get("height") if result.get("height") is not None else "?"
        mime_type = result.get("mimeType") if js_truthy(result.get("mimeType")) else "image/png"
        return [
            self.text(f"Revit screenshot captured ({JsJson.string(width)}x{JsJson.string(height)}).{saved}"),
            types.ImageContent(type="image", data=result["imageBase64"], mimeType=mime_type),
        ]


class ExportViewImageTool(RevitTool):
    """export_view_image takes the detail level by name in any case, as its TS zod preprocess did."""

    DETAIL_LEVELS = ("Coarse", "Medium", "Fine")

    def normalise(self, arguments: dict) -> dict:
        level = arguments.get("detailLevel")
        if isinstance(level, str):
            wanted = level.strip().lower()
            arguments["detailLevel"] = next((d for d in self.DETAIL_LEVELS if d.lower() == wanted), level)
        return arguments


TOOLS = [
    RevitTool(
        name='ai_element_filter',
        role='lector',
        description='An intelligent Revit element querying tool designed specifically for AI assistants to retrieve detailed element information from Revit projects. This tool allows the AI to request elements matching specific criteria (such as category, type, visibility, or spatial location) and then perform further analysis on the returned data to answer complex user queries about Revit model elements. Example: When a user asks \'Find all walls taller than 5m in the project\', the AI would: 1) Call this tool with parameters: {"filterCategory": "OST_Walls", "includeInstances": true}, 2) Receive detailed information about all wall instances in the project, 3) Process the returned data to filter walls with height > 5000mm, 4) Present the filtered results to the user with relevant details.',
        failure='Get element information failed',
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'object',
                    'properties': {
                        'filterCategory': {
                            'type': 'string',
                            'description': 'Enumeration of built-in element categories in Revit used for filtering and identifying specific element types (e.g., OST_Walls, OST_Floors, OST_GenericModel). Note that furniture elements may be classified as either OST_Furniture or OST_GenericModel categories, requiring flexible selection approaches',
                        },
                        'filterElementType': {
                            'type': 'string',
                            'description': "The Revit element type name used for filtering specific elements by their class or type (e.g., 'Wall', 'Floor', 'Autodesk.Revit.DB.Wall'). Gets or sets the name of the Revit element type to be filtered.",
                        },
                        'filterFamilySymbolId': {
                            'type': 'number',
                            'description': "The ElementId of a specific FamilySymbol (type) in Revit used for filtering elements by their type (e.g., '123456', '789012'). Gets or sets the ElementId of the FamilySymbol to be used as a filter criterion. Use '-1' if no specific FamilySymbol filtering is needed.",
                        },
                        'includeTypes': {
                            'type': 'boolean',
                            'default': False,
                            'description': 'Determines whether to include element types (such as wall types, door types, etc.) in the selection results. When set to true, element types will be included; when false, they will be excluded.',
                        },
                        'includeInstances': {
                            'type': 'boolean',
                            'default': True,
                            'description': 'Determines whether to include element instances (such as placed walls, doors, etc.) in the selection results. When set to true, element instances will be included; when false, they will be excluded.',
                        },
                        'filterVisibleInCurrentView': {
                            'type': 'boolean',
                            'description': 'Determines whether to only return elements that are visible in the current view. When set to true, only elements visible in the current view will be returned. Note: This filter only applies to element instances, not type elements.',
                        },
                        'boundingBoxMin': {
                            'type': 'object',
                            'properties': {
                                'p0': {
                                    'type': 'object',
                                    'properties': {
                                        'x': {
                                            'type': 'number',
                                            'description': 'X coordinate of start point',
                                        },
                                        'y': {
                                            'type': 'number',
                                            'description': 'Y coordinate of start point',
                                        },
                                        'z': {
                                            'type': 'number',
                                            'description': 'Z coordinate of start point',
                                        },
                                    },
                                    'required': ['x', 'y', 'z'],
                                    'additionalProperties': False,
                                },
                                'p1': {
                                    'type': 'object',
                                    'properties': {
                                        'x': {
                                            'type': 'number',
                                            'description': 'X coordinate of end point',
                                        },
                                        'y': {
                                            'type': 'number',
                                            'description': 'Y coordinate of end point',
                                        },
                                        'z': {
                                            'type': 'number',
                                            'description': 'Z coordinate of end point',
                                        },
                                    },
                                    'required': ['x', 'y', 'z'],
                                    'additionalProperties': False,
                                },
                            },
                            'required': ['p0', 'p1'],
                            'additionalProperties': False,
                            'description': 'The minimum point coordinates (in mm) for spatial bounding box filtering. When set along with boundingBoxMax, only elements that intersect with this bounding box will be returned. Set to null to disable this filter.',
                        },
                        'boundingBoxMax': {
                            'type': 'object',
                            'properties': {
                                'p0': {
                                    'type': 'object',
                                    'properties': {
                                        'x': {
                                            'type': 'number',
                                            'description': 'X coordinate of start point',
                                        },
                                        'y': {
                                            'type': 'number',
                                            'description': 'Y coordinate of start point',
                                        },
                                        'z': {
                                            'type': 'number',
                                            'description': 'Z coordinate of start point',
                                        },
                                    },
                                    'required': ['x', 'y', 'z'],
                                    'additionalProperties': False,
                                },
                                'p1': {
                                    'type': 'object',
                                    'properties': {
                                        'x': {
                                            'type': 'number',
                                            'description': 'X coordinate of end point',
                                        },
                                        'y': {
                                            'type': 'number',
                                            'description': 'Y coordinate of end point',
                                        },
                                        'z': {
                                            'type': 'number',
                                            'description': 'Z coordinate of end point',
                                        },
                                    },
                                    'required': ['x', 'y', 'z'],
                                    'additionalProperties': False,
                                },
                            },
                            'required': ['p0', 'p1'],
                            'additionalProperties': False,
                            'description': 'The maximum point coordinates (in mm) for spatial bounding box filtering. When set along with boundingBoxMin, only elements that intersect with this bounding box will be returned. Set to null to disable this filter.',
                        },
                        'maxElements': {
                            'type': 'number',
                            'description': 'The maximum number of elements to find in a single tool invocation. Default is 50. Values exceeding 50 are not recommended for performance reasons.',
                        },
                    },
                    'additionalProperties': False,
                    'description': 'Configuration parameters for the Revit element filter tool. These settings determine which elements will be selected from the Revit project based on various filtering criteria. Multiple filters can be combined to achieve precise element selection. All spatial coordinates should be provided in millimeters.',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='analyze_model_statistics',
        role='lector',
        description='Analyze model complexity with element counts. Returns detailed statistics about the Revit model including total element counts, total types, total families, views, sheets, counts by category (with type/family breakdown), and level-by-level element distribution. Useful for model auditing, performance analysis, and understanding model composition.',
        failure='Analyze model statistics failed',
        params=Params(spread=False, includeDetailedTypes=ArgOr(True)),
        input_schema={
            'type': 'object',
            'properties': {
                'includeDetailedTypes': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'Whether to include detailed breakdown by family and type within each category. Defaults to true.',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='apply_filter_to_view',
        role='editor',
        description='Apply an EXISTING view filter (ParameterFilterElement) to a view: set whether matching elements are visible, plus optional graphic overrides (line/surface color, line weight, surface transparency). Create the filter first with create_view_filter. View resolved by id/name (-1/empty = active).',
        failure='apply_filter_to_view failed',
        input_schema={
            'type': 'object',
            'properties': {
                'viewId': {
                    'type': 'string',
                    'description': 'View id or name; omit/-1 for active view',
                },
                'filterName': {
                    'type': 'string',
                    'description': 'Existing filter name or id to apply',
                },
                'visible': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'Whether elements matching the filter are visible',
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
                    'description': 'Override color [r,g,b]',
                },
                'lineWeight': {
                    'type': 'integer',
                    'minimum': 1,
                    'maximum': 16,
                    'description': 'Projection line weight 1-16',
                },
                'transparency': {
                    'type': 'integer',
                    'minimum': 0,
                    'maximum': 100,
                    'description': 'Surface transparency 0-100',
                },
            },
            'required': ['filterName'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='bulk_set_by_filter',
        role='editor',
        description='Set a parameter on every element of the given categories (optionally only in the active view). Use parameterName or builtInParameter; length/angle values are mm/deg.',
        failure='bulk_set_by_filter failed',
        input_schema={
            'type': 'object',
            'properties': {
                'categories': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'minItems': 1,
                    'description': 'BuiltInCategory names',
                },
                'parameterName': {
                    'type': 'string',
                },
                'builtInParameter': {
                    'type': 'string',
                },
                'value': {
                    'type': ['string', 'number', 'boolean'],
                    'description': 'Value to set',
                },
                'activeViewOnly': {
                    'type': 'boolean',
                    'default': False,
                },
                'isTypeParameter': {
                    'type': 'boolean',
                    'default': False,
                },
            },
            'required': ['categories', 'value'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    ColorSplashTool(
        name='color_splash',
        role='editor',
        description='Color elements in the current view based on a category and parameter value. Each unique parameter value gets assigned a distinct color.',
        failure='Color operation failed',
        input_schema={
            'type': 'object',
            'properties': {
                'categoryName': {
                    'type': 'string',
                    'description': "The name of the Revit category to color (e.g., 'Walls', 'Doors', 'Rooms')",
                },
                'parameterName': {
                    'type': 'string',
                    'description': 'The name of the parameter to use for grouping and coloring elements',
                },
                'useGradient': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Whether to use a gradient color scheme instead of random colors',
                },
                'customColors': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'r': {
                                'type': 'integer',
                                'minimum': 0,
                                'maximum': 255,
                            },
                            'g': {
                                'type': 'integer',
                                'minimum': 0,
                                'maximum': 255,
                            },
                            'b': {
                                'type': 'integer',
                                'minimum': 0,
                                'maximum': 255,
                            },
                        },
                        'required': ['r', 'g', 'b'],
                        'additionalProperties': False,
                    },
                    'description': 'Optional array of custom RGB colors to use for specific parameter values',
                },
            },
            'required': ['categoryName', 'parameterName'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='copy_parameter_values',
        role='editor',
        description='Copy parameter values from a source element to many targets. Specify parameter names or omit to copy all writable matching values.',
        failure='copy_parameter_values failed',
        input_schema={
            'type': 'object',
            'properties': {
                'sourceId': {
                    'type': 'integer',
                    'description': 'Source element id',
                },
                'targetIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Target element ids',
                },
                'parameterNames': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': 'Names to copy; omit for all writable',
                },
            },
            'required': ['sourceId', 'targetIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_assembly',
        role='editor',
        description="Create an assembly instance from member element ids (>=1). The assembly's naming category is taken from the first member. Optional assembly type name. Returns the assembly id, member count and name.",
        failure='create_assembly failed',
        params=Params(spread=False, elementIds=Arg(), name=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Member element ids',
                },
                'name': {
                    'type': 'string',
                    'description': 'Optional assembly type name',
                },
            },
            'required': ['elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_detail_lines',
        role='editor',
        description='Create view-specific detail lines from a polyline (points in mm) in a view. Each consecutive pair becomes one detail line. Optional line style (GraphicsStyle) by name. View resolved by id/name (-1/empty = active).',
        failure='create_detail_lines failed',
        params=Params(viewId=ArgOr(''), lineStyleName=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'viewId': {
                    'type': 'string',
                    'description': 'View id or name; omit/-1 for active view',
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
                                'default': 0,
                            },
                        },
                        'required': ['x', 'y'],
                        'additionalProperties': False,
                    },
                    'minItems': 2,
                    'description': 'Polyline vertices (mm)',
                },
                'closed': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Close the loop',
                },
                'lineStyleName': {
                    'type': 'string',
                    'description': 'Line style name to assign (optional)',
                },
            },
            'required': ['points'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_dimensions',
        role='editor',
        description='Create dimension annotations in the current Revit view. Supports dimensioning between elements (walls, doors, windows) by element IDs, or between two points with automatic reference detection. All coordinates are in millimeters (mm).',
        failure='Dimension creation failed',
        params=Params(spread=False, dimensions=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'dimensions': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'startPoint': {
                                'type': 'object',
                                'properties': {
                                    'x': {
                                        'type': 'number',
                                        'description': 'X coordinate in mm',
                                    },
                                    'y': {
                                        'type': 'number',
                                        'description': 'Y coordinate in mm',
                                    },
                                    'z': {
                                        'type': 'number',
                                        'description': 'Z coordinate in mm',
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Start point of the dimension line (mm)',
                            },
                            'endPoint': {
                                'type': 'object',
                                'properties': {
                                    'x': {
                                        'type': 'number',
                                        'description': 'X coordinate in mm',
                                    },
                                    'y': {
                                        'type': 'number',
                                        'description': 'Y coordinate in mm',
                                    },
                                    'z': {
                                        'type': 'number',
                                        'description': 'Z coordinate in mm',
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'End point of the dimension line (mm)',
                            },
                            'linePoint': {
                                'type': 'object',
                                'properties': {
                                    'x': {
                                        'type': 'number',
                                        'description': 'X coordinate in mm',
                                    },
                                    'y': {
                                        'type': 'number',
                                        'description': 'Y coordinate in mm',
                                    },
                                    'z': {
                                        'type': 'number',
                                        'description': 'Z coordinate in mm',
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Location of the dimension line itself (mm). If not provided, defaults to midpoint offset by 1 foot',
                            },
                            'elementIds': {
                                'type': 'array',
                                'items': {
                                    'type': 'number',
                                },
                                'description': 'Element IDs to dimension between. If provided, references are extracted from these elements. If empty, references are auto-detected at start/end points',
                            },
                            'dimensionType': {
                                'type': 'string',
                                'default': 'Linear',
                                'description': "Dimension type (default: 'Linear')",
                            },
                            'dimensionStyleId': {
                                'type': 'number',
                                'default': -1,
                                'description': 'Element ID of the dimension style to apply. -1 for default style',
                            },
                            'viewId': {
                                'type': 'number',
                                'default': -1,
                                'description': 'Element ID of the view to create the dimension in. -1 for active view',
                            },
                        },
                        'required': ['startPoint', 'endPoint'],
                        'additionalProperties': False,
                    },
                    'description': 'Array of dimensions to create',
                },
            },
            'required': ['dimensions'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_direct_shape',
        role='editor',
        description='Create a DirectShape (free geometry element) in a category. shape="box" uses min/max corners (mm); shape="extrusion" extrudes a profile polygon (mm, >=3 pts) up by height (mm, +Z). Use for placeholder/imported masses or quick solids when no family fits.',
        failure='create_direct_shape failed',
        params=Params(min=ArgOr(None), max=ArgOr(None), profile=ArgOr([]), name=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'category': {
                    'type': 'string',
                    'default': 'OST_GenericModel',
                    'description': 'BuiltInCategory, e.g. "OST_GenericModel"',
                },
                'shape': {
                    'type': 'string',
                    'enum': ['box', 'extrusion'],
                    'default': 'box',
                    'description': 'Geometry kind',
                },
                'min': {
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
                    'description': 'Box: one corner (mm)',
                },
                'max': {
                    '$ref': '#/properties/min',
                    'description': 'Box: opposite corner (mm)',
                },
                'profile': {
                    'type': 'array',
                    'items': {
                        '$ref': '#/properties/min',
                    },
                    'description': 'Extrusion: base profile vertices (mm, >=3)',
                },
                'height': {
                    'type': 'number',
                    'default': 1000,
                    'description': 'Extrusion: height in mm (+Z)',
                },
                'name': {
                    'type': 'string',
                    'description': 'Optional element name',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_filled_region',
        role='editor',
        description='Create a filled region from a boundary polygon (mm, auto-closed, >=3 points) in a detail-capable view (drafting view, plan, etc.). Optional FilledRegionType by name/id. View resolved by id/name (-1/empty = active). Returns the filled region id.',
        failure='create_filled_region failed',
        input_schema={
            'type': 'object',
            'properties': {
                'viewId': {
                    'type': 'string',
                    'description': 'View id or name; omit/-1 for active view',
                },
                'boundary': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'x': {
                                'type': 'number',
                                'description': 'X in mm',
                            },
                            'y': {
                                'type': 'number',
                                'description': 'Y in mm',
                            },
                            'z': {
                                'type': 'number',
                                'description': 'Z in mm',
                                'default': 0,
                            },
                        },
                        'required': ['x', 'y'],
                        'additionalProperties': False,
                    },
                    'minItems': 3,
                    'description': 'Boundary points (mm), closed automatically',
                },
                'filledRegionTypeName': {
                    'type': 'string',
                    'description': 'FilledRegionType name or id; omit for first available',
                },
            },
            'required': ['boundary'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_global_parameter',
        role='editor',
        description='Create global parameters, set their values, and associate them to element parameters so a single project value drives many element parameters. Associations are validated with CanBeAssociatedWithGlobalParameter and per-association errors are reported back. Note: family-parameter association inside the family editor is a different API and would need a separate command.',
        failure='Create global parameter failed',
        params=Params(spread=False, data=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'name': {
                                'type': 'string',
                                'description': 'Global parameter name (required; reused if it already exists)',
                            },
                            'dataType': {
                                'type': 'string',
                                'enum': ['Text', 'Integer', 'Number', 'Length', 'Area', 'Volume', 'Angle', 'YesNo'],
                                'default': 'Length',
                                'description': 'Global parameter data type',
                            },
                            'value': {
                                'type': ['string', 'number', 'boolean'],
                                'description': 'Value to assign. Length/Area/Volume in mm/mm²/mm³, angles in degrees',
                            },
                            'associations': {
                                'type': 'array',
                                'items': {
                                    'type': 'object',
                                    'properties': {
                                        'elementId': {
                                            'type': 'integer',
                                            'description': 'Target element ElementId',
                                        },
                                        'parameterName': {
                                            'type': 'string',
                                            'description': 'Parameter display name',
                                        },
                                        'builtInParameter': {
                                            'type': 'string',
                                            'description': 'BuiltInParameter enum name (takes priority over parameterName)',
                                        },
                                    },
                                    'required': ['elementId'],
                                    'additionalProperties': False,
                                    'description': 'One element-parameter association target',
                                },
                                'default': [],
                                'description': 'Element parameters to drive with this global parameter',
                            },
                            'isReporting': {
                                'type': 'boolean',
                                'default': False,
                                'description': 'Mark as reporting parameter (reads value from the model instead of driving it)',
                            },
                        },
                        'required': ['name'],
                        'additionalProperties': False,
                        'description': 'A single global parameter definition + associations',
                    },
                    'minItems': 1,
                    'description': 'List of global parameters to create',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_grid',
        role='editor',
        description='Create a grid system in Revit with smart spacing generation. Supports both X-axis (vertical) and Y-axis (horizontal) grids with customizable naming styles (alphabetic A,B,C or numeric 1,2,3). All units are in millimeters (mm).',
        failure='Create grid failed',
        params=Params(spread=False, xCount=Arg(), xSpacing=Arg(), xStartLabel=Arg(), xNamingStyle=Arg(), yCount=Arg(), ySpacing=Arg(), yStartLabel=Arg(), yNamingStyle=Arg(), xExtentMin=Arg(), xExtentMax=Arg(), yExtentMin=Arg(), yExtentMax=Arg(), elevation=Arg(), xStartPosition=Arg(), yStartPosition=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'xCount': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'description': 'Number of grid lines along X-axis (vertical grids)',
                },
                'xSpacing': {
                    'type': 'number',
                    'exclusiveMinimum': 0,
                    'description': 'Spacing between X-axis grid lines in millimeters',
                },
                'xStartLabel': {
                    'type': 'string',
                    'default': 'A',
                    'description': "Starting label for X-axis grids (e.g., 'A' or '1')",
                },
                'xNamingStyle': {
                    'type': 'string',
                    'enum': ['alphabetic', 'numeric'],
                    'default': 'alphabetic',
                    'description': "Naming style for X-axis: 'alphabetic' (A,B,C...) or 'numeric' (1,2,3...)",
                },
                'yCount': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'description': 'Number of grid lines along Y-axis (horizontal grids)',
                },
                'ySpacing': {
                    'type': 'number',
                    'exclusiveMinimum': 0,
                    'description': 'Spacing between Y-axis grid lines in millimeters',
                },
                'yStartLabel': {
                    'type': 'string',
                    'default': '1',
                    'description': "Starting label for Y-axis grids (e.g., '1' or 'A')",
                },
                'yNamingStyle': {
                    'type': 'string',
                    'enum': ['alphabetic', 'numeric'],
                    'default': 'numeric',
                    'description': "Naming style for Y-axis: 'alphabetic' (A,B,C...) or 'numeric' (1,2,3...)",
                },
                'xExtentMin': {
                    'type': 'number',
                    'default': 0,
                    'description': 'Minimum extent along X-axis in mm (where Y-axis grids start)',
                },
                'xExtentMax': {
                    'type': 'number',
                    'default': 50000,
                    'description': 'Maximum extent along X-axis in mm (where Y-axis grids end)',
                },
                'yExtentMin': {
                    'type': 'number',
                    'default': 0,
                    'description': 'Minimum extent along Y-axis in mm (where X-axis grids start)',
                },
                'yExtentMax': {
                    'type': 'number',
                    'default': 50000,
                    'description': 'Maximum extent along Y-axis in mm (where X-axis grids end)',
                },
                'elevation': {
                    'type': 'number',
                    'default': 0,
                    'description': 'Elevation for grid lines in mm (Z-coordinate)',
                },
                'xStartPosition': {
                    'type': 'number',
                    'default': 0,
                    'description': 'Starting position for first X-axis grid in mm',
                },
                'yStartPosition': {
                    'type': 'number',
                    'default': 0,
                    'description': 'Starting position for first Y-axis grid in mm',
                },
            },
            'required': ['xCount', 'xSpacing', 'yCount', 'ySpacing'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_legend',
        role='editor',
        description='Create a legend view by duplicating an existing legend (Revit has no API to create a legend from scratch — at least one legend must already exist in the project). Optionally place it on a sheet by id. Returns the new legend view id and any viewport id.',
        failure='create_legend failed',
        params=Params(sheetId=ArgOr(0)),
        input_schema={
            'type': 'object',
            'properties': {
                'name': {
                    'type': 'string',
                    'description': 'New legend view name',
                },
                'scale': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'description': 'Scale denominator, e.g. 50 for 1:50',
                },
                'sheetId': {
                    'type': 'integer',
                    'description': 'Sheet id to place the legend on (optional)',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_level',
        role='editor',
        description='Create one or more levels in Revit at specified elevations. Levels define horizontal planes in the building and are used to host floor plans, ceilings, and other level-based elements. All elevation units are in millimeters (mm).',
        failure='Create level failed',
        params=Params(spread=False, data=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'name': {
                                'type': 'string',
                                'description': "Name of the level (e.g., 'Level 2', 'Roof', 'Basement')",
                            },
                            'elevation': {
                                'type': 'number',
                                'description': 'Elevation of the level in millimeters (mm) from project origin',
                            },
                            'description': {
                                'type': 'string',
                                'description': 'Optional description of the level',
                            },
                            'isMainLevel': {
                                'type': 'boolean',
                                'default': True,
                                'description': 'Whether this is a main level (default: true)',
                            },
                            'isBuildingStory': {
                                'type': 'boolean',
                                'default': True,
                                'description': 'Whether this level represents a building story (default: true)',
                            },
                            'computationHeight': {
                                'type': 'number',
                                'description': 'Optional computation height in mm',
                            },
                            'viewPlanOffset': {
                                'type': 'number',
                                'description': 'Optional view plan offset in mm',
                            },
                            'viewSectionOffset': {
                                'type': 'number',
                                'description': 'Optional view section offset in mm',
                            },
                            'viewElevationOffset': {
                                'type': 'number',
                                'description': 'Optional view elevation offset in mm',
                            },
                            'createFloorPlan': {
                                'type': 'boolean',
                                'default': True,
                                'description': 'Whether to create a floor plan view for this level (default: true)',
                            },
                            'createCeilingPlan': {
                                'type': 'boolean',
                                'default': True,
                                'description': 'Whether to create a ceiling plan view for this level (default: true)',
                            },
                        },
                        'required': ['name', 'elevation'],
                        'additionalProperties': False,
                    },
                    'description': 'Array of levels to create',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_line_based_element',
        role='editor',
        description='Create one or more line-based elements in Revit such as walls, beams, or pipes. Supports batch creation with detailed parameters including family type ID, start and end points, thickness, height, and level information. All units are in millimeters (mm).',
        failure='Create line-based element failed',
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'category': {
                                'type': 'string',
                                'description': 'Revit built-in category (e.g., OST_Walls, OST_StructuralFraming, OST_DuctCurves)',
                            },
                            'typeId': {
                                'type': 'number',
                                'description': 'The ID of the family type to create.',
                            },
                            'locationLine': {
                                'type': 'object',
                                'properties': {
                                    'p0': {
                                        'type': 'object',
                                        'properties': {
                                            'x': {
                                                'type': 'number',
                                                'description': 'X coordinate of start point',
                                            },
                                            'y': {
                                                'type': 'number',
                                                'description': 'Y coordinate of start point',
                                            },
                                            'z': {
                                                'type': 'number',
                                                'description': 'Z coordinate of start point',
                                            },
                                        },
                                        'required': ['x', 'y', 'z'],
                                        'additionalProperties': False,
                                    },
                                    'p1': {
                                        'type': 'object',
                                        'properties': {
                                            'x': {
                                                'type': 'number',
                                                'description': 'X coordinate of end point',
                                            },
                                            'y': {
                                                'type': 'number',
                                                'description': 'Y coordinate of end point',
                                            },
                                            'z': {
                                                'type': 'number',
                                                'description': 'Z coordinate of end point',
                                            },
                                        },
                                        'required': ['x', 'y', 'z'],
                                        'additionalProperties': False,
                                    },
                                },
                                'required': ['p0', 'p1'],
                                'additionalProperties': False,
                                'description': "The line defining the element's location",
                            },
                            'thickness': {
                                'type': 'number',
                                'description': 'Thickness/width of the element (e.g., wall thickness)',
                            },
                            'height': {
                                'type': 'number',
                                'description': 'Height of the element (e.g., wall height)',
                            },
                            'baseLevel': {
                                'type': 'number',
                                'description': 'Base level height',
                            },
                            'baseOffset': {
                                'type': 'number',
                                'description': 'Offset from the base level',
                            },
                        },
                        'required': ['category', 'locationLine', 'thickness', 'height', 'baseLevel', 'baseOffset'],
                        'additionalProperties': False,
                    },
                    'description': 'Array of line-based elements to create',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_model_lines',
        role='editor',
        description='Create 3D model lines from a polyline (points in mm). Each consecutive pair becomes one model line. A sketch plane through the first point is created with the chosen normal (XY/XZ/YZ). Set closed=true to connect the last point back to the first.',
        failure='create_model_lines failed',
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
                                'default': 0,
                            },
                        },
                        'required': ['x', 'y'],
                        'additionalProperties': False,
                    },
                    'minItems': 2,
                    'description': 'Polyline vertices (mm)',
                },
                'closed': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Close the loop',
                },
                'plane': {
                    'type': 'string',
                    'enum': ['XY', 'XZ', 'YZ'],
                    'default': 'XY',
                    'description': 'Work-plane normal direction',
                },
            },
            'required': ['points'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_multi_segment_grid',
        role='editor',
        description='Create a multi-segment grid from a polyline chain (points in mm, >=2). Unlike create_grid (single straight grid), this makes one grid that follows multiple connected segments. Optional grid type by name/id.',
        failure='create_multi_segment_grid failed',
        params=Params(gridTypeName=ArgOr('')),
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
                                'default': 0,
                            },
                        },
                        'required': ['x', 'y'],
                        'additionalProperties': False,
                    },
                    'minItems': 2,
                    'description': 'Grid chain vertices (mm)',
                },
                'gridTypeName': {
                    'type': 'string',
                    'description': 'Grid type name or id (optional)',
                },
            },
            'required': ['points'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_parts',
        role='editor',
        description='Split elements (walls, floors, roofs, etc.) into Parts (PartUtils.CreateParts). Elements not valid for parts are skipped with a warning. Returns the created part ids — use these for further part division or per-layer scheduling.',
        failure='create_parts failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Element ids to split into parts',
                },
            },
            'required': ['elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_point_based_element',
        role='editor',
        description='Create one or more point-based elements in Revit such as doors, windows, or furniture. Supports batch creation with detailed parameters including family type ID, position, dimensions, and level information. All units are in millimeters (mm).',
        failure='Create point-based element failed',
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'name': {
                                'type': 'string',
                                'description': 'Description of the element (e.g., door, window)',
                            },
                            'typeId': {
                                'type': 'number',
                                'description': 'The ID of the family type to create.',
                            },
                            'locationPoint': {
                                'type': 'object',
                                'properties': {
                                    'x': {
                                        'type': 'number',
                                        'description': 'X coordinate',
                                    },
                                    'y': {
                                        'type': 'number',
                                        'description': 'Y coordinate',
                                    },
                                    'z': {
                                        'type': 'number',
                                        'description': 'Z coordinate',
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'The position coordinates where the element will be placed',
                            },
                            'width': {
                                'type': 'number',
                                'description': 'Width of the element in mm',
                            },
                            'depth': {
                                'type': 'number',
                                'description': 'Depth of the element in mm',
                            },
                            'height': {
                                'type': 'number',
                                'description': 'Height of the element in mm',
                            },
                            'baseLevel': {
                                'type': 'number',
                                'description': 'Base level height',
                            },
                            'baseOffset': {
                                'type': 'number',
                                'description': 'Offset from the base level',
                            },
                            'rotation': {
                                'type': 'number',
                                'description': 'Rotation angle in degrees (0-360)',
                            },
                            'hostWallId': {
                                'type': 'number',
                                'description': 'The ElementId of a specific wall to use as host for doors/windows. If not provided, the nearest wall will be auto-detected.',
                            },
                            'facingFlipped': {
                                'type': 'boolean',
                                'default': False,
                                'description': 'Whether to flip the facing direction of the door/window. When true, the element faces the opposite side of the wall.',
                            },
                        },
                        'required': ['name', 'locationPoint', 'width', 'height', 'baseLevel', 'baseOffset'],
                        'additionalProperties': False,
                    },
                    'description': 'Array of point-based elements to create',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_project_parameter',
        role='editor',
        description='Create a project parameter bound to categories (instance or type) without a shared parameter file.',
        failure='create_project_parameter failed',
        input_schema={
            'type': 'object',
            'properties': {
                'name': {
                    'type': 'string',
                },
                'dataType': {
                    'type': 'string',
                    'enum': ['Text', 'Integer', 'Number', 'Length', 'Area', 'Volume', 'Angle', 'YesNo', 'Material'],
                    'default': 'Text',
                },
                'group': {
                    'type': 'string',
                    'enum': ['Data', 'Text', 'IdentityData', 'Dimensions', 'Construction', 'General', 'Materials'],
                    'default': 'Data',
                },
                'isInstance': {
                    'type': 'boolean',
                    'default': True,
                },
                'categories': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'minItems': 1,
                    'description': 'BuiltInCategory names',
                },
            },
            'required': ['name', 'categories'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_reference_plane',
        role='editor',
        description='Create one or more reference planes in Revit. Three creation methods adapt to whatever geometric data is available: ByLine (two points), ByNormal (origin + normal + length), or ByPoints (three points). All units in millimeters (mm). Returns the created element IDs.',
        failure='Create reference plane failed',
        params=Params(spread=False, data=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'creationMethod': {
                                'type': 'string',
                                'enum': ['ByLine', 'ByNormal', 'ByPoints'],
                                'description': "How to define the plane: 'ByLine' (bubbleEnd+freeEnd), 'ByNormal' (origin+normal+length), or 'ByPoints' (bubbleEnd+freeEnd+thirdPoint)",
                            },
                            'name': {
                                'type': 'string',
                                'description': 'Optional name for the reference plane',
                            },
                            'bubbleEnd': {
                                'type': 'object',
                                'properties': {
                                    'x': {
                                        'type': 'number',
                                        'description': 'X coordinate in mm',
                                    },
                                    'y': {
                                        'type': 'number',
                                        'description': 'Y coordinate in mm',
                                    },
                                    'z': {
                                        'type': 'number',
                                        'description': 'Z coordinate in mm',
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'Bubble end point (ByLine / ByPoints)',
                            },
                            'freeEnd': {
                                '$ref': '#/properties/data/items/properties/bubbleEnd',
                                'description': 'Free end point (ByLine / ByPoints)',
                            },
                            'thirdPoint': {
                                '$ref': '#/properties/data/items/properties/bubbleEnd',
                                'description': 'Third point defining the plane (ByPoints)',
                            },
                            'origin': {
                                '$ref': '#/properties/data/items/properties/bubbleEnd',
                                'description': 'Origin point (ByNormal)',
                            },
                            'normal': {
                                '$ref': '#/properties/data/items/properties/bubbleEnd',
                                'description': 'Normal vector (ByNormal)',
                            },
                            'length': {
                                'type': 'number',
                                'description': 'Plane length in mm (ByNormal)',
                            },
                            'viewId': {
                                'type': 'integer',
                                'description': 'Target view ElementId; omit or -1 for the active view',
                            },
                        },
                        'required': ['creationMethod'],
                        'additionalProperties': False,
                        'description': 'A single reference plane definition',
                    },
                    'minItems': 1,
                    'description': 'List of reference planes to create',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_revision',
        role='editor',
        description='Create a project revision (description, issued-to/by, issued flag). Optionally draw a revision cloud in a view by providing cloudViewId + a boundary polygon (mm, >=3 points). Returns the revision id and any cloud id.',
        failure='create_revision failed',
        input_schema={
            'type': 'object',
            'properties': {
                'description': {
                    'type': 'string',
                    'description': 'Revision description',
                },
                'issuedTo': {
                    'type': 'string',
                    'description': 'Issued-to',
                },
                'issuedBy': {
                    'type': 'string',
                    'description': 'Issued-by',
                },
                'issued': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Mark the revision as issued',
                },
                'cloudViewId': {
                    'type': 'string',
                    'description': 'View id/name to draw a revision cloud in; omit for no cloud',
                },
                'cloudBoundary': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'x': {
                                'type': 'number',
                                'description': 'X in mm',
                            },
                            'y': {
                                'type': 'number',
                                'description': 'Y in mm',
                            },
                            'z': {
                                'type': 'number',
                                'description': 'Z in mm',
                                'default': 0,
                            },
                        },
                        'required': ['x', 'y'],
                        'additionalProperties': False,
                    },
                    'description': 'Cloud boundary points (mm, >=3) when cloudViewId is set',
                },
            },
            'required': ['description'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_room',
        role='editor',
        description='Create and place rooms in Revit at specified locations. Rooms are placed within enclosed wall boundaries and can be named and numbered. The location point should be inside an enclosed area bounded by walls. All coordinates are in millimeters (mm).',
        failure='Create room failed',
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'name': {
                                'type': 'string',
                                'description': "Room name (e.g., 'Server Room', 'Kitchen', 'Office')",
                            },
                            'number': {
                                'type': 'string',
                                'description': "Room number (e.g., '101', 'A-01')",
                            },
                            'location': {
                                'type': 'object',
                                'properties': {
                                    'x': {
                                        'type': 'number',
                                        'description': 'X coordinate in mm (should be inside enclosed walls)',
                                    },
                                    'y': {
                                        'type': 'number',
                                        'description': 'Y coordinate in mm (should be inside enclosed walls)',
                                    },
                                    'z': {
                                        'type': 'number',
                                        'description': 'Z coordinate in mm (typically 0 or level elevation)',
                                    },
                                },
                                'required': ['x', 'y', 'z'],
                                'additionalProperties': False,
                                'description': 'The location point where the room will be placed - must be inside an enclosed area',
                            },
                            'levelId': {
                                'type': 'number',
                                'description': 'Revit Level ElementId. If not provided, uses the nearest level to the Z coordinate',
                            },
                            'upperLimitId': {
                                'type': 'number',
                                'description': 'Upper limit Level ElementId for room height',
                            },
                            'limitOffset': {
                                'type': 'number',
                                'description': 'Offset from upper limit in mm',
                            },
                            'baseOffset': {
                                'type': 'number',
                                'description': 'Offset from base level in mm',
                            },
                            'department': {
                                'type': 'string',
                                'description': 'Department the room belongs to',
                            },
                            'comments': {
                                'type': 'string',
                                'description': 'Additional comments for the room',
                            },
                        },
                        'required': ['name', 'location'],
                        'additionalProperties': False,
                    },
                    'description': 'Array of rooms to create',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_schedule',
        role='editor',
        description='Create a schedule (planification table) for a category, with chosen columns and optional sort/group. Field names accept BuiltInParameter or display names; only schedulable fields are added (others are skipped with a warning). Returns the schedule id and the fields actually added.',
        failure='create_schedule failed',
        input_schema={
            'type': 'object',
            'properties': {
                'category': {
                    'type': 'string',
                    'description': 'BuiltInCategory to schedule, e.g. "OST_Walls", "OST_Doors", "OST_Rooms"',
                },
                'name': {
                    'type': 'string',
                    'description': 'Optional schedule name',
                },
                'fields': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': 'Column field names in order; omit for a sensible default set',
                },
                'sortBy': {
                    'type': 'string',
                    'description': 'Field name to sort/group by (must be one of fields)',
                },
                'sortOrder': {
                    'type': 'string',
                    'enum': ['Ascending', 'Descending'],
                    'default': 'Ascending',
                    'description': 'Sort order when sortBy is set',
                },
                'itemized': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'Itemize every instance (true) or roll up (false)',
                },
            },
            'required': ['category'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_shared_parameter',
        role='editor',
        description="Create shared parameter definitions in the shared parameter file (auto-creates a local temp file if none is configured; if the configured file is the team's on ACC, which is never written from here, works on a local copy and leaves the ACC file untouched) and bind them to categories as instance or type parameters. Existing definitions and bindings are reused instead of failing. Returns per-parameter results including whether each already existed.",
        failure='Create shared parameter failed',
        params=Params(spread=False, data=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'name': {
                                'type': 'string',
                                'description': 'Parameter name (required)',
                            },
                            'dataType': {
                                'type': 'string',
                                'enum': [
                                    'Text',
                                    'Integer',
                                    'Number',
                                    'Length',
                                    'Area',
                                    'Volume',
                                    'Angle',
                                    'YesNo',
                                    'Material',
                                    'URL',
                                ],
                                'default': 'Text',
                                'description': 'Parameter data type',
                            },
                            'definitionGroup': {
                                'type': 'string',
                                'default': 'MCP',
                                'description': 'Group name inside the shared parameter file (created if missing)',
                            },
                            'parameterGroup': {
                                'type': 'string',
                                'enum': [
                                    'Data',
                                    'Text',
                                    'IdentityData',
                                    'Dimensions',
                                    'Construction',
                                    'General',
                                    'Materials',
                                ],
                                'default': 'Data',
                                'description': 'UI group where the parameter appears in the properties palette',
                            },
                            'isInstance': {
                                'type': 'boolean',
                                'default': True,
                                'description': 'True = instance binding, false = type binding',
                            },
                            'categories': {
                                'type': 'array',
                                'items': {
                                    'type': 'string',
                                },
                                'minItems': 1,
                                'description': 'BuiltInCategory names to bind to, e.g. ["OST_Walls","OST_Doors"]',
                            },
                            'varyBetweenGroups': {
                                'type': 'boolean',
                                'default': False,
                                'description': 'Allow values to vary between group instances (instance parameters only)',
                            },
                            'guid': {
                                'type': 'string',
                                'description': 'Optional explicit GUID; a new one is generated/reused if omitted',
                            },
                        },
                        'required': ['name', 'categories'],
                        'additionalProperties': False,
                        'description': 'A single shared parameter definition + category binding',
                    },
                    'minItems': 1,
                    'description': 'List of shared parameters to create',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_sheet',
        role='editor',
        description='Create a drawing sheet from a title block (resolved by name, or the first available). Optionally auto-place a list of views as viewports arranged in a grid. Returns the sheet id and any placed viewport ids.',
        failure='create_sheet failed',
        params=Params(spread=False, number=ArgOr(''), name=ArgOr(''), titleBlockName=ArgOr(''), viewIds=ArgOr([])),
        input_schema={
            'type': 'object',
            'properties': {
                'number': {
                    'type': 'string',
                    'description': 'Sheet number, e.g. "A-101"',
                },
                'name': {
                    'type': 'string',
                    'description': 'Sheet name/title',
                },
                'titleBlockName': {
                    'type': 'string',
                    'description': 'Title block type name or id; omit for first available',
                },
                'viewIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'description': 'View ids to place on the sheet',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_spot_dimension',
        role='editor',
        description='Create a spot elevation (kind="elevation", default) or spot coordinate (kind="coordinate") on an element at a point (mm) in a view. A geometric reference is taken from the element. bend/end position the leader/text; omit for sensible offsets. View resolved by id/name (-1/empty = active).',
        failure='create_spot_dimension failed',
        params=Params(viewId=ArgOr(''), bend=ArgOr(None), end=ArgOr(None)),
        input_schema={
            'type': 'object',
            'properties': {
                'viewId': {
                    'type': 'string',
                    'description': 'View id or name; omit/-1 for active view',
                },
                'elementId': {
                    'type': 'integer',
                    'description': 'Element to dimension',
                },
                'point': {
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
                    'description': 'Point on the element (mm)',
                },
                'bend': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            '$ref': '#/properties/point/properties/x',
                        },
                        'y': {
                            '$ref': '#/properties/point/properties/y',
                        },
                        'z': {
                            '$ref': '#/properties/point/properties/z',
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Leader bend point (mm); optional',
                },
                'end': {
                    '$ref': '#/properties/bend',
                    'description': 'Text/end point (mm); optional',
                },
                'kind': {
                    'type': 'string',
                    'enum': ['elevation', 'coordinate'],
                    'default': 'elevation',
                    'description': 'Spot kind',
                },
                'hasLeader': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'Draw a leader',
                },
            },
            'required': ['elementId', 'point'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_structural_framing_system',
        role='editor',
        description="Create a structural beam framing system in Revit. Generates beams within a rectangular boundary at fixed spacing intervals. The system uses Revit's BeamSystem API to create properly connected beam layouts. All units are in millimeters (mm).",
        failure='Create structural framing system failed',
        params=Params(spread=False, levelName=Arg(), xMin=Arg(), xMax=Arg(), yMin=Arg(), yMax=Arg(), spacing=Arg(), directionEdge=Arg(), layoutRule=Arg(), justify=Arg(), beamTypeName=Arg(), elevation=Arg(), is3d=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'levelName': {
                    'type': 'string',
                    'description': "Name of the level to place the beam system on (e.g., 'Level 1', 'Level 2'). If the level doesn't exist but follows 'Level N' pattern, it will be auto-created at 4000mm floor-to-floor height.",
                },
                'xMin': {
                    'type': 'number',
                    'description': 'Minimum X coordinate of the rectangular boundary in millimeters',
                },
                'xMax': {
                    'type': 'number',
                    'description': 'Maximum X coordinate of the rectangular boundary in millimeters',
                },
                'yMin': {
                    'type': 'number',
                    'description': 'Minimum Y coordinate of the rectangular boundary in millimeters',
                },
                'yMax': {
                    'type': 'number',
                    'description': 'Maximum Y coordinate of the rectangular boundary in millimeters',
                },
                'spacing': {
                    'type': 'number',
                    'exclusiveMinimum': 0,
                    'description': 'Spacing between beams in millimeters',
                },
                'directionEdge': {
                    'type': 'string',
                    'enum': ['bottom', 'right', 'top', 'left'],
                    'default': 'bottom',
                    'description': "Which edge defines the beam direction. Beams run perpendicular to this edge. 'bottom'/'top' = beams run in Y direction, 'left'/'right' = beams run in X direction.",
                },
                'layoutRule': {
                    'type': 'string',
                    'enum': ['fixed_distance'],
                    'default': 'fixed_distance',
                    'description': "Layout rule type. Currently only 'fixed_distance' is supported.",
                },
                'justify': {
                    'type': 'string',
                    'enum': ['beginning', 'center', 'end', 'directionline'],
                    'default': 'center',
                    'description': "Beam justification within the layout. 'center' places beams symmetrically, 'beginning'/'end' align to boundary edges.",
                },
                'beamTypeName': {
                    'type': 'string',
                    'description': "Name of the beam family type to use (e.g., 'W10x12', 'W-Wide Flange'). If not provided, the first available structural framing type will be used.",
                },
                'elevation': {
                    'type': 'number',
                    'default': 0,
                    'description': 'Elevation offset from the level in millimeters. Use this to adjust the vertical position of the beam system.',
                },
                'is3d': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Whether to create a 3D beam system. Set to true for sloped or non-planar systems.',
                },
            },
            'required': ['levelName', 'xMin', 'xMax', 'yMin', 'yMax', 'spacing'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_surface_based_element',
        role='editor',
        description='Create one or more surface-based elements in Revit such as floors, ceilings, or roofs. Supports batch creation with detailed parameters including family type ID, boundary lines, thickness, and level information. All units are in millimeters (mm).',
        failure='Create surface-based element failed',
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'name': {
                                'type': 'string',
                                'description': 'Description of the element (e.g., floor, ceiling)',
                            },
                            'category': {
                                'type': 'string',
                                'enum': ['OST_Floors', 'OST_Ceilings', 'OST_Roofs'],
                                'description': 'The Revit built-in category for the element. Use OST_Floors for floors, OST_Ceilings for ceilings, OST_Roofs for roofs. If not specified, will be determined from typeId.',
                            },
                            'typeId': {
                                'type': 'number',
                                'description': 'The ID of the family type to create.',
                            },
                            'boundary': {
                                'type': 'object',
                                'properties': {
                                    'outerLoop': {
                                        'type': 'array',
                                        'items': {
                                            'type': 'object',
                                            'properties': {
                                                'p0': {
                                                    'type': 'object',
                                                    'properties': {
                                                        'x': {
                                                            'type': 'number',
                                                            'description': 'X coordinate of start point',
                                                        },
                                                        'y': {
                                                            'type': 'number',
                                                            'description': 'Y coordinate of start point',
                                                        },
                                                        'z': {
                                                            'type': 'number',
                                                            'description': 'Z coordinate of start point',
                                                        },
                                                    },
                                                    'required': ['x', 'y', 'z'],
                                                    'additionalProperties': False,
                                                },
                                                'p1': {
                                                    'type': 'object',
                                                    'properties': {
                                                        'x': {
                                                            'type': 'number',
                                                            'description': 'X coordinate of end point',
                                                        },
                                                        'y': {
                                                            'type': 'number',
                                                            'description': 'Y coordinate of end point',
                                                        },
                                                        'z': {
                                                            'type': 'number',
                                                            'description': 'Z coordinate of end point',
                                                        },
                                                    },
                                                    'required': ['x', 'y', 'z'],
                                                    'additionalProperties': False,
                                                },
                                            },
                                            'required': ['p0', 'p1'],
                                            'additionalProperties': False,
                                        },
                                        'minItems': 3,
                                        'description': 'Array of line segments defining the boundary',
                                    },
                                },
                                'required': ['outerLoop'],
                                'additionalProperties': False,
                                'description': 'Boundary definition with outer loop',
                            },
                            'thickness': {
                                'type': 'number',
                                'description': 'Thickness of the element',
                            },
                            'baseLevel': {
                                'type': 'number',
                                'description': 'Base level height',
                            },
                            'baseOffset': {
                                'type': 'number',
                                'description': 'Offset from the base level',
                            },
                        },
                        'required': ['name', 'boundary', 'thickness', 'baseLevel', 'baseOffset'],
                        'additionalProperties': False,
                    },
                    'description': 'Array of surface-based elements to create',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_view',
        role='editor',
        description='Create a view of any common kind: FloorPlan, CeilingPlan, AreaPlan, Section, Elevation, 3D, or Drafting. Level and view-family-type are resolved by name (or omitted for sensible defaults). Sections/elevations need start+end points (mm). Optional scale, name and view template.',
        failure='create_view failed',
        input_schema={
            'type': 'object',
            'properties': {
                'viewType': {
                    'type': 'string',
                    'enum': ['FloorPlan', 'CeilingPlan', 'AreaPlan', 'Section', 'Elevation', '3D', 'Drafting'],
                    'description': 'Kind of view to create',
                },
                'name': {
                    'type': 'string',
                    'description': 'Optional view name',
                },
                'level': {
                    'type': 'string',
                    'description': 'Level name or id (plan views); omit for lowest level',
                },
                'viewFamilyTypeName': {
                    'type': 'string',
                    'description': 'Specific ViewFamilyType name (optional)',
                },
                'scale': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'description': 'Scale denominator, e.g. 100 for 1:100',
                },
                'templateName': {
                    'type': 'string',
                    'description': 'View template name or id to apply (optional)',
                },
                'start': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            'type': 'number',
                            'description': 'X in mm',
                        },
                        'y': {
                            'type': 'number',
                            'description': 'Y in mm',
                        },
                        'z': {
                            'type': 'number',
                            'description': 'Z in mm',
                        },
                    },
                    'required': ['x', 'y', 'z'],
                    'additionalProperties': False,
                    'description': 'Section/elevation cut line start (mm)',
                },
                'end': {
                    '$ref': '#/properties/start',
                    'description': 'Section/elevation cut line end (mm)',
                },
                'depth': {
                    'type': 'number',
                    'description': 'Section view depth in mm (default 5000)',
                },
                'height': {
                    'type': 'number',
                    'description': 'Section crop height in mm (default 4000)',
                },
            },
            'required': ['viewType'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='create_view_filter',
        role='editor',
        description='Create a ParameterFilterElement with AND-combined rules and apply it to a view with graphic overrides (color, solid fill, transparency, line weight, halftone). An existing filter with the same name is updated. Set applyToView=false to only create the filter in the project.',
        failure='Create view filter failed',
        params=Params(spread=False, data=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'object',
                    'properties': {
                        'name': {
                            'type': 'string',
                            'description': 'Filter name (required; existing filter of same name is updated)',
                        },
                        'categories': {
                            'type': 'array',
                            'items': {
                                'type': 'string',
                            },
                            'minItems': 1,
                            'description': 'BuiltInCategory names the filter applies to, e.g. ["OST_Walls"]',
                        },
                        'rules': {
                            'type': 'array',
                            'items': {
                                'type': 'object',
                                'properties': {
                                    'parameterName': {
                                        'type': 'string',
                                        'description': 'Parameter display name (project/shared params resolved by name)',
                                    },
                                    'builtInParameter': {
                                        'type': 'string',
                                        'description': 'BuiltInParameter enum name (takes priority over parameterName)',
                                    },
                                    'operator': {
                                        'type': 'string',
                                        'enum': [
                                            'Equals',
                                            'NotEquals',
                                            'Contains',
                                            'NotContains',
                                            'BeginsWith',
                                            'EndsWith',
                                            'GreaterThan',
                                            'GreaterOrEqual',
                                            'LessThan',
                                            'LessOrEqual',
                                            'HasValue',
                                            'HasNoValue',
                                        ],
                                        'default': 'Equals',
                                        'description': 'Comparison operator',
                                    },
                                    'value': {
                                        'type': ['string', 'number', 'boolean'],
                                        'description': 'Comparison value. Numeric lengths are in mm. Omit for HasValue/HasNoValue',
                                    },
                                    'valueType': {
                                        'type': 'string',
                                        'enum': ['string', 'double', 'integer', 'elementid'],
                                        'description': 'Value type hint; inferred when omitted',
                                    },
                                    'convertMillimeters': {
                                        'type': 'boolean',
                                        'default': True,
                                        'description': 'For double values, treat as mm and convert to feet',
                                    },
                                },
                                'additionalProperties': False,
                                'description': 'One filter rule (rules are AND-combined)',
                            },
                            'default': [],
                            'description': 'Filter rules, combined with logical AND',
                        },
                        'viewId': {
                            'type': 'integer',
                            'default': -1,
                            'description': 'View ElementId to apply to; -1 = active view',
                        },
                        'applyToView': {
                            'type': 'boolean',
                            'default': True,
                            'description': 'Apply to a view; false only creates the filter in the project',
                        },
                        'visible': {
                            'type': 'boolean',
                            'default': True,
                            'description': 'Visibility of matching elements in the view',
                        },
                        'overrides': {
                            'type': 'object',
                            'properties': {
                                'color': {
                                    'type': 'array',
                                    'items': {
                                        'type': 'integer',
                                        'minimum': 0,
                                        'maximum': 255,
                                    },
                                    'minItems': 3,
                                    'maxItems': 3,
                                    'description': 'RGB [r,g,b] for lines and surface/cut patterns',
                                },
                                'solidFill': {
                                    'type': 'boolean',
                                    'default': True,
                                    'description': 'Fill surface with a solid pattern in the override color',
                                },
                                'transparency': {
                                    'type': 'integer',
                                    'minimum': 0,
                                    'maximum': 100,
                                    'description': 'Surface transparency 0-100',
                                },
                                'lineWeight': {
                                    'type': 'integer',
                                    'minimum': 1,
                                    'maximum': 16,
                                    'description': 'Projection line weight 1-16',
                                },
                                'halftone': {
                                    'type': 'boolean',
                                    'default': False,
                                    'description': 'Render matching elements as halftone',
                                },
                            },
                            'additionalProperties': False,
                            'description': 'Graphic overrides for matching elements',
                        },
                    },
                    'required': ['name', 'categories'],
                    'additionalProperties': False,
                    'description': 'A single view filter definition',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='delete_element',
        role='editor',
        description='Delete one or more elements from the Revit model by their element IDs.',
        failure='delete element failed',
        params=Params(spread=False, elementIds=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': 'The IDs of the elements to delete',
                },
            },
            'required': ['elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='delete_elements',
        role='editor',
        description='Delete elements by id (and their dependents). Returns the count removed.',
        failure='delete_elements failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Element ids to delete',
                },
            },
            'required': ['elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='duplicate_type',
        role='editor',
        description='Duplicate any element type (resolved by name or id) to a new named type and apply parameter overrides. Length/angle values are mm/deg.',
        failure='duplicate_type failed',
        params=Params(spread=False, sourceTypeName=Arg(), newTypeName=Arg(), parameters=ArgOr([])),
        input_schema={
            'type': 'object',
            'properties': {
                'sourceTypeName': {
                    'type': 'string',
                    'description': 'Source type name or id',
                },
                'newTypeName': {
                    'type': 'string',
                    'description': 'New type name',
                },
                'parameters': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'name': {
                                'type': 'string',
                            },
                            'value': {
                                'type': ['string', 'number', 'boolean'],
                            },
                        },
                        'required': ['name', 'value'],
                        'additionalProperties': False,
                    },
                    'description': 'Parameter overrides',
                },
            },
            'required': ['sourceTypeName', 'newTypeName'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='duplicate_view',
        role='editor',
        description='Duplicate a view. Option: Duplicate (geometry only), WithDetailing (keeps annotations), or AsDependent. Source resolved by id or name (-1/empty = active view). Falls back to plain Duplicate with a warning if the chosen option is not allowed.',
        failure='duplicate_view failed',
        input_schema={
            'type': 'object',
            'properties': {
                'viewId': {
                    'type': 'string',
                    'description': 'Source view id or name; omit/-1 for active view',
                },
                'option': {
                    'type': 'string',
                    'enum': ['Duplicate', 'WithDetailing', 'AsDependent'],
                    'default': 'Duplicate',
                    'description': 'Duplication mode',
                },
                'newName': {
                    'type': 'string',
                    'description': 'Optional new name (ignored for dependents)',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='edit_curtain_grid',
        role='editor',
        description='Add grid lines to a curtain wall or curtain system. uGridPoints/vGridPoints are points (mm) on the curtain surface where each new U or V grid line passes. Set oneSegmentOnly=true to add a single segment at the point instead of a full line. Per-point failures are reported, not fatal.',
        failure='edit_curtain_grid failed',
        params=Params(uGridPoints=ArgOr([]), vGridPoints=ArgOr([])),
        input_schema={
            'type': 'object',
            'properties': {
                'hostId': {
                    'type': 'integer',
                    'description': 'Curtain wall / curtain system element id',
                },
                'uGridPoints': {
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
                    'description': 'Points (mm) for new U grid lines',
                },
                'vGridPoints': {
                    'type': 'array',
                    'items': {
                        '$ref': '#/properties/uGridPoints/items',
                    },
                    'description': 'Points (mm) for new V grid lines',
                },
                'oneSegmentOnly': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Add a single segment instead of a full grid line',
                },
            },
            'required': ['hostId'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='export_room_data',
        role='lector',
        description='Export all room data from the current Revit project. Returns detailed information about each room including name, number, level, area, volume, perimeter, department, and more. Useful for generating room schedules, space analysis, and facility management data.',
        failure='Export room data failed',
        params=Params(spread=False, includeUnplacedRooms=ArgOr(False), includeNotEnclosedRooms=ArgOr(False)),
        input_schema={
            'type': 'object',
            'properties': {
                'includeUnplacedRooms': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Whether to include unplaced rooms (rooms not yet placed in the model). Defaults to false.',
                },
                'includeNotEnclosedRooms': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Whether to include rooms that are not fully enclosed. Defaults to false.',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    ExportViewImageTool(
        name='export_view_image',
        role='lector',
        description='Export ONE view of the active document (a family in the Family Editor, or a project) to a PNG, to check your work visually one view at a time. Unlike take_screenshot it renders the view itself (no ribbon, no other windows), even a view that is not open. Give viewId or viewName (neither = the active view), the width in pixels, and optionally a detail level (Coarse, Medium or Fine) applied ONLY for the export: it is set in a transaction group that is always rolled back, so the document is left exactly as it was. Read-only. The image is a new file under %TEMP%\\Cemengal\\RevitMCP\\images (never overwritten, pruned after 7 days); the result gives its path, size in bytes and pixels. Read the file to see it.',
        failure='export_view_image failed',
        params=Params(spread=False, viewId=ArgOr(0), viewName=ArgOr(''), pixelSize=Arg(), detailLevel=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'viewId': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'description': "The view's element id",
                },
                'viewName': {
                    'type': 'string',
                    'description': "The view's name (case-insensitive), used when viewId is absent",
                },
                'pixelSize': {
                    'type': 'integer',
                    'minimum': 32,
                    'maximum': 10000,
                    'default': 1600,
                    'description': 'Image width in pixels (the height follows the view). Default 1600',
                },
                'detailLevel': {
                    'type': 'string',
                    'enum': ['Coarse', 'Medium', 'Fine'],
                    'description': "Coarse, Medium or Fine (any case), for this export only. Absent = the view's own",
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='find_elements',
        role='lector',
        description='Find element ids by category and optional parameter value (equals/contains), optionally active view only.',
        failure='find_elements failed',
        input_schema={
            'type': 'object',
            'properties': {
                'categories': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'minItems': 1,
                    'description': 'BuiltInCategory names',
                },
                'parameterName': {
                    'type': 'string',
                    'description': 'Parameter to filter on',
                },
                'value': {
                    'type': 'string',
                    'description': 'Value to match',
                },
                'match': {
                    'type': 'string',
                    'enum': ['equals', 'contains'],
                    'default': 'contains',
                    'description': 'Match mode',
                },
                'activeViewOnly': {
                    'type': 'boolean',
                    'default': False,
                },
                'limit': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'default': 500,
                },
            },
            'required': ['categories'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='get_available_family_types',
        role='lector',
        description='Get available family types in the current Revit project. You can filter by category and family name, and limit the number of returned types.',
        failure='get available family types failed',
        params=Params(spread=False, categoryList=ArgOrIfFalsy([]), familyNameFilter=ArgOrIfFalsy(''), limit=ArgOrIfFalsy(100)),
        input_schema={
            'type': 'object',
            'properties': {
                'categoryList': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': "List of Revit category names to filter by (e.g., 'OST_Walls', 'OST_Doors', 'OST_Furniture')",
                },
                'familyNameFilter': {
                    'type': 'string',
                    'description': 'Filter family types by family name (partial match)',
                },
                'limit': {
                    'type': 'number',
                    'description': 'Maximum number of family types to return',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='get_current_view_elements',
        role='lector',
        description='Get elements from the current active view in Revit. You can filter by model categories (like Walls, Floors) or annotation categories (like Dimensions, Text). Use includeHidden to show/hide invisible elements and limit to control the number of returned elements.',
        failure='get current view elements failed',
        params=Params(spread=False, modelCategoryList=ArgOrIfFalsy([]), annotationCategoryList=ArgOrIfFalsy([]), includeHidden=ArgOrIfFalsy(False), limit=ArgOrIfFalsy(100)),
        input_schema={
            'type': 'object',
            'properties': {
                'modelCategoryList': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': "List of Revit model category names (e.g., 'OST_Walls', 'OST_Doors', 'OST_Floors')",
                },
                'annotationCategoryList': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': "List of Revit annotation category names (e.g., 'OST_Dimensions', 'OST_WallTags', 'OST_TextNotes')",
                },
                'includeHidden': {
                    'type': 'boolean',
                    'description': 'Whether to include hidden elements in the results',
                },
                'limit': {
                    'type': 'number',
                    'description': 'Maximum number of elements to return',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='get_current_view_info',
        role='lector',
        description='获取 Revit 当前活动视图的详细信息，包括视图类型、名称、比例等属性。',
        failure='get current view info failed',
        params=Params(spread=False),
        input_schema={
            '$schema': 'http://json-schema.org/draft-07/schema#',
            'type': 'object',
            'properties': {},
        },
    ),
    RevitTool(
        name='get_element_geometry',
        role='lector',
        description='Geometry summary per element (mm): location point/curve, length, bounding box, area, volume.',
        failure='get_element_geometry failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Element ids',
                },
            },
            'required': ['elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='get_element_info',
        role='lector',
        description='Compact identity/placement info for elements: name, category, family, type, level, host.',
        failure='get_element_info failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Element ids',
                },
            },
            'required': ['elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='get_element_parameters',
        role='lector',
        description='Read instance (and optionally type) parameters from one or more elements: names, values, storage types, read-only flag, and BuiltInParameter where applicable. Read-back companion to set_element_parameters — use it to inspect before writing or to verify after.',
        failure='get_element_parameters failed',
        params=Params(spread=False, elementIds=Arg(), parameterNames=ArgOr([]), includeType=Arg(), includeEmpty=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Element ElementIds to read',
                },
                'parameterNames': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': 'Optional whitelist of parameter names; omit to return all',
                },
                'includeType': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'Include type parameters too',
                },
                'includeEmpty': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Include parameters that have no value',
                },
            },
            'required': ['elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='get_material_quantities',
        role='lector',
        description='Calculate material quantities and takeoffs from the current Revit project. Returns detailed information about each material including name, class, area, volume, and element counts. Useful for cost estimation, material ordering, and sustainability analysis.',
        failure='Get material quantities failed',
        params=Params(spread=False, categoryFilters=ArgOr(None), selectedElementsOnly=ArgOr(False)),
        input_schema={
            'type': 'object',
            'properties': {
                'categoryFilters': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': "Optional list of Revit category names to filter by (e.g., ['OST_Walls', 'OST_Floors', 'OST_Roofs']). If not specified, all categories are included.",
                },
                'selectedElementsOnly': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Whether to only analyze currently selected elements. Defaults to false (analyze entire project).',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='get_selected_elements',
        role='lector',
        description='Get elements currently selected in Revit. You can limit the number of returned elements.',
        failure='get selected elements failed',
        params=Params(spread=False, limit=ArgOrIfFalsy(100)),
        input_schema={
            'type': 'object',
            'properties': {
                'limit': {
                    'type': 'number',
                    'description': 'Maximum number of elements to return',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='get_warnings',
        role='lector',
        description="Return the model's warnings (Document.GetWarnings) grouped by description with counts, severity, and a sample of affected element ids. The QA backbone — use it to review model health and decide what to fix.",
        failure='get_warnings failed',
        input_schema={
            'type': 'object',
            'properties': {
                'maxElementsPerWarning': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'default': 20,
                    'description': 'Max sample element ids to return per warning group',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='group_elements',
        role='editor',
        description='Group two or more elements into a model group; optional name.',
        failure='group_elements failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 2,
                    'description': 'Elements to group',
                },
                'name': {
                    'type': 'string',
                    'description': 'Optional group type name',
                },
            },
            'required': ['elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='list_parameters_for_category',
        role='lector',
        description='List the parameters available on a category (sampled from a real element): names, storage types, read-only flag, and type-vs-instance. Use it to discover what is writable.',
        failure='list_parameters_for_category failed',
        input_schema={
            'type': 'object',
            'properties': {
                'category': {
                    'type': 'string',
                    'description': 'BuiltInCategory name, e.g. OST_Walls',
                },
                'includeType': {
                    'type': 'boolean',
                    'default': True,
                },
            },
            'required': ['category'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='manage_fill_pattern',
        role='editor',
        description='List fill (hatch) patterns, or create a simple parallel-line pattern. For create, give a name, angle (degrees), line spacing (mm) and target (Drafting or Model). An existing pattern of the same name is reused (idempotent).',
        failure='manage_fill_pattern failed',
        params=Params(name=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'action': {
                    'type': 'string',
                    'enum': ['list', 'create'],
                    'default': 'list',
                    'description': 'List existing patterns or create one',
                },
                'name': {
                    'type': 'string',
                    'description': 'Pattern name (required for create)',
                },
                'angle': {
                    'type': 'number',
                    'default': 45,
                    'description': 'Line angle in degrees (create)',
                },
                'spacingMm': {
                    'type': 'number',
                    'exclusiveMinimum': 0,
                    'default': 5,
                    'description': 'Spacing between lines in mm (create)',
                },
                'target': {
                    'type': 'string',
                    'enum': ['Drafting', 'Model'],
                    'default': 'Drafting',
                    'description': 'Pattern target (create)',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='manage_line_pattern',
        role='editor',
        description='List line patterns, or create a new one. For create, give a name and alternating dash/gap segment lengths in mm (e.g. [5,2,1,2] = 5mm dash, 2mm gap, 1mm dash, 2mm gap). An existing pattern of the same name is reused (idempotent).',
        failure='manage_line_pattern failed',
        params=Params(name=ArgOr(''), segmentsMm=ArgOr([])),
        input_schema={
            'type': 'object',
            'properties': {
                'action': {
                    'type': 'string',
                    'enum': ['list', 'create'],
                    'default': 'list',
                    'description': 'List existing patterns or create one',
                },
                'name': {
                    'type': 'string',
                    'description': 'Pattern name (required for create)',
                },
                'segmentsMm': {
                    'type': 'array',
                    'items': {
                        'type': 'number',
                        'exclusiveMinimum': 0,
                    },
                    'description': 'Alternating dash/gap lengths in mm (required for create, >=2 values)',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='operate_element',
        role='editor',
        description='Operate on Revit elements by performing actions such as select, selectionBox, setColor, setTransparency, delete, hide, etc.',
        failure='Operate elements failed',
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'object',
                    'properties': {
                        'elementIds': {
                            'type': 'array',
                            'items': {
                                'type': 'number',
                                'description': 'A valid Revit element ID to operate on',
                            },
                            'description': 'Array of Revit element IDs to perform the specified action on',
                        },
                        'action': {
                            'type': 'string',
                            'description': 'The operation to perform on elements. Valid values: Select, SelectionBox, SetColor, SetTransparency, Delete, Hide, TempHide, Isolate, Unhide, ResetIsolate, Highlight. Select enables direct element selection in the active view. SelectionBox allows selection of elements by drawing a rectangular window in the view. SetColor changes the color of elements (requires elementColor parameter). SetTransparency adjusts element transparency (requires transparencyValue parameter). Highlight is a convenience operation that sets elements to red color (internally calls SetColor with red). Delete permanently removes elements from the project. Hide makes elements invisible in the current view until explicitly shown. TempHide temporarily hides elements in the current view. Isolate displays only selected elements while hiding all others. Unhide reveals previously hidden elements. ResetIsolate restores normal visibility to the view.',
                        },
                        'transparencyValue': {
                            'type': 'number',
                            'default': 50,
                            'description': 'Transparency value (0-100) for SetTransparency action. Higher values increase transparency.',
                        },
                        'colorValue': {
                            'type': 'array',
                            'items': {
                                'type': 'number',
                            },
                            'default': [255, 0, 0],
                            'description': 'RGB color values for SetColor action. Default is red [255,0,0].',
                        },
                    },
                    'required': ['elementIds', 'action'],
                    'additionalProperties': False,
                    'description': 'Parameters for operating on Revit elements with specific actions',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='pin_elements',
        role='editor',
        description='Pin or unpin elements (lock their position).',
        failure='pin_elements failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Elements',
                },
                'pinned': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'true=pin, false=unpin',
                },
            },
            'required': ['elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='place_image',
        role='editor',
        description='Import an image file (.png/.jpg/.bmp/.tif by absolute path) and place it as an image instance in a view, centered at a point (mm) or at the view center when omitted. View resolved by id/name (-1/empty = active). Returns the image type and instance ids.',
        failure='place_image failed',
        params=Params(viewId=ArgOr(''), center=ArgOr(None)),
        input_schema={
            'type': 'object',
            'properties': {
                'path': {
                    'type': 'string',
                    'description': 'Absolute path to the image file',
                },
                'viewId': {
                    'type': 'string',
                    'description': 'View id or name; omit/-1 for active view',
                },
                'center': {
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
                    'description': 'Placement center (mm); omit for view center',
                },
            },
            'required': ['path'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='place_text',
        role='editor',
        description='Create a text note at a point (mm) in a view. Optional TextNoteType (by name/id) and wrap width in mm (0 = unwrapped). View resolved by id/name (-1/empty = active). Returns the text note id.',
        failure='place_text failed',
        input_schema={
            'type': 'object',
            'properties': {
                'viewId': {
                    'type': 'string',
                    'description': 'View id or name; omit/-1 for active view',
                },
                'text': {
                    'type': 'string',
                    'description': 'Text content',
                },
                'position': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            'type': 'number',
                            'description': 'X in mm',
                        },
                        'y': {
                            'type': 'number',
                            'description': 'Y in mm',
                        },
                        'z': {
                            'type': 'number',
                            'description': 'Z in mm',
                            'default': 0,
                        },
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False,
                    'description': 'Placement point in the view (mm)',
                },
                'textTypeName': {
                    'type': 'string',
                    'description': 'TextNoteType name or id; omit for default',
                },
                'width': {
                    'type': 'number',
                    'minimum': 0,
                    'default': 0,
                    'description': 'Wrap width in mm; 0 = unwrapped',
                },
            },
            'required': ['text', 'position'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='place_viewport',
        role='editor',
        description='Place one or more views as viewports on an existing sheet. With a single view you may pass an explicit center (mm, sheet coordinates); otherwise viewports are auto-arranged in a grid. Skips views that are already placed.',
        failure='place_viewport failed',
        input_schema={
            'type': 'object',
            'properties': {
                'sheetId': {
                    'type': 'integer',
                    'description': 'Target sheet ElementId',
                },
                'viewIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Views to place',
                },
                'center': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            'type': 'number',
                            'description': 'X in mm',
                        },
                        'y': {
                            'type': 'number',
                            'description': 'Y in mm',
                        },
                        'z': {
                            'type': 'number',
                            'description': 'Z in mm',
                        },
                    },
                    'required': ['x', 'y', 'z'],
                    'additionalProperties': False,
                    'description': 'Placement center in mm (only used for a single view)',
                },
            },
            'required': ['sheetId', 'viewIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='rename_element',
        role='editor',
        description='Rename an element or type by id.',
        failure='rename_element failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementId': {
                    'type': 'integer',
                    'description': 'Element/type id',
                },
                'newName': {
                    'type': 'string',
                    'description': 'New name',
                },
            },
            'required': ['elementId', 'newName'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='say_hello',
        role='lector',
        description='Display a greeting dialog in Revit. Useful for testing the connection between Claude and Revit.',
        failure='Say hello failed',
        input_schema={
            'type': 'object',
            'properties': {
                'message': {
                    'type': 'string',
                    'description': "Optional custom message to display in the dialog. Defaults to 'Hello MCP!'",
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    SendCodeToRevitTool(
        name='send_code_to_revit',
        role='admin',
        description="Send C# code to Revit for execution. The code will be inserted into a template with access to the Revit Document and parameters. Your code should be written to work within the Execute method of the template. `document` is the ACTIVE document (a family in the Family Editor, or a project). The exact code is saved to %TEMP%\\Cemengal\\RevitMCP\\code (the result's codeFile) and audited with the mode, the document, the outcome (ok, error or rolledBack) and the duration. 'auto' rolls the snippet's changes back on an exception; 'none' rolls nothing back. The call waits 60 s: past that it reports a timeout, but code that had started keeps running in Revit and its real outcome is logged when it ends, so check the model before retrying.",
        failure='Code execution failed',
        params=Params(spread=False, code=Arg(), parameters=ArgOrIfFalsy([]), transactionMode=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'code': {
                    'type': 'string',
                    'description': 'The C# code to execute in Revit. This code will be inserted into the Execute method of a template with access to Document and parameters.',
                },
                'parameters': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': 'Optional execution parameters that will be passed to your code',
                },
                'transactionMode': {
                    'type': 'string',
                    'enum': ['auto', 'none'],
                    'default': 'auto',
                    'description': "How the snippet should interact with Revit transactions. Use 'auto' to wrap the snippet in a transaction, or 'none' when the called code manages its own transactions.",
                },
            },
            'required': ['code'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='set_element_parameters',
        role='editor',
        description='Universal parameter writer. Set instance or type parameters by display name or BuiltInParameter across many elements at once, with automatic storage-type detection and unit conversion (mm/deg in). Returns a per-element success/error report so you can retry only the failures.',
        failure='Set element parameters failed',
        params=Params(spread=False, data=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'data': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'elementIds': {
                                'type': 'array',
                                'items': {
                                    'type': 'integer',
                                },
                                'minItems': 1,
                                'description': 'Element ElementIds to modify',
                            },
                            'parameterName': {
                                'type': 'string',
                                'description': 'Parameter display name (used with LookupParameter). Ignored if builtInParameter is set',
                            },
                            'builtInParameter': {
                                'type': 'string',
                                'description': 'BuiltInParameter enum name, e.g. "ALL_MODEL_INSTANCE_COMMENTS". Takes priority over parameterName',
                            },
                            'value': {
                                'type': ['string', 'number', 'boolean'],
                                'description': 'Value to set. Length/Area/Volume numbers are mm/mm²/mm³, angles in degrees; converted to storage type',
                            },
                            'isTypeParameter': {
                                'type': 'boolean',
                                'default': False,
                                'description': "Look up the parameter on the element's type instead of the instance",
                            },
                            'fallbackToOtherScope': {
                                'type': 'boolean',
                                'default': True,
                                'description': 'If not found on the chosen scope, also try the other (instance<->type)',
                            },
                        },
                        'required': ['elementIds', 'value'],
                        'additionalProperties': False,
                        'description': 'One parameter write request targeting one or more elements',
                    },
                    'minItems': 1,
                    'description': 'List of parameter write requests',
                },
            },
            'required': ['data'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='set_object_styles',
        role='editor',
        description='Set the object-style graphics for a category: projection/cut line weight (1-16), line color [r,g,b], and line pattern (by name/id). Category accepts a BuiltInCategory name or display name. Properties not applicable to the category are skipped with a warning.',
        failure='set_object_styles failed',
        params=Params(linePatternName=ArgOr('')),
        input_schema={
            'type': 'object',
            'properties': {
                'category': {
                    'type': 'string',
                    'description': 'Category, e.g. "OST_Walls" or "Walls"',
                },
                'projectionLineWeight': {
                    'type': 'integer',
                    'minimum': 1,
                    'maximum': 16,
                    'description': 'Projection line weight',
                },
                'cutLineWeight': {
                    'type': 'integer',
                    'minimum': 1,
                    'maximum': 16,
                    'description': 'Cut line weight (cuttable categories only)',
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
                    'description': 'Line color [r,g,b]',
                },
                'linePatternName': {
                    'type': 'string',
                    'description': 'Line pattern name or id to assign',
                },
            },
            'required': ['category'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='set_view_properties',
        role='editor',
        description='Set common view properties: view template, scale, crop box visibility/active, detail level and discipline. View resolved by id or name (-1/empty = active). Any property controlled by an applied template is skipped and reported in warnings. Returns what was applied.',
        failure='set_view_properties failed',
        input_schema={
            'type': 'object',
            'properties': {
                'viewId': {
                    'type': 'string',
                    'description': 'View id or name; omit/-1 for active view',
                },
                'templateName': {
                    'type': 'string',
                    'description': 'View template name or id to apply',
                },
                'scale': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'description': 'Scale denominator, e.g. 100 for 1:100',
                },
                'cropVisible': {
                    'type': 'boolean',
                    'description': 'Show/hide the crop box',
                },
                'cropActive': {
                    'type': 'boolean',
                    'description': 'Activate/deactivate cropping',
                },
                'detailLevel': {
                    'type': 'string',
                    'enum': ['Coarse', 'Medium', 'Fine'],
                    'description': 'View detail level',
                },
                'discipline': {
                    'type': 'string',
                    'enum': ['Architectural', 'Structural', 'Mechanical', 'Electrical', 'Plumbing', 'Coordination'],
                    'description': 'View discipline',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='tag_elements',
        role='editor',
        description='Tag elements in a view — either an explicit list of elementIds, or every element of the given categories visible in the view. A sensible tag type is chosen per element when tagTypeName is omitted. Generalizes tag_walls / tag_rooms to any category.',
        failure='tag_elements failed',
        params=Params(spread=False, elementIds=ArgOr([]), categories=ArgOr([]), viewId=Arg(), tagTypeName=ArgOr(''), addLeader=Arg(), orientation=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'description': 'Explicit elements to tag; omit to use categories',
                },
                'categories': {
                    'type': 'array',
                    'items': {
                        'type': 'string',
                    },
                    'description': 'BuiltInCategory names to tag, e.g. ["OST_Walls","OST_Doors"] (used when elementIds omitted)',
                },
                'viewId': {
                    'type': 'integer',
                    'default': -1,
                    'description': 'View to tag in; -1 = active view',
                },
                'tagTypeName': {
                    'type': 'string',
                    'description': 'Tag family type name or id; omit for a sensible default',
                },
                'addLeader': {
                    'type': 'boolean',
                    'default': False,
                    'description': 'Add a leader line',
                },
                'orientation': {
                    'type': 'string',
                    'enum': ['Horizontal', 'Vertical'],
                    'default': 'Horizontal',
                    'description': 'Tag orientation',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    TakeScreenshotTool(
        name='take_screenshot',
        role='lector',
        description='Capture a live screenshot of the current Revit window (ribbon, drawing area, selection highlights and all) and return it as an image. Use this to visually verify the result of a previous operation — to confirm it produced the expected outcome, or to see what to improve. Pairs well with send_code_to_revit: act, then screenshot to evaluate.',
        failure='Screenshot failed',
        params=Params(spread=False, saveToDisk=Arg()),
        input_schema={
            'type': 'object',
            'properties': {
                'saveToDisk': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'Also save a timestamped PNG copy on the Revit machine as an audit/debug record, in the local temp folder %TEMP%\\Cemengal\\RevitMCP\\Screenshots (pruned after 7 days). The image is always returned inline regardless of this flag.',
                },
            },
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='transform_elements',
        role='editor',
        description="Move, rotate, mirror, copy, or array a batch of elements. All distances in mm, angles in degrees. 'copy' and 'array' return the new element ids; 'array' makes `count` copies each offset by `translation`.",
        failure='transform_elements failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Elements to transform',
                },
                'operation': {
                    'type': 'string',
                    'enum': ['move', 'rotate', 'mirror', 'copy', 'array'],
                    'description': 'Transform operation',
                },
                'translation': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            'type': 'number',
                            'description': 'X in mm',
                        },
                        'y': {
                            'type': 'number',
                            'description': 'Y in mm',
                        },
                        'z': {
                            'type': 'number',
                            'description': 'Z in mm',
                        },
                    },
                    'required': ['x', 'y', 'z'],
                    'additionalProperties': False,
                    'description': 'Vector in mm for move/copy/array step',
                },
                'axisPoint': {
                    '$ref': '#/properties/translation',
                    'description': 'Rotation axis origin (rotate); default origin',
                },
                'axisDirection': {
                    '$ref': '#/properties/translation',
                    'description': 'Rotation axis direction (rotate); default Z up',
                },
                'angle': {
                    'type': 'number',
                    'description': 'Rotation angle in degrees (rotate)',
                },
                'mirrorPlaneOrigin': {
                    '$ref': '#/properties/translation',
                    'description': 'Mirror plane origin in mm',
                },
                'mirrorPlaneNormal': {
                    '$ref': '#/properties/translation',
                    'description': 'Mirror plane normal; default X',
                },
                'copy': {
                    'type': 'boolean',
                    'default': True,
                    'description': 'Keep originals (mirror/copy)',
                },
                'count': {
                    'type': 'integer',
                    'exclusiveMinimum': 0,
                    'default': 1,
                    'description': 'Number of copies for array',
                },
            },
            'required': ['elementIds', 'operation'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
    RevitTool(
        name='ungroup_group',
        role='editor',
        description='Ungroup one or more model groups into their member elements.',
        failure='ungroup_group failed',
        input_schema={
            'type': 'object',
            'properties': {
                'elementIds': {
                    'type': 'array',
                    'items': {
                        'type': 'integer',
                    },
                    'minItems': 1,
                    'description': 'Group element ids',
                },
            },
            'required': ['elementIds'],
            'additionalProperties': False,
            '$schema': 'http://json-schema.org/draft-07/schema#',
        },
    ),
]
