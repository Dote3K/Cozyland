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
	command -v zen-browser >/dev/null && say "Zen: open it once, run 'cozy apply', then restart it"
	command -v spicetify >/dev/null && say "Spotify: log in once, then run 'cozy spotify fix'"
	$install_packages || return 0
	say "reboot, then pick \"Hyprland (uwsm-managed)\" on the login screen"
	if ! $assume_yes; then
		read -r -p ":: Reboot now? [y/N] " reply
		[[ ! "$reply" =~ ^[Yy] ]] || systemctl reboot
	fi
}
