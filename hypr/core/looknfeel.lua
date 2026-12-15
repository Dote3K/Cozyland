local c = Cozy.tokens.colors
local d = Cozy.tokens.deco

local active = d.border_style == "solid" and Cozy.rgba(c.border_active_first) or Cozy.gradient(c.border_active, d.border_angle)
local inactive = Cozy.rgba(c.border_inactive, 0.8)
local shader = d.shader ~= "none" and (Cozy.root .. "/hypr/shaders/" .. d.shader .. ".frag") or ""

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
			range = d.shadow_range,
			render_power = 3,
			color = Cozy.rgba(d.shadow_color, d.shadow_opacity),
		},
		blur = {
			enabled = d.blur,
			size = d.blur_size,
			passes = d.blur_passes,
			variant = d.blur_style,
			vibrancy = 0.17,
			ignore_opacity = true,
		},
		screen_shader = shader,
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
hl.curve("cozyAccel", { type = "bezier", points = { { 0.3, 0 }, { 0.8, 0.15 } } })
hl.curve("cozyEase", { type = "bezier", points = { { 0.33, 1 }, { 0.68, 1 } } })
hl.curve("cozyBounce", { type = "spring", mass = 1, stiffness = 200, damping = 17 })

-- Each theme picks how the desktop moves; every preset keeps the same leaves so nothing is left at Hyprland's default.
-- Things move only part of the way while fading: a full slide jumps 100px+ a frame at 60Hz.
-- The fade has its own leaf, so opacity can ease in evenly while the motion stays short.
local presets = {
	smooth = {
		windows = { speed = 4.8, spring = "cozySpring" },
		windowsIn = { speed = 4, spring = "cozySpring", style = "popin 87%" },
		windowsOut = { speed = 1.5, bezier = "cozyLinear", style = "popin 87%" },
		fade = { speed = 3, bezier = "cozyQuick" },
		layersIn = { speed = 2.5, bezier = "cozyEase", style = "fade" },
		layersOut = { speed = 1.5, bezier = "cozyAccel", style = "fade" },
		fadeLayersIn = { speed = 2, bezier = "cozyEase" },
		fadeLayersOut = { speed = 1.5, bezier = "cozyAccel" },
		workspaces = { speed = 3, bezier = "cozyEase", style = "slidefade 20%" },
	},
	snappy = {
		windows = { speed = 2.5, bezier = "cozyQuick" },
		windowsIn = { speed = 2, bezier = "cozyQuick", style = "popin 95%" },
		windowsOut = { speed = 1.2, bezier = "cozyLinear", style = "popin 95%" },
		fade = { speed = 1.5, bezier = "cozyQuick" },
		layersIn = { speed = 2, bezier = "cozyQuick", style = "fade" },
		layersOut = { speed = 1, bezier = "cozyLinear", style = "fade" },
		fadeLayersIn = { speed = 1.5, bezier = "cozyQuick" },
		fadeLayersOut = { speed = 1, bezier = "cozyLinear" },
		workspaces = { speed = 2, bezier = "cozyEase", style = "slidefade 15%" },
	},
	-- Springs that settle with one small overshoot; a lower damping reads as wobble rather than bounce.
	bouncy = {
		windows = { speed = 5, spring = "cozyBounce" },
		windowsIn = { speed = 5, spring = "cozyBounce", style = "popin 80%" },
		windowsOut = { speed = 2, bezier = "cozyOut", style = "popin 85%" },
		fade = { speed = 3, bezier = "cozyQuick" },
		layersIn = { speed = 4, spring = "cozyBounce", style = "popin 90%" },
		layersOut = { speed = 2, bezier = "cozyOut", style = "fade" },
		fadeLayersIn = { speed = 2.5, bezier = "cozyEase" },
		fadeLayersOut = { speed = 1.5, bezier = "cozyAccel" },
		workspaces = { speed = 4, spring = "cozySpring", style = "slide" },
	},
	-- Long ease-out tails without a slide across the screen: calm, and never a stutter on a big monitor.
	gentle = {
		windows = { speed = 5, bezier = "cozyOut" },
		windowsIn = { speed = 4.5, bezier = "cozyOut", style = "popin 92%" },
		windowsOut = { speed = 2.5, bezier = "cozyOut", style = "popin 92%" },
		fade = { speed = 4, bezier = "cozyOut" },
		layersIn = { speed = 4, bezier = "cozyOut", style = "fade" },
		layersOut = { speed = 2.5, bezier = "cozyOut", style = "fade" },
		fadeLayersIn = { speed = 4, bezier = "cozyOut" },
		fadeLayersOut = { speed = 2.5, bezier = "cozyOut" },
		workspaces = { speed = 4, bezier = "cozyOut", style = "slidefade 8%" },
	},
}

hl.animation({ leaf = "global", enabled = true, speed = 10, bezier = "default" })
hl.animation({ leaf = "border", enabled = true, speed = 5, bezier = "cozyOut" })
hl.animation({ leaf = "layers", enabled = true, speed = 3.8, bezier = "cozyOut" })
for leaf, spec in pairs(presets[d.animation] or presets.smooth) do
	hl.animation({ leaf = leaf, enabled = true, speed = spec.speed, bezier = spec.bezier, spring = spec.spring, style = spec.style })
end
if d.border_style == "animated" then
	hl.animation({ leaf = "borderangle", enabled = true, speed = 60, bezier = "cozyLinear", style = "loop" })
end

-- Translucent themes frost what is behind their bars and panels; the alpha floor keeps clear margins unblurred.
if d.blur and d.panel_opacity < 1 then
	-- GTK4 surfaces (the control center) ask for blur themselves through CSS backdrop-filter, which overrides any layer rule.
	for _, namespace in ipairs({ "waybar", "rofi", "swaync-control-center", "swaync-notification-window", "swayosd" }) do
		hl.layer_rule({ name = "cozy-frost-" .. namespace, match = { namespace = "^" .. namespace .. "$" }, blur = true, ignore_alpha = 0.2 })
	end
end
