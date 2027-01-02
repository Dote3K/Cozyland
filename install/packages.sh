# shellcheck shell=bash

PACMAN_CONF=/etc/pacman.conf
declare -A AUR_NAMES=()

start_sudo() {
	say "sudo is needed for packages and services"
	sudo -v || die "sudo failed; is $USER in the wheel group?"
	# An AUR build can outlast sudo's own timeout and would stop at a password prompt nobody is watching.
	(while sleep 50 && kill -0 "$$" 2>/dev/null; do sudo -n -v 2>/dev/null || exit; done) &
	sudo_loop=$!
}

has_multilib() { grep -qx multilib <<<"$(pacman-conf --repo-list 2>/dev/null)"; }

enable_multilib() {
	has_multilib && return 0
	sudo cp "$PACMAN_CONF" "$PACMAN_CONF.bak.$stamp"
	sudo sed -i '/^#\[multilib\]$/,/^#Include/ s/^#//' "$PACMAN_CONF"
	if ! has_multilib; then
		sudo cp "$PACMAN_CONF.bak.$stamp" "$PACMAN_CONF"
		warn "could not enable multilib in $PACMAN_CONF"
		return 1
	fi
	say "enabled multilib (backup: $PACMAN_CONF.bak.$stamp)"
}

update_system() {
	local keyrings=(archlinux-keyring)
	installed cachyos-keyring && keyrings+=(cachyos-keyring)
	# Install media age: without the newest keys first, signature checks fail on the rest.
	sudo pacman -Sy --needed --noconfirm "${keyrings[@]}"
	sudo pacman -Su --noconfirm
}

# Splits names into IN_REPOS, IN_AUR and NOWHERE, leaving out what is installed.
resolve() {
	local name aur
	local -A known=()
	IN_REPOS=() IN_AUR=() ONLY_AUR=() NOWHERE=()
	while read -r name; do known[$name]=1; done < <(pacman -Slq)
	while read -r name aur; do AUR_NAMES[$name]="$aur"; done < <(read_list "$repo/packages/aur.txt")
	while read -r name; do
		if [[ -n "${known[$name]:-}" ]]; then
			IN_REPOS+=("$name")
		elif [[ -n "${AUR_NAMES[$name]:-}" ]]; then
			IN_AUR+=("${AUR_NAMES[$name]}") ONLY_AUR+=("$name")
		else
			NOWHERE+=("$name")
		fi
	done < <(pacman -T "$@")
}

pacman_install() {
	local confirm=(--noconfirm) size
	# Replacing a package is the one question whose default answer stops the install.
	$assume_yes || ! installed pulseaudio || confirm=()
	size="$(pacman -Sp --needed --print-format %s "$@" | awk '{sum += $1} END {printf "%.1f", sum / 1e9}')" || return 1
	say "$# packages plus dependencies, $size GB to download"
	sudo pacman -S --needed "${confirm[@]}" "$@"
}

other_notifiers() {
	local name
	for name in dunst mako; do installed "$name" && echo "$name"; done
	return 0
}

packages_step() {
	local wanted notifiers
	begin "System update"
	if grep -qx steam <<<"$(picked_apps)"; then enable_multilib || true; fi
	update_system
	! old_hyprland || die "cozyland needs Hyprland $HYPRLAND_MIN, your repos only have $(hyprland_version)"

	begin "Packages"
	if chosen notifier; then
		mapfile -t notifiers < <(other_notifiers)
		sudo pacman -Rns --noconfirm "${notifiers[@]}" || warn "could not remove ${notifiers[*]}, it may show notifications instead of SwayNC"
	fi
	mapfile -t wanted < <(read_list "$repo/packages/base.txt")
	chosen gpu && wanted+=("${gpu[@]}")
	# Left to itself, pacman takes the first provider: jack2, which bypasses PipeWire, and a bare fallback font.
	pacman -T jack >/dev/null || wanted+=(pipewire-jack)
	pacman -T ttf-font >/dev/null || wanted+=(noto-fonts)
	resolve "${wanted[@]}"
	from_aur+=("${IN_AUR[@]}")
	FAILED+=("${NOWHERE[@]}")
	((${#IN_REPOS[@]} == 0)) || pacman_install "${IN_REPOS[@]}" || die "pacman couldn't install the packages"
}

apps_step() {
	local key extra=()
	while read -r key; do
		# shellcheck disable=SC2206
		extra+=(${app_packages[$key]})
	done < <(picked_apps)
	((${#extra[@]})) || return 0
	begin "Apps"
	if [[ " ${extra[*]} " == *" steam "* ]]; then
		mapfile -t -O "${#extra[@]}" extra < <(steam_drivers)
	fi
	resolve "${extra[@]}"
	from_aur+=("${IN_AUR[@]}")
	FAILED+=("${NOWHERE[@]}")
	if ((${#IN_REPOS[@]})) && ! pacman_install "${IN_REPOS[@]}"; then
		FAILED+=("${IN_REPOS[@]}")
	fi
}
