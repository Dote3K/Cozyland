# shellcheck shell=bash
# Plain bash on purpose: a fresh system has no TUI toolkit, and nothing is installed before the user agrees.

TUI_KEYS=() TUI_LABELS=() TUI_NOTES=() TUI_ON=() TUI_GROUPS=() TUI_DETAILS=()
TUI_PAGES=() TUI_AT=0
TUI_THEME="" TUI_PREVIEW=false TUI_IMAGES=""
declare -A TUI_COLORS=() TUI_ROUND=()
tui_active=false
_tui_image=""

tui_open() {
	exec 3<&0 4>&1
	tui_locale="${LC_ALL-unset}"
	# Widths are counted in characters, and a fresh system may still be in the C locale.
	LC_ALL=C.UTF-8
	tui_stty="$(stty -g <&3)"
	stty -echo <&3
	printf '\e[?1049h\e[?25l\e[2J' >&4
	tui_active=true
}

tui_close() {
	$tui_active || return 0
	tui_active=false
	[[ -z "$_tui_image" ]] || printf '\e_Ga=d,q=2\e\\' >&4
	printf '\e[0m\e[2J\e[H\e[?25h\e[?1049l' >&4
	[[ "$tui_locale" == unset ]] && unset LC_ALL || LC_ALL="$tui_locale"
	stty "$tui_stty" <&3
	exec 3<&- 4>&-
}

tui_clear() { TUI_KEYS=() TUI_LABELS=() TUI_NOTES=() TUI_ON=() TUI_GROUPS=() TUI_DETAILS=(); }

# tui_add key label [note] [on] [group] [details]
tui_add() {
	TUI_KEYS+=("$1") TUI_LABELS+=("$2") TUI_NOTES+=("${3:-}") TUI_ON+=("${4:-false}") TUI_GROUPS+=("${5:-}") TUI_DETAILS+=("${6:-}")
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
	[[ -z "$_tui_image" ]] || printf '\e_Ga=d,q=2\e\\' >&4
	_tui_painted="" _tui_image=""
	[[ "$mode" == radio ]] && for i in "${!TUI_ON[@]}"; do ${TUI_ON[i]} && cursor=$i; done
	while :; do
		size="$(stty size <&3)"
		if [[ "$REPLY" != idle || "$size" != "$last" ]]; then
			if _tui_can_paint "${size% *}" "${size#* }"; then
				_tui_paint "${size% *}" "${size#* }"
			else
				_tui_draw "${size% *}" "${size#* }"
			fi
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
		note="${note:0:room > 0 ? room : 0}"
		if ((i == cursor)); then
			body+=($'  \e[1;36m> '"$line"$'\e[0m \e[2m'"$note"$'\e[0m')
		else
			body+=("    $line"$' \e[2m'"$note"$'\e[0m')
		fi
	done

	local height=$((rows - 8))
	# One row above the cursor keeps a group's heading visible at the top of the list.
	((at - 1 < top)) && top=$((at > 0 ? at - 1 : 0))
	((at >= top + height)) && top=$((at - height + 1))
	printf -v line '%*s' "$((cols - 4))" ""
	out=$'\e[H\e[K\n  \e[1mcozyland\e[0m  '"$title"$'  \e[2m'"$((TUI_AT + 1))/${#TUI_PAGES[@]}"$'\e[0m\e[K\n  \e[2m'"${line// /-}"$'\e[0m\e[K\n'
	out+="  ${hint:0:cols-3}"$'\e[K\n\e[K\n'
	for ((i = top; i < top + height; i++)); do
		out+="${body[i]:-}"$'\e[K\n'
	done
	((top + height < ${#body[@]})) && out+=$'    \e[2m(more below)\e[0m'
	case "$mode" in
	check) keys="arrows move   space select   enter $next   esc back   q quit" ;;
	radio) keys="arrows move   enter $next   esc back   q quit" ;;
	text) keys="arrows scroll   enter $next   esc back   q quit" ;;
	esac
	out+=$'\e[K\n  \e[2m'"${keys:0:cols-3}"$'\e[0m\e[J'
	printf '%s' "$out" >&4
}

# tui_colors <themes dir>: reads every theme's palette as "r;g;b"
tui_colors() {
	local name key hex
	TUI_IMAGES="$1"
	while read -r name key hex; do
		if [[ "$key" == rounding ]]; then
			TUI_ROUND[$name]="$hex"
			continue
		fi
		TUI_COLORS[$name.$key]="$((16#${hex:1:2}));$((16#${hex:3:2}));$((16#${hex:5:2}))"
	done < <(awk -F'"' '/^[a-z_]+ = "#[0-9a-fA-F]+"/ {
		split($1, left, " "); n = split(FILENAME, path, "/"); print path[n-1], left[1], $2
	} /^rounding = / { split($0, pair, " = "); n = split(FILENAME, path, "/"); print path[n-1], "rounding", pair[2] }' "$1"/*/theme.toml)
}

_tui_can_paint() {
	(($1 >= 26 && $2 >= 90)) || return 1
	[[ -z "${NO_COLOR:-}" && -n "$TUI_THEME" ]] || return 1
	[[ "${COLORTERM:-}" == truecolor || "${COLORTERM:-}" == 24bit || "${TERM:-}" == xterm-kitty || "${TERM:-}" == xterm-ghostty ]]
}

_tui_fg() { REPLY_SGR=$'\e[38;2;'"${TUI_COLORS[$TUI_THEME.$1]}m"; }

_tui_bg() { REPLY_SGR=$'\e[48;2;'"${TUI_COLORS[$TUI_THEME.$1]}m"; }

# _tui_put row col color text [width]: text is cut or padded to width
_tui_put() {
	local text="$4"
	if [[ -n "${5:-}" ]]; then
		((${#text} > $5)) && text="${text:0:$5-1}…"
		printf -v text '%s%*s' "$text" "$(($5 - ${#text}))" ""
	fi
	_tui_fg "$3"
	out+=$'\e['"$1;$2H$REPLY_SGR$text"
}

_tui_paint() {
	local rows="$1" cols="$2" out="" i line
	[[ "$mode" == radio && "$TUI_PREVIEW" == true ]] && TUI_THEME="${TUI_KEYS[cursor]}"
	local width=$((cols - 4 < 112 ? cols - 4 : 112)) height=$((rows - 2 < 34 ? rows - 2 : 34))
	local x=$(((cols - width) / 2 + 1)) y=$(((rows - height) / 2 + 1))
	local inner=$((width - 2)) left=$((x + 4)) corners=(┌ ┐ └ ┘)
	[[ "${TUI_ROUND[$TUI_THEME]:-0}" == 0 ]] || corners=(╭ ╮ ╰ ╯)

	out=$'\e[?2026h'
	if [[ "$_tui_painted" != "$rows $cols $TUI_THEME" ]]; then
		_tui_bg bg_alt
		out+=$'\e[0m'"$REPLY_SGR"$'\e[2J'
		_tui_painted="$rows $cols $TUI_THEME" _tui_image=""
	fi
	_tui_bg bg
	out+="$REPLY_SGR"
	printf -v line '%*s' "$inner" ""
	_tui_put "$y" "$x" primary "${corners[0]}${line// /─}${corners[1]}"
	for ((i = 1; i < height - 1; i++)); do _tui_put $((y + i)) "$x" primary "│$line│"; done
	_tui_put $((y + height - 1)) "$x" primary "${corners[2]}${line// /─}${corners[3]}"
	printf -v line '%*s' "$((inner - 6))" ""
	_tui_put $((y + 4)) "$left" surface "${line// /─}"
	_tui_put $((y + height - 4)) "$left" surface "${line// /─}"

	_tui_header
	_tui_put $((y + 6)) "$left" fg $'\e[1m'"$title"$'\e[22m'
	_tui_put $((y + 7)) "$left" fg_muted "$hint" $((inner - 6))
	_tui_body $((y + 9)) $((height - 14))
	_tui_footer $((y + height - 3))
	printf '%s\e[?2026l' "$out" >&4
	_tui_show_image
}

_tui_header() {
	local i at mark color names="" connector=" ── "
	_tui_put $((y + 2)) "$left" primary $'\e[1mcozyland\e[22m'
	for i in "${!TUI_PAGES[@]}"; do names+="● ${TUI_PAGES[i]}"; done
	at=$((x + width - 4 - ${#names} - (${#TUI_PAGES[@]} - 1) * ${#connector}))
	for i in "${!TUI_PAGES[@]}"; do
		mark="○" color=fg_subtle
		((i <= TUI_AT)) && mark="●" color=primary
		_tui_put $((y + 2)) "$at" "$color" "$mark"
		((i == TUI_AT)) && color=fg || color=fg_subtle
		_tui_put $((y + 2)) $((at + 2)) "$color" "${TUI_PAGES[i]}"
		at=$((at + 2 + ${#TUI_PAGES[i]}))
		((i == ${#TUI_PAGES[@]} - 1)) || _tui_put $((y + 2)) "$at" overlay "$connector"
		at=$((at + ${#connector}))
	done
}

# Draws the list on the left and what belongs to the selected row on the right.
_tui_body() {
	local top_row="$1" space="$2" list=36 group="" kinds=() values=() at=0 i row color
	[[ "$mode" == text ]] && list=$((inner - 6))
	for i in "${!TUI_KEYS[@]}"; do
		if [[ -n "${TUI_GROUPS[i]}" && "${TUI_GROUPS[i]}" != "$group" ]]; then
			group="${TUI_GROUPS[i]}"
			((${#kinds[@]})) && kinds+=(blank) values+=("")
			kinds+=(group) values+=("$group")
		fi
		((i == cursor)) && at=${#kinds[@]}
		kinds+=(item) values+=("$i")
	done
	((at - 1 < top)) && top=$((at > 0 ? at - 1 : 0))
	((at >= top + space)) && top=$((at - space + 1))
	((top + space > ${#kinds[@]})) && top=$((${#kinds[@]} > space ? ${#kinds[@]} - space : 0))
	for ((row = 0; row < space && top + row < ${#kinds[@]}; row++)); do
		i="${values[top + row]}"
		case "${kinds[top + row]}" in
		group) _tui_put $((top_row + row)) "$left" secondary "$i" ;;
		item) _tui_item $((top_row + row)) "$i" "$list" ;;
		esac
	done
	((top > 0)) && _tui_put "$top_row" $((left + list + 1)) fg_subtle "↑"
	((top + space < ${#kinds[@]})) && _tui_put $((top_row + space - 1)) $((left + list + 1)) fg_subtle "↓"
	[[ "$mode" == text ]] || _tui_side "$top_row" $((left + list + 4)) $((inner - list - 10)) "$space"
}

_tui_item() {
	local row="$1" i="$2" list="$3" color=fg_muted
	if [[ "$mode" == text ]]; then
		[[ "${TUI_LABELS[i]}" == !* ]] && color=warning
		_tui_put "$row" "$left" "$color" "${TUI_LABELS[i]}" "$list"
		return
	fi
	if ((i == cursor)); then
		_tui_bg surface
		out+="$REPLY_SGR"
		color=fg
	elif [[ "$mode" == check ]] && ${TUI_ON[i]}; then
		color=fg
	fi
	_tui_put "$row" "$left" "$color" "" "$list"
	if [[ "$mode" == radio ]]; then
		((i == cursor)) && _tui_put "$row" $((left + 1)) primary "●" || _tui_put "$row" $((left + 1)) fg_subtle "○"
	else
		${TUI_ON[i]} && _tui_put "$row" $((left + 1)) primary "■" || _tui_put "$row" $((left + 1)) fg_subtle "□"
	fi
	_tui_put "$row" $((left + 4)) "$color" "${TUI_LABELS[i]}" $((list - 5))
	_tui_bg bg
	out+="$REPLY_SGR"
}

_tui_side() {
	local row="$1" col="$2" wide="$3" space="$4" key line name
	if $TUI_PREVIEW; then
		for name in bg_alt surface overlay primary secondary accent fg; do
			_tui_bg "$name"
			out+="$REPLY_SGR"
			printf -v line '%*s' $((wide / 7)) ""
			_tui_put "$row" "$col" fg "$line"
			col=$((col + wide / 7))
		done
		_tui_bg bg
		out+="$REPLY_SGR"
		_tui_mock $((row + 2)) "$3" $((space - 2))
		return
	fi
	_tui_put "$row" "$col" fg $'\e[1m'"${TUI_LABELS[cursor]}"$'\e[22m'
	row=$((row + 2))
	while IFS= read -r line; do
		((row < $1 + space)) || break
		_tui_put "$row" "$col" fg_muted "$line" "$wide"
		row=$((row + 1))
	done < <(printf '%s\n' "${TUI_DETAILS[cursor]}" | fold -s -w "$((wide - 1))")
}

_tui_has_images() {
	[[ -z "${SSH_CONNECTION:-}" ]] && [[ "${TERM:-}" == xterm-kitty || "${TERM:-}" == xterm-ghostty ]]
}

# The theme's own picture where the terminal can show it, otherwise a desktop sketched in its colors.
_tui_mock() {
	local row="$1" wide="$2" space="$3" start i line text
	start=$((col - 7 * (wide / 7)))
	wide=$((7 * (wide / 7)))
	_tui_picture="$row $start $((wide < space * 7 / 2 ? wide : space * 7 / 2))"
	_tui_has_images && return
	((space > 12)) && space=12
	_tui_bg bg_alt
	out+="$REPLY_SGR"
	for ((i = 0; i < space; i++)); do _tui_put $((row + i)) "$start" fg "" "$wide"; done
	_tui_bg surface
	out+="$REPLY_SGR"
	_tui_put "$row" "$start" fg_muted "  1  2  3" "$wide"
	_tui_put "$row" $((start + 2)) primary "1"
	_tui_put "$row" $((start + wide / 2 - 2)) fg "12:30"
	_tui_bg bg
	out+="$REPLY_SGR"
	printf -v line '%*s' $((wide - 10)) ""
	_tui_put $((row + 2)) $((start + 4)) primary "${corners[0]}${line// /─}${corners[1]}"
	for ((i = 3; i < space - 2; i++)); do _tui_put $((row + i)) $((start + 4)) primary "│$line│"; done
	_tui_put $((row + space - 2)) $((start + 4)) primary "${corners[2]}${line// /─}${corners[3]}"
	_tui_put $((row + 3)) $((start + 7)) accent "~"
	_tui_put $((row + 3)) $((start + 9)) fg "$ cozy theme"
	i=4
	for text in "primary primary" "secondary secondary" "accent accent" "fg_muted muted text"; do
		((i < space - 2)) && _tui_put $((row + i)) $((start + 9)) "${text%% *}" "${text#* }"
		i=$((i + 1))
	done
	_tui_bg bg
	out+="$REPLY_SGR"
}

_tui_show_image() {
	local row col wide file key=""
	if $TUI_PREVIEW && _tui_has_images; then
		file="$TUI_IMAGES/$TUI_THEME/preview.png"
		[[ -r "$file" ]] && key="$file $_tui_picture"
	fi
	[[ "$key" != "$_tui_image" ]] || return 0
	_tui_image="$key"
	printf '\e_Ga=d,q=2\e\\' >&4
	[[ -n "$key" ]] || return 0
	read -r row col wide <<<"$_tui_picture"
	printf '\e[%d;%dH\e_Ga=T,t=f,f=100,c=%d,C=1,q=2;%s\e\\' "$row" "$col" "$wide" "$(printf %s "$file" | base64 -w0)" >&4
}

_tui_footer() {
	local row="$1" at="$left" pair pairs key label
	case "$mode" in
	check) pairs=("↑↓ move" "space select" "enter $next" "esc back" "q quit") ;;
	radio) pairs=("↑↓ move" "enter $next" "esc back" "q quit") ;;
	text) pairs=("enter $next" "esc back" "q quit") ;;
	esac
	for pair in "${pairs[@]}"; do
		_tui_bg surface
		out+="$REPLY_SGR"
		key="${pair%% *}" label="${pair#* }"
		_tui_put "$row" "$at" primary " $key "
		at=$((at + ${#key} + 2))
		_tui_bg bg
		out+="$REPLY_SGR"
		_tui_put "$row" $((at + 1)) fg_muted "$label"
		at=$((at + ${#label} + 4))
	done
}
