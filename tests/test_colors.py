import unittest

from cozy.colors import nearest_accent


class AccentTest(unittest.TestCase):
    def test_picks_the_closest_named_hue(self) -> None:
        self.assertEqual(nearest_accent("#7aa2f7"), "blue")
        self.assertEqual(nearest_accent("#bb9af7"), "purple")
        self.assertEqual(nearest_accent("#9ece6a"), "green")

    def test_greys_map_to_slate(self) -> None:
        self.assertEqual(nearest_accent("#888899"), "slate")


if __name__ == "__main__":
    unittest.main()
