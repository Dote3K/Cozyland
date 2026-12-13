from typing import Any

from .model import contrast, to_rgb


def grade(ratio: float) -> str:
    if ratio >= 7:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3:
        return "AA large / UI"
    return "fails"


def swatch(color: str, ansi: bool) -> str:
    if not ansi:
        return ""
    r, g, b = to_rgb(color)
    return f"\033[48;2;{r};{g};{b}m    \033[0m "


def table(title: str, colors: dict[str, Any], bg: str, ansi: bool) -> str:
    rows = [title]
    width = max((len(k) for k in colors), default=0)
    for name, value in colors.items():
        values = value if isinstance(value, list) else [value]
        if name == "ansi":
            rows.append(f"  {name:<{width}}  " + "".join(swatch(v, ansi).rstrip() or v + " " for v in values))
            continue
        first = values[0]
        extra = " ".join(values[1:])
        rows.append(f"  {swatch(first, ansi)}{name:<{width}}  {first}  {contrast(first, bg):5.2f}{'  ' + extra if extra else ''}")
    return "\n".join(rows)
