-- Monitor layout. nwg-displays can write this file for you.
-- https://wiki.hypr.land/Configuring/Monitors/
-- scale = "auto" tends to pick 1.5 on 1080p laptops, which feels oversized; on HiDPI
-- screens raise scale to 1.25, 1.5 or 2 (`hyprctl monitors` shows each output's name).
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })
