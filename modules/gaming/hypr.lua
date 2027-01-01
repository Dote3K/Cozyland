Cozy.bind("SUPER + ALT + G", Cozy.run("gaming.toggle"), "[Utility] gaming mode")

if Cozy.mode("gaming") then
	hl.config({
		animations = { enabled = false },
		decoration = {
			blur = { enabled = false },
			shadow = { enabled = false },
			inactive_opacity = 1.0,
			screen_shader = "",
		},
		general = { gaps_in = 0, gaps_out = 0, allow_tearing = true },
	})
	-- Without animations a looping border starts over on every frame.
	hl.animation({ leaf = "borderangle", enabled = false })
	hl.window_rule({ name = "cozy-gaming-tearing", match = { fullscreen = true }, immediate = true })
end
