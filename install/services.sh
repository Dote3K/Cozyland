# shellcheck shell=bash

network_manager_in_use() {
	local unit
	for unit in systemd-networkd iwd dhcpcd connman; do
		enabled "$unit.service" && echo "$unit"
	done
	return 0
}

enable_services() {
	local others
	if ! enabled NetworkManager.service; then
		mapfile -t others < <(network_manager_in_use)
		# Nothing here uses --now: the connection this install runs on must survive until the reboot.
		if ((${#others[@]} == 0)); then
			sudo systemctl enable NetworkManager.service
		elif chosen network; then
			sudo systemctl disable "${others[@]/%/.service}"
			sudo systemctl enable NetworkManager.service
		else
			warn "the network menu won't work with ${others[*]}"
		fi
	fi
	sudo systemctl enable bluetooth.service
	if ! enabled tlp.service && ! enabled tuned.service && ! enabled auto-cpufreq.service; then
		sudo systemctl enable power-profiles-daemon.service
	fi
}

use_fish() {
	command -v fish >/dev/null || return 0
	sudo usermod --shell "$(command -v fish)" "$USER" && say "login shell set to fish"
}

services_step() {
	begin "Services"
	enable_services
	! chosen fish || use_fish
}
