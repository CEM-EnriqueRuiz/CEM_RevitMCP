"""The Node server is gone (CEMENGAL/CEM_Workspace#10, decision 0028): nothing tracked outside docs/ may still tell
anyone to build or run it.

docs/ keeps the history (the TS server's decisions and sources), so it is out of scope. Every other tracked file is
read: an `npm`/`npx` command, or the deleted `server/build/index.js`, fails the test with the file and line.
"""

import re
import subprocess

from ..paths import REPO

NODE_SERVER = re.compile(
    r"\bnpm\s+(install|ci|run|publish|test|i)\b|\bnpx\b|server[/\\]+build[/\\]+index\.js|server[/\\]+package(-lock)?\.json"
)

# Tracked files that may name the old server, each with its reason.
ALLOWED = {
    "server/tests/fixtures/ts-tools-list.json": "its capturedFrom records where the parity fixture came from",
    "server/tests/guards/test_no_node_server.py": "this guard's own pattern",
}


def tracked_files() -> list[str]:
    listed = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout
    return [path for path in listed.splitlines() if not path.startswith("docs/") and path not in ALLOWED]


def test_no_tracked_file_outside_docs_runs_npm_for_the_server_or_names_its_build():
    hits = []
    for path in tracked_files():
        try:
            text = (REPO / path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue  # binaries, and files deleted in the working tree
        for number, line in enumerate(text.splitlines(), 1):
            if NODE_SERVER.search(line):
                hits.append(f"{path}:{number}: {line.strip()[:120]}")
    assert hits == []
