local c = Cozy.tokens.colors
local d = Cozy.tokens.deco

local active = Cozy.gradient(c.border_active, 45)
local inactive = Cozy.rgba(c.border_inactive, 0.8)

hl.config({
	general = {
		gaps_in = d.gaps_in,
		gaps_out = d.gaps_out,
		border_size = d.border_size,
		col = { active_border = active, inactive_border = inactive },
		resize_on_border = true,
		layout = "dwindle",
	},
	group = {
		col = { border_active = active, border_inactive = inactive },
	},
	decoration = {
		rounding = d.rounding,
		rounding_power = 2,
		active_opacity = d.active_opacity,
		inactive_opacity = d.inactive_opacity,
		shadow = {
			enabled = d.shadow,
			range = 12,
			render_power = 3,
			color = Cozy.rgba(c.bg_alt, 0.6),
		},
		blur = {
			enabled = d.blur,
			size = 6,
			passes = 3,
			vibrancy = 0.17,
			ignore_opacity = true,
		},
	},
	animations = { enabled = true },
	dwindle = { preserve_split = true },
	misc = {
		force_default_wallpaper = 0,
		disable_hyprland_logo = true,
		disable_splash_rendering = true,
		background_color = Cozy.rgba(c.bg),
	},
})

hl.curve("cozyOut", { type = "bezier", points = { { 0.23, 1 }, { 0.32, 1 } } })
hl.curve("cozyLinear", { type = "bezier", points = { { 0, 0 }, { 1, 1 } } })
hl.curve("cozyAlmostLinear", { type = "bezier", points = { { 0.5, 0.5 }, { 0.75, 1 } } })
hl.curve("cozyQuick", { type = "bezier", points = { { 0.15, 0 }, { 0.1, 1 } } })
hl.curve("cozySpring", { type = "spring", mass = 1, stiffness = 238, damping = 24 })

hl.animation({ leaf = "global", enabled = true, speed = 10, bezier = "default" })
hl.animation({ leaf = "border", enabled = true, speed = 5, bezier = "cozyOut" })
hl.animation({ leaf = "windows", enabled = true, speed = 4.8, spring = "cozySpring" })
hl.animation({ leaf = "windowsIn", enabled = true, speed = 4, spring = "cozySpring", style = "popin 87%" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 1.5, bezier = "cozyLinear", style = "popin 87%" })
hl.animation({ leaf = "fade", enabled = true, speed = 3, bezier = "cozyQuick" })
hl.animation({ leaf = "layers", enabled = true, speed = 3.8, bezier = "cozyOut" })
hl.animation({ leaf = "layersIn", enabled = true, speed = 4, bezier = "cozyOut", style = "fade" })
hl.animation({ leaf = "layersOut", enabled = true, speed = 1.5, bezier = "cozyLinear", style = "fade" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 2, bezier = "cozyAlmostLinear", style = "slide" })
