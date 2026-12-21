"""Pins what the tools' dialogs say in Revit (CEMENGAL/CEM_Workspace#76): everything a person reads is in Spanish.

The command set's dialogs came from upstream in English and in Chinese. They open inside Revit (exempt, 0016), so their
texts are read from the source: each one is listed here, so a new dialog is written in Spanish and added. What a tool
answers the agent is not a dialog and stays as it was. The button's own dialogs are in test_service_link_pins.py and
plugin/test_runtime.py; upstream's settings window has no button that opens it (decision 0011).
"""

import re

import pytest

from .source import RepoSource as S

SERVICES = "commandset/Services/"
UTILS = "commandset/Utils/ProjectUtils.cs"
TITLE = '"CEM_RevitMCP", '
DIALOGS = {
    SERVICES + "Access/GetAvailableFamilyTypesEventHandler.cs": ['$"No se han podido leer los tipos de familia: {ex.Message}"'],
    SERVICES + "Access/GetCurrentViewElementsEventHandler.cs": ['$"No se han podido leer los elementos de la vista: {ex.Message}"'],
    SERVICES + "Access/GetCurrentViewInfoEventHandler.cs": ['"No se han podido leer los datos de la vista."'],
    SERVICES + "Access/GetSelectedElementsEventHandler.cs": ['$"No se ha podido leer la selección: {ex.Message}"'],
    SERVICES + "AnnotationComponents/CreateDimensionEventHandler.cs": [
        '$"No se han podido crear las cotas: {ex.Message}"',
        '$"No se ha podido buscar una referencia en el punto: {ex.Message}"',
    ],
    SERVICES + "AnnotationComponents/TagRoomsEventHandler.cs": ['$"No se han podido etiquetar las habitaciones: {ex.Message}"'],
    SERVICES + "AnnotationComponents/TagWallsEventHandler.cs": ['$"No se han podido etiquetar los muros: {ex.Message}"'],
    SERVICES + "Core/CreateGridEventHandler.cs": ['$"No se han podido crear las rejillas: {ex.Message}"'],
    SERVICES + "Core/CreateLineElementEventHandler.cs": ['$"No se han podido crear los elementos lineales: {ex.Message}"'],
    SERVICES + "Core/CreatePointElementEventHandler.cs": ['$"No se han podido crear los elementos puntuales: {ex.Message}"'],
    SERVICES + "Core/CreateRoomEventHandler.cs": ['$"No se han podido crear las habitaciones: {ex.Message}"'],
    SERVICES + "Core/CreateSurfaceElementEventHandler.cs": ['$"No se han podido crear los elementos de superficie: {ex.Message}"'],
    SERVICES + "Delete/DeleteElementEventHandler.cs": [
        '$"Estos ID no son válidos o su elemento no existe: {string.Join(", ", invalidIds)}"',
        '"No hay ningún elemento válido que borrar."',
        '$"No se han podido borrar los elementos: {ex.Message}"',
    ],
    SERVICES + "Struct/CreateStructuralFramingSystemEventHandler.cs": [
        '$"No se ha podido crear el sistema de vigas: {ex.Message}{hint}\\n\\n" + '
        '$"Nivel: {Parameters.LevelName}\\n" + '
        '$"Contorno: X({Parameters.XMin}, {Parameters.XMax}), Y({Parameters.YMin}, {Parameters.YMax})\\n" + '
        '$"Separación: {Parameters.Spacing} mm\\n" + '
        '$"Dirección: {Parameters.DirectionEdge}\\n" + '
        '$"Tipo de viga: {Parameters.BeamTypeName ?? "automático"}"',
    ],
    SERVICES + "Test/SayHelloEventHandler.cs": ['$"Mensaje de un agente: {Message}"'],
    UTILS: [
        '"No se ha podido crear ni encontrar una vista 3D."',
        '$"No se ha podido buscar la cara más cercana: {ex.Message}"',
        '"No se ha podido crear ni encontrar una vista 3D."',
        '$"No se ha podido buscar el anfitrión más cercano: {ex.Message}"',
        '"No se ha encontrado ningún patrón de relleno sólido."',
    ],
}
BEAM_HINTS = [
    "Compruebe que el nivel existe en el proyecto y que su nombre es correcto.",
    "Compruebe que el proyecto tiene cargadas familias de armazón estructural.",
    "Compruebe que el contorno es un rectángulo: el mínimo de X y de Y, menor que su máximo.",
    "Puede que la vista activa tenga que ser una planta.",
]


def commandset() -> dict[str, str]:
    return {S.rel(f): S.code(f.read_text(encoding="utf-8-sig")) for f in S.csharp("commandset")}


class Dialogs:
    @staticmethod
    def said(code: str) -> list[str]:
        """What each TaskDialog.Show is given, on one line."""
        return [re.sub(r"\s+", " ", args).strip() for args in re.findall(r"\bTaskDialog\.Show\(([\s\S]*?)\);", code)]

    @classmethod
    def wrong(cls, sources: dict[str, str]) -> list[str]:
        found = {path: said for path, code in sources.items() if (said := cls.said(code))}
        listed = {path: [TITLE + text for text in texts] for path, texts in DIALOGS.items()}
        wrong = [f"{path}: {found.get(path)}" for path in sorted(found.keys() | listed.keys()) if found.get(path) != listed.get(path)]
        other = r"\bnew TaskDialog\(|\bMessageBox\b|\.ShowDialog\(|\bCem(?:Message|Choice)Dialog\b"
        return wrong + [f"{path}: a dialog of another kind" for path, code in sorted(sources.items()) if re.search(other, code)]


def test_every_dialog_of_the_tools_is_in_spanish():
    assert Dialogs.wrong(commandset()) == []
    assert sum(map(len, DIALOGS.values())) == 23


def test_the_beam_systems_dialog_gives_its_hint_in_spanish():
    code = commandset()[SERVICES + "Struct/CreateStructuralFramingSystemEventHandler.cs"]
    assert re.findall(r'hint = "\\n\\n([^"]+)";', code) == BEAM_HINTS


@pytest.mark.parametrize(
    "line",
    ['TaskDialog.Show("Error", ex.Message);', 'new TaskDialog("Error").Show();', 'MessageBox.Show("Done");', "window.ShowDialog();"],
    ids=["another-text", "built-by-hand", "message-box", "window"],
)
def test_the_check_catches_a_dialog_that_is_not_listed(line):
    assert Dialogs.wrong({**commandset(), SERVICES + "Views/Other.cs": line}) != []
    assert Dialogs.wrong({**commandset(), UTILS: commandset()[UTILS] + line}) != []
