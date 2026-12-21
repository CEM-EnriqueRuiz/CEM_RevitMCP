"""Pins the names the tools give their operations (CEMENGAL/CEM_Workspace#76): Revit's Undo menu shows them, so a person
reads them, in Spanish.

Each Transaction and TransactionGroup of the command set is named where it is made (a SubTransaction has no name), and
Revit lists the ones it keeps under Undo and Redo. They came from upstream in Chinese and in English. Each is listed
here, short and with its action, so a new operation is named in Spanish and added: the check reads every one, and also
refuses any Chinese and any of the English names they had. Nothing looks an operation up by its name: no code or test of
this repo reads a transaction's name (checked when they changed). TransactionUtils names its operations with the name its
caller gives, and nothing calls it. The tools' dialogs are in test_dialogs_in_spanish.py.
"""

import re

import pytest

from .source import RepoSource as S

SERVICES = "commandset/Services/"
CORE = SERVICES + "Core/"
HELPERS = "commandset/Utils/TransactionUtils.cs"
NAMES = {
    "commandset/Commands/ExecuteDynamicCode/ExecuteCodeEventHandler.cs": ['"Ejecutar código de la IA"'],
    SERVICES + "Access/OperateElementEventHandler.cs": [
        '"Crear sección 3D"',
        '"Cambiar color de elementos"',
        '"Cambiar transparencia de elementos"',
        '"Borrar elementos"',
        '"Ocultar elementos"',
        '"Ocultar elementos temporalmente"',
        '"Aislar elementos"',
        '"Mostrar elementos ocultos"',
        '"Restablecer aislamiento"',
    ],
    SERVICES + "AnnotationComponents/CreateDimensionEventHandler.cs": ['"Crear cotas"'],
    SERVICES + "AnnotationComponents/TagElementsEventHandler.cs": ['"Etiquetar elementos"'],
    SERVICES + "AnnotationComponents/TagRoomsEventHandler.cs": ['"Etiquetar habitaciones"'],
    SERVICES + "AnnotationComponents/TagWallsEventHandler.cs": ['"Etiquetar muros"'],
    SERVICES + "Architecture/ArchExtraEventHandlers.cs": [
        '"Crear cubierta"',
        '"Crear muro cortina"',
        'Join ? "Unir geometría" : "Desunir geometría"',
        '"Crear líneas de separación"',
        '"Crear plano de áreas"',
        '"Crear área"',
        '"Crear tramo de escalera"',
        '"Crear barandilla"',
    ],
    SERVICES + "Architecture/CreateCeilingEventHandler.cs": ['"Crear techo"'],
    SERVICES + "Architecture/CreateFloorEventHandler.cs": ['"Crear suelo"'],
    SERVICES + "Architecture/CreateOpeningEventHandler.cs": ['"Crear hueco"'],
    SERVICES + "Architecture/CreateRoomEventHandler.cs": ['"Crear habitaciones"'],
    SERVICES + "Architecture/CreateWallEventHandler.cs": ['"Crear muro"'],
    CORE + "ColorSplashEventHandler.cs": ['"Colorear por parámetro"'],
    CORE + "CoordEventHandlers.cs": [
        '"Crear subproyecto"',
        '"Asignar subproyecto"',
        '"Cargar vínculo"',
        '"Quitar vínculo"',
        '"Limpiar no utilizados"',
        '"Cambiar fase de elementos"',
    ],
    CORE + "CoreEditEventHandlers.cs": [
        '"Borrar elementos"',
        '"Duplicar tipo"',
        '"Agrupar elementos"',
        '"Desagrupar"',
        'Request.Pinned ? "Bloquear elementos" : "Desbloquear elementos"',
        '"Renombrar elemento"',
    ],
    CORE + "CoreParamQueryEventHandlers.cs": [
        '"Copiar valores de parámetros"',
        '"Cambiar parámetro en bloque"',
        '"Crear parámetro de proyecto"',
    ],
    CORE + "CreateGlobalParameterEventHandler.cs": ['"Crear parámetros globales"'],
    CORE + "CreateGridEventHandler.cs": ['"Crear rejillas"'],
    CORE + "CreateLevelEventHandler.cs": ['"Crear niveles"'],
    CORE + "CreateLineElementEventHandler.cs": ['"Crear elementos lineales"'],
    CORE + "CreatePointElementEventHandler.cs": ['"Crear elementos puntuales"'],
    CORE + "CreateReferencePlaneEventHandler.cs": ['"Crear plano de referencia"'],
    CORE + "CreateRoomEventHandler.cs": ['"Crear habitaciones"'],
    CORE + "CreateSharedParameterEventHandler.cs": ['$"Añadir parámetro compartido «{info.Name}»"'],
    CORE + "CreateSurfaceElementEventHandler.cs": ['"Crear elementos de superficie"'],
    CORE + "DbGap2EventHandlers.cs": ['"Editar rejilla de muro cortina"', '"Colocar imagen"', '"Crear piezas"'],
    CORE + "DbGapEventHandlers.cs": [
        '"Crear líneas de modelo"',
        '"Crear líneas de detalle"',
        '"Crear forma directa"',
        '"Crear cota de punto"',
        '"Crear montaje"',
        '"Nombrar montaje"',
        '"Crear rejilla de varios segmentos"',
    ],
    CORE + "SetElementParametersEventHandler.cs": ['"Cambiar parámetros de elementos"'],
    CORE + "StyleEventHandlers.cs": ['"Crear patrón de línea"', '"Crear patrón de relleno"', '"Cambiar estilos de objeto"'],
    CORE + "TransformElementsEventHandler.cs": [
        'op switch { "move" => "Mover elementos", "copy" => "Copiar elementos", "array" => "Crear matriz de elementos", '
        '"rotate" => "Girar elementos", "mirror" => "Simetría de elementos", _ => "Transformar elementos" }',
    ],
    CORE + "VizEventHandlers.cs": ['"Crear material"', '"Cambiar aspecto de material"', '"Asignar material"'],
    SERVICES + "Delete/DeleteElementEventHandler.cs": ['"Borrar elementos"'],
    SERVICES + "Family/AddFamilyParameterEventHandler.cs": ['"Añadir parámetro de familia"'],
    SERVICES + "Family/AddFamilyTypeEventHandler.cs": ['"Añadir tipo de familia"'],
    SERVICES + "Family/CreateFamilyTypeEventHandler.cs": ['"Crear tipo de familia"'],
    SERVICES + "Family/FamilyGeomEventHandlers.cs": [
        '"Crear extrusión"',
        '"Crear revolución"',
        '"Asociar parámetro de familia"',
        '"Añadir plano de referencia"',
    ],
    SERVICES + "Family/FamilySessionEventHandlers.cs": ['"Cargar familia en el proyecto"'],
    SERVICES + "Family/LoadFamilyEventHandler.cs": ['"Cargar familia"'],
    SERVICES + "Family/PlaceInstanceEventHandler.cs": ['"Colocar ejemplar de familia"'],
    SERVICES + "Family/SetFamilyFormulaEventHandler.cs": ['"Cambiar fórmula de familia"'],
    SERVICES + "Mep/CreateCableTrayEventHandler.cs": ['"Crear bandeja de cables"'],
    SERVICES + "Mep/CreateConduitEventHandler.cs": ['"Crear tubo"'],
    SERVICES + "Mep/CreateDuctEventHandler.cs": ['"Crear conducto"'],
    SERVICES + "Mep/CreatePipeEventHandler.cs": ['"Crear tubería"'],
    SERVICES + "Mep/CreateSpaceEventHandler.cs": ['"Crear espacio"'],
    SERVICES + "Mep/PlaceMepEquipmentEventHandler.cs": ['"Colocar equipo MEP"'],
    SERVICES + "ParentTools/ParentToolEventHandlers.cs": ['"Reconstruir desde el vínculo"'],
    SERVICES + "Struct/CreateStructuralFramingSystemEventHandler.cs": ['"Crear sistema de vigas"'],
    SERVICES + "Struct/StructEventHandlers.cs": [
        'MemberType == StructuralType.Brace ? "Crear tornapunta" : "Crear viga"',
        '"Crear pilar estructural"',
        '"Crear cimentación"',
    ],
    SERVICES + "Views/CreateSheetEventHandler.cs": ['"Crear plano"'],
    SERVICES + "Views/CreateViewEventHandler.cs": ['"Crear vista"'],
    SERVICES + "Views/CreateViewFilterEventHandler.cs": ['$"Crear filtro de vista «{filterName}»"'],
    SERVICES + "Views/ExportViewImageEventHandler.cs": [
        '"Exportar imagen de vista"',
        '"Nivel de detalle para exportar"',
        '"Nombre de vista para exportar"',
    ],
    SERVICES + "Views/PlaceViewportEventHandler.cs": ['"Colocar vistas en plano"'],
    SERVICES + "Views/ViewDocEventHandlers.cs": [
        '"Crear tabla de planificación"',
        '"Duplicar vista"',
        '"Cambiar propiedades de vista"',
        '"Aplicar filtro a vista"',
        '"Colocar texto"',
        '"Crear región rellenada"',
        '"Crear revisión"',
        '"Crear leyenda"',
    ],
    "commandset/Utils/ProjectUtils.cs": ['"Crear vista 3D"', '"Crear vista 3D"'],
    HELPERS: ["transactionName"] * 4 + ["groupName"] * 2 + ["transactionName"],
}
# What they were called before, in English (CEMENGAL/CEM_Workspace#76): none may come back.
ENGLISH = {
    "Create Dimension", "Tag Elements", "Tag Rooms", "Create Roof", "Create Curtain Wall", "Join Geometry", "Unjoin Geometry",
    "Create Separator", "Create Area Plan", "Create Area", "Create Stairs Run", "Create Railing", "Create Ceiling",
    "Create Floor", "Create Opening", "Create Room", "Create Wall", "Color Splash", "Create Workset", "Assign Workset",
    "Load Link", "Remove Link", "Purge Unused", "Set Element Phase", "Delete Elements", "Duplicate Type", "Group Elements",
    "Ungroup", "Pin/Unpin", "Rename Element", "Copy Parameter Values", "Bulk Set Parameter", "Create Project Parameter",
    "Create Global Parameters", "Create Grid System", "Create Level", "Create Reference Plane", "Bind Shared Parameter",
    "Edit Curtain Grid", "Place Image", "Create Parts", "Create Model Lines", "Create Detail Lines", "Create Direct Shape",
    "Create Spot Dimension", "Create Assembly", "Name Assembly", "Create Multi-Segment Grid", "Set Element Parameters",
    "Create Line Pattern", "Create Fill Pattern", "Set Object Styles", "Transform", "Create Material",
    "Set Material Appearance", "Assign Material", "Add Family Parameter", "Add Family Type", "Create Family Type",
    "Family Extrusion", "Family Revolution", "Associate Family Parameter", "Add Reference Plane", "Load Family From Session",
    "Load Family", "Place Family Instance", "Set Family Formula", "Create Cable Tray", "Create Conduit", "Create Duct",
    "Create Pipe", "Create Space", "Place MEP Equipment", "Reconstruct native from link", "Create Beam System",
    "Create Brace", "Create Beam", "Create Structural Column", "Create Structural Foundation", "Create Sheet", "Create View",
    "Create View Filter", "export_view_image", "Detail level for export", "Safe view name for export", "Place Viewports",
    "Create Schedule", "Duplicate View", "Set View Properties", "Apply Filter To View", "Place Text", "Create Filled Region",
    "Create Revision", "Create Legend", "Create 3D View",
}
CHINESE = re.compile(r"[\u2e80-\u2fff\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
MADE = re.compile(r"\bnew\s+(?:Transaction|TransactionGroup|SubTransaction)\s*\(")


def commandset() -> dict[str, str]:
    return {S.rel(f): S.code(f.read_text(encoding="utf-8-sig")) for f in S.csharp("commandset")}


class Operations:
    @staticmethod
    def arguments(code: str, at: int) -> list[str]:
        """The arguments of the call whose "(" ends at `at`, split at its own commas; strings and nesting kept whole."""
        depth, quote, part, parts, i = 1, None, [], [], at
        while i < len(code):
            c = code[i]
            if quote:
                if c == "\\":
                    part.append(code[i : i + 2])
                    i += 2
                    continue
                if c == quote:
                    quote = None
            elif c in "\"'":
                quote = c
            elif c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
                if not depth:
                    break
            elif c == "," and depth == 1:
                parts.append("".join(part))
                part = []
                i += 1
                continue
            part.append(c)
            i += 1
        return [re.sub(r"\s+", " ", p).strip() for p in parts + ["".join(part)]]

    @classmethod
    def named(cls, code: str) -> list[str]:
        """The name each operation is given, as written: its second argument; "" when it has none."""
        found = []
        for made in MADE.finditer(code):
            args = cls.arguments(code, made.end())
            found.append(args[1] if len(args) > 1 else "")
        return found

    @classmethod
    def wrong(cls, sources: dict[str, str]) -> list[str]:
        found = {path: named for path, code in sources.items() if (named := cls.named(code))}
        wrong = [f"{path}: {found.get(path)}" for path in sorted(found.keys() | NAMES.keys()) if found.get(path) != NAMES.get(path)]
        for path, names in sorted(found.items()):
            for name in names:
                texts = re.findall(r'"((?:[^"\\]|\\.)*)"', name)
                wrong += [f"{path}: {name} is in Chinese" for text in texts if CHINESE.search(text)]
                wrong += [f"{path}: {name} is English: {old}" for text in texts for old in ENGLISH if re.search(rf"(?<!\w){re.escape(old)}(?!\w)", text)]
        return wrong


def test_every_operation_of_the_tools_is_named_in_spanish():
    assert Operations.wrong(commandset()) == []
    assert sum(len(names) for path, names in NAMES.items() if path != HELPERS) == 110


def test_nothing_calls_the_helpers_that_take_their_name_from_the_caller():
    sources = commandset()
    assert [path for path, code in sources.items() if path != HELPERS and re.search(r"\bTransactionUtils\.", code)] == []


@pytest.mark.parametrize(
    "line",
    [
        'using (var t = new Transaction(doc, "删除元素")) { }',
        'using (var t = new Transaction(doc, "Delete Elements")) { }',
        'using (var g = new TransactionGroup(doc, $"Create View Filter \'{name}\'")) { }',
        'using (var t = new Transaction(doc, "Crear algo nuevo")) { }',
    ],
    ids=["chinese", "english", "english-group", "not-listed"],
)
def test_the_check_catches_a_name_that_is_not_listed_or_not_spanish(line):
    assert Operations.wrong({**commandset(), SERVICES + "Views/Other.cs": line}) != []


@pytest.mark.parametrize(
    ("before", "after"),
    [('"Borrar elementos"', '"删除元素"'), ('"Borrar elementos"', '"Delete Elements"')],
    ids=["chinese", "english"],
)
def test_the_check_catches_a_listed_name_put_back(before, after):
    path = SERVICES + "Delete/DeleteElementEventHandler.cs"
    sources = commandset()
    assert Operations.wrong({**sources, path: sources[path].replace(before, after)}) != []
