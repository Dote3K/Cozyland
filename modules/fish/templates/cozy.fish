# Tab completion for cozy. Every list comes from `cozy complete`, so it follows the installed version.
function __cozy_complete
    {{ cozy }} complete $argv 2>/dev/null
end

# True when the command line is `cozy <cmd>` followed by exactly <pos> finished non-option words.
function __cozy_at -a cmd pos
    set -l words (commandline -opc)
    test (count $words) -ge 2; and test "$words[2]" = $cmd; or return 1
    set -l n 0
    for word in $words[3..-1]
        string match -q -- '-*' $word; or set n (math $n + 1)
    end
    test $n -eq $pos
end

complete -c cozy -f
complete -c cozy -s h -l help -d 'show help'
complete -c cozy -n __fish_use_subcommand -a '(__cozy_complete commands)'

complete -c cozy -n '__fish_seen_subcommand_from apply' -l dry-run -d 'validate without changing anything'
complete -c cozy -n '__cozy_at action 0' -a '(__cozy_complete actions)'
complete -c cozy -n '__fish_seen_subcommand_from keybinds' -l print -d 'print instead of opening the launcher'
complete -c cozy -n '__cozy_at menu 0' -a '(__cozy_complete menu-sections)'
complete -c cozy -n '__cozy_at reset 0' -a '(__cozy_complete reset-files)'
complete -c cozy -n '__cozy_at set 0' -a '(__cozy_complete set-keys)'
complete -c cozy -n '__cozy_at set 1' -a '(__cozy_complete set-values (commandline -opc)[3])'
complete -c cozy -n '__cozy_at module 0' -a 'enable disable'
complete -c cozy -n '__cozy_at module 1' -a '(__cozy_complete modules)'
complete -c cozy -n '__cozy_at mode 0' -a '(__cozy_complete modes)'
complete -c cozy -n '__cozy_at mode 1' -a 'on off toggle'
complete -c cozy -n '__cozy_at theme 0' -a 'list check import'
complete -c cozy -n '__cozy_at theme 1; and __fish_seen_subcommand_from check' -a '(__cozy_complete themes)'
complete -c cozy -n '__cozy_at theme 1; and __fish_seen_subcommand_from import' -F
complete -c cozy -n '__fish_seen_subcommand_from theme' -l as -r -d 'name for the imported theme'
complete -c cozy -n '__fish_seen_subcommand_from theme' -l force -d 'replace an imported theme of the same name'
complete -c cozy -n '__cozy_at color 0' -a 'show image contrast'
complete -c cozy -n '__cozy_at color 1; and __fish_seen_subcommand_from show' -a 'colors syntax ui base16'
complete -c cozy -n '__cozy_at color 1; and __fish_seen_subcommand_from image' -F
complete -c cozy -n '__fish_seen_subcommand_from color' -l mode -r -a 'wallpaper hybrid' -d 'for image: all colors or only accents'
complete -c cozy -n '__fish_seen_subcommand_from updates' -l refresh -d 'check now instead of using the cached count'
complete -c cozy -n '__cozy_at avatar 0' -F
complete -c cozy -n '__fish_seen_subcommand_from avatar' -l reset -d 'go back to the default avatar'
complete -c cozy -n '__cozy_at wallpaper 0' -F -a '(__cozy_complete wallpapers)'
complete -c cozy -n '__cozy_at spotify 0' -a 'fix update refresh'
complete -c cozy -n '__cozy_at sddm 0' -a 'setup sync preview wallpaper'
complete -c cozy -n '__cozy_at sddm 1; and __fish_seen_subcommand_from wallpaper' -F -a 'desktop'
complete -c cozy -n '__fish_seen_subcommand_from sddm' -l yes -d 'for setup: switch from another login screen without asking'
complete -c cozy -n '__cozy_at migrations 0' -a 'list mark-done'
