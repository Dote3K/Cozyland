hl.window_rule({
	name = "cozy-suppress-maximize",
	match = { class = ".*" },
	suppress_event = "maximize",
})

hl.window_rule({
	name = "cozy-xwayland-drag",
	match = { class = "^$", title = "^$", xwayland = true, float = true, fullscreen = false, pin = false },
	no_focus = true,
})

hl.window_rule({
	name = "cozy-float-utilities",
	match = {
		class = [[^(org\.pulseaudio\.pavucontrol|pavucontrol|blueman-manager|nm-connection-editor|nwg-displays|xdg-desktop-portal-gtk)$]],
	},
	float = true,
	center = true,
	size = "60% 60%",
})

hl.window_rule({
	name = "cozy-float-dialogs",
	match = { title = "^(Open File|Save File|Open Folder|Save As|Select a File|Choose Files).*$" },
	float = true,
	center = true,
})

hl.window_rule({
	name = "cozy-pip",
	match = { title = "^(Picture-in-Picture|Picture in picture)$" },
	float = true,
	pin = true,
	keep_aspect_ratio = true,
})
