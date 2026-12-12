local bind, run = Cozy.bind, Cozy.run
local hw = { locked = true, repeating = true }

bind("SUPER + Q", hl.dsp.window.close(), "[Window] close")
bind("ALT + F4", hl.dsp.window.close(), "[Window] close")
bind("SUPER + W", hl.dsp.window.float({ action = "toggle" }), "[Window] toggle float")
bind("SUPER + J", hl.dsp.layout("togglesplit"), "[Window] toggle split")
bind("SUPER + G", hl.dsp.group.toggle(), "[Window] toggle group")
bind("SUPER + CTRL + H", hl.dsp.group.prev(), "[Window] previous in group")
bind("SUPER + CTRL + L", hl.dsp.group.next(), "[Window] next in group")
bind("SHIFT + F11", hl.dsp.window.fullscreen(), "[Window] toggle fullscreen")
bind("SUPER + SHIFT + F", hl.dsp.window.pin(), "[Window] toggle pin")
bind("ALT + Tab", hl.dsp.window.cycle_next(), "[Window] next window")
bind("SUPER + mouse:272", hl.dsp.window.drag(), "[Window] drag to move", { mouse = true })
bind("SUPER + mouse:273", hl.dsp.window.resize(), "[Window] drag to resize", { mouse = true })

local directions = { Left = "left", Right = "right", Up = "up", Down = "down" }
local steps = { Left = { -30, 0 }, Right = { 30, 0 }, Up = { 0, -30 }, Down = { 0, 30 } }
for key, dir in pairs(directions) do
	bind("SUPER + " .. key, hl.dsp.focus({ direction = dir }), "[Window] focus " .. dir)
	bind(
		"SUPER + SHIFT + " .. key,
		hl.dsp.window.resize({ x = steps[key][1], y = steps[key][2], relative = true }),
		"[Window] resize " .. dir,
		{ repeating = true }
	)
	bind("SUPER + CTRL + SHIFT + " .. key, hl.dsp.window.move({ direction = dir }), "[Window] move " .. dir)
end

bind("SUPER + Delete", run("session.logout"), "[Session] log out")
bind("CTRL + ALT + Delete", run("powermenu.open"), "[Session] power menu")
bind("SUPER + L", run("session.lock"), "[Session] lock screen")

bind("SUPER + T", run("terminal.open"), "[Apps] terminal")
bind("SUPER + E", run("files.open"), "[Apps] file manager")
bind("SUPER + B", run("browser.open"), "[Apps] web browser")
bind("CTRL + SHIFT + Escape", run("sysmonitor.open"), "[Apps] system monitor")
bind("SUPER + A", run("launcher.drun"), "[Menu] application launcher")
bind("SUPER + Space", run("menu.open"), "[Menu] cozyland menu")
bind("SUPER + Tab", run("launcher.window"), "[Menu] window switcher")
bind("SUPER + slash", run("keybinds.show"), "[Menu] keybind cheat sheet")
bind("SUPER + N", run("notifications.toggle"), "[Menu] notification center")
bind("SUPER + ALT + right", run("wallpaper.next"), "[Theme] next wallpaper")
bind("SUPER + ALT + left", run("wallpaper.prev"), "[Theme] previous wallpaper")
bind("SUPER + SHIFT + W", run("menu.wallpaper"), "[Theme] choose wallpaper")
bind("SUPER + SHIFT + T", run("menu.theme"), "[Theme] choose theme")

bind("XF86AudioRaiseVolume", run("audio.up"), "[Hardware] volume up", hw)
bind("XF86AudioLowerVolume", run("audio.down"), "[Hardware] volume down", hw)
bind("XF86AudioMute", run("audio.mute"), "[Hardware] mute output", { locked = true })
bind("XF86AudioMicMute", run("audio.mic_mute"), "[Hardware] mute microphone", { locked = true })
bind("XF86MonBrightnessUp", run("brightness.up"), "[Hardware] brightness up", hw)
bind("XF86MonBrightnessDown", run("brightness.down"), "[Hardware] brightness down", hw)
bind("XF86AudioPlay", run("media.play_pause"), "[Hardware] play or pause", { locked = true })
bind("XF86AudioPause", run("media.play_pause"), "[Hardware] play or pause", { locked = true })
bind("XF86AudioNext", run("media.next"), "[Hardware] next track", { locked = true })
bind("XF86AudioPrev", run("media.prev"), "[Hardware] previous track", { locked = true })
bind("SUPER + K", run("keyboard.next_layout"), "[Hardware] next keyboard layout")

for i = 1, 10 do
	local key = tostring(i % 10)
	bind("SUPER + " .. key, hl.dsp.focus({ workspace = i }), "[Workspace] go to " .. i)
	bind("SUPER + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }), "[Workspace] move window to " .. i)
	bind(
		"SUPER + ALT + " .. key,
		hl.dsp.window.move({ workspace = i, follow = false }),
		"[Workspace] move window to " .. i .. " silently"
	)
end
bind("SUPER + CTRL + Right", hl.dsp.focus({ workspace = "r+1" }), "[Workspace] next")
bind("SUPER + CTRL + Left", hl.dsp.focus({ workspace = "r-1" }), "[Workspace] previous")
bind("SUPER + CTRL + Down", hl.dsp.focus({ workspace = "empty" }), "[Workspace] nearest empty")
bind("SUPER + mouse_down", hl.dsp.focus({ workspace = "e+1" }), "[Workspace] next existing")
bind("SUPER + mouse_up", hl.dsp.focus({ workspace = "e-1" }), "[Workspace] previous existing")
bind("SUPER + S", hl.dsp.workspace.toggle_special(), "[Workspace] toggle scratchpad")
bind("SUPER + SHIFT + S", hl.dsp.window.move({ workspace = "special" }), "[Workspace] move window to scratchpad")
bind(
	"SUPER + ALT + S",
	hl.dsp.window.move({ workspace = "special", follow = false }),
	"[Workspace] move window to scratchpad silently"
)
