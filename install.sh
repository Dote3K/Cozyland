#!/usr/bin/env bash
set -euo pipefail

usage() {
	cat <<EOF
Usage: install.sh [options]

Sets up cozyland for the current user on a freshly installed Arch-based system. It asks what you
want first and changes nothing until you agree. Running it again is safe and picks up what is missing.

  --yes            do not ask anything; use the defaults and the options below
  --theme NAME     start with this theme
  --apps LIST      applications to install, separated by commas ("none" for none)
  --no-packages    leave packages and system services alone
  --dry-run        show what would happen and stop
  -h, --help       show this help

Without a checkout: bash <(curl -fsSL https://raw.githubusercontent.com/Dote3K/Cozyland/main/install.sh)
EOF
}

say() { printf '\e[1;34m::\e[0m %s\n' "$*"; }
warn() { printf '\e[1;33m::\e[0m %s\n' "$*" >&2; }
die() {
	printf '\e[1;31m::\e[0m %s\n' "$*" >&2
	exit 1
}

assume_yes=false
install_packages=true
dry_run=false
theme=""
apps=""
args=("$@")
while (($#)); do
	case "$1" in
	--yes) assume_yes=true ;;
	--no-packages) install_packages=false ;;
	--dry-run) dry_run=true ;;
	--theme | --apps)
		(($# > 1)) || die "$1 needs a value"
		[[ "$1" == --theme ]] && theme="$2" || apps="$2"
		shift
		;;
	-h | --help) usage && exit 0 ;;
	*) usage >&2 && exit 2 ;;
	esac
	shift
done

data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
bin_dir="$HOME/.local/bin"
stamp="$(date +%Y%m%d-%H%M%S)"
USER="${USER:-$(id -un)}"

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
if [[ ! -f "$repo/packages/base.txt" ]]; then
	repo="$data_home/cozyland"
	if [[ ! -e "$repo/install.sh" ]]; then
		((EUID)) || die "run this as your normal user, not root"
		command -v git >/dev/null || {
			say "git is needed to download cozyland"
			sudo pacman -Syu --needed git
		}
		git clone https://github.com/Dote3K/Cozyland.git "$repo"
	fi
	exec bash "$repo/install.sh" "${args[@]}"
fi

# shellcheck source=install/tui.sh
source "$repo/install/tui.sh"
# shellcheck source=install/system.sh
source "$repo/install/system.sh"

sudo_loop=""
phase="starting"
changing=false
finish() {
	local status=$?
	tui_close
	[[ -z "$sudo_loop" ]] || kill "$sudo_loop" 2>/dev/null || true
	if ((status)) && $changing; then
		warn "stopped while $phase. Nothing is lost: fix the problem above and run $repo/install.sh again."
	fi
}
trap finish EXIT
trap 'exit 130' INT TERM

backup() {
	mv "$1" "$1.bak.$stamp"
	warn "backed up $1 to $1.bak.$stamp"
}

link() {
	local target="$1" link_path="$2"
	[[ "$(readlink -f "$link_path")" == "$(readlink -f "$target")" && -e "$link_path" ]] && return 0
	if [[ -L "$link_path" ]]; then
		rm "$link_path"
	elif [[ -e "$link_path" ]]; then
		die "$link_path exists and is not a symlink; move it away and run again"
	fi
	mkdir -p "$(dirname "$link_path")"
	ln -s "$target" "$link_path"
	say "linked $link_path -> $target"
}

# --- choices

theme_field() { sed -nE "s/^$2 = \"([^\"]+)\".*/\1/p" "$repo/themes/$1/theme.toml" | head -1; }

swatch() {
	local field hex out=""
	# The Linux console has 16 colors, so samples would all look wrong there.
	[[ "${TERM:-linux}" == linux ]] && return 0
	for field in bg surface primary accent fg; do
		hex="$(theme_field "$1" "$field")"
		[[ "$hex" =~ ^#[0-9a-fA-F]{6}$ ]] || continue
		out+=$'\e[0;48;2;'"$((16#${hex:1:2}));$((16#${hex:3:2}));$((16#${hex:5:2}))m   "
	done
	printf '%s\e[0m' "$out"
}

declare -A app_packages=() app_labels=() option_on=()
app_keys=() app_groups=() app_notes=() app_on=()
option_keys=() option_labels=() option_notes=()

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

option() { option_keys+=("$1") option_labels+=("$2") option_notes+=("$3") option_on[$1]="$4"; }

chosen() { [[ "${option_on[$1]:-false}" == true ]]; }

load_options() {
	local others manager
	if $install_packages; then
		command -v paru >/dev/null || option paru "paru" "AUR helper; plain Arch needs it for a few packages" true
		mapfile -t gpu < <(gpu_packages)
		if ((${#gpu[@]})) && [[ -n "$(pacman -T "${gpu[@]}")" ]]; then
			option gpu "Graphics driver" "${gpu[*]}" true
		fi
		manager="$(basename "$(readlink /etc/systemd/system/display-manager.service || true)" .service)"
		option login "Login screen" "SDDM with your theme$([[ -z "$manager" || "$manager" == sddm ]] || echo ", instead of $manager")" true
		mapfile -t others < <(network_manager_in_use)
		if ((${#others[@]})) && ! enabled NetworkManager.service; then
			option network "Switch to NetworkManager" "replaces ${others[*]}; join your Wi-Fi again after the restart" false
		fi
		[[ "$(getent passwd "$USER" | cut -d: -f7)" == */fish ]] ||
			option fish "fish as login shell" "cozyland's shell shortcuts are made for it" true
	fi
	[[ -e "$config_home/nvim" ]] || option nvim "Neovim setup" "LazyVim starter config with your theme" true
	option wallpapers "Wallpapers" "download the theme's pictures" true
}

picked_apps() {
	local i
	for i in "${!app_keys[@]}"; do ${app_on[i]} && echo "${app_keys[i]}"; done
	return 0
}

plan_lines() {
	local key labels=() line
	while read -r key; do labels+=("${app_labels[$key]}"); done < <(picked_apps)
	echo "Theme          $(theme_field "$theme" name)"
	if $install_packages; then
		echo "System         full update, then the cozyland packages"
		line="${labels[*]/%/,}"
		fold -s -w 60 <<<"Applications   ${line%,}" | sed '2,$s/^/               /'
	else
		echo "Packages       left alone"
	fi
	for key in "${!option_keys[@]}"; do
		chosen "${option_keys[key]}" && line="[x]" || line="[ ]"
		((key == 0)) && echo "Setup          $line ${option_labels[key]}" || echo "               $line ${option_labels[key]}"
	done
	echo
	while read -r line; do echo "! $line"; done < <(notices)
}

wizard() {
	local pages=(theme apps system review) at=0 status i name line
	$install_packages || pages=(theme system review)
	tui_open
	while ((at < ${#pages[@]})); do
		tui_clear
		status=0
		TUI_STEP="$((at + 1))/${#pages[@]}"
		case "${pages[at]}" in
		theme)
			for name in "${theme_names[@]}"; do
				tui_add "$name" "$(theme_field "$name" name)" "$(swatch "$name")" "$([[ "$name" == "$theme" ]] && echo true || echo false)"
			done
			tui_menu radio "Theme" "Pick a look to start with. SUPER + Space changes it at any time." || status=$?
			for i in "${!TUI_KEYS[@]}"; do ${TUI_ON[i]} && theme="${TUI_KEYS[i]}"; done
			;;
		apps)
			for i in "${!app_keys[@]}"; do
				tui_add "${app_keys[i]}" "${app_labels[${app_keys[i]}]}" "${app_notes[i]}" "${app_on[i]}" "${app_groups[i]}"
			done
			tui_menu check "Applications" "A file manager, terminal, editor and system tools are always included." || status=$?
			app_on=("${TUI_ON[@]}")
			;;
		system)
			for i in "${!option_keys[@]}"; do
				tui_add "${option_keys[i]}" "${option_labels[i]}" "${option_notes[i]}" "${option_on[${option_keys[i]}]}"
			done
			tui_menu check "System" "Leave these as they are unless you know you want something else." || status=$?
			for i in "${!TUI_KEYS[@]}"; do option_on[${TUI_KEYS[i]}]="${TUI_ON[i]}"; done
			;;
		review)
			while IFS= read -r line; do tui_add line "$line"; done < <(plan_lines)
			tui_menu text "Ready" "Nothing has been changed yet. Enter starts the installation." "install" || status=$?
			;;
		esac
		case "$status" in
		0) at=$((at + 1)) ;;
		1) at=$((at > 0 ? at - 1 : 0)) ;;
		*)
			tui_close
			say "nothing was changed"
			exit 0
			;;
		esac
	done
	tui_close
}

# --- steps

packages_step() {
	local key wanted extra=()
	phase="updating the system"
	if grep -qx steam <<<"$(picked_apps)"; then enable_multilib || true; fi
	update_system

	phase="installing packages"
	mapfile -t wanted < <(read_list "$repo/packages/base.txt")
	chosen gpu && wanted+=("${gpu[@]}")
	# Left to itself, pacman takes the first provider: jack2, which bypasses PipeWire, and a bare fallback font.
	pacman -T jack >/dev/null || wanted+=(pipewire-jack)
	pacman -T ttf-font >/dev/null || wanted+=(noto-fonts)
	resolve "${wanted[@]}"
	local from_aur=("${IN_AUR[@]}") lost=("${NOWHERE[@]}")
	((${#IN_REPOS[@]} == 0)) || pacman_install "${IN_REPOS[@]}" || die "pacman could not install the cozyland packages"

	phase="installing applications"
	while read -r key; do
		# shellcheck disable=SC2206
		extra+=(${app_packages[$key]})
	done < <(picked_apps)
	if [[ " ${extra[*]} " == *" steam "* ]]; then
		mapfile -t -O "${#extra[@]}" extra < <(steam_drivers)
	fi
	if ((${#extra[@]})); then
		resolve "${extra[@]}"
		from_aur+=("${IN_AUR[@]}") lost+=("${NOWHERE[@]}")
		if ((${#IN_REPOS[@]})) && ! pacman_install "${IN_REPOS[@]}"; then
			FAILED+=("${IN_REPOS[@]}")
		fi
	fi
	FAILED+=("${lost[@]}")

	phase="installing AUR packages"
	if chosen paru && ! install_paru; then
		FAILED+=(paru)
	fi
	((${#from_aur[@]} == 0)) || aur_install "${from_aur[@]}"
}

files_step() {
	phase="copying the config files"
	link "$repo" "$data_home/cozyland"
	link "$repo/bin/cozy" "$bin_dir/cozy"

	local hypr_dir="$config_home/hypr" entry="$config_home/hypr/hyprland.lua" template dest
	mkdir -p "$hypr_dir"
	if [[ -f "$entry" ]] && grep -q "cozyland/hypr/init" "$entry"; then
		say "$entry already loads cozyland, leaving your Hyprland files alone"
	else
		for template in "$repo"/user/hypr/*.lua; do
			dest="$hypr_dir/$(basename "$template")"
			[[ -e "$dest" ]] && backup "$dest"
			cp "$template" "$dest"
		done
		if [[ "$data_home" != "$HOME/.local/share" ]]; then
			sed -i "s|~/.local/share/cozyland|$data_home/cozyland|" "$entry"
		fi
		say "installed Hyprland config templates in $hypr_dir"
	fi

	if chosen nvim; then
		cp -r "$repo/user/nvim" "$config_home/nvim"
		say "installed a LazyVim config in $config_home/nvim"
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

	local env_dir="$config_home/uwsm/env.d"
	mkdir -p "$env_dir"
	if [[ ":$PATH:" != *":$bin_dir:"* && ! -e "$env_dir/local-bin" ]]; then
		# shellcheck disable=SC2016
		echo 'export PATH="$HOME/.local/bin:$PATH"' >"$env_dir/local-bin"
	fi
	if installed fcitx5 && [[ ! -e "$env_dir/fcitx5" ]]; then
		printf 'export XMODIFIERS=@im=fcitx\nexport QT_IM_MODULE=fcitx\nexport QT_IM_MODULES="wayland;fcitx"\n' >"$env_dir/fcitx5"
	fi
	! command -v xdg-user-dirs-update >/dev/null || xdg-user-dirs-update
}

theme_step() {
	phase="applying the theme"
	"$repo/bin/cozy" apply
	if chosen wallpapers; then
		"$repo/bin/cozy" wallpaper fetch || warn "could not download wallpapers; run 'cozy wallpaper fetch' later"
	fi
	if chosen login; then
		"$repo/bin/cozy" sddm setup --yes || warn "the login screen is not set up; run 'cozy sddm setup' later"
	fi
}

closing() {
	local state="$state_home/cozyland" reply
	echo
	if ((${#FAILED[@]})); then
		warn "these did not install: ${FAILED[*]}"
		warn "the rest works without them; run $repo/install.sh again to retry"
	fi
	say "cozyland is installed. SUPER + / lists every shortcut, 'cozy doctor' checks the setup, 'cozy update' gets new versions."
	command -v zen-browser >/dev/null && say "Zen: open it once, run 'cozy apply', then open it again to get the theme"
	command -v spicetify >/dev/null && say "Spotify: open it once and sign in, then run 'cozy spotify fix'"
	[[ ! -e "$config_home/uwsm/env.d/fcitx5" ]] || say "Typing: add Unikey in 'Fcitx 5 Configuration' after you log in"
	mkdir -p "$state"
	$install_packages || return 0
	say "restart to finish; the login screen offers the session \"Hyprland (uwsm-managed)\""
	if ! $assume_yes; then
		read -r -p ":: Restart now? [y/N] " reply
		[[ ! "$reply" =~ ^[Yy] ]] || systemctl reboot
	fi
}

# --- run

preflight
mapfile -t theme_names < <(for dir in "$repo"/themes/*/; do basename "$dir"; done)
current="$(sed -nE 's/^theme = "([^"]+)".*/\1/p' "$config_home/cozyland/cozyland.toml" 2>/dev/null || true)"
theme="${theme:-${current:-tokyonight}}"
[[ -f "$repo/themes/$theme/theme.toml" ]] || die "unknown theme $theme; choose from: ${theme_names[*]}"
gpu=()
load_apps
load_options

if $assume_yes || { $dry_run && [[ ! -t 0 ]]; }; then
	plan_lines
elif [[ -t 0 && -t 1 ]]; then
	wizard
else
	die "no terminal to ask in; use --yes to accept the defaults"
fi
if $dry_run; then
	$assume_yes || plan_lines
	say "dry run, nothing was changed"
	exit 0
fi

changing=true
if $install_packages; then
	start_sudo
	packages_step
fi
files_step
if $install_packages; then
	phase="turning on system services"
	enable_services
	! chosen fish || use_fish
fi
theme_step
changing=false
closing
