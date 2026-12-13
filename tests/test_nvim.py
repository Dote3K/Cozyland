import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cozy.apply import plan, render
from cozy.paths import Paths
from cozy.themecheck import shipped

ROOT = Path(__file__).resolve().parents[1]
# Calls the highlight builder outside nvim and fails on any color that is not #rrggbb, e.g. a misspelled role.
CHECK = """
local dir = os.getenv("NVIM_BUILD")
local p = dofile(dir .. "/lua/cozyland/palette.lua")
local count = 0
for group, spec in pairs(dofile(dir .. "/lua/cozyland/highlights.lua")(p)) do
  count = count + 1
  if not spec.link then
    local any = false
    for key, value in pairs(spec) do
      any = true
      if key == "fg" or key == "bg" or key == "sp" then
        assert(type(value) == "string" and value:match("^#%x%x%x%x%x%x$"), group .. "." .. key .. " = " .. tostring(value))
      end
    end
    assert(any, group .. " is empty")
  end
end
print(count)
"""
LUA_FILES = ("plugin.lua", "colors/cozyland.lua", "lua/cozyland/palette.lua", "lua/cozyland/highlights.lua",
             "lua/lualine/themes/cozyland.lua")


@unittest.skipUnless(shutil.which("luajit"), "luajit not installed")
class NvimThemeTest(unittest.TestCase):
    def build(self, config: str) -> tuple[Path, tempfile.TemporaryDirectory]:
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        paths = Paths(dots=ROOT, config=root / "config", state=root / "state", cache=root / "cache", hypr_config=root / "hypr")
        paths.config.mkdir()
        paths.user_config.write_text(config)
        with mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": ""}):
            render(paths, plan(paths, check_packages=lambda names: set()))
        [nvim] = paths.state.glob("build.*/nvim")
        return nvim, tmp

    def lua(self, *args: str, env: dict[str, str] | None = None) -> str:
        return subprocess.run(["luajit", *args], check=True, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, env={**os.environ, **(env or {})}).stdout

    def test_every_theme_builds_a_complete_colorscheme(self) -> None:
        for theme_dir in shipped(ROOT):
            with self.subTest(theme=theme_dir.name):
                nvim, tmp = self.build(f'theme = "{theme_dir.name}"\n')
                with tmp:
                    for name in LUA_FILES:
                        self.lua("-bl", str(nvim / name), "/dev/null")
                    self.assertGreater(int(self.lua("-e", CHECK, env={"NVIM_BUILD": str(nvim)})), 200)
                    self.assertIn('colorscheme = custom or "cozyland"', (nvim / "plugin.lua").read_text())

    def test_a_stock_colorscheme_can_be_chosen(self) -> None:
        nvim, tmp = self.build('theme = "rosepine"\n[vars.nvim]\ncolorscheme = "rose-pine-moon"\n')
        with tmp:
            plugin = (nvim / "plugin.lua").read_text()
            self.assertIn('local custom = "rose-pine-moon"', plugin)
            self.assertIn('"rose-pine/neovim"', plugin)


if __name__ == "__main__":
    unittest.main()
