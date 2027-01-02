# shellcheck shell=bash
# Looks at the system and changes it; install.sh decides what runs.

PCI_ROOT="${PCI_ROOT:-/sys/bus/pci/devices}"
PACMAN_CONF=/etc/pacman.conf
declare -A AUR_NAMES=()
FAILED=()

read_list() { sed -e 's/[[:space:]]*#.*//' -e '/^[[:space:]]*$/d' "$1"; }

installed() { pacman -Qq "$1" >/dev/null 2>&1; }

enabled() { [[ "$(systemctl is-enabled "$1" 2>/dev/null)" == enabled ]]; }

preflight() {
	((EUID)) || die "run this as your normal user, not root; it asks for sudo when it needs it"
	command -v pacman >/dev/null || die "cozyland only supports Arch-based systems"
	command -v systemctl >/dev/null || die "cozyland needs systemd"
	[[ "$(uname -m)" == x86_64 ]] || die "cozyland only supports x86_64"
	command -v sudo >/dev/null || die "sudo is missing; as root, install it and add $USER to the wheel group"
	$install_packages || return 0
	[[ ! -e /var/lib/pacman/db.lck ]] || die "pacman is busy or was interrupted (/var/lib/pacman/db.lck exists); finish that first"
	curl -fsI --max-time 10 https://archlinux.org >/dev/null || die "no internet connection; connect first (nmtui or iwctl for Wi-Fi)"
	local free
	free="$(df --output=avail -BG / | tail -1 | tr -dc 0-9)"
	((free >= 10)) || die "only ${free} GB free on /; cozyland needs about 10 GB"
}

# Things worth knowing before agreeing, one per line.
notices() {
	local id name found=()
	id="$(. /etc/os-release && echo "${ID:-} ${ID_LIKE:-}")"
	[[ "$id" == *manjaro* ]] && echo "Manjaro holds packages back; its Hyprland may be too old for cozyland"
	for name in hypr waybar rofi swaync wlogout kitty gtk-3.0 gtk-4.0 nvim; do
		[[ -e "$config_home/$name" ]] && found+=("$name")
	done
	if ((${#found[@]})) && ! grep -qs "cozyland/hypr/init" "$config_home/hypr/hyprland.lua"; then
		echo "Already in ${config_home/#$HOME/\~}: ${found[*]}"
		echo "  files cozyland has to change are backed up next to the original"
	fi
	installed pulseaudio && echo "PulseAudio is installed; pacman will ask to replace it with PipeWire"
	installed tlp && echo "TLP is installed, so power profiles stay off"
	return 0
}

gpu_packages() {
	local device class vendor id kernel
	for device in "$PCI_ROOT"/*; do
		[[ -r "$device/class" ]] || continue
		class="$(<"$device/class")"
		[[ "$class" == 0x03* ]] || continue
		vendor="$(<"$device/vendor")" id="$(<"$device/device")"
		case "$vendor" in
		0x1002) echo mesa vulkan-radeon ;;
		0x8086) echo mesa vulkan-intel intel-media-driver ;;
		0x10de)
			if installed nvidia-utils; then
				:
			elif ((id >= 0x1e00)); then
				echo nvidia-open-dkms nvidia-utils egl-wayland libva-nvidia-driver
				for kernel in /usr/lib/modules/*/pkgbase; do
					[[ -r "$kernel" ]] && echo "$(<"$kernel")-headers"
				done
			else
				# Open kernel modules start at Turing; older cards need a legacy driver only the AUR has.
				echo mesa vulkan-nouveau
			fi
			;;
		*) echo mesa ;;
		esac
	done | tr ' ' '\n' | sort -u
}

# pacman would pick the NVIDIA driver for Steam on any card, as it comes first by name.
steam_drivers() {
	local name found=false
	for name in vulkan-radeon vulkan-intel nvidia-utils vulkan-nouveau; do
		installed "$name" && echo "lib32-$name" && found=true
	done
	$found || printf '%s\n' vulkan-swrast lib32-vulkan-swrast
}

network_manager_in_use() {
	local unit
	for unit in systemd-networkd iwd dhcpcd connman; do
		enabled "$unit.service" && echo "$unit"
	done
	return 0
}

start_sudo() {
	say "sudo is needed for packages and system services"
	sudo -v || die "sudo did not accept you; is $USER in the wheel group?"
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
		warn "could not turn on multilib in $PACMAN_CONF"
		return 1
	fi
	say "turned on multilib (the old file is $PACMAN_CONF.bak.$stamp)"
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
	IN_REPOS=() IN_AUR=() NOWHERE=()
	while read -r name; do known[$name]=1; done < <(pacman -Slq)
	while read -r name aur; do AUR_NAMES[$name]="$aur"; done < <(read_list "$repo/packages/aur.txt")
	while read -r name; do
		if [[ -n "${known[$name]:-}" ]]; then
			IN_REPOS+=("$name")
		elif [[ -n "${AUR_NAMES[$name]:-}" ]]; then
			IN_AUR+=("${AUR_NAMES[$name]}")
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
	say "installing $# packages and what they need, $size GB to download"
	sudo pacman -S --needed "${confirm[@]}" "$@"
}

install_paru() {
	command -v paru >/dev/null && return 0
	if pacman -Si paru >/dev/null 2>&1; then
		sudo pacman -S --needed --noconfirm paru
		return
	fi
	sudo pacman -S --needed --noconfirm base-devel git || return 1
	local name dir
	# The prebuilt package is quick, but breaks while it lags behind a new pacman; then build it here.
	for name in paru-bin paru; do
		dir="$(mktemp -d)"
		say "building $name from the AUR"
		if git clone -q --depth 1 "https://aur.archlinux.org/$name.git" "$dir" &&
			(cd "$dir" && makepkg -sr --noconfirm && makepkg --packagelist | grep -v -- -debug- |
				xargs sudo pacman -U --needed --noconfirm) && paru --version >/dev/null 2>&1; then
			rm -rf "$dir"
			return 0
		fi
		rm -rf "$dir"
		installed "$name" && sudo pacman -Rns --noconfirm "$name"
	done
	return 1
}

aur_install() {
	local helper name flags=(--needed)
	helper="$(command -v paru || command -v yay)" || {
		warn "no AUR helper, skipping: $*"
		FAILED+=("$@")
		return 0
	}
	# aur.txt already names the exact package, so paru need not offer its -git variants.
	[[ "$helper" != */paru ]] || flags+=(--removemake --provides=no)
	if $assume_yes; then
		flags+=(--noconfirm)
		[[ "$helper" != */paru ]] || flags+=(--skipreview)
	else
		say "AUR packages are written by users. ${helper##*/} can show each build script before it runs; accept it only if it looks right."
	fi
	for name in "$@"; do
		"$helper" -S "${flags[@]}" "$name" || FAILED+=("$name")
	done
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
			warn "${others[*]} still runs the network, so cozyland's network menu cannot; see: sudo systemctl enable NetworkManager"
		fi
	fi
	sudo systemctl enable bluetooth.service
	if ! enabled tlp.service && ! enabled tuned.service && ! enabled auto-cpufreq.service; then
		sudo systemctl enable power-profiles-daemon.service
	fi
}

use_fish() {
	command -v fish >/dev/null || return 0
	sudo usermod --shell "$(command -v fish)" "$USER" && say "fish is your login shell from the next login"
}
