import unittest
from pathlib import Path

DOTS = Path(__file__).resolve().parent.parent


class StylePreviewTest(unittest.TestCase):
    def test_every_style_ships_a_preview(self):
        # The menu only shows the preview grid when every style of a role has one.
        missing = [str(d.relative_to(DOTS)) for d in DOTS.glob("components/*/*/styles/*")
                   if d.is_dir() and not (d / "preview.png").exists()]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
