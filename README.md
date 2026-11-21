# Promio

Product films from the product itself, made by an agent at the keyboard.

Promio is a command line tool. An agent (or a person) writes a short recording script and a film spec in
JSON; Promio records the app frame-exact, composes it on a graded photographic backdrop with a camera that
follows the work, scores it, renders it, and checks the result before anyone has to watch it.

```
promio take folders side --probe     # stills with a coordinate grid: read click targets off them
promio take folders side             # record at 60 fps in lockstep; motion report, events, ingest
promio still folders 2 5.5 11 18     # stills of the composed film in ~0.5 s each
promio render folders                # 30 s film in about 70 s (chunks, hardware encoding)
promio render folders --blur 2       # render at 120 fps, average pairs: motion blur
promio check folders                 # frozen clips, still stretches, loudness, review sheets
promio autocam folders --write       # a first camera from the pointer events
promio timeline folders              # one picture: shots, captions, events, zoom, idle, problems
```

## Five-minute start: a film of a website

```sh
git clone https://github.com/s1dashu/promio && cd promio
pip install -r requirements.txt          # numpy, scipy, Pillow
cd engine && npm install && cd ..        # the renderer (Remotion)
ln -s "$PWD/bin/promio" ~/.local/bin/promio
promio doctor                            # ffmpeg, node 20+, Chrome or Chromium

cd examples/website                      # records quiet.md's first screen
promio take site intro --probe           # stills with a coordinate grid: work/site/intro/grid/
promio take site intro                   # frame-exact 60 fps recording, ingested as a clip
promio score site && promio render site  # out/site.mp4, a 9 s film
```

Your own site: `promio init mysite --web https://example.com` writes a project and a starter take script
(`takes/site.py`); add an icon (`public/icon.png`) and a backdrop photo (`promio photo add` + `promio photo bake`),
then `promio new site` for a film spec.

## Why it exists

Agents are good at writing JSON and running commands, and bad at three things product films need:
timing (drags that stutter, clicks that do not look human), taste (flat backdrops, generic type), and judging
their own work. Promio makes the first a property of the recorder, puts the second in defaults measured from
reference work, and turns the third into checks and a blind-review brief.

| Problem | What Promio does |
|---|---|
| Recordings stutter (a busy machine drops frames) | Lockstep capture: the app's animation clock advances exactly one frame per captured frame. Always a true 60 (or 120) fps, however slow the machine |
| The pointer looks robotic | Minimum-jerk travel with a slight arc, Fitts's-law durations, a beat before each press, eased drags (`promio.director`) |
| Static framing | A spring camera that moves the whole stage (the window is never cropped inside its own frame); `autocam` writes a first pass from the pointer events |
| Backdrops look cheap | Photographs graded to colour statistics measured on reference work (CIELAB mean/std transfer + luminance decile matching), blurred, a Markdown-character halftone that follows the photo's shadows, still grain |
| Renders take half an hour | Static work done once per tab, chunked rendering, hardware encoding: ~70 s for 30 s at 1080p60 |
| Mistakes are found by watching | `lint` finds frozen clips, overlong captions, missing files, and — computing the camera exactly as the renderer does — a pointer that leaves the picture or a press under a caption; `check` measures motion per second, still stretches and loudness and lays out review sheets |
| The maker rates their own work | `critique` writes a brief for a reviewer with no context |

## Rendering: 2.6× faster than a plain Remotion render

Promio renders with Remotion, but not the way `renderMedia` does out of the box. Measured on the same 27 s film
(1920×1080, 60 fps, 1,620 frames, a photographic backdrop with a per-frame character halftone, a moving camera,
captions), the same bundle, an Apple M5 Pro with 15 cores:

| | wall time | CPU used (user + sys ÷ wall) |
|---|---|---|
| plain Remotion (`renderMedia` defaults: one pass, default concurrency, x264) | 203.6 s | 2.5 cores |
| `promio render` | **78.6 s** (two runs: 78.6, 78.6) | 4.8 cores |

What makes the difference:

- **Chunks.** One long `renderMedia` slows down as it goes (a browser session accumulating work). Promio renders
  5 s chunks, muted, joins them without re-encoding (`ffmpeg -c copy`), and lays the soundtrack on once at the end.
- **The machine, minus what you need.** All cores but three (`PROMIO_SPARE_CORES`) as parallel tabs, at low priority
  (`nice 15`): the render takes what is idle and the machine stays usable while it runs.
- **Hardware encoding** (VideoToolbox, 36 Mbit/s) instead of x264, so the CPU draws frames instead of compressing them.
- **Static work once per tab.** The backdrop's grading, blur, luminance map and glyph atlas are prepared once when
  a tab opens, not on every frame; the camera path is computed once per film.
- **One bundle per source change**, cached by a hash of `engine/src`; a project's `public/` is linked, not copied.

Reproduce: `promio render FILM`, then `node engine/bench-baseline.mjs PROJECT FILM out.mp4` (the plain-Remotion run
on the same bundle). The two files differ in encoder and size (hardware 36 Mbit/s vs x264 CRF 18).

## What Promio does that a renderer alone cannot

Remotion turns React into video; it does not record your product, move a pointer, or look at the result. Those
are most of the work of a product film, and they are what the rest of Promio is:

- **Frame-exact recording of a live product.** Websites: the page's clock is replaced by a virtual one that
  advances one frame per screenshot (`promio/webcap.mjs`). Native apps: a lockstep hook does the same. Either way
  a take is a true 60 (or 120) fps however slow the capture, with real input events.
- **A hand on the mouse.** Pointer travel by Fitts's law with minimum-jerk easing and a slight arc, a beat before
  each press, drags with an overshoot and correction, uneven typing (`promio/director.py`).
- **Targets you can read.** `take --probe` takes stills with a coordinate grid, so an agent reads where to click
  instead of guessing; every take reports its clicks with a frame at each one.
- **A camera that follows the work.** The pointer track recorded with each take drives the camera's follow, and
  `autocam` writes a first camera from it (push in on drags, lean in on clicks).
- **Checks without watching.** `lint` recomputes the camera exactly as the renderer does (`promio/framing.py`) to
  catch a pointer that leaves the picture or a press under a caption, plus frozen clips and caption timing;
  `check` measures motion per second, still stretches and loudness (EBU R128) on the rendered file and lays out
  review sheets; `timeline` draws the whole film's structure in one picture.
- **Backdrops graded to a reference.** `photo bake` matches a photograph to a reference image's colour statistics
  (CIELAB mean/std transfer plus luminance-decile matching) before blurring it.
- **Sound fitted to the film.** `score` synthesises music whose bar lines meet the closing card and whose effects
  land on the recorded clicks; `music` levels a real track to −18 LUFS.
- **A judge who is not you.** `critique` writes a brief and frames for a reviewer with no context.

## Install

Requirements: Python 3.9+ with numpy, scipy and Pillow (`requirements.txt`), Node 20+, ffmpeg, and Chrome or
Chromium for web takes (`PROMIO_CHROME` points at a binary anywhere else). Developed on macOS, where renders use
hardware encoding (VideoToolbox); elsewhere they fall back to x264. `photo gen` needs the `codex` CLI (optional:
`photo add` takes any photograph). `promio doctor` checks all of it.

## A project

A folder with `promio.json` (see `promio/project.py` for every field):

```json
{
 "name": "website",
 "brand": {"name": "Quiet.md", "icon": "icon.png", "endSub": "Recorded from quiet.md with Promio"},
 "capture": {"adapter": "web", "window": [1440, 900]},
 "fps": 60
}
```

(`examples/website/`. A web take's viewport is 1440×852 plus a 48 px toolbar: a 1440×900 window.)

- The film id and the take script share a name: `promio take site intro` runs `takes/site.py intro` and its clip
  `site/intro` plays in `films/site.json`.
- `takes/<film>.py <take>` prints the recording script (`from promio.director import *`).
- `films/<film>.json` is the film; `tracks/<film>.json` the pointer tracks (written by `take`).
- `public/` holds clips, photographs (`photo/`), audio and the brand icon.

The film format and the recording commands are documented in [docs/FILM.md](docs/FILM.md) and
[docs/CAPTURE.md](docs/CAPTURE.md); the way of working in [skill/promio/SKILL.md](skill/promio/SKILL.md).

## Capture adapters

- **`web`** — any website or web app. Headless Chrome with its own throwaway profile; the page's clock
  (`performance.now`, `Date.now`, `requestAnimationFrame`, timers) is replaced by a virtual one that advances
  exactly one frame per captured frame, so CSS/JS/canvas/WebGL animation comes out at true 60 fps however slow the
  capture. Pointer and keys are real browser input; a browser toolbar is drawn on top. See [docs/CAPTURE.md](docs/CAPTURE.md).
- **`gpui-devtools`** — a native app that ships a scripted driver with lockstep recording (Quiet.md's devtools
  build does; the patch lives in that project). Bring your own app by implementing the same small line protocol
  (docs/CAPTURE.md, "Native apps"); without such a hook a native app cannot be recorded frame-exact.

## Licence notes

Promio is MIT-licensed (LICENSE). The renderer uses Remotion, which is free for individuals and small teams and needs a company licence above
that size; check its terms before distributing Promio commercially. Fonts are Inter and Geist Mono (OFL).
Music is synthesised (`promio score`), so there is nothing to license.
