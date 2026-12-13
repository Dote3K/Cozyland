-- The theme's own colorscheme looks best; colors taken from a wallpaper, or a theme
-- without one, fall back to a base16 scheme built from cozy's tokens.
return {
  background = "{{ gtk.scheme }}",
  colorscheme = {% if palette == "theme" and nvim.get("colorscheme") %}"{{ nvim.colorscheme }}"{% else %}nil{% endif %},
  base16 = {
{% for slot, value in base16.items() %}    {{ slot }} = "{{ value }}",
{% endfor %}  },
}
