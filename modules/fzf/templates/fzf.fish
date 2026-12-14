if status is-interactive
    # Ctrl+R searches history, Ctrl+T inserts files, Alt+C enters a directory.
    fzf --fish | source
end

set -gx FZF_DEFAULT_OPTS "--height=40% --layout=reverse --border=sharp --info=inline-right --prompt='> ' --pointer='▌' --marker='▏' \
--color=fg:{{ colors.fg }},bg:-1,hl:{{ colors.primary }},fg+:{{ colors.fg }},bg+:{{ colors.selection }},hl+:{{ colors.primary }} \
--color=info:{{ colors.fg_muted }},prompt:{{ colors.primary }},pointer:{{ colors.primary }},marker:{{ colors.success }} \
--color=spinner:{{ colors.accent }},header:{{ colors.fg_muted }},border:{{ colors.border_inactive }},gutter:-1"

if type -q fd
    set -gx FZF_DEFAULT_COMMAND "fd --type f --hidden --exclude .git"
    set -gx FZF_CTRL_T_COMMAND $FZF_DEFAULT_COMMAND
    set -gx FZF_ALT_C_COMMAND "fd --type d --hidden --exclude .git"
end
if type -q bat
    set -gx FZF_CTRL_T_OPTS "--preview 'bat --color=always --style=plain --line-range=:200 {}'"
end
