"""The base of the source guards: reading this repo's C# and Python source the way the pins need it.

The plugin's and the command set's C# runs only inside Revit (exempt, 0016), so the guards pin it in its source.
Comments may describe what is pinned; only code counts.
"""

import re
from pathlib import Path

from ..paths import REPO


class RepoSource:
    SKIP = {"bin", "obj", "node_modules", "build", "dist", ".venv", "__pycache__", ".pytest_cache"}

    @staticmethod
    def read(path: str) -> str:
        return (REPO / path).read_text(encoding="utf-8-sig")

    @staticmethod
    def code(text: str) -> str:
        """The text without comments: /* */ and // (C#), keeping "http://" (no space before its "//")."""
        text = re.sub(r"/\*[\s\S]*?\*/", "", text)
        return re.sub(r"(^|\s)//.*$", r"\1", text, flags=re.M)

    @staticmethod
    def python_code(text: str) -> str:
        """Python text without its comments and docstrings: only code counts."""
        text = re.sub(r'"""[\s\S]*?"""', '""', text)
        return re.sub(r"(^|\s)#.*$", r"\1", text, flags=re.M)

    @staticmethod
    def between(text: str, start: str, end: str | None = None) -> str:
        at = text.find(start)
        assert at >= 0, f"missing {start}"
        stop = text.find(end, at) if end else -1
        return text[at : stop if stop > at else None]

    @classmethod
    def files(cls, folder: str, extensions: tuple[str, ...]) -> list[Path]:
        found = []
        for path in sorted((REPO / folder).iterdir()):
            if path.is_dir():
                if path.name not in cls.SKIP:
                    found += cls.files(str(path.relative_to(REPO)), extensions)
            elif path.name.endswith(extensions):
                found.append(path)
        return found

    @staticmethod
    def rel(path: Path) -> str:
        return path.relative_to(REPO).as_posix()

    @classmethod
    def csharp(cls, *folders: str) -> list[Path]:
        return [f for folder in folders for f in cls.files(folder, (".cs",))]
