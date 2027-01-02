-- on_apply only runs inside a session, so a first install has no logo until login.
hl.on("hyprland.start", function()
	local unit = Cozy.build .. "/fastfetch"
	hl.exec_cmd(("[ -e '%s/logo.png' ] || '%s/components/fetch/fastfetch/draw-logo' '%s'"):format(unit, Cozy.root, unit))
end)
