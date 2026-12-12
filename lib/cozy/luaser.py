import math
import re
from typing import Any

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
KEYWORDS = frozenset(
    "and break do else elseif end false for function global goto if in local nil not or repeat return then true until while".split()
)


def _string(value: str) -> str:
    out = []
    for ch in value:
        if ch in '\\"':
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\n")
        elif ord(ch) < 32 or ord(ch) == 127:
            out.append(f"\\{ord(ch):03d}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _key(key: Any) -> str:
    if isinstance(key, str) and IDENTIFIER.match(key) and key not in KEYWORDS:
        return key
    return f"[{to_lua(key)}]"


def to_lua(value: Any, indent: int = 0) -> str:
    pad = "\t" * (indent + 1)
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"cannot serialize {value!r} to Lua")
        return repr(value)
    if isinstance(value, str):
        return _string(value)
    if isinstance(value, (list, tuple)):
        if not value:
            return "{}"
        items = ",\n".join(pad + to_lua(v, indent + 1) for v in value)
        return "{\n" + items + ",\n" + "\t" * indent + "}"
    if isinstance(value, dict):
        if not value:
            return "{}"
        items = ",\n".join(f"{pad}{_key(k)} = {to_lua(v, indent + 1)}" for k, v in value.items())
        return "{\n" + items + ",\n" + "\t" * indent + "}"
    raise TypeError(f"cannot serialize {type(value).__name__} to Lua")


def to_lua_module(value: Any) -> str:
    return "return " + to_lua(value) + "\n"
