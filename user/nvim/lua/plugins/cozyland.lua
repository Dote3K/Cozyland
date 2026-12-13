-- Colors follow the cozyland theme, also in editors already open.
-- Delete this file to choose your own colorscheme.
local state = vim.env.XDG_STATE_HOME or vim.fn.expand("~/.local/state")
local plugin = state .. "/cozyland/build/nvim/plugin.lua"
if not vim.uv.fs_stat(plugin) then
  return {}
end
return dofile(plugin)
