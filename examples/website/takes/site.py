"""The example: quiet.md's first screen. Coordinates are CSS px of the 1440x852 viewport (read off the probe grid).

    promio take site intro --probe   stills with a grid: work/site/intro/grid/
    promio take site intro           record (frame-exact, 60 fps)
"""
import sys
from promio.director import *
take = sys.argv[1]
s = page('https://quiet.md/', settle=3000)    # 1440x852 viewport + a 48 px toolbar = a 1440x900 window
s += shot('start')
if take == 'intro':
    s += rec('intro') + wait(900)
    s += hover(760, 370, 700)                  # the headline
    s += hover(520, 455, 600)                  # Download for macOS
    s += hover(726, 455, 500)                  # Windows
    s += hover(918, 455, 700)                  # Linux
    s += scroll(720, 500, 260, 1100) + wait(900)   # a flick: the live notebook rises into view
    s += stop()
emit(s)
