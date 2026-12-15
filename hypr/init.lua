local home = os.getenv("HOME")

local function xdg(var, fallback)
	local value = os.getenv(var)
	if value and value ~= "" then
		return value
	end
	return home .. fallback
end

local root = assert(debug.getinfo(1, "S").source:match("^@(.+)/hypr/init%.lua$"), "cozyland: init.lua must be loaded from a file")

Cozy = {
	root = root,
	-- The CLI validates a new build by pointing COZY_BUILD at it before swapping it in.
	build = rawget(_G, "COZY_BUILD") or (xdg("XDG_STATE_HOME", "/.local/state") .. "/cozyland/build"),
	warnings = {},
}

local state = Cozy.build:match("^(.*)/[^/]+$")
local modes_ok, modes = pcall(dofile, state .. "/modes.lua")
Cozy.modes = modes_ok and type(modes) == "table" and modes or {}

local ok, data = pcall(dofile, Cozy.build .. "/resolved.lua")
if not ok or type(data) ~= "table" then
	data = dofile(root .. "/hypr/core/fallback.lua")
	Cozy.fallback = true
end
for key, value in pairs(data) do
	Cozy[key] = value
end

dofile(root .. "/hypr/lib.lua")

for _, name in ipairs({ "looknfeel", "input", "binds", "rules" }) do
	Cozy.load_file(root .. "/hypr/core/" .. name)
end
for _, path in ipairs(Cozy.load or {}) do
	Cozy.load_file(path)
end

-- One popup at a time: a menu, panel or power menu opening closes whichever other one is open.
local open_popups = {}
local function popup_index(layer)
	-- Hyprland passes an HL.LayerSurface userdata.
	local ok, namespace = pcall(function()
		return layer.namespace
	end)
	if not ok then
		return nil
	end
	for i, popup in ipairs(Cozy.popups or {}) do
		for _, name in ipairs(popup.namespaces) do
			if name == namespace then
				return i
			end
		end
	end
end
local function close_popups(keep, only_window_sensitive)
	for i in pairs(open_popups) do
		local popup = Cozy.popups[i]
		if i ~= keep and (not only_window_sensitive or popup.close_on_window) then
			open_popups[i] = nil
			hl.exec_cmd(popup.close)
		end
	end
end
hl.on("layer.opened", function(layer)
	local index = popup_index(layer)
	if index then
		close_popups(index, false)
		open_popups[index] = true
	end
end)
hl.on("layer.closed", function(layer)
	local index = popup_index(layer)
	if index then
		open_popups[index] = nil
	end
end)
hl.on("window.open", function()
	close_popups(nil, true)
end)

-- A click outside every open popup closes them; the click still reaches whatever was under the cursor.
local function inside_popup(x, y)
	for i in pairs(open_popups) do
		for _, name in ipairs(Cozy.popups[i].namespaces) do
			for _, layer in ipairs(hl.get_layers()) do
				if layer.namespace == name and x >= layer.x and x < layer.x + layer.w and y >= layer.y and y < layer.y + layer.h then
					return true
				end
			end
		end
	end
	return false
end
local function click_outside()
	if next(open_popups) == nil then
		return
	end
	local cursor = hl.get_cursor_pos()
	if cursor and not inside_popup(cursor.x, cursor.y) then
		close_popups(nil, false)
	end
end
for _, button in ipairs({ "mouse:272", "mouse:273" }) do
	Cozy.bind(button, click_outside, "[Menu] click outside a popup to close it", { non_consuming = true })
end

hl.on("hyprland.start", function()
	-- uwsm-app hands launches to this daemon; started now, the first app opened later does not wait a second for it.
	hl.exec_cmd("systemctl --user start wayland-wm-app-daemon.service")
	for _, service in ipairs(Cozy.services or {}) do
		Cozy.start_service(service.name, service.command)
	end
	hl.exec_cmd(root .. "/bin/cozy startup")

	if not hl.version():match("^0%.57%.") then
		Cozy.warn("built for Hyprland 0.57, running " .. hl.version())
	end
	if Cozy.fallback then
		hl.exec_cmd(root .. "/bin/cozy apply")
	end
	for _, message in ipairs(Cozy.warnings) do
		hl.notification.create({ text = "cozyland: " .. message, timeout = 8000, color = "rgb(e0af68)" })
	end
end)
