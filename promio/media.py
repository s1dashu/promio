"""Looking at video and stills: frames, contact sheets, motion and loudness measurements."""
import io, json, pathlib, re, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONTS = ('/System/Library/Fonts/Hiragino Sans GB.ttc', '/System/Library/Fonts/Helvetica.ttc',  # Latin and CJK first
         '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 'Arial.ttf')


def font(size):
    for f in FONTS:
        try: return ImageFont.truetype(f, size)
        except OSError: pass
    return ImageFont.load_default()


def probe(video):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height,r_frame_rate:format=duration', '-of', 'json', str(video)],
                       capture_output=True, text=True, check=True)
    j = json.loads(r.stdout); s = [x for x in j['streams'] if 'width' in x][0]
    n, d = s['r_frame_rate'].split('/')
    return {'w': s['width'], 'h': s['height'], 'fps': float(n) / float(d), 'dur': float(j['format']['duration'])}


def frame(video, t, width=None):
    vf = ['-vf', f'scale={width}:-1'] if width else []
    b = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', str(video), '-frames:v', '1', *vf, '-f', 'image2pipe', '-vcodec', 'png', '-'],
                       capture_output=True).stdout
    return Image.open(io.BytesIO(b)).convert('RGB')


def sheet(images, labels=None, cols=3, width=960, out=None, title=None):
    """Images side by side, each `width` wide, with a small label in the corner."""
    ims = [im.convert('RGB').resize((width, round(width * im.height / im.width))) for im in images]
    h = max(i.height for i in ims); top = 44 if title else 0
    rows = (len(ims) + cols - 1) // cols
    s = Image.new('RGB', (width * min(cols, len(ims)), top + h * rows), '#111')
    d = ImageDraw.Draw(s); f = font(max(16, width // 40))
    if title: d.text((12, 10), title, font=font(24), fill='#fff')
    for i, im in enumerate(ims):
        x, y = (i % cols) * width, top + (i // cols) * h
        s.paste(im, (x, y))
        if labels:
            tw = d.textlength(labels[i], font=f)
            d.rectangle((x + 6, y + 6, x + 18 + tw, y + 12 + f.size + 4), fill=(0, 0, 0))
            d.text((x + 12, y + 8), labels[i], font=f, fill='#ffd84d')
    if out: s.save(out, quality=88)
    return s


def grid(im, points_w, step=50, label=100):
    """A coordinate grid in window points over a still (for reading click targets): faint lines every
    `step` pt, numbered every `label` pt. The still may be Retina; points_w is the window width in points."""
    im = im.convert('RGB'); k = im.width / points_w
    ov = Image.new('RGBA', im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov); f = font(int(11 * k))
    for v in range(0, int(im.width / k) + 1, step):
        x = v * k; strong = v % label == 0
        d.line([(x, 0), (x, im.height)], fill=(255, 0, 80, 110 if strong else 45), width=max(1, int(k)))
        if strong and v: d.text((x + 3, 3), str(v), font=f, fill=(255, 0, 80, 230))
    for v in range(0, int(im.height / k) + 1, step):
        y = v * k; strong = v % label == 0
        d.line([(0, y), (im.width, y)], fill=(0, 120, 255, 110 if strong else 45), width=max(1, int(k)))
        if strong and v: d.text((3, y + 3), str(v), font=f, fill=(0, 120, 255, 230))
    return Image.alpha_composite(im.convert('RGBA'), ov).convert('RGB')


def motion(video, w=720, h=450):
    """For each second: how many frames differ from the one before (60 = every frame moved)."""
    info = probe(video)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(video), '-vf', f'scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.int16)
    ch = np.concatenate([[0], (np.abs(np.diff(f, axis=0)).reshape(len(f) - 1, -1).max(1) > 1).astype(int)])
    per = round(info['fps'])
    return [int(ch[i:i + per].sum()) for i in range(0, len(ch), per)], ch, info['fps']


def still_runs(changed, fps, min_s=3.0):
    """Stretches of at least min_s seconds where nothing on screen changes: [(start, end)]."""
    runs, start = [], None
    for i, c in enumerate(list(changed) + [1]):
        if not c and start is None: start = i
        if c and start is not None:
            if (i - start) / fps >= min_s: runs.append((start / fps, i / fps))
            start = None
    return runs


def loudness(media):
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', str(media), '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True)
    m = re.findall(r'I:\s+(-?[\d.]+) LUFS', r.stderr); p = re.findall(r'Peak:\s+(-?[\d.]+) dBFS', r.stderr)
    return (float(m[-1]) if m else None, float(p[-1]) if p else None)
