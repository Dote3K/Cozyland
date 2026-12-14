#!/usr/bin/env python3
# Asks for one image with the GTK file dialog and prints its path; exits 1 when cancelled.
# usage: pick_image.py [title] [start folder] [--videos]
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk

chosen: list[str] = []


def activate(app: Gtk.Application) -> None:
    app.hold()
    images = Gtk.FileFilter(name="Images")
    images.add_pixbuf_formats()
    if "--videos" in sys.argv:
        images.set_name("Images and videos")
        images.add_mime_type("video/*")
    filters = Gio.ListStore.new(Gtk.FileFilter)
    filters.append(images)
    dialog = Gtk.FileDialog(title=sys.argv[1] if len(sys.argv) > 1 else "Choose an image", modal=True,
                            filters=filters, default_filter=images)
    if len(sys.argv) > 2:
        dialog.set_initial_folder(Gio.File.new_for_path(sys.argv[2]))

    def done(source: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            chosen.append(source.open_finish(result).get_path())
        except GLib.Error:
            pass
        app.release()

    dialog.open(None, None, done)


app = Gtk.Application(application_id="org.cozyland.PickImage", flags=Gio.ApplicationFlags.NON_UNIQUE)
app.connect("activate", activate)
app.run([sys.argv[0]])
if not chosen:
    sys.exit(1)
print(chosen[0])
