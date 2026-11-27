"""Every plugin log call's message is a .NET composite format string that Logger passes to string.Format.

A malformed one (an unbalanced brace, or an index with no argument) throws FormatException on the line that should
have logged, often a rare one: CommandManager's unsupported-version warning had "({1}}". The plugin runs only inside
Revit (exempt, 0016), so this reads the source and checks each call with .NET's parsing rules (0022, the second SEC-5
batch). Ported from the TS guards/log-format.test.ts.
"""

import re

from .source import RepoSource


def literal(text: str, at: int) -> tuple[str, int]:
    """A C# regular string literal starting at text[at] (a quote): its value and the index after it."""
    value = ""
    i = at + 1
    while True:
        if i >= len(text):
            raise ValueError("unterminated string literal")
        if text[i] == '"':
            break
        if text[i] == "\\":
            i += 1
            following = text[i]
            value += {"n": "\n", "r": "\r", "t": "\t"}.get(following, following)
        else:
            value += text[i]
        i += 1
    return value, i + 1


def argument_count(text: str, start: int) -> int:
    """The arguments after the message: top-level commas up to the call's closing parenthesis."""
    depth = 0
    count = 0
    i = start
    while i < len(text):
        c = text[i]
        if c == '"':
            i = literal(text, i)[1] - 1
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0:
                return count
            depth -= 1
        elif c == "," and depth == 0:
            count += 1
        i += 1
    raise ValueError("unterminated call")


def format_problem(fmt: str, args: int) -> str | None:
    """.NET's composite format rules: "{{" and "}}" are literal braces, an item is {index[,alignment][:format]}, and
    any other brace is a FormatException. Returns the problem, or None."""
    i = 0
    while i < len(fmt):
        c = fmt[i]
        if c == "}":
            if i + 1 >= len(fmt) or fmt[i + 1] != "}":
                return f'a lone "}}" at {i}'
            i += 1
        elif c == "{":
            if i + 1 < len(fmt) and fmt[i + 1] == "{":
                i += 2
                continue
            item = re.match(r"\{(\d+)\s*(,\s*-?\d+\s*)?(:[^{}]*)?\}", fmt[i:])
            if not item:
                return f"a malformed item at {i}"
            if int(item.group(1)) >= args:
                return f"{{{item.group(1)}}} with {args} argument(s)"
            i += len(item.group(0)) - 1
        i += 1
    return None


def calls() -> list[dict]:
    found = []
    for path in RepoSource.csharp("plugin"):
        text = path.read_text(encoding="utf-8-sig")
        for call in re.finditer(r"^[^\n]*?\b_logger\.(?:Info|Warning|Error|Debug)\(\s*", text, flags=re.M):
            if re.match(r"^\s*//", call.group(0)):
                continue  # commented out
            start = call.end()
            where = f"{RepoSource.rel(path)}:{text[:start].count(chr(10)) + 1}"
            assert text[start] == '"', f"{where}: the message must be a string literal"
            message, end = literal(text, start)
            found.append({"where": where, "format": message, "args": argument_count(text, end)})
    return found


def test_the_parser_reads_dotnets_rules_including_the_bug_it_guards_against():
    assert "lone" in format_problem("version ({1}} skipped", 2)
    assert "argument" in format_problem("{0} and {1}", 1)
    assert "malformed" in format_problem("{0", 1)
    assert format_problem("{{literal}} {0,-5:N1} {1}", 2) is None


def test_finds_the_plugins_log_calls():
    assert len(calls()) > 20


def test_every_message_is_a_valid_format_string_for_its_arguments():
    bad = [f"{c['where']}: {p}" for c in calls() if (p := format_problem(c["format"], c["args"]))]
    assert bad == []
