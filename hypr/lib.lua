function Cozy.warn(message)
	table.insert(Cozy.warnings, message)
end

function Cozy.load_file(path)
	local ok, err = pcall(require, path)
	if not ok then
		Cozy.warn("could not load " .. path .. ": " .. tostring(err))
	end
end

function Cozy.rgba(hex, alpha)
	local a = math.floor((alpha or 1) * 255 + 0.5)
	return ("rgba(%s%02x)"):format(hex:sub(2), a)
end

function Cozy.gradient(colors, angle, alpha)
	if type(colors) == "string" then
		return Cozy.rgba(colors, alpha)
	end
	if #colors == 1 then
		return Cozy.rgba(colors[1], alpha)
	end
	local out = {}
	for i, color in ipairs(colors) do
		out[i] = Cozy.rgba(color, alpha)
	end
	return { colors = out, angle = angle or 45 }
end

function Cozy.launch(command)
	return "uwsm-app -- " .. command
end

function Cozy.start_service(name, command)
	hl.exec_cmd(("uwsm app -s b -t service -p Restart=on-failure -u cozy-%s.service -- %s"):format(name, command))
end

function Cozy.run(action)
	local command = Cozy.actions[action]
	if not command then
		command = ("hyprctl notify 3 4000 0 'cozyland: action %s is not available'"):format(action)
	end
	return hl.dsp.exec_cmd(command)
end

function Cozy.bind(keys, dispatcher, description, opts)
	opts = opts or {}
	opts.description = description
	return hl.bind(keys, dispatcher, opts)
end

function Cozy.mode(name)
	return Cozy.modes[name] == true
end

function Cozy.on_battery()
	for _, name in ipairs({ "BAT0", "BAT1", "BATT" }) do
		local file = io.open("/sys/class/power_supply/" .. name .. "/status")
		if file then
			local status = file:read("l")
			file:close()
			if status == "Discharging" then
				return true
			end
		end
	end
	return false
end
