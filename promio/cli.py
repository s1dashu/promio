"""promio — make product films from the product itself, with an agent at the keyboard.

  promio doctor                      check the tools promio needs
  promio init [dir] [--web URL]      start a project (promio.json and folders); --web: record a website
  promio new FILM                    a film spec to start from

  promio take FILM TAKE [--probe]    record a take (lockstep, 60/120 fps); --probe: stills with a coordinate grid
  promio events FILM [CLIP]          pointer events and idle stretches of the clips, in clip time and film time
  promio autocam FILM [--write]      a first camera from the pointer: push in on drags, lean in on clicks
  promio timeline FILM               one picture: shots, captions, events, zoom curve, idle, framing problems

  promio still FILM T [T...]         stills at film seconds, one browser, a contact sheet
  promio render FILM [--draft]       the film (hardware encoded); --blur 2: render 2× fps, average to motion blur
  promio lint FILM                   spec checks: frozen clips, captions, zoom, missing files, framing
  promio check FILM                  lint + the rendered film: motion per second, still stretches, loudness, review sheets
  promio score FILM                  original music and sound effects fitted to the film
  promio music FILM FILE [--at S]    use a track (free or licensed) instead; levelled, faded, credited
  promio critique FILM --refs GLOB   a brief for a blind reviewer (an agent with no context)

  promio photo gen NAME "PROMPT"     a photograph from codex's image tool
  promio photo add FILE [--name]     bring in a photograph (credit it with --credit)
  promio photo bake NAME [--target]  grade toward a reference and blur into a backdrop field
  promio photo stats [NAME...]       colour statistics (same measure as references)
  promio ref add IMAGE --name N      measure a reference image into a grade target

Run any command with -h for its options. Projects are found from the current folder upwards.
"""
import argparse, json, os, pathlib, shutil, subprocess, sys, time
from . import project as P, capture, media, engine, lint as L, photo as PH, framing as FR

HERE = pathlib.Path(__file__).resolve().parent.parent


def say(*a): print(*a, flush=True)


def ok(b): return '✓' if b else '✗'


# ---------- setup ----------

def cmd_doctor(a):
    def has(cmd): return shutil.which(cmd) is not None
    checks = [('ffmpeg', has('ffmpeg')), ('ffprobe', has('ffprobe')), ('node', has('node')),
              ('engine deps (engine/node_modules)', (engine.ENGINE / 'node_modules' / '@remotion' / 'renderer').exists()),
              ('codex (photo gen, optional)', has('codex'))]
    chrome = os.environ.get('PROMIO_CHROME') or next((c for c in ('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium',
              '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser') if os.path.exists(c)), None)
    checks.append(('Chrome or Chromium (web adapter; PROMIO_CHROME to point at one)', bool(chrome)))
    try:
        import numpy, scipy, PIL  # noqa
        checks.append(('python: numpy scipy pillow', True))
    except ImportError: checks.append(('python: numpy scipy pillow', False))
    enc = subprocess.run(['ffmpeg', '-hide_banner', '-encoders'], capture_output=True, text=True).stdout if has('ffmpeg') else ''
    checks.append(('hardware encoding (videotoolbox, optional: x264 otherwise)', 'videotoolbox' in enc))
    for k, v in checks: say(f'  {ok(v)} {k}')
    try:
        proj = P.find(); say(f'  project: {proj.root}  (capture adapter: {proj.capture.get("adapter", "gpui-devtools")})')
        if proj.capture.get('adapter', 'gpui-devtools') == 'gpui-devtools':
            b = proj.root / proj.capture.get('bin', '')
            say(f"  {ok(b.exists())} capture binary {b}")
    except SystemExit: say('  (no project here)')


def cmd_init(a):
    root = pathlib.Path(a.dir).resolve(); root.mkdir(parents=True, exist_ok=True)
    if (root / 'promio.json').exists(): sys.exit(f'promio: {root}/promio.json exists')
    cap = ({'adapter': 'web', 'window': [1440, 900]} if a.web else
           {'adapter': 'gpui-devtools', 'bin': 'bin/app-devtools', 'library': 'work/lib-base', 'window': [1440, 900], 'env': {}})
    conf = {'name': a.name or root.name, 'brand': {'name': a.brand or root.name, 'icon': 'icon.png', 'endSub': ''},
            'paths': P.DEFAULT_PATHS, 'capture': cap, 'fps': 60}
    (root / 'promio.json').write_text(json.dumps(conf, indent=1))
    for d in ('films', 'tracks', 'public/clips', 'public/photo', 'public/audio', 'takes', 'work', 'out', 'refs'): (root / d).mkdir(parents=True, exist_ok=True)
    (root / 'grades.json').write_text(json.dumps({'targets': {}, 'photos': {}}, indent=1))
    if a.web:
        (root / 'takes' / 'site.py').write_text(f'''"""promio take site intro --probe   (stills with a grid: read targets off work/site/intro/grid/)
promio take site intro           (record)"""
import sys
from promio.director import *
take = sys.argv[1]
s = page({a.web!r})                         # 1440x852 viewport + a 48 px toolbar = a 1440x900 window
s += shot('start')
if take == 'intro':
    s += rec('intro') + wait(800)
    s += move(720, 400) + wait(300)
    s += pagescroll(600, 1400) + wait(500)    # the page scrolls itself
    s += scroll(720, 450, 400) + wait(600)    # a wheel flick under the pointer
    s += stop()
emit(s)
''')
        say(f'{root}/promio.json — a web project. Next: put an icon at public/icon.png, a photo with `promio photo add`,'
            f' then `promio take site intro --probe` and edit takes/site.py')
    else: say(f'{root}/promio.json — set brand, capture.bin and capture.library; put the app icon at public/icon.png')


def cmd_new(a):
    proj = P.find(); p = proj.film_path(a.film)
    if p.exists(): sys.exit(f'promio: {p} exists')
    w = proj.capture.get('window', [1440, 900])
    film = {'id': a.film, 'dur': 30, 'win': w, 'music': f'audio/{a.film}.wav', 'open': {'t1': 1.2, 'kicker': a.film},
            'field': {'photo': a.photo or 'PHOTO', 'mask': 'low'},
            'shots': [{'clip': f'{a.film}/TAKE', 'start': 0, 'from': 0.5}],
            'cam': [{'t': 0, 'z': 1}, {'t': 0.8, 'z': 1.5, 'x': w[0] / 2, 'y': w[1] / 2, 'follow': 0.7}, {'t': 26.4, 'z': 1}],
            'captions': [{'t0': 1.5, 't1': 4.5, 'text': 'What the viewer sees. *The point.*'}],
            'end': {'t0': 26.4, 'line': 'One line. *The promise.*'}}
    proj.films.mkdir(parents=True, exist_ok=True); proj.save_film(film); say(p)


# ---------- capture ----------

def cmd_take(a):
    proj = P.find()
    env = dict(kv.split('=', 1) for kv in a.env or [])
    out, secs, bad = capture.run(proj, a.film, a.take, probe=a.probe, lib=a.lib, fps=a.fps, extra_env=env, name=a.name)
    name = getattr(a, 'name', None) or pathlib.Path(a.take).stem
    say(f'{proj.rel(out)}  ({secs:.0f}s)')
    for b in bad: say(f'  ! {b}')
    win = proj.capture.get('window', [1440, 900])[0]
    shots = sorted(p for p in out.glob('*.png') if p.name != 'toolbar.png')
    if shots:
        sd = out / 'grid'; sd.mkdir(exist_ok=True)
        for s in shots: media.grid(media.Image.open(s), win).save(sd / (s.stem + '.jpg'), quality=85)
        say(f'  {len(shots)} stills with a {50}pt grid (numbers every 100pt; read click targets straight off them): {proj.rel(sd)}/')
        media.sheet([media.Image.open(s) for s in shots], [s.stem for s in shots], cols=3, width=800, out=out / 'stills.jpg')
        say(f'  overview: {proj.rel(out / "stills.jpg")}')
    vid = out / f'{name}.mp4'
    if a.probe or not vid.exists():
        if not a.probe: say('  (no recording: does the script have `record @OUT/<name>.mp4`?)')
        return
    # every clip the script recorded is reported and ingested, the take's own first
    for vid in [vid] + sorted(v for v in out.glob('*.mp4') if v.stem != name):
        if len(list(out.glob('*.mp4'))) > 1: say(f'  — {vid.stem}')
        _report_clip(a, proj, out, vid, vid.stem)


def _report_clip(a, proj, out, vid, name):
    per, ch, fps = media.motion(vid)
    # a stutter is a held frame inside motion: changed, unchanged, changed
    c = list(ch); holes = [i for i in range(1, len(c) - 2) if c[i - 1] and not c[i] and (c[i + 1] or c[i + 2])]
    kt = [e[0] for e in capture.events(str(vid) + '.cursor') if e[3] == 'key']
    holes = [i for i in holes if not any(abs(i / fps - k) < 0.25 for k in kt)]
    low = sorted({int(i / fps) for i in holes})
    say(f'  {media.probe(vid)["dur"]:.2f}s at {fps:.0f} fps; changed frames per second: {" ".join(str(n) for n in per)}')
    if low: say(f'  ! held frames inside motion (stutter) at seconds {low} ({len(holes)} frames)')
    else: say('  ✓ no held frames inside motion')
    ev = [e for e in capture.events(str(vid) + '.cursor') if e[3] in ('click', 'down', 'up', 'filedrop', 'key')]
    keys = [e for e in ev if e[3] == 'key']; ev = [e for e in ev if e[3] != 'key']
    say('  events: ' + '  '.join(f'{w}@{t:.2f}({x:.0f},{y:.0f})' for t, x, y, w in ev) + (f'  + {len(keys)} keys {keys[0][0]:.2f}–{keys[-1][0]:.2f}s' if keys else ''))
    ts = sorted({0.3, *[e[0] for e in ev], max(0, media.probe(vid)['dur'] - 0.3)})
    media.sheet([media.frame(vid, t, 800) for t in ts], [f'{t:.2f}s' for t in ts], cols=4, width=640, out=out / f'events-{name}.jpg' if name != out.name else out / 'events.jpg')
    say(f'  frames at each event: {proj.rel(out / (f"events-{name}.jpg" if name != out.name else "events.jpg"))}')
    sp = FR.idle([[t, x, y, w] for t, x, y, w in capture.events(str(vid) + '.cursor')], ch, fps)
    if sp: say('  idle (nothing moves; cut with from/start): ' + '  '.join(f'{a:.2f}–{b:.2f}s' for a, b in sp))
    allev = capture.events(str(vid) + '.cursor')
    broken = len(allev) > 5 and max(e[0] for e in allev) < 0.05
    if broken: say('  ✗ every pointer event is stamped 0s: the app drew no frames (screen locked or window hidden). Not ingested.')
    if not a.no_ingest and not broken:
        dst = proj.public / 'clips' / a.film / f'{name}.mp4'
        capture.transcode(vid, dst)
        tr = proj.tracks_of(a.film); tr[f'{a.film}/{name}'] = [[t, x, y, w] for t, x, y, w in capture.events(str(vid) + '.cursor')]
        proj.save_tracks(a.film, tr)
        say(f'  ingested as clip "{a.film}/{name}" ({dst.stat().st_size / 1e6:.0f} MB) with its pointer track')


def cmd_events(a):
    proj = P.find(); film = proj.film(a.film); tr = proj.tracks_of(a.film)
    clips = [a.clip] if a.clip else sorted({s['clip'] for s in film['shots']} | set(tr))
    for c in clips:
        ev = [e for e in tr.get(c, []) if e[3] in ('click', 'down', 'up', 'filedrop')]
        say(f'{c}:')
        for t, x, y, w in ev:
            where = []
            for i, s in enumerate(film['shots']):
                if s['clip'] != c: continue
                nxt = film['shots'][i + 1]['start'] if i + 1 < len(film['shots']) else film['dur']
                ft = s['start'] + (t - s['from']) / s.get('speed', 1)
                if s['start'] <= ft < nxt: where.append(f'film {ft:.2f}s (shot {i})')
            say(f'  {w:8s} clip {t:6.2f}s  at ({x:.0f},{y:.0f})  ' + (', '.join(where) or 'not in the cut'))
        cp = proj.public / 'clips' / f'{c}.mp4'
        if c in tr and cp.exists():
            sp = FR.idle(tr[c], media.motion(cp)[1], media.probe(cp)['fps'])
            if sp: say('  idle (nothing moves): ' + '  '.join(f'{a:.2f}–{b:.2f}s' for a, b in sp))


# ---------- rendering ----------

def cmd_still(a):
    proj = P.find(); film = proj.film(a.film); fps = film.get('fps', 60)
    d = proj.work / a.film / 'stills'; d.mkdir(parents=True, exist_ok=True)
    frames = [min(round(float(t) * fps), round(film['dur'] * fps) - 1) for t in a.t]
    outs = [d / f'{float(t):06.2f}.png' for t in a.t]
    t0 = time.time(); engine.stills(proj, film, frames, outs, scale=a.scale)
    say(f'{len(outs)} stills in {time.time() - t0:.1f}s:')
    for o in outs: say(f'  {proj.rel(o)}')
    if len(outs) > 1:
        sh = d / 'sheet.jpg'; media.sheet([media.Image.open(o) for o in outs], [f'{float(t):.2f}s' for t in a.t], cols=a.cols, width=960, out=sh)
        say(f'  sheet: {proj.rel(sh)}')


def cmd_render(a):
    proj = P.find(); film = proj.film(a.film)
    E, W = L.check(proj, film)
    for e in E: say(f'  ✗ {e}')
    if E and not a.force: sys.exit('promio: fix the errors above first (or --force)')
    proj.out.mkdir(parents=True, exist_ok=True)
    out = pathlib.Path(a.out).resolve() if a.out else proj.out / f"{a.film}{'-draft' if a.draft else ''}.mp4"
    frames = None
    fps = film.get('fps', 60)
    if a.range:
        s, e = (float(x) for x in a.range.split('-')); frames = (round(s * fps), round(e * fps) - 1)
    from .lock import held
    with held('render'):
        _render(a, proj, film, out, frames, fps)


def _render(a, proj, film, out, frames, fps):
    if a.blur and a.blur > 1:
        f2 = dict(film, fps=fps * a.blur); tmp = out.with_suffix(f'.x{a.blur}.mp4')
        if frames: frames = (frames[0] * a.blur, frames[1] * a.blur)
        secs = engine.render(proj, f2, tmp, hw=not a.no_hw, scale=0.5 if a.draft else 1, frames=frames, concurrency=a.jobs)
        engine.motion_blur(tmp, out, fps, a.blur); tmp.unlink()
    else:
        secs = engine.render(proj, film, out, hw=not a.no_hw, scale=0.5 if a.draft else 1, frames=frames, concurrency=a.jobs)
    i = media.probe(out)
    say(f'{proj.rel(out)}  {i["dur"]:.2f}s {i["w"]}×{i["h"]} {i["fps"]:.0f}fps  rendered in {secs:.0f}s  {out.stat().st_size / 1e6:.0f} MB')


def cmd_lint(a):
    proj = P.find(); E, W = L.check(proj, proj.film(a.film))
    for e in E: say(f'  ✗ {e}')
    for w in W: say(f'  ! {w}')
    if not E and not W: say('  ✓ no problems found')
    return 1 if E else 0


def cmd_check(a):
    proj = P.find(); film = proj.film(a.film)
    say('spec:'); cmd_lint(a)
    vid = pathlib.Path(a.video) if a.video else proj.out / f'{a.film}.mp4'
    if not vid.exists(): sys.exit(f'promio: no {vid}: render it first')
    i = media.probe(vid); per, ch, fps = media.motion(vid)
    end = film['end']['t0']
    say(f'\nfilm: {proj.rel(vid)}  {i["dur"]:.2f}s {i["w"]}×{i["h"]} {fps:.0f}fps')
    say(f'  changed frames per second: {" ".join(str(n) for n in per)}')
    runs = [(s, e) for s, e in media.still_runs(ch, fps, a.still) if s < end]
    for s, e in runs: say(f'  ! nothing moves {s:.2f}–{e:.2f}s ({e - s:.1f}s)')
    lufs, peak = media.loudness(vid)
    if lufs is not None: say(f'  loudness {lufs:.1f} LUFS, peak {peak:.1f} dBFS' + ('' if -24 <= lufs <= -14 else '  ! outside −24…−14 LUFS'))
    if abs(i['dur'] - film['dur']) > 0.1: say(f'  ! duration {i["dur"]:.2f}s, spec says {film["dur"]}s')
    d = proj.work / a.film / 'check'; d.mkdir(parents=True, exist_ok=True)
    ts = [min(round(x * a.every, 2), round(i['dur'] - 0.1, 2)) for x in range(int(i['dur'] / a.every) + 1)]
    for k in range(0, len(ts), 12):
        part = ts[k:k + 12]
        media.sheet([media.frame(vid, t, 960) for t in part], [f'{t:.1f}s' for t in part], cols=3, width=640, out=d / f'every-{k // 12}.jpg')
    say(f'  a frame every {a.every}s: {proj.rel(d)}/every-*.jpg')
    # three consecutive frames inside each camera move and each pointer press
    moves = [k['t'] for k in film['cam'][1:] if k['t'] < end]
    tr = proj.tracks_of(a.film)
    for s_i, s in enumerate(film['shots']):
        nxt = film['shots'][s_i + 1]['start'] if s_i + 1 < len(film['shots']) else end
        for t, x, y, w in tr.get(s['clip'], []):
            if w in ('down', 'filedrop'):
                ft = s['start'] + (t - s['from']) / s.get('speed', 1)
                if s['start'] <= ft < nxt: moves.append(ft + 0.4)
    ims, labs = [], []
    for m in sorted(moves)[:16]:
        for dt in (0, 1 / fps, 2 / fps):
            tt = min(m + 0.35 + dt, i['dur'] - 0.1); ims.append(media.frame(vid, tt, 640)); labs.append(f'{tt:.3f}s')
    if ims:
        media.sheet(ims, labs, cols=3, width=640, out=d / 'moves.jpg')
        say(f'  three frames in a row inside each camera move and drag: {proj.rel(d / "moves.jpg")}')
    say('\nlook for: a pointer away from the action, a caption over what it names, a cut into a stale state, a push-in that crops the action.')


def cmd_score(a):
    from . import score
    proj = P.find(); film = proj.film(a.film)
    out = proj.public / (film.get('music') or f'audio/{a.film}.wav')
    if not film.get('music'): film['music'] = f'audio/{a.film}.wav'; proj.save_film(film)
    say(score.make(film, proj.tracks_of(a.film), str(out), seed=a.seed, key=a.key, bpm=a.bpm, mood=a.mood, sfx=a.sfx))
    lufs, peak = media.loudness(out)
    say(f'  {lufs:.1f} LUFS, peak {peak:.1f} dBFS — not listened to: have a person listen before publishing')


def cmd_music(a):
    """A licensed or free track instead of the synthesised score: copied into public/audio, levelled to
    about −18 LUFS, and set on the film with the point in the track where the film starts."""
    proj = P.find(); film = proj.film(a.film)
    src = pathlib.Path(a.file).resolve(); dst = proj.public / 'audio' / (a.name or src.stem + '.m4a')
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), '-af', 'loudnorm=I=-18:TP=-1.5:LRA=11', '-c:a', 'aac', '-b:a', '256k', str(dst)], check=True)
    film['music'] = str(dst.relative_to(proj.public)); film['musicFrom'] = a.at; proj.save_film(film)
    if a.credit:
        cp = proj.public / 'audio' / 'CREDITS.md'
        if not cp.exists(): cp.write_text('# Music\n\n| file | source | licence |\n|---|---|---|\n')
        if dst.name not in cp.read_text():
            with open(cp, 'a') as f: f.write(f'| {dst.name} | {a.credit} | {a.license or ""} |\n')
    say(f'{a.film}: music {film["music"]} from {a.at:.2f}s of the track (fades in 0.3 s, out over the last 2 s)')


def cmd_critique(a):
    proj = P.find(); film = proj.film(a.film)
    refs = sorted(str(p) for g in a.refs for p in pathlib.Path().glob(g)) if a.refs else []
    d = proj.work / a.film / 'critique'; d.mkdir(parents=True, exist_ok=True)
    ts = [float(t) for t in a.t] if a.t else [film['dur'] * k for k in (0.08, 0.25, 0.45, 0.65, 0.8)]
    fps = film.get('fps', 60)
    outs = [d / f'{t:06.2f}.png' for t in ts]
    engine.stills(proj, film, [round(t * fps) for t in ts], outs)
    brief = ['You are an art director judging frames for a product film. You have no other context; judge only what you see.', '']
    if refs: brief += ['REFERENCE (the quality bar) — read each file:', *refs, '']
    brief += [f'CANDIDATES (1920×1080 frames of a film for {proj.brand.get("name", "the product")}; the app window is the real product and stays as is) — read each at full size:',
              *[str(o) for o in outs], '',
              'Score each 0–10 against ' + ('the reference (≈9)' if refs else 'the finish of a top product studio (≈9)') + '. Be harsh: the designer overrates their own work and you are the counterweight.',
              'Then list the 5 most important concrete changes (numbers where possible: sizes, opacities, colours, positions, timings). Under 350 words.']
    p = d / 'brief.md'; p.write_text('\n'.join(brief) + '\n')
    say(f'{proj.rel(p)}  — give this to a fresh agent with no context (the stills are in {proj.rel(d)}/)')


def cmd_autocam(a):
    proj = P.find(); film = proj.film(a.film)
    keys = FR.autocam(film, proj.tracks_of(a.film), push=a.push, click_push=a.click_push)
    for k in keys: say('  ' + json.dumps(k))
    if a.write:
        film['cam'] = keys; proj.save_film(film); say(f'written to {proj.rel(proj.film_path(a.film))}')
    else: say('(preview; --write puts it in the film)')
    for t0, t1, msg in FR.check(dict(film, cam=keys), proj.tracks_of(a.film)): say(f'  ! {t0:.2f}s: {msg}')


def cmd_timeline(a):
    from PIL import Image, ImageDraw
    proj = P.find(); film = proj.film(a.film); tr = proj.tracks_of(a.film)
    dur, end = film['dur'], film['end']['t0']; Wd, X0 = 2400, 160
    px = lambda t: X0 + (Wd - X0 - 40) * t / dur
    im = Image.new('RGB', (Wd, 560), '#15151a'); d = ImageDraw.Draw(im); f = media.font(18); fs = media.font(15)
    rows = {'shots': 60, 'captions': 140, 'events': 220, 'zoom': 300, 'idle': 440}
    for k, y in rows.items(): d.text((16, y + 8), k, font=f, fill='#9aa')
    for s in range(int(dur) + 1):
        d.line([(px(s), 40), (px(s), 520)], fill='#2a2a33'); d.text((px(s) + 3, 520), f'{s}s', font=fs, fill='#778')
    d.rectangle((px(end), 40, px(dur), 510), fill='#2c2433'); d.text((px(end) + 6, 44), 'closing card', font=fs, fill='#c9b')
    cols = ['#4c7bd9', '#d98a4c', '#5fb37a', '#b35fa8', '#c9b54c', '#4cc0c9']
    shots = film['shots']
    for i, s in enumerate(shots):
        nxt = shots[i + 1]['start'] if i + 1 < len(shots) else dur
        d.rectangle((px(s['start']), 60, px(nxt) - 2, 110), fill=cols[i % len(cols)])
        d.text((px(s['start']) + 6, 64), f"{s['clip']}", font=fs, fill='#fff'); d.text((px(s['start']) + 6, 86), f"from {s['from']}" + (f" ×{s['speed']}" if s.get('speed', 1) != 1 else ''), font=fs, fill='#fff')
    for c in film.get('captions', []):
        d.rectangle((px(c['t0']), 140, px(c['t1']), 190), fill='#333a48'); d.text((px(c['t0']) + 6, 152), c['text'].replace('*', ''), font=fs, fill='#fff')
    for t, w, x, y, i in FR.events_in_film(film, tr):
        col = {'down': '#ff6b6b', 'up': '#ffd166', 'click': '#4cd6ff', 'filedrop': '#b388ff'}.get(w, '#fff')
        d.line([(px(t), 220), (px(t), 270)], fill=col, width=3); d.text((px(t) + 4, 222 + (20 if w == 'up' else 0)), w, font=fs, fill=col)
    path = FR.camera_path(film, tr, 60)
    zs = [p[2] for p in path]; top, bot = 300, 420
    pts = [(px(i / 60), bot - (min(z, 2.2) - 1) / 1.2 * (bot - top)) for i, z in enumerate(zs)]
    d.line(pts, fill='#9be38c', width=3)
    for z in (1, 1.5, 2): yy = bot - (z - 1) / 1.2 * (bot - top); d.text((X0 - 44, yy - 9), f'{z}', font=fs, fill='#677')
    for k in film.get('cam', []): d.ellipse((px(k['t']) - 4, bot + 6, px(k['t']) + 4, bot + 14), fill='#9be38c')
    for i, s in enumerate(shots):
        nxt = shots[i + 1]['start'] if i + 1 < len(shots) else end
        cp = proj.public / 'clips' / f"{s['clip']}.mp4"
        if s['clip'] in tr and cp.exists():
            for a0, b0 in FR.idle(tr[s['clip']], media.motion(cp)[1], 60):
                ta, tb = s['start'] + (a0 - s['from']) / s.get('speed', 1), s['start'] + (b0 - s['from']) / s.get('speed', 1)
                ta, tb = max(ta, s['start']), min(tb, nxt)
                if tb - ta > 0.3: d.rectangle((px(ta), 440, px(tb), 490), fill='#5a3a3a'); d.text((px(ta) + 4, 452), f'{tb - ta:.1f}s idle', font=fs, fill='#fbb')
    for t0, t1, msg in FR.check(film, tr):
        d.rectangle((px(t0) - 2, 500, max(px(t1), px(t0) + 4), 510), fill='#ff4d4d')
    out = proj.work / a.film / 'timeline.png'; out.parent.mkdir(parents=True, exist_ok=True); im.save(out)
    say(f'{proj.rel(out)}  (red marks along the bottom: framing problems, listed by `promio lint`)')


# ---------- photographs ----------

def cmd_photo(a):
    proj = P.find(); g = PH.load_grades(proj.grades); pub = proj.public
    (pub / 'photo').mkdir(parents=True, exist_ok=True)
    if a.op == 'gen':
        name = a.args[0]; prompt = ' '.join(a.args[1:])
        task = (f"Use the image generation tool to create exactly ONE image, wide landscape (1536×1024). Image description:\n\n{prompt}\n\n"
                f"Then copy the generated PNG into the current directory as `{name}.png`. Do not create or change any other file. Reply with one word: done.")
        t0 = time.time()
        r = subprocess.run(['codex', 'exec', '--skip-git-repo-check', '-s', 'workspace-write', task], cwd=pub / 'photo', capture_output=True, text=True, stdin=subprocess.DEVNULL)
        p = pub / 'photo' / f'{name}.png'
        if not p.exists(): sys.exit(f'promio: codex made no {p.name} ({time.time() - t0:.0f}s):\n{r.stdout[-1500:]}')
        _credit(proj, f'{name}.png', 'generated with codex (image tool)', prompt)
        say(f'{proj.rel(p)}  ({time.time() - t0:.0f}s)')
    elif a.op == 'add':
        src = pathlib.Path(a.args[0]); name = a.name or src.stem
        dst = pub / 'photo' / f'{name}{src.suffix.lower()}'; shutil.copy(src, dst)
        _credit(proj, dst.name, a.credit or 'unknown source — add a credit', a.license or '')
        say(proj.rel(dst))
    elif a.op == 'bake':
        PH.ensure_grain(pub)
        for name in a.args:
            spec = dict(g['photos'].get(name, {}))
            if a.target: spec['target'] = a.target
            if a.strength is not None: spec['strength'] = a.strength
            if a.blur is not None: spec['blur'] = a.blur
            g['photos'][name] = spec; PH.save_grades(proj.grades, g)
            out = PH.bake(pub, name, spec, g['targets'])
            say(f'{proj.rel(out)}  {spec or "(no grade)"}  {PH.report(out)}')
    elif a.op == 'stats':
        names = a.args or sorted(p.stem for p in (pub / 'photo' / 'blur').glob('*.jpg'))
        for n in names:
            p = pub / 'photo' / 'blur' / f'{n}.jpg'
            say(f'{n:28s} {PH.report(p) if p.exists() else "(not baked)"}')
        if g['targets']:
            say('\ntargets (references):')
            for k, t in g['targets'].items(): say(f'  {k:12s} mean {t["mean"]}  sd {t["sd"]}')
    elif a.op == 'sheet':
        names = a.args or sorted(p.stem for p in (pub / 'photo' / 'blur').glob('*.jpg'))
        ims, labs = [], []
        for n in names:
            ims.append(media.Image.open(PH.source(pub, n))); labs.append(f'{n} (source)')
            b = pub / 'photo' / 'blur' / f'{n}.jpg'
            if b.exists(): ims.append(media.Image.open(b)); labs.append(f'{n} (field)')
        out = proj.work / 'photos.jpg'; proj.work.mkdir(parents=True, exist_ok=True)
        media.sheet(ims, labs, cols=4, width=480, out=out); say(proj.rel(out))


def _credit(proj, file, source, note):
    p = proj.public / 'photo' / 'CREDITS.md'
    if not p.exists(): p.write_text('# Backdrop photographs\n\n| file | source | note |\n|---|---|---|\n')
    with open(p, 'a') as f: f.write(f'| {file} | {source} | {note.replace("|", "/")[:200]} |\n')


def cmd_ref(a):
    proj = P.find(); g = PH.load_grades(proj.grades)
    t = PH.measure(a.image); g['targets'][a.name] = t; PH.save_grades(proj.grades, g)
    proj.refs.mkdir(parents=True, exist_ok=True); shutil.copy(a.image, proj.refs / f'{a.name}{pathlib.Path(a.image).suffix}')
    say(f'target "{a.name}": mean {t["mean"]}  sd {t["sd"]}  L deciles {t["Lq"]}')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='promio', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', metavar='COMMAND')
    sp.add_parser('doctor', help='check the tools promio needs').set_defaults(fn=cmd_doctor)
    p = sp.add_parser('init', help='start a project'); p.add_argument('dir', nargs='?', default='.'); p.add_argument('--name'); p.add_argument('--brand')
    p.add_argument('--web', metavar='URL', help='a project that records this website (headless Chrome)'); p.set_defaults(fn=cmd_init)
    p = sp.add_parser('new', help='a film spec to start from'); p.add_argument('film'); p.add_argument('--photo'); p.set_defaults(fn=cmd_new)
    p = sp.add_parser('take', help='record a take'); p.add_argument('film'); p.add_argument('take')
    p.add_argument('--probe', action='store_true', help='stills only (lines starting `record` are dropped), with a coordinate grid')
    p.add_argument('--lib', help='library to copy for this take (default capture.library)'); p.add_argument('--fps', type=int)
    p.add_argument('--name', help='clip name (default: the take)'); p.add_argument('--env', action='append', help='K=V for the app')
    p.add_argument('--no-ingest', action='store_true'); p.set_defaults(fn=cmd_take)
    p = sp.add_parser('events', help='pointer events and idle stretches'); p.add_argument('film'); p.add_argument('clip', nargs='?'); p.set_defaults(fn=cmd_events)
    p = sp.add_parser('still', help='stills at film seconds'); p.add_argument('film'); p.add_argument('t', nargs='+'); p.add_argument('--scale', type=float, default=1)
    p.add_argument('--cols', type=int, default=3); p.set_defaults(fn=cmd_still)
    p = sp.add_parser('render', help='render the film'); p.add_argument('film'); p.add_argument('--draft', action='store_true', help='half size, for a quick look')
    p.add_argument('--blur', type=int, default=0, help='motion blur: render N× the frame rate and average N frames into one')
    p.add_argument('--range', help='seconds, e.g. 3-8'); p.add_argument('--no-hw', action='store_true', help='software x264 instead of the hardware encoder')
    p.add_argument('--out'); p.add_argument('--force', action='store_true'); p.add_argument('--jobs', type=int, help='parallel browser tabs (default: all cores but PROMIO_SPARE_CORES=3; the render runs at low priority)'); p.set_defaults(fn=cmd_render)
    p = sp.add_parser('autocam', help='a first camera from the pointer events'); p.add_argument('film'); p.add_argument('--write', action='store_true')
    p.add_argument('--push', type=float, default=1.6, help='zoom for drags'); p.add_argument('--click-push', type=float, default=1.3, help='zoom for clicks'); p.set_defaults(fn=cmd_autocam)
    p = sp.add_parser('timeline', help='one picture of the film: shots, captions, events, zoom, idle, problems'); p.add_argument('film'); p.set_defaults(fn=cmd_timeline)
    p = sp.add_parser('lint', help='spec checks before rendering'); p.add_argument('film'); p.set_defaults(fn=cmd_lint)
    p = sp.add_parser('check', help='checks on the rendered film'); p.add_argument('film'); p.add_argument('--video'); p.add_argument('--every', type=float, default=1.5)
    p.add_argument('--still', type=float, default=3.0, help='flag stretches with no motion at least this long'); p.set_defaults(fn=cmd_check)
    p = sp.add_parser('score', help='synthesised music fitted to the film'); p.add_argument('film'); p.add_argument('--mood', default='quiet', choices=['quiet', 'warm', 'night', 'bright'], help='quiet: a few soft notes over a pad (default)')
    p.add_argument('--sfx', type=float, help='sound-effect level, 0 (none) to 1 (default 0.45 for quiet, 1 otherwise)')
    p.add_argument('--key', default='D'); p.add_argument('--seed', type=int, default=7); p.add_argument('--bpm', type=float, default=84); p.set_defaults(fn=cmd_score)
    p = sp.add_parser('music', help='use a track (free or licensed) instead of the synthesised score'); p.add_argument('film'); p.add_argument('file')
    p.add_argument('--at', type=float, default=0, help='seconds into the track where the film starts'); p.add_argument('--name'); p.add_argument('--credit'); p.add_argument('--license')
    p.set_defaults(fn=cmd_music)
    p = sp.add_parser('critique', help='a brief for a blind reviewer'); p.add_argument('film'); p.add_argument('--refs', nargs='*', help='globs of reference images'); p.add_argument('-t', nargs='*', help='film seconds')
    p.set_defaults(fn=cmd_critique)
    p = sp.add_parser('photo', help='backdrop photographs'); p.add_argument('op', choices=['gen', 'add', 'bake', 'stats', 'sheet']); p.add_argument('args', nargs='*')
    p.add_argument('--name'); p.add_argument('--credit'); p.add_argument('--license'); p.add_argument('--target'); p.add_argument('--strength', type=float)
    p.add_argument('--blur', type=float); p.set_defaults(fn=cmd_photo)
    p = sp.add_parser('ref', help='reference images as colour targets'); p.add_argument('op', choices=['add']); p.add_argument('image'); p.add_argument('--name', required=True); p.set_defaults(fn=cmd_ref)
    a = ap.parse_args(argv)
    if not getattr(a, 'fn', None): ap.print_help(); return 0
    return a.fn(a) or 0
