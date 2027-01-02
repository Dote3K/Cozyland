# shellcheck shell=bash

FAILED=()
phase="starting"
phase_number=0

say() { printf '\e[1;34m::\e[0m %s\n' "$*"; }
warn() { printf '\e[1;33m::\e[0m %s\n' "$*" >&2; }
die() {
	printf '\e[1;31m::\e[0m %s\n' "$*" >&2
	exit 1
}

begin() {
	phase="$1"
	phase_number=$((phase_number + 1))
	printf '\n\e[1;34m %d \e[0m\e[1m %s\e[0m\n\n' "$phase_number" "$1"
}

read_list() { sed -e 's/[[:space:]]*#.*//' -e '/^[[:space:]]*$/d' "$1"; }

installed() { pacman -Qq "$1" >/dev/null 2>&1; }

enabled() { [[ "$(systemctl is-enabled "$1" 2>/dev/null)" == enabled ]]; }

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
