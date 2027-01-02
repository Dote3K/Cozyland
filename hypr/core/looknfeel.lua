local c = Cozy.tokens.colors
local d = Cozy.tokens.deco

local active = d.border_style == "solid" and Cozy.rgba(c.border_active_first) or Cozy.gradient(c.border_active, d.border_angle)
local inactive = Cozy.gradient(c.border_inactive_gradient or c.border_inactive, d.border_angle, 0.8)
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
			render_power = d.shadow_power,
			color = Cozy.rgba(d.shadow_color, d.shadow_opacity),
		},
		blur = {
			enabled = d.blur,
			popups = true,
			size = d.blur_size,
			passes = d.blur_passes,
			variant = d.blur_style,
			vibrancy = 0.17,
			ignore_opacity = true,
		},
		screen_shader = shader,
	},
	animations = { enabled = true },
	-- X11 apps are otherwise drawn at 1x and stretched, which blurs them on scaled monitors.
	xwayland = { force_zero_scaling = true },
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
-- Only windows opened while this leaf is on can loop, so a still border runs one turn too short to see.
-- Otherwise a switch to a turning one would leave every open window still.
local function turn_border(on)
	hl.animation({ leaf = "borderangle", enabled = true, speed = on and 100 or 0.1, bezier = "cozyLinear", style = on and "loop" or "once" })
end

-- A turning border redraws the screen without pause, so it rests on battery,
-- and while animations are off, when it would start over on every frame.
local function may_turn()
	return hl.get_config("animations.enabled") and not Cozy.on_battery()
end

if d.border_style == "animated" then
	local turning = may_turn()
	turn_border(turning)
	local function watch()
		hl.timer(function()
			if may_turn() ~= turning then
				turning = not turning
				turn_border(turning)
			end
		end, { timeout = 5000, type = "repeat" })
	end
	-- Hyprland crashes on a timer made before it runs, which is at login and under --verify-config.
	if #hl.get_monitors() > 0 then
		watch()
	else
		hl.on("hyprland.start", watch)
	end
else
	turn_border(false)
end

-- Frost what is behind translucent bars and panels; the alpha floor keeps clear margins unblurred.
-- GTK4 surfaces (control center, swaync, swayosd) ask for blur themselves through CSS backdrop-filter.
if d.blur then
	-- Some launcher styles are translucent in every theme, so rofi does not wait for a translucent one.
	for _, namespace in ipairs(d.panel_opacity < 1 and { "waybar", "rofi" } or { "rofi" }) do
		hl.layer_rule({ name = "cozy-frost-" .. namespace, match = { namespace = "^" .. namespace .. "$" }, blur = true, ignore_alpha = 0.2 })
	end
end
