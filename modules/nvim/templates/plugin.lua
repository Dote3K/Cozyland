-- Loaded by ~/.config/nvim/lua/plugins/cozyland.lua; cozy renders it again on every apply.
-- [vars] nvim.colorscheme picks a stock colorscheme instead of the one built from the theme.
local custom = {% if nvim.get("colorscheme") %}"{{ nvim.colorscheme }}"{% else %}nil{% endif %}
local border = "single"

-- cozy calls this through each running editor's server socket after an apply.
_G.cozyland_reload = function()
  vim.schedule(function()
    if vim.g.colors_name == "cozyland" then
      vim.cmd.colorscheme("cozyland")
    end
  end)
end

return {
  {
    dir = "{{ paths.unit }}",
    name = "cozyland",
    lazy = false,
    priority = 1000,
    init = function()
      vim.o.winborder = border
    end,
  },
  { "LazyVim/LazyVim", opts = { colorscheme = custom or "cozyland" } },
{% if nvim.get("colorscheme", "").startswith("rose-pine") %}  { "rose-pine/neovim", name = "rose-pine", lazy = true },
{% elif nvim.get("colorscheme", "").startswith("gruvbox") %}  { "ellisonleao/gruvbox.nvim", lazy = true },
{% endif %}
  -- cozy's look: square corners and a flat statusline.
  {
    "nvim-lualine/lualine.nvim",
    opts = function(_, opts)
      opts.options.theme = custom and "auto" or "cozyland"
      opts.options.section_separators = ""
      opts.options.component_separators = ""
    end,
  },
  {
    "folke/noice.nvim",
    opts = {
      views = {
        cmdline_popup = { border = { style = border } },
        popupmenu = { border = { style = border } },
        confirm = { border = { style = border } },
        popup = { border = { style = border } },
        hover = { border = { style = border, padding = { 0, 1 } } },
      },
    },
  },
  { "folke/which-key.nvim", opts = { win = { border = border } } },
  {
    "saghen/blink.cmp",
    opts = {
      completion = { menu = { border = border }, documentation = { window = { border = border } } },
      signature = { window = { border = border } },
    },
  },
  { "mason-org/mason.nvim", opts = { ui = { border = border } } },
}
