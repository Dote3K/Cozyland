-- Read with dofile, not require, so `:colorscheme cozyland` after an apply picks up the new files.
local dir = "{{ paths.unit }}/lua/cozyland"
local p = dofile(dir .. "/palette.lua")

vim.cmd("highlight clear")
vim.o.background = p.background
vim.g.colors_name = "cozyland"
for group, spec in pairs(dofile(dir .. "/highlights.lua")(p)) do
  vim.api.nvim_set_hl(0, group, spec)
end
for i, color in ipairs(p.ansi) do
  vim.g["terminal_color_" .. (i - 1)] = color
end
