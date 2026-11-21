# The film spec (`films/<id>.json`)

Times are film seconds. Window coordinates are the app's own points (a 1440×900 window: x 0–1440, y 0–900).

```json
{
 "id": "folders", "dur": 30, "fps": 60, "win": [1440, 900], "music": "audio/folders.wav",
 "open": {"t1": 1.0, "kicker": "folders"},
 "field": {"photo": "sharp-lavender-hills", "mask": "low"},
 "shots": [
  {"clip": "folders/side", "start": 0, "from": 0.7},
  {"clip": "folders/home", "start": 9.2, "from": 0.3, "speed": 1, "cursor": true}
 ],
 "cam": [
  {"t": 0, "z": 1},
  {"t": 0.8, "z": 1.6, "x": 200, "y": 400, "follow": 0.85},
  {"t": 6.4, "z": 1.0}
 ],
 "captions": [{"t0": 1.2, "t1": 3.5, "text": "Drag a note. The folder *opens for it.*"}],
 "stats": [{"t0": 7, "t1": 11, "value": "4.7", "unit": "ms", "label": "per frame · scrolling"}],
 "end": {"t0": 26.4, "line": "Folders that *behave.*"}
}
```

| field | meaning |
|---|---|
| `dur`, `fps` | length; frame rate (default 60). `promio render --blur 2` renders at 2× and averages |
| `win` | the recorded window size in points |
| `open` | the name plate under the frame for the first `t1` seconds; `kicker` is the word after the name |
| `field` | the backdrop: `photo` (a baked photograph, see `promio photo`), `mask` where the character halftone gathers (`low`, `high`, `left`, `right`, `all`), optional `drift` [dx, dy] px over the film, `mosaic` strength, `tint` (duotone colour), `exposure`, `shade` (the colour the lower frame sinks into) |
| `shots` | which clip plays from when: `clip` is `<film>/<take>` (public/clips), `start` film time, `from` clip time, `speed` (≤ 2), `cursor: false` hides the pointer, `files` names the cards a Finder drag carries |
| `cam` | camera keys: `z` zoom (1 = the whole window; inside the frame a push-in is damped to 60%), `x`/`y` the point looked at, `follow` 0–1 how much to follow the pointer, `w` spring stiffness (default 5.2). Unset fields keep their last value |
| `captions` | one line under the frame (a frosted pill); `*phrase*` marks emphasis |
| `stats` | a measured number pinned to the frame's corner while the thing it measures is on screen |
| `end` | the closing card from `t0`: icon, name, `line`, and the brand's `endSub` (or `sub`) |

## Rules of thumb (what `lint` and `check` look for)

- A clip must last as long as its shot: `from + (next.start − start) × speed` ≤ clip length, or the picture freezes.
- Zoom at most 2.2; keep Home-like grids at ≤ 1.15 so the whole grid shows; push in on small targets only.
- Something changes at least every 3 s before the closing card.
- Captions: seven words or fewer, at least 0.25 s per word + 0.8 s, never overlapping, never into the closing card.
- Wide (z 1) only to establish or breathe, 1.5 s at most.

## Finding times

`promio events <film>` lists every press, release and click with its clip time and the film time it lands at,
so camera keys and captions can be placed on the action instead of guessed.
