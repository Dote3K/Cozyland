-- Loaded by ~/.config/nvim/lua/plugins/cozyland.lua; cozy renders it again on every apply.
local colors_file = "{{ paths.unit }}/colors.lua"

local function apply()
  local ok, colors = pcall(dofile, colors_file)
  if not ok then
    vim.cmd.colorscheme("habamax")
    return
  end
  vim.o.background = colors.background
  if colors.colorscheme and pcall(vim.cmd.colorscheme, colors.colorscheme) then
    return
  end
  require("mini.base16").setup({ palette = colors.base16 })
  vim.g.colors_name = "cozyland"
end

-- cozy calls this through each running editor's server socket after an apply.
_G.cozyland_reload = function()
  vim.schedule(function()
    vim.cmd("highlight clear")
    apply()
  end)
end

-- tokyonight and catppuccin already come with LazyVim.
return {
  { "rose-pine/neovim", name = "rose-pine", lazy = true },
  { "ellisonleao/gruvbox.nvim", lazy = true },
  { "nvim-mini/mini.base16", lazy = true },
  { "LazyVim/LazyVim", opts = { colorscheme = apply } },
}
