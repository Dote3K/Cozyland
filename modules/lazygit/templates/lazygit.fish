set -l files {{ paths.unit }}/theme.yml
if type -q delta
    set -a files {{ paths.unit }}/delta.yml
end
if test -f {{ paths.config_home }}/lazygit/config.yml
    set -a files {{ paths.config_home }}/lazygit/config.yml
end
set -gx LG_CONFIG_FILE (string join , $files)
