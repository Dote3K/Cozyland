import json
import re
from typing import Any

_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/|[{}\[\],:]|[^\s{}\[\],:"/]+', re.S)


def set_key(text: str, key: str, value: Any) -> str | None:
    """Set a top-level key and keep comments and layout; None when the text is not an object."""
    tokens = [m for m in _TOKEN.finditer(text) if not m[0].startswith(("//", "/*"))]
    if not tokens or tokens[0][0] != "{":
        return None
    new = json.dumps(value)
    depth, i = 0, 0
    while i < len(tokens):
        token = tokens[i][0]
        if depth == 1 and token.startswith('"') and i + 2 < len(tokens) and tokens[i + 1][0] == ":":
            end = _value_end(tokens, i + 2)
            if json.loads(token) == key:
                return text[:tokens[i + 2].start()] + new + text[tokens[end].end():]
            i = end + 1
            continue
        depth += {"{": 1, "[": 1, "}": -1, "]": -1}.get(token, 0)
        i += 1
    start = tokens[0].end()
    comma = "," if len(tokens) > 1 and tokens[1][0] != "}" else ""
    return f"{text[:start]}\n  {json.dumps(key)}: {new}{comma}{text[start:]}"


def _value_end(tokens: list[re.Match[str]], i: int) -> int:
    depth = 0
    while i < len(tokens):
        depth += {"{": 1, "[": 1, "}": -1, "]": -1}.get(tokens[i][0], 0)
        if depth <= 0:
            return i
        i += 1
    return len(tokens) - 1
