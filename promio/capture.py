"""Recording takes.

Adapter "web": any website, in headless Chrome on a virtual clock (webcap.mjs). See run_web.

Adapter "gpui-devtools": an app with a scripted driver (FDL_SCRIPT) and lockstep recording
(FDL_LOCKSTEP: the app's animation clock advances exactly one frame per captured frame), as built for
Quiet.md. The take's script comes from takes/<film>.py <take> (printing harness lines; it can import
promio.director) or from a ready .txt file. Each take runs on a copy-on-write copy of the library, so
takes never leak state into each other.
"""
import os, pathlib, shutil, subprocess, sys, time
from .lock import held


def script_lines(proj, film, take, probe=False):
    p = pathlib.Path(take)
    if p.suffix == '.txt' and p.exists(): return p.read_text()
    src = proj.takes / f'{film}.py'
    if not src.exists(): sys.exit(f'promio: no {src} (and {take!r} is not a .txt script)')
    env = {**os.environ, **({'PROBE': '1'} if probe else {}), 'PYTHONPATH': str(pathlib.Path(__file__).resolve().parent.parent) + os.pathsep + os.environ.get('PYTHONPATH', '')}
    r = subprocess.run([sys.executable, str(src), take], capture_output=True, text=True, env=env, cwd=proj.root)
    if r.returncode: sys.exit(f'promio: {src.name} {take} failed:\n{r.stderr}')
    return r.stdout


def screen_locked():
    """macOS stops drawing windows while the session is locked, and lockstep frames come back empty."""
    try:
        r = subprocess.run(['ioreg', '-n', 'Root', '-d1', '-a'], capture_output=True, text=True, timeout=10).stdout
        i = r.find('<key>IOConsoleLocked</key>')
        return i >= 0 and r[i:i + 80].find('<true/>') >= 0
    except Exception: return False


def run(proj, film, take, *, probe=False, lib=None, fps=None, extra_env=None, name=None):
    """Record (or probe) one take. Returns the work folder; the video is <work>/<name>.mp4."""
    cap = proj.capture
    adapter = cap.get('adapter', 'gpui-devtools')
    if adapter not in ('gpui-devtools', 'web'): sys.exit(f"promio: unknown capture adapter {adapter!r} (web, gpui-devtools)")
    name = name or pathlib.Path(take).stem
    out = proj.work / film / name
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True)
    raw = script_lines(proj, film, take, probe)
    if raw.lstrip().startswith('adapter web'): return run_web(proj, out, raw, probe=probe, fps=fps, extra_env=extra_env)
    if adapter == 'web': return run_web(proj, out, 'adapter web ' + cap.get('toolbar', '') + '\n' + raw, probe=probe, fps=fps, extra_env=extra_env)
    if screen_locked(): sys.exit('promio: the screen is locked — windows do not draw, so a take would come out empty. Unlock and run again.')
    libsrc = pathlib.Path(lib or (proj.root / cap.get('library', 'work/lib-base'))).resolve()
    if not libsrc.exists(): sys.exit(f'promio: library {libsrc} does not exist')
    if subprocess.run(['cp', '-c', '-R', str(libsrc), str(out / 'lib')], capture_output=True).returncode:   # APFS clone; plain copy elsewhere
        shutil.rmtree(out / 'lib', ignore_errors=True); shutil.copytree(libsrc, out / 'lib')
    set_prefs(out / 'lib', cap.get('prefs'))
    (out / 'raw.txt').write_text(raw)
    lines = raw.replace('@OUT', str(out)).replace('@LIB', str(out / 'lib')).splitlines()
    if probe: lines = [l for l in lines if not l.startswith('record ')]
    (out / 's.txt').write_text('\n'.join(lines + ['quit']) + '\n')
    binp = pathlib.Path(os.environ.get('PROMIO_BIN') or (proj.root / cap['bin'])).resolve()
    fps = fps or proj.fps
    env = {'HOME': os.environ['HOME'], 'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'FDL_SCRIPT': str(out / 's.txt'), 'FDL_SHOTS': str(out),
           'FDL_RECORD_FPS': str(fps), 'FDL_LOCKSTEP': '1'}
    for k, v in {**cap.get('env', {}), **(extra_env or {})}.items():
        env[k] = str(v).replace('{lib}', str(out / 'lib')).replace('{out}', str(out))
    with held('take'):
        t0 = time.time()
        with open(out / 'log', 'w') as log:
            subprocess.run([str(binp)], env=env, cwd=out, stdout=log, stderr=subprocess.STDOUT)
    bad = [l for l in (out / 'log').read_text(errors='replace').splitlines() if any(w in l for w in ('unknown step', 'bad keystroke', 'capture failed', 'panicked'))]
    return out, time.time() - t0, bad


def set_prefs(lib, prefs):
    """capture.prefs = {"files": [globs under the library copy], "set": {key: value}}: merge these keys into every
    matching JSON file (or create the first literal path when none matches), so a take never depends on the
    library's own settings or the app's defaults (e.g. spell checking off, so no red wavy lines on camera)."""
    if not prefs or not prefs.get('set'): return
    import json
    files = [f for g in prefs.get('files', []) for f in sorted(lib.glob(g)) if f.is_file()]
    if not files:
        first = next((g for g in prefs.get('files', []) if not any(c in g for c in '*?[')), None)
        if not first: return
        files = [lib / first]; files[0].parent.mkdir(parents=True, exist_ok=True); files[0].write_text('{}')
    for f in files:
        try: d = json.loads(f.read_text() or '{}')
        except ValueError: d = {}
        if not isinstance(d, dict): continue
        d.update(prefs['set']); f.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n')


def toolbar(path, w, h=48, scale=2, url=''):
    """A quiet browser toolbar for web takes: back/forward, a centred address pill. The film kit draws the
    window's traffic lights over its left end."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = w * scale, h * scale
    im = Image.new('RGB', (W, H), (243, 242, 241)); d = ImageDraw.Draw(im)
    d.line([(0, H - 1), (W, H - 1)], fill=(218, 216, 214), width=scale)
    g = (150, 147, 144)
    for i, cx in enumerate((96, 124)):   # chevrons
        x, y = cx * scale, H / 2; s = 5.5 * scale; dx = s if i == 0 else -s
        d.line([(x + dx * 0.5, y - s), (x - dx * 0.5, y), (x + dx * 0.5, y + s)], fill=g if i == 0 else (200, 198, 195), width=int(1.8 * scale), joint='curve')
    pw, ph = 520 * scale, 32 * scale; px, py = (W - pw) // 2, (H - ph) // 2
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=9 * scale, fill=(228, 226, 224))
    f = None
    for fp in ('/System/Library/Fonts/SFNS.ttf', '/System/Library/Fonts/Helvetica.ttc', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 'Arial.ttf'):
        try: f = ImageFont.truetype(fp, 14 * scale); break
        except Exception: pass
    f = f or ImageFont.load_default()
    tw = d.textlength(url, font=f); tx = (W - tw) / 2 + 8 * scale; ty = H / 2
    d.text((tx, ty), url, font=f, fill=(40, 38, 36), anchor='lm')
    lx, ly = tx - 16 * scale, ty   # a small padlock
    d.rounded_rectangle([lx - 4 * scale, ly - 1 * scale, lx + 4 * scale, ly + 5 * scale], radius=1.5 * scale, fill=(110, 107, 104))
    d.arc([lx - 3 * scale, ly - 6 * scale, lx + 3 * scale, ly + 1 * scale], 180, 360, fill=(110, 107, 104), width=int(1.4 * scale))
    im.save(path)


def run_web(proj, out, raw, *, probe=False, fps=None, extra_env=None):
    """Adapter "web": a page in headless Chrome on a virtual clock (webcap.mjs). The project sets
    `"capture": {"adapter": "web", "toolbar": "example.com"}` (or the take script's first line is
    `adapter web [text-shown-in-the-toolbar]`); the script is webcap steps (docs/CAPTURE.md: viewport, goto, until,
    clock, record, glide, click, scroll, pagescroll, dragpath, ...). Takes are self-contained: no library copy."""
    first, _, body = raw.lstrip().partition('\n')
    url = (first.split()[2:] or [''])[0]
    if not url:   # the toolbar shows the host of the first page the script opens
        from urllib.parse import urlparse
        g = next((l.split()[1] for l in body.splitlines() if l.startswith('goto ') and len(l.split()) > 1), '')
        url = urlparse(g).netloc.removeprefix('www.') if g else ''
    if not shutil.which('node'): sys.exit('promio: the web adapter needs node (20+) on PATH')
    (out / 'raw.txt').write_text(raw)
    lines = body.replace('@OUT', str(out)).splitlines()
    if probe: lines = [l for l in lines if not l.startswith('record ')]
    (out / 's.txt').write_text('\n'.join(lines) + '\n')
    vp = next((l.split() for l in lines if l.startswith('viewport ')), ['viewport', '1440', '852', '2'])
    tb = int((extra_env or {}).get('WEBCAP_TOOLBAR', 48))
    if tb: toolbar(out / 'toolbar.png', int(vp[1]), tb, int(vp[3]) if len(vp) > 3 else 2, url)
    env = {**os.environ, 'WEBCAP_FPS': str(fps or proj.fps), **{k: str(v) for k, v in (extra_env or {}).items()}}
    with held('take'):
        t0 = time.time()
        with open(out / 'log', 'w') as log:
            subprocess.run(['node', str(pathlib.Path(__file__).with_name('webcap.mjs')), str(out / 's.txt'), str(out)], env=env, cwd=out, stdout=log, stderr=subprocess.STDOUT)
    bad = [l for l in (out / 'log').read_text(errors='replace').splitlines() if l.startswith('webcap:') or 'exception' in l]
    return out, time.time() - t0, bad


def events(cursor_file):
    """Pointer events from a recording's .cursor file: (t, x, y, what)."""
    ev = []
    for line in pathlib.Path(cursor_file).read_text().splitlines():
        p = line.split()
        if len(p) >= 4: ev.append((float(p[0]), float(p[1]), float(p[2]), p[3]))
    return ev


def transcode(raw, dst):
    """Into the project as all-intra-ish H.264 4:4:4 (crisp when the camera pushes in, exact seeking)."""
    pathlib.Path(dst).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(raw), '-c:v', 'libx264', '-preset', 'faster', '-crf', '11', '-pix_fmt', 'yuv444p',
                    '-g', '12', '-movflags', '+faststart', str(dst)], check=True)
