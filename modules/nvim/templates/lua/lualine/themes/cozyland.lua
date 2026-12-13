-- lualine runs this again on every ColorScheme event, so it always reads the current palette.
local p = dofile("{{ paths.unit }}/lua/cozyland/palette.lua")
local u, c = p.ui, p.c

local function mode(name)
  return {
    a = { fg = u["on_mode_" .. name], bg = u["mode_" .. name], gui = "bold" },
    b = { fg = c.fg, bg = u.cursorline },
    c = { fg = u.statusline_fg, bg = u.statusline },
  }
end

return {
  normal = mode("normal"),
  insert = mode("insert"),
  visual = mode("visual"),
  replace = mode("replace"),
  command = mode("command"),
  terminal = mode("terminal"),
  inactive = {
    a = { fg = c.fg_subtle, bg = u.statusline },
    b = { fg = c.fg_subtle, bg = u.statusline },
    c = { fg = c.fg_subtle, bg = u.statusline },
  },
}
