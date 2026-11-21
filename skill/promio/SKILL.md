---
name: promio
description: Make or improve a product film (launch video, feature promo, social clip) of a real app with the promio CLI — record the app frame-exact, compose it on a graded photographic backdrop with a camera that follows the work, score, render, and check it. Use when asked for a promo, launch or feature video of an app, a product screen recording to post, or changes to one already made with promio.
---

# Product films with Promio

The product is the film: the app window is on screen from the first frame to the closing card. Camera,
captions, backdrop and sound only make what happens in the window easier to see. No abstract opener.

`promio` is on PATH. Every command finds the project (`promio.json`) from the current folder upwards and
prints the paths of what it made. **Open the images it names — that is how you see the work.** `promio doctor`
if anything seems missing.

## Command map — reach for these instead of doing it by hand

| You need to… | Run | Instead of |
|---|---|---|
| know where to click | `promio take FILM TAKE --probe` (the take script sees `PROBE=1` in its environment), open `work/FILM/TAKE/grid/*.jpg` (numbers every 100 pt) | guessing coordinates and re-recording |
| record a take | `promio take FILM TAKE` (60 fps lockstep; reports motion, events, idle; ingests the clip) | ffmpeg / screen recording |
| know when things happen | `promio events FILM` (clip time → film time, idle stretches to cut) | scrubbing video |
| a first camera | `promio autocam FILM` then `--write` | writing camera keys from scratch |
| see the whole film's structure | `promio timeline FILM` → one picture of shots, captions, events, zoom, idle, problems | reading JSON |
| catch mistakes before rendering | `promio lint FILM` (frozen clips, caption length/overlap, pointer off-picture, a press under a caption, zoom > 2.2, missing files) | rendering to find out |
| look at frames | `promio still FILM 2 5.5 11 18` (~0.5 s each, plus a sheet) | rendering the film |
| a quick full look | `promio render FILM --draft` | — |
| the film | `promio render FILM` (~75 s for 30 s, low priority, machine stays usable); `--blur 2` adds motion blur | — |
| verify the result | `promio check FILM` → `work/FILM/check/every-*.jpg`, `moves.jpg` | watching it |
| a judge who is not you | `promio critique FILM --refs 'refs/*'` → give `brief.md` to a fresh agent | rating your own work |
| music | `promio music FILM TRACK --at S --credit … --license …` for a real track (preferred: synthesised music sounds thin); `promio score FILM` as a fallback | — |
| a backdrop | `promio photo gen NAME "sharp, in-focus photograph of …"` → `promio photo bake NAME --target REF [--blur 0.45]` → `promio photo sheet` | CSS gradients |
| colour targets from references | `promio ref add IMAGE --name N` | eyeballing |

## The loop

1. **Brief.** One angle per 30 s film; 5–8 shots, one idea each, each on the richest screen that shows it.
   Write the closing line first. Only released features; only numbers you measured.
2. **References.** 4–10 frames of work at the level wanted. `promio ref add` each. Write down what makes them
   good (layers, amounts, sizes) before building anything.
3. **Backdrop.** Ask codex for *sharp, deep-focus* photographs with big silhouettes (trees, ridges, skylines);
   the blur comes later and shapes must survive it. Bake against a reference target, look at the sheet.
4. **Takes.** `takes/FILM.py` with `promio.director` (docs/CAPTURE.md). Probe → fix targets → record. Moving
   seconds should report 50–60 changed frames and no held frames.
5. **Spec.** `promio new FILM`; set shots from `promio events`; `promio autocam FILM --write`; captions;
   `promio lint FILM` until it prints nothing; `promio timeline FILM` to check pacing.
6. **Stills, then the person.** `promio still` at the key moments; look at each at full size; show the person
   and get a go-ahead before rendering.
7. **Blind review** with `promio critique` until a fresh reviewer scores within a point of the references.
8. **Render, check, listen.** `promio score`, `promio render`, `promio check`; look at the sheets; a person
   listens to the sound (you cannot).

## Taste

- **Backdrop**: a photograph's light, graded to a reference (CIELAB L std 21–34: deep shadows, near-white
  highlights); one hue family plus its complement at most; green only as teal; the Markdown-character
  halftone and fine grain come with the field.
- **Composition**: window about 76% of the frame width; the camera moves the whole stage (the window is
  never cropped inside its own frame); captions large (40 px), one line, under the window.
- **Camera**: wide only to establish (≤ 1.5 s); push in for small actions (z 1.3–1.9, follow on); keep grids
  wide enough to show all columns (z ≤ 1.15); something changes at least every 3 s.
- **Pointer**: `drag()` already moves like a hand (curved path, fast out, slow in, a small overshoot and correction); don't slow it down with `speed`. Hold ~0.6 s over a folder so it springs open, no longer; a beat before each click.
- **Drags read as motion only if the camera lets them**: during a drag follow lightly (`follow` ≈ 0.3, `w` ≈ 3.6 — what `autocam` writes); a camera locked on the pointer turns a drag into a pan.
- **Motion blur for anything fast**: record such takes with `--fps 120` and render with `--blur 2`.
- **Type**: Inter, white, sentence case, ≤ 7 words, one emphasised phrase at most.
- **Sound**: a calm real track, levelled to −18 LUFS, faded out under the closing card; no busy synthesised scores.
- **Banned**: beige/cream stages, saturated full-spectrum gradients, monospace uppercase labels, decorative
  serif italics, eyebrow labels, 01/02/03 counters, glowing orbs, shockwave rings, emoji, imagery some viewers
  find upsetting (anatomy, medical, violence).

## Websites

`promio init DIR --web URL` for a web project; take scripts start with `page(url)` (docs/CAPTURE.md, "Websites").
The film id must equal the take script's name (`takes/site.py` → `films/site.json`), or the pointer track is lost.
Set up page state (log in, dismiss banners, delete demo content you do not want on screen) before `clock`.

## Facts that cost time to learn

- Recording needs the screen unlocked (Promio refuses otherwise; windows do not draw while locked).
- A take that continues an earlier one: `--lib work/FILM/EARLIER/lib`.
- Script durations (`wait`, `glide`, `dragpath`, `scroll`, `typing`) are exact video time.
- Platforms play 60 fps at most: 120 fps is for motion blur and slow motion, not delivery.
- Renders run at low priority on all cores but 3 (PROMIO_SPARE_CORES); don't start a second render at the same time.
