"""The renderer: a Remotion project (engine/) driven through engine/run.mjs. The film spec, its pointer
tracks and the project's brand go in as input props; the project's public/ folder is linked, not copied."""
import json, os, pathlib, shutil, subprocess, sys, tempfile, time

ENGINE = pathlib.Path(__file__).resolve().parent.parent / 'engine'


def _props(proj, film):
    return {'film': film, 'tracks': proj.tracks_of(film['id']), 'brand': proj.brand}


def _run(cmd, job, quiet=False):
    if not (ENGINE / 'node_modules').exists():
        sys.exit(f'promio: engine dependencies missing: run `npm install` in {ENGINE}')
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(job, f); jp = f.name
    try:
        r = subprocess.run(['nice', '-n', '15', 'node', str(ENGINE / 'run.mjs'), cmd, jp], cwd=ENGINE, stderr=None if not quiet else subprocess.PIPE, text=True)
        if r.returncode: sys.exit(f'promio: engine {cmd} failed' + (f':\n{r.stderr[-3000:]}' if quiet and r.stderr else ''))
    finally:
        os.unlink(jp)


def stills(proj, film, frames, outs, scale=1):
    _run('still', {'publicDir': str(proj.public), 'props': _props(proj, film), 'frames': frames, 'out': [str(o) for o in outs], 'scale': scale})


def render(proj, film, out, *, hw=True, scale=1, frames=None, concurrency=None, muted=False, chunk=5.0):
    """Long renders slow down as they go (one browser session accumulating work), so a film is rendered in
    chunks of `chunk` seconds, muted, joined without re-encoding, and the soundtrack laid on at the end."""
    fps = film.get('fps', 60); total = round(film['dur'] * fps)
    a, b = frames or (0, total - 1)
    step = max(1, round(chunk * fps))
    if b - a + 1 <= step * 1.5: return _render_one(proj, film, out, hw=hw, scale=scale, frames=(a, b), concurrency=concurrency, muted=muted)
    t0 = time.time(); tmp = pathlib.Path(tempfile.mkdtemp(prefix='promio-chunks-'))
    parts = []
    for i, s in enumerate(range(a, b + 1, step)):
        part = tmp / f'{i:03d}.mp4'
        _render_one(proj, film, part, hw=hw, scale=scale, frames=(s, min(b, s + step - 1)), concurrency=concurrency, muted=True, quiet=True)
        parts.append(part); print(f'  chunk {i + 1}/{(b - a) // step + 1}  {time.time() - t0:.0f}s', flush=True)
    (tmp / 'list.txt').write_text(''.join(f"file '{p}'\n" for p in parts))
    joined = tmp / 'joined.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(tmp / 'list.txt'), '-c', 'copy', str(joined)], check=True)
    music = proj.public / film['music'] if film.get('music') else None
    if music and music.exists() and not muted:
        off = a / fps; length = (b - a + 1) / fps
        # the same shaping as the renderer: from musicFrom into the track, a short fade in, out over the last 2 s of the film
        fade_out = max(0., film['dur'] - 2 - off)
        af = f"afade=t=in:st=0:d=0.3,afade=t=out:st={fade_out:.3f}:d=2" if off == 0 else f"afade=t=out:st={fade_out:.3f}:d=2"
        if film.get('musicFade') is False: af = 'anull'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(joined), '-ss', f"{off + film.get('musicFrom', 0):.3f}", '-i', str(music), '-map', '0:v', '-map', '1:a',
                        '-af', af, '-t', f'{length:.3f}', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', str(out)], check=True)
    else: shutil.move(joined, out)
    shutil.rmtree(tmp, ignore_errors=True)
    return time.time() - t0


def _render_one(proj, film, out, *, hw=True, scale=1, frames=None, concurrency=None, muted=False, quiet=False):
    job = {'publicDir': str(proj.public), 'props': _props(proj, film), 'out': str(out), 'hw': hw, 'scale': scale, 'muted': muted}
    if frames: job['frames'] = list(frames)
    # all cores but a few, at low priority: the machine stays usable while a film renders (--jobs to change)
    job['concurrency'] = concurrency or max(2, (os.cpu_count() or 8) - int(os.environ.get('PROMIO_SPARE_CORES', 3)))  # leave a few cores for the person at the machine
    t0 = time.time(); _run('render', job, quiet=quiet)
    return time.time() - t0


def motion_blur(src, dst, fps_out, factor):
    """`factor` frames rendered per output frame, averaged: the in-between positions of anything that moves
    blend into a soft trail, the way a camera's shutter sees it."""
    w = ' '.join(['1'] * factor)
    subprocess.run(['nice', '-n', '15', 'ffmpeg', '-v', 'error', '-y', '-i', str(src), '-vf', f"tmix=frames={factor}:weights='{w}',fps={fps_out}",
                    *_h264(), '-pix_fmt', 'yuv420p', '-c:a', 'copy', str(dst)], check=True)


def _h264():
    """Hardware H.264 where ffmpeg has it (macOS VideoToolbox), x264 otherwise."""
    enc = subprocess.run(['ffmpeg', '-hide_banner', '-encoders'], capture_output=True, text=True).stdout
    return ['-c:v', 'h264_videotoolbox', '-b:v', '36M'] if 'h264_videotoolbox' in enc else ['-c:v', 'libx264', '-preset', 'medium', '-crf', '14']
