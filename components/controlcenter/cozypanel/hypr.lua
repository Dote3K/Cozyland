Cozy.bind("SUPER + C", Cozy.run("controlcenter.toggle"), "[Menu] control center")
-- A short pop with a fade: a full slide of a tall panel jumps 100px+ a frame at 60Hz.
hl.layer_rule({ name = "cozy-controlcenter", match = { namespace = "^cozy-controlcenter$" }, animation = "popin 94%" })
hl.layer_rule({ name = "cozy-controlcenter-center", match = { namespace = "^cozy-controlcenter-center$" }, animation = "popin 94%" })
