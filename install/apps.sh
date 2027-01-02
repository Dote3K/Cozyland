# shellcheck shell=bash
# Only fills in what is missing, so settings someone already made are never replaced.

picked() { grep -qx "$1" <<<"$(picked_apps)" && pacman -T "$1" >/dev/null; }

# open_with app.desktop [types...]: without types, everything the app says it can open
open_with() {
	local app="$1" list="$config_home/mimeapps.list" type types=()
	shift
	[[ -r "/usr/share/applications/$app" ]] || return 0
	while read -r type; do
		grep -qsF "$type=" "$list" || types+=("$type")
	done < <((($#)) && printf '%s\n' "$@" || sed -n 's/^MimeType=//p' "/usr/share/applications/$app" | tr ';' '\n' | grep .)
	((${#types[@]} == 0)) || xdg-mime default "$app" "${types[@]}" || warn "could not make ${app%.desktop} the default"
}

# These browsers can take their colors from GTK, which cozy themes, but the switch is off in a new profile.
gtk_colors() {
	[[ ! -e "$config_home/$1" ]] || return 0
	(umask 077 && mkdir -p "$config_home/$1/Default" &&
		echo '{"extensions":{"theme":{"system_theme":1}}}' >"$config_home/$1/Default/Preferences")
}

# cozy themes the profiles it finds, and Zen only makes one when it starts.
zen_profile() {
	local pid
	compgen -G "$config_home/zen/*/prefs.js" >/dev/null && return 0
	zen-browser --headless --no-remote about:blank >/dev/null 2>&1 &
	pid=$!
	for _ in {1..60}; do
		sleep 0.5
		compgen -G "$config_home/zen/*/prefs.js" >/dev/null && break
	done
	kill "$pid" 2>/dev/null || true
	wait "$pid" 2>/dev/null || true
	compgen -G "$config_home/zen/*/prefs.js" >/dev/null || warn "Zen: open it once, run 'cozy apply', then restart it"
}

app_settings_step() {
	local web=(x-scheme-handler/http x-scheme-handler/https text/html)
	begin "App settings"
	! picked helium-browser-bin || gtk_colors net.imput.helium
	! picked chromium || gtk_colors chromium
	! picked brave-bin || gtk_colors BraveSoftware/Brave-Browser
	! picked zen-browser-bin || zen_profile

	! picked firefox || open_with firefox.desktop "${web[@]}"
	! picked zen-browser-bin || open_with zen.desktop "${web[@]}"
	! picked helium-browser-bin || open_with helium.desktop "${web[@]}"
	! picked chromium || open_with chromium.desktop "${web[@]}"
	! picked brave-bin || open_with brave-browser.desktop "${web[@]}"
	open_with thunar.desktop inode/directory
	! picked loupe || open_with org.gnome.Loupe.desktop
	! picked mpv || open_with mpv.desktop
	! picked papers || open_with org.gnome.Papers.desktop
	! picked file-roller || open_with org.gnome.FileRoller.desktop

	! picked tailscale || sudo systemctl enable tailscaled.service || warn "could not enable tailscaled"
	if picked localsend && grep -qs "^ENABLED=yes" /etc/ufw/ufw.conf; then
		if sudo ufw allow 53317 comment LocalSend >/dev/null 2>&1; then
			say "opened port 53317 in ufw for LocalSend"
		else
			# ufw cannot load kernel modules between a kernel update and the reboot.
			warn "LocalSend: run 'sudo ufw allow 53317' after the reboot"
		fi
	fi
}

spotify_step() {
	picked spotify || return 0
	"$repo/bin/cozy" spotify fix || warn "Spotify is not themed yet, run 'cozy spotify fix' later"
}
