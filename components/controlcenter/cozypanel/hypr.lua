Cozy.bind("SUPER + C", Cozy.run("controlcenter.toggle"), "[Menu] control center")
hl.layer_rule({ name = "cozy-controlcenter", match = { namespace = "^cozy-controlcenter$" }, animation = "popin 94%" })
hl.layer_rule({ name = "cozy-controlcenter-center", match = { namespace = "^cozy-controlcenter-center$" }, animation = "popin 94%" })
