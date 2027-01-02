import os
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

from cozy.tokens import resolve_tokens

ROOT = Path(__file__).resolve().parents[1]
LUA = shutil.which("lua")

DUMP = """
local t = dofile(arg[1]).tokens
for _, ns in ipairs({ "colors", "deco" }) do
  for k, v in pairs(t[ns]) do
    if type(v) == "table" then v = table.concat(v, ",") end
    print(ns .. "." .. k .. "=" .. tostring(v))
  end
end
"""


def _as_text(value: object) -> str:
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, list):
        return ",".join(value)
    return str(value)


class FallbackTest(unittest.TestCase):
    @unittest.skipUnless(LUA, "lua not installed")
    def test_fallback_matches_tokyonight(self) -> None:
        theme = resolve_tokens(tomllib.loads((ROOT / "themes/tokyonight/theme.toml").read_text()), {})
        out = subprocess.run(
            [LUA, "-", str(ROOT / "hypr/core/fallback.lua")], input=DUMP, text=True, capture_output=True, check=True
        ).stdout
        for line in out.splitlines():
            key, value = line.split("=", 1)
            ns, name = key.split(".")
            self.assertEqual(value, _as_text(theme[ns][name]), key)
        self.assertEqual({line.split("=")[0] for line in out.splitlines() if line.startswith("deco.")},
                         {f"deco.{name}" for name in theme["deco"]})

    @unittest.skipUnless(shutil.which("Hyprland"), "Hyprland not installed")
    def test_hyprland_accepts_the_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "hyprland.lua"
            config.write_text(f'COZY_BUILD = "{tmp}/missing"\nrequire("{ROOT}/hypr/init")\nassert(Cozy.fallback)\n')
            result = subprocess.run(["Hyprland", "--verify-config", "-c", str(config)], capture_output=True, text=True,
                                    env={**os.environ, "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", tmp)})
        self.assertEqual(result.returncode, 0, result.stdout[-600:])


if __name__ == "__main__":
    unittest.main()
