# shellcheck shell=bash

declare -A app_packages=() app_labels=() option_on=()
app_keys=() app_groups=() app_notes=() app_on=()
option_keys=() option_labels=() option_notes=()
theme_names=() gpu=() from_aur=()

theme_field() { sed -nE "s/^$2 = \"([^\"]+)\".*/\1/p" "$repo/themes/$1/theme.toml" | head -1; }

load_theme() {
	local current dir
	for dir in "$repo"/themes/*/; do theme_names+=("$(basename "$dir")"); done
	current="$(sed -nE 's/^theme = "([^"]+)".*/\1/p' "$config_home/cozyland/cozyland.toml" 2>/dev/null || true)"
	theme="${theme:-${current:-tokyonight}}"
	[[ -f "$repo/themes/$theme/theme.toml" ]] || die "unknown theme $theme; choose from: ${theme_names[*]}"
}

load_apps() {
	local group packages label note on key
	while IFS='|' read -r group packages label note on; do
		read -r key _ <<<"$packages"
		app_keys+=("$key") app_groups+=("$(xargs <<<"$group")")
		app_packages[$key]="$(xargs <<<"$packages")"
		app_labels[$key]="$(sed 's/^ *//; s/ *$//' <<<"$label")"
		app_notes+=("$(sed 's/^ *//; s/ *$//' <<<"$note")")
		[[ "$on" == *yes* ]] && app_on+=(true) || app_on+=(false)
	done < <(read_list "$repo/packages/apps.txt")
	[[ -n "$apps" ]] || return 0
	local i picked=",$apps,"
	for key in ${apps//,/ }; do
		[[ "$key" == none || -n "${app_packages[$key]:-}" ]] || die "unknown application $key; choose from: ${app_keys[*]}"
	done
	for i in "${!app_keys[@]}"; do
		[[ "$picked" == *",${app_keys[i]},"* ]] && app_on[i]=true || app_on[i]=false
	done
}

load_helper() {
	local name
	case "$aur_helper" in
	"") ;;
	paru | yay | none) return 0 ;;
	*) die "unknown AUR helper $aur_helper; choose paru, yay or none" ;;
	esac
	aur_helper=paru
	for name in yay paru; do
		command -v "$name" >/dev/null && aur_helper="$name"
	done
	return 0
}

# option key label note on
option() { option_keys+=("$1") option_labels+=("$2") option_notes+=("$3") option_on[$1]="$4"; }

chosen() { [[ "${option_on[$1]:-false}" == true ]]; }

load_options() {
	local others manager
	if $install_packages; then
		mapfile -t gpu < <(gpu_packages)
		if ((${#gpu[@]})) && [[ -n "$(pacman -T "${gpu[@]}")" ]]; then
			option gpu "Graphics driver" "${gpu[*]}" true
		fi
		manager="$(basename "$(readlink /etc/systemd/system/display-manager.service || true)" .service)"
		option login "Login screen" "SDDM with the cozyland theme$([[ -z "$manager" || "$manager" == sddm ]] || echo ", replaces $manager")" true
		mapfile -t others < <(other_notifiers)
		((${#others[@]} == 0)) || option notifier "Remove ${others[*]}" "SwayNC handles notifications instead" true
		mapfile -t others < <(network_manager_in_use)
		if ((${#others[@]})) && ! enabled NetworkManager.service; then
			option network "Switch to NetworkManager" "needed for the network menu. Replaces ${others[*]}, so you'll have to reconnect to Wi-Fi" false
		fi
		[[ "$(getent passwd "$USER" | cut -d: -f7)" == */fish ]] ||
			option fish "Fish as login shell" "cozyland only configures fish" true
	fi
	[[ -e "$config_home/nvim" ]] || option nvim "Neovim config" "LazyVim with the cozyland theme" true
	option wallpapers "Wallpapers" "downloads to ~/Pictures/Wallpapers" true
}

picked_apps() {
	local i
	for i in "${!app_keys[@]}"; do ${app_on[i]} && echo "${app_keys[i]}"; done
	return 0
}
