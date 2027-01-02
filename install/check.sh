# shellcheck shell=bash

HYPRLAND_MIN=0.57

hyprland_version() { LC_ALL=C pacman -Si hyprland 2>/dev/null | awk '/^Version/ {print $3; exit}'; }

old_hyprland() {
	local version
	version="$(hyprland_version)"
	[[ -n "$version" ]] && (($(vercmp "$version" "$HYPRLAND_MIN") < 0))
}

preflight() {
	((EUID)) || die "run this as your normal user, not root"
	command -v pacman >/dev/null || die "cozyland only supports Arch-based systems"
	command -v systemctl >/dev/null || die "cozyland needs systemd"
	[[ "$(uname -m)" == x86_64 ]] || die "cozyland only supports x86_64"
	command -v sudo >/dev/null || die "sudo is missing; install it as root and add $USER to the wheel group"
	$install_packages || return 0
	[[ ! -e /var/lib/pacman/db.lck ]] || die "pacman is running or was interrupted (/var/lib/pacman/db.lck exists)"
	curl -fsI --max-time 10 https://archlinux.org >/dev/null || die "no internet connection (for Wi-Fi, try nmtui or iwctl)"
	local free
	free="$(df --output=avail -BG / | tail -1 | tr -dc 0-9)"
	((free >= 10)) || die "${free} GB free on /, about 10 GB needed"
}

# Another Hyprland setup is running this terminal, so nothing may be half applied to it.
foreign_session() {
	[[ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]] && ! grep -qs "cozyland/hypr/init" "$config_home/hypr/hyprland.lua"
}

notices() {
	local name found=()
	old_hyprland && echo "cozyland needs Hyprland $HYPRLAND_MIN, your repos only have $(hyprland_version)"
	for name in hypr waybar rofi swaync wlogout kitty gtk-3.0 gtk-4.0 nvim; do
		[[ -e "$config_home/$name" ]] && found+=("$name")
	done
	if ((${#found[@]})) && ! grep -qs "cozyland/hypr/init" "$config_home/hypr/hyprland.lua"; then
		echo "You already have configs for ${found[*]}. Replaced files are backed up as .bak"
	fi
	foreign_session && echo "Reboot after installing to start cozyland"
	installed pulseaudio && echo "PipeWire will replace PulseAudio"
	installed tlp && echo "TLP is installed, so power-profiles-daemon stays off"
	return 0
}
