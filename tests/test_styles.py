import struct
import unittest
from pathlib import Path

DOTS = Path(__file__).resolve().parent.parent


class StylePreviewTest(unittest.TestCase):
    def test_every_style_ships_a_preview(self):
        # The menu only shows the preview grid when every style of a role has one.
        missing = [str(d.relative_to(DOTS)) for d in DOTS.glob("components/*/*/styles/*")
                   if d.is_dir() and not (d / "preview.png").exists()]
        self.assertEqual(missing, [])

    def test_previews_fit_the_picker(self):
        # The pickers leave no room above and below a 16:9 picture; a taller one would cover its name.
        for path in [*DOTS.glob("components/*/*/styles/*/preview.png"), *DOTS.glob("themes/*/preview.png")]:
            width, height = struct.unpack(">II", path.read_bytes()[16:24])
            with self.subTest(preview=str(path.relative_to(DOTS))):
                self.assertAlmostEqual(width / height, 16 / 9, delta=0.02)


if __name__ == "__main__":
    unittest.main()
