# shellcheck shell=bash

config_step() {
	begin "Config files"
	if foreign_session; then
		# Otherwise the running session reloads into a desktop whose bar and services only start at login.
		hyprctl eval 'hl.config({ misc = { disable_autoreload = true } })' >/dev/null 2>&1 || true
		hyprctl keyword misc:disable_autoreload true >/dev/null 2>&1 || true
		unset HYPRLAND_INSTANCE_SIGNATURE
	fi
	link "$repo" "$data_home/cozyland"
	link "$repo/bin/cozy" "$bin_dir/cozy"

	local hypr_dir="$config_home/hypr" entry="$config_home/hypr/hyprland.lua" template dest
	mkdir -p "$hypr_dir"
	if [[ -f "$entry" ]] && grep -q "cozyland/hypr/init" "$entry"; then
		say "keeping your Hyprland config"
	else
		for template in "$repo"/user/hypr/*.lua; do
			dest="$hypr_dir/$(basename "$template")"
			[[ -e "$dest" ]] && backup "$dest"
			cp "$template" "$dest"
		done
		if [[ "$data_home" != "$HOME/.local/share" ]]; then
			sed -i "s|~/.local/share/cozyland|$data_home/cozyland|" "$entry"
		fi
		say "created $hypr_dir"
	fi

	if chosen nvim; then
		cp -r "$repo/user/nvim" "$config_home/nvim"
		say "created $config_home/nvim"
	fi

	local settings="$config_home/cozyland/cozyland.toml"
	mkdir -p "$config_home/cozyland"
	if [[ ! -e "$settings" ]]; then
		cp "$repo/user/cozyland.toml" "$settings"
		say "created $settings"
		# A new config already has today's layout; migrations only fix configs written by older versions.
		"$repo/bin/cozy" migrations mark-done >/dev/null
	fi
	sed -i "s/^theme = .*/theme = \"$theme\"/" "$settings"
	if $install_packages && [[ "$aur_helper" != none ]]; then
		grep -q "aur_helper = " "$settings" || sed -i "/^theme = /a aur_helper = \"\"" "$settings"
		sed -i "s/^#* *aur_helper = .*/aur_helper = \"$aur_helper\"/" "$settings"
	fi

	local env_dir="$config_home/uwsm/env.d"
	mkdir -p "$env_dir"
	if [[ ":$PATH:" != *":$bin_dir:"* && ! -e "$env_dir/local-bin" ]]; then
		# shellcheck disable=SC2016
		echo 'export PATH="$HOME/.local/bin:$PATH"' >"$env_dir/local-bin"
	fi
	! command -v xdg-user-dirs-update >/dev/null || xdg-user-dirs-update
}
