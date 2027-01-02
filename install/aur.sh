# shellcheck shell=bash

install_helper() {
	local helper="$1" name dir
	command -v "$helper" >/dev/null && return 0
	if pacman -Si "$helper" >/dev/null 2>&1; then
		sudo pacman -S --needed --noconfirm "$helper"
		return
	fi
	sudo pacman -S --needed --noconfirm base-devel git || return 1
	# The prebuilt package is quick, but breaks while it lags behind a new pacman; then build it here.
	for name in "$helper-bin" "$helper"; do
		dir="$(mktemp -d)"
		say "building $name from the AUR"
		if git clone -q --depth 1 "https://aur.archlinux.org/$name.git" "$dir" &&
			(cd "$dir" && makepkg -sr --noconfirm && makepkg --packagelist | grep -v -- -debug- |
				xargs sudo pacman -U --needed --noconfirm) && "$helper" --version >/dev/null 2>&1; then
			rm -rf "$dir"
			return 0
		fi
		rm -rf "$dir"
		installed "$name" && sudo pacman -Rns --noconfirm "$name"
	done
	return 1
}

helper_flags() {
	echo --needed --removemake
	# aur.txt already names the exact package, so its -git variants need not be offered.
	[[ "$1" == paru ]] && echo --provides=no || echo --provides=false
	if ! $assume_yes; then
		return 0
	elif [[ "$1" == paru ]]; then
		echo --noconfirm --skipreview
	else
		echo --noconfirm --answerclean None --answerdiff None --answeredit None
	fi
}

aur_step() {
	local name flags
	[[ "$aur_helper" != none || ${#from_aur[@]} -gt 0 ]] || return 0
	begin "AUR packages"
	if [[ "$aur_helper" == none ]]; then
		warn "no AUR helper, skipping ${from_aur[*]}"
		FAILED+=("${from_aur[@]}")
		return 0
	fi
	if ! install_helper "$aur_helper"; then
		FAILED+=("$aur_helper" "${from_aur[@]}")
		return 0
	fi
	((${#from_aur[@]})) || return 0
	read -ra flags <<<"$(helper_flags "$aur_helper" | xargs)"
	$assume_yes || say "AUR packages are user-made, check the PKGBUILD before accepting"
	for name in "${from_aur[@]}"; do
		"$aur_helper" -S "${flags[@]}" "$name" || FAILED+=("$name")
		# yay also installs the debug symbols that makepkg splits off.
		! installed "$name-debug" || sudo pacman -Rns --noconfirm "$name-debug"
	done
}
