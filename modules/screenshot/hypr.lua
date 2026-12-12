Cozy.bind("SUPER + P", Cozy.run("screenshot.region"), "[Utility] screenshot region")
Cozy.bind("SUPER + ALT + P", Cozy.run("screenshot.monitor"), "[Utility] screenshot monitor")
Cozy.bind("Print", Cozy.run("screenshot.all"), "[Utility] screenshot all monitors")

hl.window_rule({
	name = "cozy-satty",
	match = { class = [[^com\.gabm\.satty$]] },
	float = true,
	center = true,
	size = "70% 70%",
})
