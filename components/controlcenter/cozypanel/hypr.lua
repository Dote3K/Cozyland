Cozy.bind("SUPER + C", Cozy.run("controlcenter.toggle"), "[Menu] control center")
hl.layer_rule({ name = "cozy-controlcenter", match = { namespace = "^cozy-controlcenter$" }, animation = "slide" })
hl.layer_rule({ name = "cozy-controlcenter-center", match = { namespace = "^cozy-controlcenter-center$" }, animation = "popin 90%" })
hl.layer_rule({ name = "cozy-controlcenter-backdrop", match = { namespace = "^cozy-controlcenter-backdrop$" }, no_anim = true })
