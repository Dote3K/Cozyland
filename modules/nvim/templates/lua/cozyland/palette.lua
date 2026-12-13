-- cozy writes this on every apply from the theme's tokens and color roles (cozy color shows them).
return {
  background = "{{ gtk.scheme }}",
  c = {
{% for name, value in colors.items() if value is string %}    ["{{ name }}"] = "{{ value }}",
{% endfor %}  },
  syntax = {
{% for name, value in syntax.items() %}    ["{{ name }}"] = "{{ value }}",
{% endfor %}  },
  ui = {
{% for name, value in ui.items() %}    ["{{ name }}"] = "{{ value }}",
{% endfor %}  },
  ansi = { {% for value in colors.ansi %}"{{ value }}", {% endfor %}},
}
