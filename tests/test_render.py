import tempfile
import unittest
from unittest import mock
from pathlib import Path

from cozy.render import RenderError, environment, render_string, render_tree


class FiltersTest(unittest.TestCase):
    env = environment()

    def r(self, text: str, **ctx: object) -> str:
        return render_string(self.env, text, ctx)

    def test_color_filters(self) -> None:
        c = "#7aa2f7"
        self.assertEqual(self.r("{{ c | strip }}", c=c), "7aa2f7")
        self.assertEqual(self.r("{{ c | rgba(0.5) }}", c=c), "rgba(122, 162, 247, 0.5)")
        self.assertEqual(self.r("{{ c | hypr(1) }}", c=c), "rgba(7aa2f7ff)")
        self.assertEqual(self.r("{{ c | rgb }}", c=c), "122, 162, 247")
        self.assertEqual(self.r("{{ c | mix('#000000', 1) }}", c=c), "#000000")
        self.assertEqual(self.r("{{ '#808080' | lighten(100) }}"), "#ffffff")
        self.assertEqual(self.r("{{ '#808080' | darken(100) }}"), "#000000")

    def test_undefined_is_an_error(self) -> None:
        with self.assertRaisesRegex(RenderError, "colours"):
            self.r("{{ colours.bg }}")


class TreeTest(unittest.TestCase):
    def test_layers_override_and_user_append(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            impl, style, user, out = (root / n for n in ("impl", "style", "user", "out"))
            for d in (impl / "sub", style, user):
                d.mkdir(parents=True)
            (impl / "style.css").write_text("impl {{ x }}")
            (impl / "sub" / "a.txt.j2").write_text("a")
            (style / "style.css").write_text("style {{ x }}")
            (style / "preview.png").write_bytes(b"\x89PNG")
            (user / "user.css").write_text("user")
            render_tree(environment(), [impl, style, user], out, {"x": 1})
            self.assertEqual((out / "style.css").read_text(), "style 1\nuser")
            self.assertEqual((out / "sub" / "a.txt").read_text(), "a")
            self.assertFalse((out / "preview.png").exists())
            self.assertFalse((out / "user.css").exists())


if __name__ == "__main__":
    unittest.main()


class CenteredHeightTest(unittest.TestCase):
    def test_slack_around_the_text_line_is_even(self) -> None:
        from cozy import fontmetrics
        with mock.patch.object(fontmetrics, "vertical_metrics", return_value=(1.02, 0.30)):
            for points in (9, 10, 11, 12, 13):
                for factor in (2.5, 2.91, 3, 3.5):
                    height = fontmetrics.centered_height(points * factor, "Any", points)
                    self.assertEqual((height - fontmetrics.line_height("Any", points)) % 2, 0)
                    self.assertLessEqual(abs(height - points * factor), 1.5)

    def test_unreadable_font_falls_back(self) -> None:
        from cozy import fontmetrics
        missing = mock.Mock(stdout="/nonexistent/cozy-test-font.ttf")
        with mock.patch.object(fontmetrics.subprocess, "run", return_value=missing):
            self.assertEqual(fontmetrics.vertical_metrics.__wrapped__("Any"), fontmetrics.FALLBACK)
