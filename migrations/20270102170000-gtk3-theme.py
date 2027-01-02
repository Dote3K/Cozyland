from cozy.inject import MARKER_TEXT


def migrate(paths) -> None:
    # The user's stylesheet beats the GTK theme, so the old import would freeze open apps on old colors.
    file = paths.hypr_config.parent / "gtk-3.0" / "gtk.css"
    if not file.exists():
        return
    lines = file.read_text().splitlines()
    marker = f"/* {MARKER_TEXT} */"
    if marker not in lines:
        return
    at = lines.index(marker)
    rest = lines[:at] + lines[at + 2:]
    if any(line.strip() for line in rest):
        file.write_text("\n".join(rest).lstrip("\n") + "\n")
    else:
        file.unlink()
