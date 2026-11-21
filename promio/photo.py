"""Backdrop photographs: measuring colour, grading toward a reference, and baking the files the film reads.

  photo/<name>.png|jpg      the source (generated, downloaded or shot)
  photo/blur/<name>.jpg     graded and blurred to a colour field (2400×1350, a margin for the slow drift)
  photo/mid/<name>.jpg      graded, lightly blurred: what the character grid reads, so it keeps the shapes
  grain.png                 one tile of fine monochrome noise, drawn still over the field

Grading moves a photo toward colour statistics measured on a reference image (``promio ref add``):
a*/b* by mean/std transfer in CIELAB (Reinhard), L by matching its deciles — so the field gets the
reference's range of light and its chroma whatever the source was.
"""
import json, pathlib
import numpy as np
from PIL import Image, ImageFilter
from .colorstats import lab, stats

W, H = 2400, 1350


def lab2rgb(L):
    fy = (L[..., 0] + 16) / 116; fx = fy + L[..., 1] / 500; fz = fy - L[..., 2] / 200
    inv = lambda f: np.where(f ** 3 > 0.008856, f ** 3, (f - 16 / 116) / 7.787)
    xyz = np.stack([inv(fx) * 0.95047, inv(fy), inv(fz) * 1.08883], -1)
    M = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]])
    with np.errstate(all='ignore'):
        c = np.clip(xyz @ M.T, 0, 1); c = np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)
    return (np.clip(np.nan_to_num(c), 0, 1) * 255).round().astype(np.uint8)


def measure(path):
    """The statistics a grade aims for: mean/sd of L, a, b and the L deciles, on a small sample."""
    im = Image.open(path).convert('RGB'); im.thumbnail((240, 300))
    x = lab(np.asarray(im, float)).reshape(-1, 3)
    return {'mean': [round(float(v), 1) for v in x.mean(0)], 'sd': [round(float(v), 1) for v in x.std(0)],
            'Lq': [round(float(v), 1) for v in np.percentile(x[:, 0], np.arange(0, 101, 10))]}


def grade(im, target, strength=0.85):
    x = lab(np.asarray(im, float))
    # statistics of the field the viewer will see (the blurred photo), not of the sharp one
    xb = lab(np.asarray(im.resize((240, 135)).filter(ImageFilter.GaussianBlur(8)), float)).reshape(-1, 3)
    out = x.copy()
    for c in (1, 2):
        m, s = xb[:, c].mean(), xb[:, c].std() + 1e-6
        out[..., c] = (x[..., c] - m) * (target['sd'][c] / s) + target['mean'][c]
    qs = np.percentile(xb[:, 0], np.arange(0, 101, 10)); qs = np.maximum.accumulate(qs + np.arange(11) * 1e-3)
    out[..., 0] = np.interp(x[..., 0], qs, target['Lq'])
    return Image.fromarray(lab2rgb(x + (out - x) * strength))


def source(public, name):
    for ext in ('png', 'jpg', 'jpeg', 'webp'):
        p = public / 'photo' / f'{name}.{ext}'
        if p.exists(): return p
    raise SystemExit(f'no photo/{name}.(png|jpg) in {public}')


def bake(public, name, spec, targets):
    """Grade (if spec names a target) and write blur/ and mid/ for one photo. spec: {target, strength, blur}."""
    p = source(public, name)
    im = Image.open(p).convert('RGB')
    s = max(W / im.width, H / im.height); im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, t = (im.width - W) // 2, (im.height - H) // 2; im = im.crop((l, t, l + W, t + H))
    spec = spec or {}
    if spec.get('target'):
        if spec['target'] not in targets: raise SystemExit(f"unknown target {spec['target']!r}; have: {', '.join(targets)}")
        im = grade(im, targets[spec['target']], spec.get('strength', 0.85))
    k = spec.get('blur', 1)
    (public / 'photo' / 'blur').mkdir(parents=True, exist_ok=True); (public / 'photo' / 'mid').mkdir(exist_ok=True)
    wide = im.filter(ImageFilter.GaussianBlur(60 * k)); mid = im.filter(ImageFilter.GaussianBlur(24 * k))
    out = public / 'photo' / 'blur' / f'{name}.jpg'
    Image.blend(wide, mid, 0.4).save(out, quality=94)
    im.filter(ImageFilter.GaussianBlur(14 * max(k, 0.4))).save(public / 'photo' / 'mid' / f'{name}.jpg', quality=90)
    return out


def ensure_grain(public):
    g = public / 'grain.png'
    if not g.exists():
        rng = np.random.default_rng(5)
        Image.fromarray(np.clip(128 + rng.normal(0, 1, (512, 512)) * 9, 0, 255).astype(np.uint8)).save(g)
    return g


def load_grades(path):
    p = pathlib.Path(path)
    return json.loads(p.read_text()) if p.exists() else {'targets': {}, 'photos': {}}


def save_grades(path, g):
    pathlib.Path(path).write_text(json.dumps(g, indent=1, ensure_ascii=False))


def report(path):
    return stats(str(path))
