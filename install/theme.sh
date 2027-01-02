# shellcheck shell=bash

theme_step() {
	begin "Theme"
	"$repo/bin/cozy" apply
	if chosen wallpapers; then
		"$repo/bin/cozy" wallpaper fetch || warn "couldn't download wallpapers, run 'cozy wallpaper fetch' later"
	fi
	if chosen login; then
		"$repo/bin/cozy" sddm setup --yes || warn "login screen not set up, try 'cozy sddm setup' later"
	fi
}

closing() {
	local reply
	echo
	if ((${#FAILED[@]})); then
		warn "failed to install: ${FAILED[*]}"
		warn "run $repo/install.sh again to retry"
	fi
	say "All done! Press SUPER + / to see the keybinds"
	$install_packages || return 0
	! picked tailscale || say "Tailscale: run 'sudo tailscale up --operator=$USER' to log in"
	! picked github-cli || say "GitHub CLI: run 'gh auth login' to log in"
	! picked networkmanager-openvpn || say "OpenVPN: run 'nmcli connection import type openvpn file FILE.ovpn' to add a connection"
	say "reboot, then pick \"Hyprland (uwsm-managed)\" on the login screen"
	if ! $assume_yes; then
		read -r -p ":: Reboot now? [y/N] " reply
		[[ ! "$reply" =~ ^[Yy] ]] || systemctl reboot
	fi
}
