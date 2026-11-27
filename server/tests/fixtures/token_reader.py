"""The Python client's read of the token, in a loop until the stop file appears; for plugin/test_runtime.py.

It reads through RevitTokenFile.read_text, the very call the server makes, which shares delete as Node's readFileSync
did, so the plugin's POSIX rename can replace the file under it (decision 0022 §3). Prints what it saw: a read must
give the old token or the new one, never a partial one, and the file must never vanish once written. The token is
never printed. Replaces the TS tests/fixtures/token-reader.cjs.
"""

import json
import re
import sys
from pathlib import Path

from cem_revit_mcp.connection import RevitTokenFile


def main(file: str, stop: str) -> None:
    reads = partial = enoent_after_first = 0
    seen = False
    errors: dict[str, int] = {}
    stop_file = Path(stop)
    while not stop_file.exists():
        try:
            text = RevitTokenFile.read_text(Path(file))
            reads += 1
            seen = True
            if not re.fullmatch(r"[0-9a-f]{64}", text):
                partial += 1
        except OSError as error:
            code = RevitTokenFile.error_code(error)
            if code == "ENOENT":
                if seen:
                    enoent_after_first += 1
            else:
                errors[code] = errors.get(code, 0) + 1
    print(json.dumps({"reads": reads, "partial": partial, "enoentAfterFirst": enoent_after_first, "errors": errors}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
