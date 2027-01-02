# shellcheck shell=bash
# Plain bash on purpose: a fresh system has no TUI toolkit, and nothing is installed before the user agrees.

TUI_KEYS=() TUI_LABELS=() TUI_NOTES=() TUI_ON=() TUI_GROUPS=()
TUI_STEP=""
tui_active=false

tui_open() {
	exec 3<&0 4>&1
	tui_stty="$(stty -g <&3)"
	stty -echo <&3
	printf '\e[?1049h\e[?25l\e[2J' >&4
	tui_active=true
}

tui_close() {
	$tui_active || return 0
	tui_active=false
	printf '\e[0m\e[2J\e[H\e[?25h\e[?1049l' >&4
	stty "$tui_stty" <&3
	exec 3<&- 4>&-
}

tui_clear() { TUI_KEYS=() TUI_LABELS=() TUI_NOTES=() TUI_ON=() TUI_GROUPS=(); }

# tui_add key label [note] [on] [group]
tui_add() {
	TUI_KEYS+=("$1") TUI_LABELS+=("$2") TUI_NOTES+=("${3:-}") TUI_ON+=("${4:-false}") TUI_GROUPS+=("${5:-}")
}

_tui_key() {
	local char rest="" status=0
	IFS= read -rsn1 -t 1 char <&3 || status=$?
	if ((status > 128)); then
		REPLY=idle
		return
	elif ((status)); then
		REPLY=quit
		return
	fi
	if [[ "$char" == $'\e' ]]; then
		IFS= read -rsn2 -t 0.05 rest <&3 || true
		if [[ "$rest" == "["[0-9] ]]; then
			IFS= read -rsn1 -t 0.05 char <&3 || true
		fi
		case "$rest" in
		"[A" | OA) REPLY=up ;;
		"[B" | OB) REPLY=down ;;
		"[D" | OD | "") REPLY=back ;;
		"[C" | OC) REPLY=next ;;
		"[5") REPLY=pageup ;;
		"[6") REPLY=pagedown ;;
		*) REPLY=idle ;;
		esac
		return
	fi
	case "$char" in
	"") REPLY=next ;;
	" ") REPLY=toggle ;;
	k) REPLY=up ;;
	j) REPLY=down ;;
	b) REPLY=back ;;
	q) REPLY=quit ;;
	*) REPLY=idle ;;
	esac
}

# tui_menu radio|check|text title hint: returns 0 for next, 1 for back, 2 for quit
tui_menu() {
	local mode="$1" title="$2" hint="$3" next="${4:-next}"
	local cursor=0 top=0 count=${#TUI_KEYS[@]} size="" last="" i REPLY=""
	[[ "$mode" == radio ]] && for i in "${!TUI_ON[@]}"; do ${TUI_ON[i]} && cursor=$i; done
	while :; do
		size="$(stty size <&3)"
		if [[ "$REPLY" != idle || "$size" != "$last" ]]; then
			_tui_draw "${size% *}" "${size#* }"
			last="$size"
		fi
		_tui_key
		case "$REPLY" in
		up) ((cursor > 0)) && cursor=$((cursor - 1)) ;;
		down) ((cursor < count - 1)) && cursor=$((cursor + 1)) ;;
		pageup) cursor=$((cursor > 10 ? cursor - 10 : 0)) ;;
		pagedown) cursor=$((cursor + 10 < count ? cursor + 10 : count - 1)) ;;
		toggle)
			if [[ "$mode" == check ]]; then
				${TUI_ON[cursor]} && TUI_ON[cursor]=false || TUI_ON[cursor]=true
			fi
			;;
		next)
			[[ "$mode" == radio ]] && for i in "${!TUI_ON[@]}"; do
				((i == cursor)) && TUI_ON[i]=true || TUI_ON[i]=false
			done
			return 0
			;;
		back) return 1 ;;
		quit) return 2 ;;
		esac
	done
}

_tui_draw() {
	local rows="${1:-24}" cols="${2:-80}" body=() at=0 group="" i line mark out keys
	((rows < 10)) && rows=10
	((cols < 40)) && cols=40
	for i in "${!TUI_KEYS[@]}"; do
		if [[ -n "${TUI_GROUPS[i]}" && "${TUI_GROUPS[i]}" != "$group" ]]; then
			group="${TUI_GROUPS[i]}"
			((${#body[@]})) && body+=("")
			body+=($'  \e[1;34m'"$group"$'\e[0m')
		fi
		((i == cursor)) && at=${#body[@]}
		if [[ "$mode" == text ]]; then
			body+=("  ${TUI_LABELS[i]:0:cols-3}")
			continue
		fi
		if [[ "$mode" == radio ]]; then
			((i == cursor)) && mark="(*)" || mark="( )"
		else
			${TUI_ON[i]} && mark="[x]" || mark="[ ]"
		fi
		line="$mark ${TUI_LABELS[i]}"
		# printf pads by bytes, which misaligns accented names.
		while ((${#line} < 30)); do line+=" "; done
		local room=$((cols - ${#line} - 6)) note="${TUI_NOTES[i]}"
		# Color samples carry escape codes, so their length says nothing about their width.
		[[ "$note" == *$'\e'* ]] || note="${note:0:room > 0 ? room : 0}"
		if ((i == cursor)); then
			body+=($'  \e[1;36m> '"$line"$'\e[0m \e[2m'"$note"$'\e[0m')
		else
			body+=("    $line"$' \e[2m'"$note"$'\e[0m')
		fi
	done

	local height=$((rows - 7))
	# One row above the cursor keeps a group's heading visible at the top of the list.
	((at - 1 < top)) && top=$((at > 0 ? at - 1 : 0))
	((at >= top + height)) && top=$((at - height + 1))
	printf -v line '%*s' "$((cols - 4))" ""
	out=$'\e[H\e[K\n  \e[1mcozyland\e[0m  '"$title"$'  \e[2m'"$TUI_STEP"$'\e[0m\e[K\n  \e[2m'"${line// /-}"$'\e[0m\e[K\n'
	out+="  ${hint:0:cols-3}"$'\e[K\n\e[K\n'
	for ((i = top; i < top + height - 1; i++)); do
		out+="${body[i]:-}"$'\e[K\n'
	done
	((top + height - 1 < ${#body[@]})) && out+=$'    \e[2m(more below)\e[0m'
	case "$mode" in
	check) keys="arrows move   space select   enter $next   esc back   q quit" ;;
	radio) keys="arrows move   enter $next   esc back   q quit" ;;
	text) keys="arrows scroll   enter $next   esc back   q quit" ;;
	esac
	out+=$'\e[K\n  \e[2m'"${keys:0:cols-3}"$'\e[0m\e[J'
	printf '%s' "$out" >&4
}
