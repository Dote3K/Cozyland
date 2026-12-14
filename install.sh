#!/usr/bin/env bash
set -euo pipefail

usage() {
	cat <<EOF
Usage: install.sh [--yes] [--no-packages]

Installs cozyland for the current user:
  - installs missing base packages with pacman (asks first)
  - links ~/.local/share/cozyland to this repo and ~/.local/bin/cozy to the CLI
  - copies the user config templates (existing files are backed up on first install)
  - runs cozy apply, downloads the theme's wallpapers and sets up the SDDM login screen (sudo once)

  --yes          answer yes to every question
  --no-packages  skip package installation
EOF
}

assume_yes=false
install_packages=true
for arg in "$@"; do
	case "$arg" in
	--yes) assume_yes=true ;;
	--no-packages) install_packages=false ;;
	-h | --help) usage && exit 0 ;;
	*) usage >&2 && exit 2 ;;
	esac
done

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
bin_dir="$HOME/.local/bin"
stamp="$(date +%Y%m%d-%H%M%S)"

say() { printf '\033[1;34m::\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m::\033[0m %s\n' "$*" >&2; }
die() {
	printf '\033[1;31m::\033[0m %s\n' "$*" >&2
	exit 1
}

ask() {
	$assume_yes && return 0
	local reply
	read -r -p ":: $1 [Y/n] " reply
	[[ -z "$reply" || "$reply" =~ ^[Yy] ]]
}

backup() {
	local file="$1"
	mv "$file" "$file.bak.$stamp"
	warn "backed up $file to $file.bak.$stamp"
}

link() {
	local target="$1" link_path="$2"
	if [[ -L "$link_path" ]]; then
		[[ "$(readlink -f "$link_path")" == "$(readlink -f "$target")" ]] && return 0
		rm "$link_path"
	elif [[ -e "$link_path" ]]; then
		die "$link_path exists and is not a symlink; move it away and run again"
	fi
	mkdir -p "$(dirname "$link_path")"
	ln -s "$target" "$link_path"
	say "linked $link_path -> $target"
}

command -v pacman >/dev/null || die "cozyland only supports Arch-based systems"

if $install_packages; then
	mapfile -t wanted < <(grep -v '^#' "$repo/packages/base.txt" | sed '/^\s*$/d')
	mapfile -t missing < <(pacman -T "${wanted[@]}" || true)
	if ((${#missing[@]})); then
		say "missing packages: ${missing[*]}"
		if ask "Install them with sudo pacman?"; then
			sudo pacman -S --needed "${missing[@]}"
		else
			warn "skipping packages; cozy doctor will list them again"
		fi
	fi
fi

link "$repo" "$data_home/cozyland"
link "$repo/bin/cozy" "$bin_dir/cozy"

hypr_dir="$config_home/hypr"
entry="$hypr_dir/hyprland.lua"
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

if [[ -e "$config_home/nvim" ]]; then
	say "$config_home/nvim exists, leaving your Neovim config alone"
else
	cp -r "$repo/user/nvim" "$config_home/nvim"
	say "installed a LazyVim config in $config_home/nvim"
fi

mkdir -p "$config_home/cozyland"
if [[ ! -e "$config_home/cozyland/cozyland.toml" ]]; then
	cp "$repo/user/cozyland.toml" "$config_home/cozyland/cozyland.toml"
	say "created $config_home/cozyland/cozyland.toml"
	# A new config already has today's layout; migrations only fix configs written by older versions.
	"$repo/bin/cozy" migrations mark-done >/dev/null
fi

"$repo/bin/cozy" apply
"$repo/bin/cozy" wallpaper fetch || warn "could not download wallpapers; run 'cozy wallpaper fetch' later"
if command -v sddm >/dev/null; then
	"$repo/bin/cozy" sddm setup $($assume_yes && echo --yes) || warn "the login screen is not set up; run 'cozy sddm setup' later"
fi

case ":$PATH:" in
*":$bin_dir:"*) ;;
*) warn "$bin_dir is not on PATH; add it to use the cozy command" ;;
esac
say "done. Run 'cozy doctor' to check the installation and 'cozy update' to get new versions."
