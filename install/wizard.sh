# shellcheck shell=bash

join_labels() {
	local line="${*/%/,}"
	fold -s -w 60 <<<"${line%,}"
}

plan_lines() {
	local key apps=() system=() line
	while read -r key; do apps+=("${app_labels[$key]}"); done < <(picked_apps)
	for key in "${!option_keys[@]}"; do ! chosen "${option_keys[key]}" || system+=("${option_labels[key]}"); done
	echo "Theme          $(theme_field "$theme" name)"
	if $install_packages; then
		join_labels "${apps[@]:-none}" | sed '1s/^/Apps           /; 2,$s/^/               /'
		echo "AUR helper     $aur_helper"
	else
		echo "Packages       skipped"
	fi
	join_labels "${system[@]:-none}" | sed '1s/^/System         /; 2,$s/^/               /'
	echo
	while read -r line; do echo "! $line"; done < <(notices)
}

theme_page() {
	local name i status=0
	for name in "${theme_names[@]}"; do
		tui_add "$name" "$(theme_field "$name" name)" "" "$([[ "$name" == "$theme" ]] && echo true || echo false)"
	done
	TUI_PREVIEW=true
	tui_menu radio "Pick a look to start with" "You can switch later with SUPER + Space." || status=$?
	TUI_PREVIEW=false
	for i in "${!TUI_KEYS[@]}"; do ${TUI_ON[i]} && theme="${TUI_KEYS[i]}"; done
	TUI_THEME="$theme"
	return "$status"
}

apps_page() {
	local i key status=0
	for i in "${!app_keys[@]}"; do
		key="${app_keys[i]}"
		tui_add "$key" "${app_labels[$key]}" "${app_notes[i]}" "${app_on[i]}" "${app_groups[i]}" "$(app_details "$key" "${app_notes[i]}")"
	done
	tui_menu check "Apps" "Thunar, kitty and Neovim are already included." || status=$?
	app_on=("${TUI_ON[@]}")
	return "$status"
}

app_details() {
	local name source="pacman"
	for name in ${app_packages[$1]}; do
		[[ " ${AUR_ONLY[*]} " != *" $name "* ]] || source="AUR"
	done
	[[ -z "$2" ]] || printf '%s\n\n' "${2^}"
	printf 'Package  %s\nSource   %s\n' "${app_packages[$1]}" "$source"
}

# What would be left out without an AUR helper, given the picked applications.
without_helper() {
	local key name wanted skipped=()
	wanted=" $(read_list "$repo/packages/base.txt" | xargs) "
	while read -r key; do wanted+="${app_packages[$key]} "; done < <(picked_apps)
	for name in "${AUR_ONLY[@]}"; do [[ "$wanted" != *" $name "* ]] || skipped+=("$name"); done
	((${#skipped[@]})) && echo "won't install: ${skipped[*]}" || echo "not needed for your selection"
}

helper_page() {
	local name note i status=0
	for name in paru yay none; do
		case "$name" in
		paru) note="written in Rust. It opens the build script of each package for you to read before anything runs." ;;
		yay) note="written in Go, and the most widely used. It lists the packages and asks which build scripts you want to read." ;;
		none) note="$(without_helper)" ;;
		esac
		tui_add "$name" "${name/none/None}$([[ "$name" == none ]] || ! command -v "$name" >/dev/null || echo " (installed)")" \
			"$note" "$([[ "$name" == "$aur_helper" ]] && echo true || echo false)" "" "${note^}"
	done
	tui_menu radio "AUR helper" "Installs AUR packages and updates the system." || status=$?
	for i in "${!TUI_KEYS[@]}"; do ${TUI_ON[i]} && aur_helper="${TUI_KEYS[i]}"; done
	return "$status"
}

system_page() {
	local i status=0
	for i in "${!option_keys[@]}"; do
		tui_add "${option_keys[i]}" "${option_labels[i]}" "${option_notes[i]}" "${option_on[${option_keys[i]}]}" "" "${option_notes[i]^}"
	done
	tui_menu check "System" "Not sure? Leave these as they are." || status=$?
	for i in "${!TUI_KEYS[@]}"; do option_on[${TUI_KEYS[i]}]="${TUI_ON[i]}"; done
	return "$status"
}

review_page() {
	local line
	while IFS= read -r line; do tui_add line "$line"; done < <(plan_lines)
	tui_menu text "Summary" "Press Enter to update the system and install." "install"
}

# Names of the offered packages that only the AUR has on this system.
find_aur_only() {
	local base
	mapfile -t base < <(read_list "$repo/packages/base.txt")
	# shellcheck disable=SC2068
	resolve "${base[@]}" ${app_packages[@]}
	AUR_ONLY=("${ONLY_AUR[@]}")
}

wizard() {
	local pages=(theme apps helper system review) at=0 status
	TUI_PAGES=(Theme Apps AUR System Install)
	$install_packages || pages=(theme system review) TUI_PAGES=(Theme System Install)
	find_aur_only
	tui_colors "$repo/themes"
	TUI_THEME="$theme"
	tui_open
	while ((at < ${#pages[@]})); do
		tui_clear
		TUI_AT=$at
		status=0
		"${pages[at]}_page" || status=$?
		case "$status" in
		0) at=$((at + 1)) ;;
		1) at=$((at > 0 ? at - 1 : 0)) ;;
		*)
			tui_close
			say "cancelled, nothing was changed"
			exit 0
			;;
		esac
	done
	tui_close
}
