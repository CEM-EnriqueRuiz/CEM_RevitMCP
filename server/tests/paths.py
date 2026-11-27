"""Where the tests find the repo, the server package and their fixtures."""

from pathlib import Path

SERVER = Path(__file__).resolve().parents[1]
REPO = SERVER.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
