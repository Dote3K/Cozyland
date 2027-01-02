#!/usr/bin/env bash
set -euo pipefail

usage() {
	cat <<EOF
Usage: install.sh [options]

Installs cozyland for the current user on a fresh Arch-based system. Safe to run again.

  --yes              no questions, use the defaults and the options below
  --theme NAME       starting theme
  --apps LIST        apps to install, comma-separated, or "none"
  --aur-helper NAME  paru, yay or none
  --no-packages      skip packages and services
  --dry-run          show the plan and stop
  -h, --help         show this help

One-line install: bash <(curl -fsSL https://raw.githubusercontent.com/Dote3K/Cozyland/main/install.sh)
EOF
}

die() {
	printf '\e[1;31m::\e[0m %s\n' "$*" >&2
	exit 1
}

assume_yes=false
install_packages=true
dry_run=false
theme=""
apps=""
aur_helper=""
args=("$@")
while (($#)); do
	case "$1" in
	--yes) assume_yes=true ;;
	--no-packages) install_packages=false ;;
	--dry-run) dry_run=true ;;
	--theme | --apps | --aur-helper)
		(($# > 1)) || die "$1 needs a value"
		case "$1" in
		--theme) theme="$2" ;;
		--apps) apps="$2" ;;
		--aur-helper) aur_helper="$2" ;;
		esac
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
			echo "git is needed to download cozyland"
			sudo pacman -Syu --needed git
		}
		git clone https://github.com/Dote3K/Cozyland.git "$repo"
	fi
	exec bash "$repo/install.sh" "${args[@]}"
fi

for part in common check hardware packages aur apps services config theme choices tui wizard; do
	# shellcheck source=/dev/null
	source "$repo/install/$part.sh"
done

sudo_loop=""
changing=false
finish() {
	local status=$?
	tui_close
	[[ -z "$sudo_loop" ]] || kill "$sudo_loop" 2>/dev/null || true
	if ((status)) && $changing; then
		warn "stopped at \"$phase\". Fix the error above, then run $repo/install.sh again to continue"
	fi
}
trap finish EXIT
trap 'exit 130' INT TERM

say "checking the system"
preflight
load_theme
load_apps
load_helper
load_options

if $assume_yes || { $dry_run && [[ ! -t 0 ]]; }; then
	plan_lines
elif [[ -t 0 && -t 1 ]]; then
	wizard
else
	die "not a terminal; use --yes to accept the defaults"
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
	apps_step
	aur_step
fi
config_step
if $install_packages; then
	services_step
	app_settings_step
fi
theme_step
! $install_packages || spotify_step
changing=false
closing
