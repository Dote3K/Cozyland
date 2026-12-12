-- Defaults until the component system generates actions; resolved actions win.
local defaults = {
	["terminal.open"] = Cozy.launch("kitty"),
	["files.open"] = Cozy.launch("thunar"),
	["browser.open"] = Cozy.launch('"$(xdg-settings get default-web-browser)"'),
	["sysmonitor.open"] = Cozy.launch("kitty -e btop"),
	["launcher.drun"] = "rofi -show drun -run-command 'uwsm app -- {cmd}'",
	["powermenu.open"] = "wlogout",
	["session.logout"] = "uwsm stop",
	["audio.up"] = "wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+",
	["audio.down"] = "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-",
	["audio.mute"] = "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle",
	["audio.mic_mute"] = "wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle",
	["brightness.up"] = "brightnessctl -e4 -n2 set 5%+",
	["brightness.down"] = "brightnessctl -e4 -n2 set 5%-",
	["media.play_pause"] = "playerctl play-pause",
	["media.next"] = "playerctl next",
	["media.prev"] = "playerctl previous",
	["keyboard.next_layout"] = "hyprctl switchxkblayout all next",
}

Cozy.actions = setmetatable(Cozy.actions or {}, { __index = defaults })
