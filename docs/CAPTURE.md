# Recording takes

Two adapters: `web` (any website; see "Websites" below) and `gpui-devtools` (a native app with a lockstep hook).

A take is a script of harness lines played into the app, recorded in lockstep. Write it in
`takes/<film>.py`, one branch per take, with `promio.director`:

```python
import sys
from promio.director import *
take = sys.argv[1]
s = start() + home()
if take == 'side':
    s += rec('side') + wait(700)
    s += drag([(174, 476), (150, 400), (96, 292)], speed=470, hold=0.62, settle=110)   # hover so the folder springs open
    s += click(69, 228) + wait(900) + stop()
emit(s)
```

| helper | does |
|---|---|
| `start(w, h)` | window size, a pause for the library to load |
| `rec(name)` / `stop()` | start / stop recording to `<name>.mp4` |
| `move(x, y)` | travel there: duration by Fitts's law, minimum-jerk easing, a slight arc |
| `click(x, y)` `dclick` `hover(x, y, dwell)` | travel, a beat, press |
| `drag(path, speed, hold, settle)` | press, one eased sweep along the polyline, optional hover, release |
| `scroll(x, y, dy)` | a flick: quick off the mark, a long glide |
| `typing(text, ms)` | one key at a time with a typist's uneven rhythm |
| `key(k)` `search_open(title)` `files_in(paths, frm, to)` | keys, ⌘J-open, a Finder drag in |
| `shot(name)` | a still (probe runs keep these and drop the recording) |

## The loop

1. `promio take FILM TAKE --probe` — stills only, each with a coordinate grid (numbers every 100 pt). Read the
   targets off the grid; fix the script until every press lands. Remember that the layout moves as you act
   (an opened folder pushes the rows under it down).
2. `promio take FILM TAKE` — records, then reports: changed frames per second (moving seconds should read
   50–60), the events with their times and positions, a sheet of frames at each event, and ingests the clip
   (`public/clips/FILM/TAKE.mp4`) with its pointer track. A take whose events are all stamped 0 s (the screen
   was locked, the window did not draw) is not ingested.
3. A later take that must start where an earlier one ended: `--lib work/FILM/EARLIER/lib`.
4. `--fps 120` records at 120 fps (twice the work, the same script).

## Rules (they protect the person whose computer this is)

- The screen must be unlocked while recording (windows do not draw otherwise).
- No `activate` (it takes focus), no `open`, no clicking links, printing, Quick Look or "Show in Finder".
- The clipboard is fake: `clip ...` before `key cmd-v`, never the real one.
- Never point a take at real user data: `capture.library` is a demo library, copied fresh for every take.
- `capture.prefs` (`{"files": [globs in the library copy], "set": {...}}`) is merged into the app's settings files of
  every copy, so takes don't depend on the library's settings or the app's defaults. Quiet sets `spell_check` and
  `grammar_check` false there: no spelling squiggles on camera.

## Websites (adapter `web`)

`"capture": {"adapter": "web"}` (optionally `"toolbar": "text in the address bar"`, default the host of the first
page). Start the take with `page(url)`; everything else in `promio.director` works the same, plus `pagescroll(y, ms)`.

```python
s = page('https://example.com/', settle=3000)      # viewport, open, wait (real time), start the virtual clock
s += shot('start')                                  # probe still
s += rec('intro') + click(720, 400) + pagescroll(900, 1400) + scroll(720, 500, 400) + stop()
```

What happens: Chrome (or Chromium; `PROMIO_CHROME`) runs headless with a throwaway profile. Before any page
script runs, the page's clock (`performance.now`, `Date.now`, `requestAnimationFrame`, `setTimeout`,
`setInterval`) is swapped for a virtual one in every same-origin frame. After `clock`, each video frame: pending
input events run, the clock advances 1/60 s, a screenshot is taken. CSS transitions driven by the compositor are
not on that clock; JS, canvas and WebGL animation are.

Raw steps (what the helpers print; one per line):

| step | does |
|---|---|
| `viewport W H SCALE` | CSS size and device scale (before `goto`) |
| `goto URL` | open (launches Chrome the first time) |
| `sleep MS` / `until JS` | real-time wait / wait for a condition (before `clock`) |
| `eval JS` | run JavaScript in the page (set up state, dismiss a banner) |
| `scrollto Y` | jump the page (before recording) |
| `clock` | start virtual time |
| `record @OUT/NAME.mp4` / `record stop` | start / stop a clip |
| `shot NAME` | a still |
| `wait MS` | video time |
| `move X Y`, `glide X Y MS [BOW]` | pointer jump / human travel |
| `click`, `dclick`, `rclick X Y`, `down X Y`, `up X Y` | presses |
| `dragpath MS X Y X Y …` | an eased sweep through points (between `down` and `up`) |
| `scroll X Y DY MS` | a wheel flick over (X, Y) |
| `pagescroll Y MS` | the page scrolls itself to Y |
| `key [cmd-]K`, `typing MS TEXT` | keys, typing |

Environment for `promio take … --env K=V`: `WEBCAP_LANG=en-US` (page language), `WEBCAP_TOOLBAR=0` (no toolbar),
`WEBCAP_CONSOLE=1` (page console to the log).

## Native apps (adapter `gpui-devtools`)

The app reads the script file named by `FDL_SCRIPT` (the same steps as above, with `resize W H` instead of
`viewport`/`goto`), writes stills to `FDL_SHOTS`, and with `FDL_LOCKSTEP=1` advances its animation clock exactly one
frame (1/`FDL_RECORD_FPS` s) per encoded frame, writing `<clip>.mp4` and `<clip>.mp4.cursor` (`t x y what`
lines: `move`, `down`, `up`, `click`, `key`). Any app that implements this can use the adapter; Quiet.md's
devtools build is the reference implementation.
