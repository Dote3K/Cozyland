import shutil
import subprocess
import unittest

from cozy.luaser import to_lua_module

LUA = shutil.which("lua")


class LuaSerializerTest(unittest.TestCase):
    sample = {
        "theme": 'quote " and \\ backslash\nnewline',
        "deco": {"rounding": 10, "opacity": 0.95, "blur": True},
        "border": ["#7aa2f7", "#bb9af7"],
        "empty": [],
        "weird-key": 1,
        "end": 2,
    }

    @unittest.skipUnless(LUA, "lua not installed")
    def test_round_trips_through_lua(self) -> None:
        script = to_lua_module(self.sample).replace("return ", "local t = ", 1) + (
            'assert(t.theme == "quote \\" and \\\\ backslash\\nnewline")\n'
            "assert(t.deco.rounding == 10 and t.deco.opacity == 0.95 and t.deco.blur == true)\n"
            'assert(t.border[2] == "#bb9af7" and #t.empty == 0)\n'
            'assert(t["weird-key"] == 1 and t["end"] == 2)\n'
        )
        result = subprocess.run([LUA, "-"], input=script, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_unsupported_values(self) -> None:
        with self.assertRaises(TypeError):
            to_lua_module({"x": object()})
        with self.assertRaises(ValueError):
            to_lua_module({"x": float("nan")})


if __name__ == "__main__":
    unittest.main()
